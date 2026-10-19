"""Unit tests for WP7.1-04A Pure Budget Decision Engine.

Validates the 16 mandatory test scenarios specified under Task QIT-M3-WP7.1-04A-IMPLEMENT-01:
1. Başlangıç süresi tam 5.0 saniye.
2. Başlangıç süresi 5.0 saniyeden büyük.
3. Politika süresi tam 30.0 saniye.
4. Politika süresi 30.0 saniyeden büyük.
5. C4 ile politika timeout.
6. Watchdog eşiği ve yaşam durumu.
7. Watchdog gözlemi olmadan watchdog nedeni üretmeme.
8. Doğrulanmış oom_kill artışı.
9. Tek başına SIGKILL.
10. Tek başına oom artışı.
11. Eksik/geçersiz zorunlu bellek kanıtı.
12. OOM/watchdog belirsiz çakışması: F-01 Seçenek A.
13. Kanıtlanmış nedensellik ile belirsiz nedensellik ayrımı.
14. Yüksek öncelikli bütünlük/altyapı hatasının önceliği.
15. Aynı girdinin aynı kararı üretmesi (determinizm).
16. Sentetik olayların kanıt alanlarının birbirinden bağımsız korunması.

Strict Constraints:
- Zero real subprocess / OS signal execution.
- Zero cgroup filesystem read / write.
- Zero database / solver / network activity.
"""

from __future__ import annotations

import copy
import signal
import pytest

from experiments.m3.budget_decision_engine import (
    BudgetDecisionInput,
    BudgetDecisionResult,
    CausalityEvidence,
    InfrastructureEvidence,
    MEMORY_CEILING_BYTES,
    MemoryEvidence,
    OracleEvidence,
    ProcessExitEvidence,
    PureBudgetDecisionEngine,
    ResourceViolation,
    StartupEvidence,
    SubStatus,
    TerminalStatus,
    TerminationReason,
    TimingEvidence,
    WatchdogEvidence,
    evaluate_budget_decision,
)


@pytest.fixture
def engine() -> PureBudgetDecisionEngine:
    return PureBudgetDecisionEngine()


# ==============================================================================
# 1. Başlangıç süresi tam 5.0 saniye
# ==============================================================================


def test_01_startup_handshake_exactly_5_seconds(engine: PureBudgetDecisionEngine) -> None:
    """T_start - T_spawn == 5.0 s is within boundary and must succeed."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_admitted=101.5, t_start=105.0),
        timing=TimingEvidence(c4_s_override=12.0, c5_s_override=0.1),
        exit_evidence=ProcessExitEvidence(exit_code=0),
        oracle=OracleEvidence(
            oracle_evaluated=True,
            oracle_validation_passed=True,
            is_feasible=1,
            makespan=10,
        ),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.COMPLETED
    assert result.sub_status == SubStatus.SUCCESS
    assert result.resource_violation == ResourceViolation.NONE
    assert result.termination_reason == TerminationReason.EXIT_ZERO


# ==============================================================================
# 2. Başlangıç süresi 5.0 saniyeden büyük
# ==============================================================================


def test_02_startup_handshake_exceeds_5_seconds(engine: PureBudgetDecisionEngine) -> None:
    """T_start - T_spawn > 5.0 s triggers STARTUP_TIMEOUT_EXCEEDED."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_admitted=101.5, t_start=105.0001),
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.FAILED
    assert result.sub_status == SubStatus.RESOURCE_GUARD_INIT_FAILED
    assert result.termination_reason == TerminationReason.SIGKILL_STARTUP_TIMEOUT
    assert result.resource_violation == ResourceViolation.STARTUP_TIMEOUT_EXCEEDED


def test_02b_startup_init_failed_within_5_seconds(engine: PureBudgetDecisionEngine) -> None:
    """Init failure occurring within 5.0 s does NOT assert STARTUP_TIMEOUT_EXCEEDED."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(
            t_spawn=100.0,
            t_admitted=101.0,
            t_start=102.0,
            init_failed=True,
            init_error_message="cgroup limit write error",
        ),
        exit_evidence=ProcessExitEvidence(exit_code=1),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.FAILED
    assert result.sub_status == SubStatus.RESOURCE_GUARD_INIT_FAILED
    assert result.resource_violation == ResourceViolation.NONE
    assert result.termination_reason == TerminationReason.EXIT_NONZERO


# ==============================================================================
# 3. Politika süresi tam 30.0 saniye
# ==============================================================================


def test_03_policy_duration_exactly_30_seconds(engine: PureBudgetDecisionEngine) -> None:
    """C4 == 30.0 s and T_dynamic == 30.0 s are within limit and do NOT timeout."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        timing=TimingEvidence(c4_s_override=30.0, c5_s_override=0.0),
        exit_evidence=ProcessExitEvidence(exit_code=0),
        oracle=OracleEvidence(
            oracle_evaluated=True,
            oracle_validation_passed=True,
            is_feasible=1,
            makespan=15,
        ),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.COMPLETED
    assert result.sub_status == SubStatus.SUCCESS
    assert result.resource_violation == ResourceViolation.NONE


