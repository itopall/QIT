"""TASK_OPT_20A: Milestone P1 tests for skill compatibility and workload bounds.

Covers test matrix T01 - T20:
- T01: Backward compatibility (no new fields -> identical L4 behavior)
- T02: Basic skill compatibility match
- T03: Unskilled resource rejection (routed to eligible resource or DROP)
- T04: Multi-skill subset verification (req subset of avail)
- T05: Empty skill lists (freely compatible)
- T06: Duplicate skills (cleanly deduplicated)
- T07: Invalid skill types -> ProblemValidationError (400)
- T08: Max workload bound compliance
- T09: Min workload bound compliance
- T10: min_workload > max_workload -> ProblemValidationError (400)
- T11: Negative workload / bounds -> ProblemValidationError (400)
- T12: Impossible min workload -> InfeasibleAllocationError (422)
- T13: Dropped tasks excluded from resource workload
- T14: Dual enforcement: capacity (count) + workload (weighted sum)
- T15: CLI execution with new fields
- T16: REST API /v1/solve with new fields
- T17: Web JSON solve/compare contract with evidence
- T18: Independent validator directly catches skill/workload violations
- T19: VALIDATED_PROVEN_OPTIMAL is never minted on invalid solutions
- T20: Deterministic repeatability with seed
"""

import json
import os
import tempfile
import pytest
from starlette.testclient import TestClient

from qit_solver.api import app
from qit_solver.cli import main as cli_main
from qit_solver.constants import CP_SAT_SOLVER_ID
from qit_solver.cp_sat import is_ortools_available, solve_cp_sat
from qit_solver.exceptions import InfeasibleAllocationError, ProblemValidationError, SolutionValidationError
from qit_solver.model import ResourceAllocationProblem, parse_problem_dict
from qit_solver.optimality import optimality_scope, proof_status
from qit_solver.service import solve
from qit_solver.validator import CandidateAssignment, validate_candidate_solution


@pytest.fixture
def base_problem_dict():
    return {
        "problem_id": "test_p1_base",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T1", "T2", "T3"],
        "resources": ["R1", "R2"],
        "capacities": {"R1": 2, "R2": 2},
        "cost_matrix": {
            "T1": {"R1": 10.0, "R2": 20.0, "DROP": 100.0},
            "T2": {"R1": 20.0, "R2": 15.0, "DROP": 100.0},
            "T3": {"R1": 30.0, "R2": 25.0, "DROP": 100.0},
        },
        "drop_enabled": True,
        "drop_option": "DROP",
    }


# =========================================================================
# T01: Backward compatibility (L4 behavior preserved when fields omitted)
# =========================================================================
def test_t01_backward_compatibility(base_problem_dict):
    problem = parse_problem_dict(base_problem_dict)
    assert problem.required_skills is None
    assert problem.available_skills is None
    assert problem.task_workload is None
    assert problem.min_workload is None
    assert problem.max_workload is None

    result = solve(problem, solver_id=CP_SAT_SOLVER_ID)
    assert result.validation_status == "VALID"
    assert result.is_feasible is True
    assert result.solver_status == "OPTIMAL"
    assert result.assignment == {"T1": "R1", "T2": "R2", "T3": "R2"}
    assert result.recalculated_objective == 50.0

    scope = optimality_scope(problem)
    assert "skill_compatibility" not in scope["enforced_constraints"]
    assert "workload_bounds" not in scope["enforced_constraints"]
    assert scope["enforced_constraints"] == ["task_eligibility", "capacities", "drop_policy"]


# =========================================================================
# T02: Basic skill compatibility match
# =========================================================================
def test_t02_basic_skill_compatibility(base_problem_dict):
    data = dict(base_problem_dict)
    # T1 requires python (only R1 has it)
    data["required_skills"] = {"T1": ["python"], "T2": [], "T3": []}
    data["available_skills"] = {"R1": ["python"], "R2": ["java"]}

    problem = parse_problem_dict(data)
    assert problem.is_skill_compatible("T1", "R1") is True
    assert problem.is_skill_compatible("T1", "R2") is False

    result = solve(problem, solver_id=CP_SAT_SOLVER_ID)
    assert result.assignment["T1"] == "R1"
    assert result.validation_status == "VALID"
    assert result.is_feasible is True

    scope = optimality_scope(problem)
    assert "skill_compatibility" in scope["enforced_constraints"]


