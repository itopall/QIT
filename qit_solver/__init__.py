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
    load_problem_from_file,
    load_problem_from_json,
    parse_problem_dict,
)
from qit_solver.service import SolverResult, solve
from qit_solver.validator import (
    CandidateAssignment,
    ValidationReport,
    validate_candidate_solution,
)

__all__ = [
    "QITSolverError",
    "ProblemValidationError",
    "SolutionValidationError",
    "SolverExecutionError",
    "ResourceAllocationProblem",
    "CandidateAssignment",
    "ValidationReport",
    "SolverResult",
    "EXACT_REFERENCE_SOLVER_ID",
    "solve",
    "solve_exact_reference",
    "validate_candidate_solution",
    "load_problem_from_file",
    "load_problem_from_json",
    "parse_problem_dict",
]
