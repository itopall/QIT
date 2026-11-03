"""QIT Solver MVP - Production-oriented optimization engine."""

from qit_solver.version import __version__

from qit_solver.adapter import (
    ClassicalHeuristicAdapter,
    CPSATSolverAdapter,
    ExactReferenceAdapter,
    QuantumLocalAdapter,
    RandomRawAdapter,
    RandomRepairedAdapter,
    SolverAdapter,
    SolverCapability,
)
from qit_solver.classical_heuristic import (
    DEFAULT_HEURISTIC_SEEDS,
    solve_classical_heuristic,
)
from qit_solver.competition import (
    CandidatePool,
    CandidateRecord,
    CompetitionResult,
    select_best_valid_candidate,
)
from qit_solver.constants import (
    AUTO_SOLVER_ID,
    CLASSICAL_HEURISTIC_SOLVER_ID,
    COMPARE_MODE,
    CONTROL_SOLVER_IDS,
    CP_SAT_SOLVER_ID,
    DEFAULT_EXACT_SAFETY_GUARD,
    DEFAULT_EXACT_SEARCH_SPACE_LIMIT,
    DEFAULT_QUANTUM_MAX_QUBITS,
    EXACT_REFERENCE_SOLVER_ID,
    QUANTUM_LOCAL_SOLVER_ID,
    RANDOM_RAW_SOLVER_ID,
    RANDOM_REPAIRED_SOLVER_ID,
    SUPPORTED_SOLVER_IDS,
)
from qit_solver.cp_sat import solve_cp_sat

from qit_solver.exact_reference import solve_exact_reference
from qit_solver.scaling_generator import generate_scaling_instance
from qit_solver.adversarial_generator import generate_adversarial_instance
from qit_solver.decomposition import (
    NeighborhoodSubproblem,
    NeighborhoodSolveResult,
    ReintegrationResult,
    DecompositionStepRecord,
    DecompositionCampaignResult,
    extract_neighborhood,
    solve_subproblem_enumeration,
    solve_subproblem_cp_sat,
    reintegrate_neighborhood,
    select_neighborhoods,
    run_decomposition_harness,
)
from qit_solver.intake import IntakeError, IntakeResult, intake, solve_intake
from qit_solver.exceptions import (
    InfeasibleAllocationError,
    ProblemValidationError,
    QITSolverError,
    SolutionValidationError,
    SolverExecutionError,
)
from qit_solver.execution_plan import (
    ExecutionPlan,
    build_execution_plan,
)
from qit_solver.model import (
    ResourceAllocationProblem,
    is_finite_number,
    load_problem_from_file,
    load_problem_from_json,
    parse_problem_dict,
)
from qit_solver.registry import (
    SolverRegistry,
    create_default_registry,
    register_control_solvers,
    register_cp_sat_solver,
)
from qit_solver.random_search import (
    random_candidate,
)
from qit_solver.selector import (
    SolverDecision,
    compute_exact_search_space,
    select_solver,
)
from qit_solver.service import (
    SolverResult,
    solve,
    solve_competition,
    validate_and_record_candidate,
    validate_problem_candidate,
)
from qit_solver.scheduling import (
    SchedulingProblem, ScheduledJob, SchedulingCandidate, SchedulingValidationReport,
    validate_scheduling_candidate, solve_scheduling_exact, solve_scheduling_heuristic,
    solve_scheduling_cp_sat,
    estimate_exact_complexity, export_scheduling_csv, parse_scheduling_csv,
    sanitize_csv_cell, desanitize_csv_cell, sanitize_filename_id, SCHEDULING_CSV_HEADERS,
)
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
    "__version__",
    "IntakeError", "IntakeResult", "intake", "solve_intake",
    "QITSolverError",
    "ProblemValidationError",
    "SolutionValidationError",
    "SolverExecutionError",
    "InfeasibleAllocationError",
    "ResourceAllocationProblem",
    "is_finite_number",
    "CandidateAssignment",
    "ValidationReport",
    "SolverResult",
    "SolverAdapter",
    "SolverCapability",
    "ExactReferenceAdapter",
    "ClassicalHeuristicAdapter",
    "CPSATSolverAdapter",
    "QuantumLocalAdapter",
    "RandomRawAdapter",
    "RandomRepairedAdapter",
    "SolverRegistry",
    "create_default_registry",
    "register_control_solvers",
    "register_cp_sat_solver",
    "random_candidate",
    "ExecutionPlan",
    "build_execution_plan",
    "CandidateRecord",
    "CandidatePool",
    "CompetitionResult",
    "select_best_valid_candidate",
    "EXACT_REFERENCE_SOLVER_ID",
    "CLASSICAL_HEURISTIC_SOLVER_ID",
    "CP_SAT_SOLVER_ID",
    "QUANTUM_LOCAL_SOLVER_ID",
    "RANDOM_RAW_SOLVER_ID",
    "RANDOM_REPAIRED_SOLVER_ID",
    "CONTROL_SOLVER_IDS",
    "AUTO_SOLVER_ID",
    "COMPARE_MODE",
    "SUPPORTED_SOLVER_IDS",
    "DEFAULT_EXACT_SEARCH_SPACE_LIMIT",
    "DEFAULT_EXACT_SAFETY_GUARD",
    "DEFAULT_QUANTUM_MAX_QUBITS",

    "DEFAULT_HEURISTIC_SEEDS",
    "solve",
    "solve_competition",
    "validate_and_record_candidate",
    "solve_exact_reference",
    "solve_cp_sat",
    "generate_scaling_instance",
    "generate_adversarial_instance",
    "solve_classical_heuristic",
    "extract_neighborhood",
    "solve_subproblem_enumeration",
    "solve_subproblem_cp_sat",
    "reintegrate_neighborhood",
    "select_neighborhoods",
    "run_decomposition_harness",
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
    "SchedulingProblem", "ScheduledJob", "SchedulingCandidate", "SchedulingValidationReport",
    "validate_scheduling_candidate", "solve_scheduling_exact", "solve_scheduling_heuristic",
    "solve_scheduling_cp_sat",
    "estimate_exact_complexity", "validate_problem_candidate",
    "export_scheduling_csv", "parse_scheduling_csv", "sanitize_csv_cell",
    "desanitize_csv_cell", "sanitize_filename_id", "SCHEDULING_CSV_HEADERS",
]
