"""#460: shrunk setup models for routes (one multiple circuit, also with calendars).

The calendar setup model now uses one multiple circuit over all operations instead of one circuit per
machine, and both setup models keep a successor arc on one machine with clauses over the assignment
literals instead of an enforced equality of machine-index variables. The reduction must not change the
feasible schedules or the optimum: on tiny two-stage instances the CP-SAT optimum is compared with a
complete enumeration (every machine assignment and every sequence per machine, each scheduled at its
earliest start, which is optimal for these regular objectives).
"""

from __future__ import annotations

import itertools
import random
from typing import Any, Dict, List, Optional, Tuple

import pytest

from qit_solver.cp_sat import is_ortools_available
from qit_solver.scheduling import (
    _windows,
    parse_scheduling_dict,
    shared_machine_pair_count,
    solve_scheduling_cp_sat,
    validate_scheduling_candidate,
)

pytestmark = pytest.mark.skipif(not is_ortools_available(), reason="OR-Tools not installed")

FAMILIES = ("F1", "F2", "F3")
OBJECTIVES = ["makespan", "min_total_tardiness", "min_weighted_tardiness"]


def _instance(seed: int, calendar: bool, machine_dependent: bool, n: int = 3, m: int = 2) -> Dict[str, Any]:
    rng = random.Random(seed)
    jobs = [f"J{i}" for i in range(1, n + 1)]
    machines = [f"M{i}" for i in range(1, m + 1)]
    ops = []
    for j in jobs:
        for stage in (1, 2):
            eligible = [mm for mm in machines if rng.random() < 0.7] or [rng.choice(machines)]
            ops.append({
                "operation_id": f"{j}-{stage}", "job_id": j,
                "processing_times": {mm: rng.randint(2, 9) for mm in eligible},
                "predecessors": [f"{j}-1"] if stage == 2 else [],
            })

    def matrix() -> Dict[str, Dict[str, int]]:
        return {f: {g: (0 if f == g else rng.randint(1, 6)) for g in FAMILIES} for f in FAMILIES}

    data: Dict[str, Any] = {
        "problem_id": f"shrink460_{seed}_{int(calendar)}_{int(machine_dependent)}",
        "problem_type": "parallel_machine_scheduling",
        "jobs": jobs, "machines": machines, "operations": ops,
        "due_dates": {j: rng.randint(8, 30) for j in jobs},
        "priority_weights": {j: float(rng.randint(1, 3)) for j in jobs},
        "release_times": {j: rng.randint(0, 5) for j in jobs},
        "setup_families": {o["operation_id"]: rng.choice(FAMILIES) for o in ops},
        "setup_times": {mm: matrix() for mm in machines} if machine_dependent else matrix(),
        "initial_setup_times": {f: rng.randint(0, 4) for f in FAMILIES},
    }
    if calendar:
        data["machine_calendars"] = {
            mm: {"available": [[0, 200]], "maintenance": [[rng.randint(5, 12), rng.randint(14, 18)]]}
            for mm in machines}
        data["horizon"] = 200
        data["time_unit"] = "minute"
    return data


def _earliest_start(t: int, setup: int, dur: int, windows: Optional[List[Tuple[int, int]]]) -> Optional[int]:
    """Earliest start >= t whose setup and processing fit one window (no calendar: t itself)."""
    if windows is None:
        return t
    for w0, w1 in windows:
        start = max(t, w0 + setup)
        if start + dur <= w1:
            return start
    return None


def _enumerated_optimum(p, objective: str) -> float:
    ops = p.get_operations()
    ids = [op.operation_id for op in ops]
    by_id = {op.operation_id: op for op in ops}
    windows = None
    if p.machine_calendars is not None:
        windows = {m: [w for w in _windows(p.machine_calendars[m]) if w[1] <= p.horizon] for m in p.machines}
    best = None
    for assignment in itertools.product(*[by_id[o].eligible(p.machines) for o in ids]):
        on = {m: [o for o, mm in zip(ids, assignment) if mm == m] for m in p.machines}
        chosen = dict(zip(ids, assignment))
        for orders in itertools.product(*[list(itertools.permutations(on[m])) for m in p.machines]):
            seq = dict(zip(p.machines, orders))
            prev = {o: (s[k - 1] if k else None) for s in seq.values() for k, o in enumerate(s)}
            end: Dict[str, int] = {}
            feasible = True
            while feasible and len(end) < len(ids):
                progressed = False
                for o in ids:
                    if o in end:
                        continue
                    before = prev[o]
                    preds = by_id[o].predecessors
                    if (before is not None and before not in end) or any(q not in end for q in preds):
                        continue
                    m = chosen[o]
                    fam = p.get_family(o)
                    setup = int(p.get_initial_setup(m, fam) if before is None
                                else p.get_setup_time(m, p.get_family(before), fam))
                    op = by_id[o]
                    rel = int(op.release_time if op.release_time is not None else p.release(op.job_id))
                    t = max([rel] + [end[q] for q in preds]
                            + ([end[before] + setup] if before is not None else [setup if windows is None else 0]))
                    dur = int(op.processing_times[m])
                    start = _earliest_start(t, setup, dur, None if windows is None else windows[m])
                    if start is None:
                        feasible = False
                        break
                    end[o] = start + dur
                    progressed = True
                if not progressed:
                    feasible = False  # machine sequences contradict the routes
            if not feasible:
                continue
            completion = {j: max(end[o] for o in ids if by_id[o].job_id == j) for j in p.jobs}
            if objective == "makespan":
                value = float(max(completion.values()))
            else:
                weight = (lambda j: p.priority_weight(j)) if objective == "min_weighted_tardiness" else (lambda j: 1.0)
                value = sum(weight(j) * max(0, completion[j] - int(p.due_dates[j])) for j in p.jobs)
            if best is None or value < best:
                best = value
    assert best is not None
    return best


