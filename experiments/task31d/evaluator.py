"""Task 31D: Guarded Ideal Statevector QAOA Evaluator.

Implements the frozen p=1 XY-QAOA algorithm for Constrained Resource Allocation:
- Uniform one-hot initial state preparation via open-controlled W-state circuits.
- Diagonal problem Hamiltonian cost phase evolution.
- Feasible-subspace XY ring mixer circuit evolution.
- Bit-order and qubit mapping consistent with canonical QIT specifications.
- Independent numerical cross-verification via NumPy array simulation.
- Evaluator identity and dependency version reporting.

CRITICAL ORDERING CONTRACT:
Pure classical preparation (problem parsing, QUBO construction, oracle validation,
and static resource estimation) is decoupled from quantum evolution.
Actual statevector construction and evolution MUST ONLY execute strictly after
an atomic evaluation credit reservation has been committed to disk.

No statevector evolution may occur during Task 31D-E1.
"""

from __future__ import annotations

import itertools
import math
import resource
import time
from typing import Any

import numpy as np
import qiskit
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector

from experiments.task31d.authorization import (
    ExecutionCapabilityError,
    QuantumExecutionCapability,
    verify_execution_capability,
)
from experiments.task31d.resource_guard import verify_execution_boundary
from experiments.task31d.verifier import (
    FROZEN_BETA,
    FROZEN_GAMMA,
    FROZEN_P,
    MAX_QUBIT_BOUND,
    ScientificVerificationError,
    verify_fixture_structure,
    verify_scientific_configuration,
)

EVALUATOR_ID = "ideal_statevector_qaoa_p1"
EVALUATOR_VERSION = "1.0.0"
TOL_NORM = 1e-10
TOL_LEAKAGE = 1e-12
TOL_DIVERGENCE = 1e-12


def get_evaluator_metadata() -> dict[str, str]:
    """Return evaluator identity and dependency versions."""
    return {
        "evaluator_id": EVALUATOR_ID,
        "evaluator_version": EVALUATOR_VERSION,
        "qiskit_version": str(getattr(qiskit, "__version__", "unknown")),
        "numpy_version": str(np.__version__),
    }


def edges_for(groups: list[tuple[int, ...]]) -> list[tuple[int, int]]:
    """Compute ring mixer edges for each one-hot variable group."""
    return [
        (group[k], group[(k + 1) % len(group)])
        for group in groups
        for k in range(len(group) if len(group) > 2 else 1)
    ]


def build_initial_w_state_circuit(n: int, groups: list[tuple[int, ...]]) -> QuantumCircuit:
    """Construct circuit preparing the exact uniform one-hot superposition over groups."""
    circuit = QuantumCircuit(n)
    for group in groups:
        gl = len(group)
        for position, qubit in enumerate(group[:-1]):
            angle = 2 * math.asin(1 / math.sqrt(gl - position))
            if position == 0:
                circuit.ry(angle, qubit)
            else:
                for previous in group[:position]:
                    circuit.x(previous)
                circuit.append(
                    qiskit.circuit.library.RYGate(angle).control(position),
                    [*group[:position], qubit],
                )
                for previous in group[:position]:
                    circuit.x(previous)
        for previous in group[:-1]:
            circuit.x(previous)
        circuit.mcx(list(group[:-1]), group[-1])
        for previous in group[:-1]:
            circuit.x(previous)
    return circuit


def build_mixer_circuit(n: int, edges: list[tuple[int, int]], beta: float) -> QuantumCircuit:
    """Construct one-hot preserving XY ring mixer circuit."""
    circuit = QuantumCircuit(n)
    for i, j in edges:
        circuit.rxx(beta, i, j)
        circuit.ryy(beta, i, j)
    return circuit


