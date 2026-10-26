"""Unit tests for TASK_OPT_15A Hybrid Decomposition Foundation."""

from __future__ import annotations

import json
from pathlib import Path
import pytest

from qit_solver.classical_heuristic import solve_classical_heuristic
from qit_solver.cp_sat import solve_cp_sat
from qit_solver.decomposition import (
    DEFAULT_DECOMPOSITION_BUDGET,
    SUBPROBLEM_TASK_COUNT,
    extract_neighborhood,
    reintegrate_neighborhood,
    run_decomposition_harness,
    select_neighborhoods,
    solve_subproblem_cp_sat,
    solve_subproblem_enumeration,
)
from qit_solver.model import parse_problem_dict
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

REPO_ROOT = Path(__file__).resolve().parent.parent
N25_INSTANCE_PATH = REPO_ROOT / "reports" / "task_opt_14a" / "candidates" / "ra_adv_cyclic_permutation_trap_n025_s20261201.json"


@pytest.fixture
def sample_problem():
    with open(N25_INSTANCE_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return parse_problem_dict(data)


@pytest.fixture
def feasible_incumbent(sample_problem):
    res = solve_classical_heuristic(sample_problem)
    return dict(res.assignment)


def test_extraction_and_residual_capacities(sample_problem, feasible_incumbent):
    """Verify neighborhood extraction strictly preserves residual capacities."""
    selected = ("T01", "T02", "T03", "T04")
    sub = extract_neighborhood(sample_problem, feasible_incumbent, selected)

    assert sub.selected_tasks == selected
    assert len(sub.frozen_tasks) == 21
    assert sub.subproblem.num_tasks == 4

    # Verify residual capacities sum
    for r in sample_problem.resources:
        frozen_u = sub.frozen_resource_usage[r]
        res_cap = sub.residual_capacities[r]
        assert frozen_u + res_cap == sample_problem.capacities[r]

    # Verify incumbent restriction is strictly feasible
    for t in selected:
        opt = feasible_incumbent[t]
        assert opt in sub.subproblem.get_eligible_options(t)


def test_extraction_rejection_rules(sample_problem, feasible_incumbent):
    """Verify extraction rejects invalid, non-4, or duplicate tasks."""
    with pytest.raises(ValueError, match="requires exactly 4 tasks"):
        extract_neighborhood(sample_problem, feasible_incumbent, ("T01", "T02", "T03"))

    with pytest.raises(ValueError, match="requires exactly 4 tasks"):
        extract_neighborhood(sample_problem, feasible_incumbent, ("T01", "T02", "T03", "T04", "T05"))

    with pytest.raises(ValueError, match="must be unique"):
        extract_neighborhood(sample_problem, feasible_incumbent, ("T01", "T02", "T03", "T03"))

    with pytest.raises(ValueError, match="does not belong"):
        extract_neighborhood(sample_problem, feasible_incumbent, ("T01", "T02", "T03", "NON_EXISTENT"))


def test_eligibility_and_drop_preservation(sample_problem, feasible_incumbent):
    """Verify original eligibility and DROP semantics are preserved in subproblem."""
    selected = ("T01", "T05", "T10", "T15")
    sub = extract_neighborhood(sample_problem, feasible_incumbent, selected)

    assert sub.subproblem.drop_enabled is True
    assert sub.subproblem.drop_option == "DROP"

    for t in selected:
        assert sub.subproblem.get_eligible_options(t) == sample_problem.get_eligible_options(t)
        for opt in sub.subproblem.get_eligible_options(t):
            assert sub.subproblem.get_cost(t, opt) == sample_problem.get_cost(t, opt)


def test_enumeration_vs_cpsat_agreement(sample_problem, feasible_incumbent):
    """Verify exhaustive enumeration and CP-SAT match bit-for-bit on 4-task subproblems."""
    selected = ("T01", "T09", "T17", "T25")
    sub = extract_neighborhood(sample_problem, feasible_incumbent, selected)

    res_enum = solve_subproblem_enumeration(sub)
    res_cpsat = solve_subproblem_cp_sat(sub)

    assert res_enum.is_feasible is True
    assert res_cpsat.is_feasible is True
    assert abs(res_enum.objective - res_cpsat.objective) < 1e-9
    assert abs(res_enum.delta_vs_incumbent - res_cpsat.delta_vs_incumbent) < 1e-9
    assert res_enum.is_improving == res_cpsat.is_improving


def test_reintegration_and_delta_consistency(sample_problem, feasible_incumbent):
    """Verify full-solution reintegration validates the entire assignment and confirms delta consistency."""
    # Test on deceptive chasing chain where improving move is guaranteed
    fpath = REPO_ROOT / "reports" / "task_opt_14a" / "candidates" / "ra_adv_deceptive_chasing_chain_n025_s20261201.json"
    with open(fpath) as f:
        data = json.load(f)
    problem = parse_problem_dict(data)
    h_res = solve_classical_heuristic(problem)
    incumbent = dict(h_res.assignment)

    selected = ("T02", "T07", "T11", "T12")
    sub = extract_neighborhood(problem, incumbent, selected)
    res = solve_subproblem_enumeration(sub)

    assert res.is_improving is True

    reint = reintegrate_neighborhood(problem, incumbent, sub, res)
    assert reint.accepted is True
    assert reint.rejection_reason is None
    assert abs(reint.actual_full_delta - res.delta_vs_incumbent) < 1e-9
    assert reint.new_objective < reint.previous_objective


def test_reintegration_rejects_non_improving_moves(sample_problem, feasible_incumbent):
    """Verify reintegration rejects non-improving moves without modifying incumbent."""
    selected = ("T01", "T02", "T03", "T04")
    sub = extract_neighborhood(sample_problem, feasible_incumbent, selected)
    res = solve_subproblem_enumeration(sub)

    # In cyclic trap with T01..T04, delta is 0.0 (non-improving)
    reint = reintegrate_neighborhood(sample_problem, feasible_incumbent, sub, res)
    assert reint.accepted is False
    assert reint.rejection_reason == "NON_IMPROVING_MOVE"
    assert reint.new_objective == reint.previous_objective
    assert reint.updated_assignment == feasible_incumbent


def test_deterministic_repeatability(sample_problem, feasible_incumbent):
    """Verify identical decomposition run produces bit-for-bit identical results."""
    run1 = run_decomposition_harness(
        problem=sample_problem,
        initial_incumbent=feasible_incumbent,
        solver_type="enumeration",
        policy="consecutive_sliding_window",
        budget=10,
    )
    run2 = run_decomposition_harness(
        problem=sample_problem,
        initial_incumbent=feasible_incumbent,
        solver_type="enumeration",
        policy="consecutive_sliding_window",
        budget=10,
    )

    assert run1.initial_objective == run2.initial_objective
    assert run1.final_objective == run2.final_objective
    assert run1.moves_accepted == run2.moves_accepted
    assert run1.final_assignment == run2.final_assignment


def test_budget_exhaustion(sample_problem, feasible_incumbent):
    """Verify decomposition stops strictly when budget is exhausted."""
    budget = 15
    res = run_decomposition_harness(
        problem=sample_problem,
        initial_incumbent=feasible_incumbent,
        solver_type="enumeration",
        policy="consecutive_sliding_window",
        budget=budget,
    )
    assert res.neighborhoods_evaluated == budget
    assert len(res.steps) == budget
