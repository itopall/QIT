"""Targeted unit, API, and validation tests for P3/S5 interactive Gantt & What-If comparison."""

import copy
import pytest
from fastapi.testclient import TestClient

from qit_solver.api import app
from qit_solver.decision import analyze, scenario, scenario_problem, solve_and_analyze
from qit_solver.exceptions import ProblemValidationError, SolutionValidationError
from qit_solver.model import parse_problem_dict
from qit_solver.scheduling import (
    Operation,
    ScheduledJob,
    SchedulingCandidate,
    SchedulingProblem,
    validate_scheduling_candidate,
)


@pytest.fixture
def client():
    return TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)


def test_analyze_scheduling_with_multi_operations():
    """Verify analyze correctly extracts operations, machines, and durations for multi-op problems."""
    ops = {
        "op1_1": Operation("op1_1", "job1", {"M1": 10.0, "M2": 15.0}),
        "op1_2": Operation("op1_2", "job1", {"M1": 12.0, "M2": 8.0}, predecessors=("op1_1",)),
        "op2_1": Operation("op2_1", "job2", {"M1": 5.0, "M2": 20.0}),
    }
    p = SchedulingProblem(
        problem_id="multi_op_test",
        problem_type="parallel_machine_scheduling",
        jobs=["job1", "job2"],
        machines=["M1", "M2"],
        operations=ops,
    )
    result = solve_and_analyze(p, solver_id="cp_sat")
    analysis = result["analysis"]
    assert analysis["validation_status"] == "VALID"
    assert len(analysis["metrics"]["jobs"]) == 3
    # Verify all jobs have durations and operation_ids
    for j in analysis["metrics"]["jobs"]:
        assert j["duration"] > 0
        assert "operation_id" in j
        assert j["operation_id"] in ops


def test_analyze_scheduling_with_setup_and_maintenance():
    """Verify analyze extracts setup intervals, machine maintenance windows, and metrics."""
    p = SchedulingProblem(
        problem_id="setup_maint_test",
        problem_type="parallel_machine_scheduling",
        jobs=["A", "B"],
        machines=["M1"],
        processing_times={"A": {"M1": 10}, "B": {"M1": 15}},
        setup_families={"A": "FA", "B": "FB"},
        setup_times={"FA": {"FB": 5}, "FB": {"FA": 5}},
        initial_setup_times={"FA": 3, "FB": 2},
        machine_calendars={"M1": {"available": [[0, 100]], "maintenance": [[30, 40]]}},
        horizon=100,
        time_unit="minute",
    )
    result = solve_and_analyze(p, solver_id="cp_sat")
    analysis = result["analysis"]
    assert analysis["validation_status"] == "VALID"
    assert analysis["metrics"]["total_setup_time"] is not None
    assert analysis["metrics"]["total_setup_time"] > 0

    m1_data = next(m for m in analysis["metrics"]["machines"] if m["machine"] == "M1")
    assert m1_data["maintenance_windows"] == [[30, 40]]
    assert m1_data["setup_time"] > 0


def test_analyze_scheduling_due_dates_and_tardiness():
    """Verify due dates, tardiness metrics, and tardy flags are correctly derived."""
    p = SchedulingProblem(
        problem_id="tardiness_test",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1"],
        processing_times={"J1": {"M1": 20.0}, "J2": {"M1": 20.0}},
        due_dates={"J1": 15.0, "J2": 50.0},
        priority_weights={"J1": 2.0, "J2": 1.0},
    )
    result = solve_and_analyze(p, solver_id="cp_sat")
    analysis = result["analysis"]
    assert analysis["validation_status"] == "VALID"
    assert analysis["metrics"]["tardy_jobs_count"] >= 1
    assert analysis["metrics"]["total_tardiness"] > 0
    assert analysis["metrics"]["weighted_tardiness"] > 0

    # At least one job should be marked as tardy
    tardy_entries = [j for j in analysis["metrics"]["jobs"] if j.get("tardy")]
    assert len(tardy_entries) >= 1
    assert tardy_entries[0]["tardiness"] > 0
    assert tardy_entries[0]["due_date"] is not None


