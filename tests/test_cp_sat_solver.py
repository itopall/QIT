"""Targeted test suite for QIT CP-SAT Resource Allocation Solver Adapter.

Covers TASK_OPT_13B requirements:
1. Small instances with known exact optima
2. Eligibility constraints
3. Resource capacity constraints
4. DROP assignments
5. Infeasible cases where DROP is unavailable
6. Deterministic repeatability
7. Timeout behavior
8. FEASIBLE versus OPTIMAL status (never label FEASIBLE as OPTIMAL)
9. Objective and bound consistency
10. Independent validation and falsification rejection
11. Exact integer scaling verification vs explicit failure on unrepresentable costs
12. Solver integration and defaults preservation
"""

from __future__ import annotations

import math
from unittest.mock import MagicMock, patch
import pytest

from ortools.sat.python import cp_model

from qit_solver.adapter import CPSATSolverAdapter, ExactReferenceAdapter
from qit_solver.constants import (
    AUTO_SOLVER_ID,
    CLASSICAL_HEURISTIC_SOLVER_ID,
    CP_SAT_SOLVER_ID,
    EXACT_REFERENCE_SOLVER_ID,
)
from qit_solver.cp_sat import (
    build_cp_sat_model,
    compute_exact_integer_scaling,
    solve_cp_sat,
)
from qit_solver.exact_reference import solve_exact_reference
from qit_solver.exceptions import (
    InfeasibleAllocationError,
    SolutionValidationError,
    SolverExecutionError,
)
from qit_solver.model import parse_problem_dict
from qit_solver.registry import (
    SolverRegistry,
    create_default_registry,
    register_cp_sat_solver,
)
from qit_solver.service import solve
from qit_solver.validator import (
    CandidateAssignment,
    validate_candidate_solution,
)


def make_sample_problem(problem_id="prob_sample_01"):
    return parse_problem_dict({
        "problem_id": problem_id,
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0", "T1", "T2"],
        "resources": ["R1", "R2"],
        "capacities": {"R1": 2, "R2": 1},
        "cost_matrix": {
            "T0": {"R1": 3.0, "R2": 5.0, "DROP": 10.0},
            "T1": {"R1": 2.0, "R2": 1.0, "DROP": 10.0},
            "T2": {"R1": 4.0, "R2": 2.0, "DROP": 10.0},
        },
        "drop_enabled": True,
        "drop_option": "DROP",
    })


# 1. Small instances with known exact optima
def test_small_instances_with_known_exact_optima():
    prob = make_sample_problem("prob_known_optima")
    exact_res = solve_exact_reference(prob)
    cpsat_res = solve_cp_sat(prob)

    assert cpsat_res.solver_status == "OPTIMAL"
    assert cpsat_res.metadata["proven_optimality_status"] == "PROVEN_OPTIMAL"
    assert cpsat_res.metadata["is_optimal"] is True
    assert math.isclose(
        cpsat_res.solver_reported_objective,
        exact_res.solver_reported_objective,
        abs_tol=1e-12,
    )
    assert cpsat_res.metadata["validated_objective"] == exact_res.solver_reported_objective
    assert cpsat_res.metadata["best_objective_bound"] == cpsat_res.metadata["validated_objective"]
    assert cpsat_res.metadata["optimality_gap"] == 0.0


# 2. Eligibility constraints
def test_eligibility_constraints():
    # T0 only eligible for R1 or DROP; T1 only eligible for R2 or DROP
    prob = parse_problem_dict({
        "problem_id": "test_eligibility",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0", "T1"],
        "resources": ["R1", "R2"],
        "capacities": {"R1": 1, "R2": 1},
        "cost_matrix": {
            "T0": {"R1": 10.0, "R2": 1.0, "DROP": 20.0},
            "T1": {"R1": 1.0, "R2": 10.0, "DROP": 20.0},
        },
        "task_eligibility": {
            "T0": ["R1", "DROP"],
            "T1": ["R2", "DROP"],
        },
        "drop_enabled": True,
    })
    res = solve_cp_sat(prob)
    assert res.solver_status == "OPTIMAL"
    # Even though R2 is cheaper for T0, T0 is not eligible for R2.
    assert res.assignment["T0"] == "R1"
    assert res.assignment["T1"] == "R2"
    assert res.solver_reported_objective == 20.0


# 3. Resource capacity constraints
def test_resource_capacity_constraints():
    # 3 tasks wanting R1, but R1 capacity is 1, R2 capacity is 1. One must drop or use R2.
    prob = parse_problem_dict({
        "problem_id": "test_capacity",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0", "T1", "T2"],
        "resources": ["R1", "R2"],
        "capacities": {"R1": 1, "R2": 1},
        "cost_matrix": {
            "T0": {"R1": 2.0, "R2": 8.0, "DROP": 20.0},
            "T1": {"R1": 7.0, "R2": 1.0, "DROP": 20.0},
            "T2": {"R1": 10.0, "R2": 10.0, "DROP": 12.0},
        },
        "drop_enabled": True,
    })
    res = solve_cp_sat(prob)
    assert res.solver_status == "OPTIMAL"
    usage = {r: 0 for r in prob.resources}
    for opt in res.assignment.values():
        if opt in usage:
            usage[opt] += 1
    assert usage["R1"] <= prob.capacities["R1"]
    assert usage["R2"] <= prob.capacities["R2"]
    assert res.assignment == {"T0": "R1", "T1": "R2", "T2": "DROP"}
    assert res.solver_reported_objective == 15.0


