"""Google OR-Tools CP-SAT solver adapter for Constrained Resource Allocation."""

from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
import importlib.util
import math
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

try:
    HAS_ORTOOLS = importlib.util.find_spec("ortools") is not None
except (ModuleNotFoundError, ValueError):
    HAS_ORTOOLS = False

cp_model: Any = None


def _get_cp_model() -> Any:
    """Lazily import ortools.sat.python.cp_model on first CP-SAT use."""
    global cp_model
    if not HAS_ORTOOLS:
        return None
    if cp_model is None:
        from ortools.sat.python import cp_model as _cp_model
        cp_model = _cp_model
    return cp_model


def is_ortools_available() -> bool:
    """Return True if Google OR-Tools is installed and importable."""
    return HAS_ORTOOLS

from qit_solver.constants import (
    CP_SAT_SOLVER_ID,
    DEFAULT_CP_SAT_SEED,
    DEFAULT_CP_SAT_TIME_LIMIT,
    DEFAULT_CP_SAT_WORKERS,
)
from qit_solver.exceptions import (
    InfeasibleAllocationError,
    SolutionValidationError,
    SolverExecutionError,
)
from qit_solver.model import ResourceAllocationProblem
from qit_solver.validator import (
    CandidateAssignment,
    OBJECTIVE_INTEGRITY_MATCH,
    validate_candidate_solution,
)


def compute_exact_integer_scaling(
    costs: Sequence[float],
    max_decimal_places: int = 8,
) -> Tuple[int, Dict[float, int]]:
    """Compute exact integer scaling factor for objective costs.

    Verifies exact equivalence with canonical float costs:
    - If all costs are integer-valued, scale factor is 1.
    - Otherwise, scales by 10^k where k <= max_decimal_places.
    - Strictly verifies that float(int_val / scale) == c and
      Fraction(str(c)) == Fraction(int_val, scale).
    - Fails explicitly (raises SolverExecutionError) rather than silently rounding
      if exact integer representation is impossible.
    """
    if not costs:
        return 1, {}

    for c in costs:
        if not math.isfinite(c):
            raise SolverExecutionError(f"Cannot represent non-finite cost {c} in CP-SAT objective.")

    # Check if already exact integers
    if all(isinstance(c, int) or (isinstance(c, float) and c.is_integer()) for c in costs):
        return 1, {c: int(c) for c in set(costs)}

    # Determine maximum decimal places
    max_decimals = 0
    for c in costs:
        dec = Decimal(str(c))
        sign, digits, exponent = dec.as_tuple()
        if exponent < 0:
            places = -exponent
            if places > max_decimal_places:
                raise SolverExecutionError(
                    f"Cost {c} has {places} decimal places, exceeding maximum exact scaling limit of {max_decimal_places}. "
                    f"CP-SAT requires exact integer representation without silent rounding."
                )
            max_decimals = max(max_decimals, places)

    scale = 10 ** max_decimals
    scaled: Dict[float, int] = {}
    for c in set(costs):
        dec = Decimal(str(c))
        int_val = int(dec * scale)
        # Check exact rational equivalence
        if Fraction(str(c)) != Fraction(int_val, scale):
            raise SolverExecutionError(
                f"Cost {c} cannot be represented exactly with integer scale {scale}. "
                f"CP-SAT requires exact objective representation."
            )
        # Check float round-trip
        if not math.isclose(float(int_val) / scale, c, rel_tol=0.0, abs_tol=1e-12):
            raise SolverExecutionError(
                f"Float round-trip verification failed for cost {c} at scale {scale}."
            )
        scaled[c] = int_val

    return scale, scaled


