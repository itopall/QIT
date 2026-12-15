"""#460: route + setup models get a single-worker second size check before the guard returns the plan.

The #430 size guard (`MODEL_SIZE_LIMIT`) estimates peak address space from the variable count. For
models with routes and setup times that estimate does not follow the measured peak (#460 diagnosis,
tuning seeds 41-50). When it exceeds the budget, a second estimate from the number of (operation pair,
shared machine) combinations decides whether CP-SAT can run with one worker, but only inside the region
where that estimate was measured (#463 review; recalibrated for the shrunk models, #460); otherwise the validated warm-start plan is returned.
"""

from __future__ import annotations

import itertools

import pytest

from qit_solver.cp_sat import is_ortools_available
from qit_solver.scheduling import parse_scheduling_dict, solve_scheduling_cp_sat
from scripts.gen_430_r4_instances import generate_instance

pytestmark = pytest.mark.skipif(not is_ortools_available(), reason="OR-Tools not installed")


def _problem(route: int, setup: bool, calendar: bool):
    return parse_scheduling_dict(generate_instance(20, 3, setup, route, calendar, 41))


def _solve(p, workers: int = 2):
    return solve_scheduling_cp_sat(p, {"objective": "min_tardy_jobs", "time_limit": 2.0, "num_workers": workers})


def _record_workers(monkeypatch):
    from qit_solver.cp_sat import _get_cp_model

    solver_cls = _get_cp_model().CpSolver
    original = solver_cls.Solve
    seen = []

    def spy(self, model, *args, **kwargs):
        seen.append(self.parameters.num_workers)
        return original(self, model, *args, **kwargs)

    monkeypatch.setattr(solver_cls, "Solve", spy)
    return seen


def _forbid_solve(monkeypatch):
    from qit_solver.cp_sat import _get_cp_model

    monkeypatch.setattr(_get_cp_model().CpSolver, "Solve",
                        lambda self, model, *a, **k: pytest.fail("CP-SAT must not run over the size budget"))


def _widen_region(monkeypatch):
    """Let the small test instances (n=20, m=3) fall inside the calibrated region."""
    import qit_solver.scheduling as scheduling

    monkeypatch.setattr(scheduling, "CP_SAT_ROUTE_SETUP_REGIONS",
                        {3: {"pairs": (0, 10**9), "max_variables": {False: 10**9, True: 10**9}}})
    monkeypatch.setattr(scheduling, "CP_SAT_ROUTE_SETUP_REGION_MAX_OPERATIONS", 10**9)


def _drop_calendar_base(monkeypatch):
    """The small calendar instance's variable estimate is below the calendar base of the second
    estimate (460 MiB); drop that base so that a limit between the two exists."""
    import qit_solver.scheduling as scheduling

    monkeypatch.setattr(scheduling, "CP_SAT_ROUTE_SETUP_VM_BASE_MIB",
                        {False: scheduling.CP_SAT_ROUTE_SETUP_VM_BASE_MIB[False], True: 0.0})


def test_shared_machine_pair_count_matches_pairwise_definition():
    from qit_solver.scheduling import shared_machine_pair_count

    eligible = [["a", "b"], ["a"], ["b", "c"], ["a", "b", "c"], ["c"]]
    brute = sum(len(set(x) & set(y)) for x, y in itertools.permutations(eligible, 2))
    assert shared_machine_pair_count(eligible) == brute == 18  # k_a = k_b = k_c = 3
    assert shared_machine_pair_count([]) == 0


def test_single_worker_estimate_against_the_1_gib_budget():
    from qit_solver.scheduling import cp_sat_route_setup_single_worker_check as single

    # #460 shrunk models, tuning seeds 41-50, one worker: m=6 cells S in [142k, 166k], peak up to
    # 658 MiB (no calendars) / 800 MiB (calendars); both fit the 870.4 MiB budget of a 1 GiB limit.
    assert single(159_826, False, 1024.0)["estimated_peak_address_space_mib"] >= 1.05 * 658
    assert single(165_614, True, 1024.0)["estimated_peak_address_space_mib"] >= 1.05 * 800
    assert single(165_614, True, 1024.0)["exceeds"] is False
    assert single(170_000, True, 1024.0)["exceeds"] is True
    no_limit = single(10**9, True, None)
    assert no_limit["exceeds"] is False and no_limit["budget_mib"] is None


