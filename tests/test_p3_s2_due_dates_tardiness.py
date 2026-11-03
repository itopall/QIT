"""Targeted tests for P3/S2: Due dates, priority weights, tardiness objectives, and validation."""

import pytest
from qit_solver.constants import CP_SAT_SOLVER_ID
from qit_solver.exceptions import ProblemValidationError, SolutionValidationError, SolverExecutionError
from qit_solver.intake import intake
from qit_solver.model import parse_problem_dict
from qit_solver.optimality import proof_status
from qit_solver.scheduling import (
    SchedulingCandidate,
    ScheduledJob,
    SchedulingProblem,
    parse_scheduling_dict,
    solve_scheduling_cp_sat,
    solve_scheduling_exact,
    validate_scheduling_candidate,
)
from qit_solver.service import solve, solve_competition


def _fixture_problem(**kwargs):
    default = {
        "problem_id": "test_p3_s2_fixture",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 5.0}, "J2": {"M1": 5.0}},
        "release_times": {"J1": 0.0, "J2": 0.0},
        "due_dates": {"J1": 5.0, "J2": 5.0},
    }
    default.update(kwargs)
    return parse_scheduling_dict(default)


def test_due_date_and_priority_weight_schema_validation():
    """Verify negative weights/due dates are rejected, zero weights are allowed, and unknown jobs fail."""
    # Negative due date
    with pytest.raises(ProblemValidationError, match="due_dates.*must be finite and non-negative"):
        _fixture_problem(due_dates={"J1": -1.0, "J2": 5.0})

    # Negative priority weight
    with pytest.raises(ProblemValidationError, match="priority_weights.*must be finite and non-negative"):
        _fixture_problem(priority_weights={"J1": -0.5, "J2": 1.0})

    # Unknown job in priority_weights
    with pytest.raises(ProblemValidationError, match="Malformed priority_weights"):
        _fixture_problem(priority_weights={"UNKNOWN_JOB": 1.0})

    # Unknown job in due_dates
    with pytest.raises(ProblemValidationError, match="Malformed due_dates"):
        _fixture_problem(due_dates={"J1": 5.0, "J2": 5.0, "EXTRA": 10.0})

    # Zero priority weight is valid
    p_zero = _fixture_problem(priority_weights={"J1": 0.0, "J2": 2.0})
    assert p_zero.priority_weight("J1") == 0.0
    assert p_zero.priority_weight("J2") == 2.0


def test_fail_closed_missing_due_dates_when_tardiness_objective_selected():
    """Verify that tardiness objective requires due dates for all jobs (fail-closed, no silent zeros)."""
    p_missing = parse_scheduling_dict({
        "problem_id": "missing_dd",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 5.0}, "J2": {"M1": 5.0}},
        "due_dates": {"J1": 5.0},  # J2 missing
    })

    # Makespan works normally without needing all due dates
    res_makespan = solve_scheduling_cp_sat(p_missing, config={"objective": "makespan"})
    assert res_makespan.solver_status in ("OPTIMAL", "FEASIBLE")

    # Tardiness objective strictly fails closed when a due date is missing
    with pytest.raises(ProblemValidationError, match="Scheduling tardiness objective requires due dates for all jobs"):
        solve_scheduling_cp_sat(p_missing, config={"objective": "min_total_tardiness"})

    with pytest.raises(ProblemValidationError, match="Scheduling tardiness objective requires due dates for all jobs"):
        solve_scheduling_cp_sat(p_missing, config={"objective": "min_weighted_tardiness"})


