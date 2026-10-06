"""Circuit generation and QAOA Hamiltonian builder for general N-task Resource Allocation.

Supports:
- One-Hot encoding: 4 qubits per task block, total 4*N logical qubits.
- Initial state preparation: deterministic |W_4> ladder state on each 4-qubit block.
- Block-wise XY ring mixer on each 4-qubit block.
- Problem Hamiltonian H_P:
  - Linear cost terms sum c(t, o) N_{t, o}
  - Capacity terms:
    - For capacity C(r)=1: sum_{t1 < t2} N_{t1, r} N_{t2, r}
    - For capacity C(r)=2: sum_{t1 < t2 < t3} N_{t1, r} N_{t2, r} N_{t3, r}
    - In general: combinations of size C(r)+1
  - Structural penalty terms: default 0.0 under feasible subspace mixer
"""

from __future__ import annotations

import itertools
import math
from typing import Dict, List, Optional, Tuple

import numpy as np
from qiskit import QuantumCircuit
from qiskit.circuit.library import PauliEvolutionGate, XXPlusYYGate
from qiskit.quantum_info import SparsePauliOp

from exact_reference import OPTIONS, RESOURCES


def build_w4_ladder_circuit(task_qubits: List[int]) -> QuantumCircuit:
    """Build deterministic 4-qubit |W_4> state preparation circuit."""
    if len(task_qubits) != 4:
        raise ValueError("task_qubits must contain exactly 4 qubit indices")

    qc = QuantumCircuit(max(task_qubits) + 1)
    q0, q1, q2, q3 = task_qubits

    qc.x(q0)

    # Step 1: Split q0 between q0 and q1 with prob 1/4 and 3/4
    theta0 = 2.0 * float(np.arccos(np.sqrt(1.0 / 4.0)))  # 2*pi/3
    qc.cry(theta0, q0, q1)
    qc.cx(q1, q0)

    # Step 2: Split q1 between q1 and q2 with prob 1/3 and 2/3
    theta1 = 2.0 * float(np.arccos(np.sqrt(1.0 / 3.0)))
    qc.cry(theta1, q1, q2)
    qc.cx(q2, q1)

    # Step 3: Split q2 equally between q2 and q3
    theta2 = float(np.pi / 2.0)
    qc.cry(theta2, q2, q3)
    qc.cx(q3, q2)

    return qc


def build_block_ring_mixer(beta: float, task_qubits: List[int]) -> QuantumCircuit:
    """Construct XY ring mixer for a 4-qubit task block."""
    if len(task_qubits) != 4:
        raise ValueError("task_qubits must contain exactly 4 qubit indices")

    qc = QuantumCircuit(max(task_qubits) + 1)
    q0, q1, q2, q3 = task_qubits

    # Matching 1: disjoint edges (q0, q1) and (q2, q3)
    qc.append(XXPlusYYGate(2.0 * beta, 0.0), [q0, q1])
    qc.append(XXPlusYYGate(2.0 * beta, 0.0), [q2, q3])

    # Matching 2: disjoint edges (q1, q2) and (q3, q0)
    qc.append(XXPlusYYGate(2.0 * beta, 0.0), [q1, q2])
    qc.append(XXPlusYYGate(2.0 * beta, 0.0), [q3, q0])

    return qc


def num_op(q: int, num_qubits: int) -> SparsePauliOp:
    """Construct number operator N_q = (I - Z_q) / 2 on num_qubits."""
    def pauli_str(mapping: Dict[int, str]) -> str:
        chars = ["I"] * num_qubits
        for qubit, p in mapping.items():
            chars[num_qubits - 1 - qubit] = p
        return "".join(chars)

    return SparsePauliOp.from_list([
        (pauli_str({}), 0.5),
        (pauli_str({q: "Z"}), -0.5),
    ])


