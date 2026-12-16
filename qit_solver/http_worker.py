"""One request per process. Only this module runs solvers for HTTP requests."""
from __future__ import annotations

import errno
import json
import os
import sys
import time

# Defense-in-depth for direct worker invocations: force BLAS/OMP single-threaded
# before any numerical or solver library is imported (Issue #96), overriding any
# inherited parent values such as OPENBLAS_NUM_THREADS=4.
for _env_key in (
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "RAYON_NUM_THREADS",
):
    os.environ[_env_key] = "1"

from qit_solver.evidence_classification import evidence_class
from qit_solver.constants import (
    ADAPTIVE_LNS_MATCHED_SOLVER_ID,
    ADAPTIVE_LNS_SOLVER_ID,
    CP_SAT_SOLVER_ID,
    EXACT_REFERENCE_SOLVER_ID,
    QUANTUM_LOCAL_SOLVER_ID,
)
from qit_solver.exceptions import (InfeasibleAllocationError, ProblemValidationError, SolutionValidationError, SolverExecutionError,
                                   is_heuristic_no_allocation)
from qit_solver.model import parse_problem_dict
from qit_solver.optimality import optimality_scope, proof_status, reported_solver_status
from qit_solver.scheduling import ScheduledJob, SchedulingCandidate, validate_scheduling_candidate
from qit_solver.service import solve
from qit_solver.validator import CandidateAssignment, validate_candidate_solution


PROC_SELF_STATUS = "/proc/self/status"


def _read_vmhwm_kib(status_path: str = PROC_SELF_STATUS) -> int | None:
    """#489 (K4 S9): bu çocuk sürecin KENDİ bellek tepe değeri (``VmHWM``, KiB) ya da okunamazsa ``None``.

    ``qit_solver/p5_benchmark.py`` ``_read_vmhwm_mb`` deseni. ``ru_maxrss`` exec öncesi fork anındaki üst süreç
    RSS'ini devralabildiğinden birincil kanal değildir.
    """
    try:
        with open(status_path, encoding="ascii") as fh:
            for line in fh:
                if line.startswith("VmHWM:"):
                    value = int(line.split()[1])
                    return value if value > 0 else None
    except Exception:  # MemoryError dahil: ölçüm, RLIMIT_AS tavanındaki hata zarfını asla bozmaz
        pass
    return None


def _verify(problem, data):
    if data.get("validation_status") != "VALID":
        raise SolutionValidationError("Invalid service result")
    if problem.problem_type == "constrained_resource_allocation":
        report = validate_candidate_solution(problem, CandidateAssignment(
            data["assignment"], solver_reported_objective=data["objective_value"]))
    else:
        entries = [ScheduledJob(**entry) for entry in data["solution"]]
        obj_name = data.get("objective_name", "makespan")
        report = validate_scheduling_candidate(
            problem,
            SchedulingCandidate(
                entries,
                data["selected_solver"],
                data.get("solver_status", "SUCCESS"),
                reported_makespan=data.get("reported_makespan", data["objective_value"]),
                objective_name=obj_name,
                reported_objective=data["objective_value"],
            ),
            objective=obj_name,
        )
    if report.validation_status != "VALID" or report.objective_integrity_status != "MATCH":
        raise SolutionValidationError("Independent validation failed")
    return report


LIMITATIONS = {
    "VALIDATED_PROVEN_OPTIMAL": "Certified optimal solution or exhaustive exact search within the exact safety bound.",
    "VALIDATED_FEASIBLE_CP_SAT": "Feasible and independently validated by CP-SAT; certified optimality gap not closed.",
    "VALIDATED_FEASIBLE_HEURISTIC": "Feasible and independently validated; optimality not proven.",
    "VALIDATED_FEASIBLE_LOCAL_SIMULATOR": ("Best feasible sample from a local CPU simulator; optimality not proven; "
                                           "no QPU execution, hardware readiness or quantum advantage claim."),
    "VALIDATED_FEASIBLE_RANDOM_CONTROL": "Feasible and independently validated random baseline; optimality not proven.",
}
WARM_START_PLAN_LIMITATION = (
    "CP-SAT returned no solution; the independently validated EDD/SPT warm-start plan was returned. "
    "No CP-SAT search result, objective bound or optimality claim."
)


