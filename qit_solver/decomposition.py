"""Deterministic 4-task neighborhood decomposition and reintegration harness.

Establishes the classical foundation for constrained_resource_allocation decomposition,
providing:
- Exact residual capacity accounting and subproblem extraction.
- Interchangeable classical local solvers: 4-task exhaustive enumeration and CP-SAT.
- Rigorous delta consistency checking and full-solution independent validation upon reintegration.
- Deterministic, bounded neighborhood selection policies without knowledge of global optima.
- Detailed step-level and campaign-level runtime and cost accounting.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import itertools
import json
import math
import random
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from qit_solver.cp_sat import solve_cp_sat
from qit_solver.exceptions import ProblemValidationError, SolverExecutionError
from qit_solver.model import (
    ResourceAllocationProblem,
    validate_resource_allocation_problem,
)
from qit_solver.validator import (
    CandidateAssignment,
    validate_candidate_solution,
)

ALLOWED_NEIGHBORHOOD_SIZES: Tuple[int, ...] = (4, 6)
SUPPORTED_SUBPROBLEM_SOLVERS = (
    "enumeration",
    "cp_sat",
    "qaoa",
    "qaoa_raw",
    "qaoa_repaired",
)
SUPPORTED_SELECTION_POLICIES = (
    "cross_resource_diverse",
    "high_cost_priority",
    "consecutive_sliding_window",
    "deterministic_lexicographical",
    "pseudo_random_sample",
    "high_cost_anchored_random",
)
# Issue #336: step between the seeds of successive pool regenerations (opt-in pool_refresh).
POOL_REFRESH_SEED_STRIDE = 1_000_003
# Issue #336: upper bound on one high_cost_anchored_random pool, independent of the step budget.
ANCHORED_RANDOM_POOL_CAP = 1000
SUPPORTED_ADAPTIVE_MODES = (
    "fixed_k4",
    "fixed_k6",
    "adaptive_k4_k6",
)
DEFAULT_DECOMPOSITION_BUDGET = 50
SUBPROBLEM_TASK_COUNT = 4


@dataclass(frozen=True)
class NeighborhoodSubproblem:
    """Canonical representation of an extracted 4-task subproblem."""

    parent_problem_id: str
    selected_tasks: Tuple[str, ...]
    frozen_tasks: Tuple[str, ...]
    frozen_assignments: Dict[str, str]
    frozen_resource_usage: Dict[str, int]
    residual_capacities: Dict[str, int]
    subproblem: ResourceAllocationProblem
    incumbent_sub_assignment: Dict[str, str]
    incumbent_sub_objective: float


@dataclass(frozen=True)
class NeighborhoodSolveResult:
    """Outcome of solving a 4-task neighborhood subproblem."""

    solver_id: str
    solver_status: str
    is_feasible: bool
    assignment: Dict[str, str]
    objective: float
    incumbent_sub_objective: float
    delta_vs_incumbent: float
    is_improving: bool
    feasible_states_count: Optional[int]
    solve_time_seconds: float
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ReintegrationResult:
    """Result of attempting to merge a neighborhood solution into the incumbent."""

    accepted: bool
    rejection_reason: Optional[str]
    previous_objective: float
    new_objective: float
    actual_full_delta: float
    expected_sub_delta: float
    updated_assignment: Dict[str, str]
    validation_status: str
    validation_time_seconds: float
    validation_errors: List[str] = field(default_factory=list)


@dataclass
class DecompositionStepRecord:
    """Detailed audit record for a single neighborhood evaluation step."""

    step_index: int
    neighborhood_id: str
    selected_tasks: List[str]
    selection_policy: str
    solver_id: str
    subproblem_cost_before: float
    subproblem_cost_after: float
    subproblem_delta: float
    full_cost_before: float
    full_cost_after: float
    full_delta: float
    accepted: bool
    rejection_reason: Optional[str]
    solve_time_seconds: float
    reintegration_time_seconds: float
    neighborhood_size: int = 4
    selection_time_seconds: float = 0.0


@dataclass
class DecompositionCampaignResult:
    """Comprehensive outcome of running a decomposition optimization campaign."""

    problem_id: str
    initial_objective: float
    final_objective: float
    total_improvement: float
    certified_global_optimum: Optional[float]
    initial_optimality_gap_percent: Optional[float]
    final_optimality_gap_percent: Optional[float]
    neighborhoods_evaluated: int
    moves_accepted: int
    moves_rejected: int
    selection_time_seconds: float
    construction_time_seconds: float
    solve_time_seconds: float
    reintegration_time_seconds: float
    total_wall_clock_seconds: float
    final_assignment: Dict[str, str]
    steps: List[DecompositionStepRecord] = field(default_factory=list)
    stopped_by_wall_budget: bool = False
    wall_budget_seconds: Optional[float] = None
    step_budget_exhausted: bool = False
    budget_overshoot_seconds: float = 0.0
    stopped_by_conservative_guard: bool = False
    last_step_estimate_seconds: float = 0.0
    pool_refreshes: int = 0


def extract_neighborhood(
    problem: ResourceAllocationProblem,
    incumbent_assignment: Mapping[str, str],
    selected_tasks: Sequence[str],
    allowed_sizes: Sequence[int] = ALLOWED_NEIGHBORHOOD_SIZES,
) -> NeighborhoodSubproblem:
    """Extract a deterministic k-task subproblem (k in allowed_sizes) from a feasible incumbent assignment.

    Invariants enforced:
    - selected_tasks must contain exactly k unique tasks belonging to problem.tasks (k in allowed_sizes).
    - incumbent_assignment must be complete and independently validated as feasible.
    - Frozen task assignments define exact frozen resource usages.
    - Residual resource capacities C_res(r) = C(r) - u_frozen(r) >= 0.
    - The restriction of the incumbent to selected_tasks is verified strictly feasible.
    - Original objective costs, drop penalties, and eligibility constraints are preserved.
    """
    k = len(selected_tasks)
    if k not in allowed_sizes:
        raise ValueError(
            f"Neighborhood extraction requires exactly 4 tasks or 6 tasks, got {len(selected_tasks)}"
        )

    tasks_set = set(problem.tasks)
    sel_tuple = tuple(selected_tasks)
    if len(set(sel_tuple)) != k:
        raise ValueError(f"Selected tasks must be unique, got duplicate in {selected_tasks}")

    for t in sel_tuple:
        if t not in tasks_set:
            raise ValueError(f"Selected task '{t}' does not belong to problem tasks")

    # Validate incumbent completeness and feasibility
    cand = CandidateAssignment(
        assignment=dict(incumbent_assignment),
        solver_reported_objective=None,
        solver_id="incumbent_extraction_check",
    )
    val = validate_candidate_solution(problem, cand)
    if not val.is_feasible or not val.is_structurally_valid:
        raise ValueError(
            f"Cannot extract neighborhood from infeasible incumbent: {val.error_messages}"
        )

    selected_set = set(sel_tuple)
    frozen_tasks = tuple(t for t in problem.tasks if t not in selected_set)

    # Compute frozen usage
    frozen_assignments = {t: incumbent_assignment[t] for t in frozen_tasks}
    frozen_usage: Dict[str, int] = {r: 0 for r in problem.resources}
    for t in frozen_tasks:
        opt = frozen_assignments[t]
        if opt in frozen_usage:
            frozen_usage[opt] += 1

    # Residual capacities
    residual_capacities: Dict[str, int] = {}
    for r in problem.resources:
        res_cap = problem.capacities[r] - frozen_usage[r]
        if res_cap < 0:
            raise RuntimeError(
                f"Negative residual capacity for resource '{r}': {res_cap} (cap={problem.capacities[r]}, frozen={frozen_usage[r]})"
            )
        residual_capacities[r] = res_cap

    # Check incumbent restriction feasibility
    incumbent_sub_assignment = {t: incumbent_assignment[t] for t in sel_tuple}
    sub_usage: Dict[str, int] = {r: 0 for r in problem.resources}
    for t, opt in incumbent_sub_assignment.items():
        if opt in sub_usage:
            sub_usage[opt] += 1

    for r in problem.resources:
        if sub_usage[r] > residual_capacities[r]:
            raise RuntimeError(
                f"Incumbent restriction violates residual capacity for '{r}': {sub_usage[r]} > {residual_capacities[r]}"
            )

    # Subproblem data structures preserving canonical definitions
    sub_costs = {t: dict(problem.cost_matrix[t]) for t in sel_tuple}
    sub_drops = (
        {t: problem.drop_penalties[t] for t in sel_tuple}
        if problem.drop_penalties is not None
        else None
    )
    sub_elig = {t: list(problem.get_eligible_options(t)) for t in sel_tuple}

    sub_id = f"sub_{problem.problem_id}_{'_'.join(sel_tuple)}"
    subproblem = ResourceAllocationProblem(
        problem_id=sub_id,
        problem_type="constrained_resource_allocation",
        tasks=list(sel_tuple),
        resources=list(problem.resources),
        capacities=residual_capacities,
        cost_matrix=sub_costs,
        drop_enabled=problem.drop_enabled,
        drop_option=problem.drop_option,
        drop_penalties=sub_drops,
        task_eligibility=sub_elig,
        metadata={
            "parent_problem_id": problem.problem_id,
            "selected_tasks": list(sel_tuple),
            "residual_capacities": residual_capacities,
            "frozen_usage": frozen_usage,
        },
    )
    validate_resource_allocation_problem(subproblem)

    incumbent_sub_obj = sum(problem.get_cost(t, incumbent_sub_assignment[t]) for t in sel_tuple)

    return NeighborhoodSubproblem(
        parent_problem_id=problem.problem_id,
        selected_tasks=sel_tuple,
        frozen_tasks=frozen_tasks,
        frozen_assignments=frozen_assignments,
        frozen_resource_usage=frozen_usage,
        residual_capacities=residual_capacities,
        subproblem=subproblem,
        incumbent_sub_assignment=incumbent_sub_assignment,
        incumbent_sub_objective=incumbent_sub_obj,
    )


def solve_subproblem_enumeration(
    neighborhood: NeighborhoodSubproblem,
) -> NeighborhoodSolveResult:
    """Solve 4-task subproblem via exhaustive combinatorial enumeration.

    Explores all option combinations across the 4 tasks (at most 4^4 = 256 states).
    Evaluates capacity constraints and canonical float costs with deterministic tie-breaking.
    """
    t0 = time.perf_counter()
    subprob = neighborhood.subproblem
    tasks = list(neighborhood.selected_tasks)
    capacities = neighborhood.residual_capacities
    incumbent_cost = neighborhood.incumbent_sub_objective

    options_per_task = [subprob.get_eligible_options(t) for t in tasks]

    best_cost: float = float("inf")
    best_assignment: Optional[Dict[str, str]] = None
    feasible_count = 0

    for combo in itertools.product(*options_per_task):
        usage: Dict[str, int] = {r: 0 for r in subprob.resources}
        for opt in combo:
            if opt in usage:
                usage[opt] += 1

        # Capacity check
        if any(usage[r] > capacities[r] for r in subprob.resources):
            continue

        feasible_count += 1
        assign = {tasks[i]: combo[i] for i in range(len(tasks))}
        cost = sum(subprob.get_cost(tasks[i], combo[i]) for i in range(len(tasks)))

        # Deterministic tie-breaking: lower cost, then lexicographical order of assignments
        if cost < best_cost - 1e-9:
            best_cost = cost
            best_assignment = assign
        elif abs(cost - best_cost) <= 1e-9 and best_assignment is not None:
            curr_keys = [best_assignment[t] for t in tasks]
            new_keys = list(combo)
            if new_keys < curr_keys:
                best_cost = cost
                best_assignment = assign

    solve_time = time.perf_counter() - t0

    if best_assignment is None:
        raise SolverExecutionError(
            f"Exhaustive enumeration failed to find any feasible solution in subproblem '{subprob.problem_id}'"
        )

    delta = best_cost - incumbent_cost
    is_improving = (delta < -1e-9)

    return NeighborhoodSolveResult(
        solver_id="subproblem_exhaustive_enumeration",
        solver_status="OPTIMAL",
        is_feasible=True,
        assignment=best_assignment,
        objective=best_cost,
        incumbent_sub_objective=incumbent_cost,
        delta_vs_incumbent=delta,
        is_improving=is_improving,
        feasible_states_count=feasible_count,
        solve_time_seconds=solve_time,
        metadata={"method": "exhaustive_enumeration", "states_evaluated": math.prod(len(opts) for opts in options_per_task)},
    )


def solve_subproblem_cp_sat(
    neighborhood: NeighborhoodSubproblem,
    config: Optional[Dict[str, Any]] = None,
) -> NeighborhoodSolveResult:
    """Solve 4-task subproblem using Google OR-Tools CP-SAT."""
    t0 = time.perf_counter()
    subprob = neighborhood.subproblem
    incumbent_cost = neighborhood.incumbent_sub_objective

    cfg = dict(config or {})
    cfg.setdefault("time_limit", 5.0)
    cfg.setdefault("num_workers", 1)
    cfg.setdefault("seed", 20261015)

    cp_res = solve_cp_sat(subprob, config=cfg)
    solve_time = time.perf_counter() - t0

    best_cost = float(cp_res.solver_reported_objective)
    delta = best_cost - incumbent_cost
    is_improving = (delta < -1e-9)

    return NeighborhoodSolveResult(
        solver_id="subproblem_cp_sat",
        solver_status=cp_res.solver_status,
        is_feasible=(cp_res.solver_status == "OPTIMAL"),
        assignment=dict(cp_res.assignment),
        objective=best_cost,
        incumbent_sub_objective=incumbent_cost,
        delta_vs_incumbent=delta,
        is_improving=is_improving,
        feasible_states_count=None,
        solve_time_seconds=solve_time,
        metadata=cp_res.metadata or {},
    )


def solve_subproblem_qaoa(
    neighborhood: NeighborhoodSubproblem,
    config: Optional[Dict[str, Any]] = None,
) -> NeighborhoodSolveResult:
    """Solve 4-task subproblem using QAOA depth p=1 (AerSimulator local ideal statevector)."""
    from qit_solver.quantum_subproblem import solve_subproblem_qaoa as _solve_qaoa_impl

    return _solve_qaoa_impl(neighborhood, config=config)


def reintegrate_neighborhood(
    problem: ResourceAllocationProblem,
    current_incumbent: Mapping[str, str],
    neighborhood: NeighborhoodSubproblem,
    solve_result: NeighborhoodSolveResult,
) -> ReintegrationResult:
    """Merge a proposed neighborhood solution into the incumbent and independently validate.

    Acceptance rules:
    - Proposed neighborhood solution must claim strict subproblem improvement (delta < -1e-9).
    - Merged N-task assignment must pass canonical independent validation.
    - Full recalculated objective change must match independently computed subproblem delta.
    - If any check fails, the move is rejected without mutating the incumbent.
    """
    t0 = time.perf_counter()
    prev_obj = sum(problem.get_cost(t, current_incumbent[t]) for t in problem.tasks)

    if not solve_result.is_improving:
        reint_time = time.perf_counter() - t0
        return ReintegrationResult(
            accepted=False,
            rejection_reason="NON_IMPROVING_MOVE",
            previous_objective=prev_obj,
            new_objective=prev_obj,
            actual_full_delta=0.0,
            expected_sub_delta=solve_result.delta_vs_incumbent,
            updated_assignment=dict(current_incumbent),
            validation_status="NOT_RUN",
            validation_time_seconds=reint_time,
        )

    # Merge proposal into incumbent
    merged_assignment = dict(current_incumbent)
    for t in neighborhood.selected_tasks:
        merged_assignment[t] = solve_result.assignment[t]

    # Independent validation of full solution
    cand = CandidateAssignment(
        assignment=merged_assignment,
        solver_reported_objective=None,
        solver_id="reintegration_validator",
    )
    val_report = validate_candidate_solution(problem, cand)

    reint_time = time.perf_counter() - t0

    if not val_report.is_feasible or not val_report.is_structurally_valid:
        return ReintegrationResult(
            accepted=False,
            rejection_reason=f"FEASIBILITY_VIOLATION: {val_report.error_messages}",
            previous_objective=prev_obj,
            new_objective=prev_obj,
            actual_full_delta=0.0,
            expected_sub_delta=solve_result.delta_vs_incumbent,
            updated_assignment=dict(current_incumbent),
            validation_status=val_report.validation_status,
            validation_time_seconds=reint_time,
            validation_errors=val_report.error_messages,
        )

    new_full_obj = float(val_report.recalculated_objective)
    actual_full_delta = new_full_obj - prev_obj

    # Verify delta consistency
    delta_discrepancy = abs(actual_full_delta - solve_result.delta_vs_incumbent)
    if delta_discrepancy > 1e-7:
        return ReintegrationResult(
            accepted=False,
            rejection_reason=f"DELTA_MISMATCH: actual={actual_full_delta:.6f}, expected={solve_result.delta_vs_incumbent:.6f}",
            previous_objective=prev_obj,
            new_objective=prev_obj,
            actual_full_delta=actual_full_delta,
            expected_sub_delta=solve_result.delta_vs_incumbent,
            updated_assignment=dict(current_incumbent),
            validation_status=val_report.validation_status,
            validation_time_seconds=reint_time,
        )

    # Verify strict improvement
    if actual_full_delta >= -1e-9:
        return ReintegrationResult(
            accepted=False,
            rejection_reason="FULL_OBJECTIVE_NOT_STRICTLY_IMPROVING",
            previous_objective=prev_obj,
            new_objective=prev_obj,
            actual_full_delta=actual_full_delta,
            expected_sub_delta=solve_result.delta_vs_incumbent,
            updated_assignment=dict(current_incumbent),
            validation_status=val_report.validation_status,
            validation_time_seconds=reint_time,
        )

    return ReintegrationResult(
        accepted=True,
        rejection_reason=None,
        previous_objective=prev_obj,
        new_objective=new_full_obj,
        actual_full_delta=actual_full_delta,
        expected_sub_delta=solve_result.delta_vs_incumbent,
        updated_assignment=merged_assignment,
        validation_status=val_report.validation_status,
        validation_time_seconds=reint_time,
    )


def select_neighborhoods(
    problem: ResourceAllocationProblem,
    incumbent_assignment: Mapping[str, str],
    policy: str = "high_cost_priority",
    budget: int = DEFAULT_DECOMPOSITION_BUDGET,
    seed: Optional[int] = None,
    neighborhood_size: int = SUBPROBLEM_TASK_COUNT,
) -> List[Tuple[str, ...]]:
    """Deterministically select a bounded sequence of k-task neighborhoods.

    Policies supported:
    - high_cost_priority: Ranks tasks by current cost descending; prioritizes subsets containing worst assignments.
    - consecutive_sliding_window: Generates k consecutive tasks across task ordering.
    - deterministic_lexicographical: Lexicographical combination order up to budget.
    - pseudo_random_sample: Deterministic pseudo-random sampling using seed.
    - cross_resource_diverse: Maximizes distribution across active resource assignment groups.
    - high_cost_anchored_random: Seeded; each neighborhood holds one anchor drawn from the
      highest-cost tasks (same top pool as high_cost_priority) plus k-1 uniformly drawn tasks
      (issue #336, opt-in).

    Guarantees:
    - Never queries or uses knowledge of the global optimum.
    - Enforces strict upper budget limit.
    """
    if policy not in SUPPORTED_SELECTION_POLICIES:
        raise ValueError(
            f"Unsupported selection policy '{policy}'. Allowed: {SUPPORTED_SELECTION_POLICIES}"
        )

    tasks = list(problem.tasks)
    num_tasks = len(tasks)
    if num_tasks < neighborhood_size:
        raise ValueError(f"Problem has {num_tasks} tasks, fewer than required {neighborhood_size}")

    neighborhoods: List[Tuple[str, ...]] = []
    seen: Set[Tuple[str, ...]] = set()

    if policy == "high_cost_anchored_random":
        top_k = 12 if neighborhood_size == 4 else max(14, neighborhood_size * 2)
        return _select_high_cost_anchored_random(
            problem,
            incumbent_assignment,
            tasks,
            budget=budget,
            seed=seed,
            neighborhood_size=neighborhood_size,
            top_k=top_k,
        )

    if neighborhood_size == 4:
        # Canonical k=4 selection logic (100% backward-compatible with TASK_OPT_15A)
        if policy == "consecutive_sliding_window":
            for i in range(num_tasks):
                window = tuple(tasks[(i + j) % num_tasks] for j in range(SUBPROBLEM_TASK_COUNT))
                norm_window = tuple(sorted(window))
                if norm_window not in seen:
                    seen.add(norm_window)
                    neighborhoods.append(norm_window)
                    if len(neighborhoods) >= budget:
                        break

        elif policy == "cross_resource_diverse":
            by_res: Dict[str, List[str]] = {}
            for t in tasks:
                r = incumbent_assignment[t]
                by_res.setdefault(r, []).append(t)

            r_keys = sorted(by_res.keys())
            if len(r_keys) >= 4:
                for c in itertools.product(by_res[r_keys[0]], by_res[r_keys[1]], by_res[r_keys[2]], by_res[r_keys[3]]):
                    norm_c = tuple(sorted(c))
                    if norm_c not in seen:
                        seen.add(norm_c)
                        neighborhoods.append(norm_c)
                        if len(neighborhoods) >= budget:
                            break

            if len(neighborhoods) < budget and len(r_keys) >= 3:
                for r_double in r_keys:
                    other_rs = [r for r in r_keys if r != r_double]
                    if len(other_rs) < 2:
                        continue
                    for pair in itertools.combinations(by_res[r_double], 2):
                        for t_b in by_res[other_rs[0]]:
                            for t_c in by_res[other_rs[1]]:
                                norm_c = tuple(sorted([pair[0], pair[1], t_b, t_c]))
                                if norm_c not in seen:
                                    seen.add(norm_c)
                                    neighborhoods.append(norm_c)
                                    if len(neighborhoods) >= budget:
                                        break
                            if len(neighborhoods) >= budget:
                                break
                        if len(neighborhoods) >= budget:
                            break
                    if len(neighborhoods) >= budget:
                        break

            if len(neighborhoods) < budget:
                for i in range(num_tasks):
                    window = tuple(sorted(tasks[(i + j) % num_tasks] for j in range(SUBPROBLEM_TASK_COUNT)))
                    if window not in seen:
                        seen.add(window)
                        neighborhoods.append(window)
                        if len(neighborhoods) >= budget:
                            break

        elif policy == "high_cost_priority":
            ranked_tasks = sorted(
                tasks,
                key=lambda t: (-problem.get_cost(t, incumbent_assignment[t]), t),
            )
            top_k = min(len(ranked_tasks), 12)
            top_pool = ranked_tasks[:top_k]

            for combo in itertools.combinations(top_pool, SUBPROBLEM_TASK_COUNT):
                norm_combo = tuple(sorted(combo))
                if norm_combo not in seen:
                    seen.add(norm_combo)
                    neighborhoods.append(norm_combo)
                    if len(neighborhoods) >= budget:
                        break

            if len(neighborhoods) < budget:
                for i in range(num_tasks):
                    window = tuple(sorted(tasks[(i + j) % num_tasks] for j in range(SUBPROBLEM_TASK_COUNT)))
                    if window not in seen:
                        seen.add(window)
                        neighborhoods.append(window)
                        if len(neighborhoods) >= budget:
                            break

        elif policy == "deterministic_lexicographical":
            for combo in itertools.combinations(tasks, SUBPROBLEM_TASK_COUNT):
                norm_combo = tuple(sorted(combo))
                neighborhoods.append(norm_combo)
                if len(neighborhoods) >= budget:
                    break

        elif policy == "pseudo_random_sample":
            rng = random.Random(seed or 20261501)
            max_attempts = budget * 20
            attempts = 0
            while len(neighborhoods) < budget and attempts < max_attempts:
                attempts += 1
                sample = tuple(sorted(rng.sample(tasks, SUBPROBLEM_TASK_COUNT)))
                if sample not in seen:
                    seen.add(sample)
                    neighborhoods.append(sample)

    else:
        # Generalized k != 4 selection logic (e.g. k=6)
        k_size = neighborhood_size

        if policy == "consecutive_sliding_window":
            for i in range(num_tasks):
                window = tuple(sorted(tasks[(i + j) % num_tasks] for j in range(k_size)))
                if window not in seen:
                    seen.add(window)
                    neighborhoods.append(window)
                    if len(neighborhoods) >= budget:
                        break

        elif policy == "cross_resource_diverse":
            by_res_k: Dict[str, List[str]] = {}
            for t in tasks:
                r = incumbent_assignment[t]
                by_res_k.setdefault(r, []).append(t)
            for r in by_res_k:
                by_res_k[r].sort(key=lambda t: (-problem.get_cost(t, incumbent_assignment[t]), t))

            r_keys = sorted(by_res_k.keys())

            # 4 or more active groups with k=6: distribute (2, 2, 1, 1) across group pairs
            if len(r_keys) >= 4 and k_size == 6:
                for ga, gb in itertools.combinations(range(len(r_keys)), 2):
                    singles = [g for g in range(len(r_keys)) if g != ga and g != gb]
                    gc, gd = singles[0], singles[1]
                    for pa in itertools.combinations(by_res_k[r_keys[ga]], 2):
                        for pb in itertools.combinations(by_res_k[r_keys[gb]], 2):
                            for sc in by_res_k[r_keys[gc]]:
                                for sd in by_res_k[r_keys[gd]]:
                                    tup = tuple(sorted([pa[0], pa[1], pb[0], pb[1], sc, sd]))
                                    if tup not in seen:
                                        seen.add(tup)
                                        neighborhoods.append(tup)
                                        if len(neighborhoods) >= budget:
                                            break
                                if len(neighborhoods) >= budget:
                                    break
                            if len(neighborhoods) >= budget:
                                break
                        if len(neighborhoods) >= budget:
                            break
                    if len(neighborhoods) >= budget:
                        break

            # 3 active groups with k=6: distribute (2, 2, 2)
            if len(neighborhoods) < budget and len(r_keys) >= 3 and k_size == 6:
                for pa in itertools.combinations(by_res_k[r_keys[0]], 2):
                    for pb in itertools.combinations(by_res_k[r_keys[1]], 2):
                        for pc in itertools.combinations(by_res_k[r_keys[2]], 2):
                            tup = tuple(sorted(list(pa) + list(pb) + list(pc)))
                            if tup not in seen:
                                seen.add(tup)
                                neighborhoods.append(tup)
                                if len(neighborhoods) >= budget:
                                    break
                        if len(neighborhoods) >= budget:
                            break
                    if len(neighborhoods) >= budget:
                        break

            # High cost priority fallback if needed
            if len(neighborhoods) < budget:
                ranked_tasks = sorted(
                    tasks,
                    key=lambda t: (-problem.get_cost(t, incumbent_assignment[t]), t),
                )
                top_k = min(len(ranked_tasks), max(14, k_size * 2))
                top_pool = ranked_tasks[:top_k]
                for combo in itertools.combinations(top_pool, k_size):
                    norm_combo = tuple(sorted(combo))
                    if norm_combo not in seen:
                        seen.add(norm_combo)
                        neighborhoods.append(norm_combo)
                        if len(neighborhoods) >= budget:
                            break

            # Sliding window fallback
            if len(neighborhoods) < budget:
                for i in range(num_tasks):
                    window = tuple(sorted(tasks[(i + j) % num_tasks] for j in range(k_size)))
                    if window not in seen:
                        seen.add(window)
                        neighborhoods.append(window)
                        if len(neighborhoods) >= budget:
                            break

        elif policy == "high_cost_priority":
            ranked_tasks = sorted(
                tasks,
                key=lambda t: (-problem.get_cost(t, incumbent_assignment[t]), t),
            )
            top_k = min(len(ranked_tasks), max(14, k_size * 2))
            top_pool = ranked_tasks[:top_k]

            for combo in itertools.combinations(top_pool, k_size):
                norm_combo = tuple(sorted(combo))
                if norm_combo not in seen:
                    seen.add(norm_combo)
                    neighborhoods.append(norm_combo)
                    if len(neighborhoods) >= budget:
                        break

            if len(neighborhoods) < budget:
                for i in range(num_tasks):
                    window = tuple(sorted(tasks[(i + j) % num_tasks] for j in range(k_size)))
                    if window not in seen:
                        seen.add(window)
                        neighborhoods.append(window)
                        if len(neighborhoods) >= budget:
                            break

        elif policy == "deterministic_lexicographical":
            for combo in itertools.combinations(tasks, k_size):
                norm_combo = tuple(sorted(combo))
                neighborhoods.append(norm_combo)
                if len(neighborhoods) >= budget:
                    break

        elif policy == "pseudo_random_sample":
            rng = random.Random(seed or 20261601)
            max_attempts = budget * 20
            attempts = 0
            while len(neighborhoods) < budget and attempts < max_attempts:
                attempts += 1
                sample = tuple(sorted(rng.sample(tasks, k_size)))
                if sample not in seen:
                    seen.add(sample)
                    neighborhoods.append(sample)

    return neighborhoods[:budget]


def _select_high_cost_anchored_random(
    problem: ResourceAllocationProblem,
    incumbent_assignment: Mapping[str, str],
    tasks: Sequence[str],
    budget: int,
    seed: Optional[int],
    neighborhood_size: int,
    top_k: int,
) -> List[Tuple[str, ...]]:
    """Seeded neighborhoods: one high-cost anchor plus k-1 uniformly drawn tasks (issue #336).

    The anchor comes from the same top-cost pool as ``high_cost_priority``; the remaining tasks
    are drawn from all other tasks, so moves that free capacity on low-cost tasks are reachable.
    Deterministic for a fixed seed and incumbent.

    The pool size is decoupled from the step budget: it is at most
    ``ANCHORED_RANDOM_POOL_CAP`` and at most the number of distinct anchored neighborhoods, and
    sampling stops after ``20 * target`` draws. Generation cost is therefore bounded however
    large the step budget is; with ``pool_refresh`` a consumed pool is regenerated with a new seed.
    """
    ranked_tasks = sorted(
        tasks,
        key=lambda t: (-problem.get_cost(t, incumbent_assignment[t]), t),
    )
    top_pool = ranked_tasks[: min(len(ranked_tasks), top_k)]
    num_tasks = len(ranked_tasks)
    reachable = math.comb(num_tasks, neighborhood_size) - math.comb(num_tasks - len(top_pool), neighborhood_size)
    target = min(budget, ANCHORED_RANDOM_POOL_CAP, reachable)
    others = {anchor: [t for t in tasks if t != anchor] for anchor in top_pool}
    rng = random.Random(seed if seed is not None else 20261701)
    neighborhoods: List[Tuple[str, ...]] = []
    seen: Set[Tuple[str, ...]] = set()
    max_attempts = target * 20
    attempts = 0
    while len(neighborhoods) < target and attempts < max_attempts:
        attempts += 1
        anchor = rng.choice(top_pool)
        rest = rng.sample(others[anchor], neighborhood_size - 1)
        sample = tuple(sorted([anchor, *rest]))
        if sample not in seen:
            seen.add(sample)
            neighborhoods.append(sample)
    return neighborhoods


def pool_refresh_seed(seed: Optional[int], refresh_index: int) -> Optional[int]:
    """Seed of the ``refresh_index``-th pool generation; index 0 keeps the original seed."""
    if refresh_index == 0:
        return seed
    return (seed if seed is not None else 0) + POOL_REFRESH_SEED_STRIDE * refresh_index


DEFAULT_QAOA_INITIAL_STEP_ESTIMATE: float = 0.5


def compute_conservative_step_estimate(
    step_durations: Sequence[float],
    safety_margin: float = 1.15,
) -> float:
    """Compute conservative estimate for the next step duration.

    Considers:
    1. Maximum observed step duration so far (worst-case empirical baseline).
    2. Base safety multiplier (safety_margin >= 1.0 clamped).
    3. Step duration dynamics / trend: When recent steps exhibit an increasing
       trend (e.g. step_durations[-1] > step_durations[-2]), an adaptive scale factor
       is applied to account for growing neighborhood complexity or CPU throttling.
    4. Step duration variability: A fraction of the spread (max - min) is incorporated
       to guard against non-stationary latency spikes.

    NOTE ON SCIENTIFIC LIMITATION (WARN-02 / WARN-03):
    This function provides an empirical, best-effort conservative prediction. It does
    NOT guarantee hard real-time execution boundaries. Unseen neighborhood complexity
    spikes or severe operating system CPU throttling / stalls cannot be mathematically
    preempted prior to step execution without interrupting running atomic C++ kernels.
    """
    if not step_durations:
        return 0.0

    max_d = max(step_durations)
    base_margin = max(1.0, safety_margin)
    est = max_d * base_margin

    if len(step_durations) >= 2:
        prev_d = step_durations[-2]
        curr_d = step_durations[-1]
        if prev_d > 0 and curr_d > prev_d:
            # Positive trend: scale proportionally, capped at 1.5x
            trend_ratio = min(1.5, curr_d / prev_d)
            trend_est = curr_d * base_margin * trend_ratio
            est = max(est, trend_est)

        spread = max_d - min(step_durations)
        if spread > 0:
            est = max(est, curr_d * base_margin + 0.25 * spread)

    return est


def run_adaptive_decomposition_harness(
    problem: ResourceAllocationProblem,
    initial_incumbent: Mapping[str, str],
    mode: str = "adaptive_k4_k6",
    base_policy: str = "cross_resource_diverse",
    budget: int = DEFAULT_DECOMPOSITION_BUDGET,
    seed: Optional[int] = 20261601,
    patience: int = 2,
    solver_type: str = "cp_sat",
    certified_global_optimum: Optional[float] = None,
    solver_config: Optional[Dict[str, Any]] = None,
    wall_budget: Optional[float] = None,
    conservative_step_guard: bool = True,
    safety_margin: float = 1.15,
    initial_step_estimate: Optional[float] = None,
    pool_refresh: bool = False,
) -> DecompositionCampaignResult:
    """Run classical large-neighborhood search with fixed or adaptive neighborhood size (k in {4, 6}).

    Modes:
    - fixed_k4: Every evaluated neighborhood has size k=4.
    - fixed_k6: Every evaluated neighborhood has size k=6.
    - adaptive_k4_k6: Starts at k=4. If patience consecutive steps yield no improvement,
                      expands to k=6. When an improving move is accepted, resets to k=4.

    Neighborhood pools (issue #336):
    - pool_refresh=False (default): pools are generated once from the initial incumbent and
      cycled with ``idx % len(pool)``; behaviour is identical to the original harness.
    - pool_refresh=True: after an accepted move both pools are regenerated from the current
      incumbent, and a pool that has been fully consumed is regenerated before reuse. Each
      regeneration uses ``pool_refresh_seed(seed, i)``; until the first refresh the trajectory
      is identical to pool_refresh=False.

    Guarantees:
    - Never uses or inspects certified_global_optimum during search.
    - Strictly enforces maximum budget limit across all modes.
    - Subproblems solved exactly using CP-SAT (or enumeration).
    - Every proposed move is independently verified on the full problem before acceptance.
    - Non-improving or infeasible moves are rejected with zero mutation of the incumbent.
    """
    if mode not in SUPPORTED_ADAPTIVE_MODES:
        raise ValueError(
            f"Unsupported adaptive mode '{mode}'. Allowed: {SUPPORTED_ADAPTIVE_MODES}"
        )
    if solver_type not in ("cp_sat", "enumeration"):
        raise ValueError(
            f"Classical adaptive search requires exact solver ('cp_sat' or 'enumeration'), got '{solver_type}'"
        )

    t_wall_start = time.perf_counter()

    # Initial validation
    cand_init = CandidateAssignment(
        assignment=dict(initial_incumbent),
        solver_reported_objective=None,
        solver_id="initial_incumbent",
    )
    val_init = validate_candidate_solution(problem, cand_init)
    if not val_init.is_feasible or not val_init.is_structurally_valid:
        raise ValueError(f"Initial incumbent is infeasible: {val_init.error_messages}")

    current_assignment = dict(initial_incumbent)
    current_objective = float(val_init.recalculated_objective)
    initial_objective = current_objective

    # Pre-generate candidate streams deterministically
    t_sel_0 = time.perf_counter()
    pool_4: List[Tuple[str, ...]] = []
    pool_6: List[Tuple[str, ...]] = []

    if mode in ("fixed_k4", "adaptive_k4_k6"):
        pool_4 = select_neighborhoods(
            problem=problem,
            incumbent_assignment=current_assignment,
            policy=base_policy,
            budget=budget,
            seed=seed,
            neighborhood_size=4,
        )
    if mode in ("fixed_k6", "adaptive_k4_k6"):
        pool_6 = select_neighborhoods(
            problem=problem,
            incumbent_assignment=current_assignment,
            policy=base_policy,
            budget=budget,
            seed=seed,
            neighborhood_size=6,
        )
    selection_time_total = time.perf_counter() - t_sel_0

    # Opt-in pool regeneration (issue #336); never reached when pool_refresh is False.
    pool_refreshes = 0

    def _regenerate_pool(k_size: int) -> List[Tuple[str, ...]]:
        return select_neighborhoods(
            problem=problem,
            incumbent_assignment=current_assignment,
            policy=base_policy,
            budget=budget,
            seed=pool_refresh_seed(seed, pool_refreshes),
            neighborhood_size=k_size,
        )

    # Search loop
    current_k = 4 if mode != "fixed_k6" else 6
    idx_4 = 0
    idx_6 = 0
    consecutive_non_improving = 0
    moves_accepted = 0
    moves_rejected = 0
    construction_time_total = 0.0
    solve_time_total = 0.0
    reintegration_time_total = 0.0

    steps: List[DecompositionStepRecord] = []
    step_durations: List[float] = []
    stopped_by_wall_budget = False
    stopped_by_conservative_guard = False
    last_step_estimate_seconds = 0.0
    step_budget_exhausted = False
    budget_overshoot_seconds = 0.0

    for step_idx in range(1, budget + 1):
        # Monotonic active wall budget check before starting step
        t_now = time.perf_counter()
        if wall_budget is not None:
            elapsed_now = t_now - t_wall_start
            if elapsed_now >= wall_budget:
                stopped_by_wall_budget = True
                break
            remaining_budget = wall_budget - elapsed_now
            if conservative_step_guard:
                eff_initial_estimate = initial_step_estimate
                if eff_initial_estimate is None and solver_type == "qaoa":
                    eff_initial_estimate = DEFAULT_QAOA_INITIAL_STEP_ESTIMATE

                if step_durations:
                    est_next = compute_conservative_step_estimate(step_durations, safety_margin)
                    last_step_estimate_seconds = est_next
                    if remaining_budget < est_next:
                        stopped_by_wall_budget = True
                        stopped_by_conservative_guard = True
                        break
                elif eff_initial_estimate is not None and eff_initial_estimate > 0:
                    last_step_estimate_seconds = eff_initial_estimate
                    if remaining_budget < eff_initial_estimate:
                        stopped_by_wall_budget = True
                        stopped_by_conservative_guard = True
                        break

        t_step_start = time.perf_counter()

        # 1. Determine neighborhood size k for this step
        if mode == "fixed_k4":
            k = 4
        elif mode == "fixed_k6":
            k = 6
        elif mode == "adaptive_k4_k6":
            if consecutive_non_improving >= patience:
                current_k = 6 if current_k == 4 else 4
                consecutive_non_improving = 0
            k = current_k
        else:
            raise ValueError(f"Unknown mode '{mode}'")

        # 2. Select tasks
        t_s0 = time.perf_counter()
        if pool_refresh:
            if k == 4 and idx_4 >= len(pool_4):
                pool_refreshes += 1
                pool_4 = _regenerate_pool(4)
                idx_4 = 0
            elif k == 6 and idx_6 >= len(pool_6):
                pool_refreshes += 1
                pool_6 = _regenerate_pool(6)
                idx_6 = 0
        if k == 4:
            sel_tasks = pool_4[idx_4 % len(pool_4)]
            idx_4 += 1
        else:
            sel_tasks = pool_6[idx_6 % len(pool_6)]
            idx_6 += 1
        t_sel_step = time.perf_counter() - t_s0
        selection_time_total += t_sel_step

        # 3. Extraction
        t_const_0 = time.perf_counter()
        neighborhood = extract_neighborhood(
            problem=problem,
            incumbent_assignment=current_assignment,
            selected_tasks=sel_tasks,
        )
        construction_time_total += (time.perf_counter() - t_const_0)

        # 4. Local Solve
        if solver_type == "cp_sat":
            solve_res = solve_subproblem_cp_sat(neighborhood, config=solver_config)
        elif solver_type == "enumeration":
            solve_res = solve_subproblem_enumeration(neighborhood)
        else:
            raise ValueError(f"Unknown solver_type: {solver_type}")
        solve_time_total += solve_res.solve_time_seconds

        # 5. Reintegration
        t_reint_0 = time.perf_counter()
        reint_res = reintegrate_neighborhood(
            problem=problem,
            current_incumbent=current_assignment,
            neighborhood=neighborhood,
            solve_result=solve_res,
        )
        reintegration_time_total += (time.perf_counter() - t_reint_0)

        step_rec = DecompositionStepRecord(
            step_index=step_idx,
            neighborhood_id=f"step_{step_idx:03d}_k{k}_{'_'.join(sel_tasks)}",
            selected_tasks=list(sel_tasks),
            selection_policy=f"{mode}:{base_policy}",
            solver_id=solve_res.solver_id,
            subproblem_cost_before=neighborhood.incumbent_sub_objective,
            subproblem_cost_after=solve_res.objective,
            subproblem_delta=solve_res.delta_vs_incumbent,
            full_cost_before=current_objective,
            full_cost_after=reint_res.new_objective,
            full_delta=reint_res.actual_full_delta,
            accepted=reint_res.accepted,
            rejection_reason=reint_res.rejection_reason,
            solve_time_seconds=solve_res.solve_time_seconds,
            reintegration_time_seconds=reint_res.validation_time_seconds,
            neighborhood_size=k,
            selection_time_seconds=t_sel_step,
        )
        steps.append(step_rec)

        if reint_res.accepted:
            moves_accepted += 1
            current_assignment = reint_res.updated_assignment
            current_objective = reint_res.new_objective
            consecutive_non_improving = 0
            if mode == "adaptive_k4_k6" and current_k == 6:
                current_k = 4
            if pool_refresh:
                t_ref_0 = time.perf_counter()
                pool_refreshes += 1
                if pool_4:
                    pool_4 = _regenerate_pool(4)
                    idx_4 = 0
                if pool_6:
                    pool_6 = _regenerate_pool(6)
                    idx_6 = 0
                selection_time_total += time.perf_counter() - t_ref_0
        else:
            moves_rejected += 1
            consecutive_non_improving += 1

        t_step_end = time.perf_counter()
        step_durations.append(t_step_end - t_step_start)
        elapsed_step = t_step_end - t_wall_start
        if wall_budget is not None and elapsed_step > wall_budget:
            budget_overshoot_seconds = max(budget_overshoot_seconds, elapsed_step - wall_budget)
    else:
        step_budget_exhausted = True

    total_wall_clock = time.perf_counter() - t_wall_start
    total_improvement = initial_objective - current_objective

    initial_gap = None
    final_gap = None
    if certified_global_optimum is not None and certified_global_optimum > 0:
        initial_gap = ((initial_objective - certified_global_optimum) / certified_global_optimum) * 100.0
        final_gap = ((current_objective - certified_global_optimum) / certified_global_optimum) * 100.0

    return DecompositionCampaignResult(
        problem_id=problem.problem_id,
        initial_objective=initial_objective,
        final_objective=current_objective,
        total_improvement=total_improvement,
        certified_global_optimum=certified_global_optimum,
        initial_optimality_gap_percent=initial_gap,
        final_optimality_gap_percent=final_gap,
        neighborhoods_evaluated=len(steps),
        moves_accepted=moves_accepted,
        moves_rejected=moves_rejected,
        selection_time_seconds=selection_time_total,
        construction_time_seconds=construction_time_total,
        solve_time_seconds=solve_time_total,
        reintegration_time_seconds=reintegration_time_total,
        total_wall_clock_seconds=total_wall_clock,
        final_assignment=current_assignment,
        steps=steps,
        stopped_by_wall_budget=stopped_by_wall_budget,
        wall_budget_seconds=wall_budget,
        step_budget_exhausted=step_budget_exhausted,
        budget_overshoot_seconds=budget_overshoot_seconds,
        stopped_by_conservative_guard=stopped_by_conservative_guard,
        last_step_estimate_seconds=last_step_estimate_seconds,
        pool_refreshes=pool_refreshes,
    )


def run_decomposition_harness(
    problem: ResourceAllocationProblem,
    initial_incumbent: Mapping[str, str],
    solver_type: str = "enumeration",
    policy: str = "high_cost_priority",
    budget: int = DEFAULT_DECOMPOSITION_BUDGET,
    seed: Optional[int] = 20261501,
    certified_global_optimum: Optional[float] = None,
    solver_config: Optional[Dict[str, Any]] = None,
    wall_budget: Optional[float] = None,
    conservative_step_guard: bool = True,
    safety_margin: float = 1.15,
    initial_step_estimate: Optional[float] = None,
) -> DecompositionCampaignResult:
    """Run deterministic 4-task decomposition optimization loop with complete telemetry."""
    if solver_type not in SUPPORTED_SUBPROBLEM_SOLVERS:
        raise ValueError(
            f"Unsupported subproblem solver '{solver_type}'. Allowed: {SUPPORTED_SUBPROBLEM_SOLVERS}"
        )

    t_wall_start = time.perf_counter()

    # Initial validation
    cand_init = CandidateAssignment(
        assignment=dict(initial_incumbent),
        solver_reported_objective=None,
        solver_id="initial_incumbent",
    )
    val_init = validate_candidate_solution(problem, cand_init)
    if not val_init.is_feasible or not val_init.is_structurally_valid:
        raise ValueError(f"Initial incumbent is infeasible: {val_init.error_messages}")

    current_assignment = dict(initial_incumbent)
    current_objective = float(val_init.recalculated_objective)
    initial_objective = current_objective

    # Metrics
    selection_time_total = 0.0
    construction_time_total = 0.0
    solve_time_total = 0.0
    reintegration_time_total = 0.0
    moves_accepted = 0
    moves_rejected = 0

    steps: List[DecompositionStepRecord] = []
    step_durations: List[float] = []
    stopped_by_wall_budget = False
    stopped_by_conservative_guard = False
    last_step_estimate_seconds = 0.0
    step_budget_exhausted = False
    budget_overshoot_seconds = 0.0

    # Neighborhood Selection
    t_sel_0 = time.perf_counter()
    neighborhood_tuples = select_neighborhoods(
        problem=problem,
        incumbent_assignment=current_assignment,
        policy=policy,
        budget=budget,
        seed=seed,
    )
    selection_time_total += (time.perf_counter() - t_sel_0)

    if not neighborhood_tuples:
        total_wall_clock = time.perf_counter() - t_wall_start
        return DecompositionCampaignResult(
            problem_id=problem.problem_id,
            initial_objective=initial_objective,
            final_objective=current_objective,
            total_improvement=0.0,
            certified_global_optimum=certified_global_optimum,
            initial_optimality_gap_percent=None,
            final_optimality_gap_percent=None,
            neighborhoods_evaluated=0,
            moves_accepted=0,
            moves_rejected=0,
            selection_time_seconds=selection_time_total,
            construction_time_seconds=0.0,
            solve_time_seconds=0.0,
            reintegration_time_seconds=0.0,
            total_wall_clock_seconds=total_wall_clock,
            final_assignment=current_assignment,
            steps=[],
            stopped_by_wall_budget=False,
            wall_budget_seconds=wall_budget,
            step_budget_exhausted=True,
            budget_overshoot_seconds=0.0,
            stopped_by_conservative_guard=False,
            last_step_estimate_seconds=0.0,
        )

    max_steps = budget if wall_budget is not None else min(budget, len(neighborhood_tuples))

    for step_idx in range(1, max_steps + 1):
        # Monotonic active wall budget check before starting step
        t_now = time.perf_counter()
        if wall_budget is not None:
            elapsed_now = t_now - t_wall_start
            if elapsed_now >= wall_budget:
                stopped_by_wall_budget = True
                break
            remaining_budget = wall_budget - elapsed_now
            if conservative_step_guard:
                eff_initial_estimate = initial_step_estimate
                if eff_initial_estimate is None and solver_type == "qaoa":
                    eff_initial_estimate = DEFAULT_QAOA_INITIAL_STEP_ESTIMATE

                if step_durations:
                    est_next = compute_conservative_step_estimate(step_durations, safety_margin)
                    last_step_estimate_seconds = est_next
                    if remaining_budget < est_next:
                        stopped_by_wall_budget = True
                        stopped_by_conservative_guard = True
                        break
                elif eff_initial_estimate is not None and eff_initial_estimate > 0:
                    last_step_estimate_seconds = eff_initial_estimate
                    if remaining_budget < eff_initial_estimate:
                        stopped_by_wall_budget = True
                        stopped_by_conservative_guard = True
                        break

        sel_tasks = neighborhood_tuples[(step_idx - 1) % len(neighborhood_tuples)]

        t_step_start = time.perf_counter()

        # 1. Extraction
        t_const_0 = time.perf_counter()
        neighborhood = extract_neighborhood(
            problem=problem,
            incumbent_assignment=current_assignment,
            selected_tasks=sel_tasks,
        )
        construction_time_total += (time.perf_counter() - t_const_0)

        # 2. Local Solve
        if solver_type == "enumeration":
            solve_res = solve_subproblem_enumeration(neighborhood)
        elif solver_type == "cp_sat":
            solve_res = solve_subproblem_cp_sat(neighborhood, config=solver_config)
        elif solver_type in ("qaoa", "qaoa_raw"):
            solve_res = solve_subproblem_qaoa(neighborhood, config=solver_config)
        elif solver_type == "qaoa_repaired":
            q_cfg = dict(solver_config or {})
            q_cfg["enable_classical_repair"] = True
            solve_res = solve_subproblem_qaoa(neighborhood, config=q_cfg)
        else:
            raise ValueError(f"Unknown solver_type: {solver_type}")
        solve_time_total += solve_res.solve_time_seconds

        # 3. Reintegration
        reint_res = reintegrate_neighborhood(
            problem=problem,
            current_incumbent=current_assignment,
            neighborhood=neighborhood,
            solve_result=solve_res,
        )
        reintegration_time_total += reint_res.validation_time_seconds

        step_rec = DecompositionStepRecord(
            step_index=step_idx,
            neighborhood_id=f"step_{step_idx:03d}_{'_'.join(sel_tasks)}",
            selected_tasks=list(sel_tasks),
            selection_policy=policy,
            solver_id=solve_res.solver_id,
            subproblem_cost_before=neighborhood.incumbent_sub_objective,
            subproblem_cost_after=solve_res.objective,
            subproblem_delta=solve_res.delta_vs_incumbent,
            full_cost_before=current_objective,
            full_cost_after=reint_res.new_objective,
            full_delta=reint_res.actual_full_delta,
            accepted=reint_res.accepted,
            rejection_reason=reint_res.rejection_reason,
            solve_time_seconds=solve_res.solve_time_seconds,
            reintegration_time_seconds=reint_res.validation_time_seconds,
        )
        steps.append(step_rec)

        if reint_res.accepted:
            moves_accepted += 1
            current_assignment = reint_res.updated_assignment
            current_objective = reint_res.new_objective
        else:
            moves_rejected += 1

        t_step_end = time.perf_counter()
        step_durations.append(t_step_end - t_step_start)
        elapsed_step = t_step_end - t_wall_start
        if wall_budget is not None and elapsed_step > wall_budget:
            budget_overshoot_seconds = max(budget_overshoot_seconds, elapsed_step - wall_budget)
    else:
        step_budget_exhausted = True

    total_wall_clock = time.perf_counter() - t_wall_start
    total_improvement = initial_objective - current_objective

    initial_gap = None
    final_gap = None
    if certified_global_optimum is not None and certified_global_optimum > 0:
        initial_gap = ((initial_objective - certified_global_optimum) / certified_global_optimum) * 100.0
        final_gap = ((current_objective - certified_global_optimum) / certified_global_optimum) * 100.0

    return DecompositionCampaignResult(
        problem_id=problem.problem_id,
        initial_objective=initial_objective,
        final_objective=current_objective,
        total_improvement=total_improvement,
        certified_global_optimum=certified_global_optimum,
        initial_optimality_gap_percent=initial_gap,
        final_optimality_gap_percent=final_gap,
        neighborhoods_evaluated=len(steps),
        moves_accepted=moves_accepted,
        moves_rejected=moves_rejected,
        selection_time_seconds=selection_time_total,
        construction_time_seconds=construction_time_total,
        solve_time_seconds=solve_time_total,
        reintegration_time_seconds=reintegration_time_total,
        total_wall_clock_seconds=total_wall_clock,
        final_assignment=current_assignment,
        steps=steps,
        stopped_by_wall_budget=stopped_by_wall_budget,
        wall_budget_seconds=wall_budget,
        step_budget_exhausted=step_budget_exhausted,
        budget_overshoot_seconds=budget_overshoot_seconds,
        stopped_by_conservative_guard=stopped_by_conservative_guard,
        last_step_estimate_seconds=last_step_estimate_seconds,
    )
