"""QIT Milestone M3 / Track 4 — F-007 Pids Budgeting & Telemetry Unit Tests.

Controlled synthetic unit test suite for F-007 (pids.max budgeting and pids.events telemetry)
under Gate G-WP7.1-03, Task ID QIT-M3-WP7.1-SUBTASK-03, and Binding Contract QIT-M3-WP7-CONTRACT-01.

Strict Constraints:
- Pure synthetic tests using mock filesystem and controlled doubles.
- Zero execution of real solvers (CP-SAT, DFS, Greedy, Randomized Search).
- Zero execution of domain oracles (check_schedule).
- Zero execution of quantum / Aer simulations.
- Zero mutation of host Linux cgroups (/sys/fs/cgroup).
- Zero usage of subreaper, launcher binary, cgroup.freeze, or raw OS manipulation.
"""

from __future__ import annotations

import io
from pathlib import Path
import pytest
from typing import Any, Callable

from experiments.m3.cgroup_lifecycle_guard import (
    PIDS_BUDGET_PROFILES,
    CgroupGuardConfig,
    CgroupGuardError,
    CgroupLimitError,
    CgroupV2LifecycleGuard,
    GuardedExecutionResult,
    LifecycleStage,
    PidsEventsIntegrityError,
    compute_pids_budget,
)
from experiments.m3.guarded_case_runner import (
    GuardedCaseRunnerError,
    decide_synthetic_case_for_test,
)
from experiments.m3.budget_decision_engine import (
    OracleEvidence,
    SubStatus,
    TerminalStatus,
)


from experiments.m3.test_cgroup_lifecycle_guard import (
    FakeMonotonicClock,
    FakeProcess,
    mock_guard_env,
)


# ==============================================================================
# 1. pids.max Budgeting Formula & Workload Profiles
# ==============================================================================


def test_compute_pids_budget_deterministic_formula() -> None:
    """Formula pids.max = worker_threads + runtime_overhead + safety_margin is exact."""
    assert compute_pids_budget(worker_threads=1, runtime_overhead=2, safety_margin=2) == 5
    assert compute_pids_budget(worker_threads=4, runtime_overhead=3, safety_margin=3) == 10
    assert compute_pids_budget(worker_threads=8, runtime_overhead=4, safety_margin=4) == 16
    assert compute_pids_budget(worker_threads=16, runtime_overhead=6, safety_margin=6) == 28


def test_compute_pids_budget_profiles_match() -> None:
    """Pre-defined PIDS_BUDGET_PROFILES yield verified budget values."""
    p_heuristic = PIDS_BUDGET_PROFILES["heuristic_single_thread"]
    assert compute_pids_budget(**p_heuristic) == 5

    p_cpsat_std = PIDS_BUDGET_PROFILES["cpsat_standard_4w"]
    assert compute_pids_budget(**p_cpsat_std) == 10

    p_cpsat_par = PIDS_BUDGET_PROFILES["cpsat_parallel_8w"]
    assert compute_pids_budget(**p_cpsat_par) == 16

    p_stress = PIDS_BUDGET_PROFILES["stress_benchmark_16w"]
    assert compute_pids_budget(**p_stress) == 28


def test_compute_pids_budget_invalid_inputs_fail_closed() -> None:
    """Invalid threads or negative parameters are rejected fail-closed."""
    with pytest.raises(ValueError, match="worker_threads must be >= 1"):
        compute_pids_budget(worker_threads=0)

    with pytest.raises(ValueError, match="worker_threads must be >= 1"):
        compute_pids_budget(worker_threads=-2)

    with pytest.raises(ValueError, match="runtime_overhead must be >= 0"):
        compute_pids_budget(worker_threads=1, runtime_overhead=-1)

    with pytest.raises(ValueError, match="safety_margin must be >= 0"):
        compute_pids_budget(worker_threads=1, safety_margin=-1)