ADAPTIVE_LNS_EVIDENCE_SOLVERS = frozenset({ADAPTIVE_LNS_SOLVER_ID, ADAPTIVE_LNS_MATCHED_SOLVER_ID})
ADAPTIVE_LNS_STOP_EVIDENCE_KEYS = (
    "stop_reason",
    "steps_evaluated",
    "step_budget",
    "wall_budget_seconds",
    "step_budget_exhausted",
    "stopped_by_conservative_guard",
)


def _evidence(problem, result, report, seconds):
    """Summary built only after the worker's own independent revalidation succeeded."""
    data = result.to_dict()
    solver = data["selected_solver"]
    status = reported_solver_status(data) or "UNKNOWN"
    proof = proof_status(problem, result, report)
    meta = data.get("metadata") or {}
    source = meta.get("solution_source") if solver == CP_SAT_SOLVER_ID else None
    category = evidence_class(solver, {"status": "SUCCESS", "proof_status": proof, "solution_source": source})

    ev = {
        "solver": solver,
        "requested_solver": data.get("requested_solver_mode", solver),
        "solver_status": status,
        "objective_name": data["objective_name"],
        "objective": report.recalculated_objective,
        "feasible": report.is_feasible,
        "validation_status": report.validation_status,
        "objective_integrity_status": report.objective_integrity_status,
        "validation": "worker_independent_revalidation",
        "proof_status": proof,
        "evidence_class": category,
        "solver_wall_seconds": seconds,
        "seed": meta.get("seed") if solver == QUANTUM_LOCAL_SOLVER_ID else None,
        "limitations": LIMITATIONS.get(category, "Feasible solution."),
        "optimality_scope": optimality_scope(problem, objective=data.get("objective_name", "makespan")),
    }

    if solver == CP_SAT_SOLVER_ID:
        # #430: where the plan came from (CP_SAT_SEARCH | WARM_START_PLAN) and, for a fallback, why.
        ev["solution_source"] = source
        ev["warm_start_fallback_reason"] = meta.get("warm_start_fallback_reason")
        if source == "WARM_START_PLAN":
            ev["limitations"] = WARM_START_PLAN_LIMITATION
        ev["best_objective_bound"] = meta.get("best_objective_bound")
        ev["optimality_gap"] = meta.get("optimality_gap")
        ev["optimality_gap_percent"] = meta.get("optimality_gap_percent")
    elif solver in ADAPTIVE_LNS_EVIDENCE_SOLVERS:
        # Yalnız durma nedeni alanları; optimality iddiası eklenmez (anti-elevation).
        for key in ADAPTIVE_LNS_STOP_EVIDENCE_KEYS:
            ev[key] = meta.get(key)
    elif solver == EXACT_REFERENCE_SOLVER_ID and proof == "PROVEN_OPTIMAL":
        ev["best_objective_bound"] = report.recalculated_objective
        ev["optimality_gap"] = 0.0
        ev["optimality_gap_percent"] = 0.0

    return ev


def _cp_sat_config(request, solves):
    """#372: CP-SAT config with a time limit that fits inside the parent's execution timeout.

    A client-set ``time_limit`` is kept as is (the API already enforced its ceiling). Without one, CP-SAT's 30 s
    library default equals the default HTTP timeout and the parent kills the child before the result is written.
    Adaptive LNS falls back to the CP-SAT config when it has none (``service.solve``), so its sealed wall budget
    (#335) is left untouched; direct worker calls without ``timeout_seconds`` keep the old behaviour.
    """
    cfg = request.get("cp_sat")
    timeout = request.get("timeout_seconds")
    if timeout is None or request.get("solver") in ADAPTIVE_LNS_EVIDENCE_SOLVERS:
        return cfg
    if cfg and ("time_limit" in cfg or "max_time_in_seconds" in cfg):
        return cfg
    from qit_solver.http_execution import default_cp_sat_time_limit
    return {**(cfg or {}), "time_limit": default_cp_sat_time_limit(float(timeout), solves)}


