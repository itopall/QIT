"""Scheduling orchestration using the shared solver registry and explicit validation boundary."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from qit_solver.exceptions import SolutionValidationError, SolverExecutionError
from qit_solver.optimality import INJECTED_CANDIDATE, SOLVER_EXECUTION, _mint_exact_execution_proof
from qit_solver.registry import SolverRegistry, create_default_registry
from qit_solver.scheduling import (EXACT_AUTO_THRESHOLD, EXACT_SAFETY_BOUND,
    SchedulingCandidate, SchedulingProblem, estimate_exact_complexity,
    normalize_scheduling_objective, validate_scheduling_candidate)


@dataclass(frozen=True)
class SchedulingResult:
    problem_id: str
    problem_type: str
    requested_solver_mode: str
    selected_solver: str
    validation_status: str
    objective_name: str
    objective_value: float
    solution: List[Dict[str, Any]]
    metadata: Dict[str, Any]
    problem: Optional[Dict[str, Any]] = None
    # Process-local exact execution proof (qit_solver.optimality); never serialized, compared or shown.
    execution_proof: Any = field(default=None, repr=False, compare=False)

    def to_dict(self) -> Dict[str, Any]:
        data = vars(self).copy()
        data.pop("execution_proof")
        if self.problem is None:
            data.pop("problem")
        data["recalculated_objective"] = self.objective_value
        data["objective_name"] = self.objective_name
        data["objective_value"] = self.objective_value
        return data


@dataclass(frozen=True)
class SchedulingCompetitionResult:
    problem_id: str
    problem_type: str
    requested_mode: str
    estimated_exact_complexity: int
    threshold: int
    candidates: List[Dict[str, Any]]
    winner_solver: Optional[str]
    winner_recalculated_objective: Optional[float]
    winner_solution: Optional[List[Dict[str, Any]]]
    winner_validation_status: Optional[str]
    skipped_solvers: Dict[str, str]
    winner_objective_name: str = "makespan"
    problem: Optional[Dict[str, Any]] = None
    # Process-local exact execution proof (qit_solver.optimality); never serialized, compared or shown.
    winner_execution_proof: Any = field(default=None, repr=False, compare=False)

    def to_dict(self) -> Dict[str, Any]:
        d = vars(self).copy()
        d.pop("winner_execution_proof")
        d.update({"requested_solver_mode": self.requested_mode, "selected_solver": self.winner_solver,
                  "validation_status": self.winner_validation_status or "INVALID",
                  "objective_name": self.winner_objective_name, "objective_value": self.winner_recalculated_objective,
                  "solution": self.winner_solution,
                  "metadata": {"estimated_exact_complexity": self.estimated_exact_complexity,
                               "threshold": self.threshold, "skipped_solvers": self.skipped_solvers}})
        if self.problem is None:
            d.pop("problem")
        return d


def scheduling_competition(
    problem: SchedulingProblem, requested_mode: str = "compare", threshold: int = EXACT_AUTO_THRESHOLD,
    safety_guard: int = EXACT_SAFETY_BOUND, allow_unsafe_exact: bool = False,
    registry: Optional[SolverRegistry] = None,
    candidate_pool_injected: Optional[List[SchedulingCandidate]] = None,
    include_quantum: bool = False,
    objective: Optional[str] = None,
    **unused: Any,
) -> SchedulingCompetitionResult:
    if requested_mode not in ("auto", "compare", "exact_reference", "classical_heuristic", "cp_sat", "quantum_local", "adaptive_lns", "adaptive_lns_matched"):
        raise SolverExecutionError(f"Unsupported solver mode {requested_mode!r}")
    if requested_mode in ("quantum_local", "adaptive_lns", "adaptive_lns_matched"):
        raise SolverExecutionError(f"Unsupported capability: {requested_mode} cannot solve parallel_machine_scheduling")
    if registry is None:
        registry = create_default_registry()
    estimate = estimate_exact_complexity(problem)
    limit = min(safety_guard, EXACT_SAFETY_BOUND)
    if requested_mode == "exact_reference" and estimate > limit:
        raise SolverExecutionError(f"Scheduling exact safety bound exceeded: {estimate} > {limit}")
    if requested_mode == "auto":
        if problem.has_multi_operations():
            ids = ["cp_sat"]
        elif problem.has_setup_times():
            ids = ["exact_reference" if estimate <= min(threshold, limit) else "cp_sat"]
        else:
            ids = ["exact_reference" if estimate <= min(threshold, limit) else "classical_heuristic"]
    elif requested_mode == "compare":
        if problem.has_multi_operations():
            ids = ["cp_sat"]
        elif problem.has_setup_times():
            ids = (["exact_reference"] if estimate <= limit else []) + ["cp_sat"]
        else:
            ids = (["exact_reference"] if estimate <= limit else []) + ["classical_heuristic"]
    else:
        ids = [requested_mode]
    skipped = {}
    if requested_mode == "compare" and estimate > limit and not problem.has_multi_operations():
        skipped["exact_reference"] = f"Estimated complexity {estimate} exceeds safety bound {limit}"
    if include_quantum:
        skipped["quantum_local"] = "Unsupported capability for parallel_machine_scheduling"

    req_obj = unused.get("objective") or objective
    cp_cfg_obj = (unused.get("cp_sat_config") or {}).get("objective") or (unused.get("config") or {}).get("objective")
    if req_obj is not None and cp_cfg_obj is not None:
        if normalize_scheduling_objective(req_obj) != normalize_scheduling_objective(cp_cfg_obj):
            raise SolverExecutionError(
                f"Conflicting objectives specified: objective {req_obj!r} contradicts cp_sat.objective {cp_cfg_obj!r}"
            )

    eff_objective = (
        req_obj
        or cp_cfg_obj
        or "makespan"
    )

    records: List[Dict[str, Any]] = []
    successful = []
    proofs: Dict[int, Any] = {}
    inputs = [(c.solver_id, c) for c in candidate_pool_injected] if candidate_pool_injected is not None else [(sid, None) for sid in ids]
    for sid, supplied in inputs:
        try:
            if sid not in ("exact_reference", "classical_heuristic", "cp_sat"):
                raise SolverExecutionError(f"Unsupported capability: {sid} cannot solve parallel_machine_scheduling")
            if problem.has_multi_operations() and sid in ("exact_reference", "classical_heuristic"):
                raise SolverExecutionError(f"Unsupported capability: {sid} does not support multi-operation scheduling; use cp_sat")
            if problem.has_setup_times() and sid == "classical_heuristic":
                raise SolverExecutionError(f"Unsupported capability: {sid} does not support sequence-dependent setup times; use cp_sat")
            if supplied is None:
                adapter = registry.get(sid)
                capability = adapter.can_solve(problem)
                if not capability.can_solve or problem.problem_type not in adapter.supported_problem_families:
                    raise SolverExecutionError(capability.reason or f"Unsupported capability for {sid}")
                cfg = dict(unused.get("cp_sat_config") or unused.get("config") or {})
                cfg.setdefault("objective", eff_objective)
                candidate = adapter.solve(problem, config=cfg)
                if not isinstance(candidate, SchedulingCandidate) or candidate.solver_id != sid:
                    raise SolverExecutionError(f"Solver {sid!r} returned wrong candidate family or provenance")
            else:
                candidate = supplied
            if problem.machine_calendars is not None and candidate.solver_status == "OPTIMAL" and supplied is not None:
                candidate = SchedulingCandidate(candidate.scheduled_jobs, candidate.solver_id, "SUCCESS",
                                                candidate.reported_makespan, {},
                                                objective_name=candidate.objective_name,
                                                reported_objective=candidate.reported_objective)
            report = validate_scheduling_candidate(problem, candidate, objective=eff_objective)
            reported_obj = candidate.reported_objective if candidate.reported_objective is not None else candidate.reported_makespan
            record = {"solver_id": sid, "solver_status": candidate.solver_status,
                      "solution": [x.to_dict() for x in candidate.scheduled_jobs if hasattr(x, "to_dict")],
                      "solver_reported_objective": reported_obj,
                      "recalculated_objective": report.recalculated_objective,
                      "objective_name": report.objective_name,
                      "is_accepted": report.validation_status == "VALID",
                      "validation_report": report.to_dict(), "solver_metadata": candidate.metadata}
            records.append(record)
            if record["is_accepted"]:
                if supplied is None:
                    proofs[id(record)] = _mint_exact_execution_proof(
                        problem, adapter, record["solution"], solver_status=candidate.solver_status
                    )
                successful.append(record)
        except Exception as exc:
            records.append({"solver_id": sid, "solver_status": "FAILED", "is_accepted": False,
                            "is_execution_failure": True, "execution_error": str(exc)})
    priority = {"exact_reference": 0, "cp_sat": 1, "classical_heuristic": 2}
    if problem.machine_calendars is not None:
        for sid_check in ("exact_reference", "cp_sat"):
            fail_msg = next((r.get("execution_error", "") for r in records if r.get("solver_id") == sid_check and r.get("is_execution_failure")), "")
            if fail_msg and not fail_msg.startswith("NO_FEASIBLE_SCHEDULE"):
                raise SolverExecutionError(fail_msg)
    def tie_breaker(r: Dict[str, Any]) -> float:
        # min_tardy_jobs is lexicographic: equal tardy counts are ranked by recalculated total tardiness.
        if normalize_scheduling_objective(eff_objective) != "min_tardy_jobs":
            return 0
        return (r.get("validation_report") or {}).get("metrics", {}).get("total_tardiness") or 0

    winner = min(successful, key=lambda r: (r["recalculated_objective"], tie_breaker(r), priority.get(r["solver_id"], 99),
                                            str(r["solution"]))) if successful else None
    winner_obj_name = winner.get("objective_name", eff_objective) if winner else eff_objective
    return SchedulingCompetitionResult(problem.problem_id, problem.problem_type, requested_mode,
                                       estimate, threshold, records, winner["solver_id"] if winner else None,
                                       winner["recalculated_objective"] if winner else None,
                                       winner["solution"] if winner else None,
                                       "VALID" if winner else None, skipped,
                                       winner_objective_name=winner_obj_name,
                                       problem=problem.to_dict() if problem.machine_calendars is not None else None,
                                       winner_execution_proof=proofs.get(id(winner)) if winner else None)


def solve_scheduling(problem: SchedulingProblem, solver_id: str = "auto",
                     candidate: Optional[SchedulingCandidate] = None, **kwargs: Any) -> SchedulingResult:
    if candidate is not None and not isinstance(candidate, SchedulingCandidate):
        raise SolutionValidationError("Candidate belongs to another problem family")
    if candidate is not None and solver_id not in ("auto", "compare", candidate.solver_id):
        raise SolverExecutionError("Candidate solver provenance contradicts requested solver")
    comp = scheduling_competition(problem, requested_mode=solver_id,
                                  candidate_pool_injected=[candidate] if candidate is not None else None, **kwargs)
    if comp.winner_solver is None:
        if candidate is not None:
            raise SolutionValidationError("Scheduling candidate failed independent validation: " +
                                          str(comp.candidates[0].get("validation_report", {}).get("error_messages", [])))
        if problem.machine_calendars is not None and solver_id == "compare":
            exact = next((r.get("execution_error", "") for r in comp.candidates if r.get("solver_id") == "exact_reference"), "")
            if exact.startswith("NO_FEASIBLE_SCHEDULE"):
                raise SolverExecutionError(exact)
            for record in comp.candidates:
                error = record.get("execution_error", "")
                if error and not error.startswith(("NO_FEASIBLE_SCHEDULE", "HEURISTIC_NO_SCHEDULE")):
                    raise SolverExecutionError(error)
        if solver_id != "compare" and comp.candidates and comp.candidates[0].get("is_execution_failure"):
            raise SolverExecutionError(comp.candidates[0]["execution_error"])
        raise SolverExecutionError("No valid Scheduling candidate produced")
    winner_record = next(r for r in comp.candidates if r.get("is_accepted") and r["solver_id"] == comp.winner_solver)
    metadata = dict(winner_record.get("solver_metadata") or {})
    val_report = winner_record.get("validation_report", {})
    if "metrics" in val_report:
        metadata["metrics"] = val_report["metrics"]
    metadata.update({"estimated_exact_complexity": comp.estimated_exact_complexity,
                     "threshold": comp.threshold,
                     "selection_reason": f"{solver_id}: selected {comp.winner_solver} from complexity {comp.estimated_exact_complexity}",
                     # Set after solver metadata so an injected candidate cannot claim service execution.
                     "solver_status": winner_record.get("solver_status"),
                     "candidate_source": INJECTED_CANDIDATE if candidate is not None else SOLVER_EXECUTION})
    if solver_id == "compare":
        metadata["competition"] = comp.to_dict()
    return SchedulingResult(problem.problem_id, problem.problem_type, solver_id, comp.winner_solver,
                            "VALID", comp.winner_objective_name, comp.winner_recalculated_objective,
                            comp.winner_solution, metadata,
                            problem.to_dict() if problem.machine_calendars is not None else None,
                            comp.winner_execution_proof)
