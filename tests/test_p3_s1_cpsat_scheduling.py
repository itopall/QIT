"""Comprehensive targeted test suite for CP-SAT parallel machine scheduling engine (P3/S1)."""

import json
import subprocess
import sys
import pytest
from dataclasses import replace
from fastapi.testclient import TestClient

from qit_solver import (
    CP_SAT_SOLVER_ID,
    CandidateAssignment,
    ScheduledJob,
    SchedulingCandidate,
    SolutionValidationError,
    SolverExecutionError,
    create_default_registry,
    parse_problem_dict,
    solve,
    solve_competition,
    solve_scheduling_cp_sat,
    solve_scheduling_exact,
    solve_scheduling_heuristic,
    validate_scheduling_candidate,
)
from qit_solver.api import app
from qit_solver.optimality import PROVEN_OPTIMAL, NO_PROOF, proof_status


def schedule_fixture(jobs=("A", "B"), machines=("M1", "M2"), durations=None, **extra):
    return {
        "problem_id": "sched-fixture",
        "problem_type": "parallel_machine_scheduling",
        "jobs": list(jobs),
        "machines": list(machines),
        "processing_times": durations or {j: {m: 2 for m in machines} for j in jobs},
        **extra,
    }


def calendar_fixture(jobs=("J1", "J2"), machines=("M1", "M2"), durations=None, calendars=None, horizon=10, **extra):
    return {
        "problem_id": "calendar-fixture",
        "problem_type": "parallel_machine_scheduling",
        "jobs": list(jobs),
        "machines": list(machines),
        "processing_times": durations or {j: {m: 2 for m in machines} for j in jobs},
        "machine_calendars": calendars or {m: {"available": [[0, horizon]]} for m in machines},
        "horizon": horizon,
        "time_unit": "minute",
        **extra,
    }


def test_cpsat_simple_known_optimum():
    """Verify that CP-SAT solves simple problems to the exact proven optimum."""
    raw = schedule_fixture(
        jobs=("A", "B", "C"),
        machines=("M1", "M2"),
        durations={
            "A": {"M1": 3, "M2": 3},
            "B": {"M1": 3, "M2": 3},
            "C": {"M1": 2, "M2": 2},
        },
    )
    prob = parse_problem_dict(raw)
    res_exact = solve_scheduling_exact(prob)
    res_cpsat = solve_scheduling_cp_sat(prob)

    assert res_cpsat.solver_id == "cp_sat"
    assert res_cpsat.solver_status == "OPTIMAL"
    assert res_cpsat.reported_makespan == res_exact.reported_makespan == 5.0

    report = validate_scheduling_candidate(prob, res_cpsat)
    assert report.validation_status == "VALID"
    assert report.recalculated_objective == 5.0
    assert report.objective_integrity_status == "MATCH"


def test_cpsat_heterogeneous_processing_times_and_eligibility():
    """Verify heterogeneous machine speeds and job eligibility restrictions."""
    raw = schedule_fixture(
        jobs=("J1", "J2", "J3"),
        machines=("M1", "M2", "M3"),
        durations={
            "J1": {"M1": 10, "M2": 2, "M3": 8},
            "J2": {"M1": 4, "M2": 8, "M3": 2},
            "J3": {"M1": 3, "M2": 3, "M3": 3},
        },
        job_eligibility={
            "J1": ["M2", "M3"],  # Ineligible on M1
            "J2": ["M1", "M3"],  # Ineligible on M2
            "J3": ["M1"],        # Only eligible on M1
        },
    )
    prob = parse_problem_dict(raw)
    cand = solve_scheduling_cp_sat(prob)
    assert cand.solver_status == "OPTIMAL"
    report = validate_scheduling_candidate(prob, cand)
    assert report.validation_status == "VALID"

    job_machine_map = {job.job_id: job.machine_id for job in cand.scheduled_jobs}
    assert job_machine_map["J3"] == "M1"
    assert job_machine_map["J1"] in ["M2", "M3"]
    assert job_machine_map["J2"] in ["M1", "M3"]
    # J3 takes 3 on M1, J1 takes 2 on M2, J2 takes 2 on M3 -> makespan should be 3
    assert cand.reported_makespan == 3.0