def test_compute_pids_budget_rejects_sub_minimum_total() -> None:
    """Total pids.max < 2 is rejected because Linux counts task_struct threads and processes equally."""
    # worker_threads=1, overhead=0, margin=0 -> 1 which is invalid for any multithread runtime
    with pytest.raises(ValueError, match="Calculated pids.max budget must be >= 2"):
        compute_pids_budget(worker_threads=1, runtime_overhead=0, safety_margin=0)


# ==============================================================================
# 2. Configuration & Default Invariants
# ==============================================================================


def test_config_expected_pids_max_default_none_not_forced() -> None:
    """expected_pids_max=16 is NOT forced as a verified universal default."""
    cfg = CgroupGuardConfig()
    assert cfg.expected_pids_max is None
    assert cfg.enforce_pids_limit is False


def test_config_expected_pids_max_enables_enforce_pids_limit_automatically() -> None:
    """Configuring expected_pids_max automatically sets enforce_pids_limit=True to prevent silent bypass."""
    cfg = CgroupGuardConfig(expected_pids_max=10)
    assert cfg.expected_pids_max == 10
    assert cfg.enforce_pids_limit is True


def test_config_expected_pids_max_with_explicit_enforce_false_rejected() -> None:
    """Explicitly passing enforce_pids_limit=False when expected_pids_max is configured fails closed."""
    with pytest.raises(CgroupLimitError, match="expected_pids_max cannot be configured with enforce_pids_limit=False"):
        CgroupGuardConfig(expected_pids_max=16, enforce_pids_limit=False)


def test_config_enforce_pids_limit_without_budget_fails_closed(mock_guard_env: dict[str, Any]) -> None:
    """enforce_pids_limit=True without explicit expected_pids_max fails closed."""
    cfg = CgroupGuardConfig(
        cgroup_root=mock_guard_env["root"],
        require_spawn_intent=False,
        enforce_cgroup2=False,
        enforce_pids_limit=True,
        expected_pids_max=None,
    )
    guard = CgroupV2LifecycleGuard(config=cfg, delegation_verifier=mock_guard_env["delegation_verifier"])
    slice_dir = mock_guard_env["root"] / "test_slice_pids_unconfigured"
    slice_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(CgroupLimitError, match="expected_pids_max must be explicitly configured"):
        guard.set_limits(slice_dir)

    with pytest.raises(CgroupLimitError, match="expected_pids_max must be explicitly configured"):
        guard.verify_slice_limits(slice_dir)


# ==============================================================================
# 3. set_limits and verify_slice_limits for pids.max
# ==============================================================================


def test_set_limits_writes_pids_max_when_configured(mock_guard_env: dict[str, Any]) -> None:
    """Configured expected_pids_max is written to slice_dir / 'pids.max'."""
    cfg = CgroupGuardConfig(
        cgroup_root=mock_guard_env["root"],
        require_spawn_intent=False,
        enforce_cgroup2=False,
        expected_pids_max=10,
    )
    guard = CgroupV2LifecycleGuard(config=cfg, delegation_verifier=mock_guard_env["delegation_verifier"])
    slice_dir = mock_guard_env["root"] / "test_slice_set_pids"
    slice_dir.mkdir(parents=True, exist_ok=True)

    guard.set_limits(slice_dir)

    pids_file = slice_dir / "pids.max"
    assert pids_file.exists()
    assert pids_file.read_text(encoding="utf-8") == "10\n"


def test_set_limits_rejects_sub_minimum_pids_max(mock_guard_env: dict[str, Any]) -> None:
    """expected_pids_max < 2 is rejected fail-closed during set_limits."""
    cfg = CgroupGuardConfig(
        cgroup_root=mock_guard_env["root"],
        require_spawn_intent=False,
        enforce_cgroup2=False,
        expected_pids_max=1,
    )
    guard = CgroupV2LifecycleGuard(config=cfg, delegation_verifier=mock_guard_env["delegation_verifier"])
    slice_dir = mock_guard_env["root"] / "test_slice_sub_min_pids"
    slice_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(CgroupLimitError, match="expected_pids_max must be >= 2"):
        guard.set_limits(slice_dir)


