"""Structured result model and solver orchestration service for QIT Solver."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from qit_solver.exact_reference import EXACT_REFERENCE_SOLVER_ID, solve_exact_reference
from qit_solver.exceptions import ProblemValidationError, SolutionValidationError, SolverExecutionError
from qit_solver.model import ResourceAllocationProblem
from qit_solver.validator import CandidateAssignment, ValidationReport, validate_candidate_solution


@dataclass(frozen=True)
class SolverResult:
    """Production-oriented structured result for QIT Solver."""

    problem_id: str
    problem_type: str
    solver_id: str
    solver_status: str
    assignment: Dict[str, str]
    solver_reported_objective: Optional[float]
    recalculated_objective: Optional[float]
    is_feasible: bool
    resource_usage: Dict[str, int]
    validation_status: str
    validation_report: ValidationReport
    metadata: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert result to clean JSON-serializable dictionary."""
        d: Dict[str, Any] = {
            "problem_id": self.problem_id,
            "problem_type": self.problem_type,
            "solver_id": self.solver_id,
            "solver_status": self.solver_status,
            "assignment": dict(self.assignment),
            "solver_reported_objective": self.solver_reported_objective,
            "recalculated_objective": self.recalculated_objective,
            "is_feasible": self.is_feasible,
            "resource_usage": dict(self.resource_usage),
            "validation_status": self.validation_status,
            "validation_report": self.validation_report.to_dict(),
        }
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        return d


def solve(
    problem: ResourceAllocationProblem,
    solver_id: str = EXACT_REFERENCE_SOLVER_ID,
) -> SolverResult:
    """Solve a canonical problem, independently validate the candidate, and return structured result.

    The orchestration layer MUST validate the candidate before returning success.
    If candidate validation fails, it must NOT return the solution as successful.

    Args:
        problem: Canonical ResourceAllocationProblem instance.
        solver_id: Target solver identifier. In MVP Task 1, only 'exact_reference' is supported.

    Returns:
        SolverResult with independent validation and recalculated objective.

    Raises:
        SolverExecutionError: If solver fails or solver is unsupported.
        SolutionValidationError: If the solver candidate fails validation.
    """
    if solver_id != EXACT_REFERENCE_SOLVER_ID:
        raise SolverExecutionError(f"Unsupported solver_id '{solver_id}'. Supported: ['{EXACT_REFERENCE_SOLVER_ID}']")

    # 1. Execute solver to obtain candidate
    candidate: CandidateAssignment = solve_exact_reference(problem)

    # 2. Independent validation (DOES NOT trust solver-reported objective)
    report: ValidationReport = validate_candidate_solution(problem, candidate)

    # 3. Guard against validation failure
    if not report.is_feasible or not report.is_structurally_valid:
        error_details = "; ".join(report.error_messages)
        raise SolutionValidationError(
            f"Candidate solution from solver '{solver_id}' failed independent validation: {error_details}"
        )

    # 4. Construct final structured result
    return SolverResult(
        problem_id=problem.problem_id,
        problem_type=problem.problem_type,
        solver_id=candidate.solver_id or solver_id,
        solver_status=candidate.solver_status or "SUCCESS",
        assignment=dict(candidate.assignment),
        solver_reported_objective=candidate.solver_reported_objective,
        recalculated_objective=report.recalculated_objective,
        is_feasible=report.is_feasible,
        resource_usage=dict(report.resource_usage),
        validation_status=report.validation_status,
        validation_report=report,
        metadata=candidate.metadata,
    )
