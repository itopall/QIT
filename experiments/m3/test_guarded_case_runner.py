"""Synthetic-only tests for the guarded case evidence bridge."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
import io
import json
from pathlib import Path
import signal

import pytest

from experiments.m3.budget_decision_engine import (
    BudgetDecisionInput,
    CausalityEvidence,
    OracleEvidence,
    PureBudgetDecisionEngine,
    ResourceViolation,
    SubStatus,
    TerminalStatus,
    TerminationReason,
)
from experiments.m3.cgroup_lifecycle_guard import (
    CgroupGuardConfig,
    CgroupV2LifecycleGuard,
    GuardedExecutionResult,
    LifecycleStage,
    SyntheticProcessDoubleContract,
)
from experiments.m3.guarded_case_runner import (
    GuardedCaseRunnerError,
    decide_guarded_case,
    decide_synthetic_case_for_test,
    execute_guarded_case,
    execute_synthetic_case_for_test,
    parse_worker_ipc,
)


def ipc(**changes: object) -> str:
    payload: dict[str, object] = {
        "status": "COMPLETED", "is_feasible": 1,
        "c4_duration_ns": 1_000_000, "c5_duration_ns": 50_000,
        "makespan": 10, "schedule": [[1, 2]],
    }
    payload.update(changes)
    return json.dumps(payload) + "\n"


def guard(**changes: object) -> GuardedExecutionResult:
    fields: dict[str, object] = dict(
        slice_name="case_7", exit_code=0, stdout_text=ipc(), stderr_text="",
        stage_reached=LifecycleStage.CLEANED_UP, success=True,
        t_spawn=100.0, t_admitted=100.5, t_start=101.0, t_exit=102.0,
        wall_duration_s=2.0, oom_delta=0, oom_kill_delta=0,
        memory_events_evidence_state="VALID", worker_alive_at_deadline=False,
        watchdog_kill_completed=False, exit_occurred_prior_to_watchdog=True,
        rss_peak_bytes=500_000, rss_sample_count=1, rss_telemetry_evidence_state="VALID",
    )
    fields.update(changes)
    return GuardedExecutionResult(**fields)


def oracle() -> OracleEvidence:
    return OracleEvidence(
        oracle_evaluated=True, oracle_validation_passed=True,
        is_feasible=1, makespan=10,
    )


class RecordingEngine(PureBudgetDecisionEngine):
    def __init__(self) -> None:
        self.calls: list[BudgetDecisionInput] = []

    def decide(self, inp: BudgetDecisionInput):
        self.calls.append(inp)
        return super().decide(inp)


def run(result: GuardedExecutionResult, engine: PureBudgetDecisionEngine | None = None):
    return decide_guarded_case(
        result, case_id="case_7", manifest_id="manifest_1",
        rss_peak_bytes=500_000, oracle=oracle(), engine=engine,
    )


def test_valid_case_maps_evidence_calls_engine_once_and_preserves_zero() -> None:
    engine = RecordingEngine()
    decision = run(guard(), engine)
    assert len(engine.calls) == 1
    inp = engine.calls[0]
    assert (inp.case_id, inp.manifest_id) == ("case_7", "manifest_1")
    assert (inp.startup.t_spawn, inp.startup.t_admitted, inp.startup.t_start) == (100.0, 100.5, 101.0)
    assert (inp.timing.c4_duration_ns, inp.timing.c5_duration_ns) == (1_000_000, 50_000)
    assert (inp.memory.oom_delta, inp.memory.oom_kill_delta, inp.memory.rss_peak_bytes) == (0, 0, 500_000)
    assert inp.exit_evidence.reaped is True
    assert inp.oracle.oracle_validation_passed is True
    assert (decision.status, decision.sub_status) == (TerminalStatus.COMPLETED, SubStatus.SUCCESS)
    assert (decision.oom_delta, decision.oom_kill_delta) == (0, 0)


@pytest.mark.parametrize("state", ["INVALID", "UNAVAILABLE"])
def test_unknown_memory_delta_is_not_zero_and_fails_closed(state: str) -> None:
    engine = RecordingEngine()
    g = guard(
        oom_delta=None, oom_kill_delta=None,
        memory_events_evidence_state=state,
        memory_events_integrity_error="bad counter" if state == "INVALID" else None,
    )
    decision = run(g, engine)
    assert len(engine.calls) == 1
    assert engine.calls[0].memory.oom_delta is None
    assert engine.calls[0].memory.oom_kill_delta is None
    assert engine.calls[0].memory.memory_events_valid is False
    assert (decision.oom_delta, decision.oom_kill_delta) == (None, None)
    assert (decision.status, decision.sub_status) == (
        TerminalStatus.FAILED, SubStatus.RESOURCE_GUARD_INTEGRITY_ERROR
    )


def test_watchdog_request_and_unknown_physical_kill_stay_separate() -> None:
    engine = RecordingEngine()
    g = guard(
        success=False, exit_code=-signal.SIGKILL, stdout_text="",
        stage_reached=LifecycleStage.CLEANED_UP, error_message="Watchdog timeout",
        worker_alive_at_deadline=True, watchdog_triggered=True,
        watchdog_kill_request_accepted=True, watchdog_kill_completed=None,
        reap_confirmed_after_watchdog=True, exit_occurred_prior_to_watchdog=False,
    )
    decision = run(g, engine)
    assert len(engine.calls) == 1
    inp = engine.calls[0]
    assert inp.watchdog.watchdog_triggered is True
    assert inp.watchdog.watchdog_kill_completed is True
    assert inp.watchdog.reap_confirmed_after_watchdog is True
    assert inp.causality.causality_established is True
    assert inp.causality.proven_mechanism == "UNKNOWN"
    assert decision.status is TerminalStatus.TIMEOUT
    assert decision.sub_status is SubStatus.WATCHDOG_KILLED
    assert decision.resource_violation is ResourceViolation.WATCHDOG_TIMEOUT_EXCEEDED
    assert decision.termination_reason is TerminationReason.UNKNOWN_TERMINATION


def test_clean_watchdog_timeout_with_proven_physical_kill() -> None:
    engine = RecordingEngine()
    g = guard(
        success=False, exit_code=-signal.SIGKILL, stdout_text="",
        stage_reached=LifecycleStage.CLEANED_UP, error_message="Watchdog timeout",
        worker_alive_at_deadline=True, watchdog_triggered=True,
        watchdog_kill_request_accepted=True, watchdog_kill_completed=True,
        reap_confirmed_after_watchdog=True, exit_occurred_prior_to_watchdog=False,
    )
    decision = run(g, engine)
    assert len(engine.calls) == 1
    assert decision.status is TerminalStatus.TIMEOUT
    assert decision.sub_status is SubStatus.WATCHDOG_KILLED
    assert decision.resource_violation is ResourceViolation.WATCHDOG_TIMEOUT_EXCEEDED
    assert decision.termination_reason is TerminationReason.SIGKILL_WATCHDOG


def test_policy_timeout_clean_exit_produces_timeout_policy_exceeded() -> None:
    engine = RecordingEngine()
    g = guard(
        exit_code=0,
        stdout_text=ipc(c4_duration_ns=30_500_000_000, c5_duration_ns=50_000),
        stage_reached=LifecycleStage.CLEANED_UP, success=True,
    )
    decision = run(g, engine)
    assert len(engine.calls) == 1
    assert decision.status is TerminalStatus.TIMEOUT
    assert decision.sub_status is SubStatus.TIMEOUT_POLICY_EXCEEDED
    assert decision.resource_violation is ResourceViolation.WALL_TIME_POLICY_EXCEEDED
    assert decision.termination_reason is TerminationReason.EXIT_ZERO


def test_sigkill_without_watchdog_is_worker_crashed_not_watchdog() -> None:
    engine = RecordingEngine()
    g = guard(
        success=False, exit_code=-signal.SIGKILL, stdout_text="",
        stage_reached=LifecycleStage.CLEANED_UP, error_message="Worker killed by SIGKILL",
        worker_alive_at_deadline=False, watchdog_triggered=False,
        watchdog_kill_request_accepted=False, watchdog_kill_completed=False,
        reap_confirmed_after_watchdog=False, exit_occurred_prior_to_watchdog=True,
    )
    decision = run(g, engine)
    assert len(engine.calls) == 1
    assert decision.status is TerminalStatus.FAILED
    assert decision.sub_status is SubStatus.WORKER_CRASHED
    assert decision.termination_reason is TerminationReason.WORKER_CRASH_SIGNAL
    assert decision.resource_violation is ResourceViolation.NONE


def test_kill_accepted_but_reap_not_confirmed_cannot_be_success_or_completed() -> None:
    engine = RecordingEngine()
    g = guard(
        success=False, exit_code=None, stdout_text="",
        stage_reached=LifecycleStage.FAILED, error_message="Reap unconfirmed",
        worker_alive_at_deadline=True, watchdog_triggered=True,
        watchdog_kill_request_accepted=True, watchdog_kill_completed=None,
        reap_confirmed_after_watchdog=False, exit_occurred_prior_to_watchdog=False,
        t_exit=None,
    )
    decision = run(g, engine)
    assert len(engine.calls) == 1
    assert decision.status is not TerminalStatus.COMPLETED
    assert decision.status is TerminalStatus.FAILED
    assert decision.resource_violation is ResourceViolation.NONE


def test_accepted_kill_sigkill_and_oom_overlap_keeps_cause_unknown() -> None:
    engine = RecordingEngine()
    g = guard(
        success=False, exit_code=-signal.SIGKILL, stdout_text="",
        error_message="Watchdog timeout", oom_delta=1, oom_kill_delta=1,
        worker_alive_at_deadline=True, watchdog_triggered=True,
        watchdog_kill_request_accepted=True, watchdog_kill_completed=None,
        reap_confirmed_after_watchdog=True, exit_occurred_prior_to_watchdog=False,
    )
    decision = run(g, engine)
    assert engine.calls[0].watchdog.watchdog_kill_completed is True
    assert engine.calls[0].memory.oom_kill_delta == 1
    assert decision.status is TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert decision.resource_violation is ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL
    assert decision.termination_reason is TerminationReason.UNKNOWN_TERMINATION
    assert decision.sub_status is None


def test_unconfirmed_reap_cannot_be_success() -> None:
    g = guard(t_exit=None)
    with pytest.raises(GuardedCaseRunnerError, match="reap"):
        run(g)


def test_cleanup_error_is_forwarded_and_fails_closed() -> None:
    engine = RecordingEngine()
    g = guard(success=False, stage_reached=LifecycleStage.FAILED,
              cleanup_error="populated=1", error_message="cleanup failed")
    decision = run(g, engine)
    assert engine.calls[0].infrastructure.cleanup_failed is True
    assert "populated=1" in engine.calls[0].infrastructure.cleanup_error_message
    assert (decision.status, decision.sub_status) == (TerminalStatus.FAILED, SubStatus.CLEANUP_FAILED)


def test_primary_start_error_and_integrity_error_both_reach_engine() -> None:
    engine = RecordingEngine()
    g = guard(
        success=False, stage_reached=LifecycleStage.FAILED,
        exit_code=1, stdout_text="", t_start=None,
        error_message="START flush failed", oom_delta=None, oom_kill_delta=None,
        memory_events_evidence_state="INVALID",
        memory_events_integrity_error="missing oom_kill",
        cleanup_error="populated=1",
    )
    decision = run(g, engine)
    inp = engine.calls[0]
    assert inp.startup.init_failed is True
    assert "START flush failed" in inp.startup.init_error_message
    assert "missing oom_kill" in inp.startup.init_error_message
    assert "populated=1" in inp.startup.init_error_message
    assert inp.memory.oom_delta is None
    assert inp.memory.memory_events_valid is False
    assert inp.infrastructure.cleanup_failed is True
    assert decision.status is TerminalStatus.FAILED
    assert decision.sub_status is SubStatus.RESOURCE_GUARD_INIT_FAILED


def test_start_error_with_zero_exit_and_no_ipc_keeps_primary_and_integrity() -> None:
    engine = RecordingEngine()
    g = guard(
        success=False, stage_reached=LifecycleStage.FAILED, stdout_text="",
        t_start=None, error_message="START flush failed",
        oom_delta=None, oom_kill_delta=None,
        memory_events_evidence_state="INVALID",
        memory_events_integrity_error="missing oom",
    )
    decision = run(g, engine)
    assert len(engine.calls) == 1
    assert "START flush failed" in engine.calls[0].startup.init_error_message
    assert "missing oom" in engine.calls[0].startup.init_error_message
    assert engine.calls[0].memory.oom_delta is None
    assert (decision.status, decision.sub_status) == (
        TerminalStatus.FAILED, SubStatus.RESOURCE_GUARD_INIT_FAILED
    )


@pytest.mark.parametrize("stdout", ["{bad}\n", "[]\n", "\n", ipc() + ipc(),
                                     '{"status":"COMPLETED","status":"FAILED"}\n'])
def test_malformed_or_duplicate_ipc_never_reaches_engine(stdout: str) -> None:
    engine = RecordingEngine()
    with pytest.raises(GuardedCaseRunnerError):
        run(guard(stdout_text=stdout), engine)
    assert engine.calls == []


@pytest.mark.parametrize("change", [
    {"is_feasible": 2}, {"c4_duration_ns": -1}, {"c4_duration_ns": True},
    {"makespan": -1}, {"schedule": "not a list"}, {"case_id": "other"},
    {"manifest_id": "other"},
])
def test_invalid_ipc_fields_or_identity_fail_closed(change: dict[str, object]) -> None:
    engine = RecordingEngine()
    with pytest.raises(GuardedCaseRunnerError):
        run(guard(stdout_text=ipc(**change)), engine)
    assert engine.calls == []


def test_missing_required_ipc_field_fails_closed() -> None:
    payload = json.loads(ipc())
    del payload["schedule"]
    with pytest.raises(GuardedCaseRunnerError, match="Missing IPC fields"):
        run(guard(stdout_text=json.dumps(payload)))


def test_feasible_claim_without_candidate_schedule_is_rejected() -> None:
    with pytest.raises(GuardedCaseRunnerError, match="candidate schedule"):
        run(guard(stdout_text=ipc(schedule=[])))


def test_worker_failure_with_success_ipc_is_rejected() -> None:
    engine = RecordingEngine()
    with pytest.raises(GuardedCaseRunnerError, match="Failed worker"):
        run(guard(success=False, exit_code=1, error_message="worker failed"), engine)
    assert engine.calls == []


def test_unproved_deadline_liveness_cannot_trigger_watchdog_decision() -> None:
    engine = RecordingEngine()
    with pytest.raises(GuardedCaseRunnerError, match="deadline liveness"):
        run(guard(success=False, exit_code=-signal.SIGKILL, stdout_text="",
                  watchdog_triggered=True, worker_alive_at_deadline=None), engine)
    assert engine.calls == []


def test_engine_exception_is_not_converted_to_success() -> None:
    class ExplodingEngine(PureBudgetDecisionEngine):
        def decide(self, inp: BudgetDecisionInput):
            raise RuntimeError("decision failed")

    with pytest.raises(RuntimeError, match="decision failed"):
        run(guard(), ExplodingEngine())


def test_guard_failure_cannot_become_completed_even_if_engine_returns_it() -> None:
    class WrongEngine(PureBudgetDecisionEngine):
        def decide(self, inp: BudgetDecisionInput):
            return super().decide(replace(inp, oracle=oracle()))

    g = guard(success=False, error_message="unknown guard failure")
    with pytest.raises(GuardedCaseRunnerError, match="cannot become terminal success"):
        run(g, WrongEngine())


def test_real_zero_is_distinct_from_invalid_and_unavailable() -> None:
    assert run(guard()).oom_delta == 0
    assert run(guard(oom_delta=None, oom_kill_delta=None,
                     memory_events_evidence_state="UNAVAILABLE")).oom_delta is None


def test_parser_rejects_non_finite_and_over_limit_payload() -> None:
    with pytest.raises(GuardedCaseRunnerError):
        parse_worker_ipc(ipc(c4_duration_ns=float("nan")), "case_7", "manifest_1")
    with pytest.raises(GuardedCaseRunnerError, match="limit"):
        parse_worker_ipc("x" * (1_048_576 + 1), "case_7", "manifest_1")


class RecordingGuard:
    def __init__(self, result: GuardedExecutionResult) -> None:
        self.result = result
        self.calls: list[dict[str, object]] = []

    def run_guarded_worker(
        self,
        slice_name: str,
        worker_args: Sequence[str] | None = None,
        worker_stdin_cmd: str | None = None,
        raise_on_error: bool = True,
    ) -> GuardedExecutionResult:
        self.calls.append({
            "slice_name": slice_name,
            "worker_args": worker_args,
            "worker_stdin_cmd": worker_stdin_cmd,
            "raise_on_error": raise_on_error,
        })
        return self.result


def test_s01_nominal_compliant_run() -> None:
    """S-01: Worker completes search in 14.2s, verifies solution, exit 0 -> COMPLETED/SUCCESS."""
    g_res = guard(
        slice_name="case_s01",
        rss_peak_bytes=220_200_960,
        stdout_text=ipc(
            status="COMPLETED",
            is_feasible=1,
            c4_duration_ns=14_200_000_000,
            c5_duration_ns=100_000_000,
            makespan=10,
            schedule=[[1, 2]],
        ),
        exit_code=0,
        stage_reached=LifecycleStage.CLEANED_UP,
        success=True,
        t_spawn=100.0,
        t_admitted=100.2,
        t_start=100.5,
        t_exit=115.0,
        wall_duration_s=14.5,
        oom_delta=0,
        oom_kill_delta=0,
        memory_events_evidence_state="VALID",
    )
    rg = RecordingGuard(g_res)
    engine = RecordingEngine()
    res = execute_guarded_case(
        case_id="s01",
        manifest_id="manifest_1",
        worker_args=["--param", "val"],
        worker_stdin_cmd="START_SOLVE",
        oracle=OracleEvidence(
            oracle_evaluated=True,
            oracle_validation_passed=True,
            is_feasible=1,
            makespan=10,
        ),
        guard=rg,
        engine=engine,
        rss_peak_bytes=220_200_960,  # 210 MiB
    )
    assert len(rg.calls) == 1
    assert rg.calls[0]["slice_name"] == "case_s01"
    assert rg.calls[0]["worker_args"] == ["--param", "val"]
    assert rg.calls[0]["worker_stdin_cmd"] == "START_SOLVE"
    assert rg.calls[0]["raise_on_error"] is False
    assert len(engine.calls) == 1

    assert res.status == TerminalStatus.COMPLETED
    assert res.sub_status == SubStatus.SUCCESS
    assert res.termination_reason == TerminationReason.EXIT_ZERO
    assert res.resource_violation == ResourceViolation.NONE
    assert res.oom_delta == 0
    assert res.oom_kill_delta == 0
    assert res.rss_peak_bytes == 220_200_960
    assert res.is_feasible == 1
    assert res.makespan == 10


def test_s02_policy_overrun_with_clean_shutdown() -> None:
    """S-02: Worker completes search at C4 = 30.7s (>30.0s), exit 0 -> TIMEOUT/TIMEOUT_POLICY_EXCEEDED."""
    g_res = guard(
        slice_name="case_s02",
        rss_peak_bytes=325_058_560,
        stdout_text=ipc(
            status="COMPLETED",
            is_feasible=1,
            c4_duration_ns=30_700_000_000,
            c5_duration_ns=100_000_000,
            makespan=10,
            schedule=[[1, 2]],
        ),
        exit_code=0,
        stage_reached=LifecycleStage.CLEANED_UP,
        success=True,
        t_spawn=100.0,
        t_admitted=100.2,
        t_start=100.5,
        t_exit=131.5,
        wall_duration_s=31.0,
        oom_delta=0,
        oom_kill_delta=0,
        memory_events_evidence_state="VALID",
    )
    rg = RecordingGuard(g_res)
    res = execute_guarded_case(
        case_id="s02",
        manifest_id="manifest_1",
        oracle=OracleEvidence(
            oracle_evaluated=True,
            oracle_validation_passed=True,
            is_feasible=1,
            makespan=10,
        ),
        guard=rg,
        rss_peak_bytes=325_058_560,  # 310 MiB
    )
    assert res.status == TerminalStatus.TIMEOUT
    assert res.sub_status == SubStatus.TIMEOUT_POLICY_EXCEEDED
    assert res.termination_reason == TerminationReason.EXIT_ZERO
    assert res.resource_violation == ResourceViolation.WALL_TIME_POLICY_EXCEEDED


def test_s03_supervisor_watchdog_kill() -> None:
    """S-03: Supervisor watchdog kill at 32.0s -> TIMEOUT/WATCHDOG_KILLED with realistic guard evidence."""
    g_res = guard(
        slice_name="case_s03",
        rss_peak_bytes=262_144_000,
        stdout_text="",
        exit_code=-signal.SIGKILL,
        stage_reached=LifecycleStage.CLEANED_UP,
        success=False,
        t_spawn=100.0,
        t_admitted=100.2,
        t_start=100.5,
        t_exit=132.6,
        wall_duration_s=32.1,
        oom_delta=0,
        oom_kill_delta=0,
        memory_events_evidence_state="VALID",
        watchdog_triggered=True,
        worker_alive_at_deadline=True,
        watchdog_kill_request_accepted=True,
        watchdog_kill_completed=None,
        reap_confirmed_after_watchdog=True,
        exit_occurred_prior_to_watchdog=False,
    )
    rg = RecordingGuard(g_res)
    engine = RecordingEngine()
    res = execute_guarded_case(
        case_id="s03",
        manifest_id="manifest_1",
        oracle=OracleEvidence(oracle_evaluated=False),
        guard=rg,
        engine=engine,
        rss_peak_bytes=262_144_000,  # 250 MiB
    )
    assert len(engine.calls) == 1
    assert engine.calls[0].watchdog.watchdog_triggered is True
    assert engine.calls[0].watchdog.watchdog_kill_completed is True
    assert engine.calls[0].watchdog.reap_confirmed_after_watchdog is True
    assert engine.calls[0].causality.causality_established is True
    assert engine.calls[0].causality.proven_mechanism == "UNKNOWN"
    assert res.status == TerminalStatus.TIMEOUT
    assert res.sub_status == SubStatus.WATCHDOG_KILLED
    assert res.termination_reason == TerminationReason.UNKNOWN_TERMINATION
    assert res.resource_violation == ResourceViolation.WATCHDOG_TIMEOUT_EXCEEDED


def test_s04_kernel_oom_killer_invocation() -> None:
    """S-04 / B1: Kernel OOM-killer sends SIGKILL with synthetic proof -> MEMORY_LIMIT_EXCEEDED/KERNEL_OOM_KILLED."""
    g_res = guard(
        slice_name="case_s04",
        rss_peak_bytes=1_000_000_000,
        stdout_text="",
        exit_code=-signal.SIGKILL,
        stage_reached=LifecycleStage.CLEANED_UP,
        success=False,
        t_spawn=100.0,
        t_admitted=100.2,
        t_start=100.5,
        t_exit=105.0,
        wall_duration_s=4.5,
        oom_delta=1,
        oom_kill_delta=1,
        memory_events_evidence_state="VALID",
        watchdog_triggered=False,
        worker_alive_at_deadline=False,
    )
    rg = RecordingGuard(g_res)
    res = execute_synthetic_case_for_test(
        case_id="s04",
        manifest_id="manifest_1",
        oracle=OracleEvidence(oracle_evaluated=False),
        guard=rg,
        rss_peak_bytes=1_000_000_000,
        synthetic_causality=CausalityEvidence(causality_established=True, proven_mechanism="KERNEL_OOM"),
    )
    assert res.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert res.sub_status == SubStatus.KERNEL_OOM_KILLED
    assert res.termination_reason == TerminationReason.SIGKILL_KERNEL_OOM
    assert res.resource_violation == ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL


def test_s04_unproven_cgroup_oom_counter_routes_to_b3() -> None:
    """S-04 / B3: Cgroup OOM counter increase without independent victim proof -> MEMORY_LIMIT_EXCEEDED/UNKNOWN_TERMINATION."""
    g_res = guard(
        slice_name="case_s04_unproven",
        rss_peak_bytes=1_000_000_000,
        stdout_text="",
        exit_code=-signal.SIGKILL,
        stage_reached=LifecycleStage.CLEANED_UP,
        success=False,
        t_spawn=100.0,
        t_admitted=100.2,
        t_start=100.5,
        t_exit=105.0,
        wall_duration_s=4.5,
        oom_delta=1,
        oom_kill_delta=1,
        memory_events_evidence_state="VALID",
        watchdog_triggered=False,
        worker_alive_at_deadline=False,
    )
    rg = RecordingGuard(g_res)
    res = execute_guarded_case(
        case_id="s04_unproven",
        manifest_id="manifest_1",
        oracle=OracleEvidence(oracle_evaluated=False),
        guard=rg,
        rss_peak_bytes=1_000_000_000,
    )
    assert res.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert res.sub_status is None
    assert res.termination_reason == TerminationReason.UNKNOWN_TERMINATION
    assert res.resource_violation == ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL


def test_s05_supervisor_rss_ceiling_breach() -> None:
    """S-05: Supervisor observes RSS >= 1 GiB prior to watchdog -> MEMORY_LIMIT_EXCEEDED/RSS_CEILING_EXCEEDED."""
    g_res = guard(
        slice_name="case_s05",
        stdout_text="",
        exit_code=-signal.SIGKILL,
        stage_reached=LifecycleStage.CLEANED_UP,
        success=False,
        t_spawn=100.0,
        t_admitted=100.2,
        t_start=100.5,
        t_exit=120.0,
        wall_duration_s=19.5,
        oom_delta=1,
        oom_kill_delta=0,
        memory_events_evidence_state="VALID",
        watchdog_triggered=False,
        exit_occurred_prior_to_watchdog=True,
        rss_peak_bytes=1_073_741_824,
        rss_sample_count=2,
        rss_telemetry_evidence_state="VALID",
        rss_limit_exceeded=True,
        worker_alive_at_rss_limit=True,
        rss_kill_triggered=True,
        t_rss_limit_observed=119.9,
        t_rss_kill_attempted=119.9,
        rss_kill_request_accepted=True,
        reap_confirmed_after_rss_kill=True,
        rss_kill_completed=True,
    )
    rg = RecordingGuard(g_res)
    res = execute_guarded_case(
        case_id="s05",
        manifest_id="manifest_1",
        oracle=OracleEvidence(oracle_evaluated=False),
        guard=rg,
        rss_peak_bytes=1_073_741_824,  # exactly 1 GiB
        active_rss_intervention=True,
    )
    assert res.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert res.sub_status == SubStatus.RSS_CEILING_EXCEEDED
    assert res.termination_reason == TerminationReason.SIGKILL_SUPERVISOR_MEMORY
    assert res.resource_violation == ResourceViolation.MEMORY_LIMIT_RSS_PEAK


def test_s06_allocation_stall_with_non_zero_exit() -> None:
    """S-06: Allocation stall oom_delta=1, non-zero exit without SIGKILL -> FAILED/UNKNOWN_TERMINATION."""
    g_res = guard(
        slice_name="case_s06",
        rss_peak_bytes=500_000_000,
        stdout_text="",
        exit_code=1,
        stage_reached=LifecycleStage.CLEANED_UP,
        success=False,
        t_spawn=100.0,
        t_admitted=100.2,
        t_start=100.5,
        t_exit=106.9,
        wall_duration_s=6.4,
        oom_delta=1,
        oom_kill_delta=0,
        memory_events_evidence_state="VALID",
        watchdog_triggered=False,
    )
    rg = RecordingGuard(g_res)
    res = execute_guarded_case(
        case_id="s06",
        manifest_id="manifest_1",
        oracle=OracleEvidence(oracle_evaluated=False),
        guard=rg,
        rss_peak_bytes=500_000_000,
    )
    assert res.status == TerminalStatus.FAILED
    assert res.sub_status == SubStatus.UNKNOWN_TERMINATION
    assert res.termination_reason == TerminationReason.EXIT_NONZERO
    assert res.resource_violation == ResourceViolation.NONE
    assert res.oom_delta == 1
    assert res.oom_kill_delta == 0


def test_s07_watchdog_kill_with_passive_allocation_stall() -> None:
    """S-07: Watchdog kill with passive allocation stall -> TIMEOUT/WATCHDOG_KILLED (stall preserved)."""
    g_res = guard(
        slice_name="case_s07",
        rss_peak_bytes=800_000_000,
        stdout_text="",
        exit_code=-signal.SIGKILL,
        stage_reached=LifecycleStage.CLEANED_UP,
        success=False,
        t_spawn=100.0,
        t_admitted=100.2,
        t_start=100.5,
        t_exit=132.6,
        wall_duration_s=32.1,
        oom_delta=1,
        oom_kill_delta=0,
        memory_events_evidence_state="VALID",
        watchdog_triggered=True,
        worker_alive_at_deadline=True,
        watchdog_kill_request_accepted=True,
        watchdog_kill_completed=None,
        reap_confirmed_after_watchdog=True,
        exit_occurred_prior_to_watchdog=False,
    )
    rg = RecordingGuard(g_res)
    engine = RecordingEngine()
    res = execute_guarded_case(
        case_id="s07",
        manifest_id="manifest_1",
        oracle=OracleEvidence(oracle_evaluated=False),
        guard=rg,
        engine=engine,
        rss_peak_bytes=800_000_000,
        active_rss_intervention=False,
    )
    assert len(engine.calls) == 1
    assert engine.calls[0].causality.proven_mechanism == "UNKNOWN"
    assert res.status == TerminalStatus.TIMEOUT
    assert res.sub_status == SubStatus.WATCHDOG_KILLED
    assert res.termination_reason == TerminationReason.UNKNOWN_TERMINATION
    assert res.resource_violation == ResourceViolation.WATCHDOG_TIMEOUT_EXCEEDED
    assert res.oom_delta == 1
    assert res.oom_kill_delta == 0


def test_s08_startup_handshake_timeout() -> None:
    """S-08: Startup handshake exceeds 5.0s -> FAILED/RESOURCE_GUARD_INIT_FAILED preserving error details."""
    g_res = guard(
        slice_name="case_s08",
        rss_peak_bytes=12_345_678,
        stdout_text="",
        exit_code=-signal.SIGKILL,
        stage_reached=LifecycleStage.FAILED,
        success=False,
        t_spawn=100.0,
        t_admitted=100.2,
        t_start=105.5,
        t_exit=106.0,
        wall_duration_s=6.0,
        oom_delta=0,
        oom_kill_delta=0,
        memory_events_evidence_state="VALID",
        error_message="Startup barrier exceeded 5.0s limit (5.500s)",
    )
    rg = RecordingGuard(g_res)
    engine = RecordingEngine()
    res = execute_guarded_case(
        case_id="s08",
        manifest_id="manifest_1",
        oracle=OracleEvidence(oracle_evaluated=False),
        guard=rg,
        engine=engine,
        rss_peak_bytes=12_345_678,
    )
    assert len(engine.calls) == 1
    assert engine.calls[0].startup.init_failed is True
    assert "Startup barrier exceeded 5.0s limit (5.500s)" in (engine.calls[0].startup.init_error_message or "")
    assert res.status == TerminalStatus.FAILED
    assert res.sub_status == SubStatus.RESOURCE_GUARD_INIT_FAILED
    assert res.termination_reason == TerminationReason.SIGKILL_STARTUP_TIMEOUT
    assert res.resource_violation == ResourceViolation.STARTUP_TIMEOUT_EXCEEDED
    assert "Startup barrier exceeded 5.0s limit (5.500s)" in (res.error_message or "")


def test_s09_exit_zero_with_oracle_refutation() -> None:
    """S-09: Worker exits 0 claiming feasible, but independent oracle refutes -> FAILED/ORACLE_VALIDATION_FAILED."""
    g_res = guard(
        slice_name="case_s09",
        rss_peak_bytes=200_000_000,
        stdout_text=ipc(
            status="COMPLETED",
            is_feasible=1,
            c4_duration_ns=10_000_000_000,
            c5_duration_ns=50_000_000,
            makespan=10,
            schedule=[[1, 2]],
        ),
        exit_code=0,
        stage_reached=LifecycleStage.CLEANED_UP,
        success=True,
        t_spawn=100.0,
        t_admitted=100.2,
        t_start=100.5,
        t_exit=111.0,
        wall_duration_s=10.5,
        oom_delta=0,
        oom_kill_delta=0,
        memory_events_evidence_state="VALID",
    )
    rg = RecordingGuard(g_res)
    res = execute_guarded_case(
        case_id="s09",
        manifest_id="manifest_1",
        oracle=OracleEvidence(
            oracle_evaluated=True,
            oracle_validation_passed=False,
            is_feasible=0,
            makespan=10,
            certificate_valid=False,
            oracle_error_message="Precedence violation detected in job 2",
        ),
        guard=rg,
        rss_peak_bytes=200_000_000,
    )
    assert res.status == TerminalStatus.FAILED
    assert res.sub_status == SubStatus.ORACLE_VALIDATION_FAILED
    assert res.termination_reason == TerminationReason.EXIT_ZERO
    assert res.resource_violation == ResourceViolation.NONE


def test_execute_guarded_case_slice_name_derivation_and_override() -> None:
    """Verify default slice_name derivation and explicit slice_name override."""
    rg1 = RecordingGuard(guard())
    execute_guarded_case(case_id="case_77", manifest_id="m1", rss_peak_bytes=500_000, oracle=oracle(), guard=rg1)
    assert rg1.calls[0]["slice_name"] == "case_77"

    rg2 = RecordingGuard(guard())
    execute_guarded_case(case_id="88", manifest_id="m1", rss_peak_bytes=500_000, oracle=oracle(), guard=rg2)
    assert rg2.calls[0]["slice_name"] == "case_88"

    rg3 = RecordingGuard(guard())
    execute_guarded_case(
        case_id="88", manifest_id="m1", rss_peak_bytes=500_000, oracle=oracle(), guard=rg3, slice_name="custom_slice"
    )
    assert rg3.calls[0]["slice_name"] == "custom_slice"


def test_execute_guarded_case_argument_validation() -> None:
    """Pre-execution validation fails closed before invoking guard (B-01 included)."""
    rg = RecordingGuard(guard())

    with pytest.raises(GuardedCaseRunnerError, match="rss_peak_bytes"):
        execute_guarded_case(case_id="c1", manifest_id="m1", rss_peak_bytes=None, oracle=oracle(), guard=rg)  # type: ignore[arg-type]

    with pytest.raises(GuardedCaseRunnerError, match="rss_peak_bytes"):
        execute_guarded_case(case_id="c1", manifest_id="m1", rss_peak_bytes=True, oracle=oracle(), guard=rg)  # type: ignore[arg-type]

    with pytest.raises(GuardedCaseRunnerError, match="case_id and manifest_id"):
        execute_guarded_case(case_id="", manifest_id="m1", rss_peak_bytes=500_000, oracle=oracle(), guard=rg)

    with pytest.raises(GuardedCaseRunnerError, match="case_id and manifest_id"):
        execute_guarded_case(case_id="c1", manifest_id="", rss_peak_bytes=500_000, oracle=oracle(), guard=rg)

    with pytest.raises(GuardedCaseRunnerError, match="rss_peak_bytes"):
        execute_guarded_case(case_id="c1", manifest_id="m1", rss_peak_bytes=-1, oracle=oracle(), guard=rg)

    with pytest.raises(GuardedCaseRunnerError, match="OracleEvidence"):
        execute_guarded_case(case_id="c1", manifest_id="m1", rss_peak_bytes=500_000, oracle=None, guard=rg)  # type: ignore[arg-type]

    assert rg.calls == []

    # A valid guard measurement is sufficient without caller injection.
    assert execute_guarded_case(case_id="c1", manifest_id="m1", oracle=oracle(), guard=rg).rss_peak_bytes == 500_000
    assert len(rg.calls) == 1


def test_execute_guarded_case_unreaped_worker_cannot_complete() -> None:
    """Unreaped worker cannot be decided as COMPLETED."""
    g_res = guard(reap_confirmed_after_watchdog=False, t_exit=None)
    rg = RecordingGuard(g_res)
    with pytest.raises(GuardedCaseRunnerError, match="cleanup or reap proof"):
        execute_guarded_case(case_id="c1", manifest_id="m1", rss_peak_bytes=500_000, oracle=oracle(), guard=rg)


def test_execute_guarded_case_active_rss_validation() -> None:
    """B-02: Active RSS intervention requires measured peak RSS >= 1 GiB, no watchdog, and SIGKILL before deadline."""
    rg1 = RecordingGuard(guard(success=False, exit_code=-signal.SIGKILL, stdout_text="", rss_peak_bytes=500_000_000))
    with pytest.raises(GuardedCaseRunnerError, match="rss_peak_bytes >= 1 GiB"):
        execute_guarded_case(
            case_id="c1",
            manifest_id="m1",
            oracle=OracleEvidence(oracle_evaluated=False),
            guard=rg1,
            rss_peak_bytes=500_000_000,
            active_rss_intervention=True,
        )

    rg2 = RecordingGuard(guard(
        success=False,
        exit_code=-signal.SIGKILL,
        stdout_text="",
        watchdog_triggered=True,
        worker_alive_at_deadline=True,
        watchdog_kill_request_accepted=True,
        reap_confirmed_after_watchdog=True,
        rss_peak_bytes=1_073_741_824,
    ))
    with pytest.raises(GuardedCaseRunnerError, match="conflicts with watchdog trigger"):
        execute_guarded_case(
            case_id="c1",
            manifest_id="m1",
            oracle=OracleEvidence(oracle_evaluated=False),
            guard=rg2,
            rss_peak_bytes=1_073_741_824,
            active_rss_intervention=True,
        )

    # Normal exit_code=0 cannot be fabricated as SIGKILL_SUPERVISOR_MEMORY
    rg_exit0 = RecordingGuard(guard(success=True, exit_code=0, rss_peak_bytes=1_073_741_824))
    with pytest.raises(GuardedCaseRunnerError, match="conflicts with guard execution evidence"):
        execute_guarded_case(
            case_id="c1",
            manifest_id="m1",
            oracle=oracle(),
            guard=rg_exit0,
            rss_peak_bytes=1_073_741_824,
            active_rss_intervention=True,
        )

    # Abnormal exit_code=1 cannot be fabricated as SIGKILL_SUPERVISOR_MEMORY
    rg_exit1 = RecordingGuard(guard(success=False, exit_code=1, stdout_text="", stage_reached=LifecycleStage.CLEANED_UP, rss_peak_bytes=1_073_741_824))
    with pytest.raises(GuardedCaseRunnerError, match="conflicts with guard execution evidence"):
        execute_guarded_case(
            case_id="c1",
            manifest_id="m1",
            oracle=OracleEvidence(oracle_evaluated=False),
            guard=rg_exit1,
            rss_peak_bytes=1_073_741_824,
            active_rss_intervention=True,
        )

    # Pre-start failure (t_start=None) cannot be fabricated as SIGKILL_SUPERVISOR_MEMORY
    rg_prestart = RecordingGuard(guard(
        success=False,
        exit_code=-signal.SIGKILL,
        stdout_text="",
        t_start=None,
        stage_reached=LifecycleStage.FAILED,
        rss_peak_bytes=1_073_741_824,
    ))
    with pytest.raises(GuardedCaseRunnerError, match="conflicts with guard execution evidence"):
        execute_guarded_case(
            case_id="c1",
            manifest_id="m1",
            oracle=OracleEvidence(oracle_evaluated=False),
            guard=rg_prestart,
            rss_peak_bytes=1_073_741_824,
            active_rss_intervention=True,
        )


def test_b03_startup_timeout_preserves_primary_and_secondary_errors() -> None:
    """B-03: T_start - T_spawn > 5.0s sets init_failed=True and preserves primary, integrity, and cleanup errors."""
    g_res = guard(
        slice_name="case_b03_startup",
        stdout_text="",
        exit_code=-signal.SIGKILL,
        stage_reached=LifecycleStage.FAILED,
        success=False,
        t_spawn=100.0,
        t_admitted=100.5,
        t_start=105.5,
        t_exit=106.0,
        t_reap_confirmed=106.0,
        oom_delta=None,
        oom_kill_delta=None,
        memory_events_evidence_state="INVALID",
        memory_events_integrity_error="counter oom_kill missing",
        cleanup_error="cgroup slice not empty (populated != 0)",
        error_message="Startup barrier exceeded 5.0s limit (5.500s)",
    )
    rg = RecordingGuard(g_res)
    engine = RecordingEngine()
    res = execute_guarded_case(
        case_id="b03_startup",
        manifest_id="m1",
        rss_peak_bytes=500_000,
        oracle=OracleEvidence(oracle_evaluated=False),
        guard=rg,
        engine=engine,
    )
    assert len(engine.calls) == 1
    inp = engine.calls[0]
    assert inp.startup.init_failed is True
    assert inp.startup.is_timed_out is True
    assert inp.exit_evidence.reaped is True
    assert "Startup barrier exceeded 5.0s limit (5.500s)" in (inp.startup.init_error_message or "")
    assert "counter oom_kill missing" in (inp.startup.init_error_message or "")
    assert "cgroup slice not empty (populated != 0)" in (inp.startup.init_error_message or "")
    assert res.status == TerminalStatus.FAILED
    assert res.sub_status == SubStatus.RESOURCE_GUARD_INIT_FAILED
    assert res.termination_reason == TerminationReason.SIGKILL_STARTUP_TIMEOUT
    assert res.resource_violation == ResourceViolation.STARTUP_TIMEOUT_EXCEEDED
    assert "Startup barrier exceeded 5.0s limit (5.500s)" in (res.error_message or "")
    assert "counter oom_kill missing" in (res.error_message or "")
    assert "cgroup slice not empty (populated != 0)" in (res.error_message or "")


def test_b03_cleanup_failure_after_worker_ipc_reaches_cleanup_failed() -> None:
    """B-03: Cleanup failure is not blocked by worker IPC status or malformed output and preserves reaped state."""
    # Case 1: Worker exited 1 with COMPLETED IPC and cleanup failed
    g_res1 = guard(
        slice_name="case_b03_cleanup1",
        stdout_text=ipc(status="COMPLETED"),
        exit_code=1,
        stage_reached=LifecycleStage.FAILED,
        success=False,
        t_exit=105.0,
        t_reap_confirmed=105.0,
        cleanup_error="rmdir failed: Device or resource busy",
        error_message="Worker exited with code 1",
    )
    engine1 = RecordingEngine()
    res1 = execute_guarded_case(
        case_id="b03_cleanup1",
        manifest_id="m1",
        rss_peak_bytes=500_000,
        oracle=oracle(),
        guard=RecordingGuard(g_res1),
        engine=engine1,
    )
    assert engine1.calls[0].exit_evidence.reaped is True
    assert res1.status == TerminalStatus.FAILED
    assert res1.sub_status == SubStatus.CLEANUP_FAILED
    assert res1.termination_reason == TerminationReason.EXIT_NONZERO
    assert "rmdir failed" in (res1.error_message or "")

    # Case 2: Worker exited 0 with malformed IPC and cleanup failed
    g_res2 = guard(
        slice_name="case_b03_cleanup2",
        stdout_text="{truncated json\n",
        exit_code=0,
        stage_reached=LifecycleStage.FAILED,
        success=False,
        t_exit=105.0,
        t_reap_confirmed=105.0,
        cleanup_error="cgroup slice not empty",
        error_message="cgroup slice not empty",
    )
    engine2 = RecordingEngine()
    res2 = execute_guarded_case(
        case_id="b03_cleanup2",
        manifest_id="m1",
        rss_peak_bytes=500_000,
        oracle=OracleEvidence(oracle_evaluated=False),
        guard=RecordingGuard(g_res2),
        engine=engine2,
    )
    assert engine2.calls[0].exit_evidence.reaped is True
    assert res2.status == TerminalStatus.FAILED
    assert res2.sub_status == SubStatus.CLEANUP_FAILED
    assert res2.termination_reason == TerminationReason.EXIT_ZERO
    assert "cgroup slice not empty" in (res2.error_message or "")
    assert "Invalid worker IPC JSON" in (res2.error_message or "")


def test_execute_guarded_case_ipc_conflicts_fail_closed() -> None:
    """Worker IPC with conflicting case_id or manifest_id fails closed before issuing decision."""
    g_res = guard(stdout_text=ipc(case_id="case_mismatch", manifest_id="manifest_1"))
    rg = RecordingGuard(g_res)
    with pytest.raises(GuardedCaseRunnerError, match="Conflicting IPC case_id"):
        execute_guarded_case(
            case_id="case_expected", manifest_id="manifest_1", rss_peak_bytes=500_000, oracle=oracle(), guard=rg
        )


def test_execute_guarded_case_end_to_end_with_real_guard_lifecycle(tmp_path: Path) -> None:
    """End-to-end integration through real CgroupV2LifecycleGuard execution path."""
    import io

    cgroup_root = tmp_path / "sys_fs_cgroup" / "qit_benchmark"
    cgroup_root.mkdir(parents=True, exist_ok=True)
    (cgroup_root / "cgroup.controllers").write_text("memory io pids\n", encoding="utf-8")
    (cgroup_root / "cgroup.subtree_control").write_text("memory\n", encoding="utf-8")
    (cgroup_root / "cgroup.procs").write_text("", encoding="utf-8")

    class TestDoubleProcess(SyntheticProcessDoubleContract):
        def __init__(self, stdout_payload: str) -> None:
            self.pid = 98765
            self.returncode: int | None = None
            self._stdout_payload = stdout_payload
            self.stdin = io.StringIO()

        def poll(self) -> int | None:
            return self.returncode

        def wait(self, timeout: float | None = None) -> int:
            if self.returncode is None:
                self.returncode = 0
            return self.returncode

        def communicate(self, input: str | None = None, timeout: float | None = None) -> tuple[str, str]:
            if self.returncode is None:
                self.returncode = 0
            slice_d = cgroup_root / "case_e2e"
            (slice_d / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
            (slice_d / "cgroup.procs").write_text("", encoding="utf-8")
            return self._stdout_payload, ""

    cfg = CgroupGuardConfig(
        cgroup_root=cgroup_root,
        startup_timeout_s=5.0,
        kill_timeout_s=2.0,
        require_spawn_intent=False,
        enforce_cgroup2=False,
    )
    guard_inst = CgroupV2LifecycleGuard(
        config=cfg,
        delegation_verifier=lambda p: True,
        rss_sampler=lambda s, p: 100_000_000,
    )

    ipc_output = ipc(case_id="case_e2e", manifest_id="manifest_e2e")
    test_proc = TestDoubleProcess(ipc_output)

    def fake_spawn(*args: object, **kwargs: object) -> TestDoubleProcess:
        slice_d = cgroup_root / "case_e2e"
        slice_d.mkdir(parents=True, exist_ok=True)
        (slice_d / "cgroup.events").write_text("populated 1\n", encoding="utf-8")
        (slice_d / "cgroup.procs").write_text(f"{test_proc.pid}\n", encoding="utf-8")
        (slice_d / "memory.events").write_text("oom 0\noom_kill 0\n", encoding="utf-8")
        (slice_d / "memory.max").write_text("1073741824\n", encoding="utf-8")
        (slice_d / "memory.swap.max").write_text("0\n", encoding="utf-8")
        return test_proc

    guard_inst.spawn_dormant_worker = fake_spawn  # type: ignore[assignment]

    engine = RecordingEngine()
    result = execute_guarded_case(
        case_id="case_e2e",
        manifest_id="manifest_e2e",
        worker_args=["--synthetic-flag"],
        oracle=OracleEvidence(
            oracle_evaluated=True,
            oracle_validation_passed=True,
            is_feasible=1,
            makespan=10,
        ),
        guard=guard_inst,
        engine=engine,
        rss_peak_bytes=100_000_000,
    )

    assert result.status == TerminalStatus.COMPLETED
    assert result.sub_status == SubStatus.SUCCESS
    assert result.termination_reason == TerminationReason.EXIT_ZERO
    assert result.resource_violation == ResourceViolation.NONE
    assert len(engine.calls) == 1
    assert engine.calls[0].case_id == "case_e2e"
    assert engine.calls[0].manifest_id == "manifest_e2e"


def test_real_guard_synthetic_fs_watchdog_expiry_keeps_unknown_termination(tmp_path: Path) -> None:
    """B-04: Real CgroupV2LifecycleGuard on synthetic fs produces watchdog_kill_completed=None -> UNKNOWN_TERMINATION."""
    import io
    import subprocess

    cgroup_root = tmp_path / "sys_fs_cgroup" / "qit_benchmark"
    cgroup_root.mkdir(parents=True, exist_ok=True)
    (cgroup_root / "cgroup.controllers").write_text("memory io pids\n", encoding="utf-8")
    (cgroup_root / "cgroup.subtree_control").write_text("memory\n", encoding="utf-8")
    (cgroup_root / "cgroup.procs").write_text("", encoding="utf-8")

    now = [100.0]

    def fake_time() -> float:
        return now[0]

    class HangingDoubleProcess(SyntheticProcessDoubleContract):
        def __init__(self) -> None:
            self.pid = 54321
            self.returncode: int | None = None
            self.stdin = io.StringIO()

        def poll(self) -> int | None:
            if self.returncode is not None or getattr(self, "killed", False):
                slice_d = cgroup_root / "case_wd_e2e"
                if slice_d.exists():
                    (slice_d / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
                    (slice_d / "cgroup.procs").write_text("", encoding="utf-8")
            return self.returncode
            self.returncode = -signal.SIGKILL
            slice_d = cgroup_root / "case_wd_e2e"
            (slice_d / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
            (slice_d / "cgroup.procs").write_text("", encoding="utf-8")

        def wait(self, timeout: float | None = None) -> int:
            if self.returncode is None:
                self.returncode = -signal.SIGKILL
            return self.returncode

        def communicate(self, input: str | None = None, timeout: float | None = None) -> tuple[str, str]:
            now[0] += 32.5
            raise subprocess.TimeoutExpired(cmd=["worker"], timeout=32.0, output="", stderr="")

    cfg = CgroupGuardConfig(
        cgroup_root=cgroup_root,
        startup_timeout_s=5.0,
        watchdog_timeout_s=32.0,
        kill_timeout_s=2.0,
        require_spawn_intent=False,
        enforce_cgroup2=False,
    )
    guard_inst = CgroupV2LifecycleGuard(
        config=cfg,
        time_provider=fake_time,
        delegation_verifier=lambda p: True,
        rss_sampler=lambda s, p: 250_000_000,
    )
    test_proc = HangingDoubleProcess()

    def fake_spawn(*args: object, **kwargs: object) -> HangingDoubleProcess:
        slice_d = cgroup_root / "case_wd_e2e"
        slice_d.mkdir(parents=True, exist_ok=True)
        (slice_d / "cgroup.events").write_text("populated 1\n", encoding="utf-8")
        (slice_d / "cgroup.procs").write_text(f"{test_proc.pid}\n", encoding="utf-8")
        (slice_d / "cgroup.kill").write_text("0\n", encoding="utf-8")
        (slice_d / "memory.events").write_text("oom 0\noom_kill 0\n", encoding="utf-8")
        (slice_d / "memory.max").write_text("1073741824\n", encoding="utf-8")
        (slice_d / "memory.swap.max").write_text("0\n", encoding="utf-8")
        return test_proc

    guard_inst.spawn_dormant_worker = fake_spawn  # type: ignore[assignment]

    engine = RecordingEngine()
    result = execute_guarded_case(
        case_id="wd_e2e",
        manifest_id="manifest_e2e",
        rss_peak_bytes=250_000_000,
        oracle=OracleEvidence(oracle_evaluated=False),
        guard=guard_inst,
        engine=engine,
    )

    assert len(engine.calls) == 1
    assert engine.calls[0].watchdog.watchdog_triggered is True
    assert engine.calls[0].watchdog.watchdog_kill_completed is True
    assert engine.calls[0].watchdog.reap_confirmed_after_watchdog is True
    assert engine.calls[0].causality.proven_mechanism == "UNKNOWN"
    assert result.status == TerminalStatus.TIMEOUT
    assert result.sub_status == SubStatus.WATCHDOG_KILLED
    assert result.termination_reason == TerminationReason.UNKNOWN_TERMINATION
    assert result.resource_violation == ResourceViolation.WATCHDOG_TIMEOUT_EXCEEDED


def test_real_guard_synthetic_fs_cleanup_failure_produces_cleanup_failed(tmp_path: Path) -> None:
    """B-03: Real CgroupV2LifecycleGuard cleanup failure (populated=1) produces FAILED/CLEANUP_FAILED."""
    import io

    cgroup_root = tmp_path / "sys_fs_cgroup" / "qit_benchmark"
    cgroup_root.mkdir(parents=True, exist_ok=True)
    (cgroup_root / "cgroup.controllers").write_text("memory io pids\n", encoding="utf-8")
    (cgroup_root / "cgroup.subtree_control").write_text("memory\n", encoding="utf-8")
    (cgroup_root / "cgroup.procs").write_text("", encoding="utf-8")

    now = [200.0]

    def fake_time() -> float:
        now[0] += 0.5
        return now[0]

    class StuckGrandchildProcess(SyntheticProcessDoubleContract):
        def __init__(self, stdout_payload: str) -> None:
            self.pid = 67890
            self.returncode: int | None = None
            self._stdout_payload = stdout_payload
            self.stdin = io.StringIO()

        def poll(self) -> int | None:
            return self.returncode

        def wait(self, timeout: float | None = None) -> int:
            if self.returncode is None:
                self.returncode = 0
            return self.returncode

        def communicate(self, input: str | None = None, timeout: float | None = None) -> tuple[str, str]:
            self.returncode = 0
            # Leave populated 1 so verify_cgroup_empty fails!
            return self._stdout_payload, ""

    cfg = CgroupGuardConfig(
        cgroup_root=cgroup_root,
        startup_timeout_s=5.0,
        kill_timeout_s=0.1,
        require_spawn_intent=False,
        enforce_cgroup2=False,
    )
    guard_inst = CgroupV2LifecycleGuard(
        config=cfg,
        time_provider=fake_time,
        delegation_verifier=lambda p: True,
        rss_sampler=lambda s, p: 150_000_000,
    )
    test_proc = StuckGrandchildProcess(ipc(case_id="case_cleanup_e2e", manifest_id="manifest_e2e"))

    def fake_spawn(*args: object, **kwargs: object) -> StuckGrandchildProcess:
        slice_d = cgroup_root / "case_cleanup_e2e"
        slice_d.mkdir(parents=True, exist_ok=True)
        (slice_d / "cgroup.events").write_text("populated 1\n", encoding="utf-8")
        (slice_d / "cgroup.procs").write_text(f"{test_proc.pid}\n", encoding="utf-8")
        (slice_d / "memory.events").write_text("oom 0\noom_kill 0\n", encoding="utf-8")
        (slice_d / "memory.max").write_text("1073741824\n", encoding="utf-8")
        (slice_d / "memory.swap.max").write_text("0\n", encoding="utf-8")
        return test_proc

    guard_inst.spawn_dormant_worker = fake_spawn  # type: ignore[assignment]

    engine = RecordingEngine()
    result = execute_guarded_case(
        case_id="case_cleanup_e2e",
        manifest_id="manifest_e2e",
        rss_peak_bytes=150_000_000,
        oracle=oracle(),
        guard=guard_inst,
        engine=engine,
    )

    assert len(engine.calls) == 1
    assert engine.calls[0].infrastructure.cleanup_failed is True
    assert engine.calls[0].exit_evidence.reaped is True
    assert result.status == TerminalStatus.FAILED
    assert result.sub_status == SubStatus.CLEANUP_FAILED
    assert result.termination_reason == TerminationReason.EXIT_ZERO
    assert "populated != 0" in (result.error_message or "")


# --- TASK-04A: Watchdog Causality & Runner Consistency Tests ---


def test_task04a_popen_kill_fallback_uncertainty_produces_unknown_termination() -> None:
    """TASK-04A.2: Popen.kill fallback (watchdog_kill_request_accepted=None, completed=None) -> UNKNOWN_TERMINATION."""
    engine = RecordingEngine()
    g = guard(
        success=False,
        exit_code=-signal.SIGKILL,
        stdout_text="",
        stage_reached=LifecycleStage.CLEANED_UP,
        error_message="Watchdog timeout exceeded (32.0s)",
        worker_alive_at_deadline=True,
        watchdog_triggered=True,
        watchdog_kill_request_accepted=None,
        watchdog_kill_completed=None,
        reap_confirmed_after_watchdog=True,
        exit_occurred_prior_to_watchdog=False,
    )
    decision = run(g, engine)
    assert len(engine.calls) == 1
    assert engine.calls[0].watchdog.watchdog_kill_completed is True
    assert engine.calls[0].causality.proven_mechanism == "UNKNOWN"
    assert decision.status is TerminalStatus.TIMEOUT
    assert decision.sub_status is SubStatus.WATCHDOG_KILLED
    assert decision.resource_violation is ResourceViolation.WATCHDOG_TIMEOUT_EXCEEDED
    assert decision.termination_reason is TerminationReason.UNKNOWN_TERMINATION


@pytest.mark.parametrize("natural_code", [0, 1])
def test_task04a_natural_exit_after_deadline_never_produces_sigkill_watchdog(natural_code: int) -> None:
    """TASK-04A.4: Exit code 0 or 1 after watchdog deadline never produces SIGKILL_WATCHDOG or WATCHDOG_KILLED."""
    engine = RecordingEngine()
    g = guard(
        success=False,
        exit_code=natural_code,
        stdout_text=ipc(c4_duration_ns=30_500_000_000) if natural_code == 0 else "",
        stage_reached=LifecycleStage.CLEANED_UP,
        error_message="Watchdog timeout exceeded (32.0s)",
        wall_duration_s=32.0,
        worker_alive_at_deadline=True,
        watchdog_triggered=True,
        watchdog_kill_request_accepted=True,
        watchdog_kill_completed=False,
        reap_confirmed_after_watchdog=True,
        exit_occurred_prior_to_watchdog=False,
        t_reap_confirmed=133.0,
    )
    decision = run(g, engine)
    assert len(engine.calls) == 1
    inp = engine.calls[0]
    assert inp.watchdog.watchdog_triggered is True
    assert inp.watchdog.watchdog_kill_completed is False
    assert inp.causality.causality_established is False
    assert inp.causality.proven_mechanism is None
    assert decision.termination_reason is not TerminationReason.SIGKILL_WATCHDOG
    assert decision.sub_status is not SubStatus.WATCHDOG_KILLED
    if natural_code == 0:
        assert decision.status is TerminalStatus.TIMEOUT
        assert decision.sub_status is SubStatus.TIMEOUT_POLICY_EXCEEDED
        assert decision.termination_reason is TerminationReason.EXIT_ZERO
    else:
        assert decision.status is TerminalStatus.FAILED
        assert decision.sub_status is SubStatus.WORKER_ABNORMAL_EXIT
        assert decision.termination_reason is TerminationReason.EXIT_NONZERO


def test_task04a_independent_sigkill_before_kill_request_never_produces_watchdog_killed() -> None:
    """TASK-04A.5: Independent SIGKILL prior to kill request (accepted=False, completed=False) is not WATCHDOG_KILLED."""
    engine = RecordingEngine()
    g = guard(
        success=False,
        exit_code=-signal.SIGKILL,
        stdout_text="",
        stage_reached=LifecycleStage.CLEANED_UP,
        error_message="Watchdog timeout exceeded (32.0s)",
        wall_duration_s=29.5,
        worker_alive_at_deadline=True,
        watchdog_triggered=True,
        watchdog_kill_request_accepted=False,
        watchdog_kill_completed=False,
        reap_confirmed_after_watchdog=True,
        exit_occurred_prior_to_watchdog=False,
    )
    decision = run(g, engine)
    assert len(engine.calls) == 1
    assert engine.calls[0].watchdog.watchdog_kill_completed is False
    assert engine.calls[0].causality.causality_established is False
    assert decision.termination_reason is TerminationReason.WORKER_CRASH_SIGNAL
    assert decision.sub_status is SubStatus.WORKER_CRASHED
    assert decision.status is TerminalStatus.FAILED


@pytest.mark.parametrize(
    "contradiction",
    [
        {"exit_code": 0, "stdout_text": ipc(c4_duration_ns=30_500_000_000)},
        {"exit_code": 1},
        {"exit_code": -signal.SIGTERM},
        {"exit_code": None, "reap_confirmed_after_watchdog": False},
        {"watchdog_kill_request_accepted": False},
        {"watchdog_kill_request_accepted": None},
        {"reap_confirmed_after_watchdog": False},
        {"exit_occurred_prior_to_watchdog": True},
        {"exit_occurred_prior_to_watchdog": None},
        {"oom_delta": 1, "oom_kill_delta": 1},
        {"watchdog_triggered": False, "worker_alive_at_deadline": False},
    ],
)
def test_task04a_contradictory_watchdog_kill_completed_true_rejected(
    contradiction: dict[str, object]
) -> None:
    """TASK-04A.7: Contradictory watchdog_kill_completed=True evidence fails closed before engine.decide."""
    engine = RecordingEngine()
    base = dict(
        success=False,
        exit_code=-signal.SIGKILL,
        stdout_text="",
        stage_reached=LifecycleStage.CLEANED_UP,
        error_message="Watchdog timeout",
        worker_alive_at_deadline=True,
        watchdog_triggered=True,
        watchdog_kill_request_accepted=True,
        watchdog_kill_completed=True,
        reap_confirmed_after_watchdog=True,
        exit_occurred_prior_to_watchdog=False,
    )
    base.update(contradiction)
    with pytest.raises(GuardedCaseRunnerError):
        run(guard(**base), engine)
    assert engine.calls == []


@pytest.mark.parametrize(
    "invalid_combo",
    [
        # Non-SIGKILL exit with watchdog_kill_completed=None
        {
            "exit_code": 0,
            "stdout_text": ipc(c4_duration_ns=30_500_000_000),
            "watchdog_kill_completed": None,
        },
        {
            "exit_code": 1,
            "watchdog_kill_completed": None,
        },
        # Rejected kill request with watchdog_kill_completed=None
        {
            "watchdog_kill_request_accepted": False,
            "watchdog_kill_completed": None,
        },
        # Watchdog triggered with exit_occurred_prior_to_watchdog=True
        {
            "exit_occurred_prior_to_watchdog": True,
            "watchdog_kill_completed": None,
        },
    ],
)
def test_task04a_contradictory_watchdog_intermediate_states_rejected(
    invalid_combo: dict[str, object]
) -> None:
    """TASK-04A.7b: Contradictory intermediate watchdog evidence states fail closed."""
    engine = RecordingEngine()
    base = dict(
        success=False,
        exit_code=-signal.SIGKILL,
        stdout_text="",
        stage_reached=LifecycleStage.CLEANED_UP,
        error_message="Watchdog timeout",
        worker_alive_at_deadline=True,
        watchdog_triggered=True,
        watchdog_kill_request_accepted=True,
        watchdog_kill_completed=None,
        reap_confirmed_after_watchdog=True,
        exit_occurred_prior_to_watchdog=False,
    )
    base.update(invalid_combo)
    with pytest.raises(GuardedCaseRunnerError):
        run(guard(**base), engine)
    assert engine.calls == []


def test_task04a_s07_real_guard_synthetic_fs_passive_stall_and_watchdog(tmp_path: Path) -> None:
    """TASK-04A.8: End-to-end S-07 regression with real CgroupV2LifecycleGuard (oom_delta=1, oom_kill_delta=0)."""
    import io
    import subprocess

    cgroup_root = tmp_path / "sys_fs_cgroup" / "qit_benchmark"
    cgroup_root.mkdir(parents=True, exist_ok=True)
    (cgroup_root / "cgroup.controllers").write_text("memory io pids\n", encoding="utf-8")
    (cgroup_root / "cgroup.subtree_control").write_text("memory\n", encoding="utf-8")
    (cgroup_root / "cgroup.procs").write_text("", encoding="utf-8")

    now = [100.0]

    def fake_time() -> float:
        return now[0]

    class StalledHangingProcess(SyntheticProcessDoubleContract):
        def __init__(self) -> None:
            self.pid = 54322
            self.returncode: int | None = None
            self.stdin = io.StringIO()

        def poll(self) -> int | None:
            if self.returncode is not None or getattr(self, "killed", False):
                slice_d = cgroup_root / "case_s07_e2e"
                if slice_d.exists():
                    (slice_d / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
                    (slice_d / "cgroup.procs").write_text("", encoding="utf-8")
            return self.returncode

        def wait(self, timeout: float | None = None) -> int:
            if self.returncode is None:
                self.returncode = -signal.SIGKILL
            return self.returncode

        def communicate(self, input: str | None = None, timeout: float | None = None) -> tuple[str, str]:
            slice_d = cgroup_root / "case_s07_e2e"
            (slice_d / "memory.events").write_text("oom 1\noom_kill 0\n", encoding="utf-8")
            now[0] += 32.5
            raise subprocess.TimeoutExpired(cmd=["worker"], timeout=32.0, output="", stderr="")

    cfg = CgroupGuardConfig(
        cgroup_root=cgroup_root,
        startup_timeout_s=5.0,
        watchdog_timeout_s=32.0,
        kill_timeout_s=2.0,
        require_spawn_intent=False,
        enforce_cgroup2=False,
    )
    guard_inst = CgroupV2LifecycleGuard(
        config=cfg,
        time_provider=fake_time,
        delegation_verifier=lambda p: True,
        rss_sampler=lambda s, p: 800_000_000,
    )
    test_proc = StalledHangingProcess()

    def fake_spawn(*args: object, **kwargs: object) -> StalledHangingProcess:
        slice_d = cgroup_root / "case_s07_e2e"
        slice_d.mkdir(parents=True, exist_ok=True)
        (slice_d / "cgroup.events").write_text("populated 1\n", encoding="utf-8")
        (slice_d / "cgroup.procs").write_text(f"{test_proc.pid}\n", encoding="utf-8")
        (slice_d / "cgroup.kill").write_text("0\n", encoding="utf-8")
        (slice_d / "memory.events").write_text("oom 0\noom_kill 0\n", encoding="utf-8")
        (slice_d / "memory.max").write_text("1073741824\n", encoding="utf-8")
        (slice_d / "memory.swap.max").write_text("0\n", encoding="utf-8")
        return test_proc

    guard_inst.spawn_dormant_worker = fake_spawn  # type: ignore[assignment]

    engine = RecordingEngine()
    result = execute_guarded_case(
        case_id="s07_e2e",
        manifest_id="manifest_e2e",
        rss_peak_bytes=800_000_000,
        oracle=OracleEvidence(oracle_evaluated=False),
        guard=guard_inst,
        engine=engine,
    )

    assert len(engine.calls) == 1
    assert engine.calls[0].watchdog.watchdog_triggered is True
    assert engine.calls[0].watchdog.watchdog_kill_completed is True
    assert engine.calls[0].causality.proven_mechanism == "UNKNOWN"
    assert result.status == TerminalStatus.TIMEOUT
    assert result.sub_status == SubStatus.WATCHDOG_KILLED
    assert result.termination_reason == TerminationReason.UNKNOWN_TERMINATION
    assert result.resource_violation == ResourceViolation.WATCHDOG_TIMEOUT_EXCEEDED
    assert result.oom_delta == 1
    assert result.oom_kill_delta == 0


# --- TASK-04B: Runner Direct Consumption of Guard RSS & Intervention Evidence ---


def test_task04b_runner_consumes_guard_rss_and_proven_intervention_directly() -> None:
    """TASK-04B.11a: Runner consumes guard.rss_peak_bytes and proven rss_kill_completed=True directly without caller injection."""
    # 1. Normal completion using guard.rss_peak_bytes directly (no rss_peak_bytes argument)
    g_ok = guard(
        rss_peak_bytes=420_000_000,
        rss_sample_count=3,
        rss_telemetry_evidence_state="VALID",
        memory_peak_bytes=450_000_000,
        memory_peak_evidence_state="VALID",
    )
    rg_ok = RecordingGuard(g_ok)
    engine_ok = RecordingEngine()
    res_ok = execute_guarded_case(
        case_id="task04b_direct_ok",
        manifest_id="manifest_1",
        oracle=oracle(),
        guard=rg_ok,
        engine=engine_ok,
    )
    assert res_ok.status == TerminalStatus.COMPLETED
    assert res_ok.sub_status == SubStatus.SUCCESS
    assert res_ok.rss_peak_bytes == 420_000_000
    assert engine_ok.calls[0].memory.rss_peak_bytes == 420_000_000

    # Conflicting caller rss_peak_bytes vs guard.rss_peak_bytes fails closed
    with pytest.raises(GuardedCaseRunnerError, match="conflicts with guard.rss_peak_bytes"):
        decide_guarded_case(
            g_ok,
            case_id="task04b_direct_ok",
            manifest_id="manifest_1",
            rss_peak_bytes=999_999,
            oracle=oracle(),
        )

    # 2. Proven supervisor RSS intervention (rss_kill_completed=True) consumed directly from guard (S-05)
    g_s05_proven = guard(
        slice_name="case_s05_proven",
        stdout_text="",
        exit_code=-signal.SIGKILL,
        stage_reached=LifecycleStage.CLEANED_UP,
        success=False,
        error_message="Supervisor RSS limit exceeded",
        t_spawn=100.0,
        t_admitted=100.2,
        t_start=100.5,
        t_exit=112.0,
        t_reap_confirmed=112.0,
        wall_duration_s=11.5,
        oom_delta=1,
        oom_kill_delta=0,
        memory_events_evidence_state="VALID",
        watchdog_triggered=False,
        worker_alive_at_deadline=False,
        exit_occurred_prior_to_watchdog=True,
        rss_peak_bytes=1_073_741_824,
        rss_sample_count=5,
        rss_telemetry_evidence_state="VALID",
        rss_limit_exceeded=True,
        worker_alive_at_rss_limit=True,
        rss_kill_triggered=True,
        t_rss_limit_observed=111.9,
        t_rss_kill_attempted=111.9,
        rss_kill_request_accepted=True,
        reap_confirmed_after_rss_kill=True,
        rss_kill_completed=True,
    )
    rg_s05 = RecordingGuard(g_s05_proven)
    engine_s05 = RecordingEngine()
    res_s05 = execute_guarded_case(
        case_id="s05_proven",
        manifest_id="manifest_1",
        oracle=OracleEvidence(oracle_evaluated=False),
        guard=rg_s05,
        engine=engine_s05,
    )
    assert len(engine_s05.calls) == 1
    assert engine_s05.calls[0].memory.active_rss_intervention is True
    assert engine_s05.calls[0].memory.rss_peak_bytes == 1_073_741_824
    assert engine_s05.calls[0].causality.causality_established is True
    assert engine_s05.calls[0].causality.proven_mechanism == "SUPERVISOR_MEMORY"
    assert res_s05.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert res_s05.sub_status == SubStatus.RSS_CEILING_EXCEEDED
    assert res_s05.termination_reason == TerminationReason.SIGKILL_SUPERVISOR_MEMORY
    assert res_s05.resource_violation == ResourceViolation.MEMORY_LIMIT_RSS_PEAK


def test_task04b_runner_missing_or_invalid_rss_and_memory_peak_never_zero() -> None:
    """TASK-04B.2c: Runner rejects missing RSS without fabricating 0 and routes INVALID RSS/memory.peak to RESOURCE_GUARD_INTEGRITY_ERROR."""
    # 1. INVALID RSS telemetry routes to FAILED / RESOURCE_GUARD_INTEGRITY_ERROR
    g_bad_rss = guard(
        success=False,
        exit_code=-signal.SIGKILL,
        stdout_text="",
        stage_reached=LifecycleStage.FAILED,
        error_message="Malformed statm",
        rss_peak_bytes=None,
        rss_telemetry_evidence_state="INVALID",
        rss_telemetry_integrity_error="Malformed statm content",
    )
    res_bad_rss = decide_guarded_case(
        g_bad_rss,
        case_id="c_bad_rss",
        manifest_id="m1",
        oracle=OracleEvidence(oracle_evaluated=False),
    )
    assert res_bad_rss.status == TerminalStatus.FAILED
    assert res_bad_rss.sub_status == SubStatus.RESOURCE_GUARD_INTEGRITY_ERROR
    assert res_bad_rss.termination_reason == TerminationReason.WORKER_CRASH_SIGNAL
    assert res_bad_rss.resource_violation == ResourceViolation.NONE
    assert res_bad_rss.rss_peak_bytes is None
    assert "Malformed statm content" in (res_bad_rss.error_message or "")

    # 2. INVALID memory.peak telemetry routes to FAILED / RESOURCE_GUARD_INTEGRITY_ERROR
    g_bad_peak = guard(
        success=False,
        exit_code=0,
        stage_reached=LifecycleStage.FAILED,
        error_message="Invalid value in 'memory.peak'",
        rss_peak_bytes=200_000_000,
        rss_sample_count=1,
        rss_telemetry_evidence_state="VALID",
        memory_peak_bytes=None,
        memory_peak_evidence_state="INVALID",
        memory_peak_integrity_error="Invalid value in 'memory.peak': 'bad'",
    )
    res_bad_peak = decide_guarded_case(
        g_bad_peak,
        case_id="c_bad_peak",
        manifest_id="m1",
        oracle=OracleEvidence(oracle_evaluated=False),
    )
    assert res_bad_peak.status == TerminalStatus.FAILED
    assert res_bad_peak.sub_status == SubStatus.RESOURCE_GUARD_INTEGRITY_ERROR
    assert res_bad_peak.termination_reason == TerminationReason.EXIT_ZERO
    assert res_bad_peak.rss_peak_bytes == 200_000_000
    assert "Invalid value in 'memory.peak'" in (res_bad_peak.error_message or "")


@pytest.mark.parametrize("guard_rss", [None, 1_073_741_824])
def test_task04c_caller_cannot_supply_unavailable_guard_rss(guard_rss: int | None) -> None:
    g_unavailable = guard(
        rss_peak_bytes=guard_rss,
        rss_telemetry_evidence_state="UNAVAILABLE",
        rss_sample_count=0,
    )
    result = decide_guarded_case(
        g_unavailable,
        case_id="rss_unavailable",
        manifest_id="m1",
        oracle=oracle(),
        rss_peak_bytes=1_073_741_824,
    )
    assert result.status is TerminalStatus.FAILED
    assert result.sub_status is SubStatus.RESOURCE_GUARD_INTEGRITY_ERROR
    assert result.resource_violation is ResourceViolation.NONE
    assert result.rss_peak_bytes is None


def test_task04c_runner_s05_unproven_rss_causality_is_blocked(tmp_path: Path) -> None:
    """The guard's unproven RSS kill cannot be assigned an unapproved terminal mapping."""
    import io
    import subprocess

    cgroup_root = tmp_path / "sys_fs_cgroup" / "qit_benchmark"
    cgroup_root.mkdir(parents=True, exist_ok=True)
    (cgroup_root / "cgroup.controllers").write_text("memory io pids\n", encoding="utf-8")
    (cgroup_root / "cgroup.subtree_control").write_text("memory\n", encoding="utf-8")
    (cgroup_root / "cgroup.procs").write_text("", encoding="utf-8")

    now = [100.0]

    class RssBreachingProcess(SyntheticProcessDoubleContract):
        def __init__(self) -> None:
            self.pid = 65432
            self.returncode: int | None = None
            self.stdin = io.StringIO()

        def poll(self) -> int | None:
            if self.returncode is not None or getattr(self, "killed", False):
                slice_d = cgroup_root / "case_s05_e2e"
                if slice_d.exists():
                    (slice_d / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
                    (slice_d / "cgroup.procs").write_text("", encoding="utf-8")
            return self.returncode

        def wait(self, timeout: float | None = None) -> int:
            if self.returncode is None:
                self.returncode = -signal.SIGKILL
            return self.returncode

        def communicate(self, input: str | None = None, timeout: float | None = None) -> tuple[str, str]:
            now[0] += 0.005
            raise subprocess.TimeoutExpired(cmd=["worker"], timeout=timeout or 0.005, output="", stderr="")

    cfg = CgroupGuardConfig(
        cgroup_root=cgroup_root,
        startup_timeout_s=5.0,
        watchdog_timeout_s=32.0,
        kill_timeout_s=2.0,
        rss_poll_interval_s=0.005,
        require_spawn_intent=False,
        enforce_cgroup2=False,
    )
    test_proc = RssBreachingProcess()
    guard_inst = CgroupV2LifecycleGuard(
        config=cfg,
        time_provider=lambda: now[0],
        delegation_verifier=lambda p: True,
        rss_sampler=lambda s, p: 1_073_741_824,
    )

    def fake_spawn(*args: object, **kwargs: object) -> RssBreachingProcess:
        slice_d = cgroup_root / "case_s05_e2e"
        slice_d.mkdir(parents=True, exist_ok=True)
        (slice_d / "cgroup.events").write_text("populated 1\n", encoding="utf-8")
        (slice_d / "cgroup.procs").write_text(f"{test_proc.pid}\n", encoding="utf-8")
        (slice_d / "cgroup.kill").write_text("0\n", encoding="utf-8")
        (slice_d / "memory.events").write_text("oom 1\noom_kill 0\n", encoding="utf-8")
        (slice_d / "memory.max").write_text("1073741824\n", encoding="utf-8")
        (slice_d / "memory.swap.max").write_text("0\n", encoding="utf-8")
        return test_proc

    guard_inst.spawn_dormant_worker = fake_spawn  # type: ignore[assignment]

    res = execute_guarded_case(
        case_id="s05_e2e",
        manifest_id="manifest_e2e",
        oracle=OracleEvidence(oracle_evaluated=False),
        guard=guard_inst,
    )
    assert res.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert res.sub_status is None
    assert res.termination_reason == TerminationReason.UNKNOWN_TERMINATION
    assert res.resource_violation == ResourceViolation.MEMORY_LIMIT_RSS_PEAK


@pytest.mark.parametrize("exit_code_val,expected_reason", [
    (0, TerminationReason.EXIT_ZERO),
    (1, TerminationReason.EXIT_NONZERO),
    (-signal.SIGKILL, TerminationReason.UNKNOWN_TERMINATION),
])
def test_task04c_runner_rss_breach_with_completed_false_or_none(
    exit_code_val: int,
    expected_reason: TerminationReason,
) -> None:
    """An attempted RSS kill that did not end the worker preserves the observed exit (A2 or A1.b)."""
    g_false = guard(
        success=False,
        exit_code=exit_code_val,
        stdout_text=ipc() if exit_code_val == 0 else "",
        stage_reached=LifecycleStage.CLEANED_UP,
        error_message="Supervisor RSS limit exceeded",
        t_exit=105.0,
        t_reap_confirmed=105.0,
        watchdog_triggered=False,
        worker_alive_at_deadline=False,
        exit_occurred_prior_to_watchdog=True,
        rss_peak_bytes=1_073_741_824,
        rss_sample_count=2,
        rss_telemetry_evidence_state="VALID",
        rss_limit_exceeded=True,
        worker_alive_at_rss_limit=True,
        rss_kill_triggered=True,
        t_rss_limit_observed=104.9,
        t_rss_kill_attempted=104.9,
        rss_kill_request_accepted=True,
        reap_confirmed_after_rss_kill=True,
        rss_kill_completed=False if exit_code_val != -signal.SIGKILL else None,
    )
    res = decide_guarded_case(
        g_false,
        case_id="c_rss_false",
        manifest_id="m1",
        oracle=oracle() if exit_code_val == 0 else OracleEvidence(oracle_evaluated=False),
        active_rss_intervention=True,
    )
    assert res.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert res.sub_status is None
    assert res.termination_reason == expected_reason
    assert res.resource_violation == ResourceViolation.MEMORY_LIMIT_RSS_PEAK


def test_task04c_runner_rss_intervention_overlapping_oom_kill_is_scenario_a3() -> None:
    """Scenario A3: RSS and OOM overlap routes to MEMORY_LIMIT_EXCEEDED/UNKNOWN_TERMINATION/MEMORY_LIMIT_CGROUP_OOM_KILL."""
    g_overlap = guard(
        success=False,
        exit_code=-signal.SIGKILL,
        stdout_text="",
        stage_reached=LifecycleStage.CLEANED_UP,
        error_message="Supervisor RSS limit exceeded",
        t_exit=105.0,
        t_reap_confirmed=105.0,
        oom_delta=1,
        oom_kill_delta=1,
        memory_events_evidence_state="VALID",
        watchdog_triggered=False,
        worker_alive_at_deadline=False,
        exit_occurred_prior_to_watchdog=True,
        rss_peak_bytes=1_073_741_824,
        rss_sample_count=2,
        rss_telemetry_evidence_state="VALID",
        rss_limit_exceeded=True,
        worker_alive_at_rss_limit=True,
        rss_kill_triggered=True,
        t_rss_limit_observed=104.9,
        t_rss_kill_attempted=104.9,
        rss_kill_request_accepted=True,
        reap_confirmed_after_rss_kill=True,
        rss_kill_completed=None,
    )
    res = decide_guarded_case(
        g_overlap,
        case_id="c_rss_oom_overlap",
        manifest_id="m1",
        oracle=OracleEvidence(oracle_evaluated=False),
    )
    assert res.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert res.sub_status is None
    assert res.termination_reason == TerminationReason.UNKNOWN_TERMINATION
    assert res.resource_violation == ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL


def test_runner_scenario_a2_no_proactive_kill_variant_a21() -> None:
    """Scenario A2 (Variant A2.1): RSS ceiling breached, worker exited 0 before kill attempt."""
    g_a21 = guard(
        success=False,
        exit_code=0,
        stdout_text=ipc(case_id="c_a21", manifest_id="m1"),
        stage_reached=LifecycleStage.CLEANED_UP,
        error_message="Supervisor RSS limit exceeded",
        t_exit=105.0,
        t_reap_confirmed=105.0,
        watchdog_triggered=False,
        worker_alive_at_deadline=False,
        exit_occurred_prior_to_watchdog=True,
        rss_peak_bytes=1_073_741_824,
        rss_sample_count=1,
        rss_telemetry_evidence_state="VALID",
        rss_limit_exceeded=True,
        worker_alive_at_rss_limit=True,
        rss_kill_triggered=False,
        t_rss_kill_attempted=None,
        rss_kill_completed=False,
    )
    res = decide_guarded_case(
        g_a21,
        case_id="c_a21",
        manifest_id="m1",
        oracle=oracle(),
        rss_peak_bytes=1_073_741_824,
    )
    assert res.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert res.sub_status is None
    assert res.termination_reason == TerminationReason.EXIT_ZERO
    assert res.resource_violation == ResourceViolation.MEMORY_LIMIT_RSS_PEAK


def test_runner_scenario_b2_oom_watchdog_overlap() -> None:
    """Scenario B2: OOM + watchdog overlap routes to MEMORY_LIMIT_EXCEEDED / UNKNOWN_TERMINATION."""
    g_b2 = guard(
        success=False,
        exit_code=-signal.SIGKILL,
        stdout_text="",
        stage_reached=LifecycleStage.CLEANED_UP,
        error_message="Watchdog timeout exceeded",
        t_exit=132.5,
        t_reap_confirmed=132.5,
        oom_delta=1,
        oom_kill_delta=1,
        memory_events_evidence_state="VALID",
        watchdog_triggered=True,
        worker_alive_at_deadline=True,
        watchdog_kill_request_accepted=True,
        watchdog_kill_completed=None,
        reap_confirmed_after_watchdog=True,
        exit_occurred_prior_to_watchdog=False,
        rss_peak_bytes=500_000_000,
    )
    res = decide_guarded_case(
        g_b2,
        case_id="c_b2",
        manifest_id="m1",
        oracle=OracleEvidence(oracle_evaluated=False),
    )
    assert res.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert res.sub_status is None
    assert res.termination_reason == TerminationReason.UNKNOWN_TERMINATION
    assert res.resource_violation == ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL


def test_runner_scenario_b5_oom_counter_exit_zero() -> None:
    """Scenario B5: OOM counter increase while primary worker completes with exit code 0."""
    g_b5 = guard(
        success=False,
        exit_code=0,
        stdout_text=ipc(case_id="c_b5", manifest_id="m1"),
        stage_reached=LifecycleStage.CLEANED_UP,
        error_message=None,
        t_exit=105.0,
        t_reap_confirmed=105.0,
        oom_delta=1,
        oom_kill_delta=1,
        memory_events_evidence_state="VALID",
        watchdog_triggered=False,
        worker_alive_at_deadline=False,
        exit_occurred_prior_to_watchdog=True,
        rss_peak_bytes=500_000_000,
    )
    res = decide_guarded_case(
        g_b5,
        case_id="c_b5",
        manifest_id="m1",
        oracle=oracle(),
    )
    assert res.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert res.sub_status is None
    assert res.termination_reason == TerminationReason.EXIT_ZERO
    assert res.resource_violation == ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL


def test_runner_scenario_b6a_oom_counter_exit_nonzero() -> None:
    """Scenario B6a: OOM counter increase while primary worker exits with code > 0."""
    g_b6a = guard(
        success=False,
        exit_code=1,
        stdout_text="",
        stage_reached=LifecycleStage.CLEANED_UP,
        error_message="Worker exited with non-zero code 1",
        t_exit=105.0,
        t_reap_confirmed=105.0,
        oom_delta=1,
        oom_kill_delta=1,
        memory_events_evidence_state="VALID",
        watchdog_triggered=False,
        worker_alive_at_deadline=False,
        exit_occurred_prior_to_watchdog=True,
        rss_peak_bytes=500_000_000,
    )
    res = decide_guarded_case(
        g_b6a,
        case_id="c_b6a",
        manifest_id="m1",
        oracle=OracleEvidence(oracle_evaluated=False),
    )
    assert res.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert res.sub_status is None
    assert res.termination_reason == TerminationReason.EXIT_NONZERO
    assert res.resource_violation == ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL


@pytest.mark.parametrize("sig,exit_val", [
    (11, -11),  # SIGSEGV
    (7, -7),    # SIGBUS
    (6, -6),    # SIGABRT
    (4, -4),    # SIGILL
])
def test_runner_scenario_b6b_oom_counter_crash_signal(sig: int, exit_val: int) -> None:
    """Scenario B6b: OOM counter increase with worker crash signal other than SIGKILL."""
    g_b6b = guard(
        success=False,
        exit_code=exit_val,
        stdout_text="",
        stage_reached=LifecycleStage.CLEANED_UP,
        error_message=f"Worker killed by signal {sig}",
        t_exit=105.0,
        t_reap_confirmed=105.0,
        oom_delta=1,
        oom_kill_delta=1,
        memory_events_evidence_state="VALID",
        watchdog_triggered=False,
        worker_alive_at_deadline=False,
        exit_occurred_prior_to_watchdog=True,
        rss_peak_bytes=500_000_000,
    )
    res = decide_guarded_case(
        g_b6b,
        case_id="c_b6b",
        manifest_id="m1",
        oracle=OracleEvidence(oracle_evaluated=False),
    )
    assert res.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert res.sub_status is None
    assert res.termination_reason == TerminationReason.WORKER_CRASH_SIGNAL
    assert res.resource_violation == ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL


def test_runner_regression_sigkill_never_misclassified_as_b6b() -> None:
    """Regression 1: SIGKILL is not misclassified as B6b crash signal in runner."""
    g_sigkill = guard(
        success=False,
        exit_code=-signal.SIGKILL,
        stdout_text="",
        stage_reached=LifecycleStage.CLEANED_UP,
        t_exit=105.0,
        t_reap_confirmed=105.0,
        oom_kill_delta=1,
        memory_events_evidence_state="VALID",
        watchdog_triggered=False,
        worker_alive_at_deadline=False,
        rss_peak_bytes=500_000_000,
    )
    res = decide_guarded_case(
        g_sigkill,
        case_id="c_sigkill",
        manifest_id="m1",
        oracle=OracleEvidence(oracle_evaluated=False),
    )
    assert res.termination_reason != TerminationReason.WORKER_CRASH_SIGNAL
    assert res.termination_reason == TerminationReason.UNKNOWN_TERMINATION  # B3



def test_task04b_runner_simultaneous_rss_and_watchdog_deadline_routes_to_watchdog() -> None:
    """TASK-04B.9b: Simultaneous RSS >= 1 GiB at T >= T_start + 32.0s routes to TIMEOUT/WATCHDOG_KILLED."""
    g_tie = guard(
        success=False,
        exit_code=-signal.SIGKILL,
        stdout_text="",
        stage_reached=LifecycleStage.CLEANED_UP,
        error_message="Watchdog timeout exceeded (32.0s)",
        t_spawn=100.0,
        t_admitted=100.2,
        t_start=100.5,
        t_exit=132.6,
        t_reap_confirmed=132.6,
        wall_duration_s=32.1,
        oom_delta=0,
        oom_kill_delta=0,
        memory_events_evidence_state="VALID",
        watchdog_triggered=True,
        worker_alive_at_deadline=True,
        watchdog_kill_request_accepted=True,
        watchdog_kill_completed=None,
        reap_confirmed_after_watchdog=True,
        exit_occurred_prior_to_watchdog=False,
        rss_peak_bytes=1_073_741_824,
        rss_sample_count=10,
        rss_telemetry_evidence_state="VALID",
        rss_limit_exceeded=True,
        worker_alive_at_rss_limit=True,
        rss_kill_triggered=False,
        rss_kill_completed=False,
    )
    res = decide_guarded_case(
        g_tie,
        case_id="c_tie",
        manifest_id="m1",
        oracle=OracleEvidence(oracle_evaluated=False),
    )
    assert res.status == TerminalStatus.TIMEOUT
    assert res.sub_status == SubStatus.WATCHDOG_KILLED
    assert res.termination_reason == TerminationReason.UNKNOWN_TERMINATION
    assert res.resource_violation == ResourceViolation.WATCHDOG_TIMEOUT_EXCEEDED
    assert res.rss_peak_bytes == 1_073_741_824


def test_task04b_runner_rss_intervention_reap_or_cleanup_failure_routes_to_cleanup_failed() -> None:
    """TASK-04B.10b: Reap or cleanup failure after RSS intervention routes to FAILED/CLEANUP_FAILED."""
    g_cleanup_fail = guard(
        success=False,
        exit_code=None,
        stdout_text="",
        stage_reached=LifecycleStage.FAILED,
        error_message="Direct child reap could not be confirmed after RSS intervention",
        cleanup_error="Direct child reap could not be confirmed during cleanup",
        t_exit=None,
        oom_delta=0,
        oom_kill_delta=0,
        memory_events_evidence_state="VALID",
        watchdog_triggered=False,
        worker_alive_at_deadline=False,
        exit_occurred_prior_to_watchdog=True,
        rss_peak_bytes=1_073_741_824,
        rss_sample_count=1,
        rss_telemetry_evidence_state="VALID",
        rss_limit_exceeded=True,
        worker_alive_at_rss_limit=True,
        rss_kill_triggered=True,
        t_rss_limit_observed=104.0,
        t_rss_kill_attempted=104.0,
        rss_kill_request_accepted=True,
        reap_confirmed_after_rss_kill=False,
        rss_kill_completed=None,
    )
    res = decide_guarded_case(
        g_cleanup_fail,
        case_id="c_rss_cleanup_fail",
        manifest_id="m1",
        oracle=OracleEvidence(oracle_evaluated=False),
    )
    assert res.status == TerminalStatus.FAILED
    assert res.sub_status == SubStatus.CLEANUP_FAILED
    assert res.termination_reason == TerminationReason.UNKNOWN_TERMINATION
    assert res.resource_violation == ResourceViolation.NONE


def test_neg_caus_01_live_guard_rejects_external_causality_injection() -> None:
    """NEG-CAUS-01: Live execution with real CgroupV2LifecycleGuard strictly rejects caller causality injection."""
    live_guard = CgroupV2LifecycleGuard()
    with pytest.raises(GuardedCaseRunnerError, match="Caller causality injection is strictly forbidden during live host execution"):
        execute_guarded_case(
            case_id="neg_01",
            manifest_id="m1",
            oracle=OracleEvidence(oracle_evaluated=False),
            guard=live_guard,
            causality=CausalityEvidence(causality_established=True, proven_mechanism="KERNEL_OOM"),
        )


def test_neg_caus_02_contradictory_kernel_oom_evidence_rejected() -> None:
    """NEG-CAUS-02: KERNEL_OOM claimed when oom_kill_delta == 0 or non-SIGKILL exit is rejected."""
    g_res = guard(
        exit_code=-signal.SIGKILL,
        stdout_text="",
        success=False,
        oom_kill_delta=0,
        memory_events_evidence_state="VALID",
    )
    with pytest.raises(GuardedCaseRunnerError, match="Contradictory causality evidence: KERNEL_OOM claimed but oom_kill_delta <= 0"):
        decide_synthetic_case_for_test(
            g_res,
            case_id="neg_02",
            manifest_id="m1",
            oracle=OracleEvidence(oracle_evaluated=False),
            synthetic_causality=CausalityEvidence(causality_established=True, proven_mechanism="KERNEL_OOM"),
        )

    g_res_exit0 = guard(
        exit_code=0,
        oom_kill_delta=1,
        memory_events_evidence_state="VALID",
    )
    with pytest.raises(GuardedCaseRunnerError, match="Contradictory causality evidence: KERNEL_OOM claimed but oom_kill_delta <= 0 or exit code not SIGKILL"):
        decide_synthetic_case_for_test(
            g_res_exit0,
            case_id="neg_02b",
            manifest_id="m1",
            oracle=OracleEvidence(oracle_evaluated=False),
            synthetic_causality=CausalityEvidence(causality_established=True, proven_mechanism="KERNEL_OOM"),
        )


def test_neg_caus_03_contradictory_supervisor_memory_evidence_rejected() -> None:
    """NEG-CAUS-03: SUPERVISOR_MEMORY claimed when RSS ceiling not breached (< 1 GiB) or non-SIGKILL exit is rejected."""
    g_res = guard(
        exit_code=-signal.SIGKILL,
        stdout_text="",
        success=False,
        rss_peak_bytes=500_000_000,
        rss_limit_exceeded=False,
        rss_kill_triggered=False,
    )
    with pytest.raises(GuardedCaseRunnerError, match="Contradictory causality evidence: SUPERVISOR_MEMORY claimed but RSS ceiling not breached"):
        decide_synthetic_case_for_test(
            g_res,
            case_id="neg_03",
            manifest_id="m1",
            oracle=OracleEvidence(oracle_evaluated=False),
            synthetic_causality=CausalityEvidence(causality_established=True, proven_mechanism="SUPERVISOR_MEMORY"),
        )


def test_neg_caus_04_contradictory_watchdog_evidence_rejected() -> None:
    """NEG-CAUS-04: WATCHDOG claimed when watchdog not triggered or non-SIGKILL exit is rejected."""
    g_res = guard(
        exit_code=-signal.SIGKILL,
        stdout_text="",
        success=False,
        watchdog_triggered=False,
    )
    with pytest.raises(GuardedCaseRunnerError, match="Contradictory causality evidence: WATCHDOG claimed but watchdog not triggered"):
        decide_synthetic_case_for_test(
            g_res,
            case_id="neg_04",
            manifest_id="m1",
            oracle=OracleEvidence(oracle_evaluated=False),
            synthetic_causality=CausalityEvidence(causality_established=True, proven_mechanism="WATCHDOG"),
        )


def test_neg_caus_05_invalid_proven_mechanism_permutations() -> None:
    """NEG-CAUS-05: Invalid proven_mechanism or unestablished causality with mechanism is rejected."""
    g_res = guard(exit_code=0)
    with pytest.raises(GuardedCaseRunnerError, match="Invalid proven_mechanism: INVALID_CUSTOM_STRING"):
        decide_synthetic_case_for_test(
            g_res,
            case_id="neg_05a",
            manifest_id="m1",
            oracle=OracleEvidence(oracle_evaluated=False),
            synthetic_causality=CausalityEvidence(causality_established=True, proven_mechanism="INVALID_CUSTOM_STRING"),
        )

    with pytest.raises(GuardedCaseRunnerError, match="proven_mechanism must be None when causality_established is False"):
        decide_synthetic_case_for_test(
            g_res,
            case_id="neg_05b",
            manifest_id="m1",
            oracle=OracleEvidence(oracle_evaluated=False),
            synthetic_causality=CausalityEvidence(causality_established=False, proven_mechanism="KERNEL_OOM"),
        )


def test_neg_caus_06_subclassed_live_guard_rejects_causality_injection() -> None:
    """NEG-CAUS-06 (F-02): Subclass of CgroupV2LifecycleGuard running on live host strictly rejects causality injection."""
    class CustomSubclassedGuard(CgroupV2LifecycleGuard):
        pass

    subclassed_guard = CustomSubclassedGuard()
    with pytest.raises(GuardedCaseRunnerError, match="Caller causality injection is strictly forbidden during live host execution"):
        execute_guarded_case(
            case_id="neg_06",
            manifest_id="m1",
            oracle=OracleEvidence(oracle_evaluated=False),
            guard=subclassed_guard,
            causality=CausalityEvidence(causality_established=True, proven_mechanism="KERNEL_OOM"),
        )


def test_neg_caus_07_subclass_overriding_run_guarded_worker_rejects_causality_injection() -> None:
    """NEG-CAUS-07 (F-02): Subclass overriding run_guarded_worker strictly rejects causality injection."""
    class OverridingSubclassGuard(CgroupV2LifecycleGuard):
        def run_guarded_worker(self, *args: Any, **kwargs: Any) -> GuardedExecutionResult:
            return super().run_guarded_worker(*args, **kwargs)

    overriding_guard = OverridingSubclassGuard()
    with pytest.raises(GuardedCaseRunnerError, match="Caller causality injection is strictly forbidden during live host execution"):
        execute_guarded_case(
            case_id="neg_07",
            manifest_id="m1",
            oracle=OracleEvidence(oracle_evaluated=False),
            guard=overriding_guard,
            causality=CausalityEvidence(causality_established=True, proven_mechanism="KERNEL_OOM"),
        )


def test_neg_caus_08_custom_process_factory_live_guard_rejects_causality_injection() -> None:
    """NEG-CAUS-08 (F-03): Live guard with custom process_factory strictly rejects causality injection."""
    live_guard = CgroupV2LifecycleGuard(process_factory=lambda *a, **k: subprocess.Popen(*a, **k))
    with pytest.raises(GuardedCaseRunnerError, match="Caller causality injection is strictly forbidden during live host execution"):
        execute_guarded_case(
            case_id="neg_08",
            manifest_id="m1",
            oracle=OracleEvidence(oracle_evaluated=False),
            guard=live_guard,
            causality=CausalityEvidence(causality_established=True, proven_mechanism="KERNEL_OOM"),
        )


def test_neg_caus_09_decide_guarded_case_rejects_causality_established_true() -> None:
    """NEG-CAUS-09 (F-04): Direct call to decide_guarded_case with causality_established=True is strictly rejected."""
    g_res = guard(
        exit_code=-signal.SIGKILL,
        stdout_text="",
        success=False,
        oom_kill_delta=1,
        memory_events_evidence_state="VALID",
    )
    with pytest.raises(GuardedCaseRunnerError, match="Direct caller causality injection with causality_established=True is strictly forbidden"):
        decide_guarded_case(
            g_res,
            case_id="neg_09",
            manifest_id="m1",
            oracle=OracleEvidence(oracle_evaluated=False),
            causality=CausalityEvidence(causality_established=True, proven_mechanism="KERNEL_OOM"),
        )


def test_neg_caus_10_execute_synthetic_case_for_test_rejects_live_guard() -> None:
    """NEG-CAUS-10 (F-02/F-04): Live CgroupV2LifecycleGuard instances are strictly rejected by execute_synthetic_case_for_test."""
    live_guard = CgroupV2LifecycleGuard()
    with pytest.raises(GuardedCaseRunnerError, match="Live CgroupV2LifecycleGuard instances are strictly forbidden in execute_synthetic_case_for_test"):
        execute_synthetic_case_for_test(
            case_id="neg_10",
            manifest_id="m1",
            oracle=OracleEvidence(oracle_evaluated=False),
            guard=live_guard,
            synthetic_causality=CausalityEvidence(causality_established=True, proven_mechanism="KERNEL_OOM"),
        )


def test_neg_caus_11_decide_guarded_case_accepts_valid_unestablished_causality() -> None:
    """NEG-CAUS-11: decide_guarded_case accepts unestablished causality (causality_established=False, proven_mechanism=None)."""
    g_res = guard(
        exit_code=-signal.SIGKILL,
        stdout_text="",
        success=False,
        oom_kill_delta=1,
        memory_events_evidence_state="VALID",
    )
    res = decide_guarded_case(
        g_res,
        case_id="neg_11",
        manifest_id="m1",
        oracle=OracleEvidence(oracle_evaluated=False),
        causality=CausalityEvidence(causality_established=False, proven_mechanism=None),
    )
    assert res.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert res.termination_reason == TerminationReason.UNKNOWN_TERMINATION



