"""QIT Solver MVP - Production-oriented optimization engine."""

from qit_solver.classical_heuristic import (
    DEFAULT_HEURISTIC_SEEDS,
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
from qit_solver.selector import (
    SolverDecision,
    compute_exact_search_space,
    select_solver,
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
    "CLASSICAL_HEURISTIC_SOLVER_ID",
    "AUTO_SOLVER_ID",
    "SUPPORTED_SOLVER_IDS",
    "DEFAULT_EXACT_SEARCH_SPACE_LIMIT",
    "DEFAULT_EXACT_SAFETY_GUARD",
    "DEFAULT_HEURISTIC_SEEDS",
    "solve",
    "solve_exact_reference",
    "solve_classical_heuristic",
    "select_solver",
    "compute_exact_search_space",
    "SolverDecision",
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