def test_verify_slice_limits_pids_max_match_and_mismatch(mock_guard_env: dict[str, Any]) -> None:
    """verify_slice_limits strictly validates pids.max file presence and contents."""
    cfg = CgroupGuardConfig(
        cgroup_root=mock_guard_env["root"],
        require_spawn_intent=False,
        enforce_cgroup2=False,
        expected_pids_max=16,
    )
    guard = CgroupV2LifecycleGuard(config=cfg, delegation_verifier=mock_guard_env["delegation_verifier"])
    slice_dir = mock_guard_env["root"] / "test_slice_verify_pids"
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "memory.max").write_text(f"{cfg.expected_memory_max}\n", encoding="utf-8")
    (slice_dir / "memory.swap.max").write_text(f"{cfg.expected_swap_max}\n", encoding="utf-8")

    # 1. Missing pids.max raises CgroupLimitError
    with pytest.raises(CgroupLimitError, match="'pids.max' missing"):
        guard.verify_slice_limits(slice_dir)

    # 2. Mismatched value raises CgroupLimitError
    (slice_dir / "pids.max").write_text("8\n", encoding="utf-8")
    with pytest.raises(CgroupLimitError, match="pids.max limit mismatch: expected 16, got '8'"):
        guard.verify_slice_limits(slice_dir)

    # 3. Exact match succeeds
    (slice_dir / "pids.max").write_text("16\n", encoding="utf-8")
    guard.verify_slice_limits(slice_dir)  # No exception


# ==============================================================================
# 4. parse_pids_events and Integrity Checks
# ==============================================================================


def test_parse_pids_events_valid_counters(mock_guard_env: dict[str, Any]) -> None:
    """parse_pids_events extracts max counter correctly."""
    guard = CgroupV2LifecycleGuard(config=mock_guard_env["config"], delegation_verifier=mock_guard_env["delegation_verifier"])
    slice_dir = mock_guard_env["root"] / "test_pids_events_valid"
    slice_dir.mkdir(parents=True, exist_ok=True)

    # Minimal standard Linux cgroup v2 format
    (slice_dir / "pids.events").write_text("max 0\n", encoding="utf-8")
    events = guard.parse_pids_events(slice_dir)
    assert events == {"max": 0}

    # Non-zero counter and additional future kernel counters
    (slice_dir / "pids.events").write_text("max 7\nother_counter 12\n", encoding="utf-8")
    events2 = guard.parse_pids_events(slice_dir)
    assert events2 == {"max": 7, "other_counter": 12}


def test_parse_pids_events_missing_file_fails_closed(mock_guard_env: dict[str, Any]) -> None:
    """Missing pids.events raises PidsEventsIntegrityError."""
    guard = CgroupV2LifecycleGuard(config=mock_guard_env["config"], delegation_verifier=mock_guard_env["delegation_verifier"])
    slice_dir = mock_guard_env["root"] / "test_pids_events_missing"
    slice_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(PidsEventsIntegrityError, match="'pids.events' missing"):
        guard.parse_pids_events(slice_dir)


def test_parse_pids_events_malformed_entries_fail_closed(mock_guard_env: dict[str, Any]) -> None:
    """Malformed key-value entries in pids.events fail closed."""
    guard = CgroupV2LifecycleGuard(config=mock_guard_env["config"], delegation_verifier=mock_guard_env["delegation_verifier"])
    slice_dir = mock_guard_env["root"] / "test_pids_events_malformed"
    slice_dir.mkdir(parents=True, exist_ok=True)

    # Missing value
    (slice_dir / "pids.events").write_text("max\n", encoding="utf-8")
    with pytest.raises(PidsEventsIntegrityError, match="Invalid key-value entry"):
        guard.parse_pids_events(slice_dir)

    # Non-numeric value
    (slice_dir / "pids.events").write_text("max foo\n", encoding="utf-8")
    with pytest.raises(PidsEventsIntegrityError, match="Invalid key-value entry"):
        guard.parse_pids_events(slice_dir)