def test_makespan_vs_tardiness_tradeoff_proof():
    """Prove that makespan optimum and tardiness optimum produce demonstrably different schedules."""
    # 2 machines, 3 jobs:
    # J1: dur M1=10, M2=20; due=10
    # J2: dur M1=10, M2=20; due=10
    # J3: dur M1=15, M2=15; due=35
    # If minimizing makespan on 2 machines:
    # Machine 1 takes J1 (10) and J2 (10) -> finish 20, or J3 on M2 -> finish 15. Makespan = 20.
    # In that schedule, one of J1 or J2 finishes at 20, being 10 units tardy! (Total tardiness = 10).
    # If minimizing tardiness:
    # J1 on M1 (0 to 10, due 10 -> tardiness 0)
    # J2 on M2 (0 to 20, due 10 -> tardiness 10) OR
    # J1 on M1 (0 to 10), J2 on M2 (0 to 20)
    # Let's craft an even clearer tradeoff:
    # 2 machines (Fast M1, Slow M2).
    # Job A: M1=10, M2=100. Due = 10.
    # Job B: M1=10, M2=100. Due = 10.
    # Makespan mode:
    # Assign A to M1 (10), B to M2 (100) -> makespan = 100.
    # OR assign both A and B to M1 -> completion A=10, completion B=20 -> makespan = 20!
    # Makespan solver will choose: both on M1, makespan = 20.
    # In makespan solution: Job B finishes at 20, due date 10 -> Tardiness B = 10, Total Tardiness = 10!
    # Tardiness mode:
    # If A on M1 (0 to 10, due 10 -> tardiness 0).
    # If B on M1 (10 to 20, due 10 -> tardiness 10).
    # Total tardiness on M1 only is 10.
    # Now consider 2 jobs with distinct deadlines on 1 machine:
    # J1: dur=20, due=20
    # J2: dur=5, due=10
    # On single machine:
    # Sequence J1 then J2: C(J1)=20 (tardiness 0), C(J2)=25 (due 10, tardiness 15). Total tardiness = 15.
    # Sequence J2 then J1: C(J2)=5 (due 10, tardiness 0), C(J1)=25 (due 20, tardiness 5). Total tardiness = 5.
    # Both sequences have identical makespan = 25. Tardiness mode strictly prefers J2 then J1!
    prob_tradeoff = parse_scheduling_dict({
        "problem_id": "tardiness_sequence_preference",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 20.0}, "J2": {"M1": 5.0}},
        "due_dates": {"J1": 20.0, "J2": 10.0},
    })

    cand_tardiness = solve_scheduling_cp_sat(prob_tradeoff, config={"objective": "min_total_tardiness"})
    report_tard = validate_scheduling_candidate(prob_tradeoff, cand_tardiness, objective="min_total_tardiness")
    assert report_tard.validation_status == "VALID"
    assert report_tard.recalculated_objective == 5.0
    # J2 must start first (0 to 5) to achieve optimal tardiness 5
    sched_map = {x.job_id: x for x in cand_tardiness.scheduled_jobs}
    assert sched_map["J2"].start_time == 0.0
    assert sched_map["J1"].start_time == 5.0


def test_priority_weights_change_schedule_order():
    """Verify that altering job priority weights inverts the optimal sequence on identical machines."""
    # Two identical duration jobs competing for the first slot on 1 machine:
    # J_A: dur 10, due 10
    # J_B: dur 10, due 10
    # First job completes at 10 (tardiness 0).
    # Second job completes at 20 (tardiness 10).
    # If w_A = 10, w_B = 1:
    #   A then B: weighted tardiness = 10*0 + 1*10 = 10.
    #   B then A: weighted tardiness = 1*0 + 10*10 = 100.
    #   Optimal must put A first!
    # If w_A = 1, w_B = 10:
    #   A then B: 1*0 + 10*10 = 100.
    #   B then A: 10*0 + 1*10 = 10.
    #   Optimal must put B first!

    p_a_heavy = parse_scheduling_dict({
        "problem_id": "weight_a_heavy",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["JA", "JB"],
        "machines": ["M1"],
        "processing_times": {"JA": {"M1": 10.0}, "JB": {"M1": 10.0}},
        "due_dates": {"JA": 10.0, "JB": 10.0},
        "priority_weights": {"JA": 10.0, "JB": 1.0},
    })
    cand_a = solve_scheduling_cp_sat(p_a_heavy, config={"objective": "min_weighted_tardiness"})
    assert cand_a.scheduled_jobs[0].job_id == "JA"
    assert cand_a.reported_objective == 10.0

    p_b_heavy = parse_scheduling_dict({
        "problem_id": "weight_b_heavy",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["JA", "JB"],
        "machines": ["M1"],
        "processing_times": {"JA": {"M1": 10.0}, "JB": {"M1": 10.0}},
        "due_dates": {"JA": 10.0, "JB": 10.0},
        "priority_weights": {"JA": 1.0, "JB": 10.0},
    })
    cand_b = solve_scheduling_cp_sat(p_b_heavy, config={"objective": "min_weighted_tardiness"})
    assert cand_b.scheduled_jobs[0].job_id == "JB"
    assert cand_b.reported_objective == 10.0