def independent_numpy_evolution(
    n: int,
    onehot_masks: list[int] | set[int],
    energies: np.ndarray,
    edges: list[tuple[int, int]],
    gamma: float,
    beta: float,
) -> np.ndarray:
    """Independent cross-verification using direct NumPy array operations."""
    onehot_list = sorted(onehot_masks)
    vector = np.zeros(1 << n, dtype=complex)
    vector[onehot_list] = 1.0 / math.sqrt(len(onehot_list))
    vector *= np.exp(-1j * gamma * energies)
    c, s = math.cos(beta), -1j * math.sin(beta)
    for i, j in edges:
        next_vector = vector.copy()
        bit_i, bit_j = 1 << i, 1 << j
        for mask in range(1 << n):
            if mask & bit_i and not (mask & bit_j):
                partner = mask ^ bit_i ^ bit_j
                a, b = vector[mask], vector[partner]
                next_vector[mask] = c * a + s * b
                next_vector[partner] = s * a + c * b
        vector = next_vector
    return vector


def prepare_classical_structures(
    problem: dict[str, Any],
    threshold_T: int,
    gamma: float = FROZEN_GAMMA,
    beta: float = FROZEN_BETA,
    p: int = FROZEN_P,
) -> dict[str, Any]:
    """Perform classical validation and construct operator representations.

    Permitted before budget reservation because it performs zero statevector evolution.
    """
    verify_scientific_configuration(gamma=gamma, beta=beta, p=p)
    struct = verify_fixture_structure(problem, threshold_T)

    n = struct["n_qubits"]
    if n > MAX_QUBIT_BOUND:
        raise ScientificVerificationError(f"Qubit bound exceeded: {n} > {MAX_QUBIT_BOUND}")

    mixer_groups = struct["mixer_groups"]
    edges = edges_for(mixer_groups)

    onehot_set = struct["onehot_masks"]
    feasible_set = struct["feasible_masks"]

    valid_idx = np.array(sorted(feasible_set), dtype=int)
    invalid_idx = np.array(sorted(onehot_set - feasible_set), dtype=int)
    outside_idx = np.array(sorted(set(range(1 << n)) - onehot_set), dtype=int)

    # Static memory estimate for 2^n complex128 entries (16 bytes each)
    statevector_bytes = (1 << n) * 16

    return {
        "problem_id": problem.get("problem_id", "unknown"),
        "n_qubits": n,
        "gamma": gamma,
        "beta": beta,
        "p": p,
        "mixer_groups": mixer_groups,
        "group_lengths": struct["group_lengths"],
        "edges": edges,
        "n_onehot": struct["n_onehot"],
        "n_feas": struct["n_feas"],
        "p_uniform": struct["p_uniform"],
        "feasible_masks": feasible_set,
        "onehot_masks": onehot_set,
        "valid_idx": valid_idx,
        "invalid_idx": invalid_idx,
        "outside_idx": outside_idx,
        "energies": struct["energies"],
        "estimated_statevector_bytes": statevector_bytes,
        "metadata": get_evaluator_metadata(),
    }