def test_parse_pids_events_duplicate_keys_fail_closed(mock_guard_env: dict[str, Any]) -> None:
    """Duplicate keys in pids.events raise PidsEventsIntegrityError."""
    guard = CgroupV2LifecycleGuard(config=mock_guard_env["config"], delegation_verifier=mock_guard_env["delegation_verifier"])
    slice_dir = mock_guard_env["root"] / "test_pids_events_dup"
    slice_dir.mkdir(parents=True, exist_ok=True)

    (slice_dir / "pids.events").write_text("max 0\nmax 1\n", encoding="utf-8")
    with pytest.raises(PidsEventsIntegrityError, match="Duplicate key 'max' detected"):
        guard.parse_pids_events(slice_dir)


def test_parse_pids_events_missing_max_counter_fails_closed(mock_guard_env: dict[str, Any]) -> None:
    """pids.events missing 'max' counter raises PidsEventsIntegrityError."""
    guard = CgroupV2LifecycleGuard(config=mock_guard_env["config"], delegation_verifier=mock_guard_env["delegation_verifier"])
    slice_dir = mock_guard_env["root"] / "test_pids_events_no_max"
    slice_dir.mkdir(parents=True, exist_ok=True)

    (slice_dir / "pids.events").write_text("other 5\n", encoding="utf-8")
    with pytest.raises(PidsEventsIntegrityError, match="Required counter 'max' missing"):
        guard.parse_pids_events(slice_dir)


# ==============================================================================
# 5. pids_event_deltas & Monotonic Counter Integrity
# ==============================================================================


def test_pids_event_deltas_monotonic_increase_and_zero() -> None:
    """pids_event_deltas computes correct non-negative deltas."""
    # Zero delta
    assert CgroupV2LifecycleGuard.pids_event_deltas({"max": 0}, {"max": 0}) == 0
    assert CgroupV2LifecycleGuard.pids_event_deltas({"max": 5}, {"max": 5}) == 0

    # Positive delta (limit breaches observed)
    assert CgroupV2LifecycleGuard.pids_event_deltas({"max": 0}, {"max": 3}) == 3
    assert CgroupV2LifecycleGuard.pids_event_deltas({"max": 2}, {"max": 10}) == 8


def test_pids_event_deltas_counter_decrement_fails_closed() -> None:
    """Counter decrement in pids.events raises PidsEventsIntegrityError."""
    with pytest.raises(PidsEventsIntegrityError, match="Counter decrement detected in pids.events: max_delta=-1"):
        CgroupV2LifecycleGuard.pids_event_deltas({"max": 5}, {"max": 4})


def test_pids_event_deltas_missing_counter_fails_closed() -> None:
    """Missing 'max' counter in snapshot raises PidsEventsIntegrityError."""
    with pytest.raises(PidsEventsIntegrityError, match="Required counter 'max' missing in baseline"):
        CgroupV2LifecycleGuard.pids_event_deltas({}, {"max": 1})

    with pytest.raises(PidsEventsIntegrityError, match="Required counter 'max' missing in final"):
        CgroupV2LifecycleGuard.pids_event_deltas({"max": 1}, {})


# ==============================================================================
# 6. Orchestrated Guard Execution with pids Telemetry
# ==============================================================================


def test_guarded_worker_captures_pids_telemetry_in_mock_env(mock_guard_env: dict[str, Any]) -> None:
    """Standard run_guarded_worker captures valid pids.events telemetry."""
    slice_name = "test_pids_telemetry_clean"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.procs").write_text("", encoding="utf-8")
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "memory.events").write_text("oom 0\noom_kill 0\n", encoding="utf-8")
    (slice_dir / "pids.events").write_text("max 0\n", encoding="utf-8")

    guard, proc = mock_guard_env["make_guard"]()

    res = guard.run_guarded_worker(slice_name, raise_on_error=True)

    assert res.success is True
    assert res.pids_events_evidence_state == "VALID"
    assert res.pids_events_baseline == {"max": 0}
    assert res.pids_events_final == {"max": 0}
    assert res.pids_max_delta == 0
    assert res.pids_limit_breached is False
    assert res.pids_events_integrity_error is None