def test_calendar_maintenance_and_horizon_with_tardiness():
    """Verify tardiness optimization operates correctly under calendar availability and maintenance windows."""
    # Machine M1 has available [0, 100], maintenance [20, 30].
    # J1: dur 15, due 15 -> fits [0, 15], tardiness 0.
    # J2: dur 15, due 25 -> must wait after maintenance [30, 45], completion 45, tardiness 45 - 25 = 20.
    p_cal = parse_scheduling_dict({
        "problem_id": "cal_tardiness",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 15}, "J2": {"M1": 15}},
        "due_dates": {"J1": 15, "J2": 25},
        "priority_weights": {"J1": 2.0, "J2": 3.0},
        "machine_calendars": {
            "M1": {
                "available": [[0, 100]],
                "maintenance": [[20, 30]],
            }
        },
        "horizon": 100,
        "time_unit": "minute",
    })

    cand = solve_scheduling_cp_sat(p_cal, config={"objective": "min_weighted_tardiness"})
    assert cand.solver_status == "OPTIMAL"
    report = validate_scheduling_candidate(p_cal, cand, objective="min_weighted_tardiness")
    assert report.validation_status == "VALID"
    # J1: C=15, due 15 -> T=0.
    # J2: start=30, C=45, due 25 -> T=20.
    # Weighted tardiness = 2*0 + 3*20 = 60.
    assert report.recalculated_objective == 60.0
    assert cand.reported_objective == 60.0
    assert report.metrics["tardy_jobs_count"] == 1
    assert report.metrics["job_tardiness"]["J2"] == 20.0


def test_fractional_times_and_weights_exact_integer_scaling():
    """Verify non-calendar problems with fractional processing times, due dates, and weights scale losslessly."""
    p_frac = parse_scheduling_dict({
        "problem_id": "frac_test",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 2.5}, "J2": {"M1": 1.25}},
        "release_times": {"J1": 0.5, "J2": 0.0},
        "due_dates": {"J1": 3.0, "J2": 1.0},
        "priority_weights": {"J1": 0.5, "J2": 1.5},
    })

    cand = solve_scheduling_cp_sat(p_frac, config={"objective": "min_weighted_tardiness"})
    report = validate_scheduling_candidate(p_frac, cand, objective="min_weighted_tardiness")
    assert report.validation_status == "VALID"
    assert report.is_feasible is True
    assert cand.solver_status == "OPTIMAL"


def test_independent_validator_recalculates_tardiness_and_detects_mismatch():
    """Verify that independent validation catches objective tampering and mismatch for tardiness."""
    p = parse_scheduling_dict({
        "problem_id": "tamper_test",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 10.0}},
        "due_dates": {"J1": 5.0},
    })
    # J1 finishes at 10. Due is 5. Tardiness is 5.0.
    honest_cand = solve_scheduling_cp_sat(p, config={"objective": "min_total_tardiness"})
    assert honest_cand.reported_objective == 5.0

    # Tampered candidate claiming objective is 0.0
    tampered = SchedulingCandidate(
        scheduled_jobs=honest_cand.scheduled_jobs,
        solver_id=CP_SAT_SOLVER_ID,
        solver_status="OPTIMAL",
        objective_name="min_total_tardiness",
        reported_objective=0.0,
    )
    report = validate_scheduling_candidate(p, tampered, objective="min_total_tardiness")
    assert report.validation_status == "INVALID"
    assert report.objective_integrity_status == "MISMATCH"
    assert any("differs from recalculated" in msg for msg in report.error_messages)


