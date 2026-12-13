"""#430: the calendar CP-SAT model starts from the best EDD/SPT dispatching plan as well.

The dispatching rules place setup and operation inside one availability window, exactly as the
calendar model does, so their plan is a feasible complete hint. CP-SAT is never worse than the better
rule on the requested objective, and a proven optimum is unchanged by the hint.
"""

from __future__ import annotations

import random
from typing import Any, Dict

import pytest

from qit_solver.cp_sat import is_ortools_available
from qit_solver.dispatching import solve_scheduling_edd, solve_scheduling_spt
from qit_solver.scheduling import parse_scheduling_dict, solve_scheduling_cp_sat, validate_scheduling_candidate

pytestmark = pytest.mark.skipif(not is_ortools_available(), reason="OR-Tools not installed")

FAMILIES = ("F1", "F2", "F3")
OBJECTIVES = ["makespan", "min_total_tardiness", "min_weighted_tardiness", "min_tardy_jobs"]


def _calendar_instance(seed: int, n: int, m: int, setups: bool, releases: bool = False) -> Dict[str, Any]:
    rng = random.Random(seed)
    jobs = [f"J{i:03d}" for i in range(1, n + 1)]
    machines = [f"M{i}" for i in range(1, m + 1)]
    processing = {j: {mm: rng.randint(4, 25) for mm in machines} for j in jobs}
    eligibility = {}
    for j in jobs:
        eligible = [mm for mm in machines if rng.random() < 0.85]
        eligibility[j] = eligible or [rng.choice(machines)]
    load = sum(sum(processing[j][mm] for mm in eligibility[j]) / len(eligibility[j]) for j in jobs) / m
    data: Dict[str, Any] = {
        "problem_id": f"cal_warm_{seed}_{n}_{m}_{int(setups)}",
        "problem_type": "parallel_machine_scheduling",
        "jobs": jobs,
        "machines": machines,
        "processing_times": processing,
        "job_eligibility": eligibility,
        "due_dates": {j: int(rng.uniform(0.4 * load, 1.1 * load)) + 5 for j in jobs},
        "priority_weights": {j: float(rng.randint(1, 3)) for j in jobs},
        "machine_calendars": {mm: {"available": [[0, 60], [75, 160], [180, 4000]]} for mm in machines},
        "horizon": 4000,
        "time_unit": "minute",
    }
    if releases:
        data["release_times"] = {j: rng.randint(0, 40) for j in jobs}
    if setups:
        data["setup_families"] = {j: rng.choice(FAMILIES) for j in jobs}
        data["setup_times"] = {f: {g: (0 if f == g else rng.randint(1, 8)) for g in FAMILIES} for f in FAMILIES}
        data["initial_setup_times"] = {f: rng.randint(0, 5) for f in FAMILIES}
    return data


def _solve(p, objective, **config):
    candidate = solve_scheduling_cp_sat(p, {"objective": objective, "time_limit": 3.0, **config})
    report = validate_scheduling_candidate(p, candidate, objective)
    assert report.validation_status == "VALID", report.error_messages
    return candidate


def _rule_values(p, objective):
    return [solve(p, objective).reported_objective for solve in (solve_scheduling_edd, solve_scheduling_spt)]


@pytest.mark.parametrize("objective", OBJECTIVES)
@pytest.mark.parametrize("setups", [False, True])
def test_calendar_model_is_hinted_completely_and_not_worse_than_the_rules(objective, setups):
    p = parse_scheduling_dict(_calendar_instance(11, n=24, m=3, setups=setups, releases=True))
    candidate = _solve(p, objective)
    warm = candidate.metadata["warm_start"]
    assert warm["status"] == "APPLIED" and warm["rule"] in ("EDD", "SPT")
    assert warm["hinted_variables"] == warm["model_variables"]
    assert candidate.reported_objective <= min(_rule_values(p, objective)) + 1e-9


@pytest.mark.parametrize("setups", [False, True])
@pytest.mark.parametrize("objective", ["makespan", "min_tardy_jobs"])
def test_hint_does_not_change_a_proven_calendar_optimum(objective, setups):
    for seed in (1, 2, 3):
        p = parse_scheduling_dict(_calendar_instance(seed, n=6, m=2, setups=setups))
        hinted = _solve(p, objective)
        plain = _solve(p, objective, warm_start=False)
        assert plain.metadata["warm_start"] == {"status": "NOT_APPLIED", "reason": "DISABLED"}
        assert hinted.metadata["is_optimal"] and plain.metadata["is_optimal"]
        assert hinted.reported_objective == plain.reported_objective
