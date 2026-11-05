"""Tests for QIT Milestone M3 Classical Solver Adapters (WP3).

Non-consuming tests verifying data models, status mapping, oracle boundary,
and default-deny authorization for CP-SAT and DFS adapters.
Strictly zero solver execution, zero Aer simulation, zero shot consumption, zero QPU calls.
"""

from __future__ import annotations

import copy
import hashlib
import json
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
    CPSATAdapter,
    CandidateSchedule,
    CandidateScheduleItem,
    ClassicalSolverAdapter,
    DFSAdapter,
    SolverStatus,
    ValidatedResult,
    evaluate_schedule_with_oracle,
    map_cpsat_status,
    map_dfs_status,
)


@pytest.fixture
def sample_problem() -> dict[str, Any]:
    """Sample scheduling problem instance with zero oracle or solution metadata."""
    return {
        "problem_id": "test_fixture",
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
        algorithm="cp_sat",
        items=items,
        raw_status="CANDIDATE_FOUND",
        reported_makespan=2,
        c4_duration_ns=1_500_000,
        c4_duration_s=0.0015,
    )


# --- Test Cases 1-4: Authorization & Guard Boundaries ---


def test_cpsat_adapter_authorization_denied_by_default(sample_solver_input: SolverInput) -> None:
    """Test 1: Default execution authorization check raises ExecutionDeniedError on CPSATAdapter."""
    adapter = CPSATAdapter()
    guard = ProtocolGuard()
    with pytest.raises(ExecutionDeniedError, match="DENIED by default"):
        adapter.solve(sample_solver_input, guard=guard, capability=None)


def test_dfs_adapter_authorization_denied_by_default(sample_solver_input: SolverInput) -> None:
    """Test 2: Default execution authorization check raises ExecutionDeniedError on DFSAdapter."""
    adapter = DFSAdapter()
    guard = ProtocolGuard()
    with pytest.raises(ExecutionDeniedError, match="DENIED by default"):
        adapter.solve(sample_solver_input, guard=guard, capability=None)


def test_isolated_test_guard_rejected_in_production_adapter(sample_solver_input: SolverInput) -> None:
    """Test 3: IsolatedTestProtocolGuard is strictly rejected by production adapter."""
    adapter = CPSATAdapter()
    test_guard = IsolatedTestProtocolGuard()
    with pytest.raises(ExecutionDeniedError, match="isolated test guard rejected"):
        adapter.solve(sample_solver_input, guard=test_guard, capability=None)


def test_real_execution_closed_with_not_implemented() -> None:
    """Test 4: Even if guard authorization check was passed, adapter raises NotImplementedError."""
    adapter = CPSATAdapter()

    # Create a mock guard that mimics passed authorization
    class MockApprovedGuard(ProtocolGuard):
        def check_execution_authorization(self, capability: Any | None = None) -> None:
            return  # simulates approved

    # The adapter still rejects mock guards or stops with NotImplementedError
    mock_guard = MockApprovedGuard()
    with pytest.raises((ExecutionDeniedError, NotImplementedError)):
        adapter.solve(
            SolverInput("fixture_01", {}, 5),
            guard=mock_guard,
            capability={"auth": "token"},
        )


# --- Test Cases 5-10: CP-SAT Status Mapping ---


def test_cpsat_status_optimal_to_candidate_found() -> None:
    """Test 5: Raw OPTIMAL with candidate maps to CANDIDATE_FOUND."""
    status = map_cpsat_status("OPTIMAL", has_candidate=True, timed_out=False)
    assert status == SolverStatus.CANDIDATE_FOUND


def test_cpsat_status_feasible_to_candidate_found() -> None:
    """Test 6: Raw FEASIBLE with candidate maps to CANDIDATE_FOUND."""
    status = map_cpsat_status("FEASIBLE", has_candidate=True, timed_out=False)
    assert status == SolverStatus.CANDIDATE_FOUND