def run(request):
    problem = parse_problem_dict(request["problem"])
    kind = request["kind"]
    if kind == "solve":
        started = time.perf_counter()
        # The proof lives on the in-process result object only, never on the JSON returned below.
        result = solve(
            problem,
            solver_id=request["solver"],
            quantum_config=request.get("quantum"),
            cp_sat_config=_cp_sat_config(request, 1),
            adaptive_lns_config=request.get("adaptive_lns"),
        )
        data = result.to_dict()
        seconds = time.perf_counter() - started
        report = _verify(problem, data)
        if request.get("evidence"):
            data["evidence"] = _evidence(problem, result, report, seconds)
        return data
    if kind == "decision_solve":
        from qit_solver.decision import solve_and_analyze
        data = solve_and_analyze(problem, request["solver"], cp_sat_config=_cp_sat_config(request, 1))
        _verify(problem, data["result"])
        return data
    if kind == "decision_compare":
        from qit_solver.decision import compare_solvers
        # The scheduling compare plan runs at most one CP-SAT solve (setup-time problems: exact_reference within
        # its 50,000-state safety bound, ~0.8 s locally at 46,080 states, then cp_sat); allocation compare runs none.
        data = compare_solvers(problem, cp_sat_config=_cp_sat_config(request, 1))
        if data["winner_solver"] is None or data["best_valid_objective"] is None:
            raise SolutionValidationError("No validated comparison winner")
        return data
    if kind == "decision_scenario":
        from qit_solver.decision import scenario
        # Baseline and modified problem are solved one after the other inside one timeout.
        data = scenario(problem, request["operation"], request["solver"], cp_sat_config=_cp_sat_config(request, 2))
        _verify(problem, data["baseline"]["result"])
        if data["scenario"] is not None:
            _verify(parse_problem_dict(data["scenario_problem"]), data["scenario"]["result"])
        return data
    raise ValueError("Unknown operation")


def main():
    try:
        result = run(json.load(sys.stdin))
        output = {"status": "ok", "result": result}
    except MemoryError:
        output = {"status": "error", "kind": "resource_limit"}
    except (ImportError, OSError) as exc:
        msg = str(exc)
        if getattr(exc, "errno", None) == errno.ENOMEM or "failed to map segment" in msg or "Cannot allocate memory" in msg:
            output = {"status": "error", "kind": "resource_limit"}
        else:
            output = {"status": "error", "kind": "crash"}
    except SolutionValidationError:
        output = {"status": "error", "kind": "validation_failed"}
    except InfeasibleAllocationError:
        output = {"status": "error", "kind": "no_feasible_allocation"}
    except SolverExecutionError as exc:
        msg = str(exc)
        if "failed to map segment" in msg or "cannot allocate memory" in msg.lower() or "out of memory" in msg.lower() or "std::bad_alloc" in msg:
            kind = "resource_limit"
        elif is_heuristic_no_allocation(exc):  # #495, #496: kanıtsız; genel solver_error (500) değil
            kind = 'heuristic_no_allocation'
        elif msg.startswith('NO_FEASIBLE_SCHEDULE'):
            kind = 'no_feasible_schedule'
        elif msg.startswith('HEURISTIC_NO_SCHEDULE'):
            kind = 'heuristic_no_schedule'
        elif msg.startswith('NO_VALID_CANDIDATE'):
            kind = 'no_valid_candidate'
        elif "timed out" in msg.lower() or "timeout" in msg.lower():
            kind = "solver_timeout"
        elif "unknown status" in msg.lower() or "solver_unknown" in msg.lower():
            kind = "solver_unknown"
        elif "safety guard" in msg or "safety bound" in msg:
            kind = "safety_bound"
        elif "Unsupported capability" in msg or "capability limit" in msg or "Unsupported problem type" in msg:
            kind = "unsupported_capability"
        else:
            kind = "solver_error"
        output = {"status": "error", "kind": kind}
    except ProblemValidationError:
        output = {"status": "error", "kind": "invalid_problem"}
    except Exception:
        output = {"status": "error", "kind": "crash"}
    # #489: çözüm ve doğrulama bittikten sonra, çıkıştan hemen önce okunur; zarfta taşınır, sonuç gövdesinde değil.
    output["child_vmhwm_kib"] = _read_vmhwm_kib()
    sys.stdout.write(json.dumps(output, allow_nan=False))


if __name__ == "__main__":
    main()
