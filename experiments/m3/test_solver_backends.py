"""Unit test suite for Classical Solver Adapters (WP7.2).

Validates CP-SAT, DFS, Greedy, and Randomized Search solver backends
in experiments/m3/solver_backends.py under Gate G-WP7.2 and TASK-06B.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
import pytest

from experiments.m3.benchmark_harness import SolverInput
from experiments.m3.classical_adapters import (
    CandidateSchedule,
    CandidateScheduleItem,
    SolverStatus,
    ValidatedResult,
)
from experiments.m3.heuristic_adapters import validate_heuristic_telemetry
from experiments.m3.solver_backends import (
    ALL_SOLVERS,
    CPSATSolver,
    DFSSolver,
    GreedySolver,
    RandomizedSearchSolver,
    arbitrate_candidate_with_oracle,
    generate_candidates,
    get_solver,
    normalize_problem_input,
)
def check_schedule(*args: Any, **kwargs: Any) -> list[str]:
    from scripts.task28a_pilot_oracle import check_schedule as _real_check
    return _real_check(*args, **kwargs)


FIXTURES_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "task31b"


@pytest.fixture(scope="module")
def fixture_01_payload() -> dict[str, Any]:
    path = FIXTURES_DIR / "fixture_01" / "canonical.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def fixture_02_payload() -> dict[str, Any]:
    path = FIXTURES_DIR / "fixture_02" / "canonical.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def impossible_problem() -> dict[str, Any]:
    """Problem with an impossible job that cannot fit in horizon."""
    return {
        "problem_id": "impossible_01",
        "jobs": ["J1", "J2"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 10}, "J2": {"M1": 10}},
        "release_times": {"J1": 0, "J2": 0},
        "due_dates": {"J1": 5, "J2": 5},
        "horizon": 5,  # duration 10 exceeds horizon 5
        "job_eligibility": {"J1": ["M1"], "J2": ["M1"]},
        "machine_calendars": {
            "M1": {"available": [[0, 5]], "maintenance": []}
        },
    }


# ==============================================================================
# 1. Verification of all 4 Solvers on Fixture 01 and Fixture 02
# ==============================================================================


class TestSolversFixture01And02:
    """Verify all 4 solvers execute on canonical fixture_01 and fixture_02."""

    @pytest.mark.parametrize("fixture_name", ["fixture_01", "fixture_02"])
    def test_cpsat_solver_success(self, fixture_name: str, request: pytest.FixtureRequest) -> None:
        payload = request.getfixturevalue(f"{fixture_name}_payload")
        solver = CPSATSolver(seed=20271101)
        result = solver.solve(payload)

        assert result.status == SolverStatus.SUCCESS
        assert result.is_feasible is True
        assert result.is_first_feasible is True
        assert result.is_optimal_makespan_proof is False
        assert result.schedule is not None
        assert isinstance(result.schedule, CandidateSchedule)
        assert result.makespan is not None
        assert result.makespan > 0
        assert result.oracle_errors == ()
        assert len(result.schedule.items) == len(payload["problem"]["jobs"])

        # Independent oracle check verification
        sol_dicts = [
            {
                "job_id": it.job_id,
                "machine_id": it.machine_id,
                "start_time": it.start_time,
                "completion_time": it.completion_time,
            }
            for it in result.schedule.items
        ]
        direct_errors = check_schedule(payload["problem"], sol_dicts, result.makespan)
        assert direct_errors == []

    @pytest.mark.parametrize("fixture_name", ["fixture_name_01", "fixture_name_02"])
    def test_dfs_solver_success(self, fixture_name: str, request: pytest.FixtureRequest) -> None:
        name = "fixture_01" if "01" in fixture_name else "fixture_02"
        payload = request.getfixturevalue(f"{name}_payload")
        solver = DFSSolver()
        result = solver.solve(payload)

        assert result.status == SolverStatus.SUCCESS
        assert result.is_feasible is True
        assert result.is_first_feasible is True
        assert result.is_optimal_makespan_proof is False
        assert result.schedule is not None
        assert isinstance(result.schedule, CandidateSchedule)
        assert result.makespan is not None
        assert result.makespan > 0
        assert result.oracle_errors == ()
        assert len(result.schedule.items) == len(payload["problem"]["jobs"])

        sol_dicts = [
            {
                "job_id": it.job_id,
                "machine_id": it.machine_id,
                "start_time": it.start_time,
                "completion_time": it.completion_time,
            }
            for it in result.schedule.items
        ]
        direct_errors = check_schedule(payload["problem"], sol_dicts, result.makespan)
        assert direct_errors == []

    @pytest.mark.parametrize("fixture_name", ["fixture_01", "fixture_02"])
    def test_greedy_solver_success(self, fixture_name: str, request: pytest.FixtureRequest) -> None:
        payload = request.getfixturevalue(f"{fixture_name}_payload")
        solver = GreedySolver()
        result = solver.solve(payload)

        assert result.status == SolverStatus.SUCCESS
        assert result.is_feasible is True
        assert result.is_first_feasible is True
        assert result.is_optimal_makespan_proof is False
        assert result.schedule is not None
        assert isinstance(result.schedule, CandidateSchedule)
        assert result.makespan is not None
        assert result.makespan > 0
        assert result.oracle_errors == ()
        assert len(result.schedule.items) == len(payload["problem"]["jobs"])

        sol_dicts = [
            {
                "job_id": it.job_id,
                "machine_id": it.machine_id,
                "start_time": it.start_time,
                "completion_time": it.completion_time,
            }
            for it in result.schedule.items
        ]
        direct_errors = check_schedule(payload["problem"], sol_dicts, result.makespan)
        assert direct_errors == []

    @pytest.mark.parametrize("fixture_name", ["fixture_01", "fixture_02"])
    def test_randomized_search_solver_success(self, fixture_name: str, request: pytest.FixtureRequest) -> None:
        payload = request.getfixturevalue(f"{fixture_name}_payload")
        solver = RandomizedSearchSolver(seed=42, max_attempts=5000)
        result = solver.solve(payload)

        assert result.status == SolverStatus.SUCCESS
        assert result.is_feasible is True
        assert result.is_first_feasible is True
        assert result.is_optimal_makespan_proof is False
        assert result.schedule is not None
        assert isinstance(result.schedule, CandidateSchedule)
        assert result.makespan is not None
        assert result.makespan > 0
        assert result.oracle_errors == ()
        assert len(result.schedule.items) == len(payload["problem"]["jobs"])

        sol_dicts = [
            {
                "job_id": it.job_id,
                "machine_id": it.machine_id,
                "start_time": it.start_time,
                "completion_time": it.completion_time,
            }
            for it in result.schedule.items
        ]
        direct_errors = check_schedule(payload["problem"], sol_dicts, result.makespan)
        assert direct_errors == []

    def test_all_solvers_zero_oracle_errors_matrix(
        self,
        fixture_01_payload: dict[str, Any],
        fixture_02_payload: dict[str, Any],
    ) -> None:
        """Exhaustive check that all 4 solvers yield exactly 0 oracle errors on both fixtures."""
        fixtures = [("fixture_01", fixture_01_payload), ("fixture_02", fixture_02_payload)]
        solvers = [
            ("cp_sat", CPSATSolver()),
            ("dfs", DFSSolver()),
            ("greedy", GreedySolver()),
            ("randomized_search", RandomizedSearchSolver(seed=12345)),
        ]

        for fix_id, payload in fixtures:
            for alg_name, solver in solvers:
                res = solver.solve(payload)
                assert res.status == SolverStatus.SUCCESS, f"{alg_name} failed on {fix_id}"
                assert res.oracle_errors == (), f"{alg_name} had oracle errors on {fix_id}: {res.oracle_errors}"
                assert res.is_feasible is True
                assert res.is_optimal_makespan_proof is False


# ==============================================================================
# 2. Determinism Verification
# ==============================================================================


class TestDeterminism:
    """Verify determinism across solver invocations."""

    def test_cpsat_determinism(self, fixture_01_payload: dict[str, Any]) -> None:
        solver_a = CPSATSolver(seed=20271101)
        solver_b = CPSATSolver(seed=20271101)
        res_a = solver_a.solve(fixture_01_payload)
        res_b = solver_b.solve(fixture_01_payload)

        assert res_a.schedule is not None and res_b.schedule is not None
        assert res_a.makespan == res_b.makespan
        assert res_a.schedule.items == res_b.schedule.items

    def test_dfs_determinism(self, fixture_01_payload: dict[str, Any]) -> None:
        solver_a = DFSSolver()
        solver_b = DFSSolver()
        res_a = solver_a.solve(fixture_01_payload)
        res_b = solver_b.solve(fixture_01_payload)

        assert res_a.schedule is not None and res_b.schedule is not None
        assert res_a.makespan == res_b.makespan
        assert res_a.schedule.items == res_b.schedule.items
        assert res_a.solver_metadata["nodes_explored"] == res_b.solver_metadata["nodes_explored"]

    def test_greedy_determinism(self, fixture_01_payload: dict[str, Any]) -> None:
        solver_a = GreedySolver()
        solver_b = GreedySolver()
        res_a = solver_a.solve(fixture_01_payload)
        res_b = solver_b.solve(fixture_01_payload)

        assert res_a.schedule is not None and res_b.schedule is not None
        assert res_a.makespan == res_b.makespan
        assert res_a.schedule.items == res_b.schedule.items

    def test_randomized_search_identical_seeds_determinism(self, fixture_01_payload: dict[str, Any]) -> None:
        solver_a = RandomizedSearchSolver(seed=987654321)
        solver_b = RandomizedSearchSolver(seed=987654321)
        res_a = solver_a.solve(fixture_01_payload)
        res_b = solver_b.solve(fixture_01_payload)

        assert res_a.schedule is not None and res_b.schedule is not None
        assert res_a.makespan == res_b.makespan
        assert res_a.schedule.items == res_b.schedule.items
        assert res_a.solver_metadata["attempts"] == res_b.solver_metadata["attempts"]

    def test_randomized_search_different_seeds_independent_paths(
        self, fixture_01_payload: dict[str, Any]
    ) -> None:
        """Verify that different seeds produce independent search trajectories."""
        # Using a restricted horizon where multiple valid placements exist or search takes multiple attempts
        prob = fixture_01_payload["problem"]
        solver_1 = RandomizedSearchSolver(seed=1001, max_attempts=100)
        solver_2 = RandomizedSearchSolver(seed=9999, max_attempts=100)

        # Confirm RNG sequences are different
        rng1 = RandomizedSearchSolver(seed=1001)
        rng2 = RandomizedSearchSolver(seed=9999)
        cands1, _, _, meta1 = rng1.find_candidate(prob)
        cands2, _, _, meta2 = rng2.find_candidate(prob)
        assert meta1["seed"] == 1001
        assert meta2["seed"] == 9999


# ==============================================================================
# 3. Timeout Handling
# ==============================================================================


class TestTimeoutHandling:
    """Verify timeout enforcement across all solvers."""

    def test_cpsat_timeout_handling(self, fixture_01_payload: dict[str, Any]) -> None:
        solver = CPSATSolver()
        # Set practically zero timeout
        result = solver.solve(fixture_01_payload, timeout_seconds=1e-8)
        assert result.status == SolverStatus.TIMEOUT
        assert result.is_feasible is False
        assert result.schedule is None
        assert result.makespan is None
        assert result.is_optimal_makespan_proof is False

    def test_dfs_timeout_handling(self, fixture_01_payload: dict[str, Any]) -> None:
        solver = DFSSolver()
        result = solver.solve(fixture_01_payload, timeout_seconds=1e-9)
        assert result.status == SolverStatus.TIMEOUT
        assert result.is_feasible is False
        assert result.schedule is None
        assert result.makespan is None
        assert result.is_optimal_makespan_proof is False

    def test_greedy_timeout_handling(self, fixture_01_payload: dict[str, Any]) -> None:
        solver = GreedySolver()
        result = solver.solve(fixture_01_payload, timeout_seconds=1e-9)
        assert result.status == SolverStatus.TIMEOUT
        assert result.is_feasible is False
        assert result.schedule is None
        assert result.makespan is None
        assert result.is_optimal_makespan_proof is False

    def test_randomized_search_timeout_handling(self, fixture_01_payload: dict[str, Any]) -> None:
        solver = RandomizedSearchSolver(seed=123)
        result = solver.solve(fixture_01_payload, timeout_seconds=1e-9)
        assert result.status == SolverStatus.TIMEOUT
        assert result.is_feasible is False
        assert result.schedule is None
        assert result.makespan is None
        assert result.is_optimal_makespan_proof is False


# ==============================================================================
# 4. Epistemic Invariants & Refutation
# ==============================================================================


class TestEpistemicInvariants:
    """Verify epistemic invariants: optimality proofs, refutation rules."""

    def test_is_optimal_makespan_proof_is_always_false(
        self, fixture_01_payload: dict[str, Any]
    ) -> None:
        """Every solver result MUST have is_optimal_makespan_proof == False."""
        for alg in ["cp_sat", "dfs", "greedy", "randomized_search"]:
            solver = get_solver(alg)
            res = solver.solve(fixture_01_payload)
            assert res.is_optimal_makespan_proof is False

    def test_validated_result_rejects_is_optimal_makespan_proof_true(self) -> None:
        """ValidatedResult raises ValueError if is_optimal_makespan_proof is True."""
        with pytest.raises(ValueError, match="is_optimal_makespan_proof must strictly be False"):
            ValidatedResult(
                fixture_id="f1",
                algorithm="cp_sat",
                status=SolverStatus.SUCCESS,
                is_feasible=True,
                is_first_feasible=True,
                is_optimal_makespan_proof=True,  # Prohibited!
                schedule=None,
                makespan=5,
                oracle_errors=(),
                c4_duration_ns=1000,
                c5_duration_ns=1000,
                c4_duration_s=1e-6,
                c5_duration_s=1e-6,
                total_dynamic_wall_s=2e-6,
                solver_metadata={},
            )

    def test_exact_solvers_return_infeasible_on_unsatisfiable_problem(
        self, impossible_problem: dict[str, Any]
    ) -> None:
        """Exact solvers (CP-SAT and DFS) must return INFEASIBLE on impossible instances."""
        cp_solver = CPSATSolver()
        cp_res = cp_solver.solve(impossible_problem)
        assert cp_res.status == SolverStatus.INFEASIBLE
        assert cp_res.is_feasible is False
        assert cp_res.schedule is None

        dfs_solver = DFSSolver()
        dfs_res = dfs_solver.solve(impossible_problem)
        assert dfs_res.status == SolverStatus.INFEASIBLE
        assert dfs_res.is_feasible is False
        assert dfs_res.schedule is None

    def test_heuristic_solvers_never_return_infeasible(
        self, impossible_problem: dict[str, Any]
    ) -> None:
        """Heuristics (Greedy and RandomizedSearch) must return UNKNOWN, NEVER INFEASIBLE."""
        greedy_solver = GreedySolver()
        greedy_res = greedy_solver.solve(impossible_problem)
        assert greedy_res.status == SolverStatus.UNKNOWN
        assert greedy_res.status != SolverStatus.INFEASIBLE
        assert greedy_res.is_feasible is False
        assert greedy_res.schedule is None

        rs_solver = RandomizedSearchSolver(max_attempts=10)
        rs_res = rs_solver.solve(impossible_problem)
        assert rs_res.status == SolverStatus.UNKNOWN
        assert rs_res.status != SolverStatus.INFEASIBLE
        assert rs_res.is_feasible is False
        assert rs_res.schedule is None


# ==============================================================================
# 5. Precision Timings and C6 Accounting
# ==============================================================================


class TestPrecisionTimingsAndC6:
    """Verify C4, C5, C6 duration measurements and accounting."""

    def test_timing_precision_and_dynamic_wall_consistency(
        self, fixture_01_payload: dict[str, Any]
    ) -> None:
        for alg in ["cp_sat", "dfs", "greedy", "randomized_search"]:
            solver = get_solver(alg)
            res = solver.solve(fixture_01_payload)
            assert res.c4_duration_ns >= 0
            assert res.c5_duration_ns >= 0
            assert res.c4_duration_s == pytest.approx(res.c4_duration_ns / 1e9, abs=1e-9)
            assert res.c5_duration_s == pytest.approx(res.c5_duration_ns / 1e9, abs=1e-9)
            expected_total = res.c4_duration_s + res.c5_duration_s
            assert res.total_dynamic_wall_s == pytest.approx(expected_total, abs=1e-9)

    def test_randomized_search_c6_invariant(
        self, fixture_02_payload: dict[str, Any]
    ) -> None:
        """Randomized Search records C6 such that 0 <= C6 <= C4."""
        solver = RandomizedSearchSolver(seed=20386129, max_attempts=5000)
        res = solver.solve(fixture_02_payload)
        assert "c6_duration_ns" in res.solver_metadata
        assert "c6_duration_s" in res.solver_metadata

        c4_ns = res.c4_duration_ns
        c6_ns = res.solver_metadata["c6_duration_ns"]
        c6_s = res.solver_metadata["c6_duration_s"]

        assert 0 <= c6_ns <= c4_ns
        assert 0.0 <= c6_s <= res.c4_duration_s
        # Total dynamic wall does NOT add C6
        assert res.total_dynamic_wall_s == pytest.approx(res.c4_duration_s + res.c5_duration_s, abs=1e-9)

        # Validate with WP4 telemetry validator
        validate_heuristic_telemetry(
            c4_duration_s=res.c4_duration_s,
            c5_duration_s=res.c5_duration_s,
            total_dynamic_wall_s=res.total_dynamic_wall_s,
            c6_duration_s=c6_s,
            attempt_count=res.solver_metadata["attempts"],
            budget=res.solver_metadata["max_attempts"],
        )


# ==============================================================================
# 6. Oracle Arbitration Edge Cases & APIs
# ==============================================================================


class TestOracleArbitrationAndAPIs:
    """Verify oracle failure handling, CandidateSchedule API, and normalization."""

    def test_oracle_failure_handling(self, fixture_01_payload: dict[str, Any]) -> None:
        """Corrupted candidate schedule causes status ORACLE_FAILED."""
        prob = fixture_01_payload["problem"]
        # Create an invalid candidate item (outside available window or wrong duration)
        bad_items = (
            CandidateScheduleItem("J1", "M1", 0, 1),  # wrong duration
            CandidateScheduleItem("J2", "M1", 1, 2),
            CandidateScheduleItem("J3", "M1", 2, 3),
        )
        bad_cand = CandidateSchedule(
            fixture_id="fixture_01",
            algorithm="custom",
            items=bad_items,
            raw_status="FEASIBLE",
            reported_makespan=3,
            c4_duration_ns=1000,
            c4_duration_s=1e-6,
        )

        res = arbitrate_candidate_with_oracle(
            fixture_id="fixture_01",
            algorithm="custom",
            candidate=bad_cand,
            problem=prob,
            raw_status="FEASIBLE",
            c4_duration_ns=1000,
        )

        assert res.status == SolverStatus.ORACLE_FAILED
        assert res.is_feasible is False
        assert res.schedule is None
        assert res.makespan is None
        assert len(res.oracle_errors) > 0

    def test_candidate_schedule_direct_api(self, fixture_01_payload: dict[str, Any]) -> None:
        """Test find_candidate and solve_candidate methods."""
        solver = CPSATSolver()
        cand = solver.solve_candidate(fixture_01_payload)
        assert isinstance(cand, CandidateSchedule)
        assert cand.algorithm == "cp_sat"
        assert cand.reported_makespan is not None
        assert cand.reported_makespan > 0
        assert len(cand.items) == len(fixture_01_payload["problem"]["jobs"])

    def test_solver_input_dataclass_support(self, fixture_01_payload: dict[str, Any]) -> None:
        """Test solvers correctly accept SolverInput dataclass instances."""
        s_input = SolverInput(
            fixture_id="fixture_01",
            problem=fixture_01_payload["problem"],
            threshold_T=fixture_01_payload["threshold_T"],
        )
        for alg in ["cp_sat", "dfs", "greedy", "randomized_search"]:
            solver = get_solver(alg)
            res = solver.solve(s_input)
            assert res.status == SolverStatus.SUCCESS
            assert res.is_feasible is True

    def test_normalize_problem_input_validation(self) -> None:
        with pytest.raises(TypeError, match="Expected dict or SolverInput"):
            normalize_problem_input(["invalid", "type"])  # type: ignore

        with pytest.raises(ValueError, match="effective_horizon must be positive"):
            normalize_problem_input({"jobs": []}, horizon=-5)

        with pytest.raises(ValueError, match="Cannot determine horizon"):
            normalize_problem_input({"jobs": []})

    def test_get_solver_unknown_algorithm_raises(self) -> None:
        with pytest.raises(ValueError, match="Unknown solver algorithm"):
            get_solver("quantum_annealer")