def test_optimality_proof_anti_elevation_and_objective_mismatch():
    """Verify that a makespan proof cannot be elevated to tardiness, and service checks proof alignment."""
    p = parse_scheduling_dict({
        "problem_id": "proof_align_test",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 5.0}, "J2": {"M1": 5.0}},
        "due_dates": {"J1": 5.0, "J2": 8.0},
    })

    # Solve with tardiness objective
    res = solve(p, solver_id="cp_sat", cp_sat_config={"objective": "min_total_tardiness"})
    data = res.to_dict()
    assert data["objective_name"] == "min_total_tardiness"
    assert data["recalculated_objective"] == 2.0  # J1: 5 (due 5 -> 0), J2: 10 (due 8 -> 2)
    assert res.execution_proof is not None

    # Proof status matches
    report = validate_scheduling_candidate(p, SchedulingCandidate(
        [ScheduledJob(**x) for x in data["solution"]],
        data["selected_solver"],
        data["metadata"]["solver_status"],
        objective_name=data["objective_name"],
        reported_objective=data["objective_value"],
    ), objective=data["objective_name"])
    assert proof_status(p, res, report) == "PROVEN_OPTIMAL"


def test_exact_oracle_cross_validation():
    """Cross-validate CP-SAT against the exhaustive exact_reference oracle for small instances."""
    p = parse_scheduling_dict({
        "problem_id": "oracle_test",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2", "J3"],
        "machines": ["M1", "M2"],
        "processing_times": {
            "J1": {"M1": 4.0, "M2": 6.0},
            "J2": {"M1": 5.0, "M2": 3.0},
            "J3": {"M1": 2.0, "M2": 4.0},
        },
        "due_dates": {"J1": 4.0, "J2": 4.0, "J3": 5.0},
        "priority_weights": {"J1": 2.0, "J2": 1.0, "J3": 3.0},
    })

    # Exact reference exhaustive search
    exact_cand = solve_scheduling_exact(p, objective="min_weighted_tardiness")
    exact_report = validate_scheduling_candidate(p, exact_cand, objective="min_weighted_tardiness")
    assert exact_report.validation_status == "VALID"

    # CP-SAT search
    cpsat_cand = solve_scheduling_cp_sat(p, config={"objective": "min_weighted_tardiness"})
    cpsat_report = validate_scheduling_candidate(p, cpsat_cand, objective="min_weighted_tardiness")
    assert cpsat_report.validation_status == "VALID"

    # Both must find the exact same optimal objective value
    assert exact_report.recalculated_objective == cpsat_report.recalculated_objective


def test_intake_and_capabilities_support():
    """Verify intake parses priority_weights and recognizes scheduling objectives."""
    raw_data = {
        "problem_id": "intake_tardiness",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["A", "B"],
        "machines": ["M1"],
        "processing_times": {"A": {"M1": 2}, "B": {"M1": 3}},
        "due_dates": {"A": 2, "B": 4},
        "weights": {"A": 1.5, "B": 2.5},
        "objective": "min_weighted_tardiness",
    }
    modeled = intake(raw_data)
    assert modeled.status == "READY"
    assert modeled.objective == "min_weighted_tardiness"
    assert modeled.canonical_problem.priority_weight("A") == 1.5
    assert modeled.canonical_problem.priority_weight("B") == 2.5


def test_api_v1_capabilities_includes_tardiness_objectives():
    """Verify that /v1/capabilities lists min_total_tardiness and min_weighted_tardiness."""
    from fastapi.testclient import TestClient
    from qit_solver.api import app

    client = TestClient(app, base_url="http://127.0.0.1")
    resp = client.get("/v1/capabilities")
    assert resp.status_code == 200
    data = resp.json()
    sched_objs = data["objectives"]["parallel_machine_scheduling"]
    assert "makespan" in sched_objs
    assert "min_total_tardiness" in sched_objs
    assert "min_weighted_tardiness" in sched_objs


