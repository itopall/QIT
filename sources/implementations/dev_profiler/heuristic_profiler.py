"""Stage 4 — Classical Heuristic Profiler under Frozen Evaluation Budget.

Frozen Contract:
- K_budget(N) = min(16 * N^2, floor(0.25 * 4^N))
- N=3: 16 evals
- N=4: 64 evals
- Predeclared deterministic restart seeds: [20261001, 20261002, 20261003, 20261004, 20261005]
- Algorithm: Multi-restart local search / random restart hill climbing with bounded evaluations.
- Measures:
  - best objective found
  - objective gap from exact optimum
  - feasibility
  - evaluations used
  - success rate of reaching exact optimum
  - empirical k* diagnostic (evaluations needed to first reach exact optimum, or null)
  - wall-clock time as telemetry only
"""

from __future__ import annotations

import math
import random
import time
from typing import Any, Dict, List, Optional, Tuple

from exact_reference import OPTIONS, evaluate_assignment_general

DETERMINISTIC_HEURISTIC_SEEDS = [20261001, 20261002, 20261003, 20261004, 20261005]


def compute_k_budget(num_tasks: int) -> int:
    """Compute permanently frozen classical evaluation budget."""
    return min(16 * (num_tasks**2), math.floor(0.25 * (4**num_tasks)))


def run_single_heuristic_trial(
    seed: int,
    num_tasks: int,
    costs: Dict[int, Dict[str, int]],
    capacities: Dict[str, int],
    exact_opt_cost: int,
    p_cap: float = 10.0,
) -> Dict[str, Any]:
    """Execute a single deterministic heuristic run bounded by K_budget(N)."""
    k_budget = compute_k_budget(num_tasks)
    rng = random.Random(seed)

    start_time = time.perf_counter()

    evals_used = 0
    k_star: Optional[int] = None
    best_eval = None

    # Deterministic heuristic: Multi-restart randomized local search
    # Step 1: Draw a random initial assignment
    # Step 2: Evaluate 1-opt neighbors until local optimum or budget exhausted
    # If local optimum reached and budget remains, restart from fresh random assignment

    while evals_used < k_budget:
        # Start a restart
        current_assignment = tuple(rng.choice(OPTIONS) for _ in range(num_tasks))
        current_res = evaluate_assignment_general(
            current_assignment, num_tasks, costs, capacities, p_cap
        )
        evals_used += 1

        if best_eval is None or (
            current_res.is_feasible and not best_eval.is_feasible
        ) or (
            current_res.is_feasible
            and best_eval.is_feasible
            and current_res.raw_cost < best_eval.raw_cost
        ) or (
            not current_res.is_feasible
            and not best_eval.is_feasible
            and current_res.penalized_cost < best_eval.penalized_cost
        ):
            best_eval = current_res

        if current_res.is_feasible and current_res.raw_cost == exact_opt_cost and k_star is None:
            k_star = evals_used

        # Local search neighborhood: change one task's assignment
        improved = True
        while improved and evals_used < k_budget:
            improved = False
            # Permute neighborhood order deterministically via RNG
            tasks_order = list(range(num_tasks))
            rng.shuffle(tasks_order)

            for t in tasks_order:
                if evals_used >= k_budget:
                    break
                curr_opt = current_assignment[t]
                opts_order = [o for o in OPTIONS if o != curr_opt]
                rng.shuffle(opts_order)

                for next_opt in opts_order:
                    if evals_used >= k_budget:
                        break
                    cand = list(current_assignment)
                    cand[t] = next_opt
                    cand_tuple = tuple(cand)

                    cand_res = evaluate_assignment_general(
                        cand_tuple, num_tasks, costs, capacities, p_cap
                    )
                    evals_used += 1

                    if (
                        cand_res.is_feasible and not best_eval.is_feasible
                    ) or (
                        cand_res.is_feasible
                        and best_eval.is_feasible
                        and cand_res.raw_cost < best_eval.raw_cost
                    ) or (
                        not cand_res.is_feasible
                        and not best_eval.is_feasible
                        and cand_res.penalized_cost < best_eval.penalized_cost
                    ):
                        best_eval = cand_res

                    if cand_res.is_feasible and cand_res.raw_cost == exact_opt_cost and k_star is None:
                        k_star = evals_used

                    # Move acceptance criterion: strictly better penalized cost
                    if cand_res.penalized_cost < current_res.penalized_cost:
                        current_assignment = cand_tuple
                        current_res = cand_res
                        improved = True
                        break  # first improvement in task neighborhood

                if improved:
                    break

    elapsed_wall_clock = time.perf_counter() - start_time

    assert best_eval is not None
    gap = (best_eval.raw_cost - exact_opt_cost) if best_eval.is_feasible else None
    reached_opt = (best_eval.is_feasible and best_eval.raw_cost == exact_opt_cost)

    return {
        "seed": seed,
        "k_budget": k_budget,
        "evaluations_used": evals_used,
        "best_assignment": list(best_eval.assignment),
        "best_raw_cost": best_eval.raw_cost,
        "best_penalized_cost": best_eval.penalized_cost,
        "is_feasible": best_eval.is_feasible,
        "objective_gap_from_exact": gap,
        "reached_exact_optimum": reached_opt,
        "k_star_diagnostic": k_star,
        "wall_clock_seconds_telemetry": elapsed_wall_clock,
    }