def test_create_slice_directory_does_not_create_kernel_pids_events(mock_guard_env: dict[str, Any]) -> None:
    """create_slice does NOT attempt to create kernel-managed pids.events file on filesystem."""
    guard, _ = mock_guard_env["make_guard"]()
    slice_name = "test_no_synthetic_pids_events"
    slice_dir = guard.create_slice(slice_name)
    assert slice_dir.exists()
    assert not (slice_dir / "pids.events").exists()


def test_guarded_worker_detects_pids_limit_breached_and_fails(mock_guard_env: dict[str, Any]) -> None:
    """When pids.events max increments during execution, execution fails and breaches limit."""
    slice_name_raise = "test_pids_breach_raise"
    slice_dir_raise = mock_guard_env["root"] / slice_name_raise
    slice_dir_raise.mkdir(parents=True, exist_ok=True)
    (slice_dir_raise / "cgroup.procs").write_text("", encoding="utf-8")
    (slice_dir_raise / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir_raise / "memory.events").write_text("oom 0\noom_kill 0\n", encoding="utf-8")
    (slice_dir_raise / "pids.events").write_text("max 0\n", encoding="utf-8")

    proc_raise = FakeProcess(pid=50002, exit_code=0)

    def on_communicate_raise() -> None:
        (slice_dir_raise / "pids.events").write_text("max 14\n", encoding="utf-8")

    proc_raise.on_communicate_callback = on_communicate_raise
    guard_raise, _ = mock_guard_env["make_guard"](proc=proc_raise)

    # 1. raise_on_error=True raises CgroupLimitError fail-closed
    with pytest.raises(CgroupLimitError, match="PID limit exceeded: pids.events max counter incremented"):
        guard_raise.run_guarded_worker(slice_name_raise, raise_on_error=True)

    # 2. raise_on_error=False records failure outcome and telemetry
    slice_name_no_raise = "test_pids_breach_no_raise"
    slice_dir_no_raise = mock_guard_env["root"] / slice_name_no_raise
    slice_dir_no_raise.mkdir(parents=True, exist_ok=True)
    (slice_dir_no_raise / "cgroup.procs").write_text("", encoding="utf-8")
    (slice_dir_no_raise / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir_no_raise / "memory.events").write_text("oom 0\noom_kill 0\n", encoding="utf-8")
    (slice_dir_no_raise / "pids.events").write_text("max 0\n", encoding="utf-8")

    proc_no_raise = FakeProcess(pid=50003, exit_code=0)

    def on_communicate_no_raise() -> None:
        (slice_dir_no_raise / "pids.events").write_text("max 14\n", encoding="utf-8")

    proc_no_raise.on_communicate_callback = on_communicate_no_raise
    guard_no_raise, _ = mock_guard_env["make_guard"](proc=proc_no_raise)

    res = guard_no_raise.run_guarded_worker(slice_name_no_raise, raise_on_error=False)

    assert res.success is False
    assert res.pids_events_evidence_state == "VALID"
    assert res.pids_events_baseline == {"max": 0}
    assert res.pids_events_final == {"max": 14}
    assert res.pids_max_delta == 14
    assert res.pids_limit_breached is True
    assert res.pids_events_integrity_error is None
    assert "PID limit exceeded" in (res.error_message or "")


