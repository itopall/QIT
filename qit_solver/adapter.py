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
from qit_solver.quantum_encoding import encode_problem
from qit_solver.quantum_execution import (
    DEFAULT_BETA,
    DEFAULT_GAMMA,
    DEFAULT_SEED,
    DEFAULT_SHOTS,
    execute_local_quantum_pipeline,
)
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

        cfg = config or {}
        shots = cfg.get("shots", DEFAULT_SHOTS)
        seed = cfg.get("seed", DEFAULT_SEED)
        gamma = cfg.get("gamma", DEFAULT_GAMMA)
        beta = cfg.get("beta", DEFAULT_BETA)
        filter_valid = cfg.get("filter_valid", True)
        p_struct = cfg.get("p_struct", 15.0)
        p_cap = cfg.get("p_cap", 10.0)

        # 1. Deterministic encoding
        encoding = encode_problem(problem, p_struct=p_struct, p_cap=p_cap)

        # 2. Local quantum execution and sampling
        sample_res = execute_local_quantum_pipeline(
            problem=problem,
            encoding=encoding,
            shots=shots,
            seed=seed,
            gamma=gamma,
            beta=beta,
            filter_valid=filter_valid,
        )

        solver_status = "SUCCESS" if sample_res.is_structurally_valid else "INVALID_SAMPLE"
        assignment = dict(sample_res.decoded_assignment) if sample_res.decoded_assignment else {}

        metadata: Dict[str, Any] = {
            "backend_type": sample_res.backend_type,
            "strategy_id": sample_res.strategy_id,
            "encoding_version": encoding.encoding_version,
            "num_tasks": encoding.num_tasks,
            "num_resources": encoding.num_resources,
            "num_logical_variables": encoding.num_logical_variables,
            "drop_enabled": encoding.drop_enabled,
            "p_struct": encoding.p_struct,
            "p_cap": encoding.p_cap,
            "shots": sample_res.shots,
            "seed": sample_res.seed,
            "distinct_states_count": sample_res.distinct_states_count,
            "selected_bitstring": sample_res.selected_bitstring,
            "selected_sample_count": sample_res.selected_sample_count,
            "selected_probability": sample_res.selected_probability,
            "selected_energy": sample_res.selected_energy,
            "is_structurally_valid": sample_res.is_structurally_valid,
        }

        return CandidateAssignment(
            assignment=assignment,
            solver_reported_objective=sample_res.solver_reported_objective,
            solver_id=self.solver_id,
            solver_status=solver_status,
            metadata=metadata,
        )
