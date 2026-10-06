"""Structured result model and solver orchestration service for QIT Solver."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from qit_solver.classical_heuristic import (
    solve_classical_heuristic,
)
from qit_solver.constants import (
    AUTO_SOLVER_ID,
    CLASSICAL_HEURISTIC_SOLVER_ID,
    DEFAULT_EXACT_SAFETY_GUARD,
    DEFAULT_EXACT_SEARCH_SPACE_LIMIT,
    EXACT_REFERENCE_SOLVER_ID,
    SUPPORTED_SOLVER_IDS,
)
from qit_solver.exact_reference import solve_exact_reference
from qit_solver.exceptions import (
    ProblemValidationError,
    SolutionValidationError,
    SolverExecutionError,
)
from qit_solver.model import ResourceAllocationProblem
from qit_solver.selector import SolverDecision, compute_exact_search_space, select_solver
from qit_solver.validator import (
    OBJECTIVE_INTEGRITY_MISMATCH,
    CandidateAssignment,
    ValidationReport,
    validate_candidate_solution,
)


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
    objective_integrity_status: str = "MATCH"
    is_objective_consistent: Optional[bool] = True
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
            "objective_integrity_status": self.objective_integrity_status,
            "is_objective_consistent": self.is_objective_consistent,
            "validation_report": self.validation_report.to_dict(),
        }
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        return d


def solve(
    problem: ResourceAllocationProblem,
    solver_id: str = AUTO_SOLVER_ID,
    candidate: Optional[CandidateAssignment] = None,
    threshold: int = DEFAULT_EXACT_SEARCH_SPACE_LIMIT,
    safety_guard: int = DEFAULT_EXACT_SAFETY_GUARD,
    allow_unsafe_exact: bool = False,
) -> SolverResult:
    """Solve a canonical problem, independently validate the candidate, and return structured result.

    The orchestration layer MUST validate the candidate before returning success.
    If candidate validation fails, it must NOT return the solution as successful.

    Args:
        problem: Canonical ResourceAllocationProblem instance.
        solver_id: Target solver identifier ('auto', 'exact_reference', 'classical_heuristic').
                   Default is 'auto' (deterministic selection based on search space).
        candidate: Optional precomputed candidate assignment. If omitted, the selected solver is invoked.
        threshold: Search-space size limit for automatic exact_reference selection.
        safety_guard: Search-space size limit protecting against accidental massive exact runs.
        allow_unsafe_exact: Explicit opt-in flag permitting exact solving beyond safety_guard.

    Returns:
        SolverResult with independent validation and recalculated objective.

    Raises:
        SolverExecutionError: If solver execution fails, solver is unsupported, or safety guard is tripped.
        SolutionValidationError: If candidate solution fails validation (feasibility or objective integrity).
    """
    if solver_id not in SUPPORTED_SOLVER_IDS:
        raise SolverExecutionError(
            f"Unsupported solver_id '{solver_id}'. Supported: {list(SUPPORTED_SOLVER_IDS)}"
        )

    estimated_search_space = compute_exact_search_space(problem)
    selection_decision: Optional[SolverDecision] = None
    target_solver: str

    if solver_id == AUTO_SOLVER_ID:
        selection_decision = select_solver(problem, threshold=threshold)
        target_solver = selection_decision.selected_solver
    else:
        target_solver = solver_id

    # If executing exact_reference (either auto-selected or explicitly requested), enforce safety guard
    if candidate is None and target_solver == EXACT_REFERENCE_SOLVER_ID:
        if estimated_search_space > safety_guard and not allow_unsafe_exact:
            raise SolverExecutionError(
                f"Accidental massive exhaustive enumeration prevented: estimated search space "
                f"({estimated_search_space}) exceeds exact safety guard ({safety_guard}). "
                f"To run exact_reference anyway, explicitly pass allow_unsafe_exact=True "
                f"(or CLI option --allow-unsafe-exact)."
            )

    if candidate is None:
        if target_solver == EXACT_REFERENCE_SOLVER_ID:
            candidate = solve_exact_reference(problem)
        elif target_solver == CLASSICAL_HEURISTIC_SOLVER_ID:
            candidate = solve_classical_heuristic(problem)
        else:
            raise SolverExecutionError(f"Unhandled solver '{target_solver}'.")

    # 2. Independent validation (DOES NOT trust solver-reported objective)
    report: ValidationReport = validate_candidate_solution(problem, candidate)

    # 3. Guard against feasibility and structural validation failure
    effective_solver = candidate.solver_id or target_solver
    if not report.is_feasible or not report.is_structurally_valid:
        error_details = "; ".join(report.error_messages)
        raise SolutionValidationError(
            f"Candidate solution from solver '{effective_solver}' failed independent validation: {error_details}"
        )

    # 4. Guard against objective integrity disagreement
    if report.objective_integrity_status == OBJECTIVE_INTEGRITY_MISMATCH:
        raise SolutionValidationError(
            f"Candidate solution from solver '{effective_solver}' failed independent objective integrity validation: "
            f"solver reported objective {candidate.solver_reported_objective}, "
            f"but independently recalculated objective is {report.recalculated_objective}."
        )

    # 5. Build enriched result metadata
    result_metadata: Dict[str, Any] = {}
    if candidate.metadata:
        result_metadata.update(candidate.metadata)

    result_metadata["requested_solver"] = solver_id
    result_metadata["selected_solver"] = target_solver
    result_metadata["estimated_exact_search_space"] = estimated_search_space
    result_metadata["exact_selection_threshold"] = threshold

    if selection_decision is not None:
        result_metadata["selection_reason"] = selection_decision.selection_reason
    else:
        result_metadata["selection_reason"] = f"Explicit override to '{target_solver}'."

    # 6. Construct final structured result
    return SolverResult(
        problem_id=problem.problem_id,
        problem_type=problem.problem_type,
        solver_id=effective_solver,
        solver_status=candidate.solver_status or "SUCCESS",
        assignment=dict(candidate.assignment),
        solver_reported_objective=candidate.solver_reported_objective,
        recalculated_objective=report.recalculated_objective,
        is_feasible=report.is_feasible,
        resource_usage=dict(report.resource_usage),
        validation_status=report.validation_status,
        validation_report=report,
        objective_integrity_status=report.objective_integrity_status,
        is_objective_consistent=report.is_objective_consistent,
        metadata=result_metadata,
    )