def test_guarded_worker_enforce_pids_limit_with_corrupt_events_fails_closed(
    mock_guard_env: dict[str, Any]
) -> None:
    """When enforce_pids_limit=True and pids.events is corrupt, supervisor fails closed."""
    slice_name = "test_pids_corrupt_fail_closed"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.procs").write_text("", encoding="utf-8")
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "memory.events").write_text("oom 0\noom_kill 0\n", encoding="utf-8")
    (slice_dir / "pids.events").write_text("corrupted_content\n", encoding="utf-8")

    cfg = CgroupGuardConfig(
        cgroup_root=mock_guard_env["root"],
        expected_pids_max=10,
        enforce_pids_limit=True,
        require_spawn_intent=False,
        enforce_cgroup2=False,
        startup_timeout_s=1.0,
        reap_timeout_s=0.5,
        kill_timeout_s=0.5,
    )
    guard, proc = mock_guard_env["make_guard"]()
    guard.config = cfg

    # raise_on_error=True raises PidsEventsIntegrityError
    with pytest.raises(PidsEventsIntegrityError):
        guard.run_guarded_worker(slice_name, raise_on_error=True)

    # raise_on_error=False returns failed result with structured error
    slice_name_no_raise = "test_pids_corrupt_fail_closed_no_raise"
    slice_dir_no_raise = mock_guard_env["root"] / slice_name_no_raise
    slice_dir_no_raise.mkdir(parents=True, exist_ok=True)
    (slice_dir_no_raise / "cgroup.procs").write_text("", encoding="utf-8")
    (slice_dir_no_raise / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir_no_raise / "memory.events").write_text("oom 0\noom_kill 0\n", encoding="utf-8")
    (slice_dir_no_raise / "pids.events").write_text("corrupted_content\n", encoding="utf-8")

    res = guard.run_guarded_worker(slice_name_no_raise, raise_on_error=False)
    assert res.success is False
    assert res.stage_reached == LifecycleStage.FAILED
    assert res.pids_events_evidence_state == "INVALID"
    assert "Invalid key-value entry in 'pids.events'" in (res.pids_events_integrity_error or "")


# ==============================================================================
# 7. Protection-Required Execution Invariants & Case Decision Engine
# ==============================================================================


def test_protection_required_execution_rejects_unbudgeted_config(tmp_path: Path) -> None:
    """Live cgroup execution without delegation verifier forbids unbudgeted PID configuration fail-closed."""
    fake_root = tmp_path / "sys_fs_cgroup" / "qit_live"
    fake_root.mkdir(parents=True, exist_ok=True)
    cfg = CgroupGuardConfig(
        cgroup_root=fake_root,
        enforce_cgroup2=True,
        require_spawn_intent=True,
        expected_pids_max=None,
    )
    guard = CgroupV2LifecycleGuard(config=cfg)  # no delegation_verifier = live cgroup mode
    with pytest.raises(CgroupLimitError, match="Protection-required live execution requires explicit expected_pids_max budget"):
        guard.run_guarded_worker("slice_live_unbudgeted")


def test_execute_guarded_case_rejects_unbudgeted_protected_run(tmp_path: Path) -> None:
    """execute_guarded_case rejects protection-required guard without explicit expected_pids_max."""
    from experiments.m3.guarded_case_runner import execute_guarded_case
    fake_root = tmp_path / "sys_fs_cgroup" / "qit_live"
    fake_root.mkdir(parents=True, exist_ok=True)
    cfg = CgroupGuardConfig(
        cgroup_root=fake_root,
        enforce_cgroup2=True,
        require_spawn_intent=True,
        expected_pids_max=None,
    )
    guard = CgroupV2LifecycleGuard(config=cfg)
    guard._intent_persister = lambda *args: None  # Satisfy NORM-01 intent persister gate
    oracle = OracleEvidence(oracle_validation_passed=True, is_feasible=True, makespan=10)
    with pytest.raises(GuardedCaseRunnerError, match="Protection-required execution requires explicit expected_pids_max budget"):
        execute_guarded_case(
            case_id="case_unbudgeted",
            manifest_id="manifest_unbudgeted",
            oracle=oracle,
            guard=guard,
            rss_peak_bytes=100_000,
        )


