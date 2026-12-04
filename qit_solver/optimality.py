"""Single optimality-proof rule shared by service results, decision, HTTP evidence and benchmark."""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, Mapping

from qit_solver.constants import CP_SAT_SOLVER_ID, EXACT_REFERENCE_SOLVER_ID

PROVEN_OPTIMAL = "PROVEN_OPTIMAL"
NO_PROOF = "NONE"
SOLVER_EXECUTION = "solver_execution"
INJECTED_CANDIDATE = "injected_candidate"
# The only methods whose completion enumerates the full model search space.
EXHAUSTIVE_METHODS = {
    "constrained_resource_allocation": "exhaustive_enumeration",
    "parallel_machine_scheduling": "exhaustive_order_and_machine_enumeration",
}
# Trust boundary: result dicts and their metadata are caller-controlled data. The only trusted proof
# source is an _ExactExecutionProof that the service attaches to the result object right after the
# built-in exact adapter itself produced and independently validated the solution. It is never part of
# to_dict()/JSON, so serialized, hand-built or other-process results cannot prove optimality and yield NONE.
# Not a portable certificate: code running in the same process with access to private names is out of scope.
_MINT = object()


class _ExactExecutionProof:
    """Immutable, module-private record binding one exact execution to its problem and solution digests."""

    __slots__ = ("problem_digest", "solution_digest")

    def __init__(self, token: object, problem_digest: str, solution_digest: str) -> None:
        if token is not _MINT:
            raise TypeError("exact execution proofs are minted by the solver service only")
        object.__setattr__(self, "problem_digest", problem_digest)
        object.__setattr__(self, "solution_digest", solution_digest)

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError("exact execution proof is immutable")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("exact execution proof is immutable")

    def __reduce__(self) -> Any:
        raise TypeError("exact execution proofs are process-local and cannot be serialized")

    def __copy__(self) -> "_ExactExecutionProof":
        return self

    def __deepcopy__(self, memo: Any) -> "_ExactExecutionProof":
        return self

    def __repr__(self) -> str:
        return "<exact execution proof>"


def _digest(payload: Any) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _execution_digests(problem: Any, solution: Any) -> tuple[str, str] | None:
    """Digests of the full canonical problem and the solution; None when either is malformed."""
    try:
        if problem.problem_type == "parallel_machine_scheduling":
            entries = sorted(
                (x["job_id"], x["machine_id"], x["start_time"], x["completion_time"]) +
                ((x["operation_id"],) if "operation_id" in x and x["operation_id"] is not None else ())
                for x in solution
            )
        else:
            entries = sorted(dict(solution).items())
        return _digest(problem.to_dict()), _digest(entries)
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def _mint_exact_execution_proof(problem: Any, adapter: Any, solution: Any, solver_status: str = "OPTIMAL") -> "_ExactExecutionProof | None":
    """Called by the service only, after independent validation; a subclass or impersonating adapter gets None."""
    from qit_solver.adapter import CPSATSolverAdapter, ExactReferenceAdapter
    if type(adapter) is ExactReferenceAdapter:
        pass
    elif type(adapter) is CPSATSolverAdapter and solver_status == "OPTIMAL":
        pass
    else:
        return None
    digests = _execution_digests(problem, solution)
    return None if digests is None else _ExactExecutionProof(_MINT, *digests)


def _proof_matches(problem: Any, data: Mapping[str, Any], proof: Any) -> bool:
    if type(proof) is not _ExactExecutionProof:
        return False
    if problem.problem_type == "parallel_machine_scheduling":
        solution = data.get("solution")
    else:
        solution = data.get("assignment")
        if "solution" in data and data.get("solution") != solution:
            return False
    digests = _execution_digests(problem, solution)
    return digests is not None and digests == (proof.problem_digest, proof.solution_digest)


def reported_solver_status(data: Mapping[str, Any]) -> str | None:
    """Explicit solver status only; never inferred from the solver name. Conflicts yield None."""
    metadata = data.get("metadata") or {}
    values = {v for v in (data.get("solver_status"), metadata.get("solver_status")) if v is not None}
    return values.pop() if len(values) == 1 else None


