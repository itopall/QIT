"""Constraint-preserving quantum simulation formulations for QIT 4-task subproblems.

Provides:
- Formulation A: 16-qubit one-hot encoding with per-task XY ring mixer.
- Formulation B: 8-qubit compact binary encoding with transverse X mixer.
- Control C: Matched uniform random one-hot sampling control.
- Circuit synthesis, gate decomposition, and local Aer simulation.
- Exact parameter search and independent feasibility evaluation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import itertools
import math
import random
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

import numpy as np
from qiskit import QuantumCircuit
from qiskit.circuit.library import XXPlusYYGate, PauliEvolutionGate
from qiskit.quantum_info import SparsePauliOp
from qiskit_aer import AerSimulator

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
from qit_solver.validator import (
    CandidateAssignment,
    validate_candidate_solution,
)

FORMULATION_A_NAME = "one_hot_xy_ring"
FORMULATION_B_NAME = "compact_binary_x"
CONTROL_C_NAME = "uniform_random_one_hot"
CONTROL_D_NAME = "existing_one_hot_x_qaoa"


# ============================================================================
# Phase 1: W-State Preparation and XY Ring Mixer (Formulation A)
# ============================================================================

def prepare_w4_state(qc: QuantumCircuit, qubits: Sequence[int]) -> None:
    """Prepare exact W4 state on 4 qubits: 1/2 (|1000> + |0100> + |0010> + |0001>).

    Starting from |0000>:
    - Excitation is initialized on qubit 0 via X.
    - Amplitude is distributed sequentially to qubits 1, 2, 3 using controlled-RY and CX.
    Conserves excitation count: output has Hamming weight strictly 1 with 100% fidelity.
    """
    if len(qubits) != 4:
        raise ValueError(f"W4 preparation requires exactly 4 qubits, got {len(qubits)}")
    q0, q1, q2, q3 = qubits

    # Step 1: Initial excitation on q0 -> |0001>
    qc.x(q0)

    # Step 2: Distribute between q0 (prob 1/4) and q1 (prob 3/4)
    # Target state: 1/2 |0001> + sqrt(3)/2 |0010>
    theta1 = 2.0 * float(np.arccos(1.0 / 2.0))  # 2 * pi / 3
    qc.cry(theta1, q0, q1)
    qc.cx(q1, q0)

    # Step 3: Distribute sqrt(3)/2 between q1 (prob 1/4) and q2 (prob 2/4)
    # Ratio: 1/sqrt(3) on q1, sqrt(2/3) on q2
    theta2 = 2.0 * float(np.arccos(1.0 / np.sqrt(3.0)))
    qc.cry(theta2, q1, q2)
    qc.cx(q2, q1)

    # Step 4: Distribute sqrt(2)/2 equally between q2 (prob 1/4) and q3 (prob 1/4)
    # Ratio: 1/sqrt(2) on q2, 1/sqrt(2) on q3
    theta3 = 2.0 * float(np.arccos(1.0 / np.sqrt(2.0)))  # pi / 2
    qc.cry(theta3, q2, q3)
    qc.cx(q3, q2)


def apply_xy_ring_mixer(qc: QuantumCircuit, qubits: Sequence[int], beta: float) -> None:
    """Apply XY ring mixer evolution e^{-i beta H_M} on 4 qubits.

    H_M = 1/2 sum_{(j, k) in Ring} (X_j X_k + Y_j Y_k)
    Edges: (0, 1), (1, 2), (2, 3), (3, 0).
    Executed in 2 parallel layers:
    - Layer 1: (0, 1) and (2, 3) (mutually disjoint)
    - Layer 2: (1, 2) and (3, 0) (mutually disjoint)
    Using Qiskit XXPlusYYGate(theta=2*beta, beta=0.0).
    """
    if len(qubits) != 4:
        raise ValueError(f"Ring mixer requires exactly 4 qubits, got {len(qubits)}")
    q0, q1, q2, q3 = qubits

    # Layer 1: disjoint edges
    qc.append(XXPlusYYGate(2.0 * beta, 0.0), [q0, q1])
    qc.append(XXPlusYYGate(2.0 * beta, 0.0), [q2, q3])

    # Layer 2: disjoint edges
    qc.append(XXPlusYYGate(2.0 * beta, 0.0), [q1, q2])
    qc.append(XXPlusYYGate(2.0 * beta, 0.0), [q3, q0])


def build_one_hot_xy_circuit(
    problem: ResourceAllocationProblem,
    encoding: QuantumEncoding,
    gamma: float,
    beta: float,
) -> QuantumCircuit:
    """Construct 16-qubit depth-1 QAOA circuit with per-task XY ring mixer.

    Circuit structure:
    1. Initial state: |W4>^{tensor 4} (uniform superposition across all 256 one-hot states).
    2. Cost unitary: e^{-i gamma H_C} where H_C = H_cost + P_cap * H_cap + P_struct * H_struct.
    3. Mixer unitary: e^{-i beta H_M} where H_M is per-task XY ring mixer.
    4. Measurement of all 16 qubits.
    """
    n = encoding.num_logical_variables
    if n != 16:
        raise ValueError(f"Formulation A requires exactly 16 logical qubits, got {n}")

    qc = QuantumCircuit(n, n)

    # 1. State preparation: W4 on each task's 4 qubits
    for t_idx in range(4):
        task_qubits = list(range(4 * t_idx, 4 * t_idx + 4))
        prepare_w4_state(qc, task_qubits)

    # 2. Problem / Cost Hamiltonian evolution
    H_total, _, _, _ = build_hamiltonian(problem, encoding)
    qc.append(PauliEvolutionGate(H_total, time=gamma), range(n))

    # 3. Per-task XY ring mixer
    for t_idx in range(4):
        task_qubits = list(range(4 * t_idx, 4 * t_idx + 4))
        apply_xy_ring_mixer(qc, task_qubits, beta=beta)

    # 4. Measurement
    qc.measure(range(n), range(n))
    return qc


# ============================================================================
# Phase 1: 8-Qubit Compact Binary Encoding (Formulation B)
# ============================================================================

@dataclass(frozen=True)
class CompactBinaryEncoding:
    """Bijective 8-qubit compact binary encoding for a 4-task combinatorial subproblem.

    4 tasks, exactly 4 options per task.
    Each task t is encoded into 2 binary bits (2 logical qubits):
    - bit 0: least significant bit (qubit 2*t)
    - bit 1: most significant bit (qubit 2*t + 1)
    Value v = bit0 + 2 * bit1 in {0, 1, 2, 3} maps bijectively to options[v].
    Total logical qubits: 4 * 2 = 8 qubits.
    Hilbert space dimension: 2^8 = 256 computational basis states.
    Logical assignment space: 4^4 = 256 assignments.
    Structural validity: 100% by construction (bijection).
    """

    problem_id: str
    tasks: Tuple[str, ...]
    options_by_task: Dict[str, Tuple[str, ...]]
    p_cap: float = DEFAULT_P_CAP

    def decode_basis_int(self, int_val: int) -> Dict[str, str]:
        """Decode integer in [0, 255] to full 4-task assignment."""
        assignment: Dict[str, str] = {}
        for t_idx, t in enumerate(self.tasks):
            opts = self.options_by_task[t]
            # 2 bits for this task
            val = (int_val >> (2 * t_idx)) & 3
            assignment[t] = opts[val]
        return assignment

    def decode_bitstring(self, bitstring: str) -> Dict[str, str]:
        """Decode 8-bit computational basis string (|q7 ... q0>) to assignment."""
        if len(bitstring) != 8:
            raise ValueError(f"Expected 8-bit string, got {len(bitstring)}")
        # Qiskit convention: bit at qubit q is reversed(bitstring)[q]
        bits = [int(b) for b in reversed(bitstring)]
        int_val = sum(bits[q] * (1 << q) for q in range(8))
        return self.decode_basis_int(int_val)

    def encode_assignment(self, assignment: Mapping[str, str]) -> int:
        """Encode assignment to unique integer index in [0, 255]."""
        int_val = 0
        for t_idx, t in enumerate(self.tasks):
            opts = self.options_by_task[t]
            chosen_opt = assignment[t]
            opt_idx = opts.index(chosen_opt)
            int_val |= (opt_idx << (2 * t_idx))
        return int_val

    def evaluate_energy(self, int_val: int, problem: ResourceAllocationProblem) -> float:
        """Evaluate classical objective + capacity penalty for basis state int_val."""
        assignment = self.decode_basis_int(int_val)
        cost = sum(problem.get_cost(t, assignment[t]) for t in self.tasks)

        # Capacity penalty matching Formulation A
        cap_val = 0.0
        for r in problem.resources:
            u = sum(1 for opt in assignment.values() if opt == r)
            k = problem.capacities[r] + 1
            if u >= k:
                cap_val += math.comb(u, k)

        return cost + self.p_cap * cap_val


def encode_compact_binary(
    problem: ResourceAllocationProblem,
    p_cap: float = DEFAULT_P_CAP,
) -> CompactBinaryEncoding:
    """Create deterministic 8-qubit compact binary encoding for 4-task problem."""
    if len(problem.tasks) != 4:
        raise ValueError(f"Compact binary encoding strictly requires 4 tasks, got {len(problem.tasks)}")

    tasks = tuple(problem.tasks)
    options_by_task: Dict[str, Tuple[str, ...]] = {}
    for t in tasks:
        opts = tuple(sorted(problem.get_eligible_options(t)))
        if len(opts) != 4:
            raise ValueError(f"Compact binary requires exactly 4 options per task, got {len(opts)} for {t}")
        options_by_task[t] = opts

    return CompactBinaryEncoding(
        problem_id=problem.problem_id,
        tasks=tasks,
        options_by_task=options_by_task,
        p_cap=p_cap,
    )


def fast_walsh_hadamard_transform(a: np.ndarray) -> np.ndarray:
    """In-place Fast Walsh-Hadamard Transform (FWHT) for length 2^n array."""
    h = 1
    res = np.array(a, dtype=float)
    n = len(res)
    while h < n:
        for i in range(0, n, h * 2):
            for j in range(i, i + h):
                x = res[j]
                y = res[j + h]
                res[j] = x + y
                res[j + h] = x - y
        h *= 2
    return res / n


def build_compact_binary_hamiltonian(
    problem: ResourceAllocationProblem,
    encoding: CompactBinaryEncoding,
) -> SparsePauliOp:
    """Construct exact diagonal Problem Hamiltonian for 8-qubit compact binary encoding.

    Computes energy for all 256 basis states, then uses Fast Walsh-Hadamard Transform
    to extract exact Pauli Z expansion coefficients:
    H_C = sum_{S} c_S Z_S.
    """
    energies = np.zeros(256, dtype=float)
    for i in range(256):
        energies[i] = encoding.evaluate_energy(i, problem)

    coeffs = fast_walsh_hadamard_transform(energies)

    paulis: List[Tuple[str, float]] = []
    for idx, c in enumerate(coeffs):
        if abs(c) > 1e-12:
            # Qiskit string: qubit 7 (leftmost) to qubit 0 (rightmost)
            z_str = "".join("Z" if ((idx >> q) & 1) else "I" for q in reversed(range(8)))
            paulis.append((z_str, float(c)))

    return SparsePauliOp.from_list(paulis).simplify()


def build_compact_binary_circuit(
    problem: ResourceAllocationProblem,
    encoding: CompactBinaryEncoding,
    gamma: float,
    beta: float,
) -> QuantumCircuit:
    """Construct 8-qubit depth-1 QAOA circuit with standard transverse X mixer.

    Circuit structure:
    1. Initial state: |+>^{tensor 8} = H^{tensor 8} |0> (uniform superposition across all 256 basis states).
    2. Cost unitary: e^{-i gamma H_C} via PauliEvolutionGate.
    3. Transverse X-mixer: e^{-i beta sum_j X_j} via Rx(2*beta) on all 8 qubits.
    4. Computational basis measurement on all 8 qubits.
    """
    H_C = build_compact_binary_hamiltonian(problem, encoding)

    qc = QuantumCircuit(8, 8)
    qc.h(range(8))
    qc.append(PauliEvolutionGate(H_C, time=gamma), range(8))
    qc.rx(2.0 * beta, range(8))
    qc.measure(range(8), range(8))
    return qc


# ============================================================================
# Matched Sampling and Simulation Adapters
# ============================================================================

@dataclass
class SubproblemSimulationResult:
    """Structured sampling and evaluation outcome for a subproblem trial."""

    formulation_id: str
    problem_id: str
    total_shots: int
    parameter_configurations: List[Dict[str, Any]]
    distinct_states_sampled: int
    structurally_valid_shots: int
    feasible_shots: int
    structural_validity_rate: float
    feasibility_rate: float
    improving_shots: int
    improving_shot_rate: float
    best_feasible_objective: Optional[float]
    best_assignment: Optional[Dict[str, str]]
    optimality_gap: Optional[float]
    found_exact_optimum: bool
    is_improving_move: bool
    circuit_depth: int
    cx_gate_count: int
    total_circuit_gate_count: int
    simulation_time_ms: float
    total_runtime_ms: float
    metadata: Dict[str, Any] = field(default_factory=dict)


def run_formulation_a_simulation(
    problem: ResourceAllocationProblem,
    incumbent_sub_cost: float,
    certified_sub_optimum: float,
    gamma_grid: Sequence[float] = (0.2, 0.7),
    beta_grid: Sequence[float] = (0.4, 0.8),
    total_shot_budget: int = 1024,
    seed: int = 20261005,
    p_cap: float = DEFAULT_P_CAP,
) -> SubproblemSimulationResult:
    """Execute Formulation A: 16-qubit one-hot encoding with per-task XY ring mixer."""
    t0_total = time.perf_counter()
    encoding = encode_problem(problem, p_cap=p_cap)

    pairs = [(float(g), float(b)) for g in gamma_grid for b in beta_grid]
    n_configs = len(pairs)
    shots_per_cfg = total_shot_budget // n_configs

    sim = AerSimulator()
    pooled_counts: Dict[str, int] = {}
    config_records: List[Dict[str, Any]] = []

    total_sim_time = 0.0
    measured_circuit_depth = 0
    measured_cx_count = 0
    measured_total_gates = 0

    best_candidate_tuple = None  # (obj, -count, assign)

    for cfg_idx, (gamma, beta) in enumerate(pairs):
        qc = build_one_hot_xy_circuit(problem, encoding, gamma=gamma, beta=beta)
        qc_dec = qc.decompose()

        if cfg_idx == 0:
            measured_circuit_depth = qc_dec.depth()
            ops = qc_dec.count_ops()
            measured_cx_count = ops.get("cx", 0)
            measured_total_gates = sum(ops.values())

        t0_sim = time.perf_counter()
        job = sim.run(qc_dec, shots=shots_per_cfg, seed_simulator=seed + cfg_idx * 100)
        res = job.result()
        sim_time = time.perf_counter() - t0_sim
        total_sim_time += sim_time

        counts = res.get_counts()
        cfg_feas_shots = 0
        cfg_valid_shots = 0

        for b, count in counts.items():
            pooled_counts[b] = pooled_counts.get(b, 0) + count
            decoded = decode_quantum_sample(b, problem, encoding)
            if decoded is not None:
                cfg_valid_shots += count
                cand = CandidateAssignment(assignment=decoded, solver_id="one_hot_xy_ring")
                val = validate_candidate_solution(problem, cand)
                if val.is_feasible and val.recalculated_objective is not None:
                    cfg_feas_shots += count
                    obj = val.recalculated_objective
                    item = (obj, -count, cfg_idx, b, decoded)
                    if best_candidate_tuple is None or item < best_candidate_tuple:
                        best_candidate_tuple = item

        config_records.append({
            "gamma": gamma,
            "beta": beta,
            "shots": shots_per_cfg,
            "feasible_shots": cfg_feas_shots,
            "valid_shots": cfg_valid_shots,
            "sim_time_ms": sim_time * 1000.0,
        })

    total_shots_actual = sum(pooled_counts.values())
    total_valid_shots = 0
    total_feasible_shots = 0
    total_improving_shots = 0

    for b, count in pooled_counts.items():
        decoded = decode_quantum_sample(b, problem, encoding)
        if decoded is not None:
            total_valid_shots += count
            cand = CandidateAssignment(assignment=decoded, solver_id="one_hot_xy_ring")
            val = validate_candidate_solution(problem, cand)
            if val.is_feasible and val.recalculated_objective is not None:
                total_feasible_shots += count
                if val.recalculated_objective < incumbent_sub_cost - 1e-9:
                    total_improving_shots += count

    best_obj = best_candidate_tuple[0] if best_candidate_tuple is not None else None
    best_assign = best_candidate_tuple[4] if best_candidate_tuple is not None else None
    gap = (best_obj - certified_sub_optimum) if best_obj is not None else None
    found_opt = (abs(best_obj - certified_sub_optimum) < 1e-9) if best_obj is not None else False
    is_imp = (best_obj < incumbent_sub_cost - 1e-9) if best_obj is not None else False

    total_runtime = time.perf_counter() - t0_total

    return SubproblemSimulationResult(
        formulation_id=FORMULATION_A_NAME,
        problem_id=problem.problem_id,
        total_shots=total_shots_actual,
        parameter_configurations=config_records,
        distinct_states_sampled=len(pooled_counts),
        structurally_valid_shots=total_valid_shots,
        feasible_shots=total_feasible_shots,
        structural_validity_rate=total_valid_shots / total_shots_actual if total_shots_actual > 0 else 0.0,
        feasibility_rate=total_feasible_shots / total_shots_actual if total_shots_actual > 0 else 0.0,
        improving_shots=total_improving_shots,
        improving_shot_rate=total_improving_shots / total_shots_actual if total_shots_actual > 0 else 0.0,
        best_feasible_objective=best_obj,
        best_assignment=best_assign,
        optimality_gap=gap,
        found_exact_optimum=found_opt,
        is_improving_move=is_imp,
        circuit_depth=measured_circuit_depth,
        cx_gate_count=measured_cx_count,
        total_circuit_gate_count=measured_total_gates,
        simulation_time_ms=total_sim_time * 1000.0,
        total_runtime_ms=total_runtime * 1000.0,
        metadata={
            "logical_qubits": 16,
            "mixer_type": "per_task_xy_ring",
            "initial_state": "W4_product",
            "p_cap": p_cap,
            "seed": seed,
        },
    )


def run_formulation_b_simulation(
    problem: ResourceAllocationProblem,
    incumbent_sub_cost: float,
    certified_sub_optimum: float,
    gamma_grid: Sequence[float] = (0.2, 0.7),
    beta_grid: Sequence[float] = (0.4, 0.8),
    total_shot_budget: int = 1024,
    seed: int = 20261005,
    p_cap: float = DEFAULT_P_CAP,
) -> SubproblemSimulationResult:
    """Execute Formulation B: 8-qubit compact binary encoding with transverse X mixer."""
    t0_total = time.perf_counter()
    encoding = encode_compact_binary(problem, p_cap=p_cap)

    pairs = [(float(g), float(b)) for g in gamma_grid for b in beta_grid]
    n_configs = len(pairs)
    shots_per_cfg = total_shot_budget // n_configs

    sim = AerSimulator()
    pooled_counts: Dict[str, int] = {}
    config_records: List[Dict[str, Any]] = []

    total_sim_time = 0.0
    measured_circuit_depth = 0
    measured_cx_count = 0
    measured_total_gates = 0

    best_candidate_tuple = None

    for cfg_idx, (gamma, beta) in enumerate(pairs):
        qc = build_compact_binary_circuit(problem, encoding, gamma=gamma, beta=beta)
        qc_dec = qc.decompose()

        if cfg_idx == 0:
            measured_circuit_depth = qc_dec.depth()
            ops = qc_dec.count_ops()
            measured_cx_count = ops.get("cx", 0)
            measured_total_gates = sum(ops.values())

        t0_sim = time.perf_counter()
        job = sim.run(qc_dec, shots=shots_per_cfg, seed_simulator=seed + cfg_idx * 100)
        res = job.result()
        sim_time = time.perf_counter() - t0_sim
        total_sim_time += sim_time

        counts = res.get_counts()
        cfg_feas_shots = 0
        cfg_valid_shots = shots_per_cfg  # 100% valid by bijection

        for b, count in counts.items():
            pooled_counts[b] = pooled_counts.get(b, 0) + count
            decoded = encoding.decode_bitstring(b)
            cand = CandidateAssignment(assignment=decoded, solver_id="compact_binary_x")
            val = validate_candidate_solution(problem, cand)
            if val.is_feasible and val.recalculated_objective is not None:
                cfg_feas_shots += count
                obj = val.recalculated_objective
                item = (obj, -count, cfg_idx, b, decoded)
                if best_candidate_tuple is None or item < best_candidate_tuple:
                    best_candidate_tuple = item

        config_records.append({
            "gamma": gamma,
            "beta": beta,
            "shots": shots_per_cfg,
            "feasible_shots": cfg_feas_shots,
            "valid_shots": cfg_valid_shots,
            "sim_time_ms": sim_time * 1000.0,
        })

    total_shots_actual = sum(pooled_counts.values())
    total_valid_shots = total_shots_actual  # 100% by construction
    total_feasible_shots = 0
    total_improving_shots = 0

    for b, count in pooled_counts.items():
        decoded = encoding.decode_bitstring(b)
        cand = CandidateAssignment(assignment=decoded, solver_id="compact_binary_x")
        val = validate_candidate_solution(problem, cand)
        if val.is_feasible and val.recalculated_objective is not None:
            total_feasible_shots += count
            if val.recalculated_objective < incumbent_sub_cost - 1e-9:
                total_improving_shots += count

    best_obj = best_candidate_tuple[0] if best_candidate_tuple is not None else None
    best_assign = best_candidate_tuple[4] if best_candidate_tuple is not None else None
    gap = (best_obj - certified_sub_optimum) if best_obj is not None else None
    found_opt = (abs(best_obj - certified_sub_optimum) < 1e-9) if best_obj is not None else False
    is_imp = (best_obj < incumbent_sub_cost - 1e-9) if best_obj is not None else False

    total_runtime = time.perf_counter() - t0_total

    return SubproblemSimulationResult(
        formulation_id=FORMULATION_B_NAME,
        problem_id=problem.problem_id,
        total_shots=total_shots_actual,
        parameter_configurations=config_records,
        distinct_states_sampled=len(pooled_counts),
        structurally_valid_shots=total_valid_shots,
        feasible_shots=total_feasible_shots,
        structural_validity_rate=1.0,
        feasibility_rate=total_feasible_shots / total_shots_actual if total_shots_actual > 0 else 0.0,
        improving_shots=total_improving_shots,
        improving_shot_rate=total_improving_shots / total_shots_actual if total_shots_actual > 0 else 0.0,
        best_feasible_objective=best_obj,
        best_assignment=best_assign,
        optimality_gap=gap,
        found_exact_optimum=found_opt,
        is_improving_move=is_imp,
        circuit_depth=measured_circuit_depth,
        cx_gate_count=measured_cx_count,
        total_circuit_gate_count=measured_total_gates,
        simulation_time_ms=total_sim_time * 1000.0,
        total_runtime_ms=total_runtime * 1000.0,
        metadata={
            "logical_qubits": 8,
            "mixer_type": "transverse_x",
            "initial_state": "H_superposition",
            "p_cap": p_cap,
            "seed": seed,
        },
    )


def run_control_c_simulation(
    problem: ResourceAllocationProblem,
    incumbent_sub_cost: float,
    certified_sub_optimum: float,
    total_shots: int = 1024,
    seed: int = 20261005,
) -> SubproblemSimulationResult:
    """Execute Control C: Matched uniform random one-hot sampling control."""
    t0_total = time.perf_counter()
    rng = random.Random(seed)

    tasks = list(problem.tasks)
    options_by_task = {t: sorted(problem.get_eligible_options(t)) for t in tasks}

    sample_counts: Dict[Tuple[str, ...], int] = {}
    best_candidate_tuple = None  # (obj, -count, assign)

    t0_sim = time.perf_counter()
    for _ in range(total_shots):
        combo = tuple(rng.choice(options_by_task[t]) for t in tasks)
        sample_counts[combo] = sample_counts.get(combo, 0) + 1

    sim_time = time.perf_counter() - t0_sim

    total_valid_shots = total_shots  # Drawn directly from one-hot options
    total_feasible_shots = 0
    total_improving_shots = 0

    for combo, count in sample_counts.items():
        assign = {tasks[i]: combo[i] for i in range(len(tasks))}
        cand = CandidateAssignment(assignment=assign, solver_id="uniform_random_one_hot")
        val = validate_candidate_solution(problem, cand)
        if val.is_feasible and val.recalculated_objective is not None:
            total_feasible_shots += count
            obj = val.recalculated_objective
            if obj < incumbent_sub_cost - 1e-9:
                total_improving_shots += count
            item = (obj, -count, combo, assign)
            if best_candidate_tuple is None or item < best_candidate_tuple:
                best_candidate_tuple = item

    best_obj = best_candidate_tuple[0] if best_candidate_tuple is not None else None
    best_assign = best_candidate_tuple[3] if best_candidate_tuple is not None else None
    gap = (best_obj - certified_sub_optimum) if best_obj is not None else None
    found_opt = (abs(best_obj - certified_sub_optimum) < 1e-9) if best_obj is not None else False
    is_imp = (best_obj < incumbent_sub_cost - 1e-9) if best_obj is not None else False

    total_runtime = time.perf_counter() - t0_total

    return SubproblemSimulationResult(
        formulation_id=CONTROL_C_NAME,
        problem_id=problem.problem_id,
        total_shots=total_shots,
        parameter_configurations=[{"strategy": "uniform_random", "shots": total_shots, "seed": seed}],
        distinct_states_sampled=len(sample_counts),
        structurally_valid_shots=total_valid_shots,
        feasible_shots=total_feasible_shots,
        structural_validity_rate=1.0,
        feasibility_rate=total_feasible_shots / total_shots if total_shots > 0 else 0.0,
        improving_shots=total_improving_shots,
        improving_shot_rate=total_improving_shots / total_shots if total_shots > 0 else 0.0,
        best_feasible_objective=best_obj,
        best_assignment=best_assign,
        optimality_gap=gap,
        found_exact_optimum=found_opt,
        is_improving_move=is_imp,
        circuit_depth=0,
        cx_gate_count=0,
        total_circuit_gate_count=0,
        simulation_time_ms=sim_time * 1000.0,
        total_runtime_ms=total_runtime * 1000.0,
        metadata={
            "sample_space": "one_hot_cartesian_product",
            "seed": seed,
        },
    )
