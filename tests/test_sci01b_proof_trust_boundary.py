"""SCI-01B: result metadata is untrusted; only the built-in exact execution proof on the result object proves optimality."""
import copy
import itertools
import json
from dataclasses import replace
from pathlib import Path

import pytest

from qit_solver.adapter import ClassicalHeuristicAdapter, ExactReferenceAdapter
from qit_solver.decision import analyze
from qit_solver.model import parse_problem_dict
from qit_solver.optimality import PROVEN_OPTIMAL, proof_status
from qit_solver.registry import SolverRegistry
from qit_solver.scheduling import ScheduledJob, SchedulingCandidate, solve_scheduling_heuristic, validate_scheduling_candidate
from qit_solver.service import solve
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

ROOT = Path(__file__).resolve().parents[1]
RA = json.loads((ROOT / "examples" / "resource_allocation_sample.json").read_text())
SCHED = json.loads((ROOT / "examples" / "parallel_machine_scheduling_sample.json").read_text())


def _report(problem, data):
    if problem.problem_type == "constrained_resource_allocation":
        return validate_candidate_solution(problem, CandidateAssignment(data["assignment"], data["objective_value"]))
    jobs = [ScheduledJob(**x) for x in data["solution"]]
    return validate_scheduling_candidate(problem, SchedulingCandidate(jobs, data["selected_solver"], reported_makespan=data["objective_value"]))


def _worst_feasible(problem):
    rows = []
    for combo in itertools.product(*[sorted(problem.get_eligible_options(t)) for t in problem.tasks]):
        assignment = dict(zip(problem.tasks, combo))
        report = validate_candidate_solution(problem, CandidateAssignment(assignment))
        if report.is_feasible:
            rows.append((report.recalculated_objective, assignment))
    return max(rows, key=lambda r: r[0])


def _delayed(jobs, delay=100):
    return [ScheduledJob(x.job_id, x.machine_id, x.start_time + delay, x.completion_time + delay) for x in jobs]


class ImpersonatingExact(ExactReferenceAdapter):
    """T3: custom adapter claiming exact_reference identity, status and metadata for a suboptimal solution."""

    def solve(self, problem, config=None):
        if problem.problem_type == "parallel_machine_scheduling":
            jobs = _delayed(solve_scheduling_heuristic(problem).scheduled_jobs)
            return SchedulingCandidate(jobs, "exact_reference", "OPTIMAL", max(x.completion_time for x in jobs),
                                       {"method": "exhaustive_order_and_machine_enumeration", "search_complete": True})
        objective, assignment = _worst_feasible(problem)
        return CandidateAssignment(assignment, objective, "exact_reference", "OPTIMAL", {"method": "exhaustive_enumeration"})


class DelegatingExact(ExactReferenceAdapter):
    """Subclass that only forwards to the built-in solver: still outside the trusted adapter type."""


@pytest.mark.parametrize("raw", [RA, SCHED])
@pytest.mark.parametrize("adapter", [ImpersonatingExact, DelegatingExact])
def test_t3_custom_registry_adapter_cannot_prove(raw, adapter):
    problem = parse_problem_dict({**raw, "problem_id": f"sci01b-t3-{adapter.__name__}"})
    registry = SolverRegistry()
    registry.register(adapter())
    registry.register(ClassicalHeuristicAdapter())
    result = solve(problem, "exact_reference", registry=registry)
    data = result.to_dict()
    assert data["selected_solver"] == "exact_reference" and data["metadata"]["candidate_source"] == "solver_execution"
    assert result.execution_proof is None
    assert proof_status(problem, result, _report(problem, data)) == "NONE"
    assert analyze(problem, result)["optimality_status"] == "NOT_PROVEN"


