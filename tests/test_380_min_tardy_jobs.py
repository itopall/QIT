"""#380: min_tardy_jobs scheduling objective (number of tardy jobs, total tardiness as tie-breaker)."""

import itertools
import random

import pytest

from qit_solver.constants import CP_SAT_SOLVER_ID
from qit_solver.decision import analyze
from qit_solver.exceptions import ProblemValidationError
from qit_solver.intake import intake
from qit_solver.optimality import PROVEN_OPTIMAL, optimality_scope, proof_status
from qit_solver import scheduling
from qit_solver.scheduling import (
    SchedulingCandidate,
    ScheduledJob,
    normalize_scheduling_objective,
    parse_scheduling_dict,
    solve_scheduling_cp_sat,
    solve_scheduling_exact,
    validate_scheduling_candidate,
)
from qit_solver.service import solve

OBJ = "min_tardy_jobs"
CP_CFG = {"objective": OBJ, "num_workers": 1, "random_seed": 0, "time_limit": 10.0}


def _problem(problem_id="tardy_jobs", **kwargs):
    data = {"problem_id": problem_id, "problem_type": "parallel_machine_scheduling"}
    data.update(kwargs)
    return parse_scheduling_dict(data)


def _counterexample():
    # One machine. Minimum total tardiness (2) is reached only by A,B,C / B,A,C, where two jobs are late.
    # A,C,B leaves only B late (total tardiness 3): fewer tardy jobs, more total tardiness.
    return _problem(
        "tardy_counterexample",
        jobs=["A", "B", "C"],
        machines=["M1"],
        processing_times={"A": {"M1": 1}, "B": {"M1": 1}, "C": {"M1": 2}},
        due_dates={"A": 1, "B": 1, "C": 3},
    )


def _brute_force_tardy_count(p):
    """Independent oracle: every machine assignment and every per-machine order, jobs started left-shifted."""
    best = None
    jobs = list(p.jobs)
    for machines in itertools.product(*[sorted(p.eligible(j)) for j in jobs]):
        by_machine = {}
        for j, m in zip(jobs, machines):
            by_machine.setdefault(m, []).append(j)
        per_machine_orders = [list(itertools.permutations(js)) for js in by_machine.values()]
        for combo in itertools.product(*per_machine_orders):
            count = 0
            for m, order in zip(by_machine, combo):
                t = 0.0
                for j in order:
                    t = max(t, p.release(j)) + p.processing_times[j][m]
                    count += t > p.due_dates[j]
            best = count if best is None else min(best, count)
    return best


