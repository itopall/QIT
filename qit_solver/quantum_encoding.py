"""Quantum-compatible binary optimization encoding and Hamiltonian construction."""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

if TYPE_CHECKING:
    from qiskit.quantum_info import SparsePauliOp

from qit_solver.model import ResourceAllocationProblem


def _get_sparse_pauli_op() -> Any:
    """Lazily import SparsePauliOp on first Hamiltonian construction."""
    from qiskit.quantum_info import SparsePauliOp as _SparsePauliOp
    return _SparsePauliOp


def __getattr__(name: str) -> Any:
    if name == "SparsePauliOp":
        return _get_sparse_pauli_op()
    if name == "PauliEvolutionGate":
        from qiskit.circuit.library import PauliEvolutionGate as _PauliEvolutionGate
        return _PauliEvolutionGate
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

ENCODING_VERSION = "qit-one-hot-direct/1.0.0"
DEFAULT_P_STRUCT = 15.0
DEFAULT_P_CAP = 10.0


@dataclass(frozen=True)
class QuantumEncoding:
    """Deterministic binary encoding of a canonical Resource Allocation Problem.

    Mapping:
        Each variable x[t, opt] is a logical qubit:
            x[t, opt] = 1 if task t is assigned to option opt (where opt is a resource or DROP).
        Logical qubits are ordered deterministically by:
            task t in problem.tasks, option opt in sorted(problem.get_eligible_options(t)).
    """

    problem_id: str
    num_tasks: int
    num_resources: int
    num_logical_variables: int
    var_map: List[Tuple[str, str]]  # List of (task, option) indexed by logical qubit index
    drop_enabled: bool
    drop_option: str
    p_struct: float
    p_cap: float
    encoding_version: str = ENCODING_VERSION

    def to_dict(self) -> Dict[str, Any]:
        return {
            "encoding_version": self.encoding_version,
            "problem_id": self.problem_id,
            "num_tasks": self.num_tasks,
            "num_resources": self.num_resources,
            "num_logical_variables": self.num_logical_variables,
            "drop_enabled": self.drop_enabled,
            "drop_option": self.drop_option,
            "p_struct": self.p_struct,
            "p_cap": self.p_cap,
            "variable_mapping": [
                {"qubit": q, "task": t, "option": opt}
                for q, (t, opt) in enumerate(self.var_map)
            ],
        }


def encode_problem(
    problem: ResourceAllocationProblem,
    p_struct: float = DEFAULT_P_STRUCT,
    p_cap: float = DEFAULT_P_CAP,
) -> QuantumEncoding:
    """Create deterministic QuantumEncoding for a ResourceAllocationProblem."""
    var_map: List[Tuple[str, str]] = []
    for t in problem.tasks:
        for opt in sorted(problem.get_eligible_options(t)):
            var_map.append((t, opt))

    return QuantumEncoding(
        problem_id=problem.problem_id,
        num_tasks=problem.num_tasks,
        num_resources=problem.num_resources,
        num_logical_variables=len(var_map),
        var_map=var_map,
        drop_enabled=problem.drop_enabled,
        drop_option=problem.drop_option,
        p_struct=p_struct,
        p_cap=p_cap,
    )


def _pauli_str(num_qubits: int, qubit_map: Dict[int, str]) -> str:
    """Generate Qiskit SparsePauliOp string representation.

    Note: Qiskit convention orders characters from qubit N-1 (leftmost) to qubit 0 (rightmost).
    """
    chars = ["I"] * num_qubits
    for q, p in qubit_map.items():
        chars[num_qubits - 1 - q] = p
    return "".join(chars)


def _num_op(num_qubits: int, q: int) -> SparsePauliOp:
    """Number operator N_q = (I - Z_q) / 2."""
    sparse_pauli_op = _get_sparse_pauli_op()
    return sparse_pauli_op.from_list([
        (_pauli_str(num_qubits, {}), 0.5),
        (_pauli_str(num_qubits, {q: "Z"}), -0.5),
    ])


