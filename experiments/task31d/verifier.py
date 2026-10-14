"""Task 31D: Scientific Pre-Execution Verifier.

Implements rigorous, non-consuming checks for:
- Candidate structures and qubit bounds (n <= 18, |candidates(j)| >= 2)
- One-hot state space size N_onehot = product(|candidates(j)|)
- QUBO zero-energy set equality against independent oracle (0 FP, 0 FN)
- Fixed parameter locking: p=1, gamma=5pi/8, beta=15pi/8
- Zero statevector simulation is performed during verification.
"""

from __future__ import annotations

import itertools
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.task29b.offline import build, candidates, energy, oracle

FROZEN_GAMMA = 5 * math.pi / 8
FROZEN_BETA = 15 * math.pi / 8
FROZEN_P = 1
MAX_QUBIT_BOUND = 18
MIN_CANDIDATES_PER_JOB = 2


class ScientificVerificationError(RuntimeError):
    """Raised when scientific parameters or problem structures fail verification."""
    pass


def verify_scientific_configuration(gamma: float, beta: float, p: int) -> None:
    """Verify that quantum parameters match frozen protocol specifications exactly."""
    if p != FROZEN_P:
        raise ScientificVerificationError(f"Frozen QAOA depth must be p={FROZEN_P}, got p={p}")
    if abs(gamma - FROZEN_GAMMA) > 1e-12:
        raise ScientificVerificationError(f"Frozen gamma must be 5*pi/8 ({FROZEN_GAMMA}), got {gamma}")
    if abs(beta - FROZEN_BETA) > 1e-12:
        raise ScientificVerificationError(f"Frozen beta must be 15*pi/8 ({FROZEN_BETA}), got {beta}")


def verify_fixture_structure(problem: dict[str, Any], threshold_T: int) -> dict[str, Any]:
    """Verify combinatorial structure, candidate groups, and qubit bounds without statevector evaluation."""
    cand_list = candidates(problem, threshold_T)
    n_qubits = len(cand_list)

    if n_qubits > MAX_QUBIT_BOUND:
        raise ScientificVerificationError(
            f"Qubit bound exceeded for {problem.get('problem_id')}: {n_qubits} > {MAX_QUBIT_BOUND}"
        )

    model = build(problem, threshold_T)
    grp_indices = [
        tuple(i for i, row in enumerate(model["variables"]) if row[0] == job)
        for job in problem["jobs"]
    ]
    grp_lens = [len(g) for g in grp_indices]

    for j, gl in zip(problem["jobs"], grp_lens):
        if gl < MIN_CANDIDATES_PER_JOB:
            raise ScientificVerificationError(
                f"Trivial candidate count for job {j} in {problem.get('problem_id')}: {gl} < {MIN_CANDIDATES_PER_JOB}"
            )

    # Combinatorial one-hot states
    onehot_masks = sorted(
        sum(1 << i for i in choice)
        for choice in itertools.product(*grp_indices)
    )
    n_onehot = len(onehot_masks)
    expected_onehot = math.prod(grp_lens)
    if n_onehot != expected_onehot:
        raise ScientificVerificationError(
            f"One-hot count mismatch: {n_onehot} != product({grp_lens})={expected_onehot}"
        )

    # Independent classical oracle verification
    indep = oracle(problem, threshold_T, cand_list)
    oracle_feasible_masks = indep["feasible_masks"]
    n_feas = len(oracle_feasible_masks)

    # QUBO zero-energy set equality verification
    z = (np.arange(1 << n_qubits)[:, None] >> np.arange(n_qubits)) & 1
    energies = model["constant"] + z @ np.array(model["linear"])
    for (i, k), coeff in model["quadratic"].items():
        energies += coeff * (z[:, i] * z[:, k])
    qubo_zero_masks = {int(mask) for mask in np.flatnonzero(energies == 0)}

    if qubo_zero_masks != oracle_feasible_masks:
        fp = len(qubo_zero_masks - oracle_feasible_masks)
        fn = len(oracle_feasible_masks - qubo_zero_masks)
        raise ScientificVerificationError(
            f"QUBO ground state set equality failed for {problem.get('problem_id')}: "
            f"false_positives={fp}, false_negatives={fn}"
        )

    p_uniform = n_feas / n_onehot

    return {
        "n_qubits": n_qubits,
        "mixer_groups": grp_indices,
        "group_lengths": grp_lens,
        "n_onehot": n_onehot,
        "n_feas": n_feas,
        "p_uniform": p_uniform,
        "feasible_masks": oracle_feasible_masks,
        "onehot_masks": set(onehot_masks),
        "qubo_model": model,
        "energies": energies,
    }
