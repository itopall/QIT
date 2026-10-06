"""Decoding of quantum bitstring samples into canonical task-to-resource assignments."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from qit_solver.model import ResourceAllocationProblem
from qit_solver.quantum_encoding import QuantumEncoding


def decode_quantum_sample(
    bitstring: str,
    problem: ResourceAllocationProblem,
    encoding: QuantumEncoding,
) -> Optional[Dict[str, str]]:
    """Decode a computational basis bitstring into a canonical assignment mapping {task: option}.

    Qiskit bitstring order is |q_{n-1} ... q_0>, so reversed(bitstring)[q] gives the state of qubit q.

    Validation Rules:
    - Bitstring length must match encoding.num_logical_variables.
    - Each task must have EXACTLY ONE active option (one-hot Hamming weight == 1).
    - If any task has 0 or >1 active options, the state is structurally invalid and returns None.

    Returns:
        Canonical assignment dictionary {task: option} if structurally valid, else None.
    """
    n = encoding.num_logical_variables
    if len(bitstring) != n:
        raise ValueError(f"Expected {n}-bit string, got {len(bitstring)} ('{bitstring}')")

    bits = [int(b) for b in reversed(bitstring)]

    assignment: Dict[str, str] = {}
    for t in problem.tasks:
        task_qubits = [q for q, (t_name, _) in enumerate(encoding.var_map) if t_name == t]
        active = [q for q in task_qubits if bits[q] == 1]
        if len(active) != 1:
            return None  # Structurally invalid: violates one-hot assignment
        chosen_opt = encoding.var_map[active[0]][1]
        assignment[t] = chosen_opt

    return assignment
