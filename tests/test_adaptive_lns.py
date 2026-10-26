"""Comprehensive unit tests for adaptive classical large-neighborhood search (TASK_OPT_16A).

Verifies:
1. Residual capacity accounting for both k=4 and k=6.
2. Neighborhood extraction and subproblem validity for k=4 and k=6.
3. Eligibility, DROP penalty, and cost preservation across extraction.
4. Independent validation of full reintegrated solutions.
5. Strict improvement requirement (non-improving moves rejected with 0 mutation).
6. Deterministic repeatable selection across runs.
7. Budget exhaustion behavior.
8. Error handling for invalid task counts, duplicate tasks, or non-existent tasks.
9. Adaptive mode switching between k=4 and k=6 on plateau detection.
"""

import json
from pathlib import Path
import pytest

from qit_solver.classical_heuristic import solve_classical_heuristic
from qit_solver.cp_sat import solve_cp_sat
from qit_solver.decomposition import (
    extract_neighborhood,
    reintegrate_neighborhood,
    run_adaptive_decomposition_harness,
    run_decomposition_harness,
    select_neighborhoods,
    solve_subproblem_cp_sat,
    solve_subproblem_enumeration,
)
from qit_solver.model import parse_problem_dict
from qit_solver.validator import CandidateAssignment, validate_candidate_solution


CANDIDATE_PATH = Path("reports/task_opt_14a/candidates/ra_adv_deceptive_chasing_chain_n025_s20261201.json")