# ==============================================================================
# 4. Politika süresi 30.0 saniyeden büyük (T_dynamic)
# ==============================================================================


def test_04_policy_duration_exceeds_30_seconds_via_tdynamic(
    engine: PureBudgetDecisionEngine,
) -> None:
    """T_dynamic = C4 + C5 > 30.0 s triggers TIMEOUT_POLICY_EXCEEDED."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        timing=TimingEvidence(c4_s_override=29.9, c5_s_override=0.2),  # T_dyn = 30.1s
        exit_evidence=ProcessExitEvidence(exit_code=0),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.TIMEOUT
    assert result.sub_status == SubStatus.TIMEOUT_POLICY_EXCEEDED
    assert result.termination_reason == TerminationReason.EXIT_ZERO
    assert result.resource_violation == ResourceViolation.WALL_TIME_POLICY_EXCEEDED


# ==============================================================================
# 5. C4 ile politika timeout
# ==============================================================================


def test_05_policy_duration_exceeds_30_seconds_via_c4(engine: PureBudgetDecisionEngine) -> None:
    """C4 alone > 30.0 s triggers TIMEOUT_POLICY_EXCEEDED."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        timing=TimingEvidence(c4_duration_ns=30_500_000_000, c5_duration_ns=100_000_000),
        exit_evidence=ProcessExitEvidence(exit_code=0),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.TIMEOUT
    assert result.sub_status == SubStatus.TIMEOUT_POLICY_EXCEEDED
    assert result.resource_violation == ResourceViolation.WALL_TIME_POLICY_EXCEEDED
    assert result.termination_reason == TerminationReason.EXIT_ZERO


# ==============================================================================
# 6. Watchdog eşiği ve yaşam durumu
# ==============================================================================


def test_06_watchdog_threshold_and_liveness(engine: PureBudgetDecisionEngine) -> None:
    """Worker still active at 32.0 s and reaped after watchdog kill -> WATCHDOG_KILLED."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        timing=TimingEvidence(proc_wall_s=32.2),
        watchdog=WatchdogEvidence(
            worker_alive_at_deadline=True,
            watchdog_triggered=True,
            watchdog_kill_completed=True,
            reap_confirmed_after_watchdog=True,
        ),
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.TIMEOUT
    assert result.sub_status == SubStatus.WATCHDOG_KILLED
    assert result.termination_reason == TerminationReason.SIGKILL_WATCHDOG
    assert result.resource_violation == ResourceViolation.WATCHDOG_TIMEOUT_EXCEEDED


# ==============================================================================
# 7. Watchdog gözlemi olmadan watchdog nedeni üretmeme
# ==============================================================================


def test_07_no_watchdog_reason_without_watchdog_observation(
    engine: PureBudgetDecisionEngine,
) -> None:
    """Worker exit before 32s is never relabeled as a watchdog kill, even if proc_wall is near 32s."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        timing=TimingEvidence(c4_s_override=31.0, proc_wall_s=31.8),
        watchdog=WatchdogEvidence(
            worker_alive_at_deadline=False,
            watchdog_triggered=False,
            watchdog_kill_completed=False,
            exit_occurred_prior_to_watchdog=True,
        ),
        exit_evidence=ProcessExitEvidence(exit_code=0),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.TIMEOUT
    assert result.sub_status == SubStatus.TIMEOUT_POLICY_EXCEEDED
    assert result.termination_reason == TerminationReason.EXIT_ZERO
    assert result.resource_violation == ResourceViolation.WALL_TIME_POLICY_EXCEEDED
    assert result.sub_status != SubStatus.WATCHDOG_KILLED
    assert result.termination_reason != TerminationReason.SIGKILL_WATCHDOG


# ==============================================================================
# 8. Doğrulanmış oom_kill artışı
# ==============================================================================


def test_08_verified_oom_kill_delta(engine: PureBudgetDecisionEngine) -> None:
    """Verified oom_kill delta > 0 is direct proof of memory limit breach (M-05)."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        memory=MemoryEvidence(oom_kill_delta=1, oom_delta=2, rss_peak_bytes=1080000000),
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
        causality=CausalityEvidence(causality_established=True, proven_mechanism="KERNEL_OOM"),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert result.sub_status == SubStatus.KERNEL_OOM_KILLED
    assert result.termination_reason == TerminationReason.SIGKILL_KERNEL_OOM
    assert result.resource_violation == ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL
    assert result.oom_kill_delta == 1
    assert result.oom_delta == 2


# ==============================================================================
# 9. Tek başına SIGKILL
# ==============================================================================


def test_09_standalone_sigkill_is_not_oom(engine: PureBudgetDecisionEngine) -> None:
    """SIGKILL alone without oom_kill_delta or supervisor active RSS is NOT memory violation."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        memory=MemoryEvidence(oom_kill_delta=0, oom_delta=0, rss_peak_bytes=400000000),
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.FAILED
    assert result.sub_status == SubStatus.WORKER_CRASHED
    assert result.termination_reason == TerminationReason.WORKER_CRASH_SIGNAL
    assert result.resource_violation == ResourceViolation.NONE


# ==============================================================================
# 10. Tek başına oom artışı
# ==============================================================================


