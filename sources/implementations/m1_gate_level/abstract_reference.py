"""Independent accepted-matrix reference; imports no gate synthesis code."""

from __future__ import annotations

import math

import numpy as np
from scipy.linalg import expm


BASIS = ("00", "01", "10", "11")
H_M = np.array(
    [[0, 1, 1, 0], [1, 0, 0, 0], [1, 0, 0, 0], [0, 0, 0, 0]],
    dtype=np.complex128,
)
H_C = np.diag(np.array([4, 1, 2, 0], dtype=np.complex128))
INITIAL = np.array([1, 1, 1, 0], dtype=np.complex128) / math.sqrt(3)
P_F = np.diag(np.array([1, 1, 1, 0], dtype=np.complex128))


def mixer_matrix(beta: float) -> np.ndarray:
    """Abstract reference from the Hamiltonian matrix exponential."""
    return expm(-1j * beta * H_M)


def mixer_closed_form(beta: float) -> np.ndarray:
    """Independent numerical self-check from the accepted cubic identity."""
    angle = math.sqrt(2) * beta
    return (
        np.eye(4, dtype=np.complex128)
        - 1j * math.sin(angle) / math.sqrt(2) * H_M
        + (math.cos(angle) - 1) / 2 * (H_M @ H_M)
    )


def phase_matrix(gamma: float) -> np.ndarray:
    return expm(-1j * gamma * H_C)


def phase_diagonal(gamma: float) -> np.ndarray:
    return np.diag(np.exp(-1j * gamma * np.array([4, 1, 2, 0])))


def full_state(gamma: float, beta: float) -> np.ndarray:
    return mixer_matrix(beta) @ phase_matrix(gamma) @ INITIAL