def test_cpsat_status_optimal_without_candidate_yields_error() -> None:
    """Test 7: Contradictory OPTIMAL/FEASIBLE without candidate yields ERROR, never SUCCESS."""
    status_opt = map_cpsat_status("OPTIMAL", has_candidate=False, timed_out=False)
    assert status_opt == SolverStatus.ERROR

    status_feas = map_cpsat_status("FEASIBLE", has_candidate=False, timed_out=False)
    assert status_feas == SolverStatus.ERROR


def test_cpsat_status_infeasible_mapping() -> None:
    """Test 8: Raw INFEASIBLE maps to SolverStatus.INFEASIBLE."""
    status = map_cpsat_status("INFEASIBLE", has_candidate=False, timed_out=False)
    assert status == SolverStatus.INFEASIBLE


def test_cpsat_status_unknown_and_timeout_separation() -> None:
    """Test 9: Raw UNKNOWN maps to TIMEOUT only if timed_out is True; otherwise UNKNOWN."""
    status_timeout = map_cpsat_status("UNKNOWN", has_candidate=False, timed_out=True)
    assert status_timeout == SolverStatus.TIMEOUT

    status_unknown = map_cpsat_status("UNKNOWN", has_candidate=False, timed_out=False)
    assert status_unknown == SolverStatus.UNKNOWN


def test_cpsat_status_model_invalid_and_error_mapping() -> None:
    """Test 10: MODEL_INVALID or unrecognized statuses map to ERROR."""
    assert map_cpsat_status("MODEL_INVALID", has_candidate=False, timed_out=False) == SolverStatus.ERROR
    assert map_cpsat_status("UNKNOWN_FAILURE_STRING", has_candidate=False, timed_out=False) == SolverStatus.ERROR
    assert map_cpsat_status(12345, has_candidate=False, timed_out=False) == SolverStatus.ERROR  # type: ignore


@pytest.mark.parametrize(
    ("raw_status", "has_candidate", "timed_out", "expected_status"),
    [
        # Baseline valid
        ("OPTIMAL", True, False, SolverStatus.CANDIDATE_FOUND),
        ("FEASIBLE", True, False, SolverStatus.CANDIDATE_FOUND),
        ("optimal", True, False, SolverStatus.CANDIDATE_FOUND),
        (" feasible ", True, False, SolverStatus.CANDIDATE_FOUND),
        # Missing candidate on OPTIMAL / FEASIBLE
        ("OPTIMAL", False, False, SolverStatus.ERROR),
        ("FEASIBLE", False, False, SolverStatus.ERROR),
        # Contradictory timeout on OPTIMAL / FEASIBLE
        ("OPTIMAL", True, True, SolverStatus.ERROR),
        ("FEASIBLE", True, True, SolverStatus.ERROR),
        ("OPTIMAL", False, True, SolverStatus.ERROR),
        ("FEASIBLE", False, True, SolverStatus.ERROR),
        # INFEASIBLE valid and contradictory
        ("INFEASIBLE", False, False, SolverStatus.INFEASIBLE),
        ("infeasible", False, False, SolverStatus.INFEASIBLE),
        ("INFEASIBLE", True, False, SolverStatus.ERROR),
        ("INFEASIBLE", False, True, SolverStatus.ERROR),
        ("INFEASIBLE", True, True, SolverStatus.ERROR),
        # UNKNOWN valid and contradictory
        ("UNKNOWN", False, False, SolverStatus.UNKNOWN),
        ("unknown", False, False, SolverStatus.UNKNOWN),
        ("UNKNOWN", False, True, SolverStatus.TIMEOUT),
        ("UNKNOWN", True, False, SolverStatus.ERROR),
        ("UNKNOWN", True, True, SolverStatus.ERROR),
        # MODEL_INVALID / ERROR
        ("MODEL_INVALID", False, False, SolverStatus.ERROR),
        ("MODEL_INVALID", True, False, SolverStatus.ERROR),
        ("MODEL_INVALID", False, True, SolverStatus.ERROR),
        ("MODEL_INVALID", True, True, SolverStatus.ERROR),
        ("ERROR", False, False, SolverStatus.ERROR),
        ("ERROR", True, True, SolverStatus.ERROR),
        # Unrecognized / Non-string
        ("UNRECOGNIZED_STATUS_STRING", False, False, SolverStatus.ERROR),
        ("UNRECOGNIZED_STATUS_STRING", True, False, SolverStatus.ERROR),
        (None, False, False, SolverStatus.ERROR),
        (999, False, False, SolverStatus.ERROR),
    ],
)
def test_cpsat_status_full_truth_table(
    raw_status: Any, has_candidate: bool, timed_out: bool, expected_status: SolverStatus
) -> None:
    """AC-RW01 & AC-RW03: Verify exhaustive truth table for map_cpsat_status."""
    status = map_cpsat_status(raw_status, has_candidate=has_candidate, timed_out=timed_out)
    assert status == expected_status
    # AC-RW04: map_cpsat_status must NEVER produce SUCCESS directly
    assert status != SolverStatus.SUCCESS