def test_cpsat_release_times():
    """Verify that jobs respect release times strictly."""
    raw = schedule_fixture(
        jobs=("A", "B"),
        machines=("M1",),
        durations={"A": {"M1": 2}, "B": {"M1": 2}},
        release_times={"A": 0, "B": 5},
    )
    prob = parse_problem_dict(raw)
    cand = solve_scheduling_cp_sat(prob)
    assert cand.solver_status == "OPTIMAL"
    report = validate_scheduling_candidate(prob, cand)
    assert report.validation_status == "VALID"

    job_map = {job.job_id: job for job in cand.scheduled_jobs}
    assert job_map["A"].start_time >= 0
    assert job_map["A"].completion_time == job_map["A"].start_time + 2
    assert job_map["B"].start_time >= 5
    assert job_map["B"].completion_time == job_map["B"].start_time + 2
    assert cand.reported_makespan == 7.0


def test_cpsat_calendar_available_and_maintenance():
    """Verify v2 calendar scheduling with available windows and maintenance downtime."""
    raw = calendar_fixture(
        jobs=["J1", "J2"],
        machines=["M1"],
        durations={"J1": {"M1": 3}, "J2": {"M1": 2}},
        calendars={"M1": {"available": [[0, 10]], "maintenance": [[3, 6]]}},
        horizon=10,
    )
    prob = parse_problem_dict(raw)
    cand = solve_scheduling_cp_sat(prob)
    assert cand.solver_status == "OPTIMAL"
    report = validate_scheduling_candidate(prob, cand)
    assert report.validation_status == "VALID"

    for job in cand.scheduled_jobs:
        # None of the jobs can overlap [3, 6)
        assert not (job.start_time < 6 and 3 < job.completion_time)
        assert type(job.start_time) is int
        assert type(job.completion_time) is int


def test_cpsat_horizon_boundary():
    """Verify that jobs cannot exceed horizon."""
    raw = calendar_fixture(
        jobs=["J1"],
        machines=["M1"],
        durations={"J1": {"M1": 5}},
        calendars={"M1": {"available": [[0, 5]]}},
        horizon=5,
    )
    prob = parse_problem_dict(raw)
    cand = solve_scheduling_cp_sat(prob)
    assert cand.solver_status == "OPTIMAL"
    assert cand.reported_makespan == 5
    job = cand.scheduled_jobs[0]
    assert job.start_time == 0 and job.completion_time == 5


def test_cpsat_infeasible_schedule():
    """Verify that infeasible instances raise NO_FEASIBLE_SCHEDULE."""
    # Job requires duration 6, available window is only 5
    raw = calendar_fixture(
        jobs=["J1"],
        machines=["M1"],
        durations={"J1": {"M1": 6}},
        calendars={"M1": {"available": [[0, 5]]}},
        horizon=5,
    )
    prob = parse_problem_dict(raw)
    with pytest.raises(SolverExecutionError, match="NO_FEASIBLE_SCHEDULE"):
        solve_scheduling_cp_sat(prob)


def test_cpsat_timeout_configuration():
    """Verify that time_limit is enforced and invalid configurations raise errors."""
    prob = parse_problem_dict(schedule_fixture())
    with pytest.raises(SolverExecutionError, match="Invalid CP-SAT time_limit"):
        solve_scheduling_cp_sat(prob, config={"time_limit": -1})

    with pytest.raises(SolverExecutionError, match="Invalid CP-SAT random_seed"):
        solve_scheduling_cp_sat(prob, config={"random_seed": -5})

    with pytest.raises(SolverExecutionError, match="Invalid CP-SAT num_workers"):
        solve_scheduling_cp_sat(prob, config={"num_workers": 0})


def test_cpsat_independent_validator_rejection():
    """Verify that corrupted or forged candidate assignments fail validation."""
    prob = parse_problem_dict(schedule_fixture(jobs=("A", "B"), machines=("M1",)))
    # Both jobs scheduled overlapping on M1
    forged = SchedulingCandidate(
        scheduled_jobs=[
            ScheduledJob("A", "M1", 0, 2),
            ScheduledJob("B", "M1", 1, 3),
        ],
        solver_id="cp_sat",
        solver_status="OPTIMAL",
        reported_makespan=3,
    )
    report = validate_scheduling_candidate(prob, forged)
    assert report.validation_status == "INVALID"
    assert any("Overlap" in msg for msg in report.error_messages)


