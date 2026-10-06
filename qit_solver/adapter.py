"""Solver adapter abstraction and concrete adapters for QIT Solver."""

from __future__ import annotations

import abc
from dataclasses import dataclass
from typing import Any, Dict, Optional

from qit_solver.classical_heuristic import solve_classical_heuristic
from qit_solver.constants import (
    CLASSICAL_HEURISTIC_SOLVER_ID,
    EXACT_REFERENCE_SOLVER_ID,
)
from qit_solver.exact_reference import solve_exact_reference
from qit_solver.model import ResourceAllocationProblem
from qit_solver.validator import CandidateAssignment


@dataclass(frozen=True)
class SolverCapability:
    """Capability descriptor and problem feasibility check."""

    can_solve: bool
    reason: Optional[str] = None


class SolverAdapter(abc.ABC):
    """Common solver adapter contract for QIT solvers."""

    @property
    @abc.abstractmethod
    def solver_id(self) -> str:
        """Stable solver identifier."""

    @abc.abstractmethod
    def can_solve(self, problem: ResourceAllocationProblem) -> SolverCapability:
        """Capability and structural feasibility check for a problem."""

    @abc.abstractmethod
    def solve(
        self,
        problem: ResourceAllocationProblem,
        config: Optional[Dict[str, Any]] = None,
    ) -> CandidateAssignment:
        """Execute solver and return candidate assignment with solver provenance."""


class ExactReferenceAdapter(SolverAdapter):
    """Adapter wrapping the exact classical reference solver."""

    @property
    def solver_id(self) -> str:
        return EXACT_REFERENCE_SOLVER_ID

    def can_solve(self, problem: ResourceAllocationProblem) -> SolverCapability:
        if problem.problem_type != "constrained_resource_allocation":
            return SolverCapability(
                can_solve=False,
                reason=f"Unsupported problem type '{problem.problem_type}' for exact solver.",
            )
        return SolverCapability(can_solve=True)

    def solve(
        self,
        problem: ResourceAllocationProblem,
        config: Optional[Dict[str, Any]] = None,
    ) -> CandidateAssignment:
        candidate = solve_exact_reference(problem)
        # Ensure solver provenance is explicit and immutable
        return CandidateAssignment(
            assignment=candidate.assignment,
            solver_reported_objective=candidate.solver_reported_objective,
            solver_id=self.solver_id,
            solver_status=candidate.solver_status or "OPTIMAL",
            metadata=candidate.metadata,
        )


class ClassicalHeuristicAdapter(SolverAdapter):
    """Adapter wrapping the classical heuristic solver."""

    @property
    def solver_id(self) -> str:
        return CLASSICAL_HEURISTIC_SOLVER_ID

    def can_solve(self, problem: ResourceAllocationProblem) -> SolverCapability:
        if problem.problem_type != "constrained_resource_allocation":
            return SolverCapability(
                can_solve=False,
                reason=f"Unsupported problem type '{problem.problem_type}' for heuristic solver.",
            )
        return SolverCapability(can_solve=True)

    def solve(
        self,
        problem: ResourceAllocationProblem,
        config: Optional[Dict[str, Any]] = None,
    ) -> CandidateAssignment:
        cfg = config or {}
        max_restarts = cfg.get("max_restarts", 5)
        max_iterations = cfg.get("max_iterations_per_restart", 500)
        seeds = cfg.get("seeds", None)

        candidate = solve_classical_heuristic(
            problem,
            max_restarts=max_restarts,
            max_iterations_per_restart=max_iterations,
            seeds=seeds,
        )
        # Ensure solver provenance is explicit and immutable
        return CandidateAssignment(
            assignment=candidate.assignment,
            solver_reported_objective=candidate.solver_reported_objective,
            solver_id=self.solver_id,
            solver_status=candidate.solver_status or "SUCCESS",
            metadata=candidate.metadata,
        )