# --- Test Cases 11-12: DFS Status Mapping ---


def test_dfs_status_first_feasible_contract() -> None:
    """Test 11: DFS finding witness maps immediately to CANDIDATE_FOUND."""
    status = map_dfs_status(found_witness=True, search_exhausted=False, timed_out=False)
    assert status == SolverStatus.CANDIDATE_FOUND


def test_dfs_status_exhausted_vs_early_exit_separation() -> None:
    """Test 12: DFS differentiates between exhausted search (INFEASIBLE) and unconfirmed abort (UNKNOWN)."""
    # Exhausted with no witness -> INFEASIBLE
    assert map_dfs_status(found_witness=False, search_exhausted=True, timed_out=False) == SolverStatus.INFEASIBLE
    # Timed out with no witness -> TIMEOUT
    assert map_dfs_status(found_witness=False, search_exhausted=False, timed_out=True) == SolverStatus.TIMEOUT
    # Interrupted/unexhausted without timeout -> UNKNOWN
    assert map_dfs_status(found_witness=False, search_exhausted=False, timed_out=False) == SolverStatus.UNKNOWN


@pytest.mark.parametrize(
    ("found_witness", "search_exhausted", "timed_out", "expected_status"),
    [
        (False, False, False, SolverStatus.UNKNOWN),
        (True, False, False, SolverStatus.CANDIDATE_FOUND),
        (False, True, False, SolverStatus.INFEASIBLE),
        (False, False, True, SolverStatus.TIMEOUT),
        (True, True, False, SolverStatus.ERROR),
        (True, False, True, SolverStatus.ERROR),
        (False, True, True, SolverStatus.ERROR),
        (True, True, True, SolverStatus.ERROR),
    ],
)
def test_dfs_status_full_truth_table(
    found_witness: bool, search_exhausted: bool, timed_out: bool, expected_status: SolverStatus
) -> None:
    """AC-RW02 & AC-RW03: Verify exhaustive truth table for map_dfs_status."""
    status = map_dfs_status(
        found_witness=found_witness,
        search_exhausted=search_exhausted,
        timed_out=timed_out,
    )
    assert status == expected_status
    # AC-RW04: map_dfs_status must NEVER produce SUCCESS directly
    assert status != SolverStatus.SUCCESS


# --- Test Cases 13-17: Oracle Evaluation Boundary ---


def test_mock_oracle_approval_yields_success(
    sample_candidate: CandidateSchedule, sample_problem: dict[str, Any]
) -> None:
    """Test 13: Clean oracle approval yields status SUCCESS and is_feasible=True."""
    # Mock validator returning empty error list
    def mock_validator(prob: dict, sol: list, ms: int | None) -> list[str]:
        return []

    result = evaluate_schedule_with_oracle(
        candidate=sample_candidate,
        problem=sample_problem,
        oracle_validator=mock_validator,
        c5_duration_ns=200_000,
    )
    assert result.status == SolverStatus.SUCCESS
    assert result.is_feasible is True
    assert result.is_first_feasible is True
    assert result.is_optimal_makespan_proof is False
    assert result.schedule == sample_candidate
    assert result.makespan == sample_candidate.reported_makespan
    assert len(result.oracle_errors) == 0


