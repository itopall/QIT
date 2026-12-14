"""Comprehensive targeted test suite for CP-SAT parallel machine scheduling engine (P3/S1)."""

import json
import random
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
from qit_solver.adapter import CPSATSolverAdapter, ClassicalHeuristicAdapter
from qit_solver.api import app
from qit_solver.optimality import (
    INJECTED_CANDIDATE,
    NO_PROOF,
    PROVEN_OPTIMAL,
    SOLVER_EXECUTION,
    _mint_exact_execution_proof,
    proof_status,
)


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


def large_scale_fixture(seed: int = 501, num_jobs: int = 50, num_machines: int = 5):
    """Generate a reproducible multi-machine scheduling instance where proving optimality takes >0.1s."""
    rng = random.Random(seed)
    jobs = [f"J{i}" for i in range(num_jobs)]
    machines = [f"M{m}" for m in range(1, num_machines + 1)]
    durations = {j: {m: rng.randint(5, 20) for m in machines} for j in jobs}
    return {
        "problem_id": f"sched-{num_jobs}-{num_machines}-s{seed}",
        "problem_type": "parallel_machine_scheduling",
        "jobs": jobs,
        "machines": machines,
        "processing_times": durations,
    }


def test_cpsat_real_feasible_status_and_no_optimality_proof():
    """Verify genuine CP-SAT FEASIBLE state: valid schedule found within time_limit but optimality not proven.

    Ensures that FEASIBLE candidate:
    - Reports solver_status='FEASIBLE', is_optimal=False, positive optimality gap,
    - Successfully passes independent validation (VALID),
    - Retains solver_status='FEASIBLE' through service execution,
    - Yields execution_proof=None and proof_status='NONE',
    - In HTTP API, reports evidence_class='VALIDATED_FEASIBLE_CP_SAT' and proof_status='NONE' (never PROVEN_OPTIMAL).
    """
    raw = large_scale_fixture(seed=501, num_jobs=50, num_machines=5)
    prob = parse_problem_dict(raw)

    # 1. Direct CP-SAT solver execution with bounded time limit
    cand = solve_scheduling_cp_sat(prob, config={"time_limit": 0.1, "random_seed": 501})
    assert cand.solver_id == "cp_sat"
    assert cand.solver_status == "FEASIBLE"
    assert cand.metadata["is_optimal"] is False
    assert cand.metadata["proven_optimality_status"] == "FEASIBLE"
    assert cand.metadata["best_objective_bound"] is not None
    assert cand.metadata["best_objective_bound"] <= cand.reported_makespan
    assert cand.metadata["optimality_gap"] is not None and cand.metadata["optimality_gap"] >= 0

    # 2. Independent validation confirms physical correctness
    report = validate_scheduling_candidate(prob, cand)
    assert report.validation_status == "VALID"
    assert report.recalculated_objective == cand.reported_makespan
    assert report.objective_integrity_status == "MATCH"

    # 3. Service orchestration solve() preserves FEASIBLE provenance and mints NO proof
    res = solve(prob, solver_id="cp_sat", cp_sat_config={"time_limit": 0.1, "random_seed": 501})
    assert res.selected_solver == "cp_sat"
    assert res.validation_status == "VALID"
    assert res.metadata["solver_status"] == "FEASIBLE"
    assert res.metadata["is_optimal"] is False
    assert res.execution_proof is None

    # 4. Independent proof status strictly returns NO_PROOF ('NONE')
    assert proof_status(prob, res, report) == NO_PROOF

    # 5. HTTP API execution returns HTTP 200 with VALIDATED_FEASIBLE_CP_SAT and NO_PROOF
    client = TestClient(app, base_url="http://127.0.0.1")
    payload = {
        "problem": raw,
        "solver": "cp_sat",
        "cp_sat": {"time_limit": 0.1, "random_seed": 501},
        "include_evidence": True,
    }
    response = client.post("/v1/solve", json=payload, headers={"host": "127.0.0.1"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["validation_status"] == "VALID"
    assert data["selected_solver"] == "cp_sat"
    assert data["metadata"]["solver_status"] == "FEASIBLE"
    assert data["metadata"]["is_optimal"] is False
    assert data["evidence"]["proof_status"] == NO_PROOF
    assert data["evidence"]["evidence_class"] == "VALIDATED_FEASIBLE_CP_SAT"


def test_cpsat_real_unknown_timeout_status():
    """Verify genuine CP-SAT UNKNOWN state: time_limit expires before finding any feasible schedule.

    With the dispatching warm start switched off (#430: with it on, the warm-start plan is returned
    instead; see test_cpsat_unknown_returns_the_warm_start_plan), the UNKNOWN state:
    - Raises SolverExecutionError matching TIMEOUT_UNKNOWN on direct solver call,
    - Raises SolverExecutionError matching TIMEOUT_UNKNOWN through solve(),
    """
    raw = large_scale_fixture(seed=501, num_jobs=50, num_machines=5)
    prob = parse_problem_dict(raw)

    # 1. Direct solver call raises TIMEOUT_UNKNOWN
    with pytest.raises(SolverExecutionError, match="TIMEOUT_UNKNOWN"):
        solve_scheduling_cp_sat(prob, config={"time_limit": 0.0001, "random_seed": 501, "warm_start": False})

    # 2. Service solve() propagates TIMEOUT_UNKNOWN
    with pytest.raises(SolverExecutionError, match="TIMEOUT_UNKNOWN"):
        solve(prob, solver_id="cp_sat", cp_sat_config={"time_limit": 0.0001, "random_seed": 501, "warm_start": False})



def test_cpsat_proof_anti_elevation_and_tampering_safeguards():
    """Verify that optimality proofs cannot be falsely minted, elevated, or transplanted for CP-SAT."""
    raw = large_scale_fixture(seed=501, num_jobs=50, num_machines=5)
    prob = parse_problem_dict(raw)

    # Solve to obtain a genuine FEASIBLE result
    cand_feas = solve_scheduling_cp_sat(prob, config={"time_limit": 0.1, "random_seed": 501})
    res_feas = solve(prob, solver_id="cp_sat", cp_sat_config={"time_limit": 0.1, "random_seed": 501})
    report_feas = validate_scheduling_candidate(prob, cand_feas)
    assert report_feas.validation_status == "VALID"

    # Safeguard 1: _mint_exact_execution_proof returns None for solver_status='FEASIBLE'
    assert _mint_exact_execution_proof(
        prob, CPSATSolverAdapter(), [j.to_dict() for j in cand_feas.scheduled_jobs], solver_status="FEASIBLE"
    ) is None

    # Safeguard 2: _mint_exact_execution_proof returns None for unauthorized adapter types
    assert _mint_exact_execution_proof(
        prob, ClassicalHeuristicAdapter(), [j.to_dict() for j in cand_feas.scheduled_jobs], solver_status="OPTIMAL"
    ) is None
    assert _mint_exact_execution_proof(
        prob, object(), [j.to_dict() for j in cand_feas.scheduled_jobs], solver_status="OPTIMAL"
    ) is None

    # Safeguard 3: Tampering solver_status to OPTIMAL when is_optimal is False fails proof
    tampered_meta = dict(res_feas.metadata)
    tampered_meta["solver_status"] = "OPTIMAL"
    tampered_meta["is_optimal"] = False
    tampered_res = replace(res_feas, metadata=tampered_meta)
    assert proof_status(prob, tampered_res, report_feas) == NO_PROOF

    # Safeguard 4: Tampering is_optimal to True when solver_status is FEASIBLE fails proof
    tampered_meta2 = dict(res_feas.metadata)
    tampered_meta2["solver_status"] = "FEASIBLE"
    tampered_meta2["is_optimal"] = True
    tampered_res2 = replace(res_feas, metadata=tampered_meta2)
    assert proof_status(prob, tampered_res2, report_feas) == NO_PROOF

    # Safeguard 5: Fabricated zero optimality gap without genuine execution_proof fails proof
    tampered_meta3 = dict(res_feas.metadata)
    tampered_meta3["solver_status"] = "OPTIMAL"
    tampered_meta3["is_optimal"] = True
    tampered_meta3["best_objective_bound"] = res_feas.objective_value
    tampered_res3 = replace(res_feas, metadata=tampered_meta3, execution_proof=None)
    assert proof_status(prob, tampered_res3, report_feas) == NO_PROOF

    # Safeguard 6: External candidate injected into service execution never receives proof
    forged_cand = SchedulingCandidate(
        scheduled_jobs=cand_feas.scheduled_jobs,
        solver_id="cp_sat",
        solver_status="OPTIMAL",
        reported_makespan=cand_feas.reported_makespan,
        metadata={"is_optimal": True, "best_objective_bound": cand_feas.reported_makespan},
    )
    injected_res = solve(prob, solver_id="cp_sat", candidate=forged_cand)
    assert injected_res.metadata["candidate_source"] == INJECTED_CANDIDATE
    assert injected_res.execution_proof is None
    assert proof_status(prob, injected_res, report_feas) == NO_PROOF

    # Safeguard 7: Proof transplantation onto another problem or solution is rejected
    opt_prob = parse_problem_dict(schedule_fixture())
    opt_res = solve(opt_prob, solver_id="cp_sat")
    assert opt_res.execution_proof is not None
    # Transplant proof from opt_res onto FEASIBLE res
    transplanted_res = replace(res_feas, metadata=tampered_meta3, execution_proof=opt_res.execution_proof)
    assert proof_status(prob, transplanted_res, report_feas) == NO_PROOF

    # Safeguard 8: Non-zero gap with claimed OPTIMAL fails proof
    gap_meta = dict(opt_res.metadata)
    gap_meta["best_objective_bound"] = opt_res.objective_value - 1.0  # Gap of 1.0
    gap_res = replace(opt_res, metadata=gap_meta)
    opt_report = validate_scheduling_candidate(
        opt_prob,
        SchedulingCandidate([ScheduledJob(**j) for j in opt_res.solution], "cp_sat", "OPTIMAL", opt_res.objective_value),
    )
    assert proof_status(opt_prob, gap_res, opt_report) == NO_PROOF


def test_cpsat_unknown_returns_the_warm_start_plan():
    """#430 fallback: when CP-SAT finds no solution in time, the validated warm-start plan is returned."""
    raw = large_scale_fixture(seed=501, num_jobs=50, num_machines=5)
    prob = parse_problem_dict(raw)
    candidate = solve_scheduling_cp_sat(prob, config={"time_limit": 0.0001, "random_seed": 501})
    meta = candidate.metadata
    assert meta["solution_source"] == "WARM_START_PLAN"
    assert meta["warm_start_fallback_reason"] == "CP_SAT_NO_SOLUTION_IN_TIME_LIMIT"
    assert meta["is_optimal"] is False and meta["best_objective_bound"] is None
    assert candidate.reported_objective == meta["warm_start"]["objective_value"]

    # The HTTP API has no warm_start switch: a timeout there now returns the plan, not 504.
    client = TestClient(app, base_url="http://127.0.0.1")
    payload = {"problem": raw, "solver": "cp_sat", "include_evidence": True,
               "cp_sat": {"time_limit": 0.0001, "random_seed": 501}}
    response = client.post("/v1/solve", json=payload, headers={"host": "127.0.0.1"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["metadata"]["solution_source"] == "WARM_START_PLAN"
    # The evidence names the plan's origin and never claims a CP-SAT search result, bound or optimality.
    ev = data["evidence"]
    assert ev["solution_source"] == "WARM_START_PLAN"
    assert ev["warm_start_fallback_reason"] == "CP_SAT_NO_SOLUTION_IN_TIME_LIMIT"
    assert ev["evidence_class"] == "VALIDATED_FEASIBLE_HEURISTIC"
    assert ev["proof_status"] != "PROVEN_OPTIMAL"
    assert ev["best_objective_bound"] is None and ev["optimality_gap"] is None
    assert "warm-start plan" in ev["limitations"] and "validated by CP-SAT" not in ev["limitations"]


def test_cpsat_search_evidence_reports_its_source():
    """A plan CP-SAT itself returned keeps its CP-SAT evidence class and says so."""
    client = TestClient(app, base_url="http://127.0.0.1")
    raw = large_scale_fixture(seed=502, num_jobs=8, num_machines=2)
    payload = {"problem": raw, "solver": "cp_sat", "include_evidence": True,
               "cp_sat": {"time_limit": 5.0, "random_seed": 502}}
    response = client.post("/v1/solve", json=payload, headers={"host": "127.0.0.1"})
    assert response.status_code == 200, response.text
    ev = response.json()["evidence"]
    assert ev["solution_source"] == "CP_SAT_SEARCH"
    assert ev["warm_start_fallback_reason"] is None
    assert ev["evidence_class"] in ("VALIDATED_PROVEN_OPTIMAL", "VALIDATED_FEASIBLE_CP_SAT")


def test_evidence_class_labels_a_warm_start_fallback_as_heuristic():
    from qit_solver.evidence_classification import evidence_class
    ok = {"status": "SUCCESS", "proof_status": "NO_PROOF"}
    assert evidence_class("cp_sat", ok) == "VALIDATED_FEASIBLE_CP_SAT"
    assert evidence_class("cp_sat", ok | {"solution_source": "CP_SAT_SEARCH"}) == "VALIDATED_FEASIBLE_CP_SAT"
    assert evidence_class("cp_sat", ok | {"solution_source": "WARM_START_PLAN"}) == "VALIDATED_FEASIBLE_HEURISTIC"