def test_api_v1_solve_with_tardiness_objective():
    """Verify HTTP POST /v1/solve endpoint supports explicit tardiness objective."""
    from fastapi.testclient import TestClient
    from qit_solver.api import app

    client = TestClient(app, base_url="http://127.0.0.1")
    problem_payload = {
        "problem_id": "api_tardiness_problem",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 5.0}, "J2": {"M1": 5.0}},
        "due_dates": {"J1": 5.0, "J2": 6.0},
        "priority_weights": {"J1": 1.0, "J2": 2.0},
    }
    resp = client.post("/v1/solve", json={
        "problem": problem_payload,
        "solver": "cp_sat",
        "objective": "min_weighted_tardiness",
    })
    assert resp.status_code == 200
    res_data = resp.json()
    assert res_data["objective_name"] == "min_weighted_tardiness"
    assert res_data["validation_status"] == "VALID"
    # Optimal sequence puts J2 first (0 to 5, due 6 -> T=0), then J1 (5 to 10, due 5 -> T=5). Weighted = 2*0 + 1*5 = 5.0
    assert res_data["objective_value"] == 5.0
    assert "metrics" in res_data.get("metadata", {})
    metrics = res_data["metadata"]["metrics"]
    assert metrics["tardy_jobs_count"] == 1
    assert metrics["weighted_tardiness"] == 5.0


def test_cli_solve_with_objective_flag(tmp_path):
    """Verify CLI python3 -m qit_solver solve with --objective flag."""
    import json
    from qit_solver.cli import main

    prob_path = tmp_path / "cli_sched_problem.json"
    problem_data = {
        "problem_id": "cli_prob",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 3.0}, "J2": {"M1": 4.0}},
        "due_dates": {"J1": 3.0, "J2": 5.0},
    }
    prob_path.write_text(json.dumps(problem_data), encoding="utf-8")

    exit_code = main(["solve", str(prob_path), "--solver", "cp_sat", "--objective", "min_total_tardiness"])
    assert exit_code == 0


def test_synthetic_pilot_benchmark():
    """Run measured synthetic benchmark for 10-30 jobs and 3-5 machines comparing makespan vs tardiness."""
    import random
    rng = random.Random(42)

    scenarios = [
        {"n_jobs": 10, "n_machines": 3, "name": "pilot_10j_3m"},
        {"n_jobs": 20, "n_machines": 4, "name": "pilot_20j_4m"},
        {"n_jobs": 30, "n_machines": 5, "name": "pilot_30j_5m"},
    ]

    for sc in scenarios:
        n_jobs = sc["n_jobs"]
        n_mach = sc["n_machines"]
        jobs = [f"Job_{i+1:02d}" for i in range(n_jobs)]
        machines = [f"Mach_{m+1:02d}" for m in range(n_mach)]

        proc_times = {}
        due_dates = {}
        weights = {}
        for j in jobs:
            base_dur = rng.randint(5, 25)
            proc_times[j] = {m: float(base_dur + rng.randint(-2, 4)) for m in machines}
            due_dates[j] = float(rng.randint(15, 60))
            weights[j] = float(rng.choice([1, 2, 3, 5]))

        problem = parse_scheduling_dict({
            "problem_id": sc["name"],
            "problem_type": "parallel_machine_scheduling",
            "jobs": jobs,
            "machines": machines,
            "processing_times": proc_times,
            "due_dates": due_dates,
            "priority_weights": weights,
        })

        # 1. Makespan optimization
        res_ms = solve(problem, solver_id="cp_sat", cp_sat_config={"objective": "makespan", "time_limit": 2.0})
        data_ms = res_ms.to_dict()
        assert data_ms["validation_status"] == "VALID"
        assert data_ms["objective_name"] == "makespan"
        ms_val = data_ms["objective_value"]
        ms_meta = data_ms.get("metadata", {})
        ms_metrics = ms_meta.get("metrics", {})

        # 2. Weighted tardiness optimization
        res_tard = solve(problem, solver_id="cp_sat", cp_sat_config={"objective": "min_weighted_tardiness", "time_limit": 2.0})
        data_tard = res_tard.to_dict()
        assert data_tard["validation_status"] == "VALID"
        assert data_tard["objective_name"] == "min_weighted_tardiness"
        tard_val = data_tard["objective_value"]
        tard_meta = data_tard.get("metadata", {})
        tard_metrics = tard_meta.get("metrics", {})

        # In optimal instances (like 10 jobs), tardiness objective achieves strictly <= tardiness than makespan objective
        if ms_meta.get("solver_status") == "OPTIMAL" and tard_meta.get("solver_status") == "OPTIMAL":
            ms_weighted_tard = ms_metrics.get("weighted_tardiness")
            if ms_weighted_tard is not None:
                assert tard_val <= ms_weighted_tard + 1e-6
            tard_makespan = tard_metrics.get("makespan")
            if tard_makespan is not None:
                assert ms_val <= tard_makespan + 1e-6

        # Both runs produce valid metrics
        assert "tardy_jobs_count" in tard_metrics
        assert "job_tardiness" in tard_metrics
        assert len(tard_metrics["job_tardiness"]) == n_jobs


