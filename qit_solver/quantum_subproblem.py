"""Isolated, opt-in quantum subproblem adapter for NeighborhoodSubproblem.

Integrates depth-1 QAOA (AerSimulator local ideal statevector) with the
deterministic 4-task neighborhood decomposition system.

Enforces strict research boundaries:
- Four tasks maximum.
- Maximum 16 logical qubits.
- QAOA depth p = 1.
- Existing local Qiskit Aer simulator (no remote QPU).
- Strict shot budget accounting (default 1024 shots per neighborhood, including parameter search).
- Independent feasibility validation and delta verification.
- Rejection of infeasible or non-improving samples.
- Complete runtime, circuit, and provenance tracking.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from qit_solver.constants import DEFAULT_QUANTUM_MAX_QUBITS
from qit_solver.decomposition import (
    NeighborhoodSolveResult,
    NeighborhoodSubproblem,
)
from qit_solver.exceptions import SolverExecutionError
from qit_solver.model import ResourceAllocationProblem
from qit_solver.quantum_decoding import decode_quantum_sample
from qit_solver.quantum_encoding import (
    DEFAULT_P_CAP,
    DEFAULT_P_STRUCT,
    QuantumEncoding,
    build_hamiltonian,
    encode_problem,
    evaluate_bitstring_energy,
)
from qit_solver.quantum_execution import (
    DEFAULT_BETA,
    DEFAULT_GAMMA,
    DEFAULT_SEED,
    DEFAULT_SHOTS,
    build_qaoa_circuit,
    execute_local_quantum_pipeline,
)
from qit_solver.quantum_repair import (
    PROVENANCE_CLASSICAL_REPAIRED,
    PROVENANCE_RAW_QUANTUM_FEASIBLE,
    PROVENANCE_REPAIR_FAILED,
)
from qit_solver.quantum_search import (
    DEFAULT_BETA_GRID,
    DEFAULT_GAMMA_GRID,
    quantum_candidate,
)
from qit_solver.validator import (
    CandidateAssignment,
    validate_candidate_solution,
)

MAX_SUBPROBLEM_TASKS: int = 4
MAX_SUBPROBLEM_QUBITS: int = 16
DEFAULT_MAX_TOTAL_SHOTS: int = 1024
DEFAULT_QAOA_DEPTH_P: int = 1
DEFAULT_QUANTUM_BACKEND: str = "AerSimulator (local ideal statevector)"


def solve_subproblem_qaoa(
    neighborhood: NeighborhoodSubproblem,
    config: Optional[Dict[str, Any]] = None,
) -> NeighborhoodSolveResult:
    """Solve an extracted 4-task neighborhood subproblem using local QAOA (p=1).

    Parameters:
        neighborhood: Extracted NeighborhoodSubproblem containing subproblem data,
                      residual capacities, and incumbent restriction.
        config: Optional configuration dictionary:
            - quantum_strategy: "parameter_search" (default) or "fixed"
            - gamma_grid: tuple of gamma angles (default: (0.2, 0.7))
            - beta_grid: tuple of beta angles (default: (0.4, 0.8))
            - gamma: float (default: 0.2, used if fixed strategy)
            - beta: float (default: 0.4, used if fixed strategy)
            - shots: int (default: 256 for parameter_search with 4 configs, 1024 for fixed)
            - seed: int (default: 20261005)
            - max_total_shots: int (default: 1024)
            - enable_classical_repair: bool (default: False - QAOA raw mode)
            - p_struct: float (default: 15.0)
            - p_cap: float (default: 10.0)

    Enforces:
        - len(neighborhood.selected_tasks) <= 4
        - encoding.num_logical_variables <= 16
        - total_shots <= max_total_shots (default 1024)
        - QAOA depth p = 1
        - Local AerSimulator only
    """
    t_start = time.perf_counter()
    subprob = neighborhood.subproblem
    incumbent_cost = neighborhood.incumbent_sub_objective

    # 1. Enforce task ceiling
    if len(neighborhood.selected_tasks) > MAX_SUBPROBLEM_TASKS:
        raise SolverExecutionError(
            f"Quantum subproblem adapter strictly limited to at most {MAX_SUBPROBLEM_TASKS} tasks, "
            f"got {len(neighborhood.selected_tasks)}"
        )

    # 2. Encoding and logical qubit ceiling
    cfg = dict(config or {})
    p_struct = cfg.get("p_struct", DEFAULT_P_STRUCT)
    p_cap = cfg.get("p_cap", DEFAULT_P_CAP)
    encoding = encode_problem(subprob, p_struct=p_struct, p_cap=p_cap)

    if encoding.num_logical_variables > MAX_SUBPROBLEM_QUBITS:
        raise SolverExecutionError(
            f"Subproblem requires {encoding.num_logical_variables} logical qubits, "
            f"exceeding ceiling of {MAX_SUBPROBLEM_QUBITS} qubits"
        )

    # 3. Parameter and shot budget verification
    strategy = cfg.get("quantum_strategy", "parameter_search")
    seed = cfg.get("seed", DEFAULT_SEED)
    max_total_shots = cfg.get("max_total_shots", DEFAULT_MAX_TOTAL_SHOTS)
    enable_repair = cfg.get("enable_classical_repair", False)

    if strategy == "parameter_search":
        gamma_grid = tuple(cfg.get("gamma_grid", DEFAULT_GAMMA_GRID))
        beta_grid = tuple(cfg.get("beta_grid", DEFAULT_BETA_GRID))
        n_configs = len(gamma_grid) * len(beta_grid)
        # Default shots per configuration to sum to max_total_shots (e.g. 1024 // 4 = 256)
        default_shots_per_cfg = max_total_shots // n_configs if n_configs > 0 else 256
        shots = cfg.get("shots", default_shots_per_cfg)
        total_requested_shots = n_configs * shots
    elif strategy == "fixed":
        gamma = cfg.get("gamma", DEFAULT_GAMMA)
        beta = cfg.get("beta", DEFAULT_BETA)
        gamma_grid = (gamma,)
        beta_grid = (beta,)
        n_configs = 1
        shots = cfg.get("shots", max_total_shots)
        total_requested_shots = shots
    else:
        raise SolverExecutionError(f"Unsupported quantum_strategy '{strategy}'. Allowed: ('fixed', 'parameter_search')")

    if total_requested_shots > max_total_shots:
        raise SolverExecutionError(
            f"Total requested QAOA shots ({total_requested_shots} = {n_configs} configs * {shots} shots) "
            f"exceeds maximum allowed ceiling ({max_total_shots})"
        )

    # 4. Measure representative QAOA depth (p=1)
    rep_gamma = gamma_grid[0]
    rep_beta = beta_grid[0]
    rep_circuit = build_qaoa_circuit(encoding, subprob, gamma=rep_gamma, beta=rep_beta)
    circuit_gate_depth = rep_circuit.depth()

    # 5. Invoke quantum search
    q_search_cfg = {
        "quantum_strategy": strategy,
        "gamma_grid": gamma_grid,
        "beta_grid": beta_grid,
        "gamma": rep_gamma,
        "beta": rep_beta,
        "shots": shots,
        "seed": seed,
        "max_parameter_evaluations": n_configs,
        "max_total_shots": max_total_shots,
        "enable_classical_repair": enable_repair,
        "p_struct": p_struct,
        "p_cap": p_cap,
    }

    t0_sim = time.perf_counter()
    q_cand = quantum_candidate(subprob, q_search_cfg)
    total_solve_time = time.perf_counter() - t_start

    cand_meta = q_cand.metadata or {}
    total_shots_executed = cand_meta.get("total_shots", total_requested_shots)
    feasible_sample_rate = cand_meta.get("feasible_sample_rate", 0.0)
    raw_feasible_shots = cand_meta.get("raw_feasible_shots", 0)
    struct_valid_shots = cand_meta.get("structurally_valid_samples", 0)
    best_feasible_obj = cand_meta.get("best_feasible_objective")
    provenance = cand_meta.get("provenance", "UNKNOWN")
    sim_time = cand_meta.get("quantum_simulation_time", 0.0)

    # 6. Evaluate Candidate Quality and Feasibility
    is_feasible_candidate = False
    proposed_assignment: Dict[str, str] = {}
    proposed_objective: float = incumbent_cost
    delta: float = 0.0
    is_improving: bool = False
    solver_status: str = provenance

    if q_cand.solver_reported_objective is not None and q_cand.assignment:
        # Candidate was decoded and reported feasible by quantum_candidate;
        # perform strict independent validation on the subproblem.
        indep_cand = CandidateAssignment(
            assignment=dict(q_cand.assignment),
            solver_reported_objective=q_cand.solver_reported_objective,
            solver_id="independent_qaoa_subproblem_validator",
        )
        val_rep = validate_candidate_solution(subprob, indep_cand)
        if val_rep.is_feasible and val_rep.is_structurally_valid and val_rep.recalculated_objective is not None:
            is_feasible_candidate = True
            proposed_assignment = dict(q_cand.assignment)
            proposed_objective = float(val_rep.recalculated_objective)
            delta = proposed_objective - incumbent_cost
            is_improving = (delta < -1e-9)
            solver_status = "FEASIBLE" if not is_improving else "IMPROVING"
        else:
            # Rejection of invalid proposal
            is_feasible_candidate = False
            proposed_assignment = dict(neighborhood.incumbent_sub_assignment)
            proposed_objective = incumbent_cost
            delta = 0.0
            is_improving = False
            solver_status = f"FEASIBILITY_VALIDATION_FAILED: {val_rep.error_messages}"
    else:
        # No feasible sample found
        is_feasible_candidate = False
        proposed_assignment = dict(neighborhood.incumbent_sub_assignment)
        proposed_objective = incumbent_cost
        delta = 0.0
        is_improving = False
        solver_status = provenance

    solver_id = "subproblem_qaoa_repaired" if enable_repair else "subproblem_qaoa_raw"

    metadata = {
        "solver_id": solver_id,
        "backend_type": DEFAULT_QUANTUM_BACKEND,
        "qaoa_depth_p": DEFAULT_QAOA_DEPTH_P,
        "circuit_depth": circuit_gate_depth,
        "num_tasks": len(neighborhood.selected_tasks),
        "logical_qubits": encoding.num_logical_variables,
        "random_seed": seed,
        "parameter_configurations_evaluated": n_configs,
        "shots_per_configuration": shots,
        "total_shots": total_shots_executed,
        "max_total_shots": max_total_shots,
        "feasible_sample_rate": feasible_sample_rate,
        "raw_feasible_shots": raw_feasible_shots,
        "structurally_valid_shots": struct_valid_shots,
        "best_feasible_objective": best_feasible_obj,
        "provenance": provenance,
        "enable_classical_repair": enable_repair,
        "quantum_simulation_time_seconds": sim_time,
        "total_solve_time_seconds": total_solve_time,
        "selected_bitstring": cand_meta.get("selected_bitstring"),
        "parameter_results": cand_meta.get("parameter_results", []),
        "distinct_states_count": cand_meta.get("distinct_states_count", 0),
    }

    return NeighborhoodSolveResult(
        solver_id=solver_id,
        solver_status=solver_status,
        is_feasible=is_feasible_candidate,
        assignment=proposed_assignment,
        objective=proposed_objective,
        incumbent_sub_objective=incumbent_cost,
        delta_vs_incumbent=delta,
        is_improving=is_improving,
        feasible_states_count=raw_feasible_shots,
        solve_time_seconds=total_solve_time,
        metadata=metadata,
    )