def test_10_standalone_oom_delta_is_not_memory_limit_exceeded(
    engine: PureBudgetDecisionEngine,
) -> None:
    """Allocation stall delta > 0 with oom_kill == 0 and RSS < 1 GiB is NOT MEMORY_LIMIT_EXCEEDED (M-07)."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        memory=MemoryEvidence(oom_kill_delta=0, oom_delta=3, rss_peak_bytes=600000000),
        exit_evidence=ProcessExitEvidence(exit_code=1),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.FAILED
    assert result.sub_status == SubStatus.UNKNOWN_TERMINATION
    assert result.termination_reason == TerminationReason.EXIT_NONZERO
    assert result.resource_violation == ResourceViolation.NONE
    assert result.oom_delta == 3
    assert result.oom_kill_delta == 0


def test_10b_watchdog_with_passive_oom_delta(engine: PureBudgetDecisionEngine) -> None:
    """Watchdog kill with passive allocation stall delta > 0 remains TIMEOUT (M-09)."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        watchdog=WatchdogEvidence(
            worker_alive_at_deadline=True,
            watchdog_triggered=True,
            watchdog_kill_completed=True,
            reap_confirmed_after_watchdog=True,
        ),
        memory=MemoryEvidence(oom_kill_delta=0, oom_delta=5, rss_peak_bytes=900000000),
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.TIMEOUT
    assert result.sub_status == SubStatus.WATCHDOG_KILLED
    assert result.termination_reason == TerminationReason.SIGKILL_WATCHDOG
    assert result.resource_violation == ResourceViolation.WATCHDOG_TIMEOUT_EXCEEDED
    assert result.oom_delta == 5


# ==============================================================================
# 11. Eksik / geçersiz zorunlu bellek kanıtı (Fail-Closed)
# ==============================================================================


def test_11_fail_closed_memory_events_integrity_error(engine: PureBudgetDecisionEngine) -> None:
    """Missing, unreadable, or malformed memory.events triggers RESOURCE_GUARD_INTEGRITY_ERROR."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        memory=MemoryEvidence(
            memory_events_valid=False,
            integrity_error_message="corrupted cgroup file",
        ),
        exit_evidence=ProcessExitEvidence(exit_code=0),
        oracle=OracleEvidence(
            oracle_evaluated=True,
            oracle_validation_passed=True,
            is_feasible=1,
        ),
    )
    result = engine.decide(inp)
    # Precedence 1: integrity fault overrides successful exit!
    assert result.status == TerminalStatus.FAILED
    assert result.sub_status == SubStatus.RESOURCE_GUARD_INTEGRITY_ERROR
    assert result.resource_violation == ResourceViolation.NONE


# ==============================================================================
# 12. OOM / watchdog belirsiz çakışması: F-01 Seçenek A
# ==============================================================================


def test_12_f01_option_a_ambiguous_oom_watchdog_overlap(engine: PureBudgetDecisionEngine) -> None:
    """Ambiguous overlap: oom_kill_delta > 0 overlaps with watchdog without proven causality.

    Strict normative mapping:
    - status = MEMORY_LIMIT_EXCEEDED
    - resource_violation = MEMORY_LIMIT_CGROUP_OOM_KILL
    - termination_reason = UNKNOWN_TERMINATION
    - sub_status: unassigned (None)
    - OOM and watchdog evidence preserved separately
    """
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        timing=TimingEvidence(proc_wall_s=32.1),
        watchdog=WatchdogEvidence(
            worker_alive_at_deadline=True,
            watchdog_triggered=True,
            watchdog_kill_completed=True,
        ),
        memory=MemoryEvidence(oom_kill_delta=1, oom_delta=2, rss_peak_bytes=1050000000),
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
        causality=CausalityEvidence(causality_established=False, proven_mechanism=None),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert result.resource_violation == ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL
    assert result.termination_reason == TerminationReason.UNKNOWN_TERMINATION
    assert result.sub_status is None  # F-01 Option A: No causal sub-status is assigned!
    assert result.oom_kill_delta == 1
    assert result.oom_delta == 2


# ==============================================================================
# 13. Kanıtlanmış nedensellik ile belirsiz nedensellik ayrımı
# ==============================================================================


def test_13_proven_vs_unproven_causality_distinction(engine: PureBudgetDecisionEngine) -> None:
    """When causality IS proven as Kernel OOM, sub_status is KERNEL_OOM_KILLED."""
    inp_proven = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        watchdog=WatchdogEvidence(watchdog_triggered=True),
        memory=MemoryEvidence(oom_kill_delta=1),
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
        causality=CausalityEvidence(causality_established=True, proven_mechanism="KERNEL_OOM"),
    )
    res_proven = engine.decide(inp_proven)
    assert res_proven.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert res_proven.sub_status == SubStatus.KERNEL_OOM_KILLED
    assert res_proven.termination_reason == TerminationReason.SIGKILL_KERNEL_OOM

    inp_unproven = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        watchdog=WatchdogEvidence(watchdog_triggered=True),
        memory=MemoryEvidence(oom_kill_delta=1),
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
        causality=CausalityEvidence(causality_established=False, proven_mechanism=None),
    )
    res_unproven = engine.decide(inp_unproven)
    assert res_unproven.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert res_unproven.sub_status is None
    assert res_unproven.termination_reason == TerminationReason.UNKNOWN_TERMINATION


# ==============================================================================
# 14. Yüksek öncelikli bütünlük/altyapı hatasının önceliği
# ==============================================================================


def test_14_high_priority_infrastructure_precedence(engine: PureBudgetDecisionEngine) -> None:
    """Startup failure takes precedence over later memory violations or timeouts."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=106.0),  # > 5.0 s timeout
        memory=MemoryEvidence(oom_kill_delta=1),               # would be memory violation
        timing=TimingEvidence(c4_s_override=35.0),             # would be policy timeout
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.FAILED
    assert result.sub_status == SubStatus.RESOURCE_GUARD_INIT_FAILED
    assert result.resource_violation == ResourceViolation.STARTUP_TIMEOUT_EXCEEDED
    assert result.termination_reason == TerminationReason.SIGKILL_STARTUP_TIMEOUT