def execute_quantum_evolution(
    prepared: dict[str, Any],
    capability: QuantumExecutionCapability | None = None,
    *,
    reservation_token: Any = None,
    allow_custom_ledger_for_test: bool = False,
) -> dict[str, Any]:
    """Execute real ideal statevector evolution strictly post-reservation.

    THIS FUNCTION MUST NEVER BE CALLED DURING TASK 31D-E1 OR 31D-E2-R1.
    It is guarded by requiring an authenticated, cryptographically bound QuantumExecutionCapability.
    Arbitrary caller-controlled strings or dictionaries are strictly forbidden.
    """
    if capability is None and reservation_token is None:
        raise ExecutionCapabilityError(
            "Guarded execution error: valid execution capability required (valid reservation_token required). "
            "Caller-controlled reservation tokens are strictly forbidden."
        )
    if capability is None and reservation_token is not None:
        raise ExecutionCapabilityError(
            "Arbitrary reservation string rejected: caller-controlled reservation tokens are forbidden. "
            "Valid execution capability required (valid reservation_token required)."
        )
    if not isinstance(capability, QuantumExecutionCapability):
        raise ExecutionCapabilityError(
            f"Arbitrary reservation token rejected: expected QuantumExecutionCapability, got {type(capability).__name__}. "
            f"Valid execution capability required (valid reservation_token required)."
        )

    # Full security verification of capability, authorization claims, fixture binding, and SQLite state
    verify_execution_capability(capability, prepared, allow_custom_ledger_for_test=allow_custom_ledger_for_test)

    # Independent kernel-enforced execution boundary check: fails closed before any statevector allocation
    verify_execution_boundary()

    ev_start = time.perf_counter()
    n = prepared["n_qubits"]
    gamma = prepared["gamma"]
    beta = prepared["beta"]
    energies = prepared["energies"]
    edges = prepared["edges"]
    mixer_groups = prepared["mixer_groups"]
    onehot_masks = prepared["onehot_masks"]

    valid_idx = prepared["valid_idx"]
    invalid_idx = prepared["invalid_idx"]
    outside_idx = prepared["outside_idx"]

    # 1. Uniform one-hot statevector
    initial_circuit = build_initial_w_state_circuit(n, mixer_groups)
    initial_vector = Statevector.from_instruction(initial_circuit).data

    # Norm & initial leakage checks
    init_norm = float(np.vdot(initial_vector, initial_vector).real)
    if abs(init_norm - 1.0) > TOL_NORM:
        raise RuntimeError(f"Initial state norm violation: {init_norm}")

    # 2. Cost unitary phase evolution: e^{-i * gamma * H_C}
    after_cost = initial_vector * np.exp(-1j * gamma * energies)

    # 3. XY ring mixer evolution: e^{-i * beta * H_M}
    mix_circuit = build_mixer_circuit(n, edges, beta)
    evolved_vector = Statevector(after_cost).evolve(mix_circuit).data

    # 4. Independent numerical cross-verification via NumPy
    numpy_vector = independent_numpy_evolution(
        n=n,
        onehot_masks=onehot_masks,
        energies=energies,
        edges=edges,
        gamma=gamma,
        beta=beta,
    )
    max_divergence = float(np.max(np.abs(evolved_vector - numpy_vector)))
    if max_divergence > TOL_DIVERGENCE:
        raise RuntimeError(f"Qiskit vs NumPy statevector divergence: {max_divergence} > {TOL_DIVERGENCE}")

    # 5. Extract probabilities and metrics
    probabilities = np.abs(evolved_vector) ** 2
    p_feasible = float(np.sum(probabilities[valid_idx])) if len(valid_idx) > 0 else 0.0
    p_invalid = float(np.sum(probabilities[invalid_idx])) if len(invalid_idx) > 0 else 0.0
    norm = float(np.sqrt(np.sum(probabilities)))
    leakage = float(np.sum(probabilities[outside_idx])) if len(outside_idx) > 0 else 0.0
    p_uniform = float(prepared["p_uniform"])
    delta_p_f = p_feasible - p_uniform

    if abs(p_feasible + p_invalid - 1.0) > TOL_NORM:
        raise RuntimeError("Probability sum outside one-hot subspace.")
    if abs(norm - 1.0) > TOL_NORM:
        raise RuntimeError("Statevector norm not preserved.")
    if leakage > TOL_LEAKAGE:
        raise RuntimeError(f"Subspace leakage detected: {leakage}")

    ev_wall_time = time.perf_counter() - ev_start
    peak_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    return {
        "p_feasible_qaoa": p_feasible,
        "delta_p_f": delta_p_f,
        "transfer_sign": "POSITIVE" if delta_p_f > 0 else ("ZERO" if delta_p_f == 0 else "NEGATIVE"),
        "enrichment_ratio": p_feasible / p_uniform if p_uniform > 0 else 0.0,
        "statevector_norm": norm,
        "onehot_leakage": leakage,
        "qiskit_numpy_max_divergence": max_divergence,
        "wall_time_sec": ev_wall_time,
        "peak_rss_kib": peak_rss,
        "evaluator_metadata": prepared["metadata"],
        "reservation_token": capability.reservation_id,
        "capability_fixture": capability.fixture_id,
    }