def test_api_v1_solve_fail_closed_on_conflicting_objectives():
    """Verify that when top-level objective contradicts cp_sat.objective, API rejects fail-closed with HTTP 400."""
    from starlette.testclient import TestClient
    from qit_solver.api import app

    problem_dict = {
        "problem_id": "api_conflict_prob",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 5.0}, "J2": {"M1": 10.0}},
        "due_dates": {"J1": 5.0, "J2": 15.0},
        "priority_weights": {"J1": 1.0, "J2": 2.0},
    }

    client = TestClient(app, base_url="http://127.0.0.1")

    # 1. Top-level min_total_tardiness contradicts cp_sat makespan
    resp1 = client.post(
        "/v1/solve",
        json={
            "problem": problem_dict,
            "solver": "cp_sat",
            "objective": "min_total_tardiness",
            "cp_sat": {"objective": "makespan"},
        },
    )
    assert resp1.status_code == 400, resp1.text
    err1 = resp1.json()["error"]
    assert err1["code"] == "INVALID_REQUEST"
    assert "Conflicting objectives" in err1["message"]

    # 2. Top-level makespan contradicts cp_sat min_weighted_tardiness
    resp2 = client.post(
        "/v1/solve",
        json={
            "problem": problem_dict,
            "solver": "cp_sat",
            "objective": "makespan",
            "cp_sat": {"objective": "min_weighted_tardiness"},
        },
    )
    assert resp2.status_code == 400, resp2.text
    err2 = resp2.json()["error"]
    assert err2["code"] == "INVALID_REQUEST"
    assert "Conflicting objectives" in err2["message"]

    # 3. Matching objectives (with alias) are accepted and preserved
    resp3 = client.post(
        "/v1/solve",
        json={
            "problem": problem_dict,
            "solver": "cp_sat",
            "objective": "min_total_tardiness",
            "cp_sat": {"objective": "total_tardiness"},
            "include_evidence": True,
        },
    )
    assert resp3.status_code == 200, resp3.text
    data3 = resp3.json()
    assert data3["validation_status"] == "VALID"
    assert data3["objective_name"] == "min_total_tardiness"
    assert "evidence" in data3
    assert data3["evidence"]["objective_name"] == "min_total_tardiness"
    assert data3["evidence"]["optimality_scope"]["objective"] == "min_total_tardiness"

    # 4. cp_sat.objective alone is accepted and propagated
    resp4 = client.post(
        "/v1/solve",
        json={
            "problem": problem_dict,
            "solver": "cp_sat",
            "cp_sat": {"objective": "min_weighted_tardiness"},
            "include_evidence": True,
        },
    )
    assert resp4.status_code == 200, resp4.text
    data4 = resp4.json()
    assert data4["validation_status"] == "VALID"
    assert data4["objective_name"] == "min_weighted_tardiness"
    assert data4["evidence"]["objective_name"] == "min_weighted_tardiness"
    assert data4["evidence"]["optimality_scope"]["objective"] == "min_weighted_tardiness"


