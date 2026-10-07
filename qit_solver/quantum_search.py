"""Bounded local QAOA search. This module has no reference-solver dependency."""

from __future__ import annotations

import math
from typing import Any

from qit_solver.constants import DEFAULT_QUANTUM_MAX_QUBITS
from qit_solver.exceptions import SolverExecutionError
from qit_solver.model import ResourceAllocationProblem
from qit_solver.quantum_decoding import decode_quantum_sample
from qit_solver.quantum_encoding import encode_problem, evaluate_bitstring_energy
from qit_solver.quantum_execution import (
    DEFAULT_BETA, DEFAULT_GAMMA, DEFAULT_SEED, DEFAULT_SHOTS, DEFAULT_QUANTUM_BACKEND,
    execute_local_quantum_pipeline,
)
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

DEFAULT_GAMMA_GRID = (0.2, 0.7)
DEFAULT_BETA_GRID = (0.4, 0.8)
DEFAULT_MAX_PARAMETER_EVALUATIONS = 16
DEFAULT_MAX_TOTAL_SHOTS = 16384


def quantum_candidate(problem: ResourceAllocationProblem, config: dict[str, Any] | None = None) -> CandidateAssignment:
    """Search sampled assignments using only independently validated objectives.

    Each grid point receives its own simulator execution with the same seed. Repeated
    calls on the same Aer version/configuration yield identical count dictionaries.
    """
    cfg = config or {}
    strategy = cfg.get("quantum_strategy", "fixed")
    if strategy not in ("fixed", "parameter_search"):
        raise SolverExecutionError("quantum_strategy must be fixed or parameter_search")
    shots = cfg.get("shots", DEFAULT_SHOTS)
    seed = cfg.get("seed", DEFAULT_SEED)
    gamma_grid = tuple(cfg.get("gamma_grid", DEFAULT_GAMMA_GRID)) if strategy == "parameter_search" else (cfg.get("gamma", DEFAULT_GAMMA),)
    beta_grid = tuple(cfg.get("beta_grid", DEFAULT_BETA_GRID)) if strategy == "parameter_search" else (cfg.get("beta", DEFAULT_BETA),)
    max_evals = cfg.get("max_parameter_evaluations", DEFAULT_MAX_PARAMETER_EVALUATIONS)
    max_shots = cfg.get("max_total_shots", DEFAULT_MAX_TOTAL_SHOTS)
    if not isinstance(shots, int) or isinstance(shots, bool) or shots <= 0:
        raise SolverExecutionError("shots must be a positive integer")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise SolverExecutionError("seed must be an integer")
    if not isinstance(max_evals, int) or isinstance(max_evals, bool) or max_evals <= 0:
        raise SolverExecutionError("max_parameter_evaluations must be positive")
    if not isinstance(max_shots, int) or isinstance(max_shots, bool) or max_shots <= 0:
        raise SolverExecutionError("max_total_shots must be positive")
    if not gamma_grid or not beta_grid or any(not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v) for v in (*gamma_grid, *beta_grid)):
        raise SolverExecutionError("parameter grids must contain finite numbers")
    pairs = [(float(g), float(b)) for g in gamma_grid for b in beta_grid]
    if len(set(pairs)) != len(pairs):
        raise SolverExecutionError("parameter grid contains duplicate configurations")
    if len(pairs) > max_evals:
        raise SolverExecutionError("parameter evaluation budget exceeded")
    if len(pairs) * shots > max_shots:
        raise SolverExecutionError("total quantum shot budget exceeded")

    encoding = encode_problem(problem, p_struct=cfg.get("p_struct", 15.0), p_cap=cfg.get("p_cap", 10.0))
    if encoding.num_logical_variables > DEFAULT_QUANTUM_MAX_QUBITS:
        raise SolverExecutionError("quantum-local capability limit exceeded")

    best = None
    total_structural = total_feasible = 0
    distinct_states: set[str] = set()
    feasible_assignments: set[tuple[str, ...]] = set()
    configurations = []
    counts_by_configuration = []
    failed_configurations = 0
    pooled_counts: dict[str, int] = {}
    for index, (gamma, beta) in enumerate(pairs):
        try:
            sample = execute_local_quantum_pipeline(problem, encoding=encoding, shots=shots, seed=seed, gamma=gamma, beta=beta)
        except Exception as exc:
            failed_configurations += 1
            counts_by_configuration.append({})
            configurations.append({"gamma": gamma, "beta": beta, "shots": 0, "requested_shots": shots,
                                   "distinct_states": 0, "structurally_valid_shots": 0,
                                   "feasible_shots": 0, "best_feasible_objective": None,
                                   "termination_reason": "execution_failed", "error": str(exc)})
            continue
        counts_by_configuration.append(dict(sample.counts))
        structural = feasible = 0
        config_best = None
        for bitstring, count in sample.counts.items():
            distinct_states.add(bitstring)
            decoded = decode_quantum_sample(bitstring, problem, encoding)
            if decoded is None:
                continue
            structural += count
            candidate = CandidateAssignment(assignment=decoded, solver_id="quantum_local")
            report = validate_candidate_solution(problem, candidate)
            if not report.is_structurally_valid or not report.is_feasible or report.recalculated_objective is None:
                continue
            feasible += count
            feasible_assignments.add(tuple(decoded[t] for t in problem.tasks))
            pooled_counts[bitstring] = pooled_counts.get(bitstring, 0) + count
            # The validator's objective is the first ordering field. Tie breaks are stable.
            key = (report.recalculated_objective, -count, index, bitstring)
            item = (key, bitstring, count, decoded, gamma, beta, report)
            if config_best is None or key < config_best[0]:
                config_best = item
            if best is None or key < best[0]:
                best = item
        total_structural += structural
        total_feasible += feasible
        configurations.append({
            "gamma": gamma, "beta": beta, "shots": shots,
            "distinct_states": len(sample.counts),
            "structurally_valid_shots": structural, "feasible_shots": feasible,
            "best_feasible_objective": config_best[6].recalculated_objective if config_best else None,
            "termination_reason": "completed",
        })

    total_shots = (len(pairs) - failed_configurations) * shots
    selected = best[1] if best else None
    selected_count = pooled_counts.get(selected, 0) if selected else 0
    metadata = {
        "strategy": strategy, "strategy_id": "qaoa_p1", "parameter_search_mode": "cartesian_grid" if strategy == "parameter_search" else "fixed",
        "encoding_version": encoding.encoding_version, "backend_type": DEFAULT_QUANTUM_BACKEND,
        "seed": seed, "selected_gamma": best[4] if best else None, "selected_beta": best[5] if best else None,
        "parameter_configurations_evaluated": len(pairs), "shots_per_configuration": shots,
        "failed_parameter_configurations": failed_configurations,
        "shots": shots, "num_tasks": encoding.num_tasks, "num_resources": encoding.num_resources,
        "drop_enabled": encoding.drop_enabled, "p_struct": encoding.p_struct, "p_cap": encoding.p_cap,
        "total_shots": total_shots, "requested_total_shots": len(pairs) * shots,
        "circuit_executions": len(pairs),
        "distinct_states_count": len(distinct_states),
        "structurally_valid_samples": total_structural,
        "independently_feasible_candidates": total_feasible,
        "structurally_valid_sample_rate": total_structural / total_shots if total_shots else 0.0,
        "feasible_sample_rate": total_feasible / total_shots if total_shots else 0.0,
        "unique_feasible_assignments": len(feasible_assignments),
        "best_feasible_objective": best[6].recalculated_objective if best else None,
        "selected_bitstring": selected, "selected_sample_count": selected_count,
        "selected_energy": evaluate_bitstring_energy(selected, problem, encoding) if selected else None,
        "selected_probability": selected_count / total_shots if total_shots else 0.0,
        "selected_configuration_sample_count": best[2] if best else 0,
        "independently_recalculated_objective": best[6].recalculated_objective if best else None,
        "validation_status": best[6].validation_status if best else "NO_FEASIBLE_SAMPLE",
        "is_structurally_valid": best is not None,
        "termination_reason": ("partial_execution_failure" if failed_configurations else "completed") if best else ("all_executions_failed" if failed_configurations == len(pairs) else "no_feasible_sample"),
        "parameter_results": configurations,
        "sample_counts_by_configuration": counts_by_configuration,
        "max_parameter_evaluations": max_evals, "max_total_shots": max_shots,
        "num_logical_variables": encoding.num_logical_variables,
    }
    return CandidateAssignment(
        assignment=dict(best[3]) if best else {},
        solver_reported_objective=best[6].recalculated_objective if best else None,
        solver_id="quantum_local",
        solver_status="SUCCESS" if best else "NO_FEASIBLE_SAMPLE",
        metadata=metadata,
    )