def profile_dev_instance_heuristic(
    instance: Dict[str, Any],
    seeds: Optional[List[int]] = None,
    p_cap: float = 10.0,
) -> Dict[str, Any]:
    """Profile classical heuristic across deterministic seeds for a DEV instance."""
    if seeds is None:
        seeds = DETERMINISTIC_HEURISTIC_SEEDS

    num_tasks = instance["num_tasks"]
    costs = {int(t): c for t, c in instance["assignment_cost_matrix"].items()}
    capacities = instance["capacities"]
    exact_opt_cost = instance["exact_optimum_objective"]

    trials = []
    for s in seeds:
        trial = run_single_heuristic_trial(
            seed=s,
            num_tasks=num_tasks,
            costs=costs,
            capacities=capacities,
            exact_opt_cost=exact_opt_cost,
            p_cap=p_cap,
        )
        trials.append(trial)

    success_count = sum(1 for t in trials if t["reached_exact_optimum"])
    feasible_count = sum(1 for t in trials if t["is_feasible"])
    k_star_values = [t["k_star_diagnostic"] for t in trials if t["k_star_diagnostic"] is not None]

    mean_k_star = (sum(k_star_values) / len(k_star_values)) if k_star_values else None
    min_k_star = min(k_star_values) if k_star_values else None

    # Summary statistics
    best_costs = [t["best_raw_cost"] for t in trials if t["is_feasible"]]
    min_cost_found = min(best_costs) if best_costs else None
    gaps = [t["objective_gap_from_exact"] for t in trials if t["objective_gap_from_exact"] is not None]
    min_gap = min(gaps) if gaps else None
    mean_gap = (sum(gaps) / len(gaps)) if gaps else None

    total_wall_clock = sum(t["wall_clock_seconds_telemetry"] for t in trials)

    return {
        "slot_id": instance["slot_id"],
        "num_tasks": num_tasks,
        "k_budget": compute_k_budget(num_tasks),
        "num_trials": len(trials),
        "seeds": seeds,
        "trials": trials,
        "success_rate_to_exact": success_count / len(trials),
        "feasibility_rate": feasible_count / len(trials),
        "min_objective_found": min_cost_found,
        "min_gap_from_exact": min_gap,
        "mean_gap_from_exact": mean_gap,
        "empirical_k_star_mean_diagnostic": mean_k_star,
        "empirical_k_star_min_diagnostic": min_k_star,
        "total_wall_clock_seconds_telemetry": total_wall_clock,
    }
