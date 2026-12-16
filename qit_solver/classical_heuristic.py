"""Classical heuristic solver for Constrained Resource Allocation."""

from __future__ import annotations

import random
from typing import Any, Dict, List, Optional, Set, Tuple

from qit_solver.constants import CLASSICAL_HEURISTIC_SOLVER_ID
from qit_solver.exceptions import InfeasibleAllocationError, SolverExecutionError
from qit_solver.model import ResourceAllocationProblem
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

# Predeclared deterministic base seeds for multi-start restarts
DEFAULT_HEURISTIC_SEEDS: List[int] = [20261001, 20261002, 20261003, 20261004, 20261005]


def _compute_total_penalty(
    usage: Dict[str, int],
    capacities: Dict[str, int],
    penalty_multiplier: float,
) -> float:
    """Compute sum of capacity violation penalties."""
    total_violation = 0
    for r, count in usage.items():
        cap = capacities[r]
        if count > cap:
            total_violation += (count - cap)
    return total_violation * penalty_multiplier


def _compatible_options(problem: ResourceAllocationProblem, task: str) -> List[str]:
    """Return the eligible options of a task that also satisfy skill compatibility.

    The independent validator rejects any assignment that breaks ``required_skills`` /
    ``available_skills`` (#492), so the heuristic must never construct or move to such an
    option. Order of ``get_eligible_options`` is preserved for determinism.
    """
    return [o for o in problem.get_eligible_options(task) if problem.is_skill_compatible(task, o)]


def _construct_greedy_solution(
    problem: ResourceAllocationProblem,
    task_order: List[str],
    eligible_lists: Optional[Dict[str, List[str]]] = None,
) -> Dict[str, str]:
    """Construct an initial solution using a deterministic capacity-aware greedy assignment."""
    assignment: Dict[str, str] = {}
    usage: Dict[str, int] = {r: 0 for r in problem.resources}

    for task in task_order:
        eligible = eligible_lists[task] if eligible_lists is not None else _compatible_options(problem, task)
        # Separate into feasible resources, drop option (if present), and overloaded resources
        feasible_opts: List[Tuple[float, str]] = []
        overloaded_opts: List[Tuple[float, str]] = []
        drop_opt: Optional[Tuple[float, str]] = None

        for opt in eligible:
            cost = problem.get_cost(task, opt)
            if problem.drop_enabled and opt == problem.drop_option:
                drop_opt = (cost, opt)
            elif usage[opt] < problem.capacities[opt]:
                feasible_opts.append((cost, opt))
            else:
                overloaded_opts.append((cost, opt))

        # Sort options deterministically by cost ascending, then option name ascending
        feasible_opts.sort(key=lambda x: (x[0], x[1]))
        overloaded_opts.sort(key=lambda x: (x[0], x[1]))

        chosen_opt: str
        if feasible_opts:
            # If drop option is available and cheaper than the best feasible resource, use drop
            if drop_opt is not None and drop_opt[0] < feasible_opts[0][0]:
                chosen_opt = drop_opt[1]
            else:
                chosen_opt = feasible_opts[0][1]
        elif drop_opt is not None:
            chosen_opt = drop_opt[1]
        elif overloaded_opts:
            # Under DROP disabled, if no capacity left, pick least cost overloaded resource
            chosen_opt = overloaded_opts[0][1]
        else:
            # Fallback to first eligible
            chosen_opt = sorted(eligible)[0]

        assignment[task] = chosen_opt
        if chosen_opt in usage:
            usage[chosen_opt] += 1

    return assignment


def _construct_random_solution(
    problem: ResourceAllocationProblem,
    rng: random.Random,
    eligible_lists: Optional[Dict[str, List[str]]] = None,
) -> Dict[str, str]:
    """Construct an initial solution by uniformly choosing a skill-compatible eligible option per task."""
    assignment: Dict[str, str] = {}
    for task in problem.tasks:
        eligible = sorted(eligible_lists[task] if eligible_lists is not None else _compatible_options(problem, task))
        assignment[task] = rng.choice(eligible)
    return assignment


