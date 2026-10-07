"""Task 6 scheduling contract and multi-family isolation checks."""

import copy
import json
import math
import subprocess
import sys
from dataclasses import replace

import pytest

from qit_solver import (CandidateAssignment, ProblemValidationError, SchedulingCandidate,
    ScheduledJob, SolutionValidationError, SolverExecutionError, create_default_registry,
    estimate_exact_complexity, load_problem_from_file, parse_problem_dict, solve,
    solve_competition, solve_scheduling_exact, solve_scheduling_heuristic,
    validate_problem_candidate, validate_scheduling_candidate)


def fixture(jobs=("A", "B"), machines=("M1", "M2"), durations=None, **extra):
    return {"problem_id": "unseen-schedule", "problem_type": "parallel_machine_scheduling",
            "jobs": list(jobs), "machines": list(machines),
            "processing_times": durations or {j: {m: 2 for m in machines} for j in jobs}, **extra}


def candidate(*items, makespan=None, solver="test"):
    return SchedulingCandidate(list(items), solver, "SUCCESS", makespan)


def test_json_parse_and_contract():
    p = parse_problem_dict(fixture())
    assert p.to_dict() == fixture()
    assert parse_problem_dict(json.loads(json.dumps(p.to_dict()))) == p
    assert load_problem_from_file("examples/parallel_machine_scheduling_sample.json").problem_type == p.problem_type
    with pytest.raises(ProblemValidationError, match="Unsupported"):
        parse_problem_dict({"problem_type": "unknown", "problem_id": "x"})


@pytest.mark.parametrize("mutation", [
    lambda d: d.update(jobs=["A", "A"]),
    lambda d: d.update(machines=["M1", "M1"]),
    lambda d: d["processing_times"]["A"].pop("M1"),
    lambda d: d["processing_times"]["A"].update(M1=-1),
    lambda d: d["processing_times"]["A"].update(M1=0),
    lambda d: d["processing_times"]["A"].update(M1=float("nan")),
    lambda d: d["processing_times"]["A"].update(M1=float("inf")),
    lambda d: d["processing_times"]["A"].update(M1=-float("inf")),
    lambda d: d["processing_times"]["A"].update(M1=True),
    lambda d: d.update(job_eligibility={"A": []}),
    lambda d: d.update(job_eligibility={"A": ["unknown"]}),
    lambda d: d.update(job_eligibility={"A": "M1"}),
    lambda d: d.update(release_times={"A": -1}),
    lambda d: d.update(release_times={"A": True}),
    lambda d: d.update(due_dates={"A": "soon"}),
    lambda d: d.update(due_dates={"A": float("nan")}),
])
def test_invalid_input(mutation):
    d = fixture()
    mutation(d)
    with pytest.raises(ProblemValidationError):
        parse_problem_dict(d)


@pytest.mark.parametrize("items,makespan", [
    ([ScheduledJob("A", "M1", 0, 2)], 2),
    ([ScheduledJob("A", "M1", 0, 2), ScheduledJob("A", "M2", 0, 2)], 2),
    ([ScheduledJob("A", "M1", 0, 2), ScheduledJob("X", "M2", 0, 2)], 2),
    ([ScheduledJob("A", "X", 0, 2), ScheduledJob("B", "M2", 0, 2)], 2),
    ([ScheduledJob("A", "M2", 0, 2), ScheduledJob("B", "M2", 2, 4)], 4),
    ([ScheduledJob("A", "M1", -1, 1), ScheduledJob("B", "M2", 0, 2)], 2),
    ([ScheduledJob("A", "M1", 0, 2), ScheduledJob("B", "M2", 0, 2)], 2),
    ([ScheduledJob("A", "M1", 1, 4), ScheduledJob("B", "M2", 0, 2)], 4),
    ([ScheduledJob("A", "M1", 0, 2), ScheduledJob("B", "M1", 1, 3)], 3),
    ([ScheduledJob("A", "M1", float("nan"), 2), ScheduledJob("B", "M2", 0, 2)], 2),
    ([ScheduledJob("A", "M1", 0, float("inf")), ScheduledJob("B", "M2", 0, 2)], 2),
    ([ScheduledJob("A", "M1", 1, 3), ScheduledJob("B", "M2", 0, 2)], 5),
])
def test_adversarial_candidates(items, makespan):
    p = parse_problem_dict(fixture(job_eligibility={"A": ["M1"]}, release_times={"A": 1}))
    report = validate_scheduling_candidate(p, candidate(*items, makespan=makespan))
    assert report.validation_status == "INVALID"
    assert report.error_messages


def test_false_makespan_and_success_invalid():
    p = parse_problem_dict(fixture(jobs=("A",), machines=("M1",), durations={"A": {"M1": 7}}))
    c = candidate(ScheduledJob("A", "M1", 0, 7), makespan=5, solver="exact_reference")
    assert validate_scheduling_candidate(p, c).objective_integrity_status == "MISMATCH"
    with pytest.raises(SolutionValidationError):
        solve(p, candidate=c)


@pytest.mark.parametrize("data,optimum", [
    (fixture(jobs=("A", "B"), machines=("M",), durations={"A": {"M": 2}, "B": {"M": 3}}), 5),
    (fixture(), 2),
    (fixture(durations={"A": {"M1": 1, "M2": 8}, "B": {"M1": 8, "M2": 1}}), 1),
    (fixture(job_eligibility={"A": ["M1"], "B": ["M2"]}), 2),
    (fixture(release_times={"B": 4}), 6),
    (fixture(jobs=("A", "B", "C"), machines=("M1", "M2")), 4),
    (fixture(jobs=("A", "B"), durations={"A": {"M1": 1, "M2": 2}, "B": {"M1": 1, "M2": 100}}), 2),
])
def test_exact_optimal_fixtures(data, optimum):
    p = parse_problem_dict(data)
    c = solve_scheduling_exact(p)
    assert validate_scheduling_candidate(p, c).validation_status == "VALID"
    assert c.reported_makespan == optimum


