"""Comprehensive test suite for [P3/S3] multi-operation job routes and precedence dependencies.

Verifies:
1. Multi-operation sequential job routes (3-4 stages) with end(A) <= start(B) precedence.
2. Parallel multi-operation jobs on shared machines with strict NoOverlap.
3. Flexible machine eligibility across operations.
4. Calendar constraints with available shifts and maintenance exclusion for operations.
5. Due dates and weighted tardiness optimization with multi-operation completion semantics.
6. Fail-closed cycle detection (direct self-cycle, 2-node cycle, 3-node cycle, DAG with cross-job dependencies).
7. Fail-closed validation for unknown operations, unknown jobs, unknown machines, negative/zero durations.
8. Independent validation of multi-operation candidates with tamper detection.
9. Proof integrity & anti-elevation: FEASIBLE status cannot be elevated to PROVEN_OPTIMAL.
10. Intake and API (/v1/solve, /v1/solve-intake) round-trip with multi-operation definitions.
11. Full backward compatibility with single-operation scheduling problems.
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List

import pytest

from fastapi.testclient import TestClient

from qit_solver.api import app
from qit_solver.exceptions import ProblemValidationError, SolutionValidationError, SolverExecutionError
from qit_solver.intake import intake
from qit_solver.optimality import NO_PROOF, PROVEN_OPTIMAL, proof_status
from qit_solver.registry import create_default_registry
from qit_solver.scheduling import (
    Operation,
    ScheduledJob,
    SchedulingCandidate,
    SchedulingProblem,
    export_scheduling_csv,
    parse_scheduling_dict,
    solve_scheduling_cp_sat,
    validate_scheduling_candidate,
)
from qit_solver.scheduling_service import solve_scheduling


def test_multi_op_3_stage_linear_route():
    """Verify a 3-stage linear route (op1 -> op2 -> op3) with strict precedence order."""
    problem = SchedulingProblem(
        problem_id="p3_s3_linear_3_stage",
        problem_type="parallel_machine_scheduling",
        jobs=["J1"],
        machines=["M1", "M2", "M3"],
        operations={
            "op1": Operation("op1", "J1", {"M1": 5}, predecessors=()),
            "op2": Operation("op2", "J1", {"M2": 4}, predecessors=("op1",)),
            "op3": Operation("op3", "J1", {"M3": 3}, predecessors=("op2",)),
        },
    )

    candidate = solve_scheduling_cp_sat(problem)
    assert candidate.solver_status == "OPTIMAL"
    assert candidate.reported_makespan == 12.0  # 5 + 4 + 3 = 12

    jobs_by_op = {j.operation_id: j for j in candidate.scheduled_jobs}
    assert set(jobs_by_op.keys()) == {"op1", "op2", "op3"}
    assert jobs_by_op["op1"].machine_id == "M1"
    assert jobs_by_op["op1"].start_time == 0.0
    assert jobs_by_op["op1"].completion_time == 5.0

    assert jobs_by_op["op2"].machine_id == "M2"
    assert jobs_by_op["op2"].start_time >= jobs_by_op["op1"].completion_time
    assert jobs_by_op["op2"].completion_time == jobs_by_op["op2"].start_time + 4.0

    assert jobs_by_op["op3"].machine_id == "M3"
    assert jobs_by_op["op3"].start_time >= jobs_by_op["op2"].completion_time
    assert jobs_by_op["op3"].completion_time == 12.0

    report = validate_scheduling_candidate(problem, candidate)
    assert report.validation_status == "VALID"
    assert report.recalculated_objective == 12.0
    assert report.objective_integrity_status == "MATCH"


def test_multi_op_4_stage_route_with_flexible_machines():
    """Verify a 4-stage route with alternative eligible machines."""
    problem = SchedulingProblem(
        problem_id="p3_s3_flexible_4_stage",
        problem_type="parallel_machine_scheduling",
        jobs=["J1"],
        machines=["M1", "M2", "M3"],
        operations={
            "step1": Operation("step1", "J1", {"M1": 3, "M2": 5}, eligible_machines=["M1", "M2"]),
            "step2": Operation("step2", "J1", {"M2": 4, "M3": 2}, eligible_machines=["M2", "M3"], predecessors=("step1",)),
            "step3": Operation("step3", "J1", {"M1": 2, "M3": 3}, eligible_machines=["M1", "M3"], predecessors=("step2",)),
            "step4": Operation("step4", "J1", {"M2": 1}, eligible_machines=["M2"], predecessors=("step3",)),
        },
    )

    candidate = solve_scheduling_cp_sat(problem)
    assert candidate.solver_status == "OPTIMAL"
    # Optimal choices: step1 on M1 (3), step2 on M3 (2), step3 on M1 (2), step4 on M2 (1) = 8
    assert candidate.reported_makespan == 8.0

    report = validate_scheduling_candidate(problem, candidate)
    assert report.validation_status == "VALID"
    assert report.recalculated_objective == 8.0


def test_parallel_jobs_shared_machine_no_overlap():
    """Verify two jobs with 2 operations each competing for shared machines M1 and M2 without overlap."""
    problem = SchedulingProblem(
        problem_id="p3_s3_two_jobs_shared_machines",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1", "M2"],
        operations={
            "J1_op1": Operation("J1_op1", "J1", {"M1": 4}),
            "J1_op2": Operation("J1_op2", "J1", {"M2": 3}, predecessors=("J1_op1",)),
            "J2_op1": Operation("J2_op1", "J2", {"M1": 2}),
            "J2_op2": Operation("J2_op2", "J2", {"M2": 5}, predecessors=("J2_op1",)),
        },
    )

    candidate = solve_scheduling_cp_sat(problem)
    assert candidate.solver_status == "OPTIMAL"
    # J2_op1 on M1 [0, 2), J1_op1 on M1 [2, 6)
    # J2_op2 on M2 [2, 7), J1_op2 on M2 [7, 10) -> makespan = 10
    assert candidate.reported_makespan == 10.0

    report = validate_scheduling_candidate(problem, candidate)
    assert report.validation_status == "VALID"
    assert report.recalculated_objective == 10.0

    # Verify no overlap on M1
    m1_jobs = [j for j in candidate.scheduled_jobs if j.machine_id == "M1"]
    m1_jobs.sort(key=lambda x: x.start_time)
    assert len(m1_jobs) == 2
    assert m1_jobs[0].completion_time <= m1_jobs[1].start_time

    # Verify no overlap on M2
    m2_jobs = [j for j in candidate.scheduled_jobs if j.machine_id == "M2"]
    m2_jobs.sort(key=lambda x: x.start_time)
    assert len(m2_jobs) == 2
    assert m2_jobs[0].completion_time <= m2_jobs[1].start_time


def test_inter_job_precedence_dependency():
    """Verify cross-job dependency: J2_op1 depends on J1_op1 finishing first."""
    problem = SchedulingProblem(
        problem_id="p3_s3_inter_job_dep",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1", "M2"],
        operations={
            "J1_op1": Operation("J1_op1", "J1", {"M1": 5}),
            "J1_op2": Operation("J1_op2", "J1", {"M2": 2}, predecessors=("J1_op1",)),
            "J2_op1": Operation("J2_op1", "J2", {"M1": 3}, predecessors=("J1_op1",)),  # Inter-job dependency!
            "J2_op2": Operation("J2_op2", "J2", {"M2": 4}, predecessors=("J2_op1",)),
        },
    )

    candidate = solve_scheduling_cp_sat(problem)
    assert candidate.solver_status == "OPTIMAL"
    report = validate_scheduling_candidate(problem, candidate)
    assert report.validation_status == "VALID"

    jobs_by_op = {j.operation_id: j for j in candidate.scheduled_jobs}
    assert jobs_by_op["J2_op1"].start_time >= jobs_by_op["J1_op1"].completion_time


def test_multi_operation_calendar_constraints():
    """Verify multi-operation routes respect maintenance windows and available shifts on machines."""
    problem = SchedulingProblem(
        problem_id="p3_s3_calendar",
        problem_type="parallel_machine_scheduling",
        jobs=["J1"],
        machines=["M1", "M2"],
        horizon=60,
        time_unit="minute",
        machine_calendars={
            "M1": {
                "available": [[0, 50]],
                "maintenance": [[5, 15]],  # Maintenance block on M1
            },
            "M2": {
                "available": [[0, 50]],
                "maintenance": [],
            },
        },
        operations={
            "op1": Operation("op1", "J1", {"M1": 10}),  # Must fit either before 5 or after 15!
            "op2": Operation("op2", "J1", {"M2": 10}, predecessors=("op1",)),
        },
    )

    candidate = solve_scheduling_cp_sat(problem)
    assert candidate.solver_status == "OPTIMAL"
    report = validate_scheduling_candidate(problem, candidate)
    assert report.validation_status == "VALID"

    jobs_by_op = {j.operation_id: j for j in candidate.scheduled_jobs}
    # op1 cannot run in [5, 15); since duration is 10, it cannot run in [0, 5), so it must start at >= 15
    assert jobs_by_op["op1"].start_time >= 15
    assert jobs_by_op["op1"].completion_time >= 25
    assert jobs_by_op["op2"].start_time >= jobs_by_op["op1"].completion_time


def test_multi_operation_due_dates_and_weighted_tardiness():
    """Verify job-level completion semantics and weighted tardiness optimization for multi-operation jobs."""
    # J1 has 2 operations: total duration on M1 then M2 = 4 + 4 = 8. Due date = 5 -> Tardiness = 8 - 5 = 3. Weight = 2 -> 6.
    # J2 has 1 operation: duration on M1 = 6. Due date = 10.
    problem = SchedulingProblem(
        problem_id="p3_s3_weighted_tardiness",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1", "M2"],
        due_dates={"J1": 5.0, "J2": 10.0},
        priority_weights={"J1": 2.0, "J2": 1.0},
        operations={
            "J1_1": Operation("J1_1", "J1", {"M1": 4}),
            "J1_2": Operation("J1_2", "J1", {"M2": 4}, predecessors=("J1_1",)),
            "J2_1": Operation("J2_1", "J2", {"M1": 6}),
        },
    )

    candidate = solve_scheduling_cp_sat(problem, config={"objective": "min_weighted_tardiness"})
    assert candidate.solver_status == "OPTIMAL"
    report = validate_scheduling_candidate(problem, candidate, objective="min_weighted_tardiness")
    assert report.validation_status == "VALID"
    assert report.objective_integrity_status == "MATCH"

    # If J1_1 runs first on M1 [0, 4), J1_2 on M2 [4, 8) -> J1 finishes at 8. Tardiness(J1) = 3, Weighted = 6.
    # J2_1 on M1 [4, 10) -> J2 finishes at 10. Tardiness(J2) = 0.
    # Total weighted tardiness = 6.0!
    assert report.recalculated_objective == 6.0


def test_fail_closed_precedence_cycles():
    """Fail-closed rejection of precedence cycles (self-loop, 2-node cycle, 3-node cycle)."""
    # Self cycle
    with pytest.raises(ProblemValidationError, match="Precedence cycle detected"):
        SchedulingProblem(
            problem_id="self_cycle",
            problem_type="parallel_machine_scheduling",
            jobs=["J1"],
            machines=["M1"],
            operations={
                "op1": Operation("op1", "J1", {"M1": 5}, predecessors=("op1",)),
            },
        )

    # 2-node cycle
    with pytest.raises(ProblemValidationError, match="Precedence cycle detected"):
        SchedulingProblem(
            problem_id="two_node_cycle",
            problem_type="parallel_machine_scheduling",
            jobs=["J1"],
            machines=["M1"],
            operations={
                "op1": Operation("op1", "J1", {"M1": 5}, predecessors=("op2",)),
                "op2": Operation("op2", "J1", {"M1": 4}, predecessors=("op1",)),
            },
        )

    # 3-node cycle
    with pytest.raises(ProblemValidationError, match="Precedence cycle detected"):
        SchedulingProblem(
            problem_id="three_node_cycle",
            problem_type="parallel_machine_scheduling",
            jobs=["J1"],
            machines=["M1"],
            operations={
                "op1": Operation("op1", "J1", {"M1": 5}, predecessors=("op3",)),
                "op2": Operation("op2", "J1", {"M1": 4}, predecessors=("op1",)),
                "op3": Operation("op3", "J1", {"M1": 3}, predecessors=("op2",)),
            },
        )


def test_fail_closed_unknown_references():
    """Fail-closed rejection of unknown predecessor, unknown job, and unknown machine."""
    # Unknown predecessor
    with pytest.raises(ProblemValidationError, match="Unknown predecessor 'missing_op'"):
        SchedulingProblem(
            problem_id="unknown_pred",
            problem_type="parallel_machine_scheduling",
            jobs=["J1"],
            machines=["M1"],
            operations={
                "op1": Operation("op1", "J1", {"M1": 5}, predecessors=("missing_op",)),
            },
        )

    # Unknown job
    with pytest.raises(ProblemValidationError, match="references unknown job 'UnknownJob'"):
        SchedulingProblem(
            problem_id="unknown_job",
            problem_type="parallel_machine_scheduling",
            jobs=["J1"],
            machines=["M1"],
            operations={
                "op1": Operation("op1", "UnknownJob", {"M1": 5}),
            },
        )

    # Job without operations
    with pytest.raises(ProblemValidationError, match="Jobs without operations: \\['J2'\\]"):
        SchedulingProblem(
            problem_id="empty_job",
            problem_type="parallel_machine_scheduling",
            jobs=["J1", "J2"],
            machines=["M1"],
            operations={
                "op1": Operation("op1", "J1", {"M1": 5}),
            },
        )

    # Unknown machine in processing_times
    with pytest.raises(ProblemValidationError, match="contains unknown machine"):
        SchedulingProblem(
            problem_id="unknown_machine",
            problem_type="parallel_machine_scheduling",
            jobs=["J1"],
            machines=["M1"],
            operations={
                "op1": Operation("op1", "J1", {"M99": 5}),
            },
        )

    # Negative duration
    with pytest.raises(ProblemValidationError, match="must be finite and positive"):
        SchedulingProblem(
            problem_id="neg_duration",
            problem_type="parallel_machine_scheduling",
            jobs=["J1"],
            machines=["M1"],
            operations={
                "op1": Operation("op1", "J1", {"M1": -2.0}),
            },
        )


def test_validator_catches_precedence_violation():
    """Independent validator must reject candidates where an operation starts before its predecessor finishes."""
    problem = SchedulingProblem(
        problem_id="validator_precedence",
        problem_type="parallel_machine_scheduling",
        jobs=["J1"],
        machines=["M1", "M2"],
        operations={
            "op1": Operation("op1", "J1", {"M1": 10}),
            "op2": Operation("op2", "J1", {"M2": 5}, predecessors=("op1",)),
        },
    )

    # Tampered candidate: op2 starts at 5, while op1 finishes at 10
    tampered_jobs = [
        ScheduledJob("J1", "M1", 0.0, 10.0, operation_id="op1"),
        ScheduledJob("J1", "M2", 5.0, 10.0, operation_id="op2"),
    ]
    candidate = SchedulingCandidate(
        scheduled_jobs=tampered_jobs,
        solver_id="fake_solver",
        reported_makespan=10.0,
    )

    report = validate_scheduling_candidate(problem, candidate)
    assert report.validation_status == "INVALID"
    assert report.is_feasible is False
    assert any("Precedence violation" in err for err in report.error_messages)


def test_anti_elevation_and_proof_integrity():
    """Verify service assigns PROVEN_OPTIMAL only for genuine optimal execution, never for feasible/injected."""
    problem = SchedulingProblem(
        problem_id="anti_elevation_test",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1", "M2"],
        operations={
            "op1": Operation("op1", "J1", {"M1": 3}),
            "op2": Operation("op2", "J1", {"M2": 3}, predecessors=("op1",)),
            "op3": Operation("op3", "J2", {"M1": 2}),
        },
    )

    res = solve_scheduling(problem, solver_id="cp_sat")
    assert res.validation_status == "VALID"
    assert res.selected_solver == "cp_sat"
    report = validate_scheduling_candidate(
        problem,
        SchedulingCandidate([ScheduledJob(**j) for j in res.solution], "cp_sat", "OPTIMAL", res.objective_value),
    )
    assert proof_status(problem, res, report) == PROVEN_OPTIMAL

    # An injected candidate cannot claim PROVEN_OPTIMAL
    fake_cand = SchedulingCandidate(
        scheduled_jobs=[
            ScheduledJob("J1", "M1", 0.0, 3.0, operation_id="op1"),
            ScheduledJob("J1", "M2", 3.0, 6.0, operation_id="op2"),
            ScheduledJob("J2", "M1", 3.0, 5.0, operation_id="op3"),
        ],
        solver_id="cp_sat",
        solver_status="OPTIMAL",
        reported_makespan=6.0,
        metadata={"is_optimal": True, "best_objective_bound": 6.0},
    )
    res_injected = solve_scheduling(problem, solver_id="cp_sat", candidate=fake_cand)
    assert res_injected.execution_proof is None
    report_injected = validate_scheduling_candidate(problem, fake_cand)
    assert proof_status(problem, res_injected, report_injected) == NO_PROOF


def test_intake_multi_operation_parsing():
    """Verify intake parses multi-operation dictionaries and routes seamlessly."""
    raw_input = {
        "problem_id": "intake_multi_op",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2"],
        "machines": ["M1", "M2"],
        "operations": [
            {"operation_id": "op1_1", "job_id": "J1", "processing_times": {"M1": 4}},
            {"operation_id": "op1_2", "job_id": "J1", "processing_times": {"M2": 3}, "predecessors": ["op1_1"]},
            {"operation_id": "op2_1", "job_id": "J2", "processing_times": {"M1": 2}},
        ],
    }

    result = intake(raw_input)
    assert result.status == "READY"
    assert result.classification == "parallel_machine_scheduling"
    canon = result.canonical_problem
    assert isinstance(canon, SchedulingProblem)
    assert canon.has_multi_operations() is True
    assert set(canon.operations.keys()) == {"op1_1", "op1_2", "op2_1"}

    # Solve via service
    res = solve_scheduling(canon)
    assert res.validation_status == "VALID"
    assert res.objective_value == 7.0


def test_export_scheduling_csv_multi_op():
    """Verify CSV export preserves multi-operation schedules without duplicate job rejection."""
    problem = SchedulingProblem(
        problem_id="csv_multi_op",
        problem_type="parallel_machine_scheduling",
        jobs=["J1"],
        machines=["M1", "M2"],
        operations={
            "op1": Operation("op1", "J1", {"M1": 5}),
            "op2": Operation("op2", "J1", {"M2": 4}, predecessors=("op1",)),
        },
    )

    candidate = solve_scheduling_cp_sat(problem)
    csv_text = export_scheduling_csv(problem, candidate, time_unit="minute")
    assert "\ufeff" in csv_text
    assert '"M1","J1"' in csv_text
    assert '"M2","J1"' in csv_text
    lines = [l for l in csv_text.strip().split("\r\n") if l]
    # Header + 2 operations
    assert len(lines) == 3


def test_regression_single_operation_remains_intact():
    """Verify that single-operation problems maintain exact existing behaviour, schema, and hashes."""
    p_single = SchedulingProblem(
        problem_id="single_op_regress",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1", "M2"],
        processing_times={"J1": {"M1": 4, "M2": 6}, "J2": {"M1": 3, "M2": 5}},
    )
    assert p_single.has_multi_operations() is False
    assert len(p_single.get_operations()) == 2

    res = solve_scheduling(p_single, solver_id="cp_sat")
    assert res.validation_status == "VALID"
    # Scheduled jobs have operation_id is None for single-op
    for j in res.solution:
        assert "operation_id" not in j


def test_api_v1_solve_multi_operation():
    """Verify HTTP API /v1/solve handles multi-operation problems end-to-end."""
    client = TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)
    payload = {
        "problem": {
            "problem_id": "api_multi_op",
            "problem_type": "parallel_machine_scheduling",
            "jobs": ["J1", "J2"],
            "machines": ["M1", "M2"],
            "operations": [
                {"operation_id": "op1_1", "job_id": "J1", "processing_times": {"M1": 3}},
                {"operation_id": "op1_2", "job_id": "J1", "processing_times": {"M2": 4}, "predecessors": ["op1_1"]},
                {"operation_id": "op2_1", "job_id": "J2", "processing_times": {"M1": 2}},
            ],
        },
        "solver": "cp_sat",
    }
    resp = client.post("/v1/solve", json=payload)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["validation_status"] == "VALID"
    assert data["selected_solver"] == "cp_sat"
    assert len(data["solution"]) == 3
    assert all("operation_id" in x for x in data["solution"])


def test_api_v1_solve_intake_multi_operation():
    """Verify HTTP API /v1/solve-intake models and solves multi-operation input."""
    client = TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)
    payload = {
        "problem": {
            "problem_id": "api_intake_multi_op",
            "problem_type": "parallel_machine_scheduling",
            "jobs": ["J1"],
            "machines": ["M1", "M2"],
            "routes": {"J1": ["step1", "step2"]},
            "operations": [
                {"operation_id": "step1", "job_id": "J1", "processing_times": {"M1": 5}},
                {"operation_id": "step2", "job_id": "J1", "processing_times": {"M2": 3}},
            ],
        },
    }
    resp = client.post("/v1/solve-intake", json=payload)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["validation_status"] == "VALID"
    assert data["objective_value"] == 8.0


def test_api_v1_solve_fail_closed_precedence_cycle():
    """Verify HTTP API /v1/solve rejects cycle inputs with 400 Bad Request."""
    client = TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)
    payload = {
        "problem": {
            "problem_id": "api_cycle",
            "problem_type": "parallel_machine_scheduling",
            "jobs": ["J1"],
            "machines": ["M1"],
            "operations": [
                {"operation_id": "A", "job_id": "J1", "processing_times": {"M1": 2}, "predecessors": ["B"]},
                {"operation_id": "B", "job_id": "J1", "processing_times": {"M1": 3}, "predecessors": ["A"]},
            ],
        },
    }
    resp = client.post("/v1/solve", json=payload)
    assert resp.status_code == 400, resp.text
    err = resp.json()["error"]
    assert err["code"] == "INVALID_PROBLEM"
    assert "Precedence cycle detected" in err["message"]


def test_historical_operations_alias_backward_compatibility():
    """Verify historical operations alias (operations: ['J1', 'J2']) maps cleanly to jobs."""
    # Case A: Only operations provided as string list (no jobs field)
    data_ops_only = {
        "problem_id": "hist_alias_only",
        "problem_type": "parallel_machine_scheduling",
        "operations": ["JobA", "JobB"],
        "machines": ["M1"],
        "processing_times": {"JobA": {"M1": 5}, "JobB": {"M1": 3}},
    }
    r = intake(data_ops_only)
    assert r.status == "READY"
    assert r.canonical_problem is not None
    assert r.canonical_problem.jobs == ["JobA", "JobB"]
    assert r.canonical_problem.operations is None
    assert r.canonical_problem.has_multi_operations() is False
    assert {"from": "operations", "to": "jobs"} in r.field_mappings

    res = solve_scheduling(r.canonical_problem)
    assert res.validation_status == "VALID"
    assert res.objective_value == 8.0
    for j in res.solution:
        assert "operation_id" not in j

    # Case B: Both jobs and operations provided with identical string list
    data_identical = {
        "problem_id": "hist_alias_identical",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["JobA", "JobB"],
        "operations": ["JobA", "JobB"],
        "machines": ["M1"],
        "processing_times": {"JobA": {"M1": 4}, "JobB": {"M1": 2}},
    }
    r2 = intake(data_identical)
    assert r2.status == "READY"
    assert r2.canonical_problem.jobs == ["JobA", "JobB"]
    assert r2.canonical_problem.operations is None
    assert {"from": "operations", "to": "jobs"} in r2.field_mappings

    # Case C: parse_scheduling_dict directly with operations as job list
    p = parse_scheduling_dict(data_ops_only)
    assert p.jobs == ["JobA", "JobB"]
    assert p.operations is None
    assert p.has_multi_operations() is False


def test_modern_multi_operation_separate_semantics():
    """Verify modern multi-operation input uses separate Operation objects and is never confused with jobs."""
    # List of operation dicts
    multi_list = {
        "problem_id": "modern_multi_list",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["Job1"],
        "machines": ["M1", "M2"],
        "operations": [
            {"operation_id": "op_first", "job_id": "Job1", "processing_times": {"M1": 3}},
            {"operation_id": "op_second", "job_id": "Job1", "processing_times": {"M2": 4}, "predecessors": ["op_first"]},
        ],
    }
    r = intake(multi_list)
    assert r.status == "READY"
    assert r.canonical_problem.has_multi_operations() is True
    assert set(r.canonical_problem.operations.keys()) == {"op_first", "op_second"}
    assert {"from": "operations", "to": "jobs"} not in r.field_mappings

    res = solve_scheduling(r.canonical_problem)
    assert res.validation_status == "VALID"
    assert res.objective_value == 7.0
    assert all("operation_id" in j for j in res.solution)

    # Dict of operation dicts
    multi_dict = {
        "problem_id": "modern_multi_dict",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["Job1"],
        "machines": ["M1"],
        "operations": {
            "op1": {"job_id": "Job1", "processing_times": {"M1": 6}},
        },
    }
    r_dict = intake(multi_dict)
    assert r_dict.status == "READY"
    assert r_dict.canonical_problem.has_multi_operations() is True


def test_fail_closed_ambiguous_and_contradictory_field_combinations():
    """Fail-closed rejection of ambiguous, contradictory, or conflicting field combinations."""
    # 1. Conflicting jobs and string operations alias
    conflict_jobs_ops = {
        "problem_id": "conflict_jobs_ops",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2"],
        "operations": ["Other1", "Other2"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 5}, "J2": {"M1": 3}},
    }
    r1 = intake(conflict_jobs_ops)
    assert r1.status == "INVALID"
    assert any("Conflicting values for jobs: operations disagrees" in reason for reason in r1.classification_reasons)
    with pytest.raises(ProblemValidationError, match="Conflicting values for jobs: operations disagrees"):
        parse_scheduling_dict(conflict_jobs_ops)

    # 2. String operations alias combined with dependencies
    ops_with_deps = {
        "problem_id": "ops_with_deps",
        "problem_type": "parallel_machine_scheduling",
        "operations": ["J1", "J2"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 5}, "J2": {"M1": 3}},
        "dependencies": [["J1", "J2"]],
    }
    r2 = intake(ops_with_deps)
    assert r2.status == "INVALID"
    with pytest.raises(ProblemValidationError, match="dependencies and routes require multi-operation definitions"):
        parse_scheduling_dict(ops_with_deps)

    # 3. String operations alias combined with routes
    ops_with_routes = {
        "problem_id": "ops_with_routes",
        "problem_type": "parallel_machine_scheduling",
        "operations": ["J1", "J2"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 5}, "J2": {"M1": 3}},
        "routes": {"J1": ["J1", "J2"]},
    }
    r3 = intake(ops_with_routes)
    assert r3.status == "INVALID"
    with pytest.raises(ProblemValidationError, match="dependencies and routes require multi-operation definitions"):
        parse_scheduling_dict(ops_with_routes)

    # 4. Single-operation problem with dependencies without operations
    single_with_deps = {
        "problem_id": "single_with_deps",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 5}},
        "dependencies": [["A", "B"]],
    }
    r4 = intake(single_with_deps)
    assert r4.status == "INVALID"
    with pytest.raises(ProblemValidationError, match="dependencies require operations to be defined"):
        parse_scheduling_dict(single_with_deps)
    with pytest.raises(ProblemValidationError, match="dependencies require multi-operation problem"):
        SchedulingProblem(
            problem_id="direct_p",
            problem_type="parallel_machine_scheduling",
            jobs=["J1"],
            machines=["M1"],
            processing_times={"J1": {"M1": 5}},
            dependencies=[("A", "B")],
        )

    # 5. Single-operation problem with routes without operations
    single_with_routes = {
        "problem_id": "single_with_routes",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 5}},
        "routes": {"J1": ["A", "B"]},
    }
    r5 = intake(single_with_routes)
    assert r5.status == "INVALID"
    with pytest.raises(ProblemValidationError, match="routes require operations to be defined"):
        parse_scheduling_dict(single_with_routes)

    # 6. Multi-operation problem with non-empty job-level processing_times
    multi_with_pt = {
        "problem_id": "multi_with_pt",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 5}},
        "operations": [
            {"operation_id": "op1", "job_id": "J1", "processing_times": {"M1": 5}},
        ],
    }
    r6 = intake(multi_with_pt)
    assert r6.status == "INVALID"
    assert any("Cannot specify both job-level processing_times and operations" in reason for reason in r6.classification_reasons)
    with pytest.raises(ProblemValidationError, match="Cannot specify both job-level processing_times and operations"):
        parse_scheduling_dict(multi_with_pt)
    with pytest.raises(ProblemValidationError, match="Cannot specify both job-level processing_times and operations"):
        SchedulingProblem(
            problem_id="direct_multi_pt",
            problem_type="parallel_machine_scheduling",
            jobs=["J1"],
            machines=["M1"],
            processing_times={"J1": {"M1": 5}},
            operations={"op1": Operation("op1", "J1", {"M1": 5})},
        )

    # 7. Multi-operation problem with job_eligibility
    multi_with_elig = {
        "problem_id": "multi_with_elig",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1"],
        "machines": ["M1"],
        "job_eligibility": {"J1": ["M1"]},
        "operations": [
            {"operation_id": "op1", "job_id": "J1", "processing_times": {"M1": 5}},
        ],
    }
    r7 = intake(multi_with_elig)
    assert r7.status == "INVALID"
    assert any("Cannot specify both job_eligibility and operations" in reason for reason in r7.classification_reasons)
    with pytest.raises(ProblemValidationError, match="Cannot specify both job_eligibility and operations"):
        parse_scheduling_dict(multi_with_elig)
    with pytest.raises(ProblemValidationError, match="Cannot specify both job_eligibility and operations"):
        SchedulingProblem(
            problem_id="direct_multi_elig",
            problem_type="parallel_machine_scheduling",
            jobs=["J1"],
            machines=["M1"],
            job_eligibility={"J1": ["M1"]},
            operations={"op1": Operation("op1", "J1", {"M1": 5})},
        )

    # 8. Modern multi-operation dict without jobs field
    multi_no_jobs = {
        "problem_id": "multi_no_jobs",
        "problem_type": "parallel_machine_scheduling",
        "machines": ["M1"],
        "operations": [
            {"operation_id": "op1", "job_id": "J1", "processing_times": {"M1": 5}},
        ],
    }
    r8 = intake(multi_no_jobs)
    assert r8.status == "NEEDS_CLARIFICATION"
    assert "jobs" in r8.missing_fields

