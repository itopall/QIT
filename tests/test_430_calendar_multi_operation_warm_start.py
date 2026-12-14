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


# --- Calendar setup model shrink (setup_in variables) ---------------------------------------------


def _small_calendar_setup_instance(seed: int) -> Dict[str, Any]:
    rng = random.Random(seed)
    jobs = [f"J{i}" for i in range(1, 6)]
    machines = ["M1", "M2"]
    return {
        "problem_id": f"cal_shrink_{seed}", "problem_type": "parallel_machine_scheduling",
        "jobs": jobs, "machines": machines,
        "processing_times": {j: {m: rng.randint(2, 9) for m in machines} for j in jobs},
        "due_dates": {j: rng.randint(8, 30) for j in jobs},
        "release_times": {j: rng.randint(0, 6) for j in jobs},
        "machine_calendars": {m: {"available": [[0, 200]], "maintenance": [[rng.randint(6, 14), rng.randint(16, 20)]]}
                              for m in machines},
        "horizon": 200, "time_unit": "minute",
        "setup_families": {j: rng.choice(FAMILIES) for j in jobs},
        "setup_times": {f: {g: (0 if f == g else rng.randint(1, 6)) for g in FAMILIES} for f in FAMILIES},
        "initial_setup_times": {f: rng.randint(0, 4) for f in FAMILIES},
    }


@pytest.mark.parametrize("objective", ["makespan", "min_total_tardiness"])
@pytest.mark.parametrize("seed", [1, 2, 3, 4])
def test_shrunk_calendar_setup_model_keeps_the_exact_optimum(objective, seed):
    # Setups straddling a maintenance break and initial setups: the one-variable-per-operation
    # formulation must reach the same optimum as the complete exact calendar search.
    from qit_solver.scheduling import solve_scheduling_exact

    p = parse_scheduling_dict(_small_calendar_setup_instance(seed))
    exact = solve_scheduling_exact(p, objective=objective)
    for warm in (False, True):
        cp = _solve(p, objective, warm_start=warm)
        assert cp.metadata["is_optimal"]
        assert cp.reported_objective == exact.reported_objective


# --- Fallback to the warm-start plan --------------------------------------------------------------


def _patch_solve(monkeypatch, behaviour):
    from qit_solver.cp_sat import _get_cp_model

    cp_model = _get_cp_model()

    def fake_solve(self, model, *args, **kwargs):
        if behaviour == "memory":
            raise MemoryError("std::bad_alloc")
        return cp_model.UNKNOWN

    monkeypatch.setattr(cp_model.CpSolver, "Solve", fake_solve)


@pytest.mark.parametrize("behaviour,reason", [("unknown", "CP_SAT_NO_SOLUTION_IN_TIME_LIMIT"),
                                              ("memory", "CP_SAT_MEMORY_ERROR")])
@pytest.mark.parametrize("calendar", [False, True])
@pytest.mark.parametrize("objective", OBJECTIVES)
def test_no_cp_sat_solution_returns_the_validated_warm_plan(monkeypatch, behaviour, reason, calendar, objective):
    data = _calendar_route_instance(13, n=10, m=3, setups=True)
    if not calendar:
        for key in ("machine_calendars", "horizon", "time_unit"):
            data.pop(key)
    p = parse_scheduling_dict(data)
    _patch_solve(monkeypatch, behaviour)
    candidate = _solve(p, objective)  # _solve validates the schedule independently
    meta = candidate.metadata
    assert meta["solution_source"] == "WARM_START_PLAN" and meta["warm_start_fallback_reason"] == reason
    assert meta["is_optimal"] is False and meta["best_objective_bound"] is None
    assert candidate.reported_objective == pytest.approx(meta["warm_start"]["objective_value"])
    if objective == "min_tardy_jobs":
        assert meta["tie_breaker_status"] == "NOT_RUN_NO_CP_SAT_SOLUTION"
        assert candidate.reported_objective <= min(_rule_values(p, objective))