def test_14b_cleanup_failure_precedence(engine: PureBudgetDecisionEngine) -> None:
    """Cleanup failure takes Precedence 1 over feasible solution."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        infrastructure=InfrastructureEvidence(cleanup_failed=True, cleanup_error_message="slice busy"),
        exit_evidence=ProcessExitEvidence(exit_code=0),
        oracle=OracleEvidence(oracle_evaluated=True, oracle_validation_passed=True, is_feasible=1),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.FAILED
    assert result.sub_status == SubStatus.CLEANUP_FAILED
    assert result.resource_violation == ResourceViolation.NONE


# ==============================================================================
# 15. Aynı girdinin aynı kararı üretmesi (Determinizm)
# ==============================================================================


def test_15_pure_engine_determinism(engine: PureBudgetDecisionEngine) -> None:
    """Evaluating identical input 100 times produces identical, immutable results."""
    inp = BudgetDecisionInput(
        case_id="case_det_42",
        manifest_id="manifest_det_42",
        startup=StartupEvidence(t_spawn=100.0, t_start=101.5),
        timing=TimingEvidence(c4_duration_ns=14_200_000_000, c5_duration_ns=100_000_000),
        memory=MemoryEvidence(oom_kill_delta=0, oom_delta=0, rss_peak_bytes=220_000_000),
        exit_evidence=ProcessExitEvidence(exit_code=0),
        oracle=OracleEvidence(
            oracle_evaluated=True,
            oracle_validation_passed=True,
            is_feasible=1,
            makespan=12,
        ),
    )
    first_res = engine.decide(inp)
    for _ in range(100):
        res = engine.decide(inp)
        assert res == first_res
        assert res.to_record_dict() == first_res.to_record_dict()


# ==============================================================================
# 16. Sentetik olayların kanıt alanlarının bağımsız korunması
# ==============================================================================


def test_16_evidence_channels_preserved_orthogonally(engine: PureBudgetDecisionEngine) -> None:
    """Telemetry dictionary preserves oom_delta, oom_kill_delta, and rss_peak_bytes distinctly."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        timing=TimingEvidence(c4_s_override=10.0, c5_s_override=0.1),
        memory=MemoryEvidence(oom_kill_delta=0, oom_delta=7, rss_peak_bytes=524288000),
        exit_evidence=ProcessExitEvidence(exit_code=0),
        oracle=OracleEvidence(oracle_evaluated=True, oracle_validation_passed=True, is_feasible=1),
    )
    res = engine.decide(inp)
    record = res.to_record_dict()
    assert record["oom_delta"] == 7
    assert record["oom_kill_delta"] == 0
    assert record["rss_peak_bytes"] == 524288000
    assert record["resource_violation"] == "NONE"
    assert record["status"] == "COMPLETED"
    assert record["sub_status"] == "SUCCESS"


# ==============================================================================
# 17. Ek Karar Matrisi Kapsamı: M-02 (UNSAT) ve M-06 (Active RSS)
# ==============================================================================


def test_17_certified_infeasibility_unsat(engine: PureBudgetDecisionEngine) -> None:
    """Complete solver exact refutation with valid certificate yields UNSAT (M-02)."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        timing=TimingEvidence(c4_s_override=8.5, c5_s_override=0.1),
        exit_evidence=ProcessExitEvidence(exit_code=0),
        oracle=OracleEvidence(
            oracle_evaluated=True,
            oracle_validation_passed=True,
            is_feasible=0,
            certificate_valid=True,
        ),
    )
    res = engine.decide(inp)
    assert res.status == TerminalStatus.COMPLETED
    assert res.sub_status == SubStatus.UNSAT
    assert res.is_feasible == 0


def test_18_supervisor_active_rss_intervention(engine: PureBudgetDecisionEngine) -> None:
    """Active supervisor RSS ceiling (1 GiB) kill yields RSS_CEILING_EXCEEDED (M-06)."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        memory=MemoryEvidence(
            oom_kill_delta=0,
            oom_delta=1,
            rss_peak_bytes=1073741824,
            active_rss_intervention=True,
        ),
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
        causality=CausalityEvidence(causality_established=True, proven_mechanism="SUPERVISOR_MEMORY"),
    )
    res = engine.decide(inp)
    assert res.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert res.sub_status == SubStatus.RSS_CEILING_EXCEEDED
    assert res.termination_reason == TerminationReason.SIGKILL_SUPERVISOR_MEMORY
    assert res.resource_violation == ResourceViolation.MEMORY_LIMIT_RSS_PEAK