def proof_status(problem: Any, result: Any, report: Any) -> str:
    """PROVEN_OPTIMAL requires every signal below; a solver name or status alone is never enough.

    - result is a service SolverResult/SchedulingResult object (never a dict) whose execution proof says
      the built-in exact adapter produced exactly this solution for exactly this problem (metadata fields
      below are consistency checks, never proof sources);
    - the result belongs to this problem and the independent revalidation is VALID with a matching objective;
    - solver identity is exact_reference or cp_sat and consistent across all identity fields;
    - explicit solver status OPTIMAL;
    - the family's exhaustive method (or CP-SAT certified zero gap), executed by the service rather than injected;
    - calendar scheduling additionally reports a completed search.
    """
    from qit_solver.scheduling_service import SchedulingResult
    from qit_solver.service import SolverResult
    if type(result) not in (SolverResult, SchedulingResult) or report is None:
        return NO_PROOF
    data = result.to_dict()
    metadata = data.get("metadata") or {}
    if not isinstance(metadata, Mapping):
        return NO_PROOF
    if data.get("problem_id") != problem.problem_id or data.get("problem_type") != problem.problem_type:
        return NO_PROOF
    if data.get("validation_status") != "VALID" or getattr(report, "validation_status", None) != "VALID":
        return NO_PROOF
    if getattr(report, "objective_integrity_status", None) != "MATCH":
        return NO_PROOF
    res_obj = getattr(result, "objective_name", None)
    rep_obj = getattr(report, "objective_name", None)
    if res_obj and rep_obj and res_obj != rep_obj:
        return NO_PROOF
    identities = {data.get(k) for k in ("selected_solver", "solver_id")} | {metadata.get("selected_solver")}
    identities.discard(None)
    if identities == {EXACT_REFERENCE_SOLVER_ID}:
        if reported_solver_status(data) != "OPTIMAL":
            return NO_PROOF
        if metadata.get("method") != EXHAUSTIVE_METHODS.get(problem.problem_type):
            return NO_PROOF
        if metadata.get("candidate_source") != SOLVER_EXECUTION:
            return NO_PROOF
        if getattr(problem, "machine_calendars", None) is not None and metadata.get("search_complete") is not True:
            return NO_PROOF
        if not _proof_matches(problem, data, result.execution_proof):
            return NO_PROOF
        return PROVEN_OPTIMAL
    elif identities == {CP_SAT_SOLVER_ID}:
        if reported_solver_status(data) != "OPTIMAL":
            return NO_PROOF
        if metadata.get("candidate_source") != SOLVER_EXECUTION:
            return NO_PROOF
        if not metadata.get("is_optimal"):
            return NO_PROOF
        best_bound = metadata.get("best_objective_bound")
        recalc_obj = data.get("recalculated_objective", data.get("objective_value"))
        if best_bound is None or recalc_obj is None:
            return NO_PROOF
        if abs(best_bound - recalc_obj) > 1e-4:
            return NO_PROOF
        if not _proof_matches(problem, data, result.execution_proof):
            return NO_PROOF
        return PROVEN_OPTIMAL
    return NO_PROOF


def optimality_scope(problem: Any, objective: str = "makespan") -> Dict[str, Any]:
    """What a proof covers: the optimized objective and the constraints the model enforces."""
    if problem.problem_type == "parallel_machine_scheduling":
        from qit_solver.scheduling import normalize_scheduling_objective
        eff_obj = normalize_scheduling_objective(objective)
        enforced = ["processing_times", "job_eligibility", "release_times", "machine_no_overlap"]
        if problem.machine_calendars is not None:
            enforced += ["machine_calendars", "horizon"]
        if eff_obj in ("min_total_tardiness", "min_weighted_tardiness", "min_tardy_jobs"):
            enforced.append("due_dates")
            if eff_obj == "min_weighted_tardiness":
                enforced.append("priority_weights")
            statement = f"Optimality, when proven, applies only to {eff_obj} under the enforced constraints."
            statement_tr = f"Optimumluk kanıtlandığında yalnızca zorunlu kısıtlar altında {eff_obj} için geçerlidir."
            if eff_obj == "min_tardy_jobs":
                statement = ("Optimality, when proven, applies to the number of tardy jobs (min_tardy_jobs) under the"
                             " enforced constraints. Total tardiness is only a tie-breaker among plans with that count;"
                             " it is proven optimal only when the result's tie_breaker_status is PROVEN_OPTIMAL.")
                statement_tr = ("Optimumluk kanıtlandığında zorunlu kısıtlar altında geciken iş sayısı (min_tardy_jobs)"
                                " için geçerlidir. Toplam gecikme yalnız bu sayıyı veren planlar arasında eşitlik"
                                " bozucudur; sonucun tie_breaker_status alanı PROVEN_OPTIMAL değilse eşitlik bozucu"
                                " için optimumluk kanıtlanmamıştır.")
            return {"objective": eff_obj, "enforced_constraints": enforced, "not_enforced_input_fields": [],
                    "statement": statement, "statement_tr": statement_tr}
        ignored = ["due_dates"] if problem.due_dates else []
        statement = "Optimality, when proven, applies only to minimum makespan under the enforced constraints."
        statement_tr = "Optimumluk kanıtlandığında yalnızca zorunlu kısıtlar altında en kısa tamamlanma süresi (makespan) için geçerlidir."
        if ignored:
            statement += (" due_dates are informational input only: they are not constraints and not part of the"
                          " objective, so the schedule may finish jobs after their due dates.")
            statement_tr += (" Teslim tarihleri (due_dates) yalnızca bilgi amaçlıdır: kısıt veya amaç fonksiyonu olarak"
                             " kullanılmaz; işler teslim tarihinden sonra bitebilir.")
        return {"objective": "makespan", "enforced_constraints": enforced, "not_enforced_input_fields": ignored,
                "statement": statement, "statement_tr": statement_tr}
    enforced = ["task_eligibility", "capacities", "drop_policy"]
    if getattr(problem, "required_skills", None) is not None or getattr(problem, "available_skills", None) is not None:
        enforced.append("skill_compatibility")
    if (getattr(problem, "task_workload", None) is not None or
        getattr(problem, "min_workload", None) is not None or
        getattr(problem, "max_workload", None) is not None):
        enforced.append("workload_bounds")
    return {"objective": "total_cost", "enforced_constraints": enforced,
            "not_enforced_input_fields": [],
            "statement": "Optimality, when proven, applies only to minimum total cost under the enforced constraints.",
            "statement_tr": "Optimumluk kanıtlandığında yalnızca zorunlu kısıtlar altında en düşük toplam maliyet için geçerlidir."}