def solve_classical_heuristic(
    problem: ResourceAllocationProblem,
    max_restarts: int = 5,
    max_iterations_per_restart: int = 500,
    seeds: Optional[List[int]] = None,
    max_pair_evaluations_per_restart: Optional[int] = None,
) -> CandidateAssignment:
    """Find a high-quality feasible solution using deterministic multi-start local search.

    The solver:
    - Never queries or requires an exact optimum.
    - Never invokes the exact reference solver.
    - Operates under explicit bounded evaluation/iteration budgets.
    - Uses deterministic pseudo-random seeds and deterministic tie-breaking.
    - Employs 1-opt local moves and 2-opt task-swap moves with adaptive penalty multipliers.
    - If DROP is enabled, can use DROP to achieve feasibility.
    - If DROP is disabled, aggressively resolves capacity and workload violations to achieve feasibility.
    - Only considers eligible options that satisfy skill compatibility (required/available skills).
    - If max_pair_evaluations_per_restart is set, caps 2-opt pair evaluations per restart.
    - If no feasible solution can be constructed, raises SolverExecutionError.

    Returns:
        CandidateAssignment containing the best feasible assignment and its reported objective.

    Raises:
        InfeasibleAllocationError: If some task has no eligible, skill-compatible option (structural
            proof of infeasibility; a subclass of SolverExecutionError).
        SolverExecutionError: If no feasible assignment can be found within the budget.
    """
    if seeds is None:
        run_seeds = DEFAULT_HEURISTIC_SEEDS[:max_restarts]
        # If max_restarts > len(DEFAULT_HEURISTIC_SEEDS), derive deterministic seeds
        while len(run_seeds) < max_restarts:
            run_seeds.append(run_seeds[-1] + 1)
    else:
        run_seeds = list(seeds[:max_restarts])

    capacities = problem.capacities
    resources = list(problem.resources)
    resources_set = set(resources)
    tasks = list(problem.tasks)
    num_tasks = len(tasks)

    # Pre-cache skill-compatible eligible options (sets and lists) and costs to eliminate redundant
    # allocations. Every construction and move draws from these lists, so skill compatibility is
    # preserved by construction (#492); the 2-opt eligibility check below uses the same sets.
    eligible_lists = {t: _compatible_options(problem, t) for t in tasks}
    unassignable = [t for t in tasks if not eligible_lists[t]]
    if unassignable:
        raise InfeasibleAllocationError(
            f"No skill-compatible option for task(s) {unassignable[:5]} in problem '{problem.problem_id}': "
            f"no eligible resource has all required skills and DROP is not available."
        )
    eligible_sets = {t: set(eligible_lists[t]) for t in tasks}
    cost_map = {(t, o): problem.get_cost(t, o) for t in tasks for o in eligible_lists[t]}

    # Workload bounds (#492): the independent validator rejects any resource load outside
    # [min_workload, max_workload], so workload shortfall/excess units are penalised exactly like
    # capacity violation units. Problems without workload bounds skip this bookkeeping entirely,
    # which keeps their search trajectory and results byte-identical to the pre-#492 heuristic.
    min_wl = {r: problem.get_min_workload(r) for r in resources}
    max_wl = {r: problem.get_max_workload(r) for r in resources}
    has_wl = any(v is not None for v in min_wl.values()) or any(v is not None for v in max_wl.values())
    task_w = {t: problem.get_task_workload(t) for t in tasks} if has_wl else {}

    def _wl_viol(r: str, load_r: int) -> int:
        v = 0
        lo = min_wl[r]
        if lo is not None and load_r < lo:
            v += lo - load_r
        hi = max_wl[r]
        if hi is not None and load_r > hi:
            v += load_r - hi
        return v

    # Calculate an adaptive penalty per capacity (or workload) violation unit
    # Base penalty should strictly exceed max cost difference across options
    all_costs = list(cost_map.values())
    max_c = max(all_costs) if all_costs else 1.0
    min_c = min(all_costs) if all_costs else 0.0
    base_penalty = max(100.0, (max_c - min_c) * 10.0 + 50.0)

    # Precompute base task pairs once to avoid repeated O(N^2) inner-loop tuple allocations
    base_task_pairs = [(tasks[i], tasks[j]) for i in range(num_tasks) for j in range(i + 1, num_tasks)]

    best_feasible_assignment: Optional[Dict[str, str]] = None
    best_feasible_cost: Optional[float] = None

    best_any_penalized_cost: Optional[float] = None
    best_any_violations: int = 10**9

    total_starts_executed = 0
    total_moves_accepted = 0
    total_evaluations = 0
    total_pair_evaluations = 0
    pair_budget_exhausted = False

    for start_idx, seed in enumerate(run_seeds):
        total_starts_executed += 1
        rng = random.Random(seed)
        pair_evals_this_restart = 0

        # Start 0 uses deterministic greedy heuristic; subsequent starts use randomized constructions
        if start_idx == 0:
            # Deterministic greedy ordering: sort tasks by (min eligible options, task name)
            sorted_tasks = sorted(
                tasks,
                key=lambda t: (len(eligible_lists[t]), t),
            )
            current_assignment = _construct_greedy_solution(problem, sorted_tasks, eligible_lists)
        elif start_idx == 1:
            # Deterministic greedy ordering: sort tasks by (descending max cost, task name)
            sorted_tasks = sorted(
                tasks,
                key=lambda t: (
                    -max(cost_map[(t, o)] for o in eligible_lists[t]),
                    t,
                ),
            )
            current_assignment = _construct_greedy_solution(problem, sorted_tasks, eligible_lists)
        else:
            current_assignment = _construct_random_solution(problem, rng, eligible_lists)

        # Track usage
        usage: Dict[str, int] = {r: 0 for r in resources}
        load: Dict[str, int] = {r: 0 for r in resources}
        raw_cost = 0.0
        for t, opt in current_assignment.items():
            raw_cost += cost_map[(t, opt)]
            if opt in usage:
                usage[opt] += 1
                if has_wl:
                    load[opt] += task_w[t]

        total_violations = sum(max(0, usage[r] - capacities[r]) for r in resources)
        penalized_cost = raw_cost + sum(max(0, count - capacities[r]) for r, count in usage.items()) * base_penalty
        if has_wl:
            wl_violations = sum(_wl_viol(r, load[r]) for r in resources)
            total_violations += wl_violations
            penalized_cost += wl_violations * base_penalty
        total_evaluations += 1

        # Check feasibility
        is_feasible = (total_violations == 0)
        if is_feasible:
            if best_feasible_cost is None or raw_cost < best_feasible_cost:
                best_feasible_cost = raw_cost
                best_feasible_assignment = dict(current_assignment)

        if (
            best_any_penalized_cost is None
            or total_violations < best_any_violations
            or (total_violations == best_any_violations and penalized_cost < best_any_penalized_cost)
        ):
            best_any_penalized_cost = penalized_cost
            best_any_violations = total_violations

        # Local search: 1-opt changes and 2-opt task swaps
        iter_count = 0
        while iter_count < max_iterations_per_restart:
            iter_count += 1
            improved = False

            # Deterministically permute tasks for local exploration
            permuted_tasks = list(tasks)
            rng.shuffle(permuted_tasks)

            # 1-OPT Neighborhood: try changing each task's assignment
            for task in permuted_tasks:
                curr_opt = current_assignment[task]
                eligible_opts = [o for o in eligible_lists[task] if o != curr_opt]
                rng.shuffle(eligible_opts)

                best_move_delta: Optional[float] = None
                best_move_opt: Optional[str] = None
                best_move_raw_delta: float = 0.0
                best_move_viol_delta: int = 0

                curr_cost = cost_map[(task, curr_opt)]
                for next_opt in eligible_opts:
                    total_evaluations += 1
                    # Delta cost
                    delta_raw = cost_map[(task, next_opt)] - curr_cost

                    # Delta violations
                    # Effect on curr_opt:
                    viol_change = 0
                    if curr_opt in resources_set:
                        old_u = usage[curr_opt]
                        cap = capacities[curr_opt]
                        if old_u > cap:
                            viol_change -= 1

                    # Effect on next_opt:
                    if next_opt in resources_set:
                        old_u = usage[next_opt]
                        cap = capacities[next_opt]
                        if old_u >= cap:
                            viol_change += 1

                    if has_wl:
                        w_t = task_w[task]
                        if curr_opt in resources_set:
                            l_old = load[curr_opt]
                            viol_change += _wl_viol(curr_opt, l_old - w_t) - _wl_viol(curr_opt, l_old)
                        if next_opt in resources_set:
                            l_old = load[next_opt]
                            viol_change += _wl_viol(next_opt, l_old + w_t) - _wl_viol(next_opt, l_old)

                    delta_penalized = delta_raw + viol_change * base_penalty

                    # If this move strictly improves penalized cost
                    if delta_penalized < -1e-9:
                        if best_move_delta is None or delta_penalized < best_move_delta:
                            best_move_delta = delta_penalized
                            best_move_opt = next_opt
                            best_move_raw_delta = delta_raw
                            best_move_viol_delta = viol_change

                if best_move_opt is not None and best_move_delta is not None:
                    # Apply move
                    next_opt = best_move_opt
                    if curr_opt in usage:
                        usage[curr_opt] -= 1
                        if has_wl:
                            load[curr_opt] -= task_w[task]
                    if next_opt in usage:
                        usage[next_opt] += 1
                        if has_wl:
                            load[next_opt] += task_w[task]
                    current_assignment[task] = next_opt
                    raw_cost += best_move_raw_delta
                    total_violations += best_move_viol_delta
                    penalized_cost += best_move_delta

                    total_moves_accepted += 1
                    improved = True

                    if total_violations == 0:
                        if best_feasible_cost is None or raw_cost < best_feasible_cost:
                            best_feasible_cost = raw_cost
                            best_feasible_assignment = dict(current_assignment)

                    if (
                        best_any_penalized_cost is None
                        or total_violations < best_any_violations
                        or (total_violations == best_any_violations and penalized_cost < best_any_penalized_cost)
                    ):
                        best_any_penalized_cost = penalized_cost
                        best_any_violations = total_violations
                    break

            # If 1-opt found an improvement, proceed to next iteration
            if improved:
                continue

            # 2-OPT Swap Neighborhood: try swapping resources between pairs of tasks
            # Swapping options between tasks preserving usage can escape local minima
            swap_improved = False
            if max_pair_evaluations_per_restart is not None:
                rem = max_pair_evaluations_per_restart - pair_evals_this_restart
                if rem <= 0:
                    pair_budget_exhausted = True
                    break
                task_pairs = rng.sample(base_task_pairs, k=min(len(base_task_pairs), rem))
            else:
                task_pairs = list(base_task_pairs)
                rng.shuffle(task_pairs)

            restart_budget_exhausted = False
            for t1, t2 in task_pairs:
                pair_evals_this_restart += 1
                total_pair_evaluations += 1

                if (
                    max_pair_evaluations_per_restart is not None
                    and pair_evals_this_restart >= max_pair_evaluations_per_restart
                ):
                    pair_budget_exhausted = True
                    restart_budget_exhausted = True

                opt1 = current_assignment[t1]
                opt2 = current_assignment[t2]
                if opt1 == opt2:
                    continue

                # Check eligibility via precomputed fast sets
                if opt2 not in eligible_sets[t1] or opt1 not in eligible_sets[t2]:
                    continue

                total_evaluations += 1
                # Swapping preserves resource usage counts, so capacity violations do not change.
                delta_raw = (
                    cost_map[(t1, opt2)] + cost_map[(t2, opt1)]
                    - cost_map[(t1, opt1)] - cost_map[(t2, opt2)]
                )
                # Workload loads do change when the two tasks carry different workloads (#492).
                delta_viol = 0
                if has_wl and task_w[t1] != task_w[t2]:
                    shift = task_w[t2] - task_w[t1]
                    if opt1 in resources_set:
                        delta_viol += _wl_viol(opt1, load[opt1] + shift) - _wl_viol(opt1, load[opt1])
                    if opt2 in resources_set:
                        delta_viol += _wl_viol(opt2, load[opt2] - shift) - _wl_viol(opt2, load[opt2])
                delta_penalized_swap = delta_raw + delta_viol * base_penalty

                if delta_penalized_swap < -1e-9:
                    current_assignment[t1] = opt2
                    current_assignment[t2] = opt1
                    if has_wl:
                        if opt1 in resources_set:
                            load[opt1] += task_w[t2] - task_w[t1]
                        if opt2 in resources_set:
                            load[opt2] += task_w[t1] - task_w[t2]
                    raw_cost += delta_raw
                    total_violations += delta_viol
                    penalized_cost += delta_penalized_swap
                    total_moves_accepted += 1
                    swap_improved = True

                    if total_violations == 0:
                        if best_feasible_cost is None or raw_cost < best_feasible_cost:
                            best_feasible_cost = raw_cost
                            best_feasible_assignment = dict(current_assignment)

                    if (
                        best_any_penalized_cost is None
                        or total_violations < best_any_violations
                        or (total_violations == best_any_violations and penalized_cost < best_any_penalized_cost)
                    ):
                        best_any_penalized_cost = penalized_cost
                        best_any_violations = total_violations
                    break

            if restart_budget_exhausted or not swap_improved:
                # Reached local optimum or exhausted pair evaluation budget for this restart
                break

    if best_feasible_assignment is None or best_feasible_cost is None:
        raise SolverExecutionError(
            f"Classical heuristic failed to find a feasible solution for problem '{problem.problem_id}' "
            f"within evaluation budget ({total_evaluations} evaluations across {total_starts_executed} starts). "
            f"Best candidate had {best_any_violations} constraint violation units (capacity + workload)."
        )

    # Deterministic tie-breaking on final assignment dict is inherently stable (keys in problem.tasks order)
    ordered_assignment = {t: best_feasible_assignment[t] for t in problem.tasks}

    # Independent solution validation
    cand_to_validate = CandidateAssignment(
        assignment=ordered_assignment,
        solver_reported_objective=best_feasible_cost,
        solver_id=CLASSICAL_HEURISTIC_SOLVER_ID,
        solver_status="SUCCESS",
    )
    val_report = validate_candidate_solution(problem, cand_to_validate)
    if not val_report.is_feasible or not val_report.is_structurally_valid:
        raise SolverExecutionError(
            f"Heuristic best incumbent failed independent validation: {val_report.error_messages}"
        )

    if pair_budget_exhausted:
        termination_reason = "pair_evaluation_budget_exhausted"
        is_converged = False
    else:
        termination_reason = "local_optima_reached_or_max_iterations"
        is_converged = True

    return CandidateAssignment(
        assignment=ordered_assignment,
        solver_reported_objective=val_report.recalculated_objective,
        solver_id=CLASSICAL_HEURISTIC_SOLVER_ID,
        solver_status="SUCCESS",
        metadata={
            "method": "deterministic_multi_start_local_search",
            "starts_executed": total_starts_executed,
            "moves_accepted": total_moves_accepted,
            "evaluations_performed": total_evaluations,
            "pair_evaluations_performed": total_pair_evaluations,
            "max_pair_evaluations_per_restart": max_pair_evaluations_per_restart,
            "pair_budget_exhausted": pair_budget_exhausted,
            "termination_reason": termination_reason,
            "is_converged": is_converged,
            "independent_validation_status": val_report.validation_status,
        },
    )
