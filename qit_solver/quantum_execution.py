"""Local quantum simulator execution and sampling pipeline for QIT Solver."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from qiskit import QuantumCircuit
from qiskit.circuit.library import PauliEvolutionGate
from qiskit_aer import AerSimulator

from qit_solver.model import ResourceAllocationProblem
from qit_solver.quantum_decoding import decode_quantum_sample
from qit_solver.quantum_encoding import (
    QuantumEncoding,
    build_hamiltonian,
    encode_problem,
    evaluate_bitstring_energy,
)

from qit_solver.quantum_defaults import (  # noqa: F401 - re-exported
    DEFAULT_BETA,
    DEFAULT_GAMMA,
    DEFAULT_QUANTUM_BACKEND,
    DEFAULT_SEED,
    DEFAULT_SHOTS,
)

DEFAULT_QUANTUM_STRATEGY = "qaoa_p1"
DEFAULT_MAX_QUBITS = 16


@dataclass(frozen=True)
class QuantumSamplingResult:
    """Structured result of local quantum execution and sampling."""

    backend_type: str
    strategy_id: str
    shots: int
    seed: int
    distinct_states_count: int
    counts: Dict[str, int]
    selected_bitstring: str
    selected_sample_count: int
    selected_probability: float
    selected_energy: float
    is_structurally_valid: bool
    decoded_assignment: Optional[Dict[str, str]]
    solver_reported_objective: Optional[float]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "backend_type": self.backend_type,
            "strategy_id": self.strategy_id,
            "shots": self.shots,
            "seed": self.seed,
            "distinct_states_count": self.distinct_states_count,
            "selected_bitstring": self.selected_bitstring,
            "selected_sample_count": self.selected_sample_count,
            "selected_probability": self.selected_probability,
            "selected_energy": self.selected_energy,
            "is_structurally_valid": self.is_structurally_valid,
            "decoded_assignment": dict(self.decoded_assignment) if self.decoded_assignment is not None else None,
            "solver_reported_objective": self.solver_reported_objective,
        }


def build_qaoa_circuit(
    encoding: QuantumEncoding,
    problem: ResourceAllocationProblem,
    gamma: float = DEFAULT_GAMMA,
    beta: float = DEFAULT_BETA,
) -> QuantumCircuit:
    """Construct depth-1 QAOA circuit: |+>^n -> e^{-i gamma H} -> e^{-i beta sum X} -> measure."""
    n = encoding.num_logical_variables
    H_total, _, _, _ = build_hamiltonian(problem, encoding)

    qc = QuantumCircuit(n, n)
    # 1. Uniform superposition initial state
    qc.h(range(n))
    # 2. Problem / Cost unitary evolution
    qc.append(PauliEvolutionGate(H_total, time=gamma), range(n))
    # 3. Transverse mixer unitary
    qc.rx(2.0 * beta, range(n))
    # 4. Measurement in computational basis
    qc.measure(range(n), range(n))
    return qc


def execute_local_quantum_pipeline(
    problem: ResourceAllocationProblem,
    encoding: Optional[QuantumEncoding] = None,
    shots: int = DEFAULT_SHOTS,
    seed: int = DEFAULT_SEED,
    gamma: float = DEFAULT_GAMMA,
    beta: float = DEFAULT_BETA,
    filter_valid: bool = True,
) -> QuantumSamplingResult:
    """Execute local quantum circuit simulation and return structured sampling outcome.

    Execution Flow:
    1. Problem -> QuantumEncoding.
    2. QuantumEncoding -> Problem Hamiltonian -> QAOA QuantumCircuit.
    3. Decompose evolution gates and run on local AerSimulator.
    4. Collect measurement counts.
    5. Deterministically evaluate sampled bitstrings by energy and count.
       - If filter_valid=True: candidate selection prioritizes structurally valid samples
         with minimum energy (breaking ties by sample count then bitstring). If no valid
         sample was observed, selects the overall minimum energy sample.
       - If filter_valid=False: selects minimum energy sample across all observed states.
    6. Decode selected sample to canonical assignment without hidden repair.
    """
    if encoding is None:
        encoding = encode_problem(problem)

    qc = build_qaoa_circuit(encoding, problem, gamma=gamma, beta=beta)
    qc_decomposed = qc.decompose()

    sim = AerSimulator()
    job_result = sim.run(qc_decomposed, shots=shots, seed_simulator=seed).result()
    raw_counts = job_result.get_counts()

    # Sort counts deterministically by bitstring key
    counts: Dict[str, int] = {k: raw_counts[k] for k in sorted(raw_counts.keys())}
    distinct_states = len(counts)

    # Score each observed bitstring: (energy, -count, bitstring)
    scored_all: List[Tuple[float, int, str, Optional[Dict[str, str]]]] = []
    scored_valid: List[Tuple[float, int, str, Optional[Dict[str, str]]]] = []

    for b, cnt in counts.items():
        energy = evaluate_bitstring_energy(b, problem, encoding)
        decoded = decode_quantum_sample(b, problem, encoding)
        item = (energy, -cnt, b, decoded)
        scored_all.append(item)
        if decoded is not None:
            scored_valid.append(item)

    scored_all.sort()
    scored_valid.sort()

    if filter_valid and scored_valid:
        selected_tuple = scored_valid[0]
    elif scored_all:
        selected_tuple = scored_all[0]
    else:
        raise RuntimeError("Quantum simulator produced zero sample outcomes.")

    selected_energy, neg_cnt, selected_b, decoded_assignment = selected_tuple
    selected_cnt = -neg_cnt
    selected_prob = float(selected_cnt) / float(shots)
    is_valid = (decoded_assignment is not None)

    # Compute solver-reported objective if decoded assignment is valid
    solver_reported_objective: Optional[float] = None
    if is_valid and decoded_assignment is not None:
        solver_reported_objective = sum(
            problem.get_cost(t, opt) for t, opt in decoded_assignment.items()
        )

    return QuantumSamplingResult(
        backend_type=DEFAULT_QUANTUM_BACKEND,
        strategy_id=DEFAULT_QUANTUM_STRATEGY,
        shots=shots,
        seed=seed,
        distinct_states_count=distinct_states,
        counts=counts,
        selected_bitstring=selected_b,
        selected_sample_count=selected_cnt,
        selected_probability=selected_prob,
        selected_energy=selected_energy,
        is_structurally_valid=is_valid,
        decoded_assignment=decoded_assignment,
        solver_reported_objective=solver_reported_objective,
    )
