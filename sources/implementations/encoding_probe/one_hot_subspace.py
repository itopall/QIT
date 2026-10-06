"""Feasible-subspace-preserving encoding and ring mixer for One-Hot Resource Allocation.

Guarantees:
- Initial state |W_4>^3 prepared strictly inside valid one-hot subspace (Hamming weight = 1 per block)
- XY / ring mixer strictly commutes with block number operators N^(t) = sum_{o=0}^3 N_{4t+o}
- Mathematical and numerical proof that structural leakage is identically zero
"""

from __future__ import annotations

import itertools
import math
from typing import Dict, List, Optional, Tuple

import numpy as np
from qiskit import QuantumCircuit
from qiskit.circuit.library import PauliEvolutionGate, XXPlusYYGate
from qiskit.quantum_info import Operator, SparsePauliOp, Statevector

from fixture import (
    CAPACITIES,
    COST_MATRIX,
    OPTIONS,
    P_CAP,
    P_STRUCT,
    RESOURCES,
    evaluate_assignment,
)
from one_hot import (
    build_one_hot_hamiltonian,
    decode_one_hot_bitstring,
)


def build_w4_ladder_circuit(task_qubits: Optional[List[int]] = None) -> QuantumCircuit:
    """Build deterministic 4-qubit Dicke/W state preparation circuit.

    Target state:
        |W_4> = 1/2 (|0001> + |0010> + |0100> + |1000>)

    Gate sequence:
    1. X on q0 -> |0001>
    2. CRY(2*arccos(1/2), q0, q1) and CX(q1, q0)
    3. CRY(2*arccos(1/sqrt(3)), q1, q2) and CX(q2, q1)
    4. CRY(pi/2, q2, q3) and CX(q3, q2)

    All basis states at every step remain in the single-excitation subspace
    (after each CX resolution). Final state has exactly 0.5 amplitude on all
    4 one-hot states and 0 amplitude on all other 12 states.
    """
    if task_qubits is None:
        task_qubits = [0, 1, 2, 3]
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


def build_block_ring_mixer(
    beta: float,
    task_qubits: Optional[List[int]] = None,
) -> QuantumCircuit:
    """Construct XY ring mixer for a 4-qubit task block.

    Mixer Hamiltonian:
        H_M = 1/2 [ (X0 X1 + Y0 Y1) + (X1 X2 + Y1 Y2) + (X2 X3 + Y2 Y3) + (X3 X0 + Y3 Y0) ]

    Decomposition into 2 edge-disjoint matchings (commuting layers):
    Layer 1 (even matching):
        e^{-i beta (h_{0,1} + h_{2,3})} = XXPlusYY(2*beta, 0)[q0, q1] * XXPlusYY(2*beta, 0)[q2, q3]
    Layer 2 (odd matching):
        e^{-i beta (h_{1,2} + h_{3,0})} = XXPlusYY(2*beta, 0)[q1, q2] * XXPlusYY(2*beta, 0)[q3, q0]
    """
    if task_qubits is None:
        task_qubits = [0, 1, 2, 3]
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