def _random_problem(seed):
    rng = random.Random(seed)
    n_jobs = rng.randint(3, 5)
    n_machines = rng.randint(1, 2)
    jobs = [f"J{i}" for i in range(n_jobs)]
    machines = [f"M{i}" for i in range(n_machines)]
    processing = {j: {m: rng.randint(1, 6) for m in machines} for j in jobs}
    eligibility = {}
    for j in jobs:
        allowed = [m for m in machines if rng.random() < 0.8] or [machines[0]]
        eligibility[j] = allowed
    total = sum(min(processing[j].values()) for j in jobs)
    return _problem(
        f"tardy_random_{seed}",
        jobs=jobs,
        machines=machines,
        processing_times=processing,
        job_eligibility=eligibility,
        release_times={j: rng.randint(0, 3) for j in jobs},
        due_dates={j: rng.randint(1, max(2, total // n_machines)) for j in jobs},
    )


def test_objective_aliases_normalize():
    for alias in ("min_tardy_jobs", "tardy_jobs", "min_late_jobs", " MIN_LATE_JOBS ", "minimize_tardy_jobs"):
        assert normalize_scheduling_objective(alias) == OBJ
    modeled = intake({
        "problem_id": "intake_tardy_jobs",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["A"], "machines": ["M1"],
        "processing_times": {"A": {"M1": 2}},
        "due_dates": {"A": 1},
        "objective": "min_late_jobs",
    })
    assert modeled.status == "READY"
    assert modeled.objective == OBJ


def test_missing_due_dates_fail_closed():
    p = _problem(
        jobs=["J1", "J2"], machines=["M1"],
        processing_times={"J1": {"M1": 2}, "J2": {"M1": 2}},
        due_dates={"J1": 2},
    )
    with pytest.raises(ProblemValidationError, match="requires due dates for all jobs"):
        solve_scheduling_exact(p, objective=OBJ)
    with pytest.raises(ProblemValidationError, match="requires due dates for all jobs"):
        solve_scheduling_cp_sat(p, config=CP_CFG)
    candidate = SchedulingCandidate(
        [ScheduledJob("J1", "M1", 0, 2), ScheduledJob("J2", "M1", 2, 4)],
        CP_SAT_SOLVER_ID, objective_name=OBJ, reported_objective=0,
    )
    report = validate_scheduling_candidate(p, candidate, objective=OBJ)
    assert report.validation_status == "INVALID"
    assert any("requires due dates for all jobs" in e for e in report.error_messages)


def test_counterexample_total_tardiness_leaves_more_tardy_jobs():
    p = _counterexample()
    by_tardiness = solve_scheduling_cp_sat(p, config={**CP_CFG, "objective": "min_total_tardiness"})
    by_count = solve_scheduling_cp_sat(p, config=CP_CFG)
    rep_t = validate_scheduling_candidate(p, by_tardiness, objective="min_total_tardiness")
    rep_c = validate_scheduling_candidate(p, by_count, objective=OBJ)
    assert rep_t.validation_status == rep_c.validation_status == "VALID"
    assert rep_t.metrics["total_tardiness"] == 2
    assert rep_t.metrics["tardy_jobs_count"] == 2
    assert rep_c.recalculated_objective == 1
    assert rep_c.metrics["total_tardiness"] == 3
    assert rep_t.metrics["tardy_jobs_count"] > rep_c.metrics["tardy_jobs_count"]


@pytest.mark.parametrize("seed", range(12))
def test_cp_sat_matches_brute_force_tardy_count(seed):
    p = _random_problem(seed)
    oracle = _brute_force_tardy_count(p)
    exact = solve_scheduling_exact(p, objective=OBJ)
    cand = solve_scheduling_cp_sat(p, config=CP_CFG)
    exact_report = validate_scheduling_candidate(p, exact, objective=OBJ)
    report = validate_scheduling_candidate(p, cand, objective=OBJ)
    assert exact_report.validation_status == report.validation_status == "VALID"
    assert cand.solver_status == "OPTIMAL"
    assert exact.reported_objective == exact_report.recalculated_objective == oracle
    assert cand.reported_objective == report.recalculated_objective == oracle
    assert cand.metadata["best_objective_bound"] == oracle
    # Tie-breaker: among plans with the optimal count, both solvers reach the same minimum total tardiness.
    assert cand.metadata["tie_breaker_status"] == "PROVEN_OPTIMAL"
    assert report.metrics["total_tardiness"] == exact_report.metrics["total_tardiness"]
    assert cand.metadata["tie_breaker_value"] == exact.metadata["tie_breaker_value"] == report.metrics["total_tardiness"]


def test_fractional_times_scale_exactly():
    p = _problem(
        "tardy_fractional",
        jobs=["J1", "J2", "J3"], machines=["M1"],
        processing_times={"J1": {"M1": 1.5}, "J2": {"M1": 0.25}, "J3": {"M1": 1.25}},
        release_times={"J1": 0.0, "J2": 0.5, "J3": 0.0},
        due_dates={"J1": 1.5, "J2": 1.75, "J3": 1.25},
    )
    exact = solve_scheduling_exact(p, objective=OBJ)
    cand = solve_scheduling_cp_sat(p, config=CP_CFG)
    report = validate_scheduling_candidate(p, cand, objective=OBJ)
    assert report.validation_status == "VALID"
    assert cand.reported_objective == exact.reported_objective == _brute_force_tardy_count(p)
    assert cand.metadata["tie_breaker_value"] == exact.metadata["tie_breaker_value"]


def test_calendar_problem_matches_exact():
    p = _problem(
        "tardy_calendar",
        jobs=["J1", "J2", "J3"], machines=["M1"],
        processing_times={"J1": {"M1": 15}, "J2": {"M1": 10}, "J3": {"M1": 5}},
        due_dates={"J1": 15, "J2": 25, "J3": 20},
        machine_calendars={"M1": {"available": [[0, 100]], "maintenance": [[20, 30]]}},
        horizon=100,
        time_unit="minute",
    )
    exact = solve_scheduling_exact(p, objective=OBJ)
    cand = solve_scheduling_cp_sat(p, config=CP_CFG)
    report = validate_scheduling_candidate(p, cand, objective=OBJ)
    assert report.validation_status == "VALID"
    assert isinstance(report.recalculated_objective, int)
    assert cand.reported_objective == exact.reported_objective
    assert cand.metadata["tie_breaker_value"] == exact.metadata["tie_breaker_value"]


def test_validator_recalculates_count_independently():
    p = _counterexample()
    # A,C,B on M1: only B is late (C=4 > d=1).
    jobs = [ScheduledJob("A", "M1", 0, 1), ScheduledJob("C", "M1", 1, 3), ScheduledJob("B", "M1", 3, 4)]
    honest = SchedulingCandidate(jobs, CP_SAT_SOLVER_ID, objective_name=OBJ, reported_objective=1)
    report = validate_scheduling_candidate(p, honest, objective=OBJ)
    assert report.validation_status == "VALID"
    assert report.recalculated_objective == 1
    assert report.objective_integrity_status == "MATCH"

    # A schedule finishing a job exactly at its due date is on time, not tardy.
    assert report.metrics["job_tardiness"]["C"] == 0

    tampered = SchedulingCandidate(jobs, CP_SAT_SOLVER_ID, objective_name=OBJ, reported_objective=0)
    bad = validate_scheduling_candidate(p, tampered, objective=OBJ)
    assert bad.validation_status == "INVALID"
    assert bad.objective_integrity_status == "MISMATCH"
    assert bad.recalculated_objective == 1

    # A candidate claiming another objective cannot pass as min_tardy_jobs.
    other = SchedulingCandidate(jobs, CP_SAT_SOLVER_ID, objective_name="min_total_tardiness", reported_objective=3)
    assert validate_scheduling_candidate(p, other, objective=OBJ).validation_status == "INVALID"


def test_exact_metadata_states_lexicographic_proof_scope():
    exact = solve_scheduling_exact(_counterexample(), objective=OBJ)
    assert exact.reported_objective == 1
    assert exact.metadata["tie_breaker_value"] == 3
    assert exact.metadata["tie_breaker_status"] == "PROVEN_OPTIMAL"
    assert exact.metadata["proven_optimality_scope"] == "tardy_jobs_count_and_total_tardiness"


def test_service_proof_and_decision_scope():
    p = _counterexample()
    res = solve(p, solver_id="cp_sat", cp_sat_config=CP_CFG)
    data = res.to_dict()
    assert data["objective_name"] == OBJ and data["objective_value"] == 1
    md = data["metadata"]
    assert md["primary_objective_status"] == "PROVEN_OPTIMAL"
    assert md["lexicographic_objectives"] == ["tardy_jobs_count", "total_tardiness"]
    assert md["proven_optimality_scope"] == "tardy_jobs_count_and_total_tardiness"
    report = validate_scheduling_candidate(p, SchedulingCandidate(
        [ScheduledJob(**x) for x in data["solution"]], data["selected_solver"], md["solver_status"],
        objective_name=OBJ, reported_objective=data["objective_value"],
    ), objective=OBJ)
    assert proof_status(p, res, report) == PROVEN_OPTIMAL

    analysis = analyze(p, res)
    assert analysis["objective_name"] == OBJ
    assert analysis["optimality_status"] == "PROVEN_MODEL_OPTIMUM"
    assert analysis["optimality_scope"]["objective"] == OBJ
    assert "due_dates" in analysis["optimality_scope"]["enforced_constraints"]
    assert analysis["metrics"]["tardy_jobs_count"] == 1
    assert any("her iki aşamayı kapsar" in s for s in analysis["summary"])


def test_compare_mode_ranks_equal_counts_by_total_tardiness():
    p = _counterexample()
    res = solve(p, solver_id="compare", cp_sat_config=CP_CFG)
    data = res.to_dict()
    assert data["objective_name"] == OBJ
    assert data["objective_value"] == 1
    assert data["metadata"]["metrics"]["total_tardiness"] == 3


def test_tie_breaker_skipped_when_time_budget_is_spent(monkeypatch):
    """When stage 1 uses the whole time limit, only the tardy-job count may be claimed as proven."""

    class _Clock:
        def __init__(self):
            self.now = 0.0

        def perf_counter(self):
            # Every reading jumps far past any time limit, so no budget is left after stage 1.
            self.now += 1e6
            return self.now

    monkeypatch.setattr(scheduling, "time", _Clock())
    p = _counterexample()
    cand = solve_scheduling_cp_sat(p, config=CP_CFG)
    assert cand.solver_status == "OPTIMAL"
    assert cand.reported_objective == 1
    assert cand.metadata["tie_breaker_status"] == "NOT_RUN_TIME_LIMIT"
    assert cand.metadata["proven_optimality_scope"] == "tardy_jobs_count_only"

    res = solve(p, solver_id="cp_sat", cp_sat_config=CP_CFG)
    analysis = analyze(p, res)
    assert analysis["optimality_status"] == "PROVEN_MODEL_OPTIMUM"
    assert any("yalnız geciken iş sayısını kapsar" in s for s in analysis["summary"])


def test_optimality_scope_statement_names_tie_breaker():
    scope = optimality_scope(_counterexample(), OBJ)
    assert scope["objective"] == OBJ
    assert scope["not_enforced_input_fields"] == []
    assert "tie_breaker_status" in scope["statement"]


def test_capabilities_list_min_tardy_jobs():
    from fastapi.testclient import TestClient
    from qit_solver.api import app

    client = TestClient(app, base_url="http://127.0.0.1")
    resp = client.get("/v1/capabilities")
    assert resp.status_code == 200
    assert OBJ in resp.json()["objectives"]["parallel_machine_scheduling"]
