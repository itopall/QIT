"""Synthetic-only tests for the guarded case evidence bridge."""

from __future__ import annotations

from dataclasses import replace
import json
import signal

import pytest

from experiments.m3.budget_decision_engine import (
    BudgetDecisionInput,
    OracleEvidence,
    PureBudgetDecisionEngine,
    ResourceViolation,
    SubStatus,
    TerminalStatus,
    TerminationReason,
)
from experiments.m3.cgroup_lifecycle_guard import GuardedExecutionResult, LifecycleStage
from experiments.m3.guarded_case_runner import (
    GuardedCaseRunnerError,
    decide_guarded_case,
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
