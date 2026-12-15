"""#475: route + setup models that pass the first size check get a multi-worker check.

The first check charges 150 MiB per extra worker, but in this class a second worker about doubles the
peak address space. The multi-worker estimate charges every worker the whole single-worker estimate;
when it exceeds the budget, CP-SAT runs with one worker. The first-check rejection path (#460 second
check) is unchanged.
"""
from __future__ import annotations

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


def test_multi_worker_estimate_charges_every_worker_the_single_worker_estimate():
    from qit_solver.scheduling import cp_sat_model_size_check, cp_sat_route_setup_multi_worker_check

    # n=70, m=12, no calendars (R4, seed 42): 25849 variables; first check at 2 workers 864.9 <= 870.4.
    first = cp_sat_model_size_check(25_849, False, 2, 1024.0)
    assert first["exceeds"] is False
    multi = cp_sat_route_setup_multi_worker_check(25_849, False, 2, 1024.0)
    single = cp_sat_model_size_check(25_849, False, 1, 1024.0)["estimated_peak_address_space_mib"]
    assert multi["single_worker_estimate_mib"] == single
    assert multi["estimated_peak_address_space_mib"] == pytest.approx(2 * single, abs=0.1)
    assert multi["budget_mib"] == 870.4 and multi["exceeds"] is True
    assert cp_sat_route_setup_multi_worker_check(25_849, False, 1, 1024.0)["exceeds"] is False
    assert cp_sat_route_setup_multi_worker_check(25_849, False, 2, None)["exceeds"] is False


def _limit_between_first_and_multi(monkeypatch, p) -> None:
    """A limit whose budget admits the first check at 2 workers but not the multi-worker estimate."""
    import qit_solver.scheduling as scheduling

    monkeypatch.setattr(scheduling, "_address_space_limit_mib", lambda: None)
    check = _solve(p, 2).metadata["model_size_check"]
    first = check["estimated_peak_address_space_mib"]  # first check at 2 workers
    upper = 2 * (first - scheduling.CP_SAT_VM_PER_WORKER_MIB)  # 2 x the single-worker first-check estimate
    assert first < upper
    limit = (first + upper) / 2.0 / scheduling.CP_SAT_VM_SAFETY_FRACTION
    monkeypatch.setattr(scheduling, "_address_space_limit_mib", lambda: limit)


@pytest.mark.parametrize("calendar", [False, True])
def test_route_setup_model_over_the_multi_worker_estimate_runs_with_one_worker(monkeypatch, calendar):
    p = _problem(route=2, setup=True, calendar=calendar)
    _limit_between_first_and_multi(monkeypatch, p)
    seen = _record_workers(monkeypatch)
    meta = _solve(p, workers=2).metadata
    check = meta["model_size_check"]
    assert meta["solution_source"] == "CP_SAT_SEARCH"
    assert check["exceeds"] is False
    assert check["route_setup_multi_worker"]["exceeds"] is True
    assert check["worker_downgrade"] == {"requested": 2, "used": 1}
    assert "route_setup_single_worker" not in check  # the #460 second check is not reached
    assert meta["worker_count"] == 1
    assert seen and set(seen) == {1}  # both min_tardy_jobs stages ran with one worker


def test_route_setup_model_within_the_multi_worker_estimate_keeps_two_workers(monkeypatch):
    import qit_solver.scheduling as scheduling

    p = _problem(route=2, setup=True, calendar=False)
    monkeypatch.setattr(scheduling, "_address_space_limit_mib", lambda: 1024.0)
    seen = _record_workers(monkeypatch)
    meta = _solve(p, workers=2).metadata
    check = meta["model_size_check"]
    assert check["exceeds"] is False and check["route_setup_multi_worker"]["exceeds"] is False
    assert "worker_downgrade" not in check
    assert meta["worker_count"] == 2 and set(seen) == {2}


def test_one_requested_worker_gets_no_multi_worker_check(monkeypatch):
    import qit_solver.scheduling as scheduling

    p = _problem(route=2, setup=True, calendar=False)
    monkeypatch.setattr(scheduling, "_address_space_limit_mib", lambda: 1024.0)
    meta = _solve(p, workers=1).metadata
    assert "route_setup_multi_worker" not in meta["model_size_check"]
    assert "worker_downgrade" not in meta["model_size_check"]


@pytest.mark.parametrize("route,setup", [(1, True), (2, False)])
def test_other_model_classes_get_no_multi_worker_check(monkeypatch, route, setup):
    import qit_solver.scheduling as scheduling

    p = _problem(route=route, setup=setup, calendar=False)
    monkeypatch.setattr(scheduling, "_address_space_limit_mib", lambda: 1024.0)
    meta = _solve(p, workers=2).metadata
    assert "route_setup_multi_worker" not in meta["model_size_check"]
    assert meta["worker_count"] == 2


def test_first_check_rejection_keeps_the_460_path(monkeypatch):
    import qit_solver.scheduling as scheduling
    from qit_solver.cp_sat import _get_cp_model

    p = _problem(route=2, setup=True, calendar=False)
    monkeypatch.setattr(scheduling, "_address_space_limit_mib", lambda: 100.0)
    monkeypatch.setattr(_get_cp_model().CpSolver, "Solve",
                        lambda self, model, *a, **k: pytest.fail("CP-SAT must not run over the size budget"))
    meta = _solve(p).metadata
    check = meta["model_size_check"]
    assert meta["warm_start_fallback_reason"] == "MODEL_SIZE_LIMIT"
    assert "route_setup_multi_worker" not in check and "route_setup_single_worker" in check