def test_pids_breach_segregated_from_cleanup_failed_and_blocks_completion() -> None:
    """pids.events max delta > 0 is segregated from cleanup_failed and blocks COMPLETED via guard failure rule."""
    oracle = OracleEvidence(oracle_validation_passed=True, is_feasible=True, makespan=10)
    guard_res = GuardedExecutionResult(
        slice_name="slice_pids_breach",
        exit_code=0,
        stdout_text='{"status": "COMPLETED", "is_feasible": true, "makespan": 10, "c1_duration_ns": 1, "c4_duration_ns": 1, "c5_duration_ns": 1}',
        stderr_text="",
        stage_reached=LifecycleStage.CLEANED_UP,
        success=False,
        error_message="PID limit exceeded: pids.events max counter incremented (delta=5)",
        wall_duration_s=1.0,
        t_spawn=10.0,
        t_admitted=10.1,
        t_start=10.2,
        t_exit=11.0,
        memory_events_evidence_state="VALID",
        memory_events_baseline={"oom": 0, "oom_kill": 0},
        memory_events_final={"oom": 0, "oom_kill": 0},
        oom_delta=0,
        oom_kill_delta=0,
        rss_telemetry_evidence_state="VALID",
        rss_peak_bytes=100_000_000,
        pids_events_evidence_state="VALID",
        pids_events_baseline={"max": 0},
        pids_events_final={"max": 5},
        pids_max_delta=5,
        pids_limit_breached=True,
        cleanup_error=None,  # Physical cleanup succeeded cleanly
    )

    # 1. Physical cleanup failure is NOT asserted; cleanup succeeded cleanly
    assert guard_res.cleanup_error is None

    # 2. Case decision is FAILED, not COMPLETED, and sub_status is NOT CLEANUP_FAILED
    decision = decide_synthetic_case_for_test(
        guard_res,
        case_id="case_pids_test",
        manifest_id="manifest_pids_test",
        oracle=oracle,
    )
    assert decision.status is TerminalStatus.FAILED
    assert decision.sub_status != SubStatus.CLEANUP_FAILED
    assert decision.status != TerminalStatus.COMPLETED

    # 3. If a decision engine attempts to return COMPLETED while guard.success is False,
    # the existing guard failure invariant unconditionally blocks it fail-closed
    class FakeCompletedEngine:
        def decide(self, inp: Any) -> Any:
            from experiments.m3.budget_decision_engine import (
                BudgetDecisionResult,
                ResourceViolation,
                TerminationReason,
            )
            return BudgetDecisionResult(
                case_id=inp.case_id,
                manifest_id=inp.manifest_id,
                status=TerminalStatus.COMPLETED,
                sub_status=SubStatus.SUCCESS,
                termination_reason=TerminationReason.EXIT_ZERO,
                resource_violation=ResourceViolation.NONE,
                oom_delta=0,
                oom_kill_delta=0,
                rss_peak_bytes=0,
            )

    with pytest.raises(GuardedCaseRunnerError, match="Guard failure cannot become terminal success"):
        decide_synthetic_case_for_test(
            guard_res,
            case_id="case_pids_test",
            manifest_id="manifest_pids_test",
            oracle=oracle,
            engine=FakeCompletedEngine(),
        )


def test_successful_guard_with_pids_breach_evidence_rejected() -> None:
    """Contradictory state (guard.success=True with pids_limit_breached=True) is rejected fail-closed."""
    oracle = OracleEvidence(oracle_validation_passed=True, is_feasible=True, makespan=10)
    guard_res = GuardedExecutionResult(
        slice_name="slice_contradictory",
        exit_code=0,
        stdout_text='{"status": "COMPLETED", "is_feasible": true, "makespan": 10}',
        stderr_text="",
        stage_reached=LifecycleStage.CLEANED_UP,
        success=True,  # Contradictory success
        wall_duration_s=1.0,
        t_spawn=10.0,
        t_admitted=10.1,
        t_start=10.2,
        t_exit=11.0,
        memory_events_evidence_state="VALID",
        memory_events_baseline={"oom": 0, "oom_kill": 0},
        memory_events_final={"oom": 0, "oom_kill": 0},
        oom_delta=0,
        oom_kill_delta=0,
        rss_telemetry_evidence_state="VALID",
        rss_peak_bytes=100_000_000,
        pids_events_evidence_state="VALID",
        pids_events_baseline={"max": 0},
        pids_events_final={"max": 3},
        pids_max_delta=3,
        pids_limit_breached=True,
    )

    with pytest.raises(GuardedCaseRunnerError, match="Successful guard carries failure evidence"):
        decide_synthetic_case_for_test(
            guard_res,
            case_id="case_contradictory",
            manifest_id="manifest_contradictory",
            oracle=oracle,
        )
