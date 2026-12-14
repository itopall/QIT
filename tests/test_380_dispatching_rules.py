"""#380: EDD and SPT dispatching-rule baselines for parallel-machine scheduling."""

import copy
import json
import random
from typing import Any, Dict

import pytest

import qit_solver.manufacturing_scenarios as ms
from qit_solver.cp_sat import is_ortools_available
from qit_solver.dispatching import (
    DISPATCHING_SOLVER_IDS,
    dispatch_order,
    solve_scheduling_dispatching,
    solve_scheduling_edd,
    solve_scheduling_spt,
)
from qit_solver.exceptions import ProblemValidationError, SolverExecutionError
from qit_solver.optimality import NO_PROOF, proof_status
from qit_solver.scheduling import (
    SUPPORTED_SCHEDULING_OBJECTIVES,
    parse_scheduling_dict,
    solve_scheduling_cp_sat,
    solve_scheduling_exact,
    validate_scheduling_candidate,
)

RULES = ("EDD", "SPT")


def _problem(problem_id="dispatch", **kwargs):
    data = {"problem_id": problem_id, "problem_type": "parallel_machine_scheduling"}
    data.update(kwargs)
    return parse_scheduling_dict(data)


def _plan(candidate):
    return [(x.job_id, x.machine_id, x.start_time, x.completion_time) for x in candidate.scheduled_jobs]


def _assert_valid(p, candidate, objective):
    report = validate_scheduling_candidate(p, candidate, objective)
    assert report.validation_status == "VALID", report.error_messages
    assert report.objective_integrity_status == "MATCH"
    return report


# --- Hand-computed orders -------------------------------------------------------------------------


def _single_machine():
    # A(p=3, d=10), B(p=2, d=4), C(p=1, d=6) on one machine.
    return _problem(
        "dispatch_single_machine",
        jobs=["A", "B", "C"],
        machines=["M1"],
        processing_times={"A": {"M1": 3}, "B": {"M1": 2}, "C": {"M1": 1}},
        due_dates={"A": 10, "B": 4, "C": 6},
    )


def test_edd_order_by_hand():
    p = _single_machine()
    candidate = solve_scheduling_edd(p, "min_total_tardiness")
    # EDD: B(d=4), C(d=6), A(d=10). No job is late.
    assert candidate.metadata["dispatch_order"] == ["B", "C", "A"]
    assert _plan(candidate) == [("B", "M1", 0, 2), ("C", "M1", 2, 3), ("A", "M1", 3, 6)]
    report = _assert_valid(p, candidate, "min_total_tardiness")
    assert report.recalculated_objective == 0
    assert candidate.metadata["tardy_jobs_count"] == 0


def test_spt_order_by_hand():
    p = _single_machine()
    candidate = solve_scheduling_spt(p, "min_total_tardiness")
    # SPT: C(1), B(2), A(3). B completes at 3 <= 4, A at 6 <= 10: no job is late either.
    assert candidate.metadata["dispatch_order"] == ["C", "B", "A"]
    assert _plan(candidate) == [("C", "M1", 0, 1), ("B", "M1", 1, 3), ("A", "M1", 3, 6)]
    _assert_valid(p, candidate, "min_total_tardiness")


def test_spt_two_machines_eligibility_and_earliest_completion_by_hand():
    p = _problem(
        "dispatch_two_machines",
        jobs=["J1", "J2", "J3"],
        machines=["M1", "M2"],
        processing_times={"J1": {"M1": 4, "M2": 6}, "J2": {"M1": 2}, "J3": {"M1": 3, "M2": 3}},
        job_eligibility={"J1": ["M1", "M2"], "J2": ["M1"], "J3": ["M1", "M2"]},
    )
    candidate = solve_scheduling_spt(p)
    # SPT keys: J2=2 (M1 only), J3=3, J1=min(4, 6)=4.
    # J2 -> M1 [0,2). J3: M1 ends 5, M2 ends 3 -> M2 [0,3). J1: M1 ends 6, M2 ends 9 -> M1 [2,6).
    assert _plan(candidate) == [("J2", "M1", 0, 2), ("J3", "M2", 0, 3), ("J1", "M1", 2, 6)]
    report = _assert_valid(p, candidate, "makespan")
    assert report.recalculated_objective == 6


