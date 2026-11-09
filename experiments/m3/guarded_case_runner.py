"""Synthetic evidence bridge from a completed guard run to the pure WP7 decision engine.

The pure decision bridge requires independent OracleEvidence and guard RSS
telemetry; caller RSS may only check an existing valid guard measurement.
"""

from __future__ import annotations

import json
import signal
import subprocess
from collections.abc import Sequence
from typing import Any

from experiments.m3.budget_decision_engine import (
    BudgetDecisionInput,
    BudgetDecisionResult,
    CausalityEvidence,
    InfrastructureEvidence,
    MemoryEvidence,
    OracleEvidence,
    ProcessExitEvidence,
    PureBudgetDecisionEngine,
    StartupEvidence,
    TerminalStatus,
    TerminationReason,
    TimingEvidence,
    WatchdogEvidence,
)
from experiments.m3.cgroup_lifecycle_guard import (
    CgroupV2LifecycleGuard,
    GuardedExecutionResult,
    LifecycleStage,
)


MAX_IPC_BYTES = 1_048_576
REQUIRED_IPC_KEYS = frozenset(
    {"status", "is_feasible", "c4_duration_ns", "c5_duration_ns", "makespan", "schedule"}
)


class GuardedCaseRunnerError(ValueError):
    """Evidence is insufficient or contradictory; no terminal decision is issued."""


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise GuardedCaseRunnerError(f"Duplicate IPC key: {key}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise GuardedCaseRunnerError(f"Invalid JSON numeric constant: {value}")


def parse_worker_ipc(stdout_text: str, case_id: str, manifest_id: str) -> dict[str, Any]:
    """Parse the worker's single newline-terminated JSON terminal message."""
    if not isinstance(stdout_text, str) or not stdout_text.strip():
        raise GuardedCaseRunnerError("Missing worker IPC")
    if len(stdout_text.encode("utf-8")) > MAX_IPC_BYTES + 1:
        raise GuardedCaseRunnerError("IPC payload limit exceeded")
    lines = stdout_text.splitlines()
    if len(lines) != 1 or not lines[0].strip():
        raise GuardedCaseRunnerError("Expected exactly one terminal IPC line")
    if len(lines[0].encode("utf-8")) > MAX_IPC_BYTES:
        raise GuardedCaseRunnerError("IPC payload limit exceeded")
    try:
        payload = json.loads(
            lines[0], object_pairs_hook=_unique_object, parse_constant=_reject_constant
        )
    except (ValueError, TypeError) as exc:
        raise GuardedCaseRunnerError(f"Invalid worker IPC JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise GuardedCaseRunnerError("Worker IPC must be a JSON object")
    missing = REQUIRED_IPC_KEYS - payload.keys()
    if missing:
        raise GuardedCaseRunnerError(f"Missing IPC fields: {', '.join(sorted(missing))}")
    if type(payload["status"]) is not str or payload["status"] not in {"COMPLETED", "FAILED", "TIMEOUT"}:
        raise GuardedCaseRunnerError("Invalid IPC status")
    if type(payload["is_feasible"]) not in (int, type(None)) or payload["is_feasible"] not in (0, 1, None):
        raise GuardedCaseRunnerError("Invalid IPC is_feasible")
    for key in ("c4_duration_ns", "c5_duration_ns"):
        if type(payload[key]) is not int or payload[key] < 0:
            raise GuardedCaseRunnerError(f"Invalid IPC {key}")
    if payload["makespan"] is not None and (type(payload["makespan"]) is not int or payload["makespan"] < 0):
        raise GuardedCaseRunnerError("Invalid IPC makespan")
    if not isinstance(payload["schedule"], list):
        raise GuardedCaseRunnerError("Invalid IPC schedule")
    if payload["is_feasible"] == 1 and not payload["schedule"]:
        raise GuardedCaseRunnerError("Feasible IPC lacks candidate schedule")
    if "c1_duration_ns" in payload and (type(payload["c1_duration_ns"]) is not int or payload["c1_duration_ns"] < 0):
        raise GuardedCaseRunnerError("Invalid IPC c1_duration_ns")
    for key, expected in (("case_id", case_id), ("manifest_id", manifest_id)):
        if key in payload and payload[key] != expected:
            raise GuardedCaseRunnerError(f"Conflicting IPC {key}")
    return payload


_UNSET: Any = object()


def _decide_case_internal(
    guard: GuardedExecutionResult,
    *,
    case_id: str,
    manifest_id: str,
    oracle: OracleEvidence,
    rss_peak_bytes: int | None = _UNSET,
    engine: PureBudgetDecisionEngine | None = None,
    active_rss_intervention: bool | None = _UNSET,
    causality: CausalityEvidence | None = None,
    allow_synthetic_causality: bool = False,
) -> BudgetDecisionResult:
    """Internal core decision logic validating evidence consistency and producing a terminal result."""
    if not isinstance(guard, GuardedExecutionResult):
        raise GuardedCaseRunnerError("Expected GuardedExecutionResult")
    if not isinstance(case_id, str) or not case_id or not isinstance(manifest_id, str) or not manifest_id:
        raise GuardedCaseRunnerError("case_id and manifest_id are required")
    if not isinstance(oracle, OracleEvidence):
        raise GuardedCaseRunnerError("Independent OracleEvidence is required")

    if guard.memory_events_evidence_state not in {"VALID", "INVALID", "UNAVAILABLE"}:
        raise GuardedCaseRunnerError("Unknown memory.events evidence state")
    if guard.rss_telemetry_evidence_state not in {"VALID", "INVALID", "UNAVAILABLE"}:
        raise GuardedCaseRunnerError("Unknown RSS telemetry evidence state")
    if guard.memory_peak_evidence_state not in {"VALID", "INVALID", "UNAVAILABLE"}:
        raise GuardedCaseRunnerError("Unknown memory.peak evidence state")
    if guard.pids_events_evidence_state not in {"VALID", "INVALID", "UNAVAILABLE", "PARTIAL"}:
        raise GuardedCaseRunnerError("Unknown pids.events evidence state")

    valid_memory = guard.memory_events_evidence_state == "VALID"
    if valid_memory and (
        type(guard.oom_delta) is not int or guard.oom_delta < 0
        or type(guard.oom_kill_delta) is not int or guard.oom_kill_delta < 0
        or guard.memory_events_integrity_error is not None
    ):
        raise GuardedCaseRunnerError("Contradictory VALID memory.events evidence")
    if guard.memory_events_evidence_state == "INVALID" and guard.memory_events_integrity_error is None:
        raise GuardedCaseRunnerError("INVALID memory.events lacks integrity detail")
    if not valid_memory and (guard.oom_delta is not None or guard.oom_kill_delta is not None):
        raise GuardedCaseRunnerError("Invalid memory.events cannot carry verified deltas")

    valid_pids = guard.pids_events_evidence_state == "VALID"
    if valid_pids and (
        type(guard.pids_max_delta) is not int or guard.pids_max_delta < 0
        or guard.pids_events_integrity_error is not None
    ):
        raise GuardedCaseRunnerError("Contradictory VALID pids.events evidence")
    if guard.pids_events_evidence_state == "INVALID" and guard.pids_events_integrity_error is None:
        raise GuardedCaseRunnerError("INVALID pids.events lacks integrity detail")

    if guard.rss_telemetry_evidence_state == "VALID" and (
        type(guard.rss_peak_bytes) is not int
        or guard.rss_peak_bytes < 0
        or guard.rss_telemetry_integrity_error is not None
        or type(guard.rss_sample_count) is not int
        or guard.rss_sample_count < 0
    ):
        raise GuardedCaseRunnerError("Contradictory VALID RSS telemetry evidence")
    if guard.rss_telemetry_evidence_state == "INVALID" and (
        guard.rss_telemetry_integrity_error is None or guard.rss_peak_bytes is not None
    ):
        raise GuardedCaseRunnerError("Contradictory INVALID RSS telemetry evidence")
    if guard.rss_peak_bytes is not None and (
        type(guard.rss_peak_bytes) is not int or guard.rss_peak_bytes < 0
    ):
        raise GuardedCaseRunnerError("Invalid guard.rss_peak_bytes")

    if guard.memory_peak_evidence_state == "VALID" and (
        type(guard.memory_peak_bytes) is not int
        or guard.memory_peak_bytes < 0
        or guard.memory_peak_integrity_error is not None
    ):
        raise GuardedCaseRunnerError("Contradictory VALID memory.peak evidence")
    if guard.memory_peak_evidence_state == "INVALID" and (
        guard.memory_peak_integrity_error is None or guard.memory_peak_bytes is not None
    ):
        raise GuardedCaseRunnerError("Contradictory INVALID memory.peak evidence")

    valid_rss_telemetry = (
        guard.rss_telemetry_evidence_state == "VALID"
        and guard.rss_telemetry_integrity_error is None
    )
    valid_memory_peak = (
        guard.memory_peak_evidence_state != "INVALID"
        and guard.memory_peak_integrity_error is None
    )
    valid_all_telemetry = valid_memory and valid_rss_telemetry and valid_memory_peak

    startup_timed_out = (
        guard.t_start is not None
        and guard.t_spawn is not None
        and (guard.t_start - guard.t_spawn) > 5.0
    )
    startup_failed = guard.t_start is None or startup_timed_out
    pids_limit_breached = bool(
        guard.pids_limit_breached
        or (guard.pids_max_delta is not None and guard.pids_max_delta > 0)
    )
    has_infrastructure_fault = (
        startup_failed
        or not valid_all_telemetry
        or guard.cleanup_error is not None
        or pids_limit_breached
        or (guard.pids_events_evidence_state == "INVALID")
    )

    if rss_peak_bytes is not _UNSET:
        if type(rss_peak_bytes) is not int or rss_peak_bytes < 0:
            raise GuardedCaseRunnerError("Measured rss_peak_bytes is required")
        if valid_rss_telemetry and rss_peak_bytes != guard.rss_peak_bytes:
            raise GuardedCaseRunnerError(
                "Caller rss_peak_bytes conflicts with guard.rss_peak_bytes"
            )
    if valid_rss_telemetry:
        effective_rss_peak_bytes = guard.rss_peak_bytes
    elif has_infrastructure_fault:
        # Caller data cannot replace absent or invalid guard telemetry.
        effective_rss_peak_bytes = None
    else:
        raise GuardedCaseRunnerError("Measured rss_peak_bytes is required")

    if active_rss_intervention is not _UNSET and type(active_rss_intervention) is not bool:
        raise GuardedCaseRunnerError("active_rss_intervention must be a bool")

    # Validate guard RSS intervention evidence consistency
    if guard.rss_kill_request_accepted is True and not guard.rss_kill_triggered:
        raise GuardedCaseRunnerError("RSS kill request without rss_kill_triggered")
    if guard.rss_kill_completed is not False and not guard.rss_kill_triggered:
        raise GuardedCaseRunnerError("RSS kill completion state without rss_kill_triggered")
    if guard.reap_confirmed_after_rss_kill and not guard.rss_kill_triggered:
        raise GuardedCaseRunnerError("RSS reap confirmation without rss_kill_triggered")
    if guard.rss_limit_exceeded and not has_infrastructure_fault and effective_rss_peak_bytes < 1073741824:
        raise GuardedCaseRunnerError("rss_limit_exceeded requires rss_peak_bytes >= 1 GiB")
    if guard.rss_kill_triggered:
        if guard.watchdog_triggered:
            raise GuardedCaseRunnerError("Active RSS intervention conflicts with watchdog trigger")
        if not guard.rss_limit_exceeded or guard.worker_alive_at_rss_limit is not True:
            raise GuardedCaseRunnerError("RSS intervention lacks limit breach or liveness proof")
        if not has_infrastructure_fault and effective_rss_peak_bytes < 1073741824:
            raise GuardedCaseRunnerError("Active RSS intervention requires rss_peak_bytes >= 1 GiB")
        if guard.exit_occurred_prior_to_watchdog is not True or guard.t_start is None:
            raise GuardedCaseRunnerError(
                "Active RSS intervention conflicts with guard execution evidence"
            )
    if guard.reap_confirmed_after_rss_kill and (guard.exit_code is None or guard.exit_code == -1):
        raise GuardedCaseRunnerError("Confirmed RSS reap requires valid exit_code")
    if guard.rss_kill_request_accepted is False and guard.rss_kill_completed is not False:
        raise GuardedCaseRunnerError("Rejected RSS kill request requires rss_kill_completed=False")
    if (
        guard.reap_confirmed_after_rss_kill
        and guard.exit_code != -signal.SIGKILL
        and guard.rss_kill_completed is not False
    ):
        raise GuardedCaseRunnerError(
            "Non-SIGKILL exit after RSS intervention requires rss_kill_completed=False"
        )
    if guard.rss_kill_completed is True and (
        not guard.rss_kill_triggered
        or not guard.rss_limit_exceeded
        or guard.worker_alive_at_rss_limit is not True
        or guard.rss_kill_request_accepted is not True
        or not guard.reap_confirmed_after_rss_kill
        or guard.exit_occurred_prior_to_watchdog is not True
        or guard.exit_code != -signal.SIGKILL
        or not valid_memory
        or guard.oom_kill_delta != 0
    ):
        raise GuardedCaseRunnerError("Contradictory rss_kill_completed=True evidence")

    if active_rss_intervention is True:
        if not has_infrastructure_fault and effective_rss_peak_bytes < 1073741824:
            raise GuardedCaseRunnerError("Active RSS intervention requires rss_peak_bytes >= 1 GiB")
        if guard.watchdog_triggered:
            raise GuardedCaseRunnerError("Active RSS intervention conflicts with watchdog trigger")
        if (
            guard.success
            or (guard.exit_code != -signal.SIGKILL and not guard.rss_kill_triggered)
            or guard.exit_occurred_prior_to_watchdog is not True
            or guard.t_start is None
        ):
            raise GuardedCaseRunnerError(
                "Active RSS intervention conflicts with guard execution evidence"
            )
        if guard.rss_limit_exceeded and not guard.rss_kill_triggered:
            raise GuardedCaseRunnerError(
                "Active RSS intervention conflicts with guard rss_kill_triggered=False"
            )
        if not guard.rss_kill_triggered and not has_infrastructure_fault:
            raise GuardedCaseRunnerError(
                "Active RSS intervention requires guard rss_kill_triggered evidence"
            )
    elif active_rss_intervention is False and guard.rss_kill_triggered:
        raise GuardedCaseRunnerError(
            "active_rss_intervention=False conflicts with guard.rss_kill_triggered=True"
        )

    # Validate watchdog evidence consistency
    if guard.watchdog_kill_request_accepted is True and not guard.watchdog_triggered:
        raise GuardedCaseRunnerError("Kill request without watchdog trigger")
    if guard.watchdog_kill_completed is not False and not guard.watchdog_triggered:
        raise GuardedCaseRunnerError("Watchdog kill completion state without watchdog trigger")
    if guard.watchdog_triggered and guard.worker_alive_at_deadline is not True:
        raise GuardedCaseRunnerError("Watchdog trigger lacks deadline liveness proof")
    if guard.watchdog_triggered and guard.exit_occurred_prior_to_watchdog is True:
        raise GuardedCaseRunnerError("Watchdog trigger conflicts with exit prior to watchdog")
    if guard.reap_confirmed_after_watchdog and not guard.watchdog_triggered:
        raise GuardedCaseRunnerError("Watchdog reap without trigger")
    if guard.reap_confirmed_after_watchdog and (guard.exit_code is None or guard.exit_code == -1):
        raise GuardedCaseRunnerError("Confirmed watchdog reap requires valid exit_code")
    if guard.watchdog_kill_request_accepted is False and guard.watchdog_kill_completed is not False:
        raise GuardedCaseRunnerError("Rejected watchdog kill request requires watchdog_kill_completed=False")
    if (
        guard.reap_confirmed_after_watchdog
        and guard.exit_code != -signal.SIGKILL
        and guard.watchdog_kill_completed is not False
    ):
        raise GuardedCaseRunnerError("Non-SIGKILL exit after watchdog requires watchdog_kill_completed=False")
    if guard.watchdog_kill_completed is True and (
        not guard.watchdog_triggered
        or guard.worker_alive_at_deadline is not True
        or guard.watchdog_kill_request_accepted is not True
        or not guard.reap_confirmed_after_watchdog
        or guard.exit_occurred_prior_to_watchdog is not False
        or guard.exit_code != -signal.SIGKILL
        or not valid_memory
        or guard.oom_kill_delta != 0
    ):
        raise GuardedCaseRunnerError("Contradictory watchdog_kill_completed=True evidence")

    payload: dict[str, Any] | None = None
    ipc_error: str | None = None
    if guard.stdout_text.strip():
        try:
            payload = parse_worker_ipc(guard.stdout_text, case_id, manifest_id)
        except GuardedCaseRunnerError as exc:
            if not has_infrastructure_fault:
                raise
            ipc_error = str(exc)
    elif guard.success:
        raise GuardedCaseRunnerError("Successful worker lacks terminal IPC")
    if (
        payload is not None
        and payload["status"] == "COMPLETED"
        and guard.exit_code != 0
        and not has_infrastructure_fault
    ):
        raise GuardedCaseRunnerError("Failed worker supplied success IPC")
    if (
        guard.exit_code == 0
        and payload is not None
        and payload["status"] != "COMPLETED"
        and not has_infrastructure_fault
    ):
        raise GuardedCaseRunnerError("Successful exit conflicts with IPC status")
    if guard.success and (guard.stage_reached is not LifecycleStage.CLEANED_UP or guard.t_exit is None):
        raise GuardedCaseRunnerError("Successful guard lacks cleanup or reap proof")
    if guard.success and (
        guard.cleanup_error
        or guard.error_message
        or guard.watchdog_triggered
        or guard.rss_kill_triggered
        or guard.rss_limit_exceeded
        or pids_limit_breached
    ):
        raise GuardedCaseRunnerError("Successful guard carries failure evidence")

    effective_active_rss = bool(guard.rss_kill_triggered)

    memory_error = guard.memory_events_integrity_error or (
        None if valid_memory else f"memory.events evidence {guard.memory_events_evidence_state}"
    )
    rss_error = guard.rss_telemetry_integrity_error or (
        None if valid_rss_telemetry else f"RSS telemetry evidence {guard.rss_telemetry_evidence_state}"
    )
    peak_error = guard.memory_peak_integrity_error or (
        None if valid_memory_peak else f"memory.peak evidence {guard.memory_peak_evidence_state}"
    )
    pids_error = guard.pids_events_integrity_error or (
        f"PID limit breached (pids.events max delta={guard.pids_max_delta})"
        if pids_limit_breached
        else None
    )
    errors = [
        x
        for x in (
            guard.error_message,
            memory_error,
            rss_error,
            peak_error,
            pids_error,
            guard.cleanup_error,
            ipc_error,
        )
        if x
    ]
    # Keep all observed failures in the existing message field while allowing
    # the decision engine to retain its own infrastructure precedence.
    error_detail = "; ".join(dict.fromkeys(errors)) or None
    watchdog_kill_action_done = (
        bool(guard.watchdog_triggered)
        and guard.worker_alive_at_deadline is True
        and guard.watchdog_kill_request_accepted is not False
        and guard.watchdog_kill_completed is not False
        and bool(guard.reap_confirmed_after_watchdog)
        and guard.exit_occurred_prior_to_watchdog is False
        and guard.exit_code == -signal.SIGKILL
    )
    if causality is not None:
        if not isinstance(causality, CausalityEvidence):
            raise GuardedCaseRunnerError("causality must be a CausalityEvidence instance")
        if causality.causality_established:
            if not allow_synthetic_causality:
                raise GuardedCaseRunnerError(
                    "Direct caller causality injection with causality_established=True is strictly forbidden "
                    "on the production decision path (GAP-01/GAP-03 active; external callers cannot certify kernel causality)"
                )
            if causality.proven_mechanism not in ("KERNEL_OOM", "SUPERVISOR_MEMORY", "WATCHDOG", "UNKNOWN"):
                raise GuardedCaseRunnerError(f"Invalid proven_mechanism: {causality.proven_mechanism}")
            if causality.proven_mechanism == "KERNEL_OOM":
                if guard.oom_kill_delta is None or guard.oom_kill_delta <= 0 or guard.exit_code != -signal.SIGKILL:
                    raise GuardedCaseRunnerError(
                        "Contradictory causality evidence: KERNEL_OOM claimed but oom_kill_delta <= 0 or exit code not SIGKILL"
                    )
            elif causality.proven_mechanism == "SUPERVISOR_MEMORY":
                if (effective_rss_peak_bytes or 0) < 1073741824 or guard.exit_code != -signal.SIGKILL:
                    raise GuardedCaseRunnerError(
                        "Contradictory causality evidence: SUPERVISOR_MEMORY claimed but RSS ceiling not breached or exit code not SIGKILL"
                    )
            elif causality.proven_mechanism == "WATCHDOG":
                if not guard.watchdog_triggered or guard.exit_code != -signal.SIGKILL:
                    raise GuardedCaseRunnerError(
                        "Contradictory causality evidence: WATCHDOG claimed but watchdog not triggered or exit code not SIGKILL"
                    )
        elif causality.proven_mechanism is not None:
            raise GuardedCaseRunnerError("proven_mechanism must be None when causality_established is False")
        effective_causality = causality
    elif watchdog_kill_action_done:
        if guard.watchdog_kill_completed is True:
            effective_causality = CausalityEvidence(causality_established=True, proven_mechanism="WATCHDOG")
        else:
            effective_causality = CausalityEvidence(causality_established=True, proven_mechanism="UNKNOWN")
    elif effective_active_rss and guard.rss_kill_completed is True:
        effective_causality = CausalityEvidence(causality_established=True, proven_mechanism="SUPERVISOR_MEMORY")
    else:
        effective_causality = CausalityEvidence(causality_established=False, proven_mechanism=None)

    reaped_verified = guard.t_exit is not None and (
        guard.t_reap_confirmed is not None
        or guard.reap_confirmed_after_watchdog is True
        or guard.reap_confirmed_after_rss_kill is True
        or (
            guard.stage_reached is LifecycleStage.CLEANED_UP
            and guard.exit_code is not None
            and guard.exit_code != -1
        )
        or (
            guard.exit_code is not None
            and guard.exit_code != -1
            and (
                guard.cleanup_error is None
                or "reap could not be confirmed" not in guard.cleanup_error.lower()
            )
        )
    )

    inp = BudgetDecisionInput(
        case_id=case_id,
        manifest_id=manifest_id,
        startup=StartupEvidence(
            t_spawn=guard.t_spawn, t_admitted=guard.t_admitted, t_start=guard.t_start,
            init_failed=startup_failed,
            init_error_message=error_detail if startup_failed else None,
        ),
        timing=TimingEvidence(
            c1_duration_ns=payload.get("c1_duration_ns") if payload else None,
            c4_duration_ns=payload["c4_duration_ns"] if payload else None,
            c5_duration_ns=payload["c5_duration_ns"] if payload else None,
            proc_wall_s=guard.wall_duration_s,
        ),
        watchdog=WatchdogEvidence(
            worker_alive_at_deadline=bool(guard.worker_alive_at_deadline),
            watchdog_triggered=bool(guard.watchdog_triggered),
            watchdog_kill_completed=watchdog_kill_action_done,
            reap_confirmed_after_watchdog=bool(guard.reap_confirmed_after_watchdog),
            exit_occurred_prior_to_watchdog=bool(guard.exit_occurred_prior_to_watchdog),
        ),
        memory=MemoryEvidence(
            oom_delta=guard.oom_delta,  # type: ignore[arg-type]
            oom_kill_delta=guard.oom_kill_delta,  # type: ignore[arg-type]
            rss_peak_bytes=effective_rss_peak_bytes,
            active_rss_intervention=effective_active_rss,
            memory_events_valid=valid_all_telemetry,
            integrity_error_message=error_detail if not valid_all_telemetry else None,
        ),
        exit_evidence=ProcessExitEvidence(
            exit_code=guard.exit_code,
            fatal_signal=-guard.exit_code if guard.exit_code is not None and guard.exit_code < 0 else None,
            reaped=reaped_verified,
            t_exit=guard.t_exit,
        ),
        oracle=oracle,
        causality=effective_causality,
        infrastructure=InfrastructureEvidence(
            cleanup_failed=guard.cleanup_error is not None,
            cleanup_error_message=error_detail if guard.cleanup_error else None,
        ),
    )
    if (
        payload is not None
        and oracle.oracle_validation_passed
        and not has_infrastructure_fault
        and (
            oracle.is_feasible is not None and oracle.is_feasible != payload["is_feasible"]
            or oracle.makespan is not None and oracle.makespan != payload["makespan"]
        )
    ):
        raise GuardedCaseRunnerError("Oracle evidence conflicts with worker IPC")
    decision = (engine if engine is not None else PureBudgetDecisionEngine()).decide(inp)
    if not isinstance(decision, BudgetDecisionResult):
        raise GuardedCaseRunnerError("Decision engine returned an invalid result")
    if decision.status is TerminalStatus.COMPLETED and not inp.exit_evidence.reaped:
        raise GuardedCaseRunnerError("Unreaped worker cannot become terminal success")
    if not guard.success and decision.status is TerminalStatus.COMPLETED:
        raise GuardedCaseRunnerError("Guard failure cannot become terminal success")
    if guard.exit_code in (0, 1) and decision.termination_reason in (
        TerminationReason.SIGKILL_WATCHDOG,
        TerminationReason.SIGKILL_SUPERVISOR_MEMORY,
    ):
        raise GuardedCaseRunnerError(
            "Exit code 0 or 1 cannot produce SIGKILL_WATCHDOG or SIGKILL_SUPERVISOR_MEMORY"
        )
    return decision


def decide_guarded_case(
    guard: GuardedExecutionResult,
    *,
    case_id: str,
    manifest_id: str,
    oracle: OracleEvidence,
    rss_peak_bytes: int | None = _UNSET,
    engine: PureBudgetDecisionEngine | None = None,
    active_rss_intervention: bool | None = _UNSET,
    causality: CausalityEvidence | None = None,
) -> BudgetDecisionResult:
    """Validate evidence, call decide once, and return its terminal result.

    PRODUCTION ENTRY POINT:
    Validates execution telemetry and produces an authoritative BudgetDecisionResult.
    Under GAP-01 / B1, callers CANNOT inject physical causality certainty. Any caller
    supplying causality_established=True is unconditionally rejected with GuardedCaseRunnerError.
    """
    return _decide_case_internal(
        guard,
        case_id=case_id,
        manifest_id=manifest_id,
        oracle=oracle,
        rss_peak_bytes=rss_peak_bytes,
        engine=engine,
        active_rss_intervention=active_rss_intervention,
        causality=causality,
        allow_synthetic_causality=False,
    )


def decide_synthetic_case_for_test(
    guard: GuardedExecutionResult,
    *,
    case_id: str,
    manifest_id: str,
    oracle: OracleEvidence,
    rss_peak_bytes: int | None = _UNSET,
    engine: PureBudgetDecisionEngine | None = None,
    active_rss_intervention: bool | None = _UNSET,
    synthetic_causality: CausalityEvidence | None = None,
) -> BudgetDecisionResult:
    """SYNTHETIC TEST DECISION INTERFACE ONLY.

    This function is strictly for unit and contract testing of the budget decision
    engine matrix under hypothetical/synthetic causality scenarios (e.g., Contract v1.0.2
    Scenario A1.a and B1).

    DISCLAIMER: This interface is NOT part of the production execution path. It simulates
    hypothetical kernel victim or supervisor telemetry. It does NOT claim or establish
    real physical causality on the host.
    """
    return _decide_case_internal(
        guard,
        case_id=case_id,
        manifest_id=manifest_id,
        oracle=oracle,
        rss_peak_bytes=rss_peak_bytes,
        engine=engine,
        active_rss_intervention=active_rss_intervention,
        causality=synthetic_causality,
        allow_synthetic_causality=True,
    )


def execute_guarded_case(
    *,
    case_id: str,
    manifest_id: str,
    oracle: OracleEvidence,
    rss_peak_bytes: int | None = _UNSET,
    worker_args: Sequence[str] | None = None,
    worker_stdin_cmd: str | None = None,
    guard: CgroupV2LifecycleGuard | None = None,
    engine: PureBudgetDecisionEngine | None = None,
    slice_name: str | None = None,
    active_rss_intervention: bool | None = _UNSET,
    causality: CausalityEvidence | None = None,
    ledger: Any | None = None,
) -> BudgetDecisionResult:
    """Execute a guarded worker lifecycle and issue an authoritative budget decision.

    Orchestrates CgroupV2LifecycleGuard.run_guarded_worker and decide_guarded_case
    into a single end-to-end case boundary under Level 1 rules.
    """
    if not isinstance(case_id, str) or not case_id or not isinstance(manifest_id, str) or not manifest_id:
        raise GuardedCaseRunnerError("case_id and manifest_id are required")
    if rss_peak_bytes is not _UNSET and (type(rss_peak_bytes) is not int or rss_peak_bytes < 0):
        raise GuardedCaseRunnerError("Measured rss_peak_bytes is required")
    if active_rss_intervention is not _UNSET and type(active_rss_intervention) is not bool:
        raise GuardedCaseRunnerError("active_rss_intervention must be a bool")
    if not isinstance(oracle, OracleEvidence):
        raise GuardedCaseRunnerError("Independent OracleEvidence is required")

    target_slice = (
        slice_name
        if slice_name is not None
        else (case_id if case_id.startswith("case_") else f"case_{case_id}")
    )

    guard_instance = guard if guard is not None else CgroupV2LifecycleGuard()

    # Trust boundary: any CgroupV2LifecycleGuard or subclass is a live cgroup runner.
    # Live host executions unconditionally forbid caller causality injection.
    if isinstance(guard_instance, CgroupV2LifecycleGuard) and causality is not None:
        raise GuardedCaseRunnerError(
            "Caller causality injection is strictly forbidden during live host execution (GAP-01/GAP-03 active)"
        )

    # Durable pre-spawn intent enforcement (NORM-01)
    if isinstance(guard_instance, CgroupV2LifecycleGuard) and getattr(guard_instance.config, "require_spawn_intent", False):
        if getattr(guard_instance, "_intent_persister", None) is None:
            if ledger is not None:
                execution_id = f"exec_{case_id}_{manifest_id}"
                sig = f"sig_{case_id}_{manifest_id}".ljust(32, "0")
                def _intent_persister(s_name: str, s_dir: Any, cgroup_id: Any) -> None:
                    ledger.claim_and_consume_case(
                        manifest_id=manifest_id,
                        case_id=case_id,
                        token_signature=sig,
                        execution_id=execution_id,
                        cgroup_identity=cgroup_id,
                    )
                def _admission_recorder(s_name: str, pid: int, s_dir: Any, cgroup_id: Any) -> None:
                    ledger.record_cgroup_admission(
                        manifest_id=manifest_id,
                        case_id=case_id,
                        identity=cgroup_id,
                    )
                guard_instance._intent_persister = _intent_persister
                guard_instance._admission_recorder = _admission_recorder
            else:
                raise GuardedCaseRunnerError(
                    "Durable pre-spawn intent required: execute_guarded_case cannot spawn worker "
                    "without an active BenchmarkLedger or configured intent_persister (NORM-01)"
                )

    # F-007: Protection-required live executions forbid unbudgeted PID configurations
    if isinstance(guard_instance, CgroupV2LifecycleGuard):
        if getattr(guard_instance.config, "enforce_cgroup2", False) and getattr(guard_instance.config, "require_spawn_intent", False):
            if getattr(guard_instance.config, "expected_pids_max", None) is None:
                raise GuardedCaseRunnerError(
                    "Protection-required execution requires explicit expected_pids_max budget under F-007"
                )

    # F-006: Protection-required live executions forbid legacy Popen fallback without verified secure launcher adapter
    if isinstance(guard_instance, CgroupV2LifecycleGuard):
        is_protected_case = (
            getattr(guard_instance.config, "require_secure_launch", False)
            or getattr(guard_instance, "_require_secure_launch", False)
            or (
                getattr(guard_instance.config, "enforce_cgroup2", False)
                and getattr(guard_instance.config, "require_spawn_intent", False)
            )
        )
        if is_protected_case and guard_instance.launcher_adapter is None:
            raise GuardedCaseRunnerError(
                "Protection-required execution requires a verified secure launcher adapter; "
                "legacy Popen is strictly prohibited (A1-F-006: OPEN/BLOCKED)"
            )

    guard_result = guard_instance.run_guarded_worker(
        slice_name=target_slice,
        worker_args=worker_args,
        worker_stdin_cmd=worker_stdin_cmd,
        raise_on_error=False,
    )

    return decide_guarded_case(
        guard_result,
        case_id=case_id,
        manifest_id=manifest_id,
        rss_peak_bytes=rss_peak_bytes,
        oracle=oracle,
        engine=engine,
        active_rss_intervention=active_rss_intervention,
        causality=causality,
    )


def execute_synthetic_case_for_test(
    *,
    case_id: str,
    manifest_id: str,
    oracle: OracleEvidence,
    guard: Any,
    slice_name: str | None = None,
    worker_args: Sequence[str] | None = None,
    worker_stdin_cmd: str | None = None,
    rss_peak_bytes: int | None = _UNSET,
    active_rss_intervention: bool | None = _UNSET,
    engine: PureBudgetDecisionEngine | None = None,
    synthetic_causality: CausalityEvidence | None = None,
) -> BudgetDecisionResult:
    """SYNTHETIC TEST EXECUTION INTERFACE ONLY.

    Executes a mock guard and routes result to decide_synthetic_case_for_test.
    Strictly and unconditionally rejects any live CgroupV2LifecycleGuard instance (or subclass).
    """
    if isinstance(guard, CgroupV2LifecycleGuard):
        raise GuardedCaseRunnerError(
            "Live CgroupV2LifecycleGuard instances are strictly forbidden in execute_synthetic_case_for_test; "
            "use execute_guarded_case for live execution."
        )
    if not isinstance(case_id, str) or not case_id or not isinstance(manifest_id, str) or not manifest_id:
        raise GuardedCaseRunnerError("case_id and manifest_id are required")
    if rss_peak_bytes is not _UNSET and (type(rss_peak_bytes) is not int or rss_peak_bytes < 0):
        raise GuardedCaseRunnerError("Measured rss_peak_bytes is required")
    if active_rss_intervention is not _UNSET and type(active_rss_intervention) is not bool:
        raise GuardedCaseRunnerError("active_rss_intervention must be a bool")
    if not isinstance(oracle, OracleEvidence):
        raise GuardedCaseRunnerError("Independent OracleEvidence is required")

    target_slice = (
        slice_name
        if slice_name is not None
        else (case_id if case_id.startswith("case_") else f"case_{case_id}")
    )

    guard_result = guard.run_guarded_worker(
        slice_name=target_slice,
        worker_args=worker_args,
        worker_stdin_cmd=worker_stdin_cmd,
        raise_on_error=False,
    )

    return decide_synthetic_case_for_test(
        guard_result,
        case_id=case_id,
        manifest_id=manifest_id,
        rss_peak_bytes=rss_peak_bytes,
        oracle=oracle,
        engine=engine,
        active_rss_intervention=active_rss_intervention,
        synthetic_causality=synthetic_causality,
    )
