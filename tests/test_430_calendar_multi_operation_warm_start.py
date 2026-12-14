"""#430: calendar models with multi-operation routes start from an operation-level EDD/SPT plan.

The plan places each operation's setup and the operation itself in one maintenance-free window and
skips windows that are too short, as the calendar model does, so it is a complete solution hint.
CP-SAT is therefore never worse than the plan on the requested objective; a proven optimum is
unchanged by the hint.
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


def _calendar_route_instance(seed: int, n: int, m: int, setups: bool, releases: bool = True) -> Dict[str, Any]:
    """Two-stage routes on calendars with maintenance breaks, restricted eligibility, optional setups."""
    rng = random.Random(seed)
    jobs = [f"J{i:03d}" for i in range(1, n + 1)]
    machines = [f"M{i}" for i in range(1, m + 1)]
    ops = []
    for j in jobs:
        for stage in (1, 2):
            eligible = [mm for mm in machines if rng.random() < 0.8] or [rng.choice(machines)]
            ops.append({
                "operation_id": f"{j}-{stage}", "job_id": j,
                "processing_times": {mm: rng.randint(3, 18) for mm in eligible},
                "predecessors": [f"{j}-1"] if stage == 2 else [],
            })
    load = sum(min(o["processing_times"].values()) for o in ops) / m
    data: Dict[str, Any] = {
        "problem_id": f"cal_route_{seed}_{n}_{m}_{int(setups)}",
        "problem_type": "parallel_machine_scheduling",
        "jobs": jobs,
        "machines": machines,
        "operations": ops,
        "due_dates": {j: int(rng.uniform(0.4 * load, 1.2 * load)) + 10 for j in jobs},
        "priority_weights": {j: float(rng.randint(1, 3)) for j in jobs},
        "machine_calendars": {
            mm: {"available": [[0, 70], [85, 170], [190, 5000]], "maintenance": [[120, 128]]} for mm in machines
        },
        "horizon": 5000,
        "time_unit": "minute",
    }
    if releases:
        data["release_times"] = {j: rng.randint(0, 30) for j in jobs}
    if setups:
        data["setup_families"] = {o["operation_id"]: rng.choice(FAMILIES) for o in ops}
        data["setup_times"] = {f: {g: (0 if f == g else rng.randint(1, 7)) for g in FAMILIES} for f in FAMILIES}
        data["initial_setup_times"] = {f: rng.randint(0, 4) for f in FAMILIES}
    return data


def _solve(p, objective, **config):
    candidate = solve_scheduling_cp_sat(p, {"objective": objective, "time_limit": 3.0, **config})
    report = validate_scheduling_candidate(p, candidate, objective)
    assert report.validation_status == "VALID", report.error_messages
    return candidate


@pytest.mark.parametrize("objective", OBJECTIVES)
@pytest.mark.parametrize("setups", [False, True])
def test_calendar_route_model_is_hinted_completely_and_not_worse_than_the_plan(objective, setups):
    p = parse_scheduling_dict(_calendar_route_instance(7, n=16, m=3, setups=setups))
    candidate = _solve(p, objective)
    warm = candidate.metadata["warm_start"]
    assert warm["status"] == "APPLIED", warm
    assert warm["rule"] in ("EDD", "SPT")
    assert warm["hinted_variables"] == warm["model_variables"]
    assert candidate.reported_objective <= warm["objective_value"] + 1e-9


def _rule_values(p, objective):
    values = []
    for solve in (solve_scheduling_edd, solve_scheduling_spt):
        rule = solve(p, objective)
        report = validate_scheduling_candidate(p, rule, objective)
        assert report.validation_status == "VALID", report.error_messages
        assert rule.reported_objective == report.recalculated_objective
        values.append(rule.reported_objective)
    return values


@pytest.mark.parametrize("calendar", [False, True])
@pytest.mark.parametrize("objective", OBJECTIVES)
def test_warm_plan_value_is_the_better_operation_level_rule(objective, calendar):
    # The public EDD/SPT rules and the warm-start planner are written independently; on integer
    # instances they must agree, so the rules are a fair baseline for routed cells.
    data = _calendar_route_instance(9, n=12, m=3, setups=True)
    if not calendar:
        for key in ("machine_calendars", "horizon", "time_unit"):
            data.pop(key)
    p = parse_scheduling_dict(data)
    warm = _solve(p, objective, time_limit=1.0).metadata["warm_start"]
    assert warm["status"] == "APPLIED", warm
    assert warm["objective_value"] == min(_rule_values(p, objective))


@pytest.mark.parametrize("seed", [21, 22, 23])
def test_tardy_jobs_never_exceed_the_better_rule_on_calendar_routes(seed):
    # The proposed #430 closure criterion in structural form: warm CP-SAT tardy count <= min(EDD, SPT).
    p = parse_scheduling_dict(_calendar_route_instance(seed, n=24, m=4, setups=True))
    candidate = _solve(p, "min_tardy_jobs", time_limit=2.0, num_workers=2)
    warm = candidate.metadata["warm_start"]
    assert warm["status"] == "APPLIED", warm
    assert candidate.reported_objective <= min(_rule_values(p, "min_tardy_jobs"))


@pytest.mark.parametrize("setups", [False, True])
@pytest.mark.parametrize("objective", ["makespan", "min_tardy_jobs"])
def test_hint_does_not_change_a_proven_calendar_route_optimum(objective, setups):
    for seed in (1, 2, 3):
        p = parse_scheduling_dict(_calendar_route_instance(seed, n=3, m=2, setups=setups))
        hinted = _solve(p, objective)
        plain = _solve(p, objective, warm_start=False)
        assert hinted.metadata["warm_start"]["status"] == "APPLIED"
        assert plain.metadata["warm_start"] == {"status": "NOT_APPLIED", "reason": "DISABLED"}
        assert hinted.metadata["is_optimal"] and plain.metadata["is_optimal"]
        assert hinted.reported_objective == plain.reported_objective


def test_plan_skips_a_window_too_short_for_setup_and_operation():
    # A1 (4) ends at 4; A2 needs setup 3 + 5 on M2, which does not fit in [0, 10) after 4 because of
    # maintenance [8, 20): the plan must place setup and A2 together in [20, 100).
    p = parse_scheduling_dict({
        "problem_id": "cal_route_skip", "problem_type": "parallel_machine_scheduling",
        "jobs": ["A"], "machines": ["M1", "M2"], "horizon": 100, "time_unit": "minute",
        "machine_calendars": {
            "M1": {"available": [[0, 100]]},
            "M2": {"available": [[0, 100]], "maintenance": [[8, 20]]},
        },
        "operations": [
            {"operation_id": "A1", "job_id": "A", "processing_times": {"M1": 4}},
            {"operation_id": "A2", "job_id": "A", "processing_times": {"M2": 5}, "predecessors": ["A1"]},
        ],
        "setup_families": {"A1": "F1", "A2": "F2"},
        "setup_times": {"F1": {"F1": 0, "F2": 0}, "F2": {"F1": 0, "F2": 0}},
        "initial_setup_times": {"F1": 0, "F2": 3},
    })
    candidate = _solve(p, "makespan")
    warm = candidate.metadata["warm_start"]
    assert warm["status"] == "APPLIED" and warm["objective_value"] == 28
    assert warm["hinted_variables"] == warm["model_variables"]
    assert candidate.reported_objective == 28


def test_calendar_route_warm_start_can_be_disabled():
    p = parse_scheduling_dict(_calendar_route_instance(5, n=4, m=2, setups=True))
    assert _solve(p, "makespan", warm_start=False).metadata["warm_start"] == {
        "status": "NOT_APPLIED", "reason": "DISABLED"}