def test_edd_counterexample_reports_tardy_jobs():
    # Same instance as the min_tardy_jobs counterexample: EDD order A, B, C (A before B by job_id).
    p = _problem(
        "dispatch_tardy_counterexample",
        jobs=["A", "B", "C"],
        machines=["M1"],
        processing_times={"A": {"M1": 1}, "B": {"M1": 1}, "C": {"M1": 2}},
        due_dates={"A": 1, "B": 1, "C": 3},
    )
    candidate = solve_scheduling_edd(p, "min_tardy_jobs")
    # A [0,1) on time, B [1,2) late by 1, C [2,4) late by 1.
    assert _plan(candidate) == [("A", "M1", 0, 1), ("B", "M1", 1, 2), ("C", "M1", 2, 4)]
    report = _assert_valid(p, candidate, "min_tardy_jobs")
    assert report.recalculated_objective == 2
    assert candidate.metadata["tie_breaker_value"] == 2
    assert candidate.metadata["tie_breaker_status"] == "NOT_PROVEN"
    assert candidate.metadata["proven_optimality_scope"] == "none"


def test_ties_are_broken_by_job_id_regardless_of_input_order():
    kwargs = dict(
        machines=["M1"],
        processing_times={"X": {"M1": 2}, "Y": {"M1": 2}, "Z": {"M1": 2}},
        due_dates={"X": 5, "Y": 5, "Z": 5},
    )
    forward = _problem("dispatch_ties", jobs=["X", "Y", "Z"], **kwargs)
    backward = _problem("dispatch_ties", jobs=["Z", "Y", "X"], **kwargs)
    for rule in RULES:
        assert dispatch_order(forward, rule) == ["X", "Y", "Z"]
        assert dispatch_order(backward, rule) == ["X", "Y", "Z"]
        assert _plan(solve_scheduling_dispatching(forward, rule)) == _plan(solve_scheduling_dispatching(backward, rule))


def test_machine_ties_choose_lowest_machine_id():
    p = _problem(
        "dispatch_machine_tie",
        jobs=["A"],
        machines=["M2", "M1"],
        processing_times={"A": {"M1": 3, "M2": 3}},
    )
    assert _plan(solve_scheduling_spt(p)) == [("A", "M1", 0, 3)]


def test_release_times_are_respected_without_reordering():
    # EDD puts A first; it waits for its release time and B follows it (static list, no gap filling).
    p = _problem(
        "dispatch_release",
        jobs=["A", "B"],
        machines=["M1"],
        processing_times={"A": {"M1": 2}, "B": {"M1": 3}},
        release_times={"A": 5, "B": 0},
        due_dates={"A": 7, "B": 10},
    )
    candidate = solve_scheduling_edd(p, "min_tardy_jobs")
    assert _plan(candidate) == [("A", "M1", 5, 7), ("B", "M1", 7, 10)]
    report = _assert_valid(p, candidate, "min_tardy_jobs")
    assert report.recalculated_objective == 0


def test_sequence_dependent_and_initial_setup_by_hand():
    p = _problem(
        "dispatch_setup",
        jobs=["A", "B"],
        machines=["M1"],
        processing_times={"A": {"M1": 2.0}, "B": {"M1": 5.0}},
        setup_families={"A": "F1", "B": "F2"},
        initial_setup_times={"F1": 1.0, "F2": 2.0},
        setup_times={"F1": {"F2": 3.0}, "F2": {"F1": 4.0}},
    )
    candidate = solve_scheduling_spt(p)
    # SPT: A then B. A: initial setup 1 -> [1,3). B: setup F1->F2 = 3 -> [6,11).
    assert _plan(candidate) == [("A", "M1", 1.0, 3.0), ("B", "M1", 6.0, 11.0)]
    assert [x.setup_time for x in candidate.scheduled_jobs] == [1.0, 3.0]
    report = _assert_valid(p, candidate, "makespan")
    assert report.metrics["total_setup_time"] == 4.0


def test_calendar_maintenance_and_setup_by_hand():
    p = _problem(
        "dispatch_calendar",
        jobs=["A", "B", "C"],
        machines=["M1"],
        processing_times={"A": {"M1": 2}, "B": {"M1": 3}, "C": {"M1": 4}},
        setup_families={"A": "F1", "B": "F1", "C": "F2"},
        initial_setup_times={"F1": 0, "F2": 0},
        setup_times={"F1": {"F1": 0, "F2": 2}, "F2": {"F1": 2, "F2": 0}},
        machine_calendars={"M1": {"available": [[0, 10], [12, 30]], "maintenance": [[3, 5]]}},
        horizon=30,
        time_unit="minute",
    )
    candidate = solve_scheduling_spt(p)
    # Free windows: [0,3), [5,10), [12,30).
    # A [0,2). B (no setup) needs 3: [2,5) hits maintenance -> [5,8).
    # C needs setup 2 + 4 = 6 in one window: [8,14) does not fit [5,10) -> block [12,18), C [14,18).
    assert _plan(candidate) == [("A", "M1", 0, 2), ("B", "M1", 5, 8), ("C", "M1", 14, 18)]
    _assert_valid(p, candidate, "makespan")


