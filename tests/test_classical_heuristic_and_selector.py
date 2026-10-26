"""Focused automated tests for QIT Solver Task 2: Classical Heuristic and Deterministic Selector."""

from __future__ import annotations

import json
import subprocess
import sys
import pytest

from qit_solver.classical_heuristic import solve_classical_heuristic
from qit_solver.constants import (
    AUTO_SOLVER_ID,
    CLASSICAL_HEURISTIC_SOLVER_ID,
    CP_SAT_SOLVER_ID,
    DEFAULT_EXACT_SAFETY_GUARD,
    DEFAULT_EXACT_SEARCH_SPACE_LIMIT,
    EXACT_REFERENCE_SOLVER_ID,
)
from qit_solver.exact_reference import solve_exact_reference
from qit_solver.exceptions import (
    ProblemValidationError,
    SolutionValidationError,
    SolverExecutionError,
)
from qit_solver.model import (
    ResourceAllocationProblem,
    load_problem_from_json,
    parse_problem_dict,
)
from qit_solver.selector import compute_exact_search_space, select_solver
from qit_solver.service import solve
from qit_solver.validator import (
    CandidateAssignment,
    validate_candidate_solution,
)


def make_problem_fixture(
    num_tasks: int = 4,
    num_resources: int = 2,
    capacities: dict[str, int] | None = None,
    drop_enabled: bool = True,
    eligibility_map: dict[str, list[str]] | None = None,
    cost_step: float = 1.0,
) -> ResourceAllocationProblem:
    tasks = [f"T{i}" for i in range(num_tasks)]
    resources = [f"R{j}" for j in range(num_resources)]
    if capacities is None:
        # Default capacity: ceiling distribution
        cap_val = (num_tasks // num_resources) + 1
        capacities = {r: cap_val for r in resources}

    cost_matrix: dict[str, dict[str, float]] = {}
    for i, t in enumerate(tasks):
        cost_matrix[t] = {}
        for j, r in enumerate(resources):
            cost_matrix[t][r] = float((i + 1) * 2.0 + (j + 1) * cost_step)
        if drop_enabled:
            cost_matrix[t]["DROP"] = 50.0 + i * 5.0

    return ResourceAllocationProblem(
        problem_id=f"fixture_N{num_tasks}_R{num_resources}",
        problem_type="constrained_resource_allocation",
        tasks=tasks,
        resources=resources,
        capacities=capacities,
        cost_matrix=cost_matrix,
        drop_enabled=drop_enabled,
        drop_option="DROP",
        task_eligibility=eligibility_map,
    )


# 1. Small search space selects exact_reference
def test_small_search_space_selects_exact_reference():
    prob = make_problem_fixture(num_tasks=4, num_resources=2, drop_enabled=True)
    # Search space: 3^4 = 81 <= DEFAULT_EXACT_SEARCH_SPACE_LIMIT (10_000)
    decision = select_solver(prob, threshold=DEFAULT_EXACT_SEARCH_SPACE_LIMIT)
    assert decision.selected_solver == EXACT_REFERENCE_SOLVER_ID
    assert decision.estimated_exact_search_space == 81
    assert decision.configured_threshold == DEFAULT_EXACT_SEARCH_SPACE_LIMIT
    assert "within" in decision.selection_reason


# 2. Large search space selects classical_heuristic
def test_large_search_space_selects_classical_heuristic():
    prob = make_problem_fixture(num_tasks=12, num_resources=4, drop_enabled=True)
    # Search space: 5^12 = 244,140,625 > 10_000
    decision = select_solver(prob, threshold=DEFAULT_EXACT_SEARCH_SPACE_LIMIT)
    assert decision.selected_solver == CLASSICAL_HEURISTIC_SOLVER_ID
    assert decision.estimated_exact_search_space == 5**12
    assert decision.configured_threshold == DEFAULT_EXACT_SEARCH_SPACE_LIMIT
    assert "exceeds" in decision.selection_reason


# 3. Selection is based on eligible search-space product, not fixed resource count
def test_selection_based_on_eligible_search_space_product():
    # 8 tasks, 4 resources + DROP = 5 options without eligibility => 5^8 = 390,625
    # With eligibility restricted to 1 option each => 1^8 = 1
    restricted_eligibility = {f"T{i}": ["R0"] for i in range(8)}
    prob_restricted = make_problem_fixture(
        num_tasks=8,
        num_resources=4,
        capacities={"R0": 8, "R1": 2, "R2": 2, "R3": 2},
        drop_enabled=True,
        eligibility_map=restricted_eligibility,
    )
    decision = select_solver(prob_restricted, threshold=100)
    assert decision.estimated_exact_search_space == 1
    assert decision.selected_solver == EXACT_REFERENCE_SOLVER_ID

    # With eligibility providing 4 options each => 4^8 = 65,536
    unrestricted_eligibility = {f"T{i}": ["R0", "R1", "R2", "R3"] for i in range(8)}
    prob_unrestricted = make_problem_fixture(
        num_tasks=8,
        num_resources=4,
        capacities={"R0": 8, "R1": 2, "R2": 2, "R3": 2},
        drop_enabled=False,
        eligibility_map=unrestricted_eligibility,
    )
    decision2 = select_solver(prob_unrestricted, threshold=1000)
    assert decision2.estimated_exact_search_space == 4**8
    assert decision2.selected_solver == CLASSICAL_HEURISTIC_SOLVER_ID


# 4. Selector is deterministic
def test_selector_is_deterministic():
    prob = make_problem_fixture(num_tasks=6, num_resources=3, drop_enabled=True)
    d1 = select_solver(prob)
    d2 = select_solver(prob)
    assert d1 == d2
    assert d1.to_dict() == d2.to_dict()


# 5. Selection reason and estimate are exposed
def test_selection_reason_and_estimate_exposed():
    prob = make_problem_fixture(num_tasks=3, num_resources=2, drop_enabled=True)
    decision = select_solver(prob, threshold=50)
    # 3 tasks, 3 options each => 27 <= 50
    assert decision.estimated_exact_search_space == 27
    assert decision.configured_threshold == 50
    assert len(decision.selection_reason) > 0


# 6. Heuristic does not call exact solver (monkey-patch test)
def test_heuristic_does_not_call_exact_solver(monkeypatch):
    def forbidden_call(*args, **kwargs):
        raise AssertionError("Exhaustive exact solver was called by heuristic!")

    monkeypatch.setattr("qit_solver.exact_reference.solve_exact_reference", forbidden_call)

    prob = make_problem_fixture(num_tasks=6, num_resources=2, drop_enabled=True)
    candidate = solve_classical_heuristic(prob)
    assert candidate.solver_id == CLASSICAL_HEURISTIC_SOLVER_ID
    assert candidate.assignment is not None


# 7. Heuristic does not require known optimum
def test_heuristic_operates_without_known_optimum():
    # Freshly generated problem with no precomputed benchmark metadata or optimum
    prob = make_problem_fixture(num_tasks=8, num_resources=3, drop_enabled=True)
    assert prob.metadata is None or "exact_optimum" not in prob.metadata
    cand = solve_classical_heuristic(prob)
    assert cand.solver_status == "SUCCESS"
    assert cand.solver_reported_objective is not None
    # Validate independently
    report = validate_candidate_solution(prob, cand)
    assert report.is_feasible


# 8. Heuristic returns feasible solution for representative DROP-enabled problem
def test_heuristic_drop_enabled_feasibility():
    # Capacity is 0 on all real resources, forcing DROP
    prob = make_problem_fixture(
        num_tasks=4,
        num_resources=2,
        capacities={"R0": 0, "R1": 0},
        drop_enabled=True,
    )
    cand = solve_classical_heuristic(prob)
    report = validate_candidate_solution(prob, cand)
    assert report.is_feasible
    assert all(cand.assignment[t] == "DROP" for t in prob.tasks)


# 9. Heuristic returns feasible solution for representative DROP-disabled feasible problem
def test_heuristic_drop_disabled_feasibility():
    prob = make_problem_fixture(
        num_tasks=6,
        num_resources=3,
        capacities={"R0": 2, "R1": 2, "R2": 2},
        drop_enabled=False,
    )
    cand = solve_classical_heuristic(prob)
    report = validate_candidate_solution(prob, cand)
    assert report.is_feasible
    assert report.total_capacity_violations == 0


# 10. Eligibility restrictions are respected by heuristic
def test_heuristic_respects_eligibility_restrictions():
    # Task 0 only allowed R0, Task 1 only allowed R1
    eligibility = {
        "T0": ["R0"],
        "T1": ["R1"],
        "T2": ["R0", "R1", "DROP"],
    }
    prob = make_problem_fixture(
        num_tasks=3,
        num_resources=2,
        capacities={"R0": 2, "R1": 2},
        drop_enabled=True,
        eligibility_map=eligibility,
    )
    cand = solve_classical_heuristic(prob)
    assert cand.assignment["T0"] == "R0"
    assert cand.assignment["T1"] == "R1"
    report = validate_candidate_solution(prob, cand)
    assert report.is_feasible


# 11. Capacities are respected by heuristic
def test_heuristic_respects_capacities():
    prob = make_problem_fixture(
        num_tasks=5,
        num_resources=2,
        capacities={"R0": 1, "R1": 1},
        drop_enabled=True,
    )
    cand = solve_classical_heuristic(prob)
    report = validate_candidate_solution(prob, cand)
    assert report.is_feasible
    assert report.resource_usage["R0"] <= 1
    assert report.resource_usage["R1"] <= 1


# 12. DROP semantics are respected
def test_heuristic_drop_semantics():
    # Extremely expensive drop penalty makes heuristic use real resources if capacity exists
    prob = make_problem_fixture(
        num_tasks=2,
        num_resources=2,
        capacities={"R0": 1, "R1": 1},
        drop_enabled=True,
    )
    cand = solve_classical_heuristic(prob)
    assert "DROP" not in cand.assignment.values()


# 13. Identical input/configuration gives deterministic assignment and objective
def test_heuristic_deterministic_behavior():
    prob = make_problem_fixture(num_tasks=7, num_resources=3, drop_enabled=True)
    res1 = solve_classical_heuristic(prob)
    res2 = solve_classical_heuristic(prob)
    assert res1.assignment == res2.assignment
    assert res1.solver_reported_objective == res2.solver_reported_objective
    assert res1.metadata == res2.metadata


# 14. Heuristic candidate passes independent validator
def test_heuristic_candidate_passes_validator():
    prob = make_problem_fixture(num_tasks=5, num_resources=2, drop_enabled=True)
    cand = solve_classical_heuristic(prob)
    report = validate_candidate_solution(prob, cand)
    assert report.is_structurally_valid
    assert report.is_feasible
    assert report.validation_status == "VALID"
    assert report.objective_integrity_status == "MATCH"
    assert report.is_objective_consistent is True


# 15. Deliberately corrupted heuristic candidate is rejected by validator/service
def test_corrupted_heuristic_candidate_rejected():
    prob = make_problem_fixture(
        num_tasks=4,
        num_resources=2,
        capacities={"R0": 2, "R1": 2},
        drop_enabled=False,
    )
    # Corrupt by assigning 3 tasks to R0 (capacity 2)
    corrupted_candidate = CandidateAssignment(
        assignment={"T0": "R0", "T1": "R0", "T2": "R0", "T3": "R1"},
        solver_reported_objective=10.0,
        solver_id=CLASSICAL_HEURISTIC_SOLVER_ID,
    )
    report = validate_candidate_solution(prob, corrupted_candidate)
    assert not report.is_feasible
    assert report.capacity_violations["R0"] == 1
    assert report.validation_status == "INFEASIBLE"

    with pytest.raises(SolutionValidationError, match="failed independent validation"):
        solve(prob, candidate=corrupted_candidate)


# 16. Deliberately false heuristic-reported objective is rejected
def test_false_heuristic_reported_objective_rejected():
    prob = make_problem_fixture(num_tasks=3, num_resources=2, drop_enabled=True)
    cand = solve_classical_heuristic(prob)
    corrupted_obj_candidate = CandidateAssignment(
        assignment=cand.assignment,
        solver_reported_objective=-9999.0,  # Deliberately false objective
        solver_id=CLASSICAL_HEURISTIC_SOLVER_ID,
    )
    with pytest.raises(SolutionValidationError, match="objective integrity"):
        solve(prob, candidate=corrupted_obj_candidate)


# 17. Auto service path executes exact solver for small problem
def test_auto_path_executes_exact_for_small_problem():
    prob = make_problem_fixture(num_tasks=3, num_resources=2, drop_enabled=True)
    # Search space: 3^3 = 27
    result = solve(prob, solver_id=AUTO_SOLVER_ID, threshold=100, prefer_cp_sat=False)
    assert result.solver_id == EXACT_REFERENCE_SOLVER_ID
    assert result.solver_status == "OPTIMAL"
    assert result.metadata["requested_solver"] == AUTO_SOLVER_ID
    assert result.metadata["selected_solver"] == EXACT_REFERENCE_SOLVER_ID
    assert result.metadata["estimated_exact_search_space"] == 27
    assert "within" in result.metadata["selection_reason"]


# 18. Auto service path executes heuristic for large problem
def test_auto_path_executes_heuristic_for_large_problem():
    prob = make_problem_fixture(num_tasks=8, num_resources=3, drop_enabled=True)
    # Search space: 4^8 = 65,536 > 1000
    result = solve(prob, solver_id=AUTO_SOLVER_ID, threshold=1000, prefer_cp_sat=False)
    assert result.solver_id == CLASSICAL_HEURISTIC_SOLVER_ID
    assert result.solver_status == "SUCCESS"
    assert result.metadata["requested_solver"] == AUTO_SOLVER_ID
    assert result.metadata["selected_solver"] == CLASSICAL_HEURISTIC_SOLVER_ID
    assert result.metadata["estimated_exact_search_space"] == 65536
    assert "exceeds" in result.metadata["selection_reason"]
    assert "starts_executed" in result.metadata


# 19. Explicit heuristic override works
def test_explicit_heuristic_override():
    # Small problem where auto would normally pick exact
    prob = make_problem_fixture(num_tasks=2, num_resources=2, drop_enabled=True)
    result = solve(prob, solver_id=CLASSICAL_HEURISTIC_SOLVER_ID)
    assert result.solver_id == CLASSICAL_HEURISTIC_SOLVER_ID
    assert result.metadata["requested_solver"] == CLASSICAL_HEURISTIC_SOLVER_ID
    assert result.metadata["selected_solver"] == CLASSICAL_HEURISTIC_SOLVER_ID


# 20. Explicit exact override works inside safety guard
def test_explicit_exact_override_inside_safety_guard():
    # Search space: 3^3 = 27 <= 50_000
    prob = make_problem_fixture(num_tasks=3, num_resources=2, drop_enabled=True)
    result = solve(prob, solver_id=EXACT_REFERENCE_SOLVER_ID)
    assert result.solver_id == EXACT_REFERENCE_SOLVER_ID
    assert result.solver_status == "OPTIMAL"


# 21. Unsafe explicit exact invocation is blocked without opt-in
def test_unsafe_explicit_exact_blocked_without_opt_in():
    # 4^9 = 262,144 > safety guard (50_000)
    prob = make_problem_fixture(num_tasks=9, num_resources=3, drop_enabled=True)
    assert compute_exact_search_space(prob) == 4**9
    with pytest.raises(SolverExecutionError, match="Accidental massive exhaustive enumeration prevented"):
        solve(prob, solver_id=EXACT_REFERENCE_SOLVER_ID, safety_guard=50_000, allow_unsafe_exact=False)


# 22. Explicit opt-in permits exact invocation beyond normal safety guard in controlled case
def test_explicit_opt_in_permits_exact_beyond_guard():
    # Small test-sized search space (3^4 = 81), but configured with a tiny safety guard (50)
    prob = make_problem_fixture(num_tasks=4, num_resources=2, drop_enabled=True)
    assert compute_exact_search_space(prob) == 81

    # Blocked without opt-in
    with pytest.raises(SolverExecutionError, match="Accidental massive exhaustive enumeration prevented"):
        solve(prob, solver_id=EXACT_REFERENCE_SOLVER_ID, safety_guard=50, allow_unsafe_exact=False)

    # Allowed with opt-in
    result = solve(prob, solver_id=EXACT_REFERENCE_SOLVER_ID, safety_guard=50, allow_unsafe_exact=True)
    assert result.solver_id == EXACT_REFERENCE_SOLVER_ID
    assert result.solver_status == "OPTIMAL"


# 23. Eligibility structure vs total capacity sufficiency
def test_eligibility_bottleneck_not_equated_with_total_capacity():
    # Total capacity: R0=2, R1=2, total=4 >= 3 tasks.
    # But Task 0, 1, 2 all ONLY eligible for R0!
    # R0 capacity is 2, so 3 tasks cannot fit into R0.
    # DROP is disabled.
    # This problem is strictly infeasible due to eligibility bottleneck,
    # despite total capacity (4) > total tasks (3).
    prob_infeasible = ResourceAllocationProblem(
        problem_id="eligibility_bottleneck_infeasible",
        problem_type="constrained_resource_allocation",
        tasks=["T0", "T1", "T2"],
        resources=["R0", "R1"],
        capacities={"R0": 2, "R1": 2},
        cost_matrix={
            "T0": {"R0": 1.0, "R1": 10.0},
            "T1": {"R0": 2.0, "R1": 10.0},
            "T2": {"R0": 3.0, "R1": 10.0},
        },
        drop_enabled=False,
        task_eligibility={
            "T0": ["R0"],
            "T1": ["R0"],
            "T2": ["R0"],
        },
    )

    # Heuristic must NOT silently fabricate a valid solution or claim success
    with pytest.raises(SolverExecutionError, match="failed to find a feasible solution"):
        solve_classical_heuristic(prob_infeasible)

    # Exact solver also raises SolverExecutionError
    with pytest.raises(SolverExecutionError, match="No feasible assignment found"):
        solve_exact_reference(prob_infeasible)


# 24. Quality comparison on small instances: heuristic vs exact reference
def test_heuristic_quality_comparison_on_small_instances():
    """Characterize regression quality against exact solver on small test fixtures."""
    for n in [3, 4, 5]:
        prob = make_problem_fixture(num_tasks=n, num_resources=2, drop_enabled=True)
        exact_res = solve_exact_reference(prob)
        heur_res = solve_classical_heuristic(prob)

        # Independent validation
        val_exact = validate_candidate_solution(prob, exact_res)
        val_heur = validate_candidate_solution(prob, heur_res)
        assert val_exact.is_feasible
        assert val_heur.is_feasible

        # Heuristic cost should be within modest bounded ratio of exact optimum
        # (on these structured instances, multi-start local search typically reaches or nears optimum)
        assert heur_res.solver_reported_objective is not None
        assert exact_res.solver_reported_objective is not None
        assert heur_res.solver_reported_objective >= exact_res.solver_reported_objective - 1e-9
        gap = heur_res.solver_reported_objective - exact_res.solver_reported_objective
        assert gap <= exact_res.solver_reported_objective * 0.25 + 1.0


# 25. Larger fixture proof: inappropriate for exhaustive enumeration, solved by heuristic
def test_larger_heuristic_only_fixture(monkeypatch):
    """Fixture with 15 tasks and 4 resources + DROP = 5^15 ~ 30.5 billion search space.

    Naive exhaustive enumeration would hang indefinitely.
    Prove:
    - Selector chooses heuristic.
    - Heuristic terminates within budget.
    - Candidate is valid.
    - Exhaustive exact solver is NEVER invoked.
    """
    called_exact = []

    def mock_exact(*args, **kwargs):
        called_exact.append(True)
        raise AssertionError("Exhaustive exact solver was called!")

    monkeypatch.setattr("qit_solver.exact_reference.solve_exact_reference", mock_exact)

    prob = make_problem_fixture(
        num_tasks=15,
        num_resources=4,
        capacities={"R0": 4, "R1": 4, "R2": 4, "R3": 4},
        drop_enabled=True,
    )
    assert compute_exact_search_space(prob) == 5**15

    result = solve(prob, solver_id=AUTO_SOLVER_ID, prefer_cp_sat=False)

    assert len(called_exact) == 0
    assert result.solver_id == CLASSICAL_HEURISTIC_SOLVER_ID
    assert result.is_feasible
    assert result.validation_status == "VALID"
    assert result.objective_integrity_status == "MATCH"
    assert result.metadata["selected_solver"] == CLASSICAL_HEURISTIC_SOLVER_ID
    assert result.metadata["estimated_exact_search_space"] == 5**15
    assert result.metadata["starts_executed"] > 0
    assert result.metadata["evaluations_performed"] > 0


# 26. CLI default auto mode and explicit overrides
def test_cli_modes(tmp_path):
    prob_path = tmp_path / "prob.json"
    prob_dict = {
        "problem_id": "cli_prob_01",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0", "T1"],
        "resources": ["R0", "R1"],
        "capacities": {"R0": 1, "R1": 1},
        "cost_matrix": {
            "T0": {"R0": 1.0, "R1": 5.0, "DROP": 10.0},
            "T1": {"R0": 4.0, "R1": 2.0, "DROP": 10.0},
        },
        "drop_enabled": True,
    }
    prob_path.write_text(json.dumps(prob_dict))

    # Default auto (search space 9 => exact_reference)
    proc_auto = subprocess.run(
        [sys.executable, "-m", "qit_solver", "solve", str(prob_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    out_auto = json.loads(proc_auto.stdout)
    assert out_auto["solver_id"] == CP_SAT_SOLVER_ID
    assert out_auto["metadata"]["requested_solver"] == AUTO_SOLVER_ID

    # Heuristic override
    proc_heur = subprocess.run(
        [
            sys.executable,
            "-m",
            "qit_solver",
            "solve",
            str(prob_path),
            "--solver",
            CLASSICAL_HEURISTIC_SOLVER_ID,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    out_heur = json.loads(proc_heur.stdout)
    assert out_heur["solver_id"] == CLASSICAL_HEURISTIC_SOLVER_ID
    assert out_heur["metadata"]["requested_solver"] == CLASSICAL_HEURISTIC_SOLVER_ID

    # Safety guard rejection in CLI
    proc_blocked = subprocess.run(
        [
            sys.executable,
            "-m",
            "qit_solver",
            "solve",
            str(prob_path),
            "--solver",
            EXACT_REFERENCE_SOLVER_ID,
            "--safety-guard",
            "5",  # search space is 9 > 5
        ],
        capture_output=True,
        text=True,
    )
    assert proc_blocked.returncode == 2
    assert "Accidental massive exhaustive enumeration prevented" in proc_blocked.stderr

    # Opt-in override via CLI
    proc_optin = subprocess.run(
        [
            sys.executable,
            "-m",
            "qit_solver",
            "solve",
            str(prob_path),
            "--solver",
            EXACT_REFERENCE_SOLVER_ID,
            "--safety-guard",
            "5",
            "--allow-unsafe-exact",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    out_optin = json.loads(proc_optin.stdout)
    assert out_optin["solver_id"] == EXACT_REFERENCE_SOLVER_ID
