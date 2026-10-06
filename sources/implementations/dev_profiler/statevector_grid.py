"""Stage 4 — QAOA Parameter Landscape Grid Profiler (IDEAL_STATEVECTOR).

Frozen Rules:
- Model: ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER, p=1
- Deterministic parameter search grid predeclared before evaluation:
  - 25 points: 5 gamma values x 5 beta values
  - gamma values: [0.10, 0.30, 0.50, 0.70, 0.90] (or [0.2, 0.4, 0.6, 0.8, 1.0])
  - beta values:  [0.10, 0.30, 0.50, 0.70, 0.90]
- Evaluates:
  - P(valid)
  - P(feasible)
  - P(optimum)
  - E[obj | feasible]
  - Optimization enrichment relative to uniform reference distribution:
    - E_opt = P(optimum) / P_unif(optimum) where P_unif(optimum) = 1 / |F|
- Output class: IDEAL_STATEVECTOR
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

import numpy as np
from qiskit.quantum_info import Statevector

from circuit_builder import build_dev_qaoa_circuit
from exact_reference import decode_one_hot_bitstring_general, evaluate_assignment_general

# Predeclared deterministic 5x5 parameter grid (25 points)
GRID_GAMMA_VALUES = [0.1, 0.3, 0.5, 0.7, 0.9]
GRID_BETA_VALUES = [0.1, 0.3, 0.5, 0.7, 0.9]


def evaluate_statevector_point(
    num_tasks: int,
    costs: Dict[int, Dict[str, int]],
    capacities: Dict[str, int],
    exact_opt_cost: int,
    exact_opt_assignment: List[str],
    feasible_count: int,
    gamma: float,
    beta: float,
    p_cap: float = 10.0,
) -> Dict[str, Any]:
    """Evaluate ideal statevector metrics at a single (gamma, beta) point."""
    qc = build_dev_qaoa_circuit(
        num_tasks=num_tasks,
        costs=costs,
        capacities=capacities,
        gamma=gamma,
        beta=beta,
        p_cap=p_cap,
        p_struct=0.0,
        include_measurement=False,
    )

    sv = Statevector.from_instruction(qc.decompose())
    probs_dict = sv.probabilities_dict()

    p_valid = 0.0
    p_feasible = 0.0
    p_optimum = 0.0
    weighted_feasible_obj = 0.0

    target_opt_tuple = tuple(exact_opt_assignment)

    for bitstr, p in probs_dict.items():
        if p <= 1e-15:
            continue
        assignment = decode_one_hot_bitstring_general(bitstr, num_tasks)
        if assignment is None:
            continue
        p_valid += p

        eval_res = evaluate_assignment_general(assignment, num_tasks, costs, capacities, p_cap)
        if eval_res.is_feasible:
            p_feasible += p
            weighted_feasible_obj += p * eval_res.raw_cost
            if assignment == target_opt_tuple:
                p_optimum += p

    expected_feasible_obj = (weighted_feasible_obj / p_feasible) if p_feasible > 1e-12 else None
    uniform_p_opt = 1.0 / feasible_count if feasible_count > 0 else 0.0
    enrichment = (p_optimum / uniform_p_opt) if uniform_p_opt > 0 else 0.0

    return {
        "gamma": gamma,
        "beta": beta,
        "p_valid": p_valid,
        "p_feasible": p_feasible,
        "p_optimum": p_optimum,
        "expected_feasible_objective": expected_feasible_obj,
        "uniform_p_optimum_reference": uniform_p_opt,
        "optimization_enrichment": enrichment,
        "statevector_norm": float(np.linalg.norm(sv.data)),
    }


def sweep_parameter_grid_for_instance(
    instance: Dict[str, Any],
    gamma_values: List[float] = GRID_GAMMA_VALUES,
    beta_values: List[float] = GRID_BETA_VALUES,
    p_cap: float = 10.0,
) -> Dict[str, Any]:
    """Execute complete 25-point parameter grid sweep for a DEV instance."""
    num_tasks = instance["num_tasks"]
    costs = {int(t): c for t, c in instance["assignment_cost_matrix"].items()}
    capacities = instance["capacities"]
    exact_opt_cost = instance["exact_optimum_objective"]
    exact_opt_assignment = instance["exact_optimum_assignment"]
    feasible_count = instance["exact_feasible_count"]

    grid_results = []
    best_point = None

    for g_idx, gamma in enumerate(gamma_values):
        for b_idx, beta in enumerate(beta_values):
            point_res = evaluate_statevector_point(
                num_tasks=num_tasks,
                costs=costs,
                capacities=capacities,
                exact_opt_cost=exact_opt_cost,
                exact_opt_assignment=exact_opt_assignment,
                feasible_count=feasible_count,
                gamma=gamma,
                beta=beta,
                p_cap=p_cap,
            )
            point_res["grid_index"] = len(grid_results)
            point_res["gamma_index"] = g_idx
            point_res["beta_index"] = b_idx
            grid_results.append(point_res)

            # Optimization criterion: maximize P(optimum)
            if best_point is None or point_res["p_optimum"] > best_point["p_optimum"]:
                best_point = point_res

    assert best_point is not None

    return {
        "slot_id": instance["slot_id"],
        "num_tasks": num_tasks,
        "grid_definition": {
            "gamma_values": gamma_values,
            "beta_values": beta_values,
            "total_points": len(grid_results),
        },
        "best_instance_point": best_point,
        "grid_results": grid_results,
    }