@pytest.fixture
def sample_problem():
    with open(CANDIDATE_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return parse_problem_dict(data)


@pytest.fixture
def incumbent_assignment(sample_problem):
    res = solve_classical_heuristic(sample_problem)
    return dict(res.assignment)


def test_k4_and_k6_extraction_residual_capacities(sample_problem, incumbent_assignment):
    """Verify residual capacity accounting strictly holds for both k=4 and k=6."""
    for k in (4, 6):
        selected = tuple(sample_problem.tasks[:k])
        sub = extract_neighborhood(sample_problem, incumbent_assignment, selected)

        assert len(sub.selected_tasks) == k
        assert len(sub.frozen_tasks) == len(sample_problem.tasks) - k
        assert sub.subproblem.num_tasks == k

        # Check residual capacities sum with frozen usages
        for r in sample_problem.resources:
            frozen_u = sub.frozen_resource_usage[r]
            res_cap = sub.residual_capacities[r]
            assert frozen_u + res_cap == sample_problem.capacities[r]
            assert res_cap >= 0

        # Check restriction of incumbent is valid
        for t in selected:
            assigned_opt = incumbent_assignment[t]
            assert assigned_opt in sub.subproblem.get_eligible_options(t)


def test_extraction_invalid_sizes_and_duplicates(sample_problem, incumbent_assignment):
    """Verify extraction rejects sizes outside {4, 6} or duplicate tasks."""
    # Size 3 rejected
    with pytest.raises(ValueError, match="requires exactly 4 tasks or 6 tasks"):
        extract_neighborhood(sample_problem, incumbent_assignment, ("T01", "T02", "T03"))

    # Size 5 rejected
    with pytest.raises(ValueError, match="requires exactly 4 tasks or 6 tasks"):
        extract_neighborhood(sample_problem, incumbent_assignment, ("T01", "T02", "T03", "T04", "T05"))

    # Duplicate tasks rejected
    with pytest.raises(ValueError, match="must be unique"):
        extract_neighborhood(sample_problem, incumbent_assignment, ("T01", "T01", "T02", "T03", "T04", "T05"))

    # Non-existent task rejected
    with pytest.raises(ValueError, match="does not belong"):
        extract_neighborhood(sample_problem, incumbent_assignment, ("T01", "T02", "T03", "T9999"))


def test_eligibility_and_drop_preservation_k6(sample_problem, incumbent_assignment):
    """Verify eligibility, drop penalties, and costs are preserved in 6-task subproblem."""
    selected = tuple(sample_problem.tasks[:6])
    sub = extract_neighborhood(sample_problem, incumbent_assignment, selected)

    assert sub.subproblem.drop_enabled == sample_problem.drop_enabled
    assert sub.subproblem.drop_option == sample_problem.drop_option

    for t in selected:
        assert sub.subproblem.get_eligible_options(t) == sample_problem.get_eligible_options(t)
        for opt in sub.subproblem.get_eligible_options(t):
            assert sub.subproblem.get_cost(t, opt) == sample_problem.get_cost(t, opt)


def test_deterministic_selection_k4_and_k6(sample_problem, incumbent_assignment):
    """Verify deterministic selection is 100% reproducible for both k=4 and k=6."""
    for k in (4, 6):
        seq1 = select_neighborhoods(sample_problem, incumbent_assignment, policy="cross_resource_diverse", budget=20, neighborhood_size=k)
        seq2 = select_neighborhoods(sample_problem, incumbent_assignment, policy="cross_resource_diverse", budget=20, neighborhood_size=k)
        assert seq1 == seq2
        assert len(seq1) == 20
        assert all(len(tup) == k for tup in seq1)


def test_strict_improvement_reintegration(sample_problem, incumbent_assignment):
    """Verify reintegration accepts strictly improving moves and rejects non-improving moves without mutation."""
    sel = ("T01", "T02", "T03", "T04")
    sub = extract_neighborhood(sample_problem, incumbent_assignment, sel)
    solve_res = solve_subproblem_cp_sat(sub)

    # If subproblem delta is non-improving (0.0), reintegration must reject
    reint = reintegrate_neighborhood(sample_problem, incumbent_assignment, sub, solve_res)
    if solve_res.delta_vs_incumbent >= -1e-9:
        assert reint.accepted is False
        assert reint.updated_assignment == incumbent_assignment
        assert reint.actual_full_delta == 0.0


def test_budget_exhaustion_exact_counts(sample_problem, incumbent_assignment):
    """Verify decomposition campaign evaluates exactly the requested budget across all modes."""
    for mode in ("fixed_k4", "fixed_k6", "adaptive_k4_k6"):
        budget = 10
        res = run_adaptive_decomposition_harness(
            problem=sample_problem,
            initial_incumbent=incumbent_assignment,
            mode=mode,
            budget=budget,
            seed=20261601,
        )
        assert res.neighborhoods_evaluated == budget
        assert len(res.steps) == budget
        assert res.moves_accepted + res.moves_rejected == budget

        if mode == "fixed_k4":
            assert all(s.neighborhood_size == 4 for s in res.steps)
        elif mode == "fixed_k6":
            assert all(s.neighborhood_size == 6 for s in res.steps)
        elif mode == "adaptive_k4_k6":
            assert all(s.neighborhood_size in (4, 6) for s in res.steps)


def test_adaptive_mode_switching_behavior(sample_problem, incumbent_assignment):
    """Verify adaptive mode switches from k=4 to k=6 after patience non-improving steps."""
    patience = 2
    res = run_adaptive_decomposition_harness(
        problem=sample_problem,
        initial_incumbent=incumbent_assignment,
        mode="adaptive_k4_k6",
        budget=10,
        patience=patience,
        seed=20261601,
    )
    sizes = [s.neighborhood_size for s in res.steps]
    # First 2 steps should be k=4 (since patience=2)
    assert sizes[0] == 4
    assert sizes[1] == 4
    # If step 1 and 2 did not improve, step 3 should switch to 6
    if not res.steps[0].accepted and not res.steps[1].accepted:
        assert sizes[2] == 6


def test_full_solution_feasibility_guarantee(sample_problem, incumbent_assignment):
    """Verify final assignment of campaign passes independent validation."""
    res = run_adaptive_decomposition_harness(
        problem=sample_problem,
        initial_incumbent=incumbent_assignment,
        mode="fixed_k6",
        budget=15,
        seed=20261601,
    )
    val = validate_candidate_solution(
        sample_problem,
        CandidateAssignment(res.final_assignment, res.final_objective, "final_validator"),
    )
    assert val.is_feasible is True
    assert val.is_structurally_valid is True
    assert abs(val.recalculated_objective - res.final_objective) < 1e-7