# =========================================================================
# T03: Unskilled resource rejection (routed to eligible resource or DROP)
# =========================================================================
def test_t03_unskilled_resource_rejection(base_problem_dict):
    data = dict(base_problem_dict)
    # T1 requires 'cplusplus'; neither R1 nor R2 has it. DROP is available.
    data["required_skills"] = {"T1": ["cplusplus"]}
    data["available_skills"] = {"R1": ["python"], "R2": ["java"]}

    problem = parse_problem_dict(data)
    result = solve(problem, solver_id=CP_SAT_SOLVER_ID)
    assert result.validation_status == "VALID"
    # T1 must be dropped because neither real resource is compatible
    assert result.assignment["T1"] == "DROP"
    assert result.recalculated_objective == 100.0 + 15.0 + 25.0  # DROP(T1) + R2(T2) + R2(T3)


# =========================================================================
# T04: Multi-skill subset verification (req subset of avail)
# =========================================================================
def test_t04_multiskill_subset_verification(base_problem_dict):
    data = dict(base_problem_dict)
    # T1 requires ['python', 'ml'].
    # R1 has only ['python'], R2 has ['python', 'ml', 'cloud'].
    # Cost for R1 is 10, cost for R2 is 20. Even though R1 is cheaper, only R2 has both skills!
    data["required_skills"] = {"T1": ["python", "ml"]}
    data["available_skills"] = {
        "R1": ["python"],
        "R2": ["python", "ml", "cloud"],
    }

    problem = parse_problem_dict(data)
    assert problem.is_skill_compatible("T1", "R1") is False
    assert problem.is_skill_compatible("T1", "R2") is True

    result = solve(problem, solver_id=CP_SAT_SOLVER_ID)
    assert result.validation_status == "VALID"
    assert result.assignment["T1"] == "R2"


# =========================================================================
# T05: Empty skill lists (freely compatible)
# =========================================================================
def test_t05_empty_skills_freely_compatible(base_problem_dict):
    data = dict(base_problem_dict)
    data["required_skills"] = {"T1": [], "T2": []}
    data["available_skills"] = {"R1": [], "R2": []}

    problem = parse_problem_dict(data)
    for t in problem.tasks:
        for r in problem.resources:
            assert problem.is_skill_compatible(t, r) is True

    result = solve(problem, solver_id=CP_SAT_SOLVER_ID)
    assert result.validation_status == "VALID"
    assert result.assignment == {"T1": "R1", "T2": "R2", "T3": "R2"}


# =========================================================================
# T06: Duplicate skills (cleanly deduplicated)
# =========================================================================
def test_t06_duplicate_skills_deduplicated(base_problem_dict):
    data = dict(base_problem_dict)
    data["required_skills"] = {"T1": ["python", "python", "python"]}
    data["available_skills"] = {"R1": ["python", "python"], "R2": ["java"]}

    problem = parse_problem_dict(data)
    assert problem.get_required_skills("T1") == {"python"}
    assert problem.get_available_skills("R1") == {"python"}
    assert problem.is_skill_compatible("T1", "R1") is True

    result = solve(problem, solver_id=CP_SAT_SOLVER_ID)
    assert result.assignment["T1"] == "R1"
    assert result.validation_status == "VALID"


# =========================================================================
# T07: Invalid skill types -> ProblemValidationError (400)
# =========================================================================
def test_t07_invalid_skill_types(base_problem_dict):
    # Non-dict skills
    bad1 = dict(base_problem_dict, required_skills=["python"])
    with pytest.raises(ProblemValidationError):
        parse_problem_dict(bad1)

    # Non-list skills for task
    bad2 = dict(base_problem_dict, required_skills={"T1": 123})
    with pytest.raises(ProblemValidationError):
        parse_problem_dict(bad2)

    # Non-string skill item (int)
    bad3 = dict(base_problem_dict, required_skills={"T1": ["python", 42]})
    with pytest.raises(ProblemValidationError):
        parse_problem_dict(bad3)

    # Empty string skill item
    bad4 = dict(base_problem_dict, available_skills={"R1": ["   "]})
    with pytest.raises(ProblemValidationError):
        parse_problem_dict(bad4)

    # Unknown task in required_skills
    bad5 = dict(base_problem_dict, required_skills={"UNKNOWN_TASK": ["python"]})
    with pytest.raises(ProblemValidationError):
        parse_problem_dict(bad5)

    # Unknown resource in available_skills
    bad6 = dict(base_problem_dict, available_skills={"UNKNOWN_RES": ["python"]})
    with pytest.raises(ProblemValidationError):
        parse_problem_dict(bad6)


