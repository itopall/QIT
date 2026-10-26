"""Safety verification tests for TASK_OPT_17B scaling benchmark infrastructure."""

import time
import pytest

from qit_solver.adversarial_generator import generate_adversarial_instance
from qit_solver.classical_heuristic import solve_classical_heuristic
from qit_solver.cp_sat import solve_cp_sat
from qit_solver.model import parse_problem_dict
from qit_solver.validator import validate_candidate_solution


def test_generator_determinism_fast_path():
    """Verify that fast_path generation is strictly deterministic."""
    inst1 = generate_adversarial_instance(
        family="cyclic_permutation_trap",
        n=200,
        seed=20261201,
        fast_path=True,
    )
    inst2 = generate_adversarial_instance(
        family="cyclic_permutation_trap",
        n=200,
        seed=20261201,
        fast_path=True,
    )
    assert inst1["sha256"] == inst2["sha256"]
    assert inst1["problem_id"] == inst2["problem_id"]
    assert inst1["tasks"] == inst2["tasks"]
    assert inst1["capacities"] == inst2["capacities"]
    assert inst1["cost_matrix"] == inst2["cost_matrix"]


def test_feasible_witness_correctness_fast_path():
    """Verify that the fast-path instance has an independently validated feasible witness."""
    data = generate_adversarial_instance(
        family="four_way_exchange_cycle",
        n=200,
        seed=20261201,
        fast_path=True,
    )
    prob = parse_problem_dict(data)
    witness_info = data["feasibility_witness"]
    from qit_solver.validator import CandidateAssignment
    witness_cand = CandidateAssignment(
        assignment=witness_info["assignment"],
        solver_reported_objective=witness_info["objective"],
        solver_id="witness",
        solver_status="FEASIBLE",
    )
    report = validate_candidate_solution(prob, witness_cand)
    assert report.is_feasible
    assert report.is_structurally_valid
    assert report.validation_status == "VALID"


def test_exact_count_metadata_fast_path():
    """Verify fast-path records NOT_COMPUTED and never zero."""
    data = generate_adversarial_instance(
        family="deceptive_chasing_chain",
        n=200,
        seed=20261201,
        fast_path=True,
    )
    assert data["exact_feasible_count"] == "NOT_COMPUTED"
    assert data["exact_feasible_count"] != "0"
    assert data["exact_feasible_count"] != 0
    assert data["exact_feasible_fraction"] is None
    assert data["pressure_band"] == "NOT_COMPUTED"
    assert data["metadata"]["fast_path"] is True
    assert data["metadata"]["feasible_witness_verified"] is True


def test_generator_backward_compatibility():
    """Verify standard N <= 100 generation with fast_path=False computes exact DP."""
    data = generate_adversarial_instance(
        family="cyclic_permutation_trap",
        n=10,
        seed=20261201,
        fast_path=False,
    )
    assert data["exact_feasible_count"] != "NOT_COMPUTED"
    assert int(data["exact_feasible_count"]) > 0
    assert isinstance(data["exact_feasible_fraction"], float)
    assert data["metadata"]["fast_path"] is False


def test_pair_evaluation_budget_enforcement():
    """Verify max_pair_evaluations_per_restart caps evaluations and flags budget exhaustion."""
    data = generate_adversarial_instance(
        family="four_way_exchange_cycle",
        n=50,
        seed=20261201,
        fast_path=False,
    )
    prob = parse_problem_dict(data)
    # 50 tasks has 1225 pairs. Cap at 20 pair evals per restart.
    res = solve_classical_heuristic(
        prob,
        max_restarts=3,
        max_pair_evaluations_per_restart=20,
    )
    assert res.metadata["max_pair_evaluations_per_restart"] == 20
    assert res.metadata["pair_budget_exhausted"] is True
    assert res.metadata["termination_reason"] == "pair_evaluation_budget_exhausted"
    assert res.metadata["is_converged"] is False
    assert res.metadata["pair_evaluations_performed"] <= 3 * 20
    # Must still return an independently validated feasible solution
    report = validate_candidate_solution(prob, res)
    assert report.is_feasible
    assert report.validation_status == "VALID"


def test_pair_evaluation_budget_unlimited_backward_compat():
    """Verify backward compatibility when limit is not specified."""
    data = generate_adversarial_instance(
        family="cyclic_permutation_trap",
        n=10,
        seed=20261201,
        fast_path=False,
    )
    prob = parse_problem_dict(data)
    res = solve_classical_heuristic(prob, max_restarts=2)
    assert res.metadata["max_pair_evaluations_per_restart"] is None
    assert res.metadata["pair_budget_exhausted"] is False
    assert res.metadata["is_converged"] is True


def test_cp_sat_timeout_and_config():
    """Verify CP-SAT configuration respects time limits and worker count."""
    data = generate_adversarial_instance(
        family="cyclic_permutation_trap",
        n=25,
        seed=20261201,
        fast_path=False,
    )
    prob = parse_problem_dict(data)
    res = solve_cp_sat(prob, config={"time_limit": 5.0, "num_workers": 1, "seed": 42})
    assert res.metadata["worker_count"] == 1
    assert res.metadata["deterministic_seed"] == 42
    assert res.solver_status in ("OPTIMAL", "FEASIBLE")
