"""Gate-only realization of accepted QIT M1 Quantum Core operators.

All matrices use Qiskit's little-endian indexing, which corresponds to the
canonical written basis 00, 01, 10, 11 with q1 as the left bit.
No target Hamiltonian exponential or UnitaryGate is used in this module.
"""

from __future__ import annotations

import math

from qiskit import QuantumCircuit


INSTANCE_DIGEST = "4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed"
ENCODING_ID = "m1-two-bit-direct/1.0.0"
BASIS = ("00", "01", "10", "11")
FEASIBLE = frozenset(("00", "01", "10"))


def _cry(qc: QuantumCircuit, theta: float, control: int, target: int) -> None:
    """Controlled RY using only RY and CX."""
    qc.ry(theta / 2, target)
    qc.cx(control, target)
    qc.ry(-theta / 2, target)
    qc.cx(control, target)


def _crx(qc: QuantumCircuit, theta: float, control: int, target: int) -> None:
    """Controlled RX = H(target) CRZ(theta) H(target)."""
    qc.h(target)
    qc.rz(theta / 2, target)
    qc.cx(control, target)
    qc.rz(-theta / 2, target)
    qc.cx(control, target)
    qc.h(target)


def _single_excitation_basis(qc: QuantumCircuit, inverse: bool) -> None:
    """Rotate the |01>,|10> subspace by ±pi/4; fix |00>,|11>."""
    qc.cx(0, 1)
    _cry(qc, math.pi / 2 if inverse else -math.pi / 2, 1, 0)
    qc.cx(0, 1)


def preparation_circuit() -> QuantumCircuit:
    """Deterministically prepare (|00>+|01>+|10>)/sqrt(3) from |00>."""
    qc = QuantumCircuit(2, name="m1_prepare")
    qc.ry(2 * math.asin(1 / math.sqrt(3)), 1)
    qc.x(1)  # Turn control-on-zero into control-on-one.
    _cry(qc, math.pi / 2, 1, 0)
    qc.x(1)
    return qc


def phase_circuit(gamma: float) -> QuantumCircuit:
    """Implement exp(-i gamma diag(4,1,2,0)) with P and CX gates."""
    qc = QuantumCircuit(2, name="m1_phase")
    # E = 4 - 2*b1 - 3*b0 + b1*b0 on all four basis states.
    qc.global_phase = -4 * gamma
    qc.p(2 * gamma, 1)
    qc.p(3 * gamma, 0)
    # CP(-gamma) decomposed into three P and two CX gates.
    qc.p(-gamma / 2, 1)
    qc.cx(1, 0)
    qc.p(gamma / 2, 0)
    qc.cx(1, 0)
    qc.p(-gamma / 2, 0)
    return qc


def mixer_circuit(beta: float) -> QuantumCircuit:
    """Exact star-adjacency mixer from controlled one-qubit rotations.

    B maps |01> to (|01>+|10>)/sqrt(2), leaving |00>,|11> fixed.
    B * C * B^dagger couples |00> to that bright state at sqrt(2)*beta.
    The dark state and |11> are unchanged.
    """
    qc = QuantumCircuit(2, name="m1_mixer")
    _single_excitation_basis(qc, inverse=True)  # B^dagger first.
    qc.x(1)  # Zero-control on q1.
    _crx(qc, 2 * math.sqrt(2) * beta, 1, 0)
    qc.x(1)
    _single_excitation_basis(qc, inverse=False)  # B last.
    return qc


def full_circuit(gamma: float, beta: float, measure: bool = False) -> QuantumCircuit:
    """Preparation, phase, mixer, then optional qj->cj measurement."""
    qc = QuantumCircuit(2, 2 if measure else 0, name="m1_p1")
    qc.compose(preparation_circuit(), inplace=True)
    qc.compose(phase_circuit(gamma), inplace=True)
    qc.compose(mixer_circuit(beta), inplace=True)
    if measure:
        qc.measure(0, 0)
        qc.measure(1, 1)
    return qc


def counts_key_to_canonical(raw_key: str, register_order: str = "c1c0") -> str:
    """Convert this circuit's one-register counts key to written b1b0.

    Any other provider/register layout needs its own explicit adapter.
    """
    if register_order != "c1c0":
        raise ValueError("INVALID_BIT_ORDER: expected this circuit's c1c0 manifest")
    if len(raw_key) != 2:
        raise ValueError("INVALID_BIT_LENGTH: expected two count bits")
    if any(bit not in "01" for bit in raw_key):
        raise ValueError("INVALID_CODEWORD: count key must be binary")
    return raw_key


def statevector_index_to_canonical(index: int) -> str:
    if type(index) is not int or not 0 <= index < 4:
        raise ValueError("INVALID_BIT_LENGTH: statevector index out of range")
    return format(index, "02b")