# =========================================================================
# T08: Max workload bound compliance
# =========================================================================
def test_t08_max_workload_compliance(base_problem_dict):
    data = dict(base_problem_dict)
    # T1 workload 3, T2 workload 3, T3 workload 1.
    # Capacities are 2 each.
    # Set R1 max_workload = 4.
    # Cheaper assignments are T1->R1 (10) and T2->R1 (20).
    # But together workload is 6 > 4, so R1 can only take at most one of T1 or T2!
    data["task_workload"] = {"T1": 3, "T2": 3, "T3": 1}
    data["max_workload"] = {"R1": 4, "R2": 10}

    problem = parse_problem_dict(data)
    result = solve(problem, solver_id=CP_SAT_SOLVER_ID)
    assert result.validation_status == "VALID"
    assert result.is_feasible is True

    # R1 total workload must be <= 4
    r1_tasks = [t for t, r in result.assignment.items() if r == "R1"]
    r1_load = sum(problem.get_task_workload(t) for t in r1_tasks)
    assert r1_load <= 4
    assert result.validation_report.resource_workload["R1"] == r1_load
    assert result.validation_report.total_workload_violations == 0


# =========================================================================
# T09: Min workload bound compliance
# =========================================================================
def test_t09_min_workload_compliance(base_problem_dict):
    data = dict(base_problem_dict)
    # R1 has min_workload = 3.
    # Tasks have workloads: T1=2, T2=2, T3=1.
    # Without min_workload, R1 might get only T1 (load 2) or T2 (load 2).
    # With min_workload = 3, R1 must get at least 3 workload units (e.g. T1+T3 or T2+T3 or T1+T2).
    data["task_workload"] = {"T1": 2, "T2": 2, "T3": 1}
    data["min_workload"] = {"R1": 3}

    problem = parse_problem_dict(data)
    result = solve(problem, solver_id=CP_SAT_SOLVER_ID)
    assert result.validation_status == "VALID"
    assert result.is_feasible is True

    r1_load = result.validation_report.resource_workload["R1"]
    assert r1_load >= 3
    assert result.validation_report.total_workload_violations == 0


# =========================================================================
# T10: min_workload > max_workload -> ProblemValidationError (400)
# =========================================================================
def test_t10_min_greater_than_max_workload_rejected(base_problem_dict):
    data = dict(base_problem_dict)
    data["min_workload"] = {"R1": 10}
    data["max_workload"] = {"R1": 5}

    with pytest.raises(ProblemValidationError) as exc_info:
        parse_problem_dict(data)
    assert "cannot exceed max_workload" in str(exc_info.value)


# =========================================================================
# T11: Negative workload / bounds -> ProblemValidationError (400)
# =========================================================================
def test_t11_negative_workload_rejected(base_problem_dict):
    # Negative task workload
    bad1 = dict(base_problem_dict, task_workload={"T1": -5})
    with pytest.raises(ProblemValidationError):
        parse_problem_dict(bad1)

    # Negative min_workload
    bad2 = dict(base_problem_dict, min_workload={"R1": -1})
    with pytest.raises(ProblemValidationError):
        parse_problem_dict(bad2)

    # Negative max_workload
    bad3 = dict(base_problem_dict, max_workload={"R1": -10})
    with pytest.raises(ProblemValidationError):
        parse_problem_dict(bad3)

    # Non-integer workload (float)
    bad4 = dict(base_problem_dict, task_workload={"T1": 2.5})
    with pytest.raises(ProblemValidationError):
        parse_problem_dict(bad4)


# =========================================================================
# T12: Impossible min workload -> InfeasibleAllocationError (422)
# =========================================================================
def test_t12_impossible_min_workload_infeasible(base_problem_dict):
    data = dict(base_problem_dict)
    # Total workload of all tasks is 3 (1+1+1).
    # But R1 requires min_workload = 10!
    data["min_workload"] = {"R1": 10}

    problem = parse_problem_dict(data)
    with pytest.raises(InfeasibleAllocationError):
        solve(problem, solver_id=CP_SAT_SOLVER_ID)