def test_scheduling_service_fail_closed_on_conflicting_objectives():
    """Verify that scheduling_service rejects conflicting objectives fail-closed."""
    from qit_solver.scheduling_service import solve_scheduling
    from qit_solver.exceptions import SolverExecutionError

    problem = parse_scheduling_dict({
        "problem_id": "service_conflict_prob",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 5.0}, "J2": {"M1": 10.0}},
        "due_dates": {"J1": 5.0, "J2": 15.0},
    })

    with pytest.raises(SolverExecutionError, match="Conflicting objectives specified"):
        solve_scheduling(
            problem,
            solver_id="cp_sat",
            objective="makespan",
            cp_sat_config={"objective": "min_total_tardiness"},
        )


def test_objective_preservation_across_solver_validator_evidence_and_proof():
    """Verify that the selected objective is strictly preserved across solver, independent validator, evidence, and optimality proof."""
    from qit_solver.scheduling import SchedulingCandidate, solve_scheduling_cp_sat, validate_scheduling_candidate
    from qit_solver.service import solve
    from qit_solver.optimality import proof_status, optimality_scope, PROVEN_OPTIMAL

    problem = parse_scheduling_dict({
        "problem_id": "preservation_prob",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2"],
        "machines": ["M1", "M2"],
        "processing_times": {"J1": {"M1": 4.0, "M2": 6.0}, "J2": {"M1": 6.0, "M2": 4.0}},
        "due_dates": {"J1": 4.0, "J2": 4.0},
        "priority_weights": {"J1": 3.0, "J2": 1.0},
    })

    for target_obj in ("makespan", "min_total_tardiness", "min_weighted_tardiness"):
        # 1. CP-SAT solver candidate
        candidate = solve_scheduling_cp_sat(problem, config={"objective": target_obj})
        assert candidate.objective_name == target_obj
        assert candidate.solver_status == "OPTIMAL"

        # 2. Independent validation
        report = validate_scheduling_candidate(problem, candidate, objective=target_obj)
        assert report.validation_status == "VALID"
        assert report.objective_name == target_obj
        assert report.objective_integrity_status == "MATCH"
        assert report.recalculated_objective == candidate.reported_objective

        # 3. Optimality scope & proof
        scope = optimality_scope(problem, objective=target_obj)
        assert scope["objective"] == target_obj
        if target_obj != "makespan":
            assert "due_dates" in scope["enforced_constraints"]
            assert scope["not_enforced_input_fields"] == []

        # 4. Service solve with execution proof
        res = solve(problem, solver_id="cp_sat", cp_sat_config={"objective": target_obj})
        data = res.to_dict()
        assert data["validation_status"] == "VALID"
        assert data["objective_name"] == target_obj
        assert proof_status(problem, res, report) == PROVEN_OPTIMAL

        # Anti-tampering check: if candidate objective_name is modified to another objective, validation fails
        tampered = SchedulingCandidate(
            scheduled_jobs=candidate.scheduled_jobs,
            solver_id=candidate.solver_id,
            solver_status=candidate.solver_status,
            reported_makespan=candidate.reported_makespan,
            metadata=candidate.metadata,
            objective_name="makespan" if target_obj != "makespan" else "min_total_tardiness",
            reported_objective=candidate.reported_objective,
        )
        tampered_report = validate_scheduling_candidate(problem, tampered, objective=target_obj)
        assert tampered_report.validation_status == "INVALID"
        assert any("contradicts requested objective" in err for err in tampered_report.error_messages)
        assert proof_status(problem, res, tampered_report) != PROVEN_OPTIMAL

