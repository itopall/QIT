"""Exact classical reference solver for Constrained Resource Allocation."""

from __future__ import annotations

import itertools
from typing import Dict, List, Optional, Tuple

from qit_solver.exceptions import InfeasibleAllocationError, SolverExecutionError
from qit_solver.model import ResourceAllocationProblem
from qit_solver.validator import CandidateAssignment

EXACT_REFERENCE_SOLVER_ID = "exact_reference"


def solve_exact_reference(problem: ResourceAllocationProblem) -> CandidateAssignment:
    """Find the exact global optimum via deterministic exhaustive enumeration.

    - Enumerates all combinations of eligible options across tasks.
    - Honors hard resource capacities.
    - Supports DROP option when enabled.
    - Minimizes total objective (assignment costs + drop penalties).
    - Deterministic tie-breaking:
      When multiple feasible assignments achieve the identical minimum objective,
      the chosen assignment is the lexicographically smallest assignment tuple
      ordered by problem.tasks sequence and option string representation.

    Returns:
        CandidateAssignment containing the optimal assignment and solver-reported objective.

    Raises:
        SolverExecutionError: If no feasible assignment exists.
    """
    tasks = problem.tasks
    num_tasks = len(tasks)

    # Prepare eligible options per task in deterministic sorted order
    candidate_options_per_task: List[List[str]] = []
    for t in tasks:
        opts = sorted(problem.get_eligible_options(t))
        candidate_options_per_task.append(opts)

    capacities = problem.capacities
    resources = set(problem.resources)

    best_objective: Optional[float] = None
    best_assignment: Optional[Tuple[str, ...]] = None

    # Exhaustive enumeration over Cartesian product of per-task eligible options
    # itertools.product preserves the sorted order of candidate_options_per_task
    for option_tuple in itertools.product(*candidate_options_per_task):
        # 1. Capacity check
        usage: Dict[str, int] = {r: 0 for r in resources}
        violates = False
        for opt in option_tuple:
            if opt in usage:
                usage[opt] += 1
                if usage[opt] > capacities[opt]:
                    violates = True
                    break

        if violates:
            continue

        # 2. Objective calculation
        cost = 0.0
        for i in range(num_tasks):
            t = tasks[i]
            opt = option_tuple[i]
            cost += problem.get_cost(t, opt)

        # 3. Deterministic minimization and tie-breaking
        # If strictly better, take it.
        # If equal, take lexicographically smaller tuple.
        if best_objective is None or cost < best_objective:
            best_objective = cost
            best_assignment = option_tuple
        elif cost == best_objective:
            if best_assignment is not None and option_tuple < best_assignment:
                best_assignment = option_tuple

    if best_assignment is None or best_objective is None:
        raise InfeasibleAllocationError(
            f"No feasible assignment found for problem '{problem.problem_id}'."
        )

    assignment_dict = {tasks[i]: best_assignment[i] for i in range(num_tasks)}

    return CandidateAssignment(
        assignment=assignment_dict,
        solver_reported_objective=best_objective,
        solver_id=EXACT_REFERENCE_SOLVER_ID,
        solver_status="OPTIMAL",
        metadata={
            "method": "exhaustive_enumeration",
            "tie_breaking": "lexicographical_ascending",
        },
    )