def build_cp_sat_model(
    problem: ResourceAllocationProblem,
) -> Tuple[Any, Dict[Tuple[str, str], Any], int, Dict[str, Any]]:
    """Build a CP-SAT mathematical model for canonical constrained resource allocation.

    Variables:
        x[t, o] in {0, 1} for each task t and each eligible option o.

    Enforced constraints:
        1. Exactly one option per task: sum_{o in eligible(t)} x[t, o] == 1 for all t.
        2. Resource capacity constraints: sum_{t : r in eligible(t)} x[t, r] <= capacity[r] for all real resources r.
        3. DROP semantics: DROP option is uncapacitated and never subject to capacity constraints.
        4. Eligibility restrictions: x[t, o] defined only for options in problem.get_eligible_options(t).
        5. Exact canonical objective minimization: sum_{t, o} c(t, o) * x[t, o] using verified integer coefficients.
    """
    _get_cp_model()
    if not HAS_ORTOOLS or cp_model is None:
        raise SolverExecutionError(
            "Google OR-Tools is not installed or unavailable; cannot build CP-SAT model."
        )

    model = cp_model.CpModel()
    tasks = problem.tasks
    resources = problem.resources
    capacities = problem.capacities
    all_options_set = set(problem.all_options)

    # Validate task eligibility and skill compatibility completeness
    x: Dict[Tuple[str, str], cp_model.IntVar] = {}
    for t in tasks:
        eligible = [
            o for o in problem.get_eligible_options(t)
            if o in all_options_set and problem.is_skill_compatible(t, o)
        ]
        if not eligible:
            # Immediate structural infeasibility: task has no allowed, skill-compatible options
            model.Add(model.NewConstant(0) == 1)
            return model, {}, 1, {
                "immediate_infeasible": True,
                "reason": f"Task '{t}' has no eligible, skill-compatible options.",
            }
        for o in eligible:
            x[(t, o)] = model.NewBoolVar(f"x_{t}_{o}")

    # 1. Exactly one eligible option per task
    for t in tasks:
        eligible = [
            o for o in problem.get_eligible_options(t)
            if o in all_options_set and problem.is_skill_compatible(t, o)
        ]
        model.Add(sum(x[(t, o)] for o in eligible) == 1)

    # 2. Resource capacity constraints (real resources only)
    for r in resources:
        cap = capacities[r]
        res_vars = [x[(t, r)] for t in tasks if (t, r) in x]
        if res_vars:
            model.Add(sum(res_vars) <= cap)
        elif cap < 0:
            model.Add(model.NewConstant(0) == 1)

    # 3. Workload bound constraints (real resources only)
    for r in resources:
        min_w = problem.get_min_workload(r)
        max_w = problem.get_max_workload(r)
        if min_w is None and max_w is None:
            continue
        workload_terms = [
            problem.get_task_workload(t) * x[(t, r)]
            for t in tasks if (t, r) in x
        ]
        if min_w is not None:
            if workload_terms:
                model.Add(sum(workload_terms) >= min_w)
            elif min_w > 0:
                model.Add(model.NewConstant(0) == 1)
        if max_w is not None:
            if workload_terms:
                model.Add(sum(workload_terms) <= max_w)
            elif max_w < 0:
                model.Add(model.NewConstant(0) == 1)

    # 4. Canonical objective with verified exact integer coefficients
    all_costs: List[float] = []
    for (t, o) in x:
        all_costs.append(problem.get_cost(t, o))

    scale, scaled_costs = compute_exact_integer_scaling(all_costs)

    obj_terms: List[Any] = []
    for (t, o), var in x.items():
        cost_float = problem.get_cost(t, o)
        cost_int = scaled_costs[cost_float]
        obj_terms.append(cost_int * var)

    model.Minimize(sum(obj_terms))

    diagnostics = {
        "num_tasks": len(tasks),
        "num_resources": len(resources),
        "num_variables": len(x),
        "scale_factor": scale,
    }
    return model, x, scale, diagnostics