def test_calibrated_region_bounds():
    from qit_solver.scheduling import route_setup_calibrated_region as region

    # Measured cells: 200 operations; m=3 S in [68.5k, 82.0k], m=6 S in [142.0k, 165.6k].
    assert region(200, 3, 68_566, 42_375, False) is None
    assert region(200, 3, 82_028, 67_773, True) is None
    assert region(200, 6, 142_034, 44_891, False) is None
    assert region(200, 6, 165_614, 71_259, True) is None
    # #463 review cells the budget alone admitted: still outside the measured region.
    assert region(300, 2, 121_116, 100_000, True) == "MACHINE_COUNT"   # n=150, m=2, calendars (923 MiB)
    assert region(200, 4, 99_160, 43_000, False) == "MACHINE_COUNT"    # n=100, m=4 (731 MiB)
    assert region(200, 2, 54_454, 30_000, False) == "MACHINE_COUNT"    # n=100, m=2
    assert region(100, 12, 77_606, 90_000, True) == "MACHINE_COUNT"    # n=50, m=12, calendars
    # Each remaining bound on its own.
    assert region(200, 3, 70_000, 40_000, False, machine_dependent_setup=True) == "MACHINE_DEPENDENT_SETUP"
    assert region(202, 3, 70_000, 40_000, False) == "OPERATION_COUNT"
    assert region(200, 3, 67_999, 40_000, False) == "SHARED_MACHINE_PAIRS"
    assert region(200, 3, 82_101, 40_000, False) == "SHARED_MACHINE_PAIRS"
    assert region(200, 6, 141_999, 40_000, False) == "SHARED_MACHINE_PAIRS"  # the 82k-142k gap is unmeasured
    assert region(200, 6, 165_701, 40_000, False) == "SHARED_MACHINE_PAIRS"
    assert region(200, 3, 70_000, 42_401, False) == "VARIABLE_COUNT"
    assert region(200, 3, 70_000, 67_801, True) == "VARIABLE_COUNT"
    assert region(200, 6, 150_000, 44_901, False) == "VARIABLE_COUNT"
    assert region(200, 6, 150_000, 71_301, True) == "VARIABLE_COUNT"


def _limit_between_estimates(monkeypatch, p, workers: int = 2) -> float:
    """An address-space limit whose budget rejects the variable estimate but admits the single-worker one."""
    import qit_solver.scheduling as scheduling

    monkeypatch.setattr(scheduling, "_address_space_limit_mib", lambda: None)
    variable_estimate = _solve(p, workers).metadata["model_size_check"]["estimated_peak_address_space_mib"]
    pairs = scheduling.shared_machine_pair_count([op.eligible(p.machines) for op in p.get_operations()])
    single_estimate = scheduling.cp_sat_route_setup_single_worker_check(
        pairs, p.machine_calendars is not None, None)["estimated_peak_address_space_mib"]
    assert single_estimate < variable_estimate
    limit = (single_estimate + variable_estimate) / 2.0 / scheduling.CP_SAT_VM_SAFETY_FRACTION
    monkeypatch.setattr(scheduling, "_address_space_limit_mib", lambda: limit)
    return limit


@pytest.mark.parametrize("calendar", [False, True])
def test_route_setup_model_in_the_region_over_the_variable_budget_runs_with_one_worker(monkeypatch, calendar):
    p = _problem(route=2, setup=True, calendar=calendar)
    _widen_region(monkeypatch)
    _drop_calendar_base(monkeypatch)
    _limit_between_estimates(monkeypatch, p)
    seen = _record_workers(monkeypatch)
    meta = _solve(p, workers=2).metadata
    check = meta["model_size_check"]
    assert meta["solution_source"] == "CP_SAT_SEARCH"
    single = check["route_setup_single_worker"]
    assert check["exceeds"] is False and single["exceeds"] is False and single["outside_calibrated_region"] is None
    assert check["worker_downgrade"] == {"requested": 2, "used": 1}
    assert meta["worker_count"] == 1
    assert seen and set(seen) == {1}  # every solve (both min_tardy_jobs stages) ran with one worker