# --- Fail-closed behaviour ------------------------------------------------------------------------


def test_multi_operation_routes_are_dispatched_at_operation_level():
    # #430: routes are no longer rejected; every operation is placed after its predecessors.
    p = ms.load_scenario_problem("mfg_scenario_b_multi_op_routing")
    for rule in ("SPT",) if not p.due_dates else RULES:
        candidate = solve_scheduling_dispatching(p, rule)
        _assert_valid(p, candidate, "makespan")
        assert candidate.metadata["route_level"] == "operation"
        assert {x.operation_id for x in candidate.scheduled_jobs} == {op.operation_id for op in p.get_operations()}


def test_edd_requires_all_due_dates():
    p = _problem(
        "dispatch_missing_due",
        jobs=["A", "B"],
        machines=["M1"],
        processing_times={"A": {"M1": 1}, "B": {"M1": 1}},
        due_dates={"A": 3},
    )
    with pytest.raises(ProblemValidationError, match="missing: \\['B'\\]"):
        solve_scheduling_edd(p)


def test_due_date_objectives_require_due_dates():
    p = _problem("dispatch_no_due", jobs=["A"], machines=["M1"], processing_times={"A": {"M1": 1}})
    for objective in ("min_total_tardiness", "min_weighted_tardiness", "min_tardy_jobs"):
        with pytest.raises(ProblemValidationError, match="requires due dates"):
            solve_scheduling_spt(p, objective)


def test_unknown_rule_and_objective_are_rejected():
    p = _single_machine()
    with pytest.raises(SolverExecutionError, match="Unsupported dispatching rule"):
        solve_scheduling_dispatching(p, "LPT")
    with pytest.raises(SolverExecutionError, match="Unsupported scheduling objective"):
        solve_scheduling_dispatching(p, "EDD", "max_lateness")


# --- Manufacturing scenarios ----------------------------------------------------------------------


def _scenario_with_due_dates(scenario_id):
    """Scenario problem; when it has no due dates, add synthetic ones so that EDD can run."""
    data = copy.deepcopy(ms.load_scenario(scenario_id))
    if not data.get("due_dates"):
        integer = data.get("machine_calendars") is not None
        data["due_dates"] = {
            j: (100 * (i + 1) if integer else 100.0 * (i + 1)) for i, j in enumerate(sorted(data["jobs"]))
        }
    return parse_scheduling_dict(data)


SCENARIOS = {s["id"]: s for s in ms.list_scenarios()}


@pytest.mark.parametrize("scenario_id", sorted(SCENARIOS))
@pytest.mark.parametrize("rule", RULES)
def test_every_manufacturing_scenario(scenario_id, rule):
    entry = SCENARIOS[scenario_id]
    if entry["expected_status"] == "INVALID":
        with pytest.raises(ProblemValidationError):
            ms.load_scenario_problem(scenario_id)
        return
    p = _scenario_with_due_dates(scenario_id)
    if entry["expected_status"] == "INFEASIBLE":
        with pytest.raises(SolverExecutionError, match="DISPATCHING_NO_SCHEDULE"):
            solve_scheduling_dispatching(p, rule)
        # The rule's failure is not a proof; the exact search is the one that proves infeasibility.
        with pytest.raises(SolverExecutionError, match=entry["expected_error"]):
            solve_scheduling_exact(p)
        return
    for objective in SUPPORTED_SCHEDULING_OBJECTIVES:
        candidate = solve_scheduling_dispatching(p, rule, objective)
        report = _assert_valid(p, candidate, objective)
        assert candidate.reported_objective == report.recalculated_objective
        assert candidate.metadata["tardy_jobs_count"] == report.metrics["tardy_jobs_count"]
        assert candidate.metadata["total_tardiness"] == report.metrics["total_tardiness"]
        assert candidate.metadata["makespan"] == report.metrics["makespan"]


def test_scenarios_without_due_dates_run_spt_unchanged():
    for scenario_id in ("mfg_scenario_a_shift_maintenance", "mfg_scenario_c_asymmetric_setup"):
        p = ms.load_scenario_problem(scenario_id)
        candidate = solve_scheduling_spt(p)
        _assert_valid(p, candidate, "makespan")
        assert candidate.metadata["tardy_jobs_count"] is None
        with pytest.raises(ProblemValidationError, match="EDD dispatching requires due dates"):
            solve_scheduling_edd(p)


