"""Bounded local QAOA search. This module has no reference-solver dependency."""

from __future__ import annotations

import math
import time
from typing import Any

from qit_solver.constants import DEFAULT_QUANTUM_MAX_QUBITS
from qit_solver.exceptions import SolverExecutionError
from qit_solver.model import ResourceAllocationProblem
from qit_solver.quantum_decoding import decode_quantum_sample
from qit_solver.quantum_defaults import DEFAULT_BETA, DEFAULT_GAMMA, DEFAULT_QUANTUM_BACKEND, DEFAULT_SEED, DEFAULT_SHOTS
from qit_solver.quantum_encoding import encode_problem, evaluate_bitstring_energy
from qit_solver.quantum_repair import (
    PROVENANCE_CLASSICAL_REPAIRED,
    PROVENANCE_RAW_QUANTUM_FEASIBLE,
    PROVENANCE_REPAIR_FAILED,
    repair_quantum_sample,
)
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

DEFAULT_GAMMA_GRID = (0.2, 0.7)
DEFAULT_BETA_GRID = (0.4, 0.8)
DEFAULT_MAX_PARAMETER_EVALUATIONS = 16
DEFAULT_MAX_TOTAL_SHOTS = 16384
DEFAULT_QUANTUM_STRATEGY = "parameter_search"


def _get_execute_local_quantum_pipeline() -> Any:
    """Lazily import execute_local_quantum_pipeline on first quantum simulation."""
    fn = globals().get("execute_local_quantum_pipeline")
    if fn is None:
        from qit_solver.quantum_execution import execute_local_quantum_pipeline as _exec
        globals()["execute_local_quantum_pipeline"] = _exec
        return _exec
    return fn