def test_one_requested_worker_is_not_reported_as_a_downgrade(monkeypatch):
    import qit_solver.scheduling as scheduling

    p = _problem(route=2, setup=True, calendar=True)
    _widen_region(monkeypatch)
    # The small instance's single-worker variable estimate is below the second estimate's base; drop
    # the base so that a limit between the two exists. Only the recorded fields are under test here.
    monkeypatch.setattr(scheduling, "CP_SAT_ROUTE_SETUP_VM_BASE_MIB", {False: 0.0, True: 0.0})
    _limit_between_estimates(monkeypatch, p, workers=1)
    meta = _solve(p, workers=1).metadata
    assert meta["solution_source"] == "CP_SAT_SEARCH"
    assert meta["model_size_check"]["route_setup_single_worker"]["exceeds"] is False
    assert "worker_downgrade" not in meta["model_size_check"] and meta["worker_count"] == 1


@pytest.mark.parametrize("calendar", [False, True])
def test_route_setup_model_outside_the_region_returns_the_plan_even_when_the_budget_admits_it(monkeypatch, calendar):
    # n=20, m=3: S is far below the measured region. The budget admits the single-worker estimate,
    # but the estimate is not trusted outside the region (#463), so the guard keeps the plan.
    p = _problem(route=2, setup=True, calendar=calendar)
    _drop_calendar_base(monkeypatch)
    _limit_between_estimates(monkeypatch, p)
    _forbid_solve(monkeypatch)
    meta = _solve(p).metadata
    check = meta["model_size_check"]
    assert meta["solution_source"] == "WARM_START_PLAN" and meta["warm_start_fallback_reason"] == "MODEL_SIZE_LIMIT"
    assert check["exceeds"] is True
    assert check["route_setup_single_worker"]["exceeds"] is False
    assert check["route_setup_single_worker"]["outside_calibrated_region"] == "SHARED_MACHINE_PAIRS"
    assert "worker_downgrade" not in check


def test_route_setup_model_over_both_budgets_still_returns_the_plan(monkeypatch):
    import qit_solver.scheduling as scheduling

    p = _problem(route=2, setup=True, calendar=False)
    _widen_region(monkeypatch)
    monkeypatch.setattr(scheduling, "_address_space_limit_mib", lambda: 100.0)
    _forbid_solve(monkeypatch)
    meta = _solve(p).metadata
    assert meta["solution_source"] == "WARM_START_PLAN" and meta["warm_start_fallback_reason"] == "MODEL_SIZE_LIMIT"
    assert meta["model_size_check"]["exceeds"] is True
    assert meta["model_size_check"]["route_setup_single_worker"]["exceeds"] is True
    assert "worker_downgrade" not in meta["model_size_check"]


@pytest.mark.parametrize("route,setup", [(1, True), (2, False)])
def test_other_model_classes_get_no_second_check(monkeypatch, route, setup):
    import qit_solver.scheduling as scheduling

    p = _problem(route=route, setup=setup, calendar=False)
    monkeypatch.setattr(scheduling, "_address_space_limit_mib", lambda: 100.0)
    _forbid_solve(monkeypatch)
    meta = _solve(p).metadata
    assert meta["warm_start_fallback_reason"] == "MODEL_SIZE_LIMIT"
    assert "route_setup_single_worker" not in meta["model_size_check"]


def test_within_the_variable_budget_the_requested_workers_are_kept(monkeypatch):
    import qit_solver.scheduling as scheduling

    p = _problem(route=2, setup=True, calendar=False)
    monkeypatch.setattr(scheduling, "_address_space_limit_mib", lambda: 1024.0)
    seen = _record_workers(monkeypatch)
    meta = _solve(p, workers=2).metadata
    assert meta["model_size_check"]["exceeds"] is False
    assert "route_setup_single_worker" not in meta["model_size_check"]
    assert meta["worker_count"] == 2 and set(seen) == {2}
