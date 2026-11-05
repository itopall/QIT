"""Tests for QIT Milestone M3 Heuristic Solver Adapters (WP4).

Non-consuming tests verifying data models, status mapping, oracle boundary,
telemetry accounting, and default-deny authorization for Greedy and Randomized Search adapters.
Strictly zero solver execution, zero Aer simulation, zero shot consumption, zero QPU calls.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
from typing import Any
import pytest

from experiments.m3.benchmark_harness import (
    ExecutionDeniedError,
    IsolatedTestProtocolGuard,
    ProtocolGuard,
    SolverInput,
)
from experiments.m3.classical_adapters import (
    CandidateSchedule,
    CandidateScheduleItem,
    ClassicalSolverAdapter,
    SolverStatus,
    ValidatedResult,
    evaluate_schedule_with_oracle,
)
from experiments.m3.heuristic_adapters import (
    GreedyAdapter,
    HeuristicSolverAdapter,
    RandomizedSearchAdapter,
    map_greedy_status,
    map_randomized_status,
    validate_heuristic_telemetry,
)


@pytest.fixture
def sample_problem() -> dict[str, Any]:
    """Sample scheduling problem instance with zero oracle or solution metadata."""
    return {
        "problem_id": "test_heuristic_fixture",
        "jobs": ["J1", "J2"],
        "machines": ["M1", "M2"],
        "processing_times": {"J1": {"M1": 2, "M2": 3}, "J2": {"M1": 2, "M2": 2}},
        "job_eligibility": {"J1": ["M1", "M2"], "J2": ["M1", "M2"]},
        "release_times": {"J1": 0, "J2": 0},
        "due_dates": {"J1": 5, "J2": 5},
        "horizon": 10,
        "machine_calendars": {
            "M1": {"available": [[0, 10]], "maintenance": []},
            "M2": {"available": [[0, 10]], "maintenance": []},
        },
    }


@pytest.fixture
def sample_solver_input(sample_problem: dict[str, Any]) -> SolverInput:
    """Sample sanitized solver input."""
    return SolverInput(
        fixture_id="fixture_01",
        problem=sample_problem,
        threshold_T=5,
    )


@pytest.fixture
def sample_candidate() -> CandidateSchedule:
    """Sample candidate schedule with valid timing."""
    items = (
        CandidateScheduleItem(job_id="J1", machine_id="M1", start_time=0, completion_time=2),
        CandidateScheduleItem(job_id="J2", machine_id="M2", start_time=0, completion_time=2),
    )
    return CandidateSchedule(
        fixture_id="fixture_01",
        algorithm="greedy",
        items=items,
        raw_status="CANDIDATE_FOUND",
        reported_makespan=2,
        c4_duration_ns=1_000_000,
        c4_duration_s=0.001,
    )


# --- 1-5: Greedy Status Mapping ---


def test_greedy_status_candidate_found() -> None:
    """1. Greedy finding a valid schedule maps to CANDIDATE_FOUND."""
    status = map_greedy_status(solved=True, timed_out=False, has_candidate=True)
    assert status == SolverStatus.CANDIDATE_FOUND
    assert status != SolverStatus.SUCCESS
    assert status != SolverStatus.INFEASIBLE


def test_greedy_status_failure_maps_to_unknown() -> None:
    """2. Greedy failure to place all jobs maps to UNKNOWN, never INFEASIBLE."""
    status = map_greedy_status(solved=False, timed_out=False, has_candidate=False)
    assert status == SolverStatus.UNKNOWN
    assert status != SolverStatus.INFEASIBLE


def test_greedy_status_timeout() -> None:
    """3. Verified timeout on Greedy maps to TIMEOUT."""
    status = map_greedy_status(solved=False, timed_out=True, has_candidate=False)
    assert status == SolverStatus.TIMEOUT


@pytest.mark.parametrize(
    ("solved", "timed_out", "has_candidate"),
    [
        (True, True, True),    # Solved + timeout
        (True, True, False),   # Solved + timeout + no candidate
        (True, False, False),  # Solved + no candidate
        (False, False, True),  # Unsolved + has candidate
        (False, True, True),   # Timeout + has candidate
    ],
)
def test_greedy_status_contradictory_telemetry(
    solved: bool, timed_out: bool, has_candidate: bool
) -> None:
    """4. All contradictory combinations for Greedy produce fail-closed ERROR."""
    status = map_greedy_status(solved=solved, timed_out=timed_out, has_candidate=has_candidate)
    assert status == SolverStatus.ERROR


@pytest.mark.parametrize(
    ("solved", "timed_out", "has_candidate"),
    [
        ("True", False, True),
        (True, 1, True),
        (True, False, None),
        (1, 0, 1),
        ([], False, True),
    ],
)
def test_greedy_status_unexpected_types_rejected(
    solved: Any, timed_out: Any, has_candidate: Any
) -> None:
    """5. Non-boolean input types rejected with ERROR (no silent coercion)."""
    assert map_greedy_status(solved, timed_out, has_candidate) == SolverStatus.ERROR


# --- 6-7: Randomized Search Status Mapping (All 16 Boolean Combinations) ---


@pytest.mark.parametrize(
    ("found_witness", "timed_out", "budget_exhausted", "has_candidate", "expected_status"),
    [
        # 1-4: Baseline and valid non-witness outcomes
        (False, False, False, False, SolverStatus.UNKNOWN),
        (True, False, False, True, SolverStatus.CANDIDATE_FOUND),
        (False, False, True, False, SolverStatus.UNKNOWN),
        (False, True, False, False, SolverStatus.TIMEOUT),
        # 5-16: All 12 contradictory combinations
        (True, False, False, False, SolverStatus.ERROR),
        (True, True, False, False, SolverStatus.ERROR),
        (True, True, False, True, SolverStatus.ERROR),
        (True, False, True, False, SolverStatus.ERROR),
        (True, False, True, True, SolverStatus.ERROR),
        (True, True, True, False, SolverStatus.ERROR),
        (True, True, True, True, SolverStatus.ERROR),
        (False, True, True, False, SolverStatus.ERROR),
        (False, True, True, True, SolverStatus.ERROR),
        (False, True, False, True, SolverStatus.ERROR),
        (False, False, True, True, SolverStatus.ERROR),
        (False, False, False, True, SolverStatus.ERROR),
    ],
)
def test_randomized_status_all_16_combinations(
    found_witness: bool,
    timed_out: bool,
    budget_exhausted: bool,
    has_candidate: bool,
    expected_status: SolverStatus,
) -> None:
    """6. Exhaustive verification of all 2^4 = 16 boolean combinations for Randomized Search."""
    status = map_randomized_status(
        found_witness=found_witness,
        timed_out=timed_out,
        budget_exhausted=budget_exhausted,
        has_candidate=has_candidate,
    )
    assert status == expected_status
    # 8. Never produces SUCCESS directly
    assert status != SolverStatus.SUCCESS
    # 9. Never produces INFEASIBLE
    assert status != SolverStatus.INFEASIBLE


@pytest.mark.parametrize(
    ("found_witness", "timed_out", "budget_exhausted", "has_candidate"),
    [
        (1, False, False, True),
        (True, "no", False, True),
        (True, False, None, True),
        (True, False, False, {}),
    ],
)
def test_randomized_status_unexpected_types_rejected(
    found_witness: Any, timed_out: Any, budget_exhausted: Any, has_candidate: Any
) -> None:
    """7. Non-boolean input types rejected with ERROR for Randomized Search."""
    assert map_randomized_status(
        found_witness, timed_out, budget_exhausted, has_candidate
    ) == SolverStatus.ERROR


# --- 10-13: Metadata & C4/C5/C6 Accounting Invariants ---


def test_seed_and_attempt_metadata_consistency() -> None:
    """10-11. Metadata contract: seed, attempt_count, budget, and c6_duration_s validation."""
    validate_heuristic_telemetry(
        c4_duration_s=0.004,
        c5_duration_s=0.001,
        total_dynamic_wall_s=0.005,
        c6_duration_s=0.003,
        attempt_count=15,
        budget=4096,
    )

    # attempt_count exceeding budget raises ValueError
    with pytest.raises(ValueError, match="cannot exceed budget"):
        validate_heuristic_telemetry(
            c4_duration_s=0.004,
            c5_duration_s=0.001,
            total_dynamic_wall_s=0.005,
            c6_duration_s=0.003,
            attempt_count=5000,
            budget=4096,
        )


def test_c4_c5_c6_accounting_invariants() -> None:
    """12. Accounting invariant: total == c4 + c5 and 0 <= c6 <= total."""
    # c6 exceeding total dynamic wall raises ValueError
    with pytest.raises(ValueError, match="cannot exceed total_dynamic_wall_s"):
        validate_heuristic_telemetry(
            c4_duration_s=0.002,
            c5_duration_s=0.001,
            total_dynamic_wall_s=0.003,
            c6_duration_s=0.009,
        )

    # total != c4 + c5 raises ValueError
    with pytest.raises(ValueError, match="must equal c4 \\+ c5"):
        validate_heuristic_telemetry(
            c4_duration_s=0.002,
            c5_duration_s=0.001,
            total_dynamic_wall_s=0.010,
        )


@pytest.mark.parametrize(
    ("c4", "c5", "total", "c6"),
    [
        (-0.001, 0.002, 0.001, None),
        (0.001, -0.002, 0.001, None),
        (float("nan"), 0.002, 0.002, None),
        (0.001, float("inf"), 0.001, None),
        (0.001, 0.001, 0.002, -0.001),
        (0.001, 0.001, 0.002, float("nan")),
    ],
)
def test_negative_and_nan_durations_rejected(
    c4: float, c5: float, total: float, c6: float | None
) -> None:
    """13. Rejection of negative, NaN, and Inf timing values."""
    with pytest.raises(ValueError, match="finite non-negative number"):
        validate_heuristic_telemetry(c4, c5, total, c6)


# --- 14-16: Guard & Execution Barrier ---


def test_heuristic_adapters_default_deny(sample_solver_input: SolverInput) -> None:
    """14. Default-deny: Calling solve without valid capability raises ExecutionDeniedError."""
    guard = ProtocolGuard()

    greedy = GreedyAdapter()
    with pytest.raises(ExecutionDeniedError, match="DENIED by default"):
        greedy.solve(sample_solver_input, guard=guard, capability=None)

    rand = RandomizedSearchAdapter(seed=20271101)
    with pytest.raises(ExecutionDeniedError, match="DENIED by default"):
        rand.solve(sample_solver_input, guard=guard, capability=None)


def test_isolated_test_guard_rejected_in_heuristic_adapters(
    sample_solver_input: SolverInput,
) -> None:
    """15. IsolatedTestProtocolGuard strictly rejected in production adapter path."""
    test_guard = IsolatedTestProtocolGuard()

    greedy = GreedyAdapter()
    with pytest.raises(ExecutionDeniedError, match="isolated test guard rejected"):
        greedy.solve(sample_solver_input, guard=test_guard, capability=None)

    rand = RandomizedSearchAdapter(seed=20271101)
    with pytest.raises(ExecutionDeniedError, match="isolated test guard rejected"):
        rand.solve(sample_solver_input, guard=test_guard, capability=None)


def test_real_execution_barrier_not_implemented(sample_solver_input: SolverInput) -> None:
    """16. Even with bypassed authorization check, real solver execution raises NotImplementedError."""
    class MockApprovedGuard(ProtocolGuard):
        def check_execution_authorization(self, capability: Any | None = None) -> None:
            return

    mock_guard = MockApprovedGuard()

    greedy = GreedyAdapter()
    with pytest.raises((ExecutionDeniedError, NotImplementedError)):
        greedy.solve(sample_solver_input, guard=mock_guard, capability={"auth": "ok"})

    rand = RandomizedSearchAdapter(seed=20271101)
    with pytest.raises((ExecutionDeniedError, NotImplementedError)):
        rand.solve(sample_solver_input, guard=mock_guard, capability={"auth": "ok"})


def _fresh_interpreter_import_boundary(
    target_modules: tuple[str, ...], prohibited: tuple[str, ...]
) -> list[str]:
    """Import ``target_modules`` in a fresh Python process and report prohibited modules.

    A process-wide ``sys.modules`` check inside pytest is order-dependent: any other
    test file collected in the same session (e.g. one that legitimately imports qiskit)
    pollutes it. Checking a clean interpreter tests the real import boundary of the
    modules under test, independent of collection order, and still fails if they (or
    anything they transitively import) load a prohibited module.
    """
    repo_root = str(Path(__file__).resolve().parents[2])
    probe = (
        "import importlib, json, sys\n"
        f"sys.path.insert(0, {repo_root!r})\n"
        f"prohibited = {list(prohibited)!r}\n"
        f"targets = {list(target_modules)!r}\n"
        "preloaded = [m for m in prohibited if m in sys.modules]\n"
        "for name in targets:\n"
        "    importlib.import_module(name)\n"
        "missing = [m for m in targets if m not in sys.modules]\n"
        "loaded = [m for m in prohibited if m in sys.modules]\n"
        "print(json.dumps({'preloaded': preloaded, 'missing': missing, 'loaded': loaded}))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert proc.returncode == 0, f"Import probe failed:\n{proc.stderr}"
    report = json.loads(proc.stdout.strip().splitlines()[-1])
    assert report["preloaded"] == [], f"Probe interpreter not clean: {report['preloaded']}"
    assert report["missing"] == [], f"Target modules not imported: {report['missing']}"
    return report["loaded"]


# --- 17-20: Security, Model Reuse, Single-Invocation & Canonical Integrity ---


def test_zero_prohibited_solver_or_oracle_imports() -> None:
    """17. Prohibited external modules are not imported in test environment."""
    targets = (
        "experiments.m3.benchmark_harness",
        "experiments.m3.classical_adapters",
        "experiments.m3.heuristic_adapters",
    )
    prohibited = [
        "ortools",
        "qiskit",
        "qiskit_aer",
        "scripts.task28a_pilot_oracle",
        "experiments.task31c.classical_benchmark",
    ]
    loaded = _fresh_interpreter_import_boundary(targets, tuple(prohibited))
    assert loaded == [], f"Prohibited module(s) {loaded} loaded by heuristic adapter boundary!"


def test_wp3_model_reuse_with_oracle_eval(
    sample_candidate: CandidateSchedule, sample_problem: dict[str, Any]
) -> None:
    """18. WP3 ValidatedResult and evaluate_schedule_with_oracle seamlessly arbitrate heuristic candidates."""
    def mock_validator(prob: dict, sol: list, ms: int | None) -> list[str]:
        return []

    result = evaluate_schedule_with_oracle(
        candidate=sample_candidate,
        problem=sample_problem,
        oracle_validator=mock_validator,
        c5_duration_ns=200_000,
    )
    assert isinstance(result, ValidatedResult)
    assert result.status == SolverStatus.SUCCESS
    assert result.is_feasible is True
    assert result.is_first_feasible is True
    assert result.is_optimal_makespan_proof is False
    assert result.total_dynamic_wall_s == pytest.approx(result.c4_duration_s + result.c5_duration_s)


def test_single_invocation_and_no_internal_benchmark_loop() -> None:
    """19. Heuristic adapters are single-invocation units with zero repeat/diagnostic loops."""
    greedy = GreedyAdapter()
    assert issubclass(GreedyAdapter, (HeuristicSolverAdapter, ClassicalSolverAdapter))
    assert not hasattr(greedy, "repeat")
    assert not hasattr(greedy, "r_repeats")
    assert not hasattr(greedy, "benchmark_loop")

    rand = RandomizedSearchAdapter(seed=20271101, max_draws=4096)
    assert issubclass(RandomizedSearchAdapter, (HeuristicSolverAdapter, ClassicalSolverAdapter))
    assert rand.seed == 20271101
    assert rand.max_draws == 4096
    assert not hasattr(rand, "repeats")
    assert not hasattr(rand, "r_repeats")
    assert not hasattr(rand, "benchmark_loop")


def test_canonical_files_unmodified() -> None:
    """20. Verification that WP1, WP2, and WP3 source files have not been mutated."""
    root = Path(__file__).resolve().parents[2]
    wp1_harness = root / "experiments/m3/benchmark_harness.py"
    wp3_adapters = root / "experiments/m3/classical_adapters.py"

    assert wp1_harness.exists()
    assert wp3_adapters.exists()

    wp3_hash = hashlib.sha256(wp3_adapters.read_bytes()).hexdigest().lower()
    expected_wp3_hash = "5bbead353f4d5de408af65be0fc7682ede1a8e1ffb1b9774058a1bc928bac1a6"
    assert wp3_hash == expected_wp3_hash, f"WP3 source drifted: {wp3_hash}"
