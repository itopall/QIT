"""Focused automated tests for QIT Solver Resource Allocation Foundation.

Test suite covers:
1. valid problem parsing
2. malformed problem rejection
3. duplicate ID rejection
4. capacity enforcement
5. eligibility enforcement
6. DROP behavior
7. exact optimum correctness
8. deterministic tie handling
9. independent objective recalculation
10. rejection/detection of a deliberately incorrect solver-reported objective
11. infeasible candidate detection
12. end-to-end JSON -> solve -> validate -> result
13. CLI smoke test
14. compatibility test showing an M2-style R1/R2/R3/DROP problem can be represented
"""

from __future__ import annotations

import json
import subprocess
import sys
import pytest

from qit_solver.exact_reference import solve_exact_reference
from qit_solver.exceptions import (
    ProblemValidationError,
    SolutionValidationError,
    SolverExecutionError,
)
from qit_solver.model import (
    ResourceAllocationProblem,
    load_problem_from_file,
    load_problem_from_json,
    parse_problem_dict,
)
from qit_solver.service import solve
from qit_solver.validator import (
    CandidateAssignment,
    validate_candidate_solution,
)


def sample_valid_dict():
    return {
        "problem_id": "prob_valid_01",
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
    }


# 1. Valid problem parsing
def test_valid_problem_parsing():
    data = sample_valid_dict()
    prob = parse_problem_dict(data)
    assert prob.problem_id == "prob_valid_01"
    assert prob.num_tasks == 3
    assert prob.num_resources == 2
    assert prob.all_options == ["R1", "R2", "DROP"]
    assert prob.get_cost("T0", "R1") == 3.0
    assert prob.get_cost("T0", "DROP") == 10.0


# 2. Malformed problem rejection
def test_malformed_problem_rejection():
    # Negative capacity
    data_neg_cap = sample_valid_dict()
    data_neg_cap["capacities"]["R1"] = -1
    with pytest.raises(ProblemValidationError, match="cannot be negative"):
        parse_problem_dict(data_neg_cap)

    # Missing cost
    data_missing_cost = sample_valid_dict()
    del data_missing_cost["cost_matrix"]["T0"]["R1"]
    with pytest.raises(ProblemValidationError, match="Missing cost"):
        parse_problem_dict(data_missing_cost)

    # Unknown resource in capacity
    data_unknown_res = sample_valid_dict()
    data_unknown_res["capacities"]["R_UNKNOWN"] = 5
    with pytest.raises(ProblemValidationError, match="Unknown resource"):
        parse_problem_dict(data_unknown_res)

    # Invalid JSON string
    with pytest.raises(ProblemValidationError, match="Invalid JSON"):
        load_problem_from_json("{broken_json: true")


# 3. Duplicate ID rejection
def test_duplicate_id_rejection():
    data_dup_task = sample_valid_dict()
    data_dup_task["tasks"] = ["T0", "T1", "T0"]
    with pytest.raises(ProblemValidationError, match="Duplicate task ID"):
        parse_problem_dict(data_dup_task)

    data_dup_res = sample_valid_dict()
    data_dup_res["resources"] = ["R1", "R1"]
    with pytest.raises(ProblemValidationError, match="Duplicate resource ID"):
        parse_problem_dict(data_dup_res)


# 4. Capacity enforcement
def test_capacity_enforcement():
    prob = parse_problem_dict({
        "problem_id": "test_capacity",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0", "T1"],
        "resources": ["R1"],
        "capacities": {"R1": 1},
        "cost_matrix": {
            "T0": {"R1": 1.0, "DROP": 10.0},
            "T1": {"R1": 1.0, "DROP": 10.0},
        },
        "drop_enabled": True,
    })
    # Both assigned to R1 violates capacity of 1
    invalid_candidate = {"T0": "R1", "T1": "R1"}
    report = validate_candidate_solution(prob, invalid_candidate)
    assert not report.is_feasible
    assert report.capacity_violations["R1"] == 1
    assert report.total_capacity_violations == 1
    assert report.validation_status == "INFEASIBLE"

    # Solver should respect capacity and assign at most 1 to R1
    sol = solve(prob)
    assert sol.is_feasible
    assert sol.resource_usage["R1"] <= 1
    assert (sol.assignment["T0"] == "DROP" or sol.assignment["T1"] == "DROP")