def test_without_warm_start_a_timeout_still_fails(monkeypatch):
    from qit_solver.exceptions import SolverExecutionError

    p = parse_scheduling_dict(_calendar_route_instance(13, n=6, m=2, setups=True))
    _patch_solve(monkeypatch, "unknown")
    with pytest.raises(SolverExecutionError, match="TIMEOUT_UNKNOWN"):
        solve_scheduling_cp_sat(p, {"objective": "makespan", "time_limit": 1.0, "warm_start": False})
    _patch_solve(monkeypatch, "memory")
    with pytest.raises(MemoryError):
        solve_scheduling_cp_sat(p, {"objective": "makespan", "time_limit": 1.0, "warm_start": False})


def test_a_found_solution_is_reported_as_cp_sat_search():
    p = parse_scheduling_dict(_calendar_route_instance(5, n=4, m=2, setups=True))
    assert _solve(p, "makespan").metadata["solution_source"] == "CP_SAT_SEARCH"


# --- Model size guard -----------------------------------------------------------------------------


def test_size_check_estimate_and_budget():
    from qit_solver.scheduling import cp_sat_model_size_check

    no_limit = cp_sat_model_size_check(10**7, False, 2, None)
    assert no_limit["exceeds"] is False and no_limit["budget_mib"] is None
    # R4 development measurements (#430): non-calendar route+setup n=100 (~42-45k variables) aborted
    # or came close under 1 GiB; calendar route+setup n=50, m=6 (~48-51k variables) ran within it.
    assert cp_sat_model_size_check(42_000, False, 2, 1024.0)["exceeds"] is True
    assert cp_sat_model_size_check(12_741, False, 2, 1024.0)["exceeds"] is False
    assert cp_sat_model_size_check(50_816, True, 2, 1024.0)["exceeds"] is False
    assert cp_sat_model_size_check(99_640, True, 2, 1024.0)["exceeds"] is True
    one, two = cp_sat_model_size_check(1000, True, 1, 1024.0), cp_sat_model_size_check(1000, True, 2, 1024.0)
    assert two["estimated_peak_address_space_mib"] > one["estimated_peak_address_space_mib"]


@pytest.mark.parametrize("calendar", [False, True])
@pytest.mark.parametrize("objective", ["makespan", "min_tardy_jobs"])
def test_model_over_the_address_space_budget_returns_the_plan_without_solving(monkeypatch, calendar, objective):
    import qit_solver.scheduling as scheduling
    from qit_solver.cp_sat import _get_cp_model

    data = _calendar_route_instance(17, n=10, m=3, setups=True)
    if not calendar:
        for key in ("machine_calendars", "horizon", "time_unit"):
            data.pop(key)
    p = parse_scheduling_dict(data)
    monkeypatch.setattr(scheduling, "_address_space_limit_mib", lambda: 100.0)

    def must_not_solve(self, model, *args, **kwargs):
        raise AssertionError("CP-SAT must not run over the size budget")

    monkeypatch.setattr(_get_cp_model().CpSolver, "Solve", must_not_solve)
    candidate = _solve(p, objective)
    meta = candidate.metadata
    assert meta["solution_source"] == "WARM_START_PLAN" and meta["warm_start_fallback_reason"] == "MODEL_SIZE_LIMIT"
    assert meta["model_size_check"]["exceeds"] is True and meta["model_size_check"]["address_space_limit_mib"] == 100.0
    assert candidate.reported_objective == pytest.approx(meta["warm_start"]["objective_value"])


def test_without_an_address_space_limit_the_guard_never_skips(monkeypatch):
    import qit_solver.scheduling as scheduling

    monkeypatch.setattr(scheduling, "_address_space_limit_mib", lambda: None)
    p = parse_scheduling_dict(_calendar_route_instance(17, n=6, m=2, setups=True))
    meta = _solve(p, "makespan").metadata
    assert meta["solution_source"] == "CP_SAT_SEARCH"
    assert meta["model_size_check"]["exceeds"] is False
    assert "model_size_check" not in _solve(p, "makespan", warm_start=False).metadata