def build_hamiltonian(
    problem: ResourceAllocationProblem,
    encoding: QuantumEncoding,
) -> Tuple[SparsePauliOp, SparsePauliOp, SparsePauliOp, SparsePauliOp]:
    """Construct deterministic Problem Hamiltonian.

    Returns:
        (H_total, H_cost, H_struct, H_cap)
    """
    sparse_pauli_op = _get_sparse_pauli_op()
    n = encoding.num_logical_variables

    # 1. Cost Hamiltonian: H_cost = sum_q c(t, opt) * N_q
    H_cost = sparse_pauli_op.from_list([(_pauli_str(n, {}), 0.0)])
    for q, (t, opt) in enumerate(encoding.var_map):
        c = problem.get_cost(t, opt)
        H_cost += c * _num_op(n, q)
    H_cost = H_cost.simplify()

    # 2. Assignment / Structural Constraint:
    # Each task must be assigned to exactly one option:
    # H_struct = sum_t (sum_{opt} N_{t, opt} - I)^2
    H_struct = sparse_pauli_op.from_list([(_pauli_str(n, {}), 0.0)])
    ident = sparse_pauli_op.from_list([(_pauli_str(n, {}), 1.0)])
    for t in problem.tasks:
        s_N = sparse_pauli_op.from_list([(_pauli_str(n, {}), 0.0)])
        for q, (t_name, _) in enumerate(encoding.var_map):
            if t_name == t:
                s_N += _num_op(n, q)
        s_N_sq = s_N.compose(s_N).simplify()
        H_struct += (s_N_sq - 2.0 * s_N + ident).simplify()
    H_struct = H_struct.simplify()

    # 3. Capacity Constraint:
    # For each real resource r with capacity C(r), penalize assignments where more than C(r) tasks choose r.
    # Polynomial term: sum of combinations of size (C(r) + 1)
    H_cap = sparse_pauli_op.from_list([(_pauli_str(n, {}), 0.0)])
    for r in problem.resources:
        cap = problem.capacities[r]
        k = cap + 1
        r_qubits = [q for q, (_, opt) in enumerate(encoding.var_map) if opt == r]
        if k <= len(r_qubits):
            for combo in itertools.combinations(r_qubits, k):
                term = sparse_pauli_op.from_list([(_pauli_str(n, {}), 1.0)])
                for q in combo:
                    term = term.compose(_num_op(n, q)).simplify()
                H_cap += term
    H_cap = H_cap.simplify()

    H_total = (H_cost + encoding.p_struct * H_struct + encoding.p_cap * H_cap).simplify()
    return H_total, H_cost, H_struct, H_cap


def evaluate_bitstring_energy(
    bitstring: str,
    problem: ResourceAllocationProblem,
    encoding: QuantumEncoding,
) -> float:
    """Evaluate classical energy (diagonal eigenvalue of H_total) for a computational basis state bitstring.

    Qiskit bitstring order is |q_{n-1} ... q_0>, so reversed(bitstring)[q] gives bit at qubit q.
    """
    n = encoding.num_logical_variables
    if len(bitstring) != n:
        raise ValueError(f"Expected {n}-bit string, got {len(bitstring)}")

    bits = [int(b) for b in reversed(bitstring)]

    # Cost
    cost_val = sum(problem.get_cost(t, opt) * bits[q] for q, (t, opt) in enumerate(encoding.var_map))

    # Structural penalty
    struct_val = 0.0
    for t in problem.tasks:
        s = sum(bits[q] for q, (t_name, _) in enumerate(encoding.var_map) if t_name == t)
        struct_val += (s - 1.0) ** 2

    # Capacity penalty
    cap_val = 0.0
    for r in problem.resources:
        cap = problem.capacities[r]
        k = cap + 1
        r_qubits = [q for q, (_, opt) in enumerate(encoding.var_map) if opt == r]
        if k <= len(r_qubits):
            for combo in itertools.combinations(r_qubits, k):
                prod = 1
                for q in combo:
                    prod *= bits[q]
                cap_val += prod

    return cost_val + encoding.p_struct * struct_val + encoding.p_cap * cap_val
