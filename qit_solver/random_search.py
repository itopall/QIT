"""Uniform random sampling control solver for Constrained Resource Allocation.

Samples computational basis bitstrings uniformly from {0, 1}^n using independent
Bernoulli(0.5) per logical variable under an explicit PRNG seed.
Shares the exact same problem binary encoding, independent validator, and
minimum-Hamming-distance repair operator as the QAOA quantum solver pipeline.
"""

from __future__ import annotations

import random
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from qit_solver.constants import (
    DEFAULT_QUANTUM_MAX_QUBITS,
    RANDOM_RAW_SOLVER_ID,
    RANDOM_REPAIRED_SOLVER_ID,
)
from qit_solver.exceptions import SolverExecutionError
from qit_solver.model import ResourceAllocationProblem
from qit_solver.quantum_decoding import decode_quantum_sample
from qit_solver.quantum_encoding import QuantumEncoding, encode_problem
from qit_solver.quantum_execution import (
    DEFAULT_SEED,
    DEFAULT_SHOTS,
)
from qit_solver.quantum_repair import (
    DEFAULT_MAX_REPAIR_NODES,
    PROVENANCE_CLASSICAL_REPAIRED,
    repair_quantum_sample,
)
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

PROVENANCE_RAW_RANDOM_FEASIBLE = "RAW_RANDOM_FEASIBLE"
PROVENANCE_RANDOM_REPAIRED = "RANDOM_REPAIRED"
PROVENANCE_RANDOM_REPAIR_FAILED = "RANDOM_REPAIR_FAILED"
PROVENANCE_NO_FEASIBLE_SAMPLE = "NO_FEASIBLE_SAMPLE"

DEFAULT_MAX_TOTAL_SHOTS = 16384


def generate_bernoulli_bitstring(n: int, rng: random.Random) -> str:
    """Generate an n-bit string where each bit is drawn from independent Bernoulli(0.5).

    Qiskit/QIT convention is |q_{n-1} ... q_0>, so reversed(bitstring)[q] gives the state of qubit q.
    """
    bits = [rng.randint(0, 1) for _ in range(n)]
    return "".join(str(b) for b in reversed(bits))