def test_cpsat_adapter_routing_and_service():
    """Verify that solve(..., solver_id='cp_sat') routes correctly to CP-SAT."""
    prob = parse_problem_dict(schedule_fixture())
    res = solve(prob, solver_id="cp_sat")
    assert res.selected_solver == "cp_sat"
    assert res.validation_status == "VALID"
    assert res.objective_value == 2.0
    assert res.metadata["solver_status"] == "OPTIMAL"
    assert res.metadata["is_optimal"] is True
    assert res.metadata["best_objective_bound"] == 2.0


def test_cpsat_scheduling_proof_status():
    """Verify that CP-SAT scheduling solutions obtain PROVEN_OPTIMAL proof status."""
    prob = parse_problem_dict(schedule_fixture())
    res = solve(prob, solver_id="cp_sat")
    report = validate_scheduling_candidate(
        prob,
        SchedulingCandidate(
            [ScheduledJob(**j) for j in res.solution],
            res.selected_solver,
            res.metadata["solver_status"],
            res.objective_value,
        ),
    )
    proof = proof_status(prob, res, report)
    assert proof == PROVEN_OPTIMAL

    # Forged result loses proof
    forged_dict = res.to_dict()
    forged_dict["objective_value"] = 1.0
    forged_res = replace(res, objective_value=1.0)
    assert proof_status(prob, forged_res, report) == NO_PROOF


def test_cpsat_cli_solve():
    """Verify solving scheduling via python3 -m qit_solver solve with --solver cp_sat."""
    cmd = [
        sys.executable,
        "-m",
        "qit_solver",
        "solve",
        "examples/parallel_machine_scheduling_sample.json",
        "--solver",
        "cp_sat",
    ]
    run = subprocess.run(cmd, text=True, capture_output=True)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout)
    assert out["validation_status"] == "VALID"
    assert out["selected_solver"] == "cp_sat"
    assert out["objective_name"] == "makespan"
    assert len(out["solution"]) == 4


def test_cpsat_api_solve():
    """Verify HTTP API /v1/solve with scheduling problem and solver='cp_sat'."""
    client = TestClient(app, base_url="http://127.0.0.1")
    raw = schedule_fixture()
    payload = {
        "problem": raw,
        "solver": "cp_sat",
        "include_evidence": True,
    }
    response = client.post("/v1/solve", json=payload, headers={"host": "127.0.0.1"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["validation_status"] == "VALID"
    assert data["selected_solver"] == "cp_sat"
    assert data["objective_name"] == "makespan"
    assert data["evidence"]["proof_status"] == "PROVEN_OPTIMAL"
    assert data["evidence"]["evidence_class"] == "VALIDATED_PROVEN_OPTIMAL"


def test_regression_existing_solvers_and_allocation():
    """Verify that exact_reference, classical_heuristic, and resource allocation are unaffected."""
    sched_prob = parse_problem_dict(schedule_fixture())
    res_exact = solve(sched_prob, solver_id="exact_reference")
    assert res_exact.selected_solver == "exact_reference"
    assert res_exact.validation_status == "VALID"

    res_heur = solve(sched_prob, solver_id="classical_heuristic")
    assert res_heur.selected_solver == "classical_heuristic"
    assert res_heur.validation_status == "VALID"

    # Default auto should still pick exact_reference for small instances
    res_auto = solve(sched_prob, solver_id="auto")
    assert res_auto.selected_solver == "exact_reference"

    # Constrained resource allocation CP-SAT regression
    alloc_prob = parse_problem_dict({
        "problem_id": "alloc-regress",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T1", "T2"],
        "resources": ["R1", "R2"],
        "capacities": {"R1": 1, "R2": 1},
        "drop_enabled": False,
        "cost_matrix": {"T1": {"R1": 1.0, "R2": 5.0}, "T2": {"R1": 5.0, "R2": 2.0}},
    })
    res_alloc = solve(alloc_prob, solver_id="cp_sat")
    assert res_alloc.solver_id == "cp_sat"
    assert res_alloc.validation_status == "VALID"
    assert res_alloc.recalculated_objective == 3.0
