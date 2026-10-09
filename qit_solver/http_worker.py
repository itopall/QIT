"""One request per process. Only this module runs solvers for HTTP requests."""
from __future__ import annotations

import json
import sys

from qit_solver.decision import solve_and_analyze, compare_solvers, scenario
from qit_solver.exceptions import ProblemValidationError, SolutionValidationError, SolverExecutionError
from qit_solver.model import parse_problem_dict
from qit_solver.scheduling import ScheduledJob, SchedulingCandidate, validate_scheduling_candidate
from qit_solver.service import solve
from qit_solver.validator import CandidateAssignment, validate_candidate_solution


def _verify(problem, data):
    if data.get("validation_status") != "VALID":
        raise SolutionValidationError("Invalid service result")
    if problem.problem_type == "constrained_resource_allocation":
        report = validate_candidate_solution(problem, CandidateAssignment(
            data["assignment"], solver_reported_objective=data["objective_value"]))
    else:
        entries = [ScheduledJob(**entry) for entry in data["solution"]]
        report = validate_scheduling_candidate(problem, SchedulingCandidate(
            entries, data["selected_solver"], data.get("solver_status", "SUCCESS"), data["objective_value"]))
    if report.validation_status != "VALID" or report.objective_integrity_status != "MATCH":
        raise SolutionValidationError("Independent validation failed")


def run(request):
    problem = parse_problem_dict(request["problem"])
    kind = request["kind"]
    if kind == "solve":
        data = solve(problem, solver_id=request["solver"], quantum_config=request["quantum"]).to_dict()
        _verify(problem, data)
        return data
    if kind == "decision_solve":
        data = solve_and_analyze(problem, request["solver"])
        _verify(problem, data["result"])
        return data
    if kind == "decision_compare":
        data = compare_solvers(problem)
        if data["winner_solver"] is None or data["best_valid_objective"] is None:
            raise SolutionValidationError("No validated comparison winner")
        return data
    if kind == "decision_scenario":
        data = scenario(problem, request["operation"], request["solver"])
        _verify(problem, data["baseline"]["result"])
        if data["scenario"] is not None:
            _verify(parse_problem_dict(data["scenario_problem"]), data["scenario"]["result"])
        return data
    raise ValueError("Unknown operation")


def main():
    try:
        result = run(json.load(sys.stdin))
        output = {"status": "ok", "result": result}
    except MemoryError:
        output = {"status": "error", "kind": "resource_limit"}
    except SolutionValidationError:
        output = {"status": "error", "kind": "validation_failed"}
    except SolverExecutionError as exc:
        msg = str(exc)
        if msg.startswith('NO_FEASIBLE_SCHEDULE'):
            kind = 'no_feasible_schedule'
        elif msg.startswith('HEURISTIC_NO_SCHEDULE'):
            kind = 'heuristic_no_schedule'
        elif "safety guard" in msg or "safety bound" in msg:
            kind = "safety_bound"
        elif "Unsupported capability" in msg or "capability limit" in msg or "Unsupported problem type" in msg:
            kind = "unsupported_capability"
        else:
            kind = "solver_error"
        output = {"status": "error", "kind": kind}
    except ProblemValidationError:
        output = {"status": "error", "kind": "invalid_problem"}
    except Exception:
        output = {"status": "error", "kind": "crash"}
    sys.stdout.write(json.dumps(output, allow_nan=False))


if __name__ == "__main__":
    main()