# 4. DROP assignments
def test_drop_assignments():
    # All resource capacities 0: all tasks MUST drop
    prob = parse_problem_dict({
        "problem_id": "test_all_drop",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0", "T1"],
        "resources": ["R1"],
        "capacities": {"R1": 0},
        "cost_matrix": {
            "T0": {"R1": 1.0, "DROP": 5.0},
            "T1": {"R1": 1.0, "DROP": 8.0},
        },
        "drop_enabled": True,
    })
    res = solve_cp_sat(prob)
    assert res.solver_status == "OPTIMAL"
    assert res.assignment == {"T0": "DROP", "T1": "DROP"}
    assert res.solver_reported_objective == 13.0


# 5. Infeasible cases where DROP is unavailable
def test_infeasible_cases_where_drop_is_unavailable():
    # DROP disabled, total capacity is sufficient overall (6 >= 2),
    # but tasks only eligible for R1 whose capacity is 1.
    prob = parse_problem_dict({
        "problem_id": "test_infeasible_no_drop",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T1", "T2"],
        "resources": ["R1", "R2"],
        "capacities": {"R1": 1, "R2": 5},
        "cost_matrix": {"T1": {"R1": 1.0}, "T2": {"R1": 1.0}},
        "task_eligibility": {"T1": ["R1"], "T2": ["R1"]},
        "drop_enabled": False,
    })

    # Default raise_on_infeasible=True
    with pytest.raises(InfeasibleAllocationError, match="CP-SAT proved problem 'test_infeasible_no_drop' is mathematically infeasible"):
        solve_cp_sat(prob)

    # Opt-out raise_on_infeasible=False
    res = solve_cp_sat(prob, config={"raise_on_infeasible": False})
    assert res.solver_status == "INFEASIBLE"
    assert res.metadata["proven_optimality_status"] == "PROVEN_INFEASIBLE"
    assert res.metadata["is_optimal"] is False
    assert res.assignment in ({}, None)
    assert "failure_diagnostics" in res.metadata

    # Integrated service call raises InfeasibleAllocationError
    with pytest.raises(InfeasibleAllocationError):
        solve(prob, solver_id="cp_sat")


# 6. Deterministic repeatability
def test_deterministic_repeatability():
    # Multi-solution tie instance
    prob = parse_problem_dict({
        "problem_id": "test_ties",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0", "T1"],
        "resources": ["R1", "R2"],
        "capacities": {"R1": 1, "R2": 1},
        "cost_matrix": {
            "T0": {"R1": 1.0, "R2": 1.0, "DROP": 10.0},
            "T1": {"R1": 1.0, "R2": 1.0, "DROP": 10.0},
        },
        "drop_enabled": True,
    })
    first_res = solve_cp_sat(prob, config={"seed": 42, "num_workers": 1})
    for _ in range(10):
        rep = solve_cp_sat(prob, config={"seed": 42, "num_workers": 1})
        assert rep.assignment == first_res.assignment
        assert rep.solver_reported_objective == first_res.solver_reported_objective


# 7. Timeout behavior
def test_timeout_behavior():
    # Run with tiny time limit
    prob = make_sample_problem("test_timeout")
    res = solve_cp_sat(prob, config={"time_limit": 1e-6, "raise_on_infeasible": False})
    # Must terminate cleanly and report valid telemetry
    assert res.solver_status in ("OPTIMAL", "FEASIBLE", "UNKNOWN", "TIMEOUT")
    assert res.metadata["time_limit"] == 1e-6
    assert res.metadata["wall_clock_runtime"] >= 0.0


# 8. FEASIBLE versus OPTIMAL status
def test_feasible_versus_optimal_status():
    prob = make_sample_problem("test_feasible_mock")

    # Mock CP-SAT solver returning FEASIBLE
    with patch("ortools.sat.python.cp_model.CpSolver.Solve", return_value=cp_model.FEASIBLE), \
         patch("ortools.sat.python.cp_model.CpSolver.ObjectiveValue", return_value=14.0), \
         patch("ortools.sat.python.cp_model.CpSolver.BestObjectiveBound", return_value=10.0), \
         patch("ortools.sat.python.cp_model.CpSolver.BooleanValue") as mock_bool:
        
        # Give a valid feasible assignment: T0->R1, T1->R2, T2->DROP (cost 3 + 1 + 10 = 14)
        mock_bool.side_effect = lambda var: any(
            var.Name() == f"x_{t}_{o}" for t, o in [("T0", "R1"), ("T1", "R2"), ("T2", "DROP")]
        )

        res = solve_cp_sat(prob)
        assert res.solver_status == "FEASIBLE"
        assert res.metadata["proven_optimality_status"] == "NOT_PROVEN"
        assert res.metadata["is_optimal"] is False
        assert res.metadata["best_objective_bound"] == 10.0
        assert res.metadata["optimality_gap"] == 4.0
        assert "unresolved_gap" in res.metadata["failure_diagnostics"]
        # MUST NEVER be labeled OPTIMAL
        assert res.metadata["proven_optimality_status"] != "PROVEN_OPTIMAL"
        assert res.solver_status != "OPTIMAL"