def __getattr__(name: str) -> Any:
    if name == "execute_local_quantum_pipeline":
        return _get_execute_local_quantum_pipeline()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def quantum_candidate(problem: ResourceAllocationProblem, config: dict[str, Any] | None = None) -> CandidateAssignment:
    """Search sampled assignments using only independently validated objectives.

    Each grid point receives its own simulator execution with the same seed. Repeated
    calls on the same Aer version/configuration yield identical count dictionaries.
    """
    cfg = config or {}
    strategy = cfg.get("quantum_strategy", DEFAULT_QUANTUM_STRATEGY)
    if strategy not in ("fixed", "parameter_search"):
        raise SolverExecutionError("quantum_strategy must be fixed or parameter_search")
    shots = cfg.get("shots", DEFAULT_SHOTS)
    seed = cfg.get("seed", DEFAULT_SEED)
    gamma_grid = tuple(cfg.get("gamma_grid", DEFAULT_GAMMA_GRID)) if strategy == "parameter_search" else (cfg.get("gamma", DEFAULT_GAMMA),)
    beta_grid = tuple(cfg.get("beta_grid", DEFAULT_BETA_GRID)) if strategy == "parameter_search" else (cfg.get("beta", DEFAULT_BETA),)
    max_evals = cfg.get("max_parameter_evaluations", DEFAULT_MAX_PARAMETER_EVALUATIONS)
    max_shots = cfg.get("max_total_shots", DEFAULT_MAX_TOTAL_SHOTS)
    enable_classical_repair = cfg.get("enable_classical_repair", False)
    if not isinstance(enable_classical_repair, bool):
        raise SolverExecutionError("enable_classical_repair must be a boolean")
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
    best_repaired = None
    total_structural = total_feasible = 0
    total_repaired_candidates = 0
    total_repair_failed = 0
    total_repair_time = 0.0
    distinct_states: set[str] = set()
    feasible_assignments: set[tuple[str, ...]] = set()
    repaired_assignments: set[tuple[str, ...]] = set()
    configurations = []
    counts_by_configuration = []
    failed_configurations = 0
    pooled_counts: dict[str, int] = {}
    total_sim_time = 0.0
    pipeline_fn = _get_execute_local_quantum_pipeline()
    for index, (gamma, beta) in enumerate(pairs):
        t0 = time.perf_counter()
        try:
            sample = pipeline_fn(problem, encoding=encoding, shots=shots, seed=seed, gamma=gamma, beta=beta)
            total_sim_time += (time.perf_counter() - t0)
        except MemoryError:
            raise
        except Exception as exc:
            total_sim_time += (time.perf_counter() - t0)
            failed_configurations += 1
            counts_by_configuration.append({})
            configurations.append({"gamma": gamma, "beta": beta, "shots": 0, "requested_shots": shots,
                                   "distinct_states": 0, "structurally_valid_shots": 0,
                                   "feasible_shots": 0, "best_feasible_objective": None,
                                   "termination_reason": "execution_failed", "error": str(exc)})
            continue
        counts_by_configuration.append(dict(sample.counts))
        structural = feasible = 0
        config_repaired_shots = 0
        config_best = None
        config_best_repaired = None
        for bitstring, count in sample.counts.items():
            distinct_states.add(bitstring)
            decoded = decode_quantum_sample(bitstring, problem, encoding)
            is_raw_feasible = False
            if decoded is not None:
                structural += count
                candidate = CandidateAssignment(assignment=decoded, solver_id="quantum_local")
                report = validate_candidate_solution(problem, candidate)
                if report.is_structurally_valid and report.is_feasible and report.recalculated_objective is not None:
                    is_raw_feasible = True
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

            if not is_raw_feasible and enable_classical_repair:
                rep_res = repair_quantum_sample(bitstring, problem, encoding)
                total_repair_time += rep_res.execution_time
                if rep_res.status == PROVENANCE_CLASSICAL_REPAIRED and rep_res.repaired_assignment is not None:
                    rep_cand = CandidateAssignment(
                        assignment=rep_res.repaired_assignment,
                        solver_reported_objective=rep_res.recalculated_objective,
                        solver_id="quantum_local",
                    )
                    rep_rep = validate_candidate_solution(problem, rep_cand)
                    if (
                        rep_rep.is_structurally_valid
                        and rep_rep.is_feasible
                        and rep_rep.total_capacity_violations == 0
                        and rep_rep.is_objective_consistent is not False
                        and rep_rep.recalculated_objective is not None
                    ):
                        config_repaired_shots += count
                        total_repaired_candidates += count
                        repaired_assignments.add(tuple(rep_res.repaired_assignment[t] for t in problem.tasks))
                        rep_key = (rep_rep.recalculated_objective, rep_res.repair_distance, -count, index, bitstring)
                        rep_item = (rep_key, bitstring, count, rep_res.repaired_assignment, gamma, beta, rep_rep, rep_res)
                        if config_best_repaired is None or rep_key < config_best_repaired[0]:
                            config_best_repaired = rep_item
                        if best_repaired is None or rep_key < best_repaired[0]:
                            best_repaired = rep_item
                    else:
                        total_repair_failed += count
                else:
                    total_repair_failed += count

        total_structural += structural
        total_feasible += feasible
        cfg_entry = {
            "gamma": gamma, "beta": beta, "shots": shots,
            "distinct_states": len(sample.counts),
            "structurally_valid_shots": structural, "feasible_shots": feasible,
            "best_feasible_objective": config_best[6].recalculated_objective if config_best else None,
            "termination_reason": "completed",
        }
        if enable_classical_repair:
            cfg_entry["repaired_shots"] = config_repaired_shots
            cfg_entry["best_repaired_objective"] = config_best_repaired[6].recalculated_objective if config_best_repaired else None
        configurations.append(cfg_entry)

    total_shots = (len(pairs) - failed_configurations) * shots

    # Separate metrics reporting
    raw_feasible_shots = total_feasible
    raw_feasible_rate = total_feasible / total_shots if total_shots else 0.0
    invalid_shots = total_shots - total_feasible
    repaired_candidate_count = total_repaired_candidates
    repaired_success_rate = (total_repaired_candidates / invalid_shots) if (invalid_shots > 0 and enable_classical_repair) else 0.0
    best_raw_objective = best[6].recalculated_objective if best else None
    best_repaired_objective = best_repaired[6].recalculated_objective if best_repaired else None

    # Candidate selection
    selected_winner = None
    if not enable_classical_repair:
        if best:
            selected_winner = ("raw", best)
    else:
        if best is not None and best_repaired is not None:
            if best_repaired[6].recalculated_objective < best[6].recalculated_objective:
                selected_winner = ("repaired", best_repaired)
            else:
                selected_winner = ("raw", best)
        elif best is not None:
            selected_winner = ("raw", best)
        elif best_repaired is not None:
            selected_winner = ("repaired", best_repaired)

    if selected_winner is not None and selected_winner[0] == "raw":
        chosen = selected_winner[1]
        selected_bitstring = chosen[1]
        selected_sample_count = pooled_counts.get(selected_bitstring, 0)
        selected_energy = evaluate_bitstring_energy(selected_bitstring, problem, encoding)
        selected_assignment = chosen[3]
        selected_gamma = chosen[4]
        selected_beta = chosen[5]
        selected_objective = chosen[6].recalculated_objective
        validation_status = chosen[6].validation_status
        is_structurally_valid = True
        solver_status = "SUCCESS"
        provenance = PROVENANCE_RAW_QUANTUM_FEASIBLE
        repair_distance = 0
        repair_outcome = "NOT_REPAIRED" if not enable_classical_repair else PROVENANCE_RAW_QUANTUM_FEASIBLE
        repaired_bitstring = selected_bitstring
        selected_cfg_count = chosen[2]
    elif selected_winner is not None and selected_winner[0] == "repaired":
        chosen = selected_winner[1]
        rep_res = chosen[7]
        selected_bitstring = rep_res.original_bitstring
        selected_sample_count = chosen[2]
        selected_repaired_bitstring = rep_res.repaired_bitstring
        selected_energy = evaluate_bitstring_energy(selected_repaired_bitstring, problem, encoding) if selected_repaired_bitstring else None
        selected_assignment = chosen[3]
        selected_gamma = chosen[4]
        selected_beta = chosen[5]
        selected_objective = chosen[6].recalculated_objective
        validation_status = chosen[6].validation_status
        is_structurally_valid = True
        solver_status = "SUCCESS"
        provenance = PROVENANCE_CLASSICAL_REPAIRED
        repair_distance = rep_res.repair_distance
        repair_outcome = PROVENANCE_CLASSICAL_REPAIRED
        repaired_bitstring = selected_repaired_bitstring
        selected_cfg_count = chosen[2]
    else:
        selected_bitstring = None
        selected_sample_count = 0
        selected_energy = None
        selected_assignment = {}
        selected_gamma = None
        selected_beta = None
        selected_objective = None
        validation_status = "NO_FEASIBLE_SAMPLE"
        is_structurally_valid = False
        solver_status = "NO_FEASIBLE_SAMPLE"
        provenance = PROVENANCE_REPAIR_FAILED if enable_classical_repair else "NO_FEASIBLE_SAMPLE"
        repair_distance = None
        repair_outcome = PROVENANCE_REPAIR_FAILED if enable_classical_repair else "NONE"
        repaired_bitstring = None
        selected_cfg_count = 0

    metadata = {
        "strategy": strategy, "strategy_id": "qaoa_p1", "parameter_search_mode": "cartesian_grid" if strategy == "parameter_search" else "fixed",
        "encoding_version": encoding.encoding_version, "backend_type": DEFAULT_QUANTUM_BACKEND,
        "seed": seed, "selected_gamma": selected_gamma, "selected_beta": selected_beta,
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
        "selected_bitstring": selected_bitstring, "selected_sample_count": selected_sample_count,
        "selected_energy": selected_energy,
        "selected_probability": selected_sample_count / total_shots if total_shots else 0.0,
        "selected_configuration_sample_count": selected_cfg_count,
        "independently_recalculated_objective": selected_objective,
        "validation_status": validation_status,
        "is_structurally_valid": is_structurally_valid,
        "termination_reason": ("partial_execution_failure" if failed_configurations else "completed") if selected_winner else ("all_executions_failed" if failed_configurations == len(pairs) else "no_feasible_sample"),
        "parameter_results": configurations,
        "sample_counts_by_configuration": counts_by_configuration,
        "max_parameter_evaluations": max_evals, "max_total_shots": max_shots,
        "num_logical_variables": encoding.num_logical_variables,

        # Classical repair metrics & provenance
        "enable_classical_repair": enable_classical_repair,
        "provenance": provenance,
        "original_bitstring": selected_bitstring,
        "repair_distance": repair_distance,
        "repair_outcome": repair_outcome,
        "repaired_bitstring": repaired_bitstring,
        "raw_feasible_shots": raw_feasible_shots,
        "raw_feasible_rate": raw_feasible_rate,
        "repaired_candidate_count": repaired_candidate_count,
        "repaired_success_rate": repaired_success_rate,
        "unique_repaired_assignments": len(repaired_assignments),
        "best_raw_objective": best_raw_objective,
        "best_repaired_objective": best_repaired_objective,
        "classical_repair_execution_time": total_repair_time,
        "quantum_simulation_time": total_sim_time,
    }
    return CandidateAssignment(
        assignment=dict(selected_assignment),
        solver_reported_objective=selected_objective,
        solver_id="quantum_local",
        solver_status=solver_status,
        metadata=metadata,
    )