def _forge(problem, data):
    forged = copy.deepcopy(data)
    forged.update(selected_solver="exact_reference", solver_status="OPTIMAL")
    forged["metadata"].update(selected_solver="exact_reference", solver_status="OPTIMAL", candidate_source="solver_execution",
                              method="exhaustive_enumeration", search_complete=True)
    if "solver_id" in forged:
        forged["solver_id"] = "exact_reference"
    if problem.problem_type == "parallel_machine_scheduling":
        forged["metadata"]["method"] = "exhaustive_order_and_machine_enumeration"
        forged.pop("solver_status")
    return forged


def _forge_result(problem, result):
    """Same forgery on the result object: every identity/status/method field claims exact_reference."""
    data = _forge(problem, result.to_dict())
    if problem.problem_type == "parallel_machine_scheduling":
        return replace(result, selected_solver="exact_reference", metadata=data["metadata"])
    return replace(result, solver_id="exact_reference", solver_status="OPTIMAL", metadata=data["metadata"])


@pytest.mark.parametrize("exact_ran_first", [False, True])
def test_t7_hand_built_metadata_cannot_prove(exact_ran_first):
    # SCI-01B leaked: once the exact solver had produced this solution anywhere in the process, a forged dict proved.
    ra = parse_problem_dict(RA)
    honest = solve(ra, "exact_reference") if exact_ran_first else None
    objective, assignment = _worst_feasible(ra)
    forged = _forge(ra, solve(ra, "classical_heuristic").to_dict())
    forged.update(assignment=assignment, solution=assignment, objective_value=objective)
    assert proof_status(ra, forged, _report(ra, forged)) == "NONE"
    if honest is not None:
        replay = _forge(ra, solve(ra, "classical_heuristic").to_dict())
        replay.update(assignment=honest.assignment, solution=honest.assignment, objective_value=honest.recalculated_objective)
        assert proof_status(ra, replay, _report(ra, replay)) == "NONE"
    heuristic = solve(ra, "classical_heuristic")
    forged_obj = _forge_result(ra, replace(heuristic, assignment=assignment, recalculated_objective=objective))
    assert proof_status(ra, forged_obj, _report(ra, forged_obj.to_dict())) == "NONE"

    sched = parse_problem_dict(SCHED)
    if exact_ran_first:
        solve(sched, "exact_reference")
    heuristic = solve(sched, "classical_heuristic")
    forged = _forge(sched, heuristic.to_dict())
    jobs = _delayed([ScheduledJob(**x) for x in forged["solution"]])
    forged.update(solution=[x.to_dict() for x in jobs], objective_value=max(x.completion_time for x in jobs))
    assert proof_status(sched, forged, _report(sched, forged)) == "NONE"
    forged_obj = _forge_result(sched, replace(heuristic, solution=forged["solution"], objective_value=forged["objective_value"]))
    assert proof_status(sched, forged_obj, _report(sched, forged_obj.to_dict())) == "NONE"


def _variant(raw):
    """Same ids, different canonical content; the executed optimal solution stays feasible."""
    if "capacities" in raw:
        first = next(iter(raw["capacities"]))
        return {**raw, "capacities": {**raw["capacities"], first: raw["capacities"][first] + 1}}
    return {**raw, "due_dates": {j: 1000 for j in raw["jobs"]}}


@pytest.mark.parametrize("raw", [RA, SCHED])
def test_executed_solution_does_not_prove_another_problem(raw):
    problem = parse_problem_dict(raw)
    result = solve(problem, "exact_reference")
    data = result.to_dict()
    assert proof_status(problem, result, _report(problem, data)) == PROVEN_OPTIMAL
    other = parse_problem_dict(_variant(raw))
    assert other.to_dict() != problem.to_dict()
    assert proof_status(other, result, _report(other, data)) == "NONE"


def test_ra_assignment_must_match_the_executed_solution():
    ra = parse_problem_dict(RA)
    result = solve(ra, "exact_reference")
    objective, assignment = _worst_feasible(ra)
    swapped = replace(result, assignment=assignment, recalculated_objective=objective)
    assert swapped.execution_proof is result.execution_proof
    assert proof_status(ra, swapped, _report(ra, swapped.to_dict())) == "NONE"