def random_candidate(
    problem: ResourceAllocationProblem,
    config: Optional[Dict[str, Any]] = None,
    solver_id: str = RANDOM_RAW_SOLVER_ID,
) -> CandidateAssignment:
    """Execute reproducible uniform random sampling control over the binary encoding space.

    Fairness guarantees:
    - Identical binary encoding: Uses encode_problem(problem).
    - Identical sample count: Configurable shots (default 1024), identical budget guard.
    - Identical independent validation: Every candidate is validated via validate_candidate_solution().
    - Identical repair operator: Uses repair_quantum_sample() with minimum-distance objective.
    - Identical candidate selection policy: Best raw candidate evaluated against best repaired candidate.
    """
    overall_start = time.perf_counter()
    cfg = config or {}

    shots = cfg.get("shots", DEFAULT_SHOTS)
    seed = cfg.get("seed", DEFAULT_SEED)
    max_shots = cfg.get("max_total_shots", DEFAULT_MAX_TOTAL_SHOTS)
    max_repair_nodes = cfg.get("max_repair_nodes", DEFAULT_MAX_REPAIR_NODES)

    default_repair = True if solver_id == RANDOM_REPAIRED_SOLVER_ID else False
    enable_classical_repair = cfg.get("enable_classical_repair", default_repair)

    if not isinstance(enable_classical_repair, bool):
        raise SolverExecutionError("enable_classical_repair must be a boolean")
    if not isinstance(shots, int) or isinstance(shots, bool) or shots <= 0:
        raise SolverExecutionError("shots must be a positive integer")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise SolverExecutionError("seed must be an integer")
    if not isinstance(max_shots, int) or isinstance(max_shots, bool) or max_shots <= 0:
        raise SolverExecutionError("max_total_shots must be positive")
    if shots > max_shots:
        raise SolverExecutionError("total shot budget exceeded")

    encoding = encode_problem(problem)
    if encoding.num_logical_variables > DEFAULT_QUANTUM_MAX_QUBITS:
        raise SolverExecutionError(
            f"Problem requires {encoding.num_logical_variables} logical variables, exceeding "
            f"capability limit of {DEFAULT_QUANTUM_MAX_QUBITS} variables."
        )

    # 1. Independent Bernoulli(0.5) sampling
    rng = random.Random(seed)
    n = encoding.num_logical_variables

    sampling_start = time.perf_counter()
    counts: Dict[str, int] = {}
    for _ in range(shots):
        b = generate_bernoulli_bitstring(n, rng)
        counts[b] = counts.get(b, 0) + 1
    sampling_time = time.perf_counter() - sampling_start

    # 2. Decoding, Validation, and Optional Classical Repair
    best = None
    best_repaired = None
    structural = 0
    feasible = 0
    total_repaired_candidates = 0
    total_repair_failed = 0
    total_repair_time = 0.0

    distinct_states: Set[str] = set()
    feasible_assignments: Set[Tuple[str, ...]] = set()
    repaired_assignments: Set[Tuple[str, ...]] = set()

    for bitstring in sorted(counts.keys()):
        count = counts[bitstring]
        distinct_states.add(bitstring)

        decoded = decode_quantum_sample(bitstring, problem, encoding)
        is_raw_feasible = False
        if decoded is not None:
            structural += count
            cand = CandidateAssignment(assignment=decoded, solver_id=solver_id)
            report = validate_candidate_solution(problem, cand)
            if report.is_structurally_valid and report.is_feasible and report.recalculated_objective is not None:
                is_raw_feasible = True
                feasible += count
                feasible_assignments.add(tuple(decoded[t] for t in problem.tasks))
                key = (report.recalculated_objective, -count, bitstring)
                item = (key, bitstring, count, decoded, report)
                if best is None or key < best[0]:
                    best = item

        if not is_raw_feasible and enable_classical_repair:
            rep_res = repair_quantum_sample(
                bitstring,
                problem,
                encoding,
                max_search_nodes=max_repair_nodes,
            )
            total_repair_time += rep_res.execution_time
            if rep_res.status == PROVENANCE_CLASSICAL_REPAIRED and rep_res.repaired_assignment is not None:
                rep_cand = CandidateAssignment(
                    assignment=rep_res.repaired_assignment,
                    solver_reported_objective=rep_res.recalculated_objective,
                    solver_id=solver_id,
                )
                rep_rep = validate_candidate_solution(problem, rep_cand)
                if (
                    rep_rep.is_structurally_valid
                    and rep_rep.is_feasible
                    and rep_rep.total_capacity_violations == 0
                    and rep_rep.is_objective_consistent is not False
                    and rep_rep.recalculated_objective is not None
                ):
                    total_repaired_candidates += count
                    repaired_assignments.add(tuple(rep_res.repaired_assignment[t] for t in problem.tasks))
                    rep_key = (rep_rep.recalculated_objective, rep_res.repair_distance, -count, bitstring)
                    rep_item = (rep_key, bitstring, count, rep_res.repaired_assignment, rep_rep, rep_res)
                    if best_repaired is None or rep_key < best_repaired[0]:
                        best_repaired = rep_item
                else:
                    total_repair_failed += count
            else:
                total_repair_failed += count

    # 3. Metrics calculation
    raw_feasible_shots = feasible
    raw_feasible_rate = feasible / shots if shots else 0.0
    invalid_shots = shots - feasible
    repaired_candidate_count = total_repaired_candidates
    repaired_success_rate = (
        (total_repaired_candidates / invalid_shots) if (invalid_shots > 0 and enable_classical_repair) else 0.0
    )
    best_raw_objective = best[4].recalculated_objective if best else None
    best_repaired_objective = best_repaired[4].recalculated_objective if best_repaired else None

    # 4. Candidate selection policy (identical to QAOA selection policy)
    selected_winner = None
    if not enable_classical_repair:
        if best:
            selected_winner = ("raw", best)
    else:
        if best is not None and best_repaired is not None:
            if best_repaired[4].recalculated_objective < best[4].recalculated_objective:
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
        selected_sample_count = chosen[2]
        selected_assignment = chosen[3]
        selected_objective = chosen[4].recalculated_objective
        validation_status = chosen[4].validation_status
        is_structurally_valid = True
        solver_status = "SUCCESS"
        provenance = PROVENANCE_RAW_RANDOM_FEASIBLE
        repair_distance = 0
        repair_outcome = "NOT_REPAIRED" if not enable_classical_repair else PROVENANCE_RAW_RANDOM_FEASIBLE
        repaired_bitstring = None
    elif selected_winner is not None and selected_winner[0] == "repaired":
        chosen = selected_winner[1]
        rep_res = chosen[5]
        selected_bitstring = rep_res.original_bitstring
        selected_sample_count = chosen[2]
        selected_assignment = chosen[3]
        selected_objective = chosen[4].recalculated_objective
        validation_status = chosen[4].validation_status
        is_structurally_valid = True
        solver_status = "SUCCESS"
        provenance = PROVENANCE_RANDOM_REPAIRED
        repair_distance = rep_res.repair_distance
        repair_outcome = PROVENANCE_RANDOM_REPAIRED
        repaired_bitstring = rep_res.repaired_bitstring
    else:
        selected_bitstring = None
        selected_sample_count = 0
        selected_assignment = {}
        selected_objective = None
        validation_status = "NO_FEASIBLE_SAMPLE"
        is_structurally_valid = False
        solver_status = "NO_FEASIBLE_SAMPLE"
        provenance = PROVENANCE_RANDOM_REPAIR_FAILED if enable_classical_repair else PROVENANCE_NO_FEASIBLE_SAMPLE
        repair_distance = None
        repair_outcome = PROVENANCE_RANDOM_REPAIR_FAILED if enable_classical_repair else "NONE"
        repaired_bitstring = None

    metadata = {
        "strategy": "uniform_random_sampling",
        "solver_id": solver_id,
        "backend_type": "Bernoulli(0.5) Uniform Random Sampler",
        "seed": seed,
        "shots": shots,
        "total_shots": shots,
        "distinct_states": len(distinct_states),
        "num_tasks": encoding.num_tasks,
        "num_resources": encoding.num_resources,
        "num_logical_variables": encoding.num_logical_variables,
        "encoding_version": encoding.encoding_version,
        "structurally_valid_samples": structural,
        "independently_feasible_candidates": feasible,
        "feasible_sample_rate": raw_feasible_rate,
        "raw_feasible_shots": raw_feasible_shots,
        "raw_feasible_rate": raw_feasible_rate,
        "unique_feasible_assignments": len(feasible_assignments),
        "best_raw_objective": best_raw_objective,
        "selected_bitstring": selected_bitstring,
        "selected_sample_count": selected_sample_count,
        "selected_probability": selected_sample_count / shots if shots else 0.0,
        "independently_recalculated_objective": selected_objective,
        "validation_status": validation_status,
        "is_structurally_valid": is_structurally_valid,
        "termination_reason": "completed" if selected_winner else "no_feasible_sample",
        "sample_counts": counts,

        # Repair metrics and provenance
        "enable_classical_repair": enable_classical_repair,
        "provenance": provenance,
        "original_bitstring": selected_bitstring,
        "repair_distance": repair_distance,
        "repair_outcome": repair_outcome,
        "repaired_bitstring": repaired_bitstring,
        "repaired_candidate_count": repaired_candidate_count,
        "repaired_success_rate": repaired_success_rate,
        "unique_repaired_assignments": len(repaired_assignments),
        "best_repaired_objective": best_repaired_objective,

        # Timing telemetry
        "sampling_time_seconds": sampling_time,
        "classical_repair_execution_time": total_repair_time,
        "total_execution_time": time.perf_counter() - overall_start,
    }

    return CandidateAssignment(
        assignment=dict(selected_assignment),
        solver_reported_objective=selected_objective,
        solver_id=solver_id,
        solver_status=solver_status,
        metadata=metadata,
    )