# =========================================================================
# T13: Dropped tasks excluded from resource workload
# =========================================================================
def test_t13_dropped_tasks_excluded_from_workload(base_problem_dict):
    data = dict(base_problem_dict)
    data["task_workload"] = {"T1": 10, "T2": 2, "T3": 2}
    # T1 requires 'rare_skill'; no resource has it, so T1 will DROP.
    data["required_skills"] = {"T1": ["rare_skill"]}
    data["available_skills"] = {"R1": ["common"], "R2": ["common"]}
    data["max_workload"] = {"R1": 5, "R2": 5}

    problem = parse_problem_dict(data)
    result = solve(problem, solver_id=CP_SAT_SOLVER_ID)
    assert result.validation_status == "VALID"
    assert result.assignment["T1"] == "DROP"

    # R1 and R2 workloads must only sum non-dropped tasks
    loads = result.validation_report.resource_workload
    assert loads["R1"] <= 5
    assert loads["R2"] <= 5
    assert sum(loads.values()) == 4  # T2(2) + T3(2)


# =========================================================================
# T14: Dual enforcement: capacity (count) + workload (weighted sum)
# =========================================================================
def test_t14_capacity_and_workload_dual_enforcement(base_problem_dict):
    data = dict(base_problem_dict)
    # R1 has capacity 3 (can take 3 tasks), but max_workload 5.
    # Tasks T1, T2, T3 have workload 3 each.
    # Count 2 <= capacity 3, but workload 6 > 5.
    # R1 can take at most 1 task!
    data["capacities"] = {"R1": 3, "R2": 1}
    data["task_workload"] = {"T1": 3, "T2": 3, "T3": 3}
    data["max_workload"] = {"R1": 5, "R2": 5}

    problem = parse_problem_dict(data)
    result = solve(problem, solver_id=CP_SAT_SOLVER_ID)
    assert result.validation_status == "VALID"

    r1_tasks = [t for t, r in result.assignment.items() if r == "R1"]
    r2_tasks = [t for t, r in result.assignment.items() if r == "R2"]
    # R1 capacity is 3, but max_workload=5 restricts to at most 1 task
    assert len(r1_tasks) <= 1
    # R2 capacity is 1, max_workload=5 allows 1 task
    assert len(r2_tasks) <= 1
    # Remaining task must be dropped
    assert result.assignment.get("T3") == "DROP" or any(v == "DROP" for v in result.assignment.values())


# =========================================================================
# T15: CLI execution with new fields
# =========================================================================
def test_t15_cli_execution_with_new_fields(base_problem_dict, capsys):
    data = dict(base_problem_dict)
    data["required_skills"] = {"T1": ["python"]}
    data["available_skills"] = {"R1": ["python"], "R2": ["java"]}
    data["task_workload"] = {"T1": 2, "T2": 1, "T3": 1}
    data["max_workload"] = {"R1": 5, "R2": 5}

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(data, f)
        path = f.name

    try:
        exit_code = cli_main(["solve", path, "--solver", "cp_sat"])
        assert exit_code == 0
        captured = capsys.readouterr()
        res_json = json.loads(captured.out)
        assert res_json["validation_status"] == "VALID"
        assert res_json["assignment"]["T1"] == "R1"
        assert "resource_workload" in res_json
    finally:
        if os.path.exists(path):
            os.remove(path)


