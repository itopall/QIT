"""Deterministic solver selector and search-space estimation for QIT Solver."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict

from qit_solver.constants import (
    CLASSICAL_HEURISTIC_SOLVER_ID,
    CP_SAT_SOLVER_ID,
    DEFAULT_EXACT_SEARCH_SPACE_LIMIT,
    EXACT_REFERENCE_SOLVER_ID,
)
from qit_solver.cp_sat import is_ortools_available
from qit_solver.exceptions import SolverExecutionError
from qit_solver.model import ResourceAllocationProblem


def compute_exact_search_space(problem: ResourceAllocationProblem) -> int:
    """Compute the safe estimate of the exact enumeration search space.

    Calculated as the Cartesian product of the number of eligible options for each task:
        product(len(problem.get_eligible_options(task)) for task in problem.tasks)
    """
    if not problem.tasks:
        return 0
    total_space = 1
    for task in problem.tasks:
        eligible_count = len(problem.get_eligible_options(task))
        total_space *= eligible_count
    return total_space


@dataclass(frozen=True)
class SolverDecision:
    """Structured decision returned by the deterministic solver selector."""

    selected_solver: str
    estimated_exact_search_space: int
    configured_threshold: int
    selection_reason: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "selected_solver": self.selected_solver,
            "estimated_exact_search_space": self.estimated_exact_search_space,
            "configured_threshold": self.configured_threshold,
            "selection_reason": self.selection_reason,
        }


def select_solver(
    problem: ResourceAllocationProblem,
    threshold: int = DEFAULT_EXACT_SEARCH_SPACE_LIMIT,
    prefer_cp_sat: bool = False,
) -> SolverDecision:
    """Deterministically select the appropriate solver for the given problem.

    Policy:
    - If prefer_cp_sat is True and problem is constrained_resource_allocation:
      select cp_sat if OR-Tools is available; fail clearly if unavailable.
    - Otherwise, compute exact search space: product(len(eligible_options_for_task)).
    - If search_space <= threshold: select exact_reference.
    - Otherwise: select classical_heuristic.

    Explainable, deterministic, no ML, no randomness.
    """
    estimated_space = compute_exact_search_space(problem)

    if prefer_cp_sat and getattr(problem, "problem_type", None) == "constrained_resource_allocation":
        if not is_ortools_available():
            raise SolverExecutionError(
                "OR-Tools CP-SAT is the default solver for constrained resource allocation, "
                "but Google OR-Tools is not installed or unavailable."
            )
        reason = (
            f"CP-SAT is the recommended default solver for constrained resource allocation. "
            f"Estimated search space: {estimated_space}."
        )
        return SolverDecision(
            selected_solver=CP_SAT_SOLVER_ID,
            estimated_exact_search_space=estimated_space,
            configured_threshold=threshold,
            selection_reason=reason,
        )

    if estimated_space <= threshold:
        reason = (
            f"Estimated exact search space ({estimated_space}) is within "
            f"configured threshold ({threshold}). Using exact_reference for global optimality."
        )
        return SolverDecision(
            selected_solver=EXACT_REFERENCE_SOLVER_ID,
            estimated_exact_search_space=estimated_space,
            configured_threshold=threshold,
            selection_reason=reason,
        )

    reason = (
        f"Estimated exact search space ({estimated_space}) exceeds "
        f"configured threshold ({threshold}). Using classical_heuristic for scalable execution."
    )
    return SolverDecision(
        selected_solver=CLASSICAL_HEURISTIC_SOLVER_ID,
        estimated_exact_search_space=estimated_space,
        configured_threshold=threshold,
        selection_reason=reason,
    )