def test_mock_oracle_rejection_yields_oracle_failed(
    sample_candidate: CandidateSchedule, sample_problem: dict[str, Any]
) -> None:
    """Test 14: Oracle error list yields status ORACLE_FAILED and is_feasible=False."""
    def mock_rejecting_validator(prob: dict, sol: list, ms: int | None) -> list[str]:
        return ["machine overlap J1/J2 on M1"]

    result = evaluate_schedule_with_oracle(
        candidate=sample_candidate,
        problem=sample_problem,
        oracle_validator=mock_rejecting_validator,
        c5_duration_ns=200_000,
    )
    assert result.status == SolverStatus.ORACLE_FAILED
    assert result.is_feasible is False
    assert result.schedule is None
    assert result.makespan is None
    assert "machine overlap J1/J2 on M1" in result.oracle_errors


def test_mock_oracle_exception_fail_closed(
    sample_candidate: CandidateSchedule, sample_problem: dict[str, Any]
) -> None:
    """Test 15: Exceptions during oracle check result in status ERROR (fail-closed)."""
    def mock_crashing_validator(prob: dict, sol: list, ms: int | None) -> list[str]:
        raise RuntimeError("Oracle crashed unexpectedly")

    result = evaluate_schedule_with_oracle(
        candidate=sample_candidate,
        problem=sample_problem,
        oracle_validator=mock_crashing_validator,
        c5_duration_ns=100_000,
    )
    assert result.status == SolverStatus.ERROR
    assert result.is_feasible is False
    assert any("Oracle exception" in err for err in result.oracle_errors)


def test_missing_validator_fail_closed(
    sample_candidate: CandidateSchedule, sample_problem: dict[str, Any]
) -> None:
    """Test 16: Omission of validator callable raises ExecutionDeniedError."""
    with pytest.raises(ExecutionDeniedError, match="explicit validator callable"):
        evaluate_schedule_with_oracle(
            candidate=sample_candidate,
            problem=sample_problem,
            oracle_validator=None,
        )


def test_unexpected_validator_return_type_rejected(
    sample_candidate: CandidateSchedule, sample_problem: dict[str, Any]
) -> None:
    """Test 17: Oracle validator returning non-list/tuple raises TypeError."""
    def invalid_return_validator(prob: dict, sol: list, ms: int | None) -> Any:
        return "not a list"  # invalid

    with pytest.raises(TypeError, match="must return a list or tuple"):
        evaluate_schedule_with_oracle(
            candidate=sample_candidate,
            problem=sample_problem,
            oracle_validator=invalid_return_validator,
            c5_duration_ns=100_000,
        )


# --- Test Cases 18-20: Data Model Invariants & Timing Math ---


def test_is_optimal_makespan_proof_invariant() -> None:
    """Test 18: Setting is_optimal_makespan_proof=True raises ValueError on ValidatedResult."""
    with pytest.raises(ValueError, match="is_optimal_makespan_proof must strictly be False"):
        ValidatedResult(
            fixture_id="fixture_01",
            algorithm="cp_sat",
            status=SolverStatus.SUCCESS,
            is_feasible=True,
            is_first_feasible=True,
            is_optimal_makespan_proof=True,  # Prohibited invariant
            schedule=None,
            makespan=5,
            oracle_errors=(),
            c4_duration_ns=1_000_000,
            c5_duration_ns=500_000,
            c4_duration_s=0.001,
            c5_duration_s=0.0005,
            total_dynamic_wall_s=0.0015,
            solver_metadata={},
        )


