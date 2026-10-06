"""Compact binary encoding for N=3 Resource Allocation instance.

Encoding Properties:
- 2 qubits per task -> 6 logical qubits total
- Assignment mapping:
    00 -> R1
    01 -> R2
    10 -> R3
    11 -> DROP
- Logical qubit mapping:
    Task 0: q1 (high), q0 (low)
    Task 1: q3 (high), q2 (low)
    Task 2: q5 (high), q4 (low)
- Structural validity:
    All 2^6 = 64 computational basis states decode to exactly one assignment.
    Structural-invalid count = 0.
- Capacity feasibility:
    Independently evaluated post-decoding.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple
from qiskit import QuantumCircuit
from qiskit.circuit.library import PauliEvolutionGate
from qiskit.quantum_info import SparsePauliOp

from fixture import COST_MATRIX, OPTIONS, P_CAP, RESOURCES, evaluate_assignment

CB_OPTIONS_MAP: Dict[Tuple[int, int], str] = {
    (0, 0): "R1",
    (0, 1): "R2",
    (1, 0): "R3",
    (1, 1): "DROP",
}


def decode_compact_binary_bitstring(bitstring: str) -> Tuple[str, str, str]:
    """Decode 6-bit computational basis string into a 3-task assignment.

    Qiskit bitstring order is |q5 q4 q3 q2 q1 q0>.
    """
    if len(bitstring) != 6:
        raise ValueError(f"Expected 6-bit string, got {bitstring}")

    # Reverse string so index matches qubit index: bits[0] is q0, bits[1] is q1, etc.
    bits = [int(b) for b in reversed(bitstring)]
    t0_pair = (bits[1], bits[0])
    t1_pair = (bits[3], bits[2])
    t2_pair = (bits[5], bits[4])

    return (
        CB_OPTIONS_MAP[t0_pair],
        CB_OPTIONS_MAP[t1_pair],
        CB_OPTIONS_MAP[t2_pair],
    )


def build_compact_binary_hamiltonian(
    p_cap: float = P_CAP,
) -> Tuple[SparsePauliOp, SparsePauliOp, SparsePauliOp]:
    """Construct Compact Binary Hamiltonian.

    Returns:
        (H_total, H_cost, H_cap)
    """
    # Helper to construct Pauli string on 6 qubits
    # In Qiskit SparsePauliOp string convention: qubit 0 is the rightmost character!
    def pauli_6(qubit_map: Dict[int, str]) -> str:
        chars = ["I"] * 6
        for q, p in qubit_map.items():
            chars[5 - q] = p
        return "".join(chars)

    def single_task_projector(t: int, opt_idx: int) -> SparsePauliOp:
        h, l = 2 * t + 1, 2 * t
        # opt 0 (00): +h, +l
        # opt 1 (01): +h, -l
        # opt 2 (10): -h, +l
        # opt 3 (11): -h, -l
        s_h = 1 if opt_idx in (0, 1) else -1
        s_l = 1 if opt_idx in (0, 2) else -1
        return SparsePauliOp.from_list([
            (pauli_6({}), 0.25),
            (pauli_6({h: "Z"}), 0.25 * s_h),
            (pauli_6({l: "Z"}), 0.25 * s_l),
            (pauli_6({h: "Z", l: "Z"}), 0.25 * s_h * s_l),
        ]).simplify()

    # 1. Cost Hamiltonian
    H_cost = SparsePauliOp.from_list([(pauli_6({}), 0.0)])
    for t in range(3):
        for opt_idx, opt_name in enumerate(OPTIONS):
            c = COST_MATRIX[t][opt_name]
            H_cost += c * single_task_projector(t, opt_idx)
    H_cost = H_cost.simplify()

    # 2. Capacity Hamiltonian
    # Pairwise collision terms for resources R1, R2, R3 (indices 0, 1, 2)
    H_cap = SparsePauliOp.from_list([(pauli_6({}), 0.0)])
    for r_idx in range(3):
        for t1 in range(3):
            for t2 in range(t1 + 1, 3):
                p1 = single_task_projector(t1, r_idx)
                p2 = single_task_projector(t2, r_idx)
                # Commuting projectors on disjoint qubits
                H_cap += p1.compose(p2).simplify()
    H_cap = H_cap.simplify()

    H_total = (H_cost + p_cap * H_cap).simplify()
    return H_total, H_cost, H_cap


def analyze_compact_binary_hamiltonian(H_total: SparsePauliOp) -> dict:
    """Analyze term count and Pauli weight distribution."""
    labels = H_total.paulis.to_labels()
    weights = [label.count("Z") for label in labels]
    weight_counts = {w: weights.count(w) for w in sorted(set(weights))}
    return {
        "num_qubits": 6,
        "total_terms": len(H_total),
        "max_pauli_weight": max(weights),
        "weight_distribution": weight_counts,
    }


def build_compact_binary_circuit(
    gamma: float,
    beta: float,
    p_cap: float = P_CAP,
    include_measurement: bool = True,
) -> QuantumCircuit:
    """Construct depth-1 QAOA circuit for Compact Binary encoding."""
    H_total, _, _ = build_compact_binary_hamiltonian(p_cap=p_cap)

    qc = QuantumCircuit(6, 6 if include_measurement else 0)
    # Initial state: |+>^6
    qc.h(range(6))
    # Cost unitary: e^{-i gamma H_total}
    qc.append(PauliEvolutionGate(H_total, time=gamma), range(6))
    # Mixer unitary: e^{-i beta sum X} = prod Rx(2*beta)
    for q in range(6):
        qc.rx(2.0 * beta, q)
    if include_measurement:
        qc.measure(range(6), range(6))
    return qc
