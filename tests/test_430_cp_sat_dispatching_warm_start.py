"""#430: CP-SAT scheduling starts from the best EDD/SPT dispatching plan (complete solution hint).

Before the fix, single-worker CP-SAT on sequence-dependent setup instances returned plans far worse
than the dispatching rules within the time limit (first incumbent: every job late). The warm start
makes the dispatching plan the first incumbent, so CP-SAT is never worse than the better rule on the
requested objective. It changes no proof semantics.
"""

from __future__ import annotations

import random
from typing import Any, Dict

import pytest

from qit_solver.cp_sat import is_ortools_available
from qit_solver.dispatching import solve_scheduling_edd, solve_scheduling_spt
from qit_solver.exceptions import SolverExecutionError
from qit_solver.scheduling import parse_scheduling_dict, solve_scheduling_cp_sat, validate_scheduling_candidate

pytestmark = pytest.mark.skipif(not is_ortools_available(), reason="OR-Tools not installed")

FAMILIES = ("F1", "F2", "F3", "F4")


def _setup_instance(n: int = 30, m: int = 3, seed: int = 430, scale: float = 1.0, due: bool = True) -> Dict[str, Any]:
    """Unrelated machines, restricted eligibility, family setups, loose due dates (#430 shape)."""
    rng = random.Random(seed)
    jobs = [f"J{i:03d}" for i in range(1, n + 1)]
    machines = [f"M{i}" for i in range(1, m + 1)]
    processing = {j: {mm: rng.randint(5, 50) * scale for mm in machines} for j in jobs}
    eligibility = {}
    for j in jobs:
        eligible = [mm for mm in machines if rng.random() < 0.8]
        eligibility[j] = eligible or [rng.choice(machines)]
    setup = {f: {g: (0 if f == g else rng.randint(2, 10) * scale) for g in FAMILIES} for f in FAMILIES}
    data: Dict[str, Any] = {
        "problem_id": f"warm_start_{n}_{m}_{seed}",
        "problem_type": "parallel_machine_scheduling",
        "jobs": jobs,
        "machines": machines,
        "processing_times": processing,
        "job_eligibility": eligibility,
        "setup_families": {j: rng.choice(FAMILIES) for j in jobs},
        "setup_times": setup,
    }
    if due:
        load = sum(sum(processing[j][mm] for mm in eligibility[j]) / len(eligibility[j]) for j in jobs) / m
        data["due_dates"] = {j: round(rng.uniform(0.6 * load, 1.0 * load)) * 1.0 for j in jobs}
    return data


def _rule_values(p, objective):
    return [solve(p, objective).reported_objective for solve in (solve_scheduling_edd, solve_scheduling_spt)]


def _solve(p, objective, **config):
    candidate = solve_scheduling_cp_sat(p, {"objective": objective, "time_limit": 2.0, **config})
    report = validate_scheduling_candidate(p, candidate, objective)
    assert report.validation_status == "VALID", report.error_messages
    return candidate


@pytest.mark.parametrize("objective", ["min_tardy_jobs", "min_total_tardiness", "makespan"])
def test_cp_sat_is_not_worse_than_the_better_dispatching_rule_with_setups(objective):
    p = parse_scheduling_dict(_setup_instance())
    candidate = _solve(p, objective)
    assert candidate.reported_objective <= min(_rule_values(p, objective))
    warm = candidate.metadata["warm_start"]
    assert warm["status"] == "APPLIED" and warm["rule"] in ("EDD", "SPT")
    # A partial hint is not accepted on large models (#430): every model variable must be hinted.
    assert warm["hinted_variables"] == warm["model_variables"]


def test_warm_start_value_is_the_better_rule_on_the_requested_objective():
    p = parse_scheduling_dict(_setup_instance())
    candidate = _solve(p, "min_tardy_jobs")
    edd, spt = solve_scheduling_edd(p, "min_tardy_jobs"), solve_scheduling_spt(p, "min_tardy_jobs")
    best = min((edd, spt), key=lambda c: (c.metadata["tardy_jobs_count"], c.metadata["total_tardiness"]))
    warm = candidate.metadata["warm_start"]
    assert warm["rule"] == best.metadata["rule"]
    assert warm["objective_value"] == best.reported_objective