@pytest.mark.parametrize("objective", OBJECTIVES)
@pytest.mark.parametrize("machine_dependent", [False, True])
@pytest.mark.parametrize("calendar", [False, True])
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_shrunk_route_setup_model_keeps_the_enumerated_optimum(seed, calendar, machine_dependent, objective):
    p = parse_scheduling_dict(_instance(seed, calendar, machine_dependent))
    expected = _enumerated_optimum(p, objective)
    for warm in (True, False):
        candidate = solve_scheduling_cp_sat(
            p, {"objective": objective, "time_limit": 10.0, "num_workers": 1, "warm_start": warm})
        report = validate_scheduling_candidate(p, candidate, objective)
        assert report.validation_status == "VALID", report.error_messages
        assert candidate.metadata["is_optimal"]
        assert candidate.reported_objective == pytest.approx(expected)


@pytest.mark.parametrize("calendar", [False, True])
def test_three_machine_route_setup_model_keeps_the_enumerated_optimum(calendar):
    # Restricted eligibility on three machines: arcs between operations without a common machine are
    # absent and the same-machine clauses rule out the machines the successor cannot use.
    p = parse_scheduling_dict(_instance(11, calendar, machine_dependent=False, m=3))
    expected = _enumerated_optimum(p, "makespan")
    candidate = solve_scheduling_cp_sat(p, {"objective": "makespan", "time_limit": 10.0, "num_workers": 1})
    assert validate_scheduling_candidate(p, candidate, "makespan").validation_status == "VALID"
    assert candidate.metadata["is_optimal"]
    assert candidate.reported_objective == pytest.approx(expected)


def _successor_literals(monkeypatch, data: Dict[str, Any]) -> int:
    from qit_solver.cp_sat import _get_cp_model

    cp_model = _get_cp_model()
    built: List[Any] = []
    base = cp_model.CpModel

    class Recording(base):  # type: ignore[misc, valid-type]
        def __init__(self) -> None:
            super().__init__()
            built.append(self)

    monkeypatch.setattr(cp_model, "CpModel", Recording)
    p = parse_scheduling_dict(data)
    solve_scheduling_cp_sat(p, {"objective": "makespan", "time_limit": 2.0, "num_workers": 1})
    return sum(1 for var in built[0].Proto().variables if var.name.startswith("succ_"))


@pytest.mark.parametrize("calendar", [False, True])
def test_successor_literals_are_per_pair_not_per_pair_and_machine(monkeypatch, calendar):
    # One successor literal per ordered pair with a common machine: the calendar model's literal
    # count no longer grows with S = sum_m k_m (k_m - 1).
    data = _instance(5, calendar=calendar, machine_dependent=False, n=6, m=3)
    p = parse_scheduling_dict(data)
    ops = p.get_operations()
    eligible = [set(op.eligible(p.machines)) for op in ops]
    pairs = sum(1 for a in range(len(ops)) for b in range(len(ops)) if a != b and eligible[a] & eligible[b])
    assert shared_machine_pair_count([op.eligible(p.machines) for op in ops]) > pairs
    assert _successor_literals(monkeypatch, data) == pairs


def test_warm_start_still_hints_every_variable_of_the_shrunk_models():
    for calendar in (False, True):
        for machine_dependent in (False, True):
            p = parse_scheduling_dict(_instance(7, calendar, machine_dependent, n=6, m=3))
            candidate = solve_scheduling_cp_sat(p, {"objective": "min_total_tardiness", "time_limit": 2.0,
                                                    "num_workers": 1})
            warm = candidate.metadata["warm_start"]
            assert warm["status"] == "APPLIED", (calendar, machine_dependent, warm)
            assert warm["hinted_variables"] == warm["model_variables"]
            assert candidate.reported_objective <= warm["objective_value"] + 1e-9


def test_first_size_check_reads_the_pre_shrink_variable_count(monkeypatch):
    # #460 regression: the shrunk calendar model has far fewer variables, and the variable-count
    # estimate (calibrated on the pre-shrink models) admitted it with two workers, which exhausted
    # the 1 GiB address space on R4 n=100, m=3 tuning instances. The first check therefore reads
    # the pre-shrink count; this model goes on to the single-worker second check, as before.
    import qit_solver.scheduling as scheduling
    from qit_solver.cp_sat import _get_cp_model
    from scripts.gen_430_r4_instances import generate_instance

    cp_model = _get_cp_model()
    seen: List[int] = []

    def no_search(self, model, *args, **kwargs):
        seen.append(self.parameters.num_workers)
        return cp_model.UNKNOWN

    monkeypatch.setattr(cp_model.CpSolver, "Solve", no_search)
    monkeypatch.setattr(scheduling, "_address_space_limit_mib", lambda: 1024.0)
    p = parse_scheduling_dict(generate_instance(100, 3, True, 2, True, 41))
    meta = solve_scheduling_cp_sat(p, {"objective": "min_tardy_jobs", "time_limit": 5.0, "num_workers": 2}).metadata
    check = meta["model_size_check"]
    assert check["pre_shrink_variables"] > 100_000 > check["model_variables"]
    variable_only = scheduling.cp_sat_model_size_check(check["model_variables"], True, 2, 1024.0)
    assert variable_only["exceeds"] is False  # the shrunk count alone would have admitted two workers
    assert check["route_setup_single_worker"]["outside_calibrated_region"] is None
    assert check["worker_downgrade"] == {"requested": 2, "used": 1}
    assert seen and set(seen) == {1}