# 9. Objective and bound consistency
def test_objective_and_bound_consistency():
    prob = make_sample_problem("test_consistency")
    res = solve_cp_sat(prob)

    assert res.solver_status == "OPTIMAL"
    assert res.metadata["proven_optimality_status"] == "PROVEN_OPTIMAL"
    assert res.metadata["validated_objective"] == res.metadata["best_objective_bound"]
    assert res.metadata["optimality_gap"] == 0.0
    assert res.solver_reported_objective == res.metadata["validated_objective"]


# 10. Independent validation and falsification rejection
def test_independent_validation_and_falsification_rejection():
    prob = make_sample_problem("test_validation_rejection")

    # If solver were to return an objective that does not match recalculated cost:
    with patch("ortools.sat.python.cp_model.CpSolver.Solve", return_value=cp_model.OPTIMAL), \
         patch("ortools.sat.python.cp_model.CpSolver.ObjectiveValue", return_value=999.0), \
         patch("ortools.sat.python.cp_model.CpSolver.BestObjectiveBound", return_value=999.0), \
         patch("ortools.sat.python.cp_model.CpSolver.BooleanValue") as mock_bool:
        
        mock_bool.side_effect = lambda var: any(
            var.Name() == f"x_{t}_{o}" for t, o in [("T0", "R1"), ("T1", "R2"), ("T2", "DROP")]
        )

        with pytest.raises(SolutionValidationError, match="CP-SAT solver objective integrity mismatch"):
            solve_cp_sat(prob)


# 11. Exact integer scaling vs explicit failure on unrepresentable costs
def test_exact_integer_scaling_and_unrepresentable_costs():
    # 1. Exact scaling with decimal costs
    prob_float = parse_problem_dict({
        "problem_id": "test_float_costs",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0", "T1"],
        "resources": ["R1"],
        "capacities": {"R1": 1},
        "cost_matrix": {
            "T0": {"R1": 1.25, "DROP": 5.5},
            "T1": {"R1": 2.75, "DROP": 4.25},
        },
        "drop_enabled": True,
    })
    res = solve_cp_sat(prob_float)
    assert res.solver_status == "OPTIMAL"
    assert res.metadata["integer_scaling_factor"] == 100
    assert res.metadata["validated_objective"] == 5.5

    # 2. Unrepresentable non-terminating fraction fails explicitly rather than rounding silently
    prob_unrepresentable = parse_problem_dict({
        "problem_id": "test_unrepresentable",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0"],
        "resources": ["R1"],
        "capacities": {"R1": 1},
        "cost_matrix": {
            "T0": {"R1": 1.0 / 3.0, "DROP": 5.0},
        },
        "drop_enabled": True,
    })
    with pytest.raises(SolverExecutionError, match="exceeding maximum exact scaling limit"):
        solve_cp_sat(prob_unrepresentable)


# 12. Solver integration and defaults preservation
def test_solver_integration_and_defaults_preservation():
    prob = make_sample_problem("test_integration")

    # Registration check: default registry includes CP-SAT
    reg_default = create_default_registry()
    assert reg_default.has(CP_SAT_SOLVER_ID)
    assert set(reg_default.list_solver_ids()) == {
        EXACT_REFERENCE_SOLVER_ID,
        CLASSICAL_HEURISTIC_SOLVER_ID,
        "quantum_local",
        CP_SAT_SOLVER_ID,
    }

    reg_optout = create_default_registry(include_cp_sat=False)
    assert not reg_optout.has(CP_SAT_SOLVER_ID)

    # Manual registration check
    reg_manual = SolverRegistry()
    register_cp_sat_solver(reg_manual)
    assert reg_manual.has(CP_SAT_SOLVER_ID)

    # Auto solver mode selects CP-SAT by default for constrained resource allocation
    res_auto = solve(prob, solver_id=AUTO_SOLVER_ID)
    assert res_auto.solver_id == CP_SAT_SOLVER_ID

    # Legacy selection without prefer_cp_sat
    res_legacy = solve(prob, solver_id=AUTO_SOLVER_ID, prefer_cp_sat=False)
    assert res_legacy.solver_id == EXACT_REFERENCE_SOLVER_ID

    # Explicit CP-SAT request executes CP-SAT adapter
    res_cpsat = solve(prob, solver_id=CP_SAT_SOLVER_ID)
    assert res_cpsat.solver_id == CP_SAT_SOLVER_ID
    assert res_cpsat.solver_status == "OPTIMAL"
    assert res_cpsat.validation_status == "VALID"