def test_fractional_times_are_hinted_in_scaled_integers():
    p = parse_scheduling_dict(_setup_instance(n=20, scale=0.5))
    candidate = _solve(p, "min_tardy_jobs")
    assert candidate.metadata["integer_time_scaling_factor"] > 1
    assert candidate.metadata["warm_start"]["status"] == "APPLIED"
    assert candidate.reported_objective <= min(_rule_values(p, "min_tardy_jobs"))


def test_makespan_without_due_dates_falls_back_to_spt():
    p = parse_scheduling_dict(_setup_instance(n=20, due=False))
    candidate = _solve(p, "makespan")
    warm = candidate.metadata["warm_start"]
    assert warm["status"] == "APPLIED" and warm["rule"] == "SPT"
    assert candidate.reported_objective <= solve_scheduling_spt(p, "makespan").reported_objective


def test_warm_start_can_be_disabled_and_does_not_change_a_proven_optimum():
    p = parse_scheduling_dict(_setup_instance(n=7, m=2))
    with_hint = _solve(p, "min_tardy_jobs")
    without = _solve(p, "min_tardy_jobs", warm_start=False)
    assert without.metadata["warm_start"] == {"status": "NOT_APPLIED", "reason": "DISABLED"}
    assert with_hint.metadata["is_optimal"] and without.metadata["is_optimal"]
    assert with_hint.reported_objective == without.reported_objective
    assert with_hint.metadata["tie_breaker_value"] == without.metadata["tie_breaker_value"]
    assert with_hint.metadata["tie_breaker_status"] == "PROVEN_OPTIMAL"


@pytest.mark.parametrize("bad", ["yes", 1, None])
def test_invalid_warm_start_option_is_rejected(bad):
    p = parse_scheduling_dict(_setup_instance(n=5, m=2))
    with pytest.raises(SolverExecutionError, match="warm_start"):
        solve_scheduling_cp_sat(p, {"objective": "makespan", "warm_start": bad})


def test_calendar_and_multi_operation_models_are_left_without_warm_start():
    calendar = parse_scheduling_dict({
        "problem_id": "warm_calendar", "problem_type": "parallel_machine_scheduling",
        "jobs": ["A", "B"], "machines": ["M1"],
        "processing_times": {"A": {"M1": 2}, "B": {"M1": 3}},
        "machine_calendars": {"M1": {"available": [[0, 20]]}}, "horizon": 20, "time_unit": "minute",
    })
    assert solve_scheduling_cp_sat(calendar, {"objective": "makespan"}).metadata["warm_start"] == {
        "status": "NOT_APPLIED", "reason": "MACHINE_CALENDARS"}
    routed = parse_scheduling_dict({
        "problem_id": "warm_route", "problem_type": "parallel_machine_scheduling",
        "jobs": ["A"], "machines": ["M1", "M2"],
        "operations": [
            {"operation_id": "A1", "job_id": "A", "processing_times": {"M1": 2}},
            {"operation_id": "A2", "job_id": "A", "processing_times": {"M2": 3}, "predecessors": ["A1"]},
        ],
    })
    assert solve_scheduling_cp_sat(routed, {"objective": "makespan"}).metadata["warm_start"] == {
        "status": "NOT_APPLIED", "reason": "MULTI_OPERATION"}


def test_no_setups_and_all_releases_positive_is_hinted_without_error():
    # Found by test_380_min_tardy_jobs: without setups and with every release > 0, the value 0.0 is
    # not among the model's scaled times; the hint must not look a zero setup up there.
    p = parse_scheduling_dict({
        "problem_id": "warm_release", "problem_type": "parallel_machine_scheduling",
        "jobs": ["A", "B", "C"], "machines": ["M1", "M2"],
        "processing_times": {"A": {"M1": 3, "M2": 4}, "B": {"M1": 2, "M2": 2}, "C": {"M1": 5, "M2": 3}},
        "release_times": {"A": 1, "B": 2, "C": 1},
        "due_dates": {"A": 4, "B": 5, "C": 4},
    })
    candidate = _solve(p, "min_tardy_jobs")
    assert candidate.metadata["warm_start"]["status"] == "APPLIED"
    assert candidate.metadata["warm_start"]["hinted_variables"] == candidate.metadata["warm_start"]["model_variables"]
    assert candidate.metadata["is_optimal"]
    assert candidate.reported_objective <= min(_rule_values(p, "min_tardy_jobs"))
