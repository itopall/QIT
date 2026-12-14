"""#460: route + setup models get a single-worker second size check before the guard returns the plan.

The #430 size guard (`MODEL_SIZE_LIMIT`) estimates peak address space from the variable count. For
models with routes and setup times that estimate does not follow the measured peak (#460 diagnosis,
tuning seeds 41-50). When it exceeds the budget, a second estimate from the number of (operation pair,
shared machine) combinations decides whether CP-SAT can run with one worker; if not, the validated
warm-start plan is returned as before.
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


def test_shared_machine_pair_count_matches_pairwise_definition():
    from qit_solver.scheduling import shared_machine_pair_count

    eligible = [["a", "b"], ["a"], ["b", "c"], ["a", "b", "c"], ["c"]]
    brute = sum(len(set(x) & set(y)) for x, y in itertools.permutations(eligible, 2))
    assert shared_machine_pair_count(eligible) == brute == 18  # k_a = k_b = k_c = 3
    assert shared_machine_pair_count([]) == 0


def test_single_worker_estimate_against_the_1_gib_budget():
    from qit_solver.scheduling import cp_sat_route_setup_single_worker_check

    # #460 tuning instances: m=3 cells had S in [68k, 82k] (peak <= 608 MiB), m=6 cells S in
    # [142k, 166k] (peak up to 956 MiB, above the 870.4 MiB budget of a 1 GiB limit).
    assert cp_sat_route_setup_single_worker_check(82_028, 1024.0)["exceeds"] is False
    assert cp_sat_route_setup_single_worker_check(142_034, 1024.0)["exceeds"] is True
    no_limit = cp_sat_route_setup_single_worker_check(10**9, None)
    assert no_limit["exceeds"] is False and no_limit["budget_mib"] is None


def _limit_between_estimates(monkeypatch, p, workers: int = 2) -> float:
    """An address-space limit whose budget rejects the variable estimate but admits the single-worker one."""
    import qit_solver.scheduling as scheduling

    monkeypatch.setattr(scheduling, "_address_space_limit_mib", lambda: None)
    variable_estimate = _solve(p, workers).metadata["model_size_check"]["estimated_peak_address_space_mib"]
    pairs = scheduling.shared_machine_pair_count([op.eligible(p.machines) for op in p.get_operations()])
    single_estimate = scheduling.cp_sat_route_setup_single_worker_check(pairs, None)["estimated_peak_address_space_mib"]
    assert single_estimate < variable_estimate
    limit = (single_estimate + variable_estimate) / 2.0 / scheduling.CP_SAT_VM_SAFETY_FRACTION
    monkeypatch.setattr(scheduling, "_address_space_limit_mib", lambda: limit)
    return limit


@pytest.mark.parametrize("calendar", [False, True])
def test_route_setup_model_over_the_variable_budget_runs_with_one_worker(monkeypatch, calendar):
    p = _problem(route=2, setup=True, calendar=calendar)
    _limit_between_estimates(monkeypatch, p)
    seen = _record_workers(monkeypatch)
    meta = _solve(p, workers=2).metadata
    check = meta["model_size_check"]
    assert meta["solution_source"] == "CP_SAT_SEARCH"
    assert check["exceeds"] is False and check["route_setup_single_worker"]["exceeds"] is False
    assert check["worker_downgrade"] == {"requested": 2, "used": 1}
    assert meta["worker_count"] == 1
    assert seen and set(seen) == {1}  # every solve (both min_tardy_jobs stages) ran with one worker


def test_route_setup_model_over_both_budgets_still_returns_the_plan(monkeypatch):
    import qit_solver.scheduling as scheduling
    from qit_solver.cp_sat import _get_cp_model

    p = _problem(route=2, setup=True, calendar=False)
    monkeypatch.setattr(scheduling, "_address_space_limit_mib", lambda: 100.0)

    def must_not_solve(self, model, *args, **kwargs):
        raise AssertionError("CP-SAT must not run over the size budget")

    monkeypatch.setattr(_get_cp_model().CpSolver, "Solve", must_not_solve)
    meta = _solve(p).metadata
    assert meta["solution_source"] == "WARM_START_PLAN" and meta["warm_start_fallback_reason"] == "MODEL_SIZE_LIMIT"
    assert meta["model_size_check"]["exceeds"] is True
    assert meta["model_size_check"]["route_setup_single_worker"]["exceeds"] is True
    assert "worker_downgrade" not in meta["model_size_check"]


@pytest.mark.parametrize("route,setup", [(1, True), (2, False)])
def test_other_model_classes_get_no_second_check(monkeypatch, route, setup):
    import qit_solver.scheduling as scheduling
    from qit_solver.cp_sat import _get_cp_model

    p = _problem(route=route, setup=setup, calendar=False)
    monkeypatch.setattr(scheduling, "_address_space_limit_mib", lambda: 100.0)
    monkeypatch.setattr(_get_cp_model().CpSolver, "Solve",
                        lambda self, model, *a, **k: pytest.fail("CP-SAT must not run over the size budget"))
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