def build_dev_hamiltonian(
    num_tasks: int,
    costs: Dict[int, Dict[str, int]],
    capacities: Dict[str, int],
    p_cap: float = 10.0,
    p_struct: float = 0.0,
) -> Tuple[SparsePauliOp, SparsePauliOp, SparsePauliOp]:
    """Construct problem Hamiltonian for general N and capacities.

    Returns:
        (H_total, H_cost, H_cap)
    """
    num_qubits = 4 * num_tasks

    def identity_op() -> SparsePauliOp:
        chars = ["I"] * num_qubits
        return SparsePauliOp.from_list([("".join(chars), 0.0)])

    # 1. Cost Hamiltonian
    H_cost = identity_op()
    for t in range(num_tasks):
        for o_idx, opt_name in enumerate(OPTIONS):
            q = 4 * t + o_idx
            c = costs[t][opt_name]
            H_cost += c * num_op(q, num_qubits)
    H_cost = H_cost.simplify()

    # 2. Capacity Penalty Hamiltonian
    # For each real resource r, capacity C(r):
    # Penalize assignments where more than C(r) tasks choose r.
    # Polynomial term: sum of all combinations of size (C(r) + 1)
    H_cap = identity_op()
    for r_idx, r_name in enumerate(RESOURCES):
        cap = capacities[r_name]
        k_tuple_size = cap + 1
        if k_tuple_size <= num_tasks:
            for task_combo in itertools.combinations(range(num_tasks), k_tuple_size):
                term = SparsePauliOp.from_list([("".join(["I"] * num_qubits), 1.0)])
                for t in task_combo:
                    q = 4 * t + r_idx
                    term = term.compose(num_op(q, num_qubits)).simplify()
                H_cap += term
    H_cap = H_cap.simplify()

    # 3. Structural penalty (optional, 0.0 by default)
    H_struct = identity_op()
    if p_struct > 0.0:
        for t in range(num_tasks):
            s_N = identity_op()
            for o_idx in range(4):
                s_N += num_op(4 * t + o_idx, num_qubits)
            s_N_sq = s_N.compose(s_N).simplify()
            ident = SparsePauliOp.from_list([("".join(["I"] * num_qubits), 1.0)])
            H_struct += (s_N_sq - 2.0 * s_N + ident).simplify()
        H_struct = H_struct.simplify()

    H_total = (H_cost + p_cap * H_cap + p_struct * H_struct).simplify()
    return H_total, H_cost, H_cap


def build_dev_qaoa_circuit(
    num_tasks: int,
    costs: Dict[int, Dict[str, int]],
    capacities: Dict[str, int],
    gamma: float,
    beta: float,
    p_cap: float = 10.0,
    p_struct: float = 0.0,
    include_measurement: bool = True,
) -> QuantumCircuit:
    """Build complete p=1 QAOA circuit with W_4 ladder prep and block XY mixer."""
    num_qubits = 4 * num_tasks
    qc = QuantumCircuit(num_qubits, num_qubits if include_measurement else 0)

    # 1. State preparation: |W_4>^N
    for t in range(num_tasks):
        block_qubits = list(range(4 * t, 4 * t + 4))
        w4_circ = build_w4_ladder_circuit(block_qubits)
        qc.compose(w4_circ, qubits=range(max(block_qubits) + 1), inplace=True)

    # 2. Cost unitary evolution
    H_total, _, _ = build_dev_hamiltonian(
        num_tasks=num_tasks,
        costs=costs,
        capacities=capacities,
        p_cap=p_cap,
        p_struct=p_struct,
    )
    qc.append(PauliEvolutionGate(H_total, time=gamma), range(num_qubits))

    # 3. Feasible-subspace XY ring mixer on each block
    for t in range(num_tasks):
        block_qubits = list(range(4 * t, 4 * t + 4))
        mixer_circ = build_block_ring_mixer(beta=beta, task_qubits=block_qubits)
        qc.compose(mixer_circ, qubits=range(max(block_qubits) + 1), inplace=True)

    # 4. Measurement
    if include_measurement:
        qc.measure(range(num_qubits), range(num_qubits))

    return qc