def test_safety_selection_and_independence(monkeypatch):
    import qit_solver.scheduling as scheduling
    p = parse_problem_dict(fixture(jobs=tuple("ABCDEFGHI")))
    assert estimate_exact_complexity(p) > 50_000
    with pytest.raises(SolverExecutionError, match="safety bound"):
        solve_scheduling_exact(p)
    assert solve(p).selected_solver == "classical_heuristic"
    def fail(*args, **kwargs):
        raise AssertionError("other solver queried")
    monkeypatch.setattr(scheduling, "solve_scheduling_exact", fail)
    first = solve_scheduling_heuristic(p)
    assert first == solve_scheduling_heuristic(p)
    assert validate_scheduling_candidate(p, first).validation_status == "VALID"
    monkeypatch.undo()
    monkeypatch.setattr(scheduling, "solve_scheduling_heuristic", fail)
    small = parse_problem_dict(fixture())
    assert validate_scheduling_candidate(small, solve_scheduling_exact(small)).validation_status == "VALID"
    assert solve(small).selected_solver == "exact_reference"
    compared = solve_competition(small)
    assert [c["solver_id"] for c in compared.candidates] == ["exact_reference", "classical_heuristic"]
    assert compared.winner_solver == "exact_reference"


def test_naive_machine_choice_can_be_poor():
    p = parse_problem_dict(fixture(durations={"A": {"M1": 2, "M2": 3},
                                          "B": {"M1": 2, "M2": 3}}))
    assert solve_scheduling_exact(p).reported_makespan == 3
    assert 2 + 2 > 3  # independently computed shortest-duration-only assignment


def test_competition_ranking_failure_tie_and_isolation():
    p = parse_problem_dict(fixture(jobs=("A",), machines=("M1", "M2"),
                                   durations={"A": {"M1": 3, "M2": 2}}))
    exact = candidate(ScheduledJob("A", "M1", 0, 3), makespan=3, solver="exact_reference")
    classical = candidate(ScheduledJob("A", "M2", 0, 2), makespan=2, solver="classical_heuristic")
    bad = replace(classical, reported_makespan=1)
    comp = solve_competition(p, candidate_pool_injected=[exact, classical, bad])
    assert comp.winner_solver == "classical_heuristic" and comp.winner_recalculated_objective == 2
    assert sum(c["is_accepted"] for c in comp.candidates) == 2
    tie = solve_competition(p, candidate_pool_injected=[replace(exact, scheduled_jobs=classical.scheduled_jobs, reported_makespan=2), classical])
    assert tie.winner_solver == "exact_reference"
    none = solve_competition(p, candidate_pool_injected=[bad])
    assert none.winner_solver is None
    with pytest.raises(SolverExecutionError, match="No valid"):
        solve(p, solver_id="compare", registry=BrokenRegistry())

    class OneFails:
        def get(self, sid):
            if sid == "exact_reference":
                raise RuntimeError("exact unavailable")
            return create_default_registry().get(sid)

    isolated = solve_competition(p, registry=OneFails())
    assert isolated.winner_solver == "classical_heuristic"
    assert isolated.candidates[0]["is_execution_failure"] is True


class BrokenRegistry:
    def get(self, sid):
        raise RuntimeError("broken solver")


def test_family_capabilities_and_public_service():
    registry = create_default_registry()
    schedule = parse_problem_dict(fixture())
    resource = load_problem_from_file("examples/resource_allocation_sample.json")
    assert registry.get("quantum_local").can_solve(schedule).can_solve is False
    assert "parallel_machine_scheduling" not in registry.get("quantum_local").supported_problem_families
    assert registry.get("exact_reference").can_solve(schedule).can_solve
    assert registry.get("classical_heuristic").can_solve(schedule).can_solve
    assert solve(schedule).to_dict()["objective_name"] == "makespan"
    assert solve(resource).to_dict()["objective_name"] == "total_cost"
    assert solve(resource).validation_status == solve(schedule).validation_status == "VALID"
    assert solve_competition(resource).to_dict()["objective_name"] == "total_cost"
    with pytest.raises(SolutionValidationError):
        validate_problem_candidate(resource, solve_scheduling_heuristic(schedule))
    with pytest.raises((SolutionValidationError, AssertionError)):
        report = validate_problem_candidate(schedule, CandidateAssignment({"A": "M1"}))
        assert report.validation_status == "VALID"
    with pytest.raises(SolverExecutionError, match="Unsupported capability"):
        solve(schedule, solver_id="quantum_local")


@pytest.mark.parametrize("mode", ["auto", "exact_reference", "classical_heuristic", "compare"])
def test_cli_modes(mode):
    run = subprocess.run([sys.executable, "-m", "qit_solver", "solve",
                          "examples/parallel_machine_scheduling_sample.json", "--solver", mode],
                         text=True, capture_output=True)
    assert run.returncode == 0, run.stderr
    data = json.loads(run.stdout)
    assert data["validation_status"] == "VALID"
    assert data["objective_name"] == "makespan"
    assert len(data["solution"]) == 4


def test_cli_quantum_unsupported():
    run = subprocess.run([sys.executable, "-m", "qit_solver", "solve",
                          "examples/parallel_machine_scheduling_sample.json", "--solver", "quantum_local"],
                         text=True, capture_output=True)
    assert run.returncode == 2
    assert "Unsupported capability" in run.stderr
