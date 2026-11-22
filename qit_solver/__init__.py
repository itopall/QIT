"""QIT Solver MVP - Production-oriented optimization engine."""

from __future__ import annotations

import importlib
import sys
import types
from typing import Any

# Legacy decomposition dataclasses that were imported at top level in the
# original eager __init__.py (for backward `from qit_solver import ...`
# compatibility) even though they were not listed in __all__.
_LEGACY_NON_ALL_EXPORTS: frozenset[str] = frozenset({
    "NeighborhoodSubproblem",
    "NeighborhoodSolveResult",
    "ReintegrationResult",
    "DecompositionStepRecord",
    "DecompositionCampaignResult",
})

# PEP 562 lazy package exports: running `python -m qit_solver.http_worker`
# executes this package __init__.py before http_worker.py starts. Keeping
# top-level exports lazy prevents worker startup from eagerly importing
# generators, intake, decomposition, random_search, and quantum_* modules
# before http_worker.py configures thread limits and parses the request.
_LAZY_EXPORTS: dict[str, tuple[str, str]] = {
    "__version__": ("qit_solver.version", "__version__"),
    # adapter
    "ClassicalHeuristicAdapter": ("qit_solver.adapter", "ClassicalHeuristicAdapter"),
    "CPSATSolverAdapter": ("qit_solver.adapter", "CPSATSolverAdapter"),
    "ExactReferenceAdapter": ("qit_solver.adapter", "ExactReferenceAdapter"),
    "QuantumLocalAdapter": ("qit_solver.adapter", "QuantumLocalAdapter"),
    "RandomRawAdapter": ("qit_solver.adapter", "RandomRawAdapter"),
    "RandomRepairedAdapter": ("qit_solver.adapter", "RandomRepairedAdapter"),
    "SolverAdapter": ("qit_solver.adapter", "SolverAdapter"),
    "SolverCapability": ("qit_solver.adapter", "SolverCapability"),
    # classical_heuristic
    "DEFAULT_HEURISTIC_SEEDS": ("qit_solver.classical_heuristic", "DEFAULT_HEURISTIC_SEEDS"),
    "solve_classical_heuristic": ("qit_solver.classical_heuristic", "solve_classical_heuristic"),
    # competition
    "CandidatePool": ("qit_solver.competition", "CandidatePool"),
    "CandidateRecord": ("qit_solver.competition", "CandidateRecord"),
    "CompetitionResult": ("qit_solver.competition", "CompetitionResult"),
    "select_best_valid_candidate": ("qit_solver.competition", "select_best_valid_candidate"),
    # constants
    "AUTO_SOLVER_ID": ("qit_solver.constants", "AUTO_SOLVER_ID"),
    "CLASSICAL_HEURISTIC_SOLVER_ID": ("qit_solver.constants", "CLASSICAL_HEURISTIC_SOLVER_ID"),
    "COMPARE_MODE": ("qit_solver.constants", "COMPARE_MODE"),
    "CONTROL_SOLVER_IDS": ("qit_solver.constants", "CONTROL_SOLVER_IDS"),
    "CP_SAT_SOLVER_ID": ("qit_solver.constants", "CP_SAT_SOLVER_ID"),
    "DEFAULT_EXACT_SAFETY_GUARD": ("qit_solver.constants", "DEFAULT_EXACT_SAFETY_GUARD"),
    "DEFAULT_EXACT_SEARCH_SPACE_LIMIT": ("qit_solver.constants", "DEFAULT_EXACT_SEARCH_SPACE_LIMIT"),
    "DEFAULT_QUANTUM_MAX_QUBITS": ("qit_solver.constants", "DEFAULT_QUANTUM_MAX_QUBITS"),
    "EXACT_REFERENCE_SOLVER_ID": ("qit_solver.constants", "EXACT_REFERENCE_SOLVER_ID"),
    "QUANTUM_LOCAL_SOLVER_ID": ("qit_solver.constants", "QUANTUM_LOCAL_SOLVER_ID"),
    "RANDOM_RAW_SOLVER_ID": ("qit_solver.constants", "RANDOM_RAW_SOLVER_ID"),
    "RANDOM_REPAIRED_SOLVER_ID": ("qit_solver.constants", "RANDOM_REPAIRED_SOLVER_ID"),
    "SUPPORTED_SOLVER_IDS": ("qit_solver.constants", "SUPPORTED_SOLVER_IDS"),
    # cp_sat / exact_reference / generators
    "solve_cp_sat": ("qit_solver.cp_sat", "solve_cp_sat"),
    "solve_exact_reference": ("qit_solver.exact_reference", "solve_exact_reference"),
    "generate_scaling_instance": ("qit_solver.scaling_generator", "generate_scaling_instance"),
    "generate_adversarial_instance": ("qit_solver.adversarial_generator", "generate_adversarial_instance"),
    # decomposition
    "NeighborhoodSubproblem": ("qit_solver.decomposition", "NeighborhoodSubproblem"),
    "NeighborhoodSolveResult": ("qit_solver.decomposition", "NeighborhoodSolveResult"),
    "ReintegrationResult": ("qit_solver.decomposition", "ReintegrationResult"),
    "DecompositionStepRecord": ("qit_solver.decomposition", "DecompositionStepRecord"),
    "DecompositionCampaignResult": ("qit_solver.decomposition", "DecompositionCampaignResult"),
    "extract_neighborhood": ("qit_solver.decomposition", "extract_neighborhood"),
    "solve_subproblem_enumeration": ("qit_solver.decomposition", "solve_subproblem_enumeration"),
    "solve_subproblem_cp_sat": ("qit_solver.decomposition", "solve_subproblem_cp_sat"),
    "reintegrate_neighborhood": ("qit_solver.decomposition", "reintegrate_neighborhood"),
    "select_neighborhoods": ("qit_solver.decomposition", "select_neighborhoods"),
    "run_decomposition_harness": ("qit_solver.decomposition", "run_decomposition_harness"),
    # intake
    "IntakeError": ("qit_solver.intake", "IntakeError"),
    "IntakeResult": ("qit_solver.intake", "IntakeResult"),
    "intake": ("qit_solver.intake", "intake"),
    "solve_intake": ("qit_solver.intake", "solve_intake"),
    # exceptions
    "InfeasibleAllocationError": ("qit_solver.exceptions", "InfeasibleAllocationError"),
    "ProblemValidationError": ("qit_solver.exceptions", "ProblemValidationError"),
    "QITSolverError": ("qit_solver.exceptions", "QITSolverError"),
    "SolutionValidationError": ("qit_solver.exceptions", "SolutionValidationError"),
    "SolverExecutionError": ("qit_solver.exceptions", "SolverExecutionError"),
    # execution_plan
    "ExecutionPlan": ("qit_solver.execution_plan", "ExecutionPlan"),
    "build_execution_plan": ("qit_solver.execution_plan", "build_execution_plan"),
    # model
    "ResourceAllocationProblem": ("qit_solver.model", "ResourceAllocationProblem"),
    "is_finite_number": ("qit_solver.model", "is_finite_number"),
    "load_problem_from_file": ("qit_solver.model", "load_problem_from_file"),
    "load_problem_from_json": ("qit_solver.model", "load_problem_from_json"),
    "parse_problem_dict": ("qit_solver.model", "parse_problem_dict"),
    # registry
    "SolverRegistry": ("qit_solver.registry", "SolverRegistry"),
    "create_default_registry": ("qit_solver.registry", "create_default_registry"),
    "register_control_solvers": ("qit_solver.registry", "register_control_solvers"),
    "register_cp_sat_solver": ("qit_solver.registry", "register_cp_sat_solver"),
    # random_search
    "random_candidate": ("qit_solver.random_search", "random_candidate"),
    # selector
    "SolverDecision": ("qit_solver.selector", "SolverDecision"),
    "compute_exact_search_space": ("qit_solver.selector", "compute_exact_search_space"),
    "select_solver": ("qit_solver.selector", "select_solver"),
    # service
    "SolverResult": ("qit_solver.service", "SolverResult"),
    "solve": ("qit_solver.service", "solve"),
    "solve_competition": ("qit_solver.service", "solve_competition"),
    "validate_and_record_candidate": ("qit_solver.service", "validate_and_record_candidate"),
    "validate_problem_candidate": ("qit_solver.service", "validate_problem_candidate"),
    # scheduling
    "SchedulingProblem": ("qit_solver.scheduling", "SchedulingProblem"),
    "ScheduledJob": ("qit_solver.scheduling", "ScheduledJob"),
    "SchedulingCandidate": ("qit_solver.scheduling", "SchedulingCandidate"),
    "SchedulingValidationReport": ("qit_solver.scheduling", "SchedulingValidationReport"),
    "validate_scheduling_candidate": ("qit_solver.scheduling", "validate_scheduling_candidate"),
    "solve_scheduling_exact": ("qit_solver.scheduling", "solve_scheduling_exact"),
    "solve_scheduling_heuristic": ("qit_solver.scheduling", "solve_scheduling_heuristic"),
    "solve_scheduling_cp_sat": ("qit_solver.scheduling", "solve_scheduling_cp_sat"),
    "estimate_exact_complexity": ("qit_solver.scheduling", "estimate_exact_complexity"),
    "export_scheduling_csv": ("qit_solver.scheduling", "export_scheduling_csv"),
    "parse_scheduling_csv": ("qit_solver.scheduling", "parse_scheduling_csv"),
    "sanitize_csv_cell": ("qit_solver.scheduling", "sanitize_csv_cell"),
    "desanitize_csv_cell": ("qit_solver.scheduling", "desanitize_csv_cell"),
    "sanitize_filename_id": ("qit_solver.scheduling", "sanitize_filename_id"),
    "SCHEDULING_CSV_HEADERS": ("qit_solver.scheduling", "SCHEDULING_CSV_HEADERS"),
    # validator
    "OBJECTIVE_INTEGRITY_MATCH": ("qit_solver.validator", "OBJECTIVE_INTEGRITY_MATCH"),
    "OBJECTIVE_INTEGRITY_MISMATCH": ("qit_solver.validator", "OBJECTIVE_INTEGRITY_MISMATCH"),
    "OBJECTIVE_INTEGRITY_NOT_REPORTED": ("qit_solver.validator", "OBJECTIVE_INTEGRITY_NOT_REPORTED"),
    "OBJECTIVE_INTEGRITY_UNCHECKED": ("qit_solver.validator", "OBJECTIVE_INTEGRITY_UNCHECKED"),
    "OBJECTIVE_TOLERANCE_ABS": ("qit_solver.validator", "OBJECTIVE_TOLERANCE_ABS"),
    "OBJECTIVE_TOLERANCE_REL": ("qit_solver.validator", "OBJECTIVE_TOLERANCE_REL"),
    "CandidateAssignment": ("qit_solver.validator", "CandidateAssignment"),
    "ValidationReport": ("qit_solver.validator", "ValidationReport"),
    "check_objective_integrity": ("qit_solver.validator", "check_objective_integrity"),
    "validate_candidate_solution": ("qit_solver.validator", "validate_candidate_solution"),
}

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


def __getattr__(name: str) -> Any:
    target = _LAZY_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attr_name = target
    module = importlib.import_module(module_name)
    value = getattr(module, attr_name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))


class _LazyQITPackage(types.ModuleType):
    """Preserve callable export `qit_solver.intake` even if `qit_solver.intake` submodule is imported first."""

    def __setattr__(self, name: str, value: Any) -> None:
        if name == "intake" and isinstance(value, types.ModuleType):
            return
        super().__setattr__(name, value)


sys.modules[__name__].__class__ = _LazyQITPackage
