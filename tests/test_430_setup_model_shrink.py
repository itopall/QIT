"""#430: the sequence-dependent setup model uses one multiple circuit, not one circuit per machine.

The successor literal now exists once per operation pair instead of once per pair and machine. The
reduction must not change the optimum: results are compared with the exact enumeration solver on
small instances (machine-independent and machine-dependent setups, restricted eligibility), and the
adapter's ``AddMultipleCircuit`` is checked on a hand-sized routes constraint.
"""

from __future__ import annotations

import random
from typing import Any, Dict

import pytest

from qit_solver.cp_sat import is_ortools_available
from qit_solver.scheduling import (
    parse_scheduling_dict,
    solve_scheduling_cp_sat,
    solve_scheduling_exact,
    validate_scheduling_candidate,
)

pytestmark = pytest.mark.skipif(not is_ortools_available(), reason="OR-Tools not installed")

FAMILIES = ("F1", "F2", "F3")


def _instance(seed: int, n: int = 6, m: int = 2, machine_dependent: bool = False) -> Dict[str, Any]:
    rng = random.Random(seed)
    jobs = [f"J{i}" for i in range(1, n + 1)]
    machines = [f"M{i}" for i in range(1, m + 1)]
    processing = {j: {mm: rng.randint(3, 20) for mm in machines} for j in jobs}
    eligibility = {}
    for j in jobs:
        eligible = [mm for mm in machines if rng.random() < 0.8]
        eligibility[j] = eligible or [rng.choice(machines)]

    def matrix() -> Dict[str, Dict[str, int]]:
        return {f: {g: (0 if f == g else rng.randint(1, 9)) for g in FAMILIES} for f in FAMILIES}

    data: Dict[str, Any] = {
        "problem_id": f"shrink_{seed}_{int(machine_dependent)}",
        "problem_type": "parallel_machine_scheduling",
        "jobs": jobs,
        "machines": machines,
        "processing_times": processing,
        "job_eligibility": eligibility,
        "setup_families": {j: rng.choice(FAMILIES) for j in jobs},
        "setup_times": {mm: matrix() for mm in machines} if machine_dependent else matrix(),
        "initial_setup_times": {f: rng.randint(0, 4) for f in FAMILIES},
        "due_dates": {j: rng.randint(10, 45) for j in jobs},
    }
    return data


@pytest.mark.parametrize("machine_dependent", [False, True])
@pytest.mark.parametrize("objective", ["makespan", "min_total_tardiness"])
@pytest.mark.parametrize("warm_start", [True, False])
def test_multiple_circuit_model_matches_the_exact_optimum(machine_dependent, objective, warm_start):
    for seed in range(1, 5):
        p = parse_scheduling_dict(_instance(seed, machine_dependent=machine_dependent))
        exact = solve_scheduling_exact(p, objective=objective)
        candidate = solve_scheduling_cp_sat(
            p, {"objective": objective, "time_limit": 20.0, "warm_start": warm_start}
        )
        report = validate_scheduling_candidate(p, candidate, objective)
        assert report.validation_status == "VALID", report.error_messages
        assert candidate.metadata["solver_status"] == "OPTIMAL"
        assert candidate.reported_objective == pytest.approx(exact.reported_objective)


def test_each_machine_forms_one_sequence_with_setups_between_neighbours():
    # Many jobs on few machines: a second route on one machine would skip a setup and the
    # validator (which recomputes every setup from the sequence) would reject the plan.
    p = parse_scheduling_dict(_instance(7, n=14, m=2))
    candidate = solve_scheduling_cp_sat(p, {"objective": "makespan", "time_limit": 5.0})
    report = validate_scheduling_candidate(p, candidate, "makespan")
    assert report.validation_status == "VALID", report.error_messages


def test_multiple_circuit_adapter_allows_several_routes_from_the_depot():
    from qit_solver import _cp_sat_lite as lite

    model = lite.CpModel()
    # Nodes 1..3; node 0 is the depot. Two routes are possible: 0-1-2-0 and 0-3-0.
    lits = {key: model.NewBoolVar(f"arc_{key[0]}_{key[1]}") for key in
            [(0, 1), (1, 2), (2, 0), (0, 3), (3, 0), (0, 2), (1, 0), (2, 3), (3, 1), (1, 3), (3, 2), (0, 0)]
            if key != (0, 0)}
    model.AddMultipleCircuit([(t, h, lit) for (t, h), lit in lits.items()])
    model.Add(lits[(0, 3)] == 1)
    model.Add(lits[(3, 0)] == 1)
    solver = lite.CpSolver()
    status = solver.Solve(model)
    assert status in (lite.OPTIMAL, lite.FEASIBLE)
    chosen = {key for key, lit in lits.items() if solver.Value(lit)}
    assert (0, 3) in chosen and (3, 0) in chosen
    assert sum(1 for t, _ in chosen if t == 0) >= 2  # the depot opens several routes

    with pytest.raises(ValueError):
        lite.CpModel().AddMultipleCircuit([])
