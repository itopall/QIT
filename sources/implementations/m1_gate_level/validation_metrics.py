"""Numerically stable, global-phase-aware comparison metrics."""

from __future__ import annotations

import numpy as np


def state_distance(gate: np.ndarray, reference: np.ndarray) -> float:
    overlap = np.vdot(reference, gate)
    phase = np.angle(overlap) if abs(overlap) else 0.0
    return float(np.linalg.norm(gate - np.exp(1j * phase) * reference))


def operator_distance_upper_bound(gate: np.ndarray, reference: np.ndarray) -> float:
    """Spectral-norm upper bound on min_global_phase distance.

    The single phase is fitted to the complete four-dimensional operator by
    its trace overlap. A bound below the accepted limit proves d_op passes.
    """
    overlap = np.trace(reference.conj().T @ gate)
    phase = np.angle(overlap) if abs(overlap) else 0.0
    return float(np.linalg.norm(gate - np.exp(1j * phase) * reference, ord=2))


def leakage(state: np.ndarray) -> float:
    return float(abs(state[3]) ** 2)


def total_variation(gate: np.ndarray, reference: np.ndarray) -> float:
    return float(0.5 * np.sum(np.abs(np.abs(gate) ** 2 - np.abs(reference) ** 2)))


def complex_vector_json(state: np.ndarray) -> list[list[float]]:
    return [[float(value.real), float(value.imag)] for value in state]