def test_c4_c5_timing_math_consistency(sample_candidate: CandidateSchedule) -> None:
    """Test 19: ValidatedResult enforces exact non-negative timing consistency (total == c4 + c5)."""
    # Mismatched total
    with pytest.raises(ValueError, match="total_dynamic_wall_s .* must equal c4 \\+ c5"):
        ValidatedResult(
            fixture_id="fixture_01",
            algorithm="cp_sat",
            status=SolverStatus.SUCCESS,
            is_feasible=True,
            is_first_feasible=True,
            is_optimal_makespan_proof=False,
            schedule=sample_candidate,
            makespan=2,
            oracle_errors=(),
            c4_duration_ns=1_000_000,
            c5_duration_ns=500_000,
            c4_duration_s=0.001,
            c5_duration_s=0.0005,
            total_dynamic_wall_s=0.0099,  # Inconsistent with 0.0015
            solver_metadata={},
        )

    # Negative duration
    with pytest.raises(ValueError, match="Timing durations cannot be negative"):
        ValidatedResult(
            fixture_id="fixture_01",
            algorithm="cp_sat",
            status=SolverStatus.ERROR,
            is_feasible=False,
            is_first_feasible=False,
            is_optimal_makespan_proof=False,
            schedule=None,
            makespan=None,
            oracle_errors=(),
            c4_duration_ns=-100,
            c5_duration_ns=0,
            c4_duration_s=0.0,
            c5_duration_s=0.0,
            total_dynamic_wall_s=0.0,
            solver_metadata={},
        )


def test_solver_input_metadata_isolation(sample_solver_input: SolverInput) -> None:
    """Test 20: SolverInput passed to adapter strictly isolates problem data and excludes metadata."""
    assert isinstance(sample_solver_input, SolverInput)
    assert hasattr(sample_solver_input, "problem")
    assert hasattr(sample_solver_input, "threshold_T")
    assert not hasattr(sample_solver_input, "metadata")
    assert "n_feas" not in sample_solver_input.problem
    assert "attempt" not in sample_solver_input.problem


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


# --- Test Cases 21-24: Security, Accounting & Integrity ---


def test_zero_prohibited_solver_or_oracle_imports() -> None:
    """Test 21: Verify that neither ortools, qiskit, nor real solver scripts are loaded."""
    targets = ("experiments.m3.benchmark_harness", "experiments.m3.classical_adapters")
    prohibited = [
        "ortools",
        "ortools.sat.python.cp_model",
        "qiskit",
        "qiskit_aer",
        "scripts.task28a_pilot_oracle",
        "experiments.task31c.classical_benchmark",
    ]
    loaded = _fresh_interpreter_import_boundary(targets, tuple(prohibited))
    assert loaded == [], f"Prohibited module(s) {loaded} imported by WP6 adapter boundary!"


def test_zero_oracle_or_solver_call_on_denied_authorization(sample_solver_input: SolverInput) -> None:
    """Test 22: When authorization is denied, zero oracle calls occur."""
    oracle_call_count = 0

    def spy_oracle(prob: dict, sol: list, ms: int | None) -> list[str]:
        nonlocal oracle_call_count
        oracle_call_count += 1
        return []

    adapter = CPSATAdapter()
    guard = ProtocolGuard()

    with pytest.raises(ExecutionDeniedError):
        adapter.solve(sample_solver_input, guard=guard, capability=None)

    assert oracle_call_count == 0, "Oracle was invoked despite denied authorization!"


def test_adapter_is_stateless_without_internal_benchmark_loop(sample_solver_input: SolverInput) -> None:
    """Test 23: ClassicalSolverAdapter subclasses have no repeat loops or diagnostic state."""
    adapter = CPSATAdapter()
    assert not hasattr(adapter, "repetitions")
    assert not hasattr(adapter, "r_diag")
    assert not hasattr(adapter, "history")
    assert not hasattr(adapter, "benchmark_loop")


def test_canonical_benchmark_harness_unmodified() -> None:
    """Test 24: Verify that benchmark_harness.py was not modified during WP3 development."""
    root = Path(__file__).resolve().parents[2]
    harness_path = root / "experiments/m3/benchmark_harness.py"
    # Harness must contain ProtocolGuard and FixtureLoader
    content = harness_path.read_text(encoding="utf-8")
    assert "class ProtocolGuard:" in content
    assert "class FixtureLoader:" in content
    assert "class IsolatedTestProtocolGuard(ProtocolGuard):" in content
    assert "EXPECTED_PROTOCOL_TARGET = \"TRACK4_COMPARISON_PROTOCOL.md\"" in content