# =========================================================================
# T16: REST API /v1/solve with new fields
# =========================================================================
def test_t16_rest_api_solve_with_new_fields(base_problem_dict):
    data = dict(base_problem_dict)
    data["required_skills"] = {"T1": ["python"]}
    data["available_skills"] = {"R1": ["python"], "R2": ["java"]}
    data["task_workload"] = {"T1": 2, "T2": 1, "T3": 1}
    data["max_workload"] = {"R1": 5, "R2": 5}

    client = TestClient(app, base_url="http://localhost")
    resp = client.post("/v1/solve", json={"problem": data, "solver": "cp_sat"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["validation_status"] == "VALID"
    assert body["assignment"]["T1"] == "R1"
    assert body["selected_solver"] == "cp_sat"


# =========================================================================
# T17: Web JSON solve/compare contract with evidence
# =========================================================================
def test_t17_web_json_solve_contract_with_evidence(base_problem_dict):
    data = dict(base_problem_dict)
    data["required_skills"] = {"T1": ["ml"]}
    data["available_skills"] = {"R1": ["web"], "R2": ["ml"]}
    data["task_workload"] = {"T1": 2, "T2": 2, "T3": 2}
    data["min_workload"] = {"R2": 2}

    client = TestClient(app, base_url="http://localhost")
    resp = client.post("/v1/solve", json={"problem": data, "solver": "cp_sat", "include_evidence": True})
    assert resp.status_code == 200
    body = resp.json()
    assert "evidence" in body
    ev = body["evidence"]
    assert ev["feasible"] is True
    assert ev["validation_status"] == "VALID"
    assert ev["proof_status"] == "PROVEN_OPTIMAL"
    assert ev["evidence_class"] == "VALIDATED_PROVEN_OPTIMAL"
    scope = ev["optimality_scope"]
    assert "skill_compatibility" in scope["enforced_constraints"]
    assert "workload_bounds" in scope["enforced_constraints"]


# =========================================================================
# T18: Independent validator directly catches skill/workload violations
# =========================================================================
def test_t18_independent_validator_catches_violations(base_problem_dict):
    data = dict(base_problem_dict)
    data["required_skills"] = {"T1": ["python"]}
    data["available_skills"] = {"R1": ["java"], "R2": ["java"]}  # Neither has python
    data["task_workload"] = {"T1": 5, "T2": 5, "T3": 5}
    data["max_workload"] = {"R1": 4, "R2": 10}

    problem = parse_problem_dict(data)

    # Candidate assigns T1 to R1 (skill violation!) and T2 to R1 (workload violation: 5+5=10 > 4!)
    fake_candidate = CandidateAssignment(
        assignment={"T1": "R1", "T2": "R1", "T3": "R2"},
        solver_reported_objective=45.0,
        solver_id="untrusted_solver",
        solver_status="OPTIMAL",
    )

    report = validate_candidate_solution(problem, fake_candidate)
    assert report.is_feasible is False
    assert report.validation_status == "INFEASIBLE"
    assert any("Skill compatibility violation" in err for err in report.error_messages)
    assert any("Workload violation" in err for err in report.error_messages)
    assert report.workload_violations["R1"] == 6  # 10 - 4 = 6
    assert report.total_workload_violations == 6


# =========================================================================
# T19: VALIDATED_PROVEN_OPTIMAL is never minted on invalid solutions
# =========================================================================
def test_t19_no_proven_optimal_on_invalid_solution(base_problem_dict):
    data = dict(base_problem_dict)
    data["required_skills"] = {"T1": ["python"]}
    data["available_skills"] = {"R1": ["java"], "R2": ["java"]}
    problem = parse_problem_dict(data)

    # Injected invalid candidate
    fake_cand = CandidateAssignment(
        assignment={"T1": "R1", "T2": "R2", "T3": "R2"},
        solver_reported_objective=50.0,
        solver_id="cp_sat",
        solver_status="OPTIMAL",
    )

    # Attempting to solve with injected candidate must fail solution validation
    with pytest.raises(SolutionValidationError):
        solve(problem, solver_id=CP_SAT_SOLVER_ID, candidate=fake_cand)


# =========================================================================
# T20: Deterministic repeatability with seed
# =========================================================================
def test_t20_deterministic_repeatability(base_problem_dict):
    data = dict(base_problem_dict)
    data["required_skills"] = {"T1": ["python"], "T2": ["java"]}
    data["available_skills"] = {"R1": ["python", "java"], "R2": ["python", "java"]}
    data["task_workload"] = {"T1": 2, "T2": 2, "T3": 1}
    data["min_workload"] = {"R1": 1, "R2": 1}
    data["max_workload"] = {"R1": 4, "R2": 4}

    problem = parse_problem_dict(data)

    cfg = {"random_seed": 42, "time_limit": 5.0, "num_workers": 1}
    res1 = solve_cp_sat(problem, config=cfg)
    res2 = solve_cp_sat(problem, config=cfg)

    assert res1.assignment == res2.assignment
    assert res1.solver_reported_objective == res2.solver_reported_objective
    assert res1.metadata["deterministic_seed"] == 42
    assert res2.metadata["deterministic_seed"] == 42