def solve_cp_sat(
    problem: ResourceAllocationProblem,
    config: Optional[Dict[str, Any]] = None,
) -> CandidateAssignment:
    """Solve constrained resource allocation problem using Google OR-Tools CP-SAT.

    Exposes:
    - Explicit solver status (OPTIMAL, FEASIBLE, INFEASIBLE, UNKNOWN)
    - Validated objective (recalculated independently via existing validator)
    - Best objective bound from CP-SAT branch-and-bound/SAT search
    - High-resolution wall-clock runtime
    - Configured time limit
    - Deterministic random seed
    - Worker count
    - Certified optimality status (PROVEN_OPTIMAL only when OPTIMAL and validator agrees)
    - Failure diagnostics

    Never labels FEASIBLE or UNKNOWN as OPTIMAL.
    """
    if problem.problem_type != "constrained_resource_allocation":
        raise SolverExecutionError(
            f"CP-SAT solver adapter only supports 'constrained_resource_allocation', got '{problem.problem_type}'."
        )

    _get_cp_model()
    if not HAS_ORTOOLS or cp_model is None:
        raise SolverExecutionError(
            "Google OR-Tools is not installed or unavailable; cannot execute CP-SAT solver."
        )

    cfg = dict(config or {})
    time_limit_raw = cfg.get("time_limit", cfg.get("max_time_in_seconds", DEFAULT_CP_SAT_TIME_LIMIT))
    try:
        time_limit = float(time_limit_raw)
        if not math.isfinite(time_limit) or time_limit <= 0:
            raise ValueError
    except (TypeError, ValueError):
        raise SolverExecutionError(
            f"Invalid CP-SAT time_limit: {time_limit_raw!r}. Must be a positive finite number."
        )

    seed_raw = cfg.get("random_seed", cfg.get("seed", DEFAULT_CP_SAT_SEED))
    try:
        seed = int(seed_raw)
        if seed < 0 or isinstance(seed_raw, bool):
            raise ValueError
    except (TypeError, ValueError):
        raise SolverExecutionError(
            f"Invalid CP-SAT random_seed: {seed_raw!r}. Must be a non-negative integer."
        )

    num_workers_raw = cfg.get("num_workers", DEFAULT_CP_SAT_WORKERS)
    try:
        num_workers = int(num_workers_raw)
        if num_workers < 1 or isinstance(num_workers_raw, bool):
            raise ValueError
    except (TypeError, ValueError):
        raise SolverExecutionError(
            f"Invalid CP-SAT num_workers: {num_workers_raw!r}. Must be an integer >= 1."
        )

    raise_on_infeasible = bool(cfg.get("raise_on_infeasible", True))

    model, x, scale, model_info = build_cp_sat_model(problem)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.random_seed = seed
    solver.parameters.num_workers = num_workers

    t0 = time.perf_counter()
    status = solver.Solve(model)
    wall_clock = time.perf_counter() - t0
    status_name = solver.StatusName(status)

    if status == cp_model.OPTIMAL:
        raw_obj = float(solver.ObjectiveValue()) / scale
        best_bound = float(solver.BestObjectiveBound()) / scale

        # Extract assignment
        assignment: Dict[str, str] = {}
        for t in problem.tasks:
            for o in problem.get_eligible_options(t):
                if (t, o) in x and solver.BooleanValue(x[(t, o)]):
                    assignment[t] = o
                    break

        # Independent validation of candidate
        cand_to_validate = CandidateAssignment(
            assignment=assignment,
            solver_reported_objective=raw_obj,
            solver_id=CP_SAT_SOLVER_ID,
            solver_status="OPTIMAL",
        )
        report = validate_candidate_solution(problem, cand_to_validate)
        if not report.is_feasible or report.validation_status != "VALID":
            raise SolutionValidationError(
                f"CP-SAT solver produced a solution that failed independent validation: {report.error_messages}"
            )
        if report.objective_integrity_status != OBJECTIVE_INTEGRITY_MATCH:
            raise SolutionValidationError(
                f"CP-SAT solver objective integrity mismatch: solver reported {raw_obj}, "
                f"independent validator recalculated {report.recalculated_objective}."
            )

        validated_objective = report.recalculated_objective
        optimality_gap = abs(validated_objective - best_bound)

        metadata: Dict[str, Any] = {
            "solver_id": CP_SAT_SOLVER_ID,
            "solver_status": "OPTIMAL",
            "validated_objective": validated_objective,
            "best_objective_bound": best_bound,
            "optimality_gap": optimality_gap,
            "wall_clock_runtime": wall_clock,
            "time_limit": time_limit,
            "deterministic_seed": seed,
            "worker_count": num_workers,
            "proven_optimality_status": "PROVEN_OPTIMAL",
            "is_optimal": True,
            "integer_scaling_factor": scale,
            "failure_diagnostics": None,
            "validation_report": report.to_dict(),
        }

        return CandidateAssignment(
            assignment=assignment,
            solver_reported_objective=validated_objective,
            solver_id=CP_SAT_SOLVER_ID,
            solver_status="OPTIMAL",
            metadata=metadata,
        )

    elif status == cp_model.FEASIBLE:
        raw_obj = float(solver.ObjectiveValue()) / scale
        best_bound = float(solver.BestObjectiveBound()) / scale

        assignment: Dict[str, str] = {}
        for t in problem.tasks:
            for o in problem.get_eligible_options(t):
                if (t, o) in x and solver.BooleanValue(x[(t, o)]):
                    assignment[t] = o
                    break

        cand_to_validate = CandidateAssignment(
            assignment=assignment,
            solver_reported_objective=raw_obj,
            solver_id=CP_SAT_SOLVER_ID,
            solver_status="FEASIBLE",
        )
        report = validate_candidate_solution(problem, cand_to_validate)
        if not report.is_feasible or report.validation_status != "VALID":
            raise SolutionValidationError(
                f"CP-SAT feasible candidate failed independent validation: {report.error_messages}"
            )

        validated_objective = report.recalculated_objective
        optimality_gap = abs(validated_objective - best_bound)
        gap_percent = (optimality_gap / abs(best_bound) * 100.0) if best_bound else None

        metadata = {
            "solver_id": CP_SAT_SOLVER_ID,
            "solver_status": "FEASIBLE",
            "validated_objective": validated_objective,
            "best_objective_bound": best_bound,
            "optimality_gap": optimality_gap,
            "optimality_gap_percent": gap_percent,
            "wall_clock_runtime": wall_clock,
            "time_limit": time_limit,
            "deterministic_seed": seed,
            "worker_count": num_workers,
            "proven_optimality_status": "NOT_PROVEN",  # Explicitly NOT OPTIMAL
            "is_optimal": False,
            "integer_scaling_factor": scale,
            "failure_diagnostics": {
                "reason": "Solver terminated with FEASIBLE status; search stopped before mathematical optimality was proven.",
                "unresolved_gap": optimality_gap,
                "gap_percent": gap_percent,
            },
            "validation_report": report.to_dict(),
        }

        return CandidateAssignment(
            assignment=assignment,
            solver_reported_objective=validated_objective,
            solver_id=CP_SAT_SOLVER_ID,
            solver_status="FEASIBLE",
            metadata=metadata,
        )

    elif status == cp_model.INFEASIBLE:
        metadata = {
            "solver_id": CP_SAT_SOLVER_ID,
            "solver_status": "INFEASIBLE",
            "validated_objective": None,
            "best_objective_bound": None,
            "wall_clock_runtime": wall_clock,
            "time_limit": time_limit,
            "deterministic_seed": seed,
            "worker_count": num_workers,
            "proven_optimality_status": "PROVEN_INFEASIBLE",
            "is_optimal": False,
            "integer_scaling_factor": scale,
            "failure_diagnostics": {
                "reason": f"CP-SAT proved problem '{problem.problem_id}' is mathematically infeasible."
            },
        }

        if raise_on_infeasible:
            exc = InfeasibleAllocationError(
                f"CP-SAT proved problem '{problem.problem_id}' is mathematically infeasible."
            )
            exc.metadata = metadata  # type: ignore[attr-defined]
            exc.solver_status = "INFEASIBLE"  # type: ignore[attr-defined]
            raise exc

        return CandidateAssignment(
            assignment=None,
            solver_reported_objective=None,
            solver_id=CP_SAT_SOLVER_ID,
            solver_status="INFEASIBLE",
            metadata=metadata,
        )

    elif status == cp_model.UNKNOWN:
        best_bound = None
        try:
            raw_b = solver.BestObjectiveBound()
            if math.isfinite(raw_b):
                best_bound = float(raw_b) / scale
        except Exception:
            best_bound = None

        is_timeout = (wall_clock >= time_limit * 0.90) or (solver.WallTime() >= time_limit * 0.90)
        final_status = "TIMEOUT" if is_timeout else "UNKNOWN"
        reason_msg = (
            f"CP-SAT reached configured time limit ({time_limit:.2f}s) without finding a feasible candidate."
            if is_timeout
            else "CP-SAT search terminated with UNKNOWN status before finding a feasible candidate."
        )

        metadata = {
            "solver_id": CP_SAT_SOLVER_ID,
            "solver_status": final_status,
            "validated_objective": None,
            "best_objective_bound": best_bound,
            "wall_clock_runtime": wall_clock,
            "time_limit": time_limit,
            "deterministic_seed": seed,
            "worker_count": num_workers,
            "proven_optimality_status": "NOT_PROVEN",
            "is_optimal": False,
            "integer_scaling_factor": scale,
            "failure_diagnostics": {
                "reason": reason_msg,
                "is_timeout": is_timeout,
            },
        }

        return CandidateAssignment(
            assignment=None,
            solver_reported_objective=None,
            solver_id=CP_SAT_SOLVER_ID,
            solver_status=final_status,
            metadata=metadata,
        )

    elif hasattr(cp_model, "MODEL_INVALID") and status == cp_model.MODEL_INVALID:
        raise SolverExecutionError(
            f"CP-SAT model invalid: {solver.ResponseStats()}"
        )

    else:
        raise SolverExecutionError(
            f"CP-SAT solver returned unexpected status '{status_name}': {solver.ResponseStats()}"
        )