# --- Anti-elevation and determinism ---------------------------------------------------------------


@pytest.mark.parametrize("rule", RULES)
@pytest.mark.parametrize("objective", SUPPORTED_SCHEDULING_OBJECTIVES)
def test_no_optimality_claim(rule, objective):
    p = ms.load_scenario_problem("mfg_scenario_d_due_dates_priority")
    candidate = solve_scheduling_dispatching(p, rule, objective)
    report = _assert_valid(p, candidate, objective)
    assert candidate.solver_id == DISPATCHING_SOLVER_IDS[rule]
    assert candidate.solver_status == "SUCCESS"
    assert candidate.metadata["proof_status"] == NO_PROOF == "NONE"
    assert candidate.metadata["optimality_claim"] is False
    assert proof_status(p, candidate, report) == NO_PROOF


@pytest.mark.parametrize("rule", RULES)
def test_two_runs_give_the_same_plan(rule):
    for scenario_id in ("mfg_scenario_a_shift_maintenance", "mfg_scenario_c_asymmetric_setup",
                        "mfg_scenario_d_due_dates_priority"):
        p = _scenario_with_due_dates(scenario_id)
        first = solve_scheduling_dispatching(p, rule, "min_tardy_jobs")
        second = solve_scheduling_dispatching(_scenario_with_due_dates(scenario_id), rule, "min_tardy_jobs")
        assert [x.to_dict() for x in first.scheduled_jobs] == [x.to_dict() for x in second.scheduled_jobs]
        assert json.dumps(first.metadata, sort_keys=True) == json.dumps(second.metadata, sort_keys=True)


# --- Random instances: validity and CP-SAT comparison ---------------------------------------------


def _random_problem(seed, calendar):
    rng = random.Random(seed)
    jobs = [f"J{i}" for i in range(rng.randint(3, 6))]
    machines = [f"M{i}" for i in range(rng.randint(1, 3))]
    processing = {j: {m: rng.randint(1, 8) for m in machines} for j in jobs}
    eligibility = {j: [m for m in machines if rng.random() < 0.7] or [rng.choice(machines)] for j in jobs}
    families = ["F1", "F2"]
    data: Dict[str, Any] = dict(
        jobs=jobs,
        machines=machines,
        processing_times=processing,
        job_eligibility=eligibility,
        release_times={j: rng.randint(0, 6) for j in jobs},
        due_dates={j: rng.randint(3, 25) for j in jobs},
        priority_weights={j: rng.randint(1, 3) for j in jobs},
        setup_families={j: rng.choice(families) for j in jobs},
        initial_setup_times={f: rng.randint(0, 2) for f in families},
        setup_times={a: {b: (0 if a == b else rng.randint(1, 3)) for b in families} for a in families},
    )
    if calendar:
        data["machine_calendars"] = {
            m: {"available": [[0, 40], [45, 200]], "maintenance": [[rng.randint(5, 30), rng.randint(31, 38)]]}
            for m in machines
        }
        data["horizon"] = 200
        data["time_unit"] = "minute"
    return _problem(f"dispatch_random_{seed}_{int(calendar)}", **data)


@pytest.mark.parametrize("calendar", [False, True])
def test_random_instances_are_valid_for_every_objective(calendar):
    for seed in range(25):
        p = _random_problem(seed, calendar)
        for rule in RULES:
            for objective in SUPPORTED_SCHEDULING_OBJECTIVES:
                _assert_valid(p, solve_scheduling_dispatching(p, rule, objective), objective)


@pytest.mark.skipif(not is_ortools_available(), reason="OR-Tools is not installed")
def test_cp_sat_min_tardy_jobs_is_no_worse_than_edd_and_spt():
    cfg = {"objective": "min_tardy_jobs", "num_workers": 1, "random_seed": 0, "time_limit": 10.0}
    problems = [_random_problem(seed, calendar) for seed in range(8) for calendar in (False, True)]
    problems.append(ms.load_scenario_problem("mfg_scenario_d_due_dates_priority"))
    for p in problems:
        cp = solve_scheduling_cp_sat(p, cfg)
        assert cp.solver_status == "OPTIMAL", p.problem_id
        cp_report = _assert_valid(p, cp, "min_tardy_jobs")
        for rule in RULES:
            baseline = _assert_valid(p, solve_scheduling_dispatching(p, rule, "min_tardy_jobs"), "min_tardy_jobs")
            assert cp_report.recalculated_objective <= baseline.recalculated_objective, (p.problem_id, rule)