# 5. Eligibility enforcement
def test_eligibility_enforcement():
    prob = parse_problem_dict({
        "problem_id": "test_eligibility",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T0", "T1"],
        "resources": ["R1", "R2"],
        "capacities": {"R1": 2, "R2": 2},
        "cost_matrix": {
            "T0": {"R1": 1.0, "R2": 1.0, "DROP": 10.0},
            "T1": {"R1": 1.0, "R2": 1.0, "DROP": 10.0},
        },
        "task_eligibility": {
            "T0": ["R1"],        # T0 cannot use R2 or DROP
            "T1": ["R2", "DROP"] # T1 cannot use R1
        },
        "drop_enabled": True,
    })

    # Ineligible candidate
    candidate_bad = {"T0": "R2", "T1": "R2"}
    report = validate_candidate_solution(prob, candidate_bad)
    assert not report.is_feasible
    assert any("not in eligible options" in msg for msg in report.error_messages)

    # Solve should strictly honor eligibility
    sol = solve(prob)
    assert sol.is_feasible
    assert sol.assignment["T0"] == "R1"
    assert sol.assignment["T1"] in ["R2", "DROP"]


# 6. DROP behavior
def test_drop_behavior():
    # When capacities are 0, all tasks must be dropped
    prob = parse_problem_dict({
        "problem_id": "test_drop",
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
    sol = solve(prob)
    assert sol.assignment == {"T0": "DROP", "T1": "DROP"}
    assert sol.recalculated_objective == 13.0

    # When DROP is disabled and capacities are insufficient, reject upon problem parsing
    with pytest.raises(ProblemValidationError, match="total capacity 0 is less than 2 tasks"):
        parse_problem_dict({
            "problem_id": "test_drop_disabled_impossible",
            "problem_type": "constrained_resource_allocation",
            "tasks": ["T0", "T1"],
            "resources": ["R1"],
            "capacities": {"R1": 0},
            "cost_matrix": {
                "T0": {"R1": 1.0},
                "T1": {"R1": 1.0},
            },
            "drop_enabled": False,
        })


# 7. Exact optimum correctness
def test_exact_optimum_correctness():
    # 3 tasks, 2 resources with capacities 1 each. One task must be dropped.
    prob = parse_problem_dict({
        "problem_id": "test_optimum",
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
    sol = solve(prob)
    # T0 -> R1 (cost 2)
    # T1 -> R2 (cost 1)
    # T2 -> DROP (cost 12)
    # Total objective: 15.0
    assert sol.assignment == {"T0": "R1", "T1": "R2", "T2": "DROP"}
    assert sol.recalculated_objective == 15.0
    assert sol.solver_reported_objective == 15.0
    assert sol.is_feasible


# 8. Deterministic tie handling
def test_deterministic_tie_handling():
    # Problem with two identical-cost solutions:
    # Sol A: T0 -> R1 (cost 1), T1 -> R2 (cost 1) => objective 2
    # Sol B: T0 -> R2 (cost 1), T1 -> R1 (cost 1) => objective 2
    # Lexicographically ("R1", "R2") < ("R2", "R1"), so Sol A must be chosen deterministically.
    prob = parse_problem_dict({
        "problem_id": "test_tie",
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
    candidate = solve_exact_reference(prob)
    assert candidate.assignment == {"T0": "R1", "T1": "R2"}


# 9. Independent objective recalculation
def test_independent_objective_recalculation():
    prob = parse_problem_dict(sample_valid_dict())
    # Assignment: T0: R1 (3.0), T1: R2 (1.0), T2: R1 (4.0) => 8.0
    candidate = CandidateAssignment(
        assignment={"T0": "R1", "T1": "R2", "T2": "R1"},
        solver_reported_objective=999.0,  # deliberately bogus objective
    )
    report = validate_candidate_solution(prob, candidate)
    assert report.is_feasible
    assert report.recalculated_objective == 8.0  # strictly recalculated independently


# 10. Rejection/detection of a deliberately incorrect solver-reported objective
def test_deliberately_incorrect_solver_reported_objective():
    prob = parse_problem_dict(sample_valid_dict())
    candidate = CandidateAssignment(
        assignment={"T0": "R1", "T1": "R2", "T2": "R1"},
        solver_reported_objective=-50.0,  # bogus
    )
    report = validate_candidate_solution(prob, candidate)
    assert report.is_feasible
    assert report.recalculated_objective == 8.0
    assert report.recalculated_objective != candidate.solver_reported_objective
    assert report.objective_integrity_status == "MISMATCH"
    assert report.is_objective_consistent is False
    assert any("Objective integrity mismatch" in msg for msg in report.error_messages)

    # Orchestration boundary must reject such a candidate with SolutionValidationError
    with pytest.raises(SolutionValidationError, match="objective integrity"):
        solve(prob, candidate=candidate)


# 11. Infeasible candidate detection
def test_infeasible_candidate_detection():
    prob = parse_problem_dict(sample_valid_dict())  # R1 capacity is 2
    # Assigning all 3 tasks to R1 exceeds capacity (3 > 2)
    candidate_infeasible = CandidateAssignment(
        assignment={"T0": "R1", "T1": "R1", "T2": "R1"}
    )
    report = validate_candidate_solution(prob, candidate_infeasible)
    assert not report.is_feasible
    assert report.validation_status == "INFEASIBLE"
    assert report.capacity_violations["R1"] == 1

    # Incomplete assignment
    candidate_incomplete = CandidateAssignment(
        assignment={"T0": "R1", "T1": "R1"}
    )
    report_incomplete = validate_candidate_solution(prob, candidate_incomplete)
    assert not report_incomplete.is_structurally_valid
    assert report_incomplete.validation_status == "INVALID"


# 12. End-to-end JSON -> solve -> validate -> result
def test_end_to_end_solve():
    problem_json = json.dumps(sample_valid_dict())
    prob = load_problem_from_json(problem_json)
    result = solve(prob)

    assert result.problem_id == "prob_valid_01"
    assert result.problem_type == "constrained_resource_allocation"
    assert result.solver_id == "cp_sat"
    assert result.solver_status == "OPTIMAL"
    assert result.is_feasible
    assert result.validation_status == "VALID"
    assert result.recalculated_objective == result.solver_reported_objective
    assert result.resource_usage["R1"] <= prob.capacities["R1"]
    assert result.resource_usage["R2"] <= prob.capacities["R2"]

    exact_result = solve(prob, prefer_cp_sat=False)
    assert exact_result.solver_id == "exact_reference"
    assert exact_result.recalculated_objective == result.recalculated_objective


# 13. CLI smoke test
def test_cli_smoke():
    cmd = [
        sys.executable,
        "-m",
        "qit_solver",
        "solve",
        "examples/resource_allocation_sample.json",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    assert proc.returncode == 0, f"CLI stderr: {proc.stderr}"
    data = json.loads(proc.stdout)
    assert data["problem_id"] == "example_resource_allocation_01"
    assert data["is_feasible"] is True
    assert data["recalculated_objective"] == 14.0
    assert data["validation_status"] == "VALID"


# 14. Compatibility test showing an M2-style R1/R2/R3/DROP problem can be represented
def test_m2_style_compatibility():
    # Test with real instance from sources/QIT_M2_INSTANCES.json
    with open("sources/QIT_M2_INSTANCES.json", "r", encoding="utf-8") as f:
        catalog = json.load(f)
    m2_inst = catalog["instances"]["SLOT-DEV-N3-MED-01"]

    prob = parse_problem_dict(m2_inst)
    assert prob.problem_id == "ra_n3_medium_s20271011"
    assert prob.problem_type == "constrained_resource_allocation"
    assert prob.num_tasks == 3
    assert set(prob.resources) == {"R1", "R2", "R3"}
    assert prob.capacities == {"R1": 1, "R2": 1, "R3": 1}

    # Solve and compare with M2 catalog claimed exact optimum
    res = solve(prob)
    assert res.is_feasible
    assert res.recalculated_objective == m2_inst["exact_optimum_objective"]
    # Exact optimum assignment in M2 is [R3, R2, R1] for tasks 0, 1, 2
    assert res.assignment["0"] == m2_inst["exact_optimum_assignment"][0]
    assert res.assignment["1"] == m2_inst["exact_optimum_assignment"][1]
    assert res.assignment["2"] == m2_inst["exact_optimum_assignment"][2]


# 15. Strict boolean parsing regression tests
def test_strict_boolean_parsing():
    # "drop_enabled": "false" rejected
    data_str_false = sample_valid_dict()
    data_str_false["drop_enabled"] = "false"
    with pytest.raises(ProblemValidationError, match="'drop_enabled' must be a boolean"):
        parse_problem_dict(data_str_false)

    # "drop_enabled": "true" rejected
    data_str_true = sample_valid_dict()
    data_str_true["drop_enabled"] = "true"
    with pytest.raises(ProblemValidationError, match="'drop_enabled' must be a boolean"):
        parse_problem_dict(data_str_true)

    # numeric 0 rejected
    data_zero = sample_valid_dict()
    data_zero["drop_enabled"] = 0
    with pytest.raises(ProblemValidationError, match="'drop_enabled' must be a boolean"):
        parse_problem_dict(data_zero)

    # numeric 1 rejected
    data_one = sample_valid_dict()
    data_one["drop_enabled"] = 1
    with pytest.raises(ProblemValidationError, match="'drop_enabled' must be a boolean"):
        parse_problem_dict(data_one)

    # null / None rejected
    data_null = sample_valid_dict()
    data_null["drop_enabled"] = None
    with pytest.raises(ProblemValidationError, match="'drop_enabled' must be a boolean"):
        parse_problem_dict(data_null)

    # list rejected
    data_list = sample_valid_dict()
    data_list["drop_enabled"] = []
    with pytest.raises(ProblemValidationError, match="'drop_enabled' must be a boolean"):
        parse_problem_dict(data_list)

    # object rejected
    data_obj = sample_valid_dict()
    data_obj["drop_enabled"] = {}
    with pytest.raises(ProblemValidationError, match="'drop_enabled' must be a boolean"):
        parse_problem_dict(data_obj)

    # Direct model construction also rejects non-boolean drop_enabled
    with pytest.raises(ProblemValidationError, match="'drop_enabled' must be a boolean"):
        ResourceAllocationProblem(
            problem_id="prob_direct",
            problem_type="constrained_resource_allocation",
            tasks=["T0"],
            resources=["R1"],
            capacities={"R1": 1},
            cost_matrix={"T0": {"R1": 1.0}},
            drop_enabled=0,  # type: ignore
        )

    with pytest.raises(ProblemValidationError, match="'drop_enabled' must be a boolean"):
        ResourceAllocationProblem(
            problem_id="prob_direct",
            problem_type="constrained_resource_allocation",
            tasks=["T0"],
            resources=["R1"],
            capacities={"R1": 1},
            cost_matrix={"T0": {"R1": 1.0}},
            drop_enabled="false",  # type: ignore
        )

    # Valid booleans True and False are accepted
    data_valid_true = sample_valid_dict()
    data_valid_true["drop_enabled"] = True
    prob_true = parse_problem_dict(data_valid_true)
    assert prob_true.drop_enabled is True

    data_valid_false = sample_valid_dict()
    data_valid_false["drop_enabled"] = False
    data_valid_false["capacities"]["R1"] = 3
    prob_false = parse_problem_dict(data_valid_false)
    assert prob_false.drop_enabled is False


# 16. Finite numeric validation regression tests
def test_finite_numeric_validation():
    # NaN cost rejected
    data_nan = sample_valid_dict()
    data_nan["cost_matrix"]["T0"]["R1"] = float("nan")
    with pytest.raises(ProblemValidationError, match="finite numeric value"):
        parse_problem_dict(data_nan)

    # +Infinity cost rejected
    data_inf = sample_valid_dict()
    data_inf["cost_matrix"]["T0"]["R1"] = float("inf")
    with pytest.raises(ProblemValidationError, match="finite numeric value"):
        parse_problem_dict(data_inf)

    # -Infinity cost rejected
    data_neginf = sample_valid_dict()
    data_neginf["cost_matrix"]["T0"]["R1"] = float("-inf")
    with pytest.raises(ProblemValidationError, match="finite numeric value"):
        parse_problem_dict(data_neginf)

    # Boolean masquerading as cost rejected
    data_bool_cost = sample_valid_dict()
    data_bool_cost["cost_matrix"]["T0"]["R1"] = True
    with pytest.raises(ProblemValidationError, match="finite numeric value"):
        parse_problem_dict(data_bool_cost)

    # Non-finite DROP penalty via drop_penalties path
    data_drop_nan = sample_valid_dict()
    data_drop_nan["drop_penalties"] = {"T0": float("nan"), "T1": 10.0, "T2": 10.0}
    with pytest.raises(ProblemValidationError, match="finite numeric value"):
        parse_problem_dict(data_drop_nan)

    data_drop_inf = sample_valid_dict()
    data_drop_inf["drop_penalties"] = {"T0": float("inf"), "T1": 10.0, "T2": 10.0}
    with pytest.raises(ProblemValidationError, match="finite numeric value"):
        parse_problem_dict(data_drop_inf)

    data_drop_neginf = sample_valid_dict()
    data_drop_neginf["drop_penalties"] = {"T0": float("-inf"), "T1": 10.0, "T2": 10.0}
    with pytest.raises(ProblemValidationError, match="finite numeric value"):
        parse_problem_dict(data_drop_neginf)

    data_drop_bool = sample_valid_dict()
    data_drop_bool["drop_penalties"] = {"T0": False, "T1": 10.0, "T2": 10.0}
    with pytest.raises(ProblemValidationError, match="finite numeric value"):
        parse_problem_dict(data_drop_bool)

    # Non-finite DROP penalty via cost_matrix DROP option path
    data_cost_drop_nan = sample_valid_dict()
    data_cost_drop_nan["cost_matrix"]["T0"]["DROP"] = float("nan")
    with pytest.raises(ProblemValidationError, match="finite numeric value"):
        parse_problem_dict(data_cost_drop_nan)

    data_cost_drop_inf = sample_valid_dict()
    data_cost_drop_inf["cost_matrix"]["T0"]["DROP"] = float("inf")
    with pytest.raises(ProblemValidationError, match="finite numeric value"):
        parse_problem_dict(data_cost_drop_inf)

    data_cost_drop_neginf = sample_valid_dict()
    data_cost_drop_neginf["cost_matrix"]["T0"]["DROP"] = float("-inf")
    with pytest.raises(ProblemValidationError, match="finite numeric value"):
        parse_problem_dict(data_cost_drop_neginf)

    # Valid finite float costs still work properly
    data_valid_floats = sample_valid_dict()
    data_valid_floats["cost_matrix"]["T0"]["R1"] = 3.75
    data_valid_floats["cost_matrix"]["T0"]["R2"] = 5.25
    data_valid_floats["cost_matrix"]["T0"]["DROP"] = 10.5
    prob_floats = parse_problem_dict(data_valid_floats)
    assert prob_floats.get_cost("T0", "R1") == 3.75
    result = solve(prob_floats)
    assert result.is_feasible
    assert result.validation_status == "VALID"
    assert result.objective_integrity_status == "MATCH"
    assert result.is_objective_consistent is True


# 17. Candidate without reported objective can still be independently validated
def test_candidate_without_reported_objective():
    prob = parse_problem_dict(sample_valid_dict())
    candidate = CandidateAssignment(
        assignment={"T0": "R1", "T1": "R2", "T2": "R1"},
        solver_reported_objective=None,
    )
    report = validate_candidate_solution(prob, candidate)
    assert report.is_feasible
    assert report.recalculated_objective == 8.0
    assert report.objective_integrity_status == "NOT_REPORTED"
    assert report.is_objective_consistent is None

    result = solve(prob, candidate=candidate)
    assert result.is_feasible
    assert result.validation_status == "VALID"
    assert result.recalculated_objective == 8.0
    assert result.solver_reported_objective is None
    assert result.objective_integrity_status == "NOT_REPORTED"
    assert result.is_objective_consistent is None