def build_one_hot_subspace_circuit(
    gamma: float,
    beta: float,
    p_cap: float = P_CAP,
    p_struct: float = 0.0,
    include_measurement: bool = True,
) -> QuantumCircuit:
    """Construct complete QAOA circuit with W-state prep and ring mixer.

    Parameters:
        gamma: Problem Hamiltonian phase angle
        beta: Mixer phase angle
        p_cap: Capacity penalty coefficient (default 10.0)
        p_struct: Structural penalty coefficient. When using subspace mixer,
                  the valid subspace is strictly preserved, so p_struct=0.0 is
                  natural and eliminates 18 redundant intra-block ZZ gates.
                  p_struct=15.0 can also be evaluated for strict comparison.
        include_measurement: Whether to append classical measurements.
    """
    qc = QuantumCircuit(12, 12 if include_measurement else 0)

    # 1. State preparation: |W_4>^3 on the 3 task blocks
    for t in range(3):
        block_qubits = list(range(4 * t, 4 * t + 4))
        w4_circ = build_w4_ladder_circuit(block_qubits)
        qc.compose(w4_circ, qubits=range(max(block_qubits) + 1), inplace=True)

    # 2. Cost unitary evolution
    H_total, _, _, _ = build_one_hot_hamiltonian(p_cap=p_cap, p_struct=p_struct)
    qc.append(PauliEvolutionGate(H_total, time=gamma), range(12))

    # 3. Feasible-subspace XY ring mixer on each task block independently
    for t in range(3):
        block_qubits = list(range(4 * t, 4 * t + 4))
        mixer_circ = build_block_ring_mixer(beta=beta, task_qubits=block_qubits)
        qc.compose(mixer_circ, qubits=range(max(block_qubits) + 1), inplace=True)

    # 4. Measurement
    if include_measurement:
        qc.measure(range(12), range(12))

    return qc


def verify_subspace_invariance_exhaustive() -> dict:
    """Perform exhaustive algebraic verification of subspace invariance."""
    # 1. Verify 4-qubit block W-state prep
    w4_qc = QuantumCircuit(4)
    w4_qc.compose(build_w4_ladder_circuit([0, 1, 2, 3]), inplace=True)
    sv_w4 = Statevector.from_instruction(w4_qc)
    w4_probs = sv_w4.probabilities()

    # In 4 qubits, 1-hot indices are 1 (0001), 2 (0010), 4 (0100), 8 (1000)
    valid_4q_indices = {1, 2, 4, 8}
    invalid_4q_prob = sum(w4_probs[i] for i in range(16) if i not in valid_4q_indices)
    w4_exact_amplitudes = [float(abs(sv_w4.data[i])) for i in sorted(valid_4q_indices)]

    # 2. Verify 4-qubit ring mixer operator commutativity and leakage
    mixer_qc = build_block_ring_mixer(beta=0.785398)  # arbitrary beta
    mixer_op = Operator(mixer_qc).data

    # Leakage matrix elements between valid and invalid subspaces
    one_hot_indices = [1, 2, 4, 8]
    other_indices = [i for i in range(16) if i not in one_hot_indices]

    leakage_out = mixer_op[np.ix_(other_indices, one_hot_indices)]
    leakage_in = mixer_op[np.ix_(one_hot_indices, other_indices)]
    subspace_u = mixer_op[np.ix_(one_hot_indices, one_hot_indices)]
    subspace_unitarity_err = float(np.max(np.abs(subspace_u.conj().T @ subspace_u - np.eye(4))))

    # 3. Full 12-qubit circuit leakage test at gamma=0.5, beta=0.5
    qc_full = build_one_hot_subspace_circuit(gamma=0.5, beta=0.5, p_cap=P_CAP, p_struct=0.0, include_measurement=False)
    sv_full = Statevector.from_instruction(qc_full)
    probs_full = sv_full.probabilities_dict()

    struct_invalid_prob = 0.0
    valid_prob = 0.0
    for bitstr, p in probs_full.items():
        assignment = decode_one_hot_bitstring(bitstr)
        if assignment is None:
            struct_invalid_prob += p
        else:
            valid_prob += p

    return {
        "w4_state_prep_invalid_prob": float(invalid_4q_prob),
        "w4_amplitudes": w4_exact_amplitudes,
        "mixer_max_leakage_out": float(np.max(np.abs(leakage_out))),
        "mixer_max_leakage_in": float(np.max(np.abs(leakage_in))),
        "mixer_subspace_unitarity_error": subspace_unitarity_err,
        "full_circuit_invalid_prob": float(struct_invalid_prob),
        "full_circuit_valid_prob": float(valid_prob),
        "subspace_preserved": (
            invalid_4q_prob < 1e-12
            and np.max(np.abs(leakage_out)) < 1e-12
            and subspace_unitarity_err < 1e-12
            and struct_invalid_prob < 1e-12
        ),
    }