def test_19_oracle_validation_failed_on_exit_zero(engine: PureBudgetDecisionEngine) -> None:
    """Exit code 0 but oracle refutes schedule yields ORACLE_VALIDATION_FAILED (M-13)."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        timing=TimingEvidence(c4_s_override=5.0, c5_s_override=0.1),
        exit_evidence=ProcessExitEvidence(exit_code=0),
        oracle=OracleEvidence(
            oracle_evaluated=True,
            oracle_validation_passed=False,
            is_feasible=0,
            certificate_valid=False,
        ),
    )
    res = engine.decide(inp)
    assert res.status == TerminalStatus.FAILED
    assert res.sub_status == SubStatus.ORACLE_VALIDATION_FAILED
    assert res.termination_reason == TerminationReason.EXIT_ZERO
    assert res.resource_violation == ResourceViolation.NONE


def test_20_convenience_function() -> None:
    """Test module-level evaluate_budget_decision convenience function."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=10.0, t_start=12.0),
        exit_evidence=ProcessExitEvidence(exit_code=0),
        oracle=OracleEvidence(oracle_evaluated=True, oracle_validation_passed=True, is_feasible=1),
    )
    res = evaluate_budget_decision(inp)
    assert res.status == TerminalStatus.COMPLETED
    assert res.sub_status == SubStatus.SUCCESS


# ==============================================================================
# 21. Approved v1.0.2 Scenarios: A1.a through B6b
# ==============================================================================


def test_21_scenario_a1a_proven_supervisor_rss_termination(engine: PureBudgetDecisionEngine) -> None:
    """Scenario A1.a: Proven supervisor RSS termination (SIGKILL_SUPERVISOR_MEMORY)."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        memory=MemoryEvidence(
            oom_kill_delta=0,
            oom_delta=0,
            rss_peak_bytes=1073741824,
            active_rss_intervention=True,
        ),
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
        causality=CausalityEvidence(causality_established=True, proven_mechanism="SUPERVISOR_MEMORY"),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert result.sub_status == SubStatus.RSS_CEILING_EXCEEDED
    assert result.termination_reason == TerminationReason.SIGKILL_SUPERVISOR_MEMORY
    assert result.resource_violation == ResourceViolation.MEMORY_LIMIT_RSS_PEAK


def test_21b_scenario_a1b_unproven_sigkill_after_rss_intervention(engine: PureBudgetDecisionEngine) -> None:
    """Scenario A1.b: Active RSS intervention followed by unproven SIGKILL."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        memory=MemoryEvidence(
            oom_kill_delta=0,
            oom_delta=1,
            rss_peak_bytes=1073741824,
            active_rss_intervention=True,
        ),
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
        causality=CausalityEvidence(causality_established=False, proven_mechanism=None),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert result.sub_status is None
    assert result.termination_reason == TerminationReason.UNKNOWN_TERMINATION
    assert result.resource_violation == ResourceViolation.MEMORY_LIMIT_RSS_PEAK


@pytest.mark.parametrize("active_kill", [False, True])
@pytest.mark.parametrize("exit_code,expected_reason", [
    (0, TerminationReason.EXIT_ZERO),
    (1, TerminationReason.EXIT_NONZERO),
    (42, TerminationReason.EXIT_NONZERO),
])
def test_22_scenario_a2_rss_violation_natural_exit(
    engine: PureBudgetDecisionEngine,
    active_kill: bool,
    exit_code: int,
    expected_reason: TerminationReason,
) -> None:
    """Scenario A2: RSS violation followed by natural worker exit (0 or >0), with or without kill attempt."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        memory=MemoryEvidence(
            oom_kill_delta=0,
            oom_delta=0,
            rss_peak_bytes=1073741824,
            active_rss_intervention=active_kill,
        ),
        watchdog=WatchdogEvidence(watchdog_triggered=False),
        exit_evidence=ProcessExitEvidence(exit_code=exit_code, fatal_signal=None),
        oracle=OracleEvidence(oracle_evaluated=True, oracle_validation_passed=True, is_feasible=1) if exit_code == 0 else OracleEvidence(),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert result.sub_status is None
    assert result.termination_reason == expected_reason
    assert result.resource_violation == ResourceViolation.MEMORY_LIMIT_RSS_PEAK


def test_23_scenario_a3_rss_intervention_oom_overlap(engine: PureBudgetDecisionEngine) -> None:
    """Scenario A3: Active RSS intervention concurrent with kernel OOM counter increment."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        memory=MemoryEvidence(
            oom_kill_delta=1,
            oom_delta=1,
            rss_peak_bytes=1073741824,
            active_rss_intervention=True,
        ),
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
        causality=CausalityEvidence(causality_established=False, proven_mechanism=None),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert result.sub_status is None
    assert result.termination_reason == TerminationReason.UNKNOWN_TERMINATION
    assert result.resource_violation == ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL


def test_24_scenario_b1_proven_kernel_oom_victim(engine: PureBudgetDecisionEngine) -> None:
    """Scenario B1: Independently proven kernel OOM victim."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        memory=MemoryEvidence(oom_kill_delta=1, oom_delta=0, rss_peak_bytes=900_000_000),
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
        causality=CausalityEvidence(causality_established=True, proven_mechanism="KERNEL_OOM"),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert result.sub_status == SubStatus.KERNEL_OOM_KILLED
    assert result.termination_reason == TerminationReason.SIGKILL_KERNEL_OOM
    assert result.resource_violation == ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL


def test_24b_scenario_b2_oom_watchdog_overlap(engine: PureBudgetDecisionEngine) -> None:
    """Scenario B2: OOM + watchdog overlap without causal proof (F-01 Option A)."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        watchdog=WatchdogEvidence(watchdog_triggered=True, worker_alive_at_deadline=True),
        memory=MemoryEvidence(oom_kill_delta=1, oom_delta=1, rss_peak_bytes=500_000_000),
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
        causality=CausalityEvidence(causality_established=False, proven_mechanism=None),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert result.sub_status is None
    assert result.termination_reason == TerminationReason.UNKNOWN_TERMINATION
    assert result.resource_violation == ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL


def test_25_scenario_b3_oom_counter_unproven_sigkill(engine: PureBudgetDecisionEngine) -> None:
    """Scenario B3: OOM counter increase with unproven SIGKILL."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        memory=MemoryEvidence(oom_kill_delta=1, oom_delta=0, rss_peak_bytes=800_000_000),
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
        causality=CausalityEvidence(causality_established=False, proven_mechanism=None),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert result.sub_status is None
    assert result.termination_reason == TerminationReason.UNKNOWN_TERMINATION
    assert result.resource_violation == ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL


def test_26_scenario_b5_oom_counter_exit_zero(engine: PureBudgetDecisionEngine) -> None:
    """Scenario B5: OOM counter increase while primary worker completes with exit code 0."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        memory=MemoryEvidence(oom_kill_delta=1, oom_delta=0, rss_peak_bytes=500_000_000),
        exit_evidence=ProcessExitEvidence(exit_code=0, fatal_signal=None),
        oracle=OracleEvidence(oracle_evaluated=True, oracle_validation_passed=True, is_feasible=1),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert result.sub_status is None
    assert result.termination_reason == TerminationReason.EXIT_ZERO
    assert result.resource_violation == ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL


def test_26b_scenario_b6a_oom_counter_exit_nonzero(engine: PureBudgetDecisionEngine) -> None:
    """Scenario B6a: OOM counter increase while primary worker exits with code > 0."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        memory=MemoryEvidence(oom_kill_delta=1, oom_delta=0, rss_peak_bytes=500_000_000),
        exit_evidence=ProcessExitEvidence(exit_code=1, fatal_signal=None),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert result.sub_status is None
    assert result.termination_reason == TerminationReason.EXIT_NONZERO
    assert result.resource_violation == ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL


@pytest.mark.parametrize("sig,exit_val", [
    (11, -11),  # SIGSEGV
    (7, -7),    # SIGBUS
    (6, -6),    # SIGABRT
    (4, -4),    # SIGILL
])
def test_26c_scenario_b6b_oom_counter_crash_signal(
    engine: PureBudgetDecisionEngine,
    sig: int,
    exit_val: int,
) -> None:
    """Scenario B6b: OOM counter increase with worker crash signal other than SIGKILL."""
    inp = BudgetDecisionInput(
        startup=StartupEvidence(t_spawn=100.0, t_start=101.0),
        memory=MemoryEvidence(oom_kill_delta=1, oom_delta=0, rss_peak_bytes=500_000_000),
        exit_evidence=ProcessExitEvidence(exit_code=exit_val, fatal_signal=sig),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert result.sub_status is None
    assert result.termination_reason == TerminationReason.WORKER_CRASH_SIGNAL
    assert result.resource_violation == ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL


def test_26d_regression_sigkill_never_misclassified_as_b6b(engine: PureBudgetDecisionEngine) -> None:
    """Regression 1: SIGKILL is not misclassified as B6b crash signal."""
    inp = BudgetDecisionInput(
        memory=MemoryEvidence(oom_kill_delta=1),
        exit_evidence=ProcessExitEvidence(exit_code=-9, fatal_signal=9),
    )
    result = engine.decide(inp)
    assert result.termination_reason != TerminationReason.WORKER_CRASH_SIGNAL
    assert result.termination_reason == TerminationReason.UNKNOWN_TERMINATION  # B3


def test_26e_regression_b1_reachable_with_synthetic_proof(engine: PureBudgetDecisionEngine) -> None:
    """Regression 2: B1 remains reachable when valid synthetic kernel proof is provided."""
    inp = BudgetDecisionInput(
        memory=MemoryEvidence(oom_kill_delta=1),
        exit_evidence=ProcessExitEvidence(exit_code=-9, fatal_signal=9),
        causality=CausalityEvidence(causality_established=True, proven_mechanism="KERNEL_OOM"),
    )
    result = engine.decide(inp)
    assert result.sub_status == SubStatus.KERNEL_OOM_KILLED
    assert result.termination_reason == TerminationReason.SIGKILL_KERNEL_OOM


def test_26f_regression_b3_selected_without_kernel_proof(engine: PureBudgetDecisionEngine) -> None:
    """Regression 3: B3 is selected when independent kernel proof is absent."""
    inp = BudgetDecisionInput(
        memory=MemoryEvidence(oom_kill_delta=1),
        exit_evidence=ProcessExitEvidence(exit_code=-9, fatal_signal=9),
        causality=CausalityEvidence(causality_established=False, proven_mechanism=None),
    )
    result = engine.decide(inp)
    assert result.sub_status is None
    assert result.termination_reason == TerminationReason.UNKNOWN_TERMINATION


def test_26g_regression_a2_does_not_fabricate_rss_intervention(engine: PureBudgetDecisionEngine) -> None:
    """Regression 4: A2 does not require active_rss_intervention=True and preserves input."""
    inp = BudgetDecisionInput(
        memory=MemoryEvidence(rss_peak_bytes=1073741824, active_rss_intervention=False),
        watchdog=WatchdogEvidence(watchdog_triggered=False),
        exit_evidence=ProcessExitEvidence(exit_code=0, fatal_signal=None),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert result.sub_status is None
    assert result.termination_reason == TerminationReason.EXIT_ZERO
    assert result.resource_violation == ResourceViolation.MEMORY_LIMIT_RSS_PEAK


@pytest.mark.parametrize("oom_val,active_val", [(1, False), (0, True), (1, True)])
def test_26h_regression_cleanup_failure_overrides_memory_classification(
    engine: PureBudgetDecisionEngine,
    oom_val: int,
    active_val: bool,
) -> None:
    """Regression 5: Cleanup failure (Precedence 1) overrides all memory classifications."""
    inp = BudgetDecisionInput(
        infrastructure=InfrastructureEvidence(cleanup_failed=True, cleanup_error_message="rmdir failed"),
        memory=MemoryEvidence(
            oom_kill_delta=oom_val,
            rss_peak_bytes=1073741824,
            active_rss_intervention=active_val,
        ),
        exit_evidence=ProcessExitEvidence(exit_code=-9, fatal_signal=9),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.FAILED
    assert result.sub_status == SubStatus.CLEANUP_FAILED
    assert result.resource_violation == ResourceViolation.NONE


def test_26i_regression_invalid_telemetry_fails_closed(engine: PureBudgetDecisionEngine) -> None:
    """Regression 6: Invalid telemetry remains fail-closed (Precedence 1)."""
    inp = BudgetDecisionInput(
        memory=MemoryEvidence(
            oom_kill_delta=1,
            memory_events_valid=False,
            integrity_error_message="corrupt memory.events",
        ),
        exit_evidence=ProcessExitEvidence(exit_code=-9, fatal_signal=9),
    )
    result = engine.decide(inp)
    assert result.status == TerminalStatus.FAILED
    assert result.sub_status == SubStatus.RESOURCE_GUARD_INTEGRITY_ERROR
    assert result.resource_violation == ResourceViolation.NONE


def test_26j_regression_watchdog_overlap_precedence_preserved(engine: PureBudgetDecisionEngine) -> None:
    """Regression 7: Watchdog overlap precedence: OOM delta overrides watchdog (B2), but passive RSS does not override watchdog."""
    # OOM + Watchdog -> Precedence 2 MEMORY_LIMIT_EXCEEDED (B2)
    inp_oom_wd = BudgetDecisionInput(
        watchdog=WatchdogEvidence(watchdog_triggered=True, worker_alive_at_deadline=True),
        memory=MemoryEvidence(oom_kill_delta=1),
        exit_evidence=ProcessExitEvidence(exit_code=-9, fatal_signal=9),
    )
    res_oom_wd = engine.decide(inp_oom_wd)
    assert res_oom_wd.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
    assert res_oom_wd.resource_violation == ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL

    # Passive RSS + Watchdog (no active intervention, no OOM) -> TIMEOUT / WATCHDOG_KILLED (M-09)
    inp_rss_wd = BudgetDecisionInput(
        watchdog=WatchdogEvidence(
            watchdog_triggered=True,
            worker_alive_at_deadline=True,
            watchdog_kill_completed=True,
            reap_confirmed_after_watchdog=True,
        ),
        memory=MemoryEvidence(oom_kill_delta=0, rss_peak_bytes=1073741824, active_rss_intervention=False),
        exit_evidence=ProcessExitEvidence(exit_code=-9, fatal_signal=9),
    )
    res_rss_wd = engine.decide(inp_rss_wd)
    assert res_rss_wd.status == TerminalStatus.TIMEOUT
    assert res_rss_wd.sub_status == SubStatus.WATCHDOG_KILLED
    assert res_rss_wd.resource_violation == ResourceViolation.WATCHDOG_TIMEOUT_EXCEEDED


@pytest.mark.parametrize(
    "exit_code,fatal_signal",
    [(0, signal.SIGKILL), (-signal.SIGKILL, signal.SIGTERM),
     (-signal.SIGKILL, None), (None, signal.SIGKILL)],
)
def test_27_inconsistent_or_incomplete_death_evidence_fails_integrity(
    engine: PureBudgetDecisionEngine, exit_code: int | None, fatal_signal: int | None,
) -> None:
    result = engine.decide(BudgetDecisionInput(
        memory=MemoryEvidence(rss_peak_bytes=MEMORY_CEILING_BYTES, active_rss_intervention=True),
        exit_evidence=ProcessExitEvidence(exit_code=exit_code, fatal_signal=fatal_signal),
        causality=CausalityEvidence(causality_established=True, proven_mechanism="SUPERVISOR_MEMORY"),
    ))
    assert result.status is TerminalStatus.FAILED
    assert result.sub_status is SubStatus.RESOURCE_GUARD_INTEGRITY_ERROR
    assert result.termination_reason is TerminationReason.UNKNOWN_TERMINATION


@pytest.mark.parametrize("rss_peak", [MEMORY_CEILING_BYTES - 1, None])
def test_28_active_rss_requires_measured_threshold(
    engine: PureBudgetDecisionEngine, rss_peak: int | None,
) -> None:
    result = engine.decide(BudgetDecisionInput(
        memory=MemoryEvidence(rss_peak_bytes=rss_peak, active_rss_intervention=True),  # type: ignore[arg-type]
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
        causality=CausalityEvidence(causality_established=True, proven_mechanism="SUPERVISOR_MEMORY"),
    ))
    assert result.status is TerminalStatus.FAILED
    assert result.sub_status is SubStatus.RESOURCE_GUARD_INTEGRITY_ERROR
    assert result.termination_reason is TerminationReason.UNKNOWN_TERMINATION


def test_29_neg_caus_contradictory_kernel_oom_fails_integrity(engine: PureBudgetDecisionEngine) -> None:
    """Contradictory KERNEL_OOM causality without verified oom_kill_delta > 0 fails integrity."""
    inp = BudgetDecisionInput(
        memory=MemoryEvidence(oom_kill_delta=0, oom_delta=0),
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
        causality=CausalityEvidence(causality_established=True, proven_mechanism="KERNEL_OOM"),
    )
    res = engine.decide(inp)
    assert res.status == TerminalStatus.FAILED
    assert res.sub_status == SubStatus.RESOURCE_GUARD_INTEGRITY_ERROR
    assert "KERNEL_OOM" in (res.error_message or "")


def test_30_neg_caus_contradictory_supervisor_memory_fails_integrity(engine: PureBudgetDecisionEngine) -> None:
    """Contradictory SUPERVISOR_MEMORY causality without RSS ceiling breach fails integrity."""
    inp = BudgetDecisionInput(
        memory=MemoryEvidence(rss_peak_bytes=500_000_000, active_rss_intervention=False),
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
        causality=CausalityEvidence(causality_established=True, proven_mechanism="SUPERVISOR_MEMORY"),
    )
    res = engine.decide(inp)
    assert res.status == TerminalStatus.FAILED
    assert res.sub_status == SubStatus.RESOURCE_GUARD_INTEGRITY_ERROR
    assert "SUPERVISOR_MEMORY" in (res.error_message or "")


def test_31_neg_caus_contradictory_watchdog_fails_integrity(engine: PureBudgetDecisionEngine) -> None:
    """Contradictory WATCHDOG causality without watchdog_triggered fails integrity."""
    inp = BudgetDecisionInput(
        watchdog=WatchdogEvidence(watchdog_triggered=False),
        exit_evidence=ProcessExitEvidence(exit_code=-signal.SIGKILL, fatal_signal=signal.SIGKILL),
        causality=CausalityEvidence(causality_established=True, proven_mechanism="WATCHDOG"),
    )
    res = engine.decide(inp)
    assert res.status == TerminalStatus.FAILED
    assert res.sub_status == SubStatus.RESOURCE_GUARD_INTEGRITY_ERROR
    assert "WATCHDOG" in (res.error_message or "")


def test_32_neg_caus_invalid_proven_mechanism_fails_integrity(engine: PureBudgetDecisionEngine) -> None:
    """Invalid proven_mechanism string or unestablished causality with mechanism fails integrity."""
    inp_invalid = BudgetDecisionInput(
        causality=CausalityEvidence(causality_established=True, proven_mechanism="BOGUS_MECHANISM"),
    )
    res_inv = engine.decide(inp_invalid)
    assert res_inv.status == TerminalStatus.FAILED
    assert res_inv.sub_status == SubStatus.RESOURCE_GUARD_INTEGRITY_ERROR

    inp_unest = BudgetDecisionInput(
        causality=CausalityEvidence(causality_established=False, proven_mechanism="KERNEL_OOM"),
    )
    res_unest = engine.decide(inp_unest)
    assert res_unest.status == TerminalStatus.FAILED
    assert res_unest.sub_status == SubStatus.RESOURCE_GUARD_INTEGRITY_ERROR
