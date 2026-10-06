"""Stage 4 — Ideal Shot Profiler (IDEAL_SHOTS).

Frozen Rules:
- Simulator: Qiskit AerSimulator (ideal)
- Predeclared deterministic simulator seeds: [20261001, 20261002, 20261003, 20261004, 20261005]
- Shot count candidate: 1024 shots per seed
- Evaluated at selected shared parameter candidate (or tested points)
- Measures:
  - P(valid)
  - P(feasible)
  - P(optimum)
  - expected feasible objective
  - sampling variation across seeds (mean, standard deviation, min, max)
- Output class: IDEAL_SHOTS (explicitly separated from IDEAL_STATEVECTOR)
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from qiskit_aer import AerSimulator

from circuit_builder import build_dev_qaoa_circuit
from exact_reference import decode_one_hot_bitstring_general, evaluate_assignment_general

DETERMINISTIC_SHOT_SEEDS = [20261001, 20261002, 20261003, 20261004, 20261005]
DEFAULT_SHOT_COUNT = 1024


def run_single_shot_trial(
    seed: int,
    num_tasks: int,
    costs: Dict[int, Dict[str, int]],
    capacities: Dict[str, int],
    exact_opt_cost: int,
    exact_opt_assignment: List[str],
    gamma: float,
    beta: float,
    shots: int = DEFAULT_SHOT_COUNT,
    p_cap: float = 10.0,
) -> Dict[str, Any]:
    """Execute an ideal Aer shot simulation trial for a given seed."""
    qc = build_dev_qaoa_circuit(
        num_tasks=num_tasks,
        costs=costs,
        capacities=capacities,
        gamma=gamma,
        beta=beta,
        p_cap=p_cap,
        p_struct=0.0,
        include_measurement=True,
    )

    sim = AerSimulator()
    result = sim.run(qc.decompose(), shots=shots, seed_simulator=seed).result()
    counts = result.get_counts()

    target_opt_tuple = tuple(exact_opt_assignment)

    valid_shots = 0
    feasible_shots = 0
    optimum_shots = 0
    weighted_feasible_cost = 0.0

    for bitstr, cnt in counts.items():
        assignment = decode_one_hot_bitstring_general(bitstr, num_tasks)
        if assignment is None:
            continue
        valid_shots += cnt

        eval_res = evaluate_assignment_general(assignment, num_tasks, costs, capacities, p_cap)
        if eval_res.is_feasible:
            feasible_shots += cnt
            weighted_feasible_cost += cnt * eval_res.raw_cost
            if assignment == target_opt_tuple:
                optimum_shots += cnt

    p_valid = valid_shots / shots
    p_feasible = feasible_shots / shots
    p_optimum = optimum_shots / shots
    expected_feasible_obj = (
        (weighted_feasible_cost / feasible_shots) if feasible_shots > 0 else None
    )

    return {
        "seed": seed,
        "requested_shots": shots,
        "p_valid": p_valid,
        "p_feasible": p_feasible,
        "p_optimum": p_optimum,
        "expected_feasible_objective": expected_feasible_obj,
        "valid_count": valid_shots,
        "feasible_count": feasible_shots,
        "optimum_count": optimum_shots,
        "unique_bitstrings_observed": len(counts),
    }


def profile_dev_instance_shots(
    instance: Dict[str, Any],
    gamma: float,
    beta: float,
    seeds: Optional[List[int]] = None,
    shots_per_seed: int = DEFAULT_SHOT_COUNT,
    p_cap: float = 10.0,
) -> Dict[str, Any]:
    """Profile multi-seed ideal shots for a DEV instance at (gamma, beta)."""
    if seeds is None:
        seeds = DETERMINISTIC_SHOT_SEEDS

    num_tasks = instance["num_tasks"]
    costs = {int(t): c for t, c in instance["assignment_cost_matrix"].items()}
    capacities = instance["capacities"]
    exact_opt_cost = instance["exact_optimum_objective"]
    exact_opt_assignment = instance["exact_optimum_assignment"]

    trials = []
    for s in seeds:
        t_res = run_single_shot_trial(
            seed=s,
            num_tasks=num_tasks,
            costs=costs,
            capacities=capacities,
            exact_opt_cost=exact_opt_cost,
            exact_opt_assignment=exact_opt_assignment,
            gamma=gamma,
            beta=beta,
            shots=shots_per_seed,
            p_cap=p_cap,
        )
        trials.append(t_res)

    p_opt_list = [t["p_optimum"] for t in trials]
    p_feas_list = [t["p_feasible"] for t in trials]
    p_val_list = [t["p_valid"] for t in trials]
    exp_obj_list = [
        t["expected_feasible_objective"]
        for t in trials
        if t["expected_feasible_objective"] is not None
    ]

    def stats(arr: List[float]) -> Dict[str, Optional[float]]:
        if not arr:
            return {"mean": None, "std": None, "min": None, "max": None}
        m = float(np.mean(arr))
        s = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
        return {
            "mean": m,
            "std": s,
            "min": float(min(arr)),
            "max": float(max(arr)),
        }

    return {
        "slot_id": instance["slot_id"],
        "num_tasks": num_tasks,
        "parameter_point": {"gamma": gamma, "beta": beta},
        "shots_per_seed": shots_per_seed,
        "total_shots_pooled": shots_per_seed * len(seeds),
        "seeds": seeds,
        "trials": trials,
        "p_valid_statistics": stats(p_val_list),
        "p_feasible_statistics": stats(p_feas_list),
        "p_optimum_statistics": stats(p_opt_list),
        "expected_feasible_objective_statistics": stats(exp_obj_list),
    }
