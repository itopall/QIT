"""CP-SAT makespan is reported from the schedule, not from the makespan variable.

The model only bounds the makespan variable from below (makespan >= job completion >= operation ends).
A time-limited FEASIBLE solution can leave it above the latest completion; reading it back made the
independent validation fail ("Reported objective (makespan) 203.0 differs from recalculated 202.0",
PR #477 CI). The test makes the solver report a loose objective value deterministically.
"""
from __future__ import annotations

import pytest

from qit_solver.cp_sat import is_ortools_available
from qit_solver.scheduling import parse_scheduling_dict, solve_scheduling_cp_sat, validate_scheduling_candidate
from scripts.gen_430_r4_instances import generate_instance

pytestmark = pytest.mark.skipif(not is_ortools_available(), reason="OR-Tools not installed")


def _loose_objective(monkeypatch):
    from qit_solver.cp_sat import _get_cp_model

    solver_cls = _get_cp_model().CpSolver
    original = solver_cls.ObjectiveValue
    monkeypatch.setattr(solver_cls, "ObjectiveValue", lambda self: original(self) + 7.0)


@pytest.mark.parametrize("calendar", [False, True])
@pytest.mark.parametrize("route,setup", [(1, False), (2, True)])
def test_makespan_is_read_from_the_schedule_when_the_objective_variable_is_loose(monkeypatch, calendar, route, setup):
    p = parse_scheduling_dict(generate_instance(20, 3, setup, route, calendar, 41))
    _loose_objective(monkeypatch)
    candidate = solve_scheduling_cp_sat(p, {"objective": "makespan", "time_limit": 2.0})
    assert candidate.metadata["solution_source"] == "CP_SAT_SEARCH"
    latest = max(job.completion_time for job in candidate.scheduled_jobs)
    assert candidate.reported_makespan == latest and candidate.reported_objective == latest
    assert validate_scheduling_candidate(p, candidate, "makespan").validation_status == "VALID"
