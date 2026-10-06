"""QIT Solver MVP - Production-oriented optimization engine."""

from qit_solver.exact_reference import EXACT_REFERENCE_SOLVER_ID, solve_exact_reference
from qit_solver.exceptions import (
    ProblemValidationError,
    QITSolverError,
    SolutionValidationError,
    SolverExecutionError,
)
from qit_solver.model import (
    ResourceAllocationProblem,
    is_finite_number,
    load_problem_from_file,
    load_problem_from_json,
    parse_problem_dict,
)
from qit_solver.service import SolverResult, solve
from qit_solver.validator import (
    OBJECTIVE_INTEGRITY_MATCH,
    OBJECTIVE_INTEGRITY_MISMATCH,
    OBJECTIVE_INTEGRITY_NOT_REPORTED,
    OBJECTIVE_INTEGRITY_UNCHECKED,
    OBJECTIVE_TOLERANCE_ABS,
    OBJECTIVE_TOLERANCE_REL,
    CandidateAssignment,
    ValidationReport,
    check_objective_integrity,
    validate_candidate_solution,
)

__all__ = [
    "QITSolverError",
    "ProblemValidationError",
    "SolutionValidationError",
    "SolverExecutionError",
    "ResourceAllocationProblem",
    "is_finite_number",
    "CandidateAssignment",
    "ValidationReport",
    "SolverResult",
    "EXACT_REFERENCE_SOLVER_ID",
    "solve",
    "solve_exact_reference",
    "validate_candidate_solution",
    "check_objective_integrity",
    "OBJECTIVE_TOLERANCE_REL",
    "OBJECTIVE_TOLERANCE_ABS",
    "OBJECTIVE_INTEGRITY_MATCH",
    "OBJECTIVE_INTEGRITY_MISMATCH",
    "OBJECTIVE_INTEGRITY_NOT_REPORTED",
    "OBJECTIVE_INTEGRITY_UNCHECKED",
    "load_problem_from_file",
    "load_problem_from_json",
    "parse_problem_dict",
]