def test_scenario_machine_unavailable_preserves_baseline():
    """Verify machine_unavailable produces a valid alternative schedule while baseline is immutable."""
    p = SchedulingProblem(
        problem_id="sched_whatif_machine",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2", "J3"],
        machines=["M1", "M2"],
        processing_times={
            "J1": {"M1": 10.0, "M2": 12.0},
            "J2": {"M1": 15.0, "M2": 10.0},
            "J3": {"M1": 8.0, "M2": 14.0},
        },
    )
    orig_copy = copy.deepcopy(p.to_dict())

    op = {"type": "machine_unavailable", "machine": "M1"}
    res = scenario(p, op, solver_id="cp_sat")

    # Baseline problem in response matches original exactly
    assert res["baseline"]["problem"] == orig_copy
    assert p.to_dict() == orig_copy

    impact = res["impact"]
    assert impact["feasible"] is True
    assert impact["outcome"] == "FEASIBLE"
    assert impact["status_before"] == "VALID"
    assert impact["status_after"] == "VALID"

    # All jobs in scenario problem must be on M2
    assert res["scenario_problem"]["machines"] == ["M2"]
    for j in res["scenario"]["analysis"]["metrics"]["jobs"]:
        assert j["machine"] == "M2"


def test_scenario_maintenance_window():
    """Verify adding a maintenance window forces jobs to move around the maintenance interval."""
    p = SchedulingProblem(
        problem_id="sched_whatif_maint",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1"],
        processing_times={"J1": {"M1": 20}, "J2": {"M1": 20}},
        machine_calendars={"M1": {"available": [[0, 200]], "maintenance": []}},
        horizon=200,
        time_unit="minute",
    )
    baseline_res = solve_and_analyze(p, solver_id="cp_sat")
    base_makespan = baseline_res["analysis"]["objective_value"]
    assert base_makespan == 40

    op = {"type": "maintenance_window", "machine": "M1", "start": 10, "end": 30}
    res = scenario(p, op, solver_id="cp_sat")

    impact = res["impact"]
    assert impact["feasible"] is True
    # Makespan must increase because [10, 30] was blocked
    assert impact["objective_after"] > base_makespan
    assert impact["direction"] == "worsened"

    # Verify no job overlaps [10, 30]
    for j in res["scenario"]["analysis"]["metrics"]["jobs"]:
        s, f = j["start"], j["finish"]
        assert f <= 10 or s >= 30, f"Job {j['job']} overlaps maintenance: [{s}, {f})"


def test_scenario_due_date_and_priority_weight():
    """Verify due_date and priority_weight scenarios update problem attributes without mutability."""
    p = SchedulingProblem(
        problem_id="sched_whatif_due",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1"],
        processing_times={"J1": {"M1": 10.0}, "J2": {"M1": 20.0}},
        due_dates={"J1": 30.0, "J2": 30.0},
        priority_weights={"J1": 1.0, "J2": 1.0},
    )

    # 1. Due date change
    op_due = {"type": "due_date", "job": "J1", "due_date": 5.0}
    res_due = scenario(p, op_due, solver_id="cp_sat")
    assert res_due["scenario_problem"]["due_dates"]["J1"] == 5.0
    assert p.due_dates["J1"] == 30.0  # Original not mutated

    # 2. Priority weight change
    op_weight = {"type": "priority_weight", "job": "J2", "weight": 5.0}
    res_w = scenario(p, op_weight, solver_id="cp_sat")
    assert res_w["scenario_problem"]["priority_weights"]["J2"] == 5.0
    assert p.priority_weights["J2"] == 1.0  # Original not mutated


def test_scenario_duration_change():
    """Verify duration change increases/decreases makespan as expected."""
    p = SchedulingProblem(
        problem_id="sched_whatif_dur",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1"],
        processing_times={"J1": {"M1": 10.0}, "J2": {"M1": 10.0}},
    )
    op_dur = {"type": "duration", "job": "J1", "machine": "M1", "duration": 25.0}
    res_dur = scenario(p, op_dur, solver_id="cp_sat")

    assert res_dur["impact"]["feasible"] is True
    assert res_dur["impact"]["objective_after"] == 35.0
    assert res_dur["impact"]["delta"] == 15.0
    assert res_dur["impact"]["direction"] == "worsened"


def test_scenario_setup_time_change():
    """Verify changing setup times affects total setup time in scenario result."""
    p = SchedulingProblem(
        problem_id="sched_whatif_setup",
        problem_type="parallel_machine_scheduling",
        jobs=["A", "B"],
        machines=["M1"],
        processing_times={"A": {"M1": 10.0}, "B": {"M1": 10.0}},
        setup_families={"A": "FA", "B": "FB"},
        setup_times={"FA": {"FB": 2.0}, "FB": {"FA": 2.0}},
    )
    op_setup = {"type": "setup_time", "from_family": "FA", "to_family": "FB", "setup_time": 12.0}
    res_setup = scenario(p, op_setup, solver_id="cp_sat")

    assert res_setup["impact"]["feasible"] is True
    assert res_setup["scenario_problem"]["setup_times"]["FA"]["FB"] == 12.0
    assert p.setup_times["FA"]["FB"] == 2.0  # Original untouched


