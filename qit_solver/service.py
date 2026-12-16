"""Structured result models and solver orchestration service for QIT Solver."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Optional

from qit_solver.competition import (
    CandidatePool,
    CandidateRecord,
    CompetitionResult,
    select_best_valid_candidate,
)
from qit_solver.constants import (
    ADAPTIVE_LNS_SOLVER_ID,
    ADAPTIVE_LNS_MATCHED_SOLVER_ID,
    AUTO_SOLVER_ID,
    CLASSICAL_HEURISTIC_SOLVER_ID,
    COMPARE_MODE,
    CONTROL_SOLVER_IDS,
    CP_SAT_SOLVER_ID,
    DEFAULT_EXACT_SAFETY_GUARD,
    DEFAULT_EXACT_SEARCH_SPACE_LIMIT,
    EXACT_REFERENCE_SOLVER_ID,
    QUANTUM_LOCAL_SOLVER_ID,
    SUPPORTED_SOLVER_IDS,
)

from qit_solver.exceptions import (
    InfeasibleAllocationError,
    ProblemValidationError,
    SolutionValidationError,
    SolverExecutionError,
)
from qit_solver.execution_plan import ExecutionPlan, build_execution_plan
from qit_solver.model import ResourceAllocationProblem
from qit_solver.optimality import INJECTED_CANDIDATE, SOLVER_EXECUTION, _mint_exact_execution_proof
from qit_solver.scheduling import SchedulingProblem, SchedulingCandidate, validate_scheduling_candidate
from qit_solver.registry import (
    SolverRegistry,
    create_default_registry,
    register_control_solvers,
    register_cp_sat_solver,
)
from qit_solver.selector import SolverDecision, compute_exact_search_space, select_solver
from qit_solver.validator import (
    OBJECTIVE_INTEGRITY_MATCH,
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
    resource_workload: Optional[Dict[str, int]] = None
    # Process-local exact execution proof (qit_solver.optimality); never serialized, compared or shown.
    execution_proof: Any = field(default=None, repr=False, compare=False)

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
        if self.resource_workload is not None:
            d["resource_workload"] = dict(self.resource_workload)
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        d.update({"requested_solver_mode": (self.metadata or {}).get("requested_solver", self.solver_id),
                  "selected_solver": self.solver_id, "objective_name": "total_cost",
                  "objective_value": self.recalculated_objective, "solution": dict(self.assignment)})
        return d


def validate_problem_candidate(problem, candidate):
    """Single validator dispatch; candidate families cannot cross this boundary."""
    if isinstance(problem, SchedulingProblem):
        return validate_scheduling_candidate(problem, candidate)
    if isinstance(problem, ResourceAllocationProblem):
        if not isinstance(candidate, CandidateAssignment):
            raise SolutionValidationError("Candidate belongs to another problem family")
        return validate_candidate_solution(problem, candidate)
    raise ProblemValidationError(f"Unsupported problem type {getattr(problem, 'problem_type', None)!r}")


def validate_and_record_candidate(
    problem: ResourceAllocationProblem,
    candidate: CandidateAssignment,
    claimed_solver_id: Optional[str] = None,
) -> CandidateRecord:
    """Independently validate a candidate assignment and record its immutable provenance and status.

    Boundary rule: Never trust solver status, solver-reported objective, or claimed feasibility.
    """
    effective_solver_id = candidate.solver_id or claimed_solver_id or "unknown"

    if candidate.assignment is None:
        return CandidateRecord(
            solver_id=effective_solver_id,
            solver_status=candidate.solver_status or "UNKNOWN",
            assignment=None,
            solver_reported_objective=candidate.solver_reported_objective,
            solver_metadata=dict(candidate.metadata) if candidate.metadata is not None else None,
            validation_report=None,
            recalculated_objective=None,
            objective_integrity_status="UNCHECKED",
            is_accepted=False,
            rejection_reason=f"Solver returned no assignment (status: {candidate.solver_status or 'UNKNOWN'})",
            is_execution_failure=False,
            execution_error=None,
        )

    report = validate_problem_candidate(problem, candidate)

    is_accepted = True
    rejection_reasons: List[str] = []

    if not report.is_structurally_valid:
        is_accepted = False
        rejection_reasons.append("Structural validation failed: " + "; ".join(report.error_messages))

    if not report.is_feasible:
        is_accepted = False
        rejection_reasons.append("Feasibility validation failed: " + "; ".join(report.error_messages))

    if report.objective_integrity_status == OBJECTIVE_INTEGRITY_MISMATCH:
        is_accepted = False
        rejection_reasons.append(
            f"Objective integrity mismatch: solver reported {candidate.solver_reported_objective}, "
            f"independently recalculated {report.recalculated_objective}"
        )

    rejection_reason = "; ".join(rejection_reasons) if rejection_reasons else None

    return CandidateRecord(
        solver_id=effective_solver_id,
        solver_status=candidate.solver_status or "UNKNOWN",
        assignment=dict(candidate.assignment) if candidate.assignment is not None else None,
        solver_reported_objective=candidate.solver_reported_objective,
        solver_metadata=dict(candidate.metadata) if candidate.metadata is not None else None,
        validation_report=report,
        recalculated_objective=report.recalculated_objective,
        objective_integrity_status=report.objective_integrity_status,
        is_accepted=is_accepted,
        rejection_reason=rejection_reason,
        is_execution_failure=False,
        execution_error=None,
    )


def solve_competition(
    problem: ResourceAllocationProblem,
    requested_mode: str = COMPARE_MODE,
    threshold: int = DEFAULT_EXACT_SEARCH_SPACE_LIMIT,
    safety_guard: int = DEFAULT_EXACT_SAFETY_GUARD,
    allow_unsafe_exact: bool = False,
    registry: Optional[SolverRegistry] = None,
    candidate_pool_injected: Optional[List[CandidateAssignment]] = None,
    include_quantum: bool = False,
    quantum_config: Optional[Dict[str, Any]] = None,
    cp_sat_config: Optional[Dict[str, Any]] = None,
    adaptive_lns_config: Optional[Dict[str, Any]] = None,
    prefer_cp_sat: bool = True,
    **unused: Any,
) -> CompetitionResult:
    """Execute multi-solver competition according to structured execution plan.

    Workflow:
    1. Build execution plan.
    2. Execute solvers via adapters or evaluate injected candidate pool.
    3. Pass every candidate through independent validator.
    4. Select winner deterministically using recalculated objective.
    5. Handle failure isolation (one solver failure does not destroy competition).
    """
    if isinstance(problem, SchedulingProblem):
        from qit_solver.scheduling_service import scheduling_competition
        return scheduling_competition(problem, requested_mode=requested_mode, threshold=threshold,
                                      safety_guard=safety_guard, allow_unsafe_exact=allow_unsafe_exact,
                                      registry=registry, candidate_pool_injected=candidate_pool_injected,
                                      include_quantum=include_quantum, cp_sat_config=cp_sat_config, **unused)
    if registry is None:
        registry = create_default_registry()
    if requested_mode in CONTROL_SOLVER_IDS and not registry.has(requested_mode):
        register_control_solvers(registry)
    if requested_mode == CP_SAT_SOLVER_ID and not registry.has(requested_mode):
        register_cp_sat_solver(registry)

    plan = build_execution_plan(
        problem=problem,
        requested_mode=requested_mode,
        threshold=threshold,
        safety_guard=safety_guard,
        allow_unsafe_exact=allow_unsafe_exact,
        include_quantum=include_quantum,
        prefer_cp_sat=prefer_cp_sat,
    )


    records: List[CandidateRecord] = []
    diagnostics: Dict[str, Any] = {
        "execution_notes": [],
    }

    if candidate_pool_injected is not None:
        # Injected candidates path for tests / validation seam: evaluate each retaining provenance
        for cand in candidate_pool_injected:
            rec = validate_and_record_candidate(problem, cand)
            records.append(rec)
    else:
        # Run solvers in plan.solvers_to_execute
        for sid in plan.solvers_to_execute:
            if not registry.has(sid):
                records.append(
                    CandidateRecord(
                        solver_id=sid,
                        solver_status="ERROR",
                        assignment=None,
                        solver_reported_objective=None,
                        solver_metadata=None,
                        validation_report=None,
                        recalculated_objective=None,
                        objective_integrity_status="UNCHECKED",
                        is_accepted=False,
                        rejection_reason=f"Solver '{sid}' not found in registry.",
                        is_execution_failure=True,
                        execution_error=f"Solver '{sid}' not registered.",
                    )
                )
                continue

            adapter = registry.get(sid)

            # Check capability
            cap = adapter.can_solve(problem)
            if not cap.can_solve:
                records.append(
                    CandidateRecord(
                        solver_id=sid,
                        solver_status="INCAPABLE",
                        assignment=None,
                        solver_reported_objective=None,
                        solver_metadata=None,
                        validation_report=None,
                        recalculated_objective=None,
                        objective_integrity_status="UNCHECKED",
                        is_accepted=False,
                        rejection_reason=cap.reason or "Solver incapable of solving problem.",
                        is_execution_failure=True,
                        execution_error=cap.reason,
                    )
                )
                continue

            # Execute with failure isolation
            try:
                if sid == CP_SAT_SOLVER_ID:
                    solver_cfg = cp_sat_config
                elif sid in (ADAPTIVE_LNS_SOLVER_ID, ADAPTIVE_LNS_MATCHED_SOLVER_ID):
                    solver_cfg = adaptive_lns_config or cp_sat_config
                elif sid == QUANTUM_LOCAL_SOLVER_ID or sid in CONTROL_SOLVER_IDS:
                    solver_cfg = quantum_config
                else:
                    solver_cfg = None
                cand = adapter.solve(problem, config=solver_cfg)
                # Verify that candidate provenance matches the executed adapter
                if cand.solver_id and cand.solver_id != sid:
                    raise SolverExecutionError(
                        f"Solver adapter '{sid}' emitted candidate with conflicting provenance '{cand.solver_id}'."
                    )
                cand_fixed = CandidateAssignment(
                    assignment=cand.assignment,
                    solver_reported_objective=cand.solver_reported_objective,
                    solver_id=sid,
                    solver_status=cand.solver_status,
                    metadata=cand.metadata,
                )
                rec = validate_and_record_candidate(problem, cand_fixed, claimed_solver_id=sid)
                if rec.is_accepted:
                    rec = replace(rec, execution_proof=_mint_exact_execution_proof(problem, adapter, rec.assignment, cand.solver_status))
                records.append(rec)
            except MemoryError:
                raise
            except Exception as exc:
                records.append(
                    CandidateRecord(
                        solver_id=sid,
                        solver_status="FAILED",
                        assignment=None,
                        solver_reported_objective=None,
                        solver_metadata=None,
                        validation_report=None,
                        recalculated_objective=None,
                        objective_integrity_status="UNCHECKED",
                        is_accepted=False,
                        rejection_reason=f"Solver execution failed: {exc}",
                        is_execution_failure=True,
                        execution_error=str(exc),
                        execution_exception=exc,
                    )
                )

    # Determine counts
    candidate_count = len(records)
    accepted_count = sum(1 for r in records if r.is_accepted)
    rejected_count = sum(1 for r in records if not r.is_accepted and not r.is_execution_failure)
    failure_count = sum(1 for r in records if r.is_execution_failure)
    skipped_count = len(plan.skipped_solvers)

    winner_record = select_best_valid_candidate(records)

    winner_solver = winner_record.solver_id if winner_record else None
    winner_assignment = winner_record.assignment if winner_record else None
    winner_recalculated_objective = winner_record.recalculated_objective if winner_record else None
    winner_validation_status = (
        winner_record.validation_report.validation_status
        if (winner_record and winner_record.validation_report)
        else None
    )

    return CompetitionResult(
        problem_id=problem.problem_id,
        problem_type=problem.problem_type,
        requested_mode=requested_mode,
        execution_plan=plan,
        candidate_count=candidate_count,
        accepted_candidate_count=accepted_count,
        rejected_candidate_count=rejected_count,
        skipped_solver_count=skipped_count,
        execution_failure_count=failure_count,
        winner_solver=winner_solver,
        winner_assignment=winner_assignment,
        winner_recalculated_objective=winner_recalculated_objective,
        winner_validation_status=winner_validation_status,
        candidates=records,
        diagnostics=diagnostics,
    )


def solve(
    problem: ResourceAllocationProblem,
    solver_id: str = AUTO_SOLVER_ID,
    candidate: Optional[CandidateAssignment] = None,
    threshold: int = DEFAULT_EXACT_SEARCH_SPACE_LIMIT,
    safety_guard: int = DEFAULT_EXACT_SAFETY_GUARD,
    allow_unsafe_exact: bool = False,
    registry: Optional[SolverRegistry] = None,
    include_quantum: bool = False,
    quantum_config: Optional[Dict[str, Any]] = None,
    cp_sat_config: Optional[Dict[str, Any]] = None,
    adaptive_lns_config: Optional[Dict[str, Any]] = None,
    prefer_cp_sat: bool = True,
    **unused: Any,
) -> SolverResult:
    """Solve a canonical problem, independently validate the candidate, and return structured result.

    The orchestration layer MUST validate the candidate before returning success.
    If candidate validation fails, it must NOT return the solution as successful.

    Args:
        problem: Canonical ResourceAllocationProblem instance.
        solver_id: Target solver identifier ('auto', 'exact_reference', 'classical_heuristic', 'quantum_local', 'compare').
                   Default is 'auto' (deterministic selection based on search space).
        candidate: Optional precomputed candidate assignment. If omitted, solver adapters are invoked.
        threshold: Search-space size limit for automatic exact_reference selection.
        safety_guard: Search-space size limit protecting against accidental massive exact runs.
        allow_unsafe_exact: Explicit opt-in flag permitting exact solving beyond safety_guard.
        registry: Optional custom SolverRegistry.
        include_quantum: Explicit flag permitting quantum_local participation in comparison mode.

    Returns:
        SolverResult with independent validation and recalculated objective.

    Raises:
        SolverExecutionError: If solver execution fails, solver is unsupported, or safety guard is tripped.
        SolutionValidationError: If candidate solution fails validation (feasibility or objective integrity).
    """
    if isinstance(problem, SchedulingProblem):
        from qit_solver.scheduling_service import solve_scheduling
        return solve_scheduling(problem, solver_id=solver_id, candidate=candidate,
                                threshold=threshold, safety_guard=safety_guard,
                                allow_unsafe_exact=allow_unsafe_exact, registry=registry,
                                include_quantum=include_quantum, cp_sat_config=cp_sat_config, **unused)
    if not isinstance(problem, ResourceAllocationProblem):
        raise ProblemValidationError(f"Unsupported problem type {getattr(problem, 'problem_type', None)!r}")
    if candidate is not None and not isinstance(candidate, CandidateAssignment):
        raise SolutionValidationError("Candidate belongs to another problem family")
    if solver_id not in SUPPORTED_SOLVER_IDS:
        raise SolverExecutionError(
            f"Unsupported solver_id '{solver_id}'. Supported: {list(SUPPORTED_SOLVER_IDS)}"
        )

    estimated_search_space = compute_exact_search_space(problem)

    if registry is None:
        registry = create_default_registry()
    if solver_id in CONTROL_SOLVER_IDS and not registry.has(solver_id):
        register_control_solvers(registry)

    # If candidate is directly provided (Task 1 / Task 2 test seam)
    if candidate is not None:
        # Determine candidate solver identity
        candidate_solver = candidate.solver_id or (
            solver_id if solver_id != AUTO_SOLVER_ID and solver_id != COMPARE_MODE else "unknown"
        )
        # Provenance check: if candidate has explicit solver_id that contradicts explicit requested solver,
        # do not allow silent masquerading!
        if (
            candidate.solver_id is not None
            and solver_id in (EXACT_REFERENCE_SOLVER_ID, CLASSICAL_HEURISTIC_SOLVER_ID, QUANTUM_LOCAL_SOLVER_ID)
            and candidate.solver_id != solver_id
        ):
            raise SolverExecutionError(
                f"Candidate solver provenance '{candidate.solver_id}' contradicts requested solver '{solver_id}'."
            )

        # Independent validation
        rec = validate_and_record_candidate(problem, candidate, claimed_solver_id=candidate_solver)
        report = rec.validation_report
        assert report is not None

        if not report.is_feasible or not report.is_structurally_valid:
            error_details = "; ".join(report.error_messages)
            raise SolutionValidationError(
                f"Candidate solution from solver '{candidate_solver}' failed independent validation: {error_details}"
            )

        if report.objective_integrity_status == OBJECTIVE_INTEGRITY_MISMATCH:
            raise SolutionValidationError(
                f"Candidate solution from solver '{candidate_solver}' failed independent objective integrity validation: "
                f"solver reported objective {candidate.solver_reported_objective}, "
                f"but independently recalculated objective is {report.recalculated_objective}."
            )

        result_metadata: Dict[str, Any] = {}
        if candidate.metadata:
            result_metadata.update(candidate.metadata)
        result_metadata["requested_solver"] = solver_id
        result_metadata["selected_solver"] = candidate_solver
        result_metadata["estimated_exact_search_space"] = estimated_search_space
        result_metadata["exact_selection_threshold"] = threshold
        result_metadata["selection_reason"] = (
            f"Evaluated precomputed candidate with provenance '{candidate_solver}'."
        )
        # Set after caller metadata so an injected candidate cannot claim service execution.
        result_metadata["candidate_source"] = INJECTED_CANDIDATE

        return SolverResult(
            problem_id=problem.problem_id,
            problem_type=problem.problem_type,
            solver_id=candidate_solver,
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
            resource_workload=dict(report.resource_workload) if report.resource_workload is not None else None,
        )

    # If comparison mode was requested on solve(), run competition and return winner SolverResult
    if solver_id == COMPARE_MODE:
        comp_res = solve_competition(
            problem=problem,
            requested_mode=COMPARE_MODE,
            threshold=threshold,
            safety_guard=safety_guard,
            allow_unsafe_exact=allow_unsafe_exact,
            registry=registry,
            include_quantum=include_quantum,
            quantum_config=quantum_config,
            cp_sat_config=cp_sat_config,
            prefer_cp_sat=prefer_cp_sat,
        )

        if comp_res.winner_solver is None or comp_res.winner_assignment is None:
            # A proof of infeasibility from any candidate wins over "no valid candidate": exact_reference
            # (exhaustive search) or classical_heuristic (a task with no eligible, skill-compatible
            # option, #492 coordinator finding 1). Candidate order keeps exact_reference first.
            proof = next((r.execution_exception for r in comp_res.candidates
                          if isinstance(r.execution_exception, InfeasibleAllocationError)), None)
            if proof is not None:
                raise proof
            cp_sat_rec = next((r for r in comp_res.candidates if r.solver_id == CP_SAT_SOLVER_ID), None)
            if cp_sat_rec and cp_sat_rec.solver_status == "INFEASIBLE":
                raise InfeasibleAllocationError(
                    f"Problem proved infeasible by solver '{cp_sat_rec.solver_id}'."
                )
            # #492: stable prefix lets the HTTP worker map this to a 422 NO_VALID_CANDIDATE instead of
            # the generic solver_error (500). Infeasibility is NOT proven here (exact/cp_sat did not prove it).
            raise SolverExecutionError(
                f"NO_VALID_CANDIDATE: Competition mode failed: no valid candidate solution produced across {comp_res.candidate_count} candidates "
                f"({comp_res.accepted_candidate_count} accepted, {comp_res.rejected_candidate_count} rejected, "
                f"{comp_res.execution_failure_count} execution failures)."
            )

        # Retrieve winner candidate record
        winner_record = next(c for c in comp_res.candidates if c.solver_id == comp_res.winner_solver and c.is_accepted)
        assert winner_record.validation_report is not None

        result_metadata = {}
        if winner_record.solver_metadata:
            result_metadata.update(winner_record.solver_metadata)
        result_metadata["requested_solver"] = COMPARE_MODE
        result_metadata["selected_solver"] = comp_res.winner_solver
        result_metadata["estimated_exact_search_space"] = estimated_search_space
        result_metadata["exact_selection_threshold"] = threshold
        result_metadata["selection_reason"] = comp_res.execution_plan.reason
        result_metadata["competition"] = comp_res.to_dict()
        result_metadata["candidate_source"] = SOLVER_EXECUTION

        return SolverResult(
            problem_id=problem.problem_id,
            problem_type=problem.problem_type,
            solver_id=comp_res.winner_solver,
            solver_status=winner_record.solver_status,
            assignment=dict(comp_res.winner_assignment),
            solver_reported_objective=winner_record.solver_reported_objective,
            recalculated_objective=comp_res.winner_recalculated_objective,
            is_feasible=winner_record.validation_report.is_feasible,
            resource_usage=dict(winner_record.validation_report.resource_usage),
            validation_status=winner_record.validation_report.validation_status,
            validation_report=winner_record.validation_report,
            objective_integrity_status=winner_record.objective_integrity_status,
            is_objective_consistent=winner_record.validation_report.is_objective_consistent,
            metadata=result_metadata,
            execution_proof=winner_record.execution_proof,
            resource_workload=dict(winner_record.validation_report.resource_workload) if winner_record.validation_report.resource_workload is not None else None,
        )

    # Standard solve mode (auto, exact_reference, classical_heuristic)
    # Check exact safety guard if exact_reference is requested
    if solver_id == EXACT_REFERENCE_SOLVER_ID:
        if estimated_search_space > safety_guard and not allow_unsafe_exact:
            raise SolverExecutionError(
                f"Accidental massive exhaustive enumeration prevented: estimated search space "
                f"({estimated_search_space}) exceeds exact safety guard ({safety_guard}). "
                f"To run exact_reference anyway, explicitly pass allow_unsafe_exact=True "
                f"(or CLI option --allow-unsafe-exact)."
            )

    comp_res = solve_competition(
        problem=problem,
        requested_mode=solver_id,
        threshold=threshold,
        safety_guard=safety_guard,
        allow_unsafe_exact=allow_unsafe_exact,
        registry=registry,
        quantum_config=quantum_config,
        cp_sat_config=cp_sat_config,
        adaptive_lns_config=adaptive_lns_config,
        prefer_cp_sat=prefer_cp_sat,
    )

    if comp_res.winner_solver is None or comp_res.winner_assignment is None:
        # Check if there was an execution failure or rejection
        if comp_res.candidates:
            first_record = comp_res.candidates[0]
            if first_record.is_execution_failure:
                if isinstance(first_record.execution_exception, InfeasibleAllocationError):
                    raise first_record.execution_exception
                raise SolverExecutionError(
                    f"Solver '{first_record.solver_id}' failed: {first_record.execution_error or first_record.rejection_reason}"
                )
            if not first_record.is_accepted:
                if first_record.solver_status == "INFEASIBLE":
                    raise InfeasibleAllocationError(
                        f"Problem proved infeasible by solver '{first_record.solver_id}'."
                    )
                if first_record.solver_status == "TIMEOUT":
                    raise SolverExecutionError(
                        f"SOLVER_TIMEOUT: Solver '{first_record.solver_id}' timed out before finding a feasible solution."
                    )
                if first_record.solver_status == "UNKNOWN":
                    raise SolverExecutionError(
                        f"SOLVER_UNKNOWN: Solver '{first_record.solver_id}' returned UNKNOWN status without finding a feasible solution."
                    )
                if first_record.validation_report and not first_record.validation_report.is_feasible:
                    raise SolutionValidationError(
                        f"Candidate solution from solver '{first_record.solver_id}' failed independent validation: "
                        + "; ".join(first_record.validation_report.error_messages)
                    )
                if first_record.objective_integrity_status == OBJECTIVE_INTEGRITY_MISMATCH:
                    raise SolutionValidationError(
                        f"Candidate solution from solver '{first_record.solver_id}' failed independent objective integrity validation: "
                        f"solver reported objective {first_record.solver_reported_objective}, "
                        f"but independently recalculated objective is {first_record.recalculated_objective}."
                    )
        raise SolverExecutionError(f"No valid candidate solution produced for problem '{problem.problem_id}'.")

    winner_record = next(c for c in comp_res.candidates if c.solver_id == comp_res.winner_solver and c.is_accepted)
    assert winner_record.validation_report is not None

    result_metadata = {}
    if winner_record.solver_metadata:
        result_metadata.update(winner_record.solver_metadata)
    result_metadata["requested_solver"] = solver_id
    result_metadata["selected_solver"] = comp_res.winner_solver
    result_metadata["estimated_exact_search_space"] = estimated_search_space
    result_metadata["exact_selection_threshold"] = threshold
    result_metadata["selection_reason"] = comp_res.execution_plan.reason
    result_metadata["candidate_source"] = SOLVER_EXECUTION

    return SolverResult(
        problem_id=problem.problem_id,
        problem_type=problem.problem_type,
        solver_id=comp_res.winner_solver,
        solver_status=winner_record.solver_status,
        assignment=dict(comp_res.winner_assignment),
        solver_reported_objective=winner_record.solver_reported_objective,
        recalculated_objective=comp_res.winner_recalculated_objective,
        is_feasible=winner_record.validation_report.is_feasible,
        resource_usage=dict(winner_record.validation_report.resource_usage),
        validation_status=winner_record.validation_report.validation_status,
        validation_report=winner_record.validation_report,
        objective_integrity_status=winner_record.objective_integrity_status,
        is_objective_consistent=winner_record.validation_report.is_objective_consistent,
        metadata=result_metadata,
        execution_proof=winner_record.execution_proof,
        resource_workload=dict(winner_record.validation_report.resource_workload) if winner_record.validation_report.resource_workload is not None else None,
    )
