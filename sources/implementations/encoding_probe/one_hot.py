"""One-hot encoding for N=3 Resource Allocation instance.

Encoding Properties:
- 4 qubits per task -> 12 logical qubits total
- Assignment mapping per task block (indices 0..3):
    1000 -> R1 (qubit 4t + 0 is 1)
    0100 -> R2 (qubit 4t + 1 is 1)
    0010 -> R3 (qubit 4t + 2 is 1)
    0001 -> DROP (qubit 4t + 3 is 1)
- Structural validity:
    Requires Hamming weight exactly 1 in each 4-qubit block.
    In 12-qubit computational basis space (2^12 = 4096 states),
    only 4^3 = 64 states are structurally valid.
    The remaining 4032 states are structurally invalid.
- Capacity feasibility:
    Distinguished from structural validity:
    - Structurally invalid states: not representable as valid assignments
    - Structurally valid, capacity infeasible states: valid assignments violating resource capacity
    - Structurally valid, capacity feasible states: valid assignments satisfying resource capacity
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple
from qiskit import QuantumCircuit
from qiskit.circuit.library import PauliEvolutionGate
from qiskit.quantum_info import SparsePauliOp

from fixture import COST_MATRIX, OPTIONS, P_CAP, P_STRUCT, RESOURCES, evaluate_assignment


def decode_one_hot_bitstring(bitstring: str) -> Optional[Tuple[str, str, str]]:
    """Decode 12-bit computational basis string into a 3-task assignment.

    Qiskit bitstring order is |q11 ... q0>.
    Returns None if bitstring is structurally invalid.
    """
    if len(bitstring) != 12:
        raise ValueError(f"Expected 12-bit string, got {bitstring}")

    # Reverse so bits[q] corresponds to qubit q
    bits = [int(b) for b in reversed(bitstring)]

    assignment: List[str] = []
    for t in range(3):
        block = bits[4 * t : 4 * t + 4]
        if sum(block) != 1:
            return None  # Structurally invalid
        opt_idx = block.index(1)
        assignment.append(OPTIONS[opt_idx])

    return (assignment[0], assignment[1], assignment[2])


def build_one_hot_hamiltonian(
    p_cap: float = P_CAP,
    p_struct: float = P_STRUCT,
) -> Tuple[SparsePauliOp, SparsePauliOp, SparsePauliOp, SparsePauliOp]:
    """Construct One-Hot Hamiltonian.

    Returns:
        (H_total, H_cost, H_struct, H_cap)
    """
    # Helper to construct Pauli string on 12 qubits
    # In Qiskit SparsePauliOp string convention: qubit 0 is the rightmost character!
    def pauli_12(qubit_map: Dict[int, str]) -> str:
        chars = ["I"] * 12
        for q, p in qubit_map.items():
            chars[11 - q] = p
        return "".join(chars)

    # Number operator N_q = (I - Z_q) / 2
    def num_op(q: int) -> SparsePauliOp:
        return SparsePauliOp.from_list([
            (pauli_12({}), 0.5),
            (pauli_12({q: "Z"}), -0.5),
        ])

    # 1. Cost Hamiltonian
    H_cost = SparsePauliOp.from_list([(pauli_12({}), 0.0)])
    for t in range(3):
        for o_idx, opt_name in enumerate(OPTIONS):
            q = 4 * t + o_idx
            c = COST_MATRIX[t][opt_name]
            H_cost += c * num_op(q)
    H_cost = H_cost.simplify()

    # 2. Structural Penalty Hamiltonian:
    # sum_{t=0}^2 (sum_{o=0}^3 N_{4t+o} - I)^2
    H_struct = SparsePauliOp.from_list([(pauli_12({}), 0.0)])
    for t in range(3):
        s_N = SparsePauliOp.from_list([(pauli_12({}), 0.0)])
        for o_idx in range(4):
            s_N += num_op(4 * t + o_idx)
        # (s_N - I)^2 = s_N^2 - 2 s_N + I
        s_N_sq = s_N.compose(s_N).simplify()
        ident = SparsePauliOp.from_list([(pauli_12({}), 1.0)])
        H_struct += (s_N_sq - 2.0 * s_N + ident).simplify()
    H_struct = H_struct.simplify()

    # 3. Capacity Penalty Hamiltonian:
    # sum_{r=0}^2 sum_{t1 < t2} N_{4t1 + r} N_{4t2 + r}
    H_cap = SparsePauliOp.from_list([(pauli_12({}), 0.0)])
    for r_idx in range(3):
        for t1 in range(3):
            for t2 in range(t1 + 1, 3):
                q1 = 4 * t1 + r_idx
                q2 = 4 * t2 + r_idx
                H_cap += num_op(q1).compose(num_op(q2)).simplify()
    H_cap = H_cap.simplify()

    H_total = (H_cost + p_struct * H_struct + p_cap * H_cap).simplify()
    return H_total, H_cost, H_struct, H_cap


def analyze_one_hot_hamiltonian(H_total: SparsePauliOp) -> dict:
    """Analyze term count and Pauli weight distribution."""
    labels = H_total.paulis.to_labels()
    weights = [label.count("Z") for label in labels]
    weight_counts = {w: weights.count(w) for w in sorted(set(weights))}
    return {
        "num_qubits": 12,
        "total_terms": len(H_total),
        "max_pauli_weight": max(weights),
        "weight_distribution": weight_counts,
    }


def build_one_hot_circuit(
    gamma: float,
    beta: float,
    p_cap: float = P_CAP,
    p_struct: float = P_STRUCT,
    include_measurement: bool = True,
) -> QuantumCircuit:
    """Construct depth-1 QAOA circuit for One-Hot encoding."""
    H_total, _, _, _ = build_one_hot_hamiltonian(p_cap=p_cap, p_struct=p_struct)

    qc = QuantumCircuit(12, 12 if include_measurement else 0)
    # Initial state: |+>^12
    qc.h(range(12))
    # Cost unitary: e^{-i gamma H_total}
    qc.append(PauliEvolutionGate(H_total, time=gamma), range(12))
    # Mixer unitary: e^{-i beta sum X} = prod Rx(2*beta)
    for q in range(12):
        qc.rx(2.0 * beta, q)
    if include_measurement:
        qc.measure(range(12), range(12))
    return qc