def test_scenario_infeasible_preserves_baseline():
    """Verify removing the only available machine safely reports infeasibility without crashing."""
    p = SchedulingProblem(
        problem_id="sched_infeas_test",
        problem_type="parallel_machine_scheduling",
        jobs=["J1"],
        machines=["M1"],
        processing_times={"J1": {"M1": 10.0}},
    )
    op = {"type": "machine_unavailable", "machine": "M1"}
    res = scenario(p, op, solver_id="cp_sat")

    assert res["impact"]["feasible"] is False
    assert res["impact"]["outcome"] == "PROVEN_INFEASIBLE"
    assert res["scenario"] is None
    assert res["baseline"]["analysis"]["validation_status"] == "VALID"


def test_scenario_anti_elevation_and_proof():
    """Verify proof status anti-elevation: FEASIBLE is never reported as PROVEN_MODEL_OPTIMUM."""
    p = SchedulingProblem(
        problem_id="anti_elev_test",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1", "M2"],
        processing_times={"J1": {"M1": 10.0, "M2": 15.0}, "J2": {"M1": 12.0, "M2": 8.0}},
    )
    # CP-SAT on small unconstrained problem can prove model optimum
    res = solve_and_analyze(p, solver_id="cp_sat")
    assert res["analysis"]["optimality_status"] in ("PROVEN_MODEL_OPTIMUM", "NOT_PROVEN")

    # Injected candidate or heuristic must be NOT_PROVEN
    jobs = [ScheduledJob("J1", "M1", 0.0, 10.0), ScheduledJob("J2", "M2", 0.0, 8.0)]
    cand = SchedulingCandidate(jobs, "classical_heuristic", reported_makespan=10.0)
    rep = validate_scheduling_candidate(p, cand)
    assert rep.validation_status == "VALID"

    mock_result = {
        "problem_id": p.problem_id,
        "problem_type": p.problem_type,
        "selected_solver": "classical_heuristic",
        "validation_status": "VALID",
        "objective_name": "makespan",
        "objective_value": 10.0,
        "solution": [j.to_dict() for j in jobs],
    }

    class MockServiceResult:
        def to_dict(self):
            return mock_result

    analysis = analyze(p, MockServiceResult())
    assert analysis["optimality_status"] == "NOT_PROVEN"


def test_api_decision_scenario_all_types(client):
    """Test /v1/decision/scenario endpoint handles all new scenario operations with real solver."""
    prob = {
        "problem_id": "api_scenario_test",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2"],
        "machines": ["M1", "M2"],
        "processing_times": {"J1": {"M1": 10, "M2": 15}, "J2": {"M1": 20, "M2": 10}},
        "due_dates": {"J1": 25, "J2": 25},
        "priority_weights": {"J1": 1.0, "J2": 1.0},
    }

    # 1. machine_unavailable
    r1 = client.post(
        "/v1/decision/scenario",
        json={"problem": prob, "operation": {"type": "machine_unavailable", "machine": "M1"}},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["impact"]["feasible"] is True
    assert d1["impact"]["makespan_after"] is not None

    # 2. due_date
    r2 = client.post(
        "/v1/decision/scenario",
        json={"problem": prob, "operation": {"type": "due_date", "job": "J1", "due_date": 5}},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["impact"]["feasible"] is True

    # 3. priority_weight
    r3 = client.post(
        "/v1/decision/scenario",
        json={"problem": prob, "operation": {"type": "priority_weight", "job": "J2", "weight": 3.5}},
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["impact"]["feasible"] is True

    # 4. duration
    r4 = client.post(
        "/v1/decision/scenario",
        json={"problem": prob, "operation": {"type": "duration", "job": "J1", "machine": "M2", "duration": 30}},
    )
    assert r4.status_code == 200
    d4 = r4.json()
    assert d4["impact"]["feasible"] is True


def test_api_decision_scenario_fail_closed_validation(client):
    """Test invalid scenario operations are rejected fail-closed with HTTP 400 or 422."""
    prob = {
        "problem_id": "api_scenario_fail",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 10}},
    }

    # Unknown operation key -> 400
    r_bad_key = client.post(
        "/v1/decision/scenario",
        json={"problem": prob, "operation": {"type": "due_date", "job": "J1", "due_date": 10, "evil_key": 123}},
    )
    assert r_bad_key.status_code == 400

    # Unknown operation type -> 422 (ProblemValidationError caught and mapped to 422)
    r_bad_type = client.post(
        "/v1/decision/scenario",
        json={"problem": prob, "operation": {"type": "unknown_type"}},
    )
    assert r_bad_type.status_code in (400, 422)
