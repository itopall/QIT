"""Solver adapter abstraction and concrete adapters for QIT Solver."""

from __future__ import annotations

import abc
from dataclasses import dataclass
from typing import Any, Dict, Optional

from qit_solver.classical_heuristic import solve_classical_heuristic
from qit_solver.constants import (
    CLASSICAL_HEURISTIC_SOLVER_ID,
    DEFAULT_QUANTUM_MAX_QUBITS,
    EXACT_REFERENCE_SOLVER_ID,
    QUANTUM_LOCAL_SOLVER_ID,
)
from qit_solver.exact_reference import solve_exact_reference
from qit_solver.model import ResourceAllocationProblem
from qit_solver.scheduling import (EXACT_SAFETY_BOUND, SchedulingProblem,
                                   estimate_exact_complexity, solve_scheduling_exact, solve_scheduling_heuristic)
from qit_solver.quantum_search import quantum_candidate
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

    @property
    def supported_problem_families(self) -> tuple[str, ...]:
        return ("constrained_resource_allocation",)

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

    @property
    def supported_problem_families(self) -> tuple[str, ...]:
        return ("constrained_resource_allocation", "parallel_machine_scheduling")

    def can_solve(self, problem: ResourceAllocationProblem) -> SolverCapability:
        if problem.problem_type not in self.supported_problem_families:
            return SolverCapability(
                can_solve=False,
                reason=f"Unsupported problem type '{problem.problem_type}' for exact solver.",
            )
        if problem.problem_type == "parallel_machine_scheduling" and estimate_exact_complexity(problem) > EXACT_SAFETY_BOUND:
            return SolverCapability(False, f"Scheduling exact safety bound {EXACT_SAFETY_BOUND} exceeded")
        return SolverCapability(can_solve=True)

    def solve(
        self,
        problem: ResourceAllocationProblem,
        config: Optional[Dict[str, Any]] = None,
    ) -> CandidateAssignment:
        if problem.problem_type == "parallel_machine_scheduling":
            return solve_scheduling_exact(problem)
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

    @property
    def supported_problem_families(self) -> tuple[str, ...]:
        return ("constrained_resource_allocation", "parallel_machine_scheduling")

    def can_solve(self, problem: ResourceAllocationProblem) -> SolverCapability:
        if problem.problem_type not in self.supported_problem_families:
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
        if problem.problem_type == "parallel_machine_scheduling":
            return solve_scheduling_heuristic(problem)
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


class QuantumLocalAdapter(SolverAdapter):
    """Adapter wrapping the local quantum simulator pipeline.

    Passes through:
    canonical problem -> binary optimization encoding -> local simulation/sampling -> canonical decoding.

    Does NOT call exact reference, classical heuristic, or known optimum.
    """

    def __init__(self, max_qubits: int = DEFAULT_QUANTUM_MAX_QUBITS) -> None:
        self._max_qubits = max_qubits

    @property
    def solver_id(self) -> str:
        return QUANTUM_LOCAL_SOLVER_ID

    @property
    def max_qubits(self) -> int:
        return self._max_qubits

    def can_solve(self, problem: ResourceAllocationProblem) -> SolverCapability:
        if problem.problem_type != "constrained_resource_allocation":
            return SolverCapability(
                can_solve=False,
                reason=f"Unsupported problem type '{problem.problem_type}' for quantum solver.",
            )

        # Estimate number of logical variables
        total_vars = sum(len(problem.get_eligible_options(t)) for t in problem.tasks)
        if total_vars > self._max_qubits:
            return SolverCapability(
                can_solve=False,
                reason=(
                    f"Problem requires {total_vars} logical qubits/variables, exceeding quantum-local "
                    f"capability limit of {self._max_qubits} qubits."
                ),
            )

        return SolverCapability(can_solve=True)

    def solve(
        self,
        problem: ResourceAllocationProblem,
        config: Optional[Dict[str, Any]] = None,
    ) -> CandidateAssignment:
        cap = self.can_solve(problem)
        if not cap.can_solve:
            return CandidateAssignment(
                assignment={},
                solver_reported_objective=None,
                solver_id=self.solver_id,
                solver_status="INCAPABLE",
                metadata={"error": cap.reason},
            )

        return quantum_candidate(problem, config)
