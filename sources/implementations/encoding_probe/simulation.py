"""Simulation and validation module for encoding probe.

Supports:
- CLASSICAL_EXACT exhaustive verification
- IDEAL_STATEVECTOR exact probability distribution
- IDEAL_SHOTS Aer simulation with multi-seed statistics
"""

from __future__ import annotations

import itertools
import math
from typing import Dict, List, Optional, Tuple

import numpy as np
from qiskit import QuantumCircuit
from qiskit.circuit.library import PauliEvolutionGate
from qiskit.quantum_info import Statevector
from qiskit_aer import AerSimulator

from compact_binary import (
    build_compact_binary_circuit,
    build_compact_binary_hamiltonian,
    decode_compact_binary_bitstring,
)
from fixture import (
    COST_MATRIX,
    OPTIONS,
    P_CAP,
    P_STRUCT,
    RESOURCES,
    enumerate_all_assignments,
    evaluate_assignment,
)
from one_hot import (
    build_one_hot_circuit,
    build_one_hot_hamiltonian,
    decode_one_hot_bitstring,
)


def verify_classical_quantum_exact_agreement(
    p_cap: float = P_CAP,
    p_struct: float = P_STRUCT,
) -> dict:
    """Check that quantum Hamiltonian eigenvalues match classical evaluation exactly."""
    H_cb_total, _, _ = build_compact_binary_hamiltonian(p_cap=p_cap)
    diag_cb = H_cb_total.to_matrix().diagonal().real

    H_oh_total, _, _, _ = build_one_hot_hamiltonian(p_cap=p_cap, p_struct=p_struct)
    diag_oh = H_oh_total.to_matrix().diagonal().real

    cb_opts = [(0, 0), (0, 1), (1, 0), (1, 1)]
    oh_blocks = [(1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)]

    cb_mismatches = 0
    oh_mismatches = 0
    cross_mismatches = 0
    max_cb_diff = 0.0
    max_oh_diff = 0.0

    checked_assignments = 0

    for c0, c1, c2 in itertools.product(range(4), repeat=3):
        assignment = (OPTIONS[c0], OPTIONS[c1], OPTIONS[c2])
        classical_res = evaluate_assignment(assignment, p_cap=p_cap)
        checked_assignments += 1

        # CB index: |q5 q4 q3 q2 q1 q0>
        b0 = cb_opts[c0]  # (q1, q0)
        b1 = cb_opts[c1]  # (q3, q2)
        b2 = cb_opts[c2]  # (q5, q4)
        cb_bits = [b0[1], b0[0], b1[1], b1[0], b2[1], b2[0]]
        cb_idx = sum(b * (1 << i) for i, b in enumerate(cb_bits))

        cb_val = diag_cb[cb_idx]
        diff_cb = abs(cb_val - classical_res.penalized_cost)
        if diff_cb > max_cb_diff:
            max_cb_diff = diff_cb
        if diff_cb > 1e-6:
            cb_mismatches += 1

        # OH index: |q11 ... q0>
        v0 = oh_blocks[c0]
        v1 = oh_blocks[c1]
        v2 = oh_blocks[c2]
        oh_bits = list(v0) + list(v1) + list(v2)
        oh_idx = sum(b * (1 << i) for i, b in enumerate(oh_bits))

        oh_val = diag_oh[oh_idx]
        diff_oh = abs(oh_val - classical_res.penalized_cost)
        if diff_oh > max_oh_diff:
            max_oh_diff = diff_oh
        if diff_oh > 1e-6:
            oh_mismatches += 1

        if abs(cb_val - oh_val) > 1e-6:
            cross_mismatches += 1

    # Also verify that all 4032 non-one-hot states in OH have structural penalty >= P_STRUCT
    invalid_oh_checked = 0
    invalid_oh_violations = 0
    for idx in range(4096):
        # convert idx to 12 bits
        bits = [(idx >> i) & 1 for i in range(12)]
        t0_sum = sum(bits[0:4])
        t1_sum = sum(bits[4:8])
        t2_sum = sum(bits[8:12])
        if t0_sum != 1 or t1_sum != 1 or t2_sum != 1:
            invalid_oh_checked += 1
            # Structural penalty term alone should be >= P_STRUCT
            # raw cost is at least 0, capacity >= 0
            # so diag_oh[idx] should be >= P_STRUCT
            if diag_oh[idx] < p_struct - 1e-6:
                invalid_oh_violations += 1

    return {
        "checked_valid_assignments": checked_assignments,
        "cb_mismatches": cb_mismatches,
        "oh_mismatches": oh_mismatches,
        "cross_mismatches": cross_mismatches,
        "max_cb_diff": float(max_cb_diff),
        "max_oh_diff": float(max_oh_diff),
        "invalid_oh_states_checked": invalid_oh_checked,
        "invalid_oh_violations": invalid_oh_violations,
        "passed": (
            cb_mismatches == 0
            and oh_mismatches == 0
            and cross_mismatches == 0
            and invalid_oh_violations == 0
        ),
    }


def evaluate_statevector_metrics(
    gamma: float,
    beta: float,
    p_cap: float = P_CAP,
    p_struct: float = P_STRUCT,
) -> dict:
    """Evaluate IDEAL_STATEVECTOR probability distributions for both encodings."""
    # 1. Compact Binary
    qc_cb = build_compact_binary_circuit(gamma=gamma, beta=beta, p_cap=p_cap, include_measurement=False)
    sv_cb = Statevector.from_instruction(qc_cb)
    probs_cb = sv_cb.probabilities_dict()

    cb_feas_prob = 0.0
    cb_infeas_prob = 0.0
    cb_opt_prob = 0.0

    for bitstr, p in probs_cb.items():
        assignment = decode_compact_binary_bitstring(bitstr)
        eval_res = evaluate_assignment(assignment, p_cap=p_cap)
        if eval_res.is_feasible:
            cb_feas_prob += p
            if assignment == ("R1", "R2", "R3"):
                cb_opt_prob += p
        else:
            cb_infeas_prob += p

    # 2. One-Hot
    qc_oh = build_one_hot_circuit(gamma=gamma, beta=beta, p_cap=p_cap, p_struct=p_struct, include_measurement=False)
    sv_oh = Statevector.from_instruction(qc_oh)
    probs_oh = sv_oh.probabilities_dict()

    oh_struct_invalid_prob = 0.0
    oh_infeas_prob = 0.0
    oh_feas_prob = 0.0
    oh_opt_prob = 0.0

    for bitstr, p in probs_oh.items():
        assignment = decode_one_hot_bitstring(bitstr)
        if assignment is None:
            oh_struct_invalid_prob += p
        else:
            eval_res = evaluate_assignment(assignment, p_cap=p_cap)
            if eval_res.is_feasible:
                oh_feas_prob += p
                if assignment == ("R1", "R2", "R3"):
                    oh_opt_prob += p
            else:
                oh_infeas_prob += p

    return {
        "evidence_class": "IDEAL_STATEVECTOR",
        "gamma": gamma,
        "beta": beta,
        "compact_binary": {
            "structural_invalid_prob": 0.0,
            "capacity_infeasible_prob": float(cb_infeas_prob),
            "feasible_prob": float(cb_feas_prob),
            "optimum_prob": float(cb_opt_prob),
        },
        "one_hot": {
            "structural_invalid_prob": float(oh_struct_invalid_prob),
            "capacity_infeasible_prob": float(oh_infeas_prob),
            "feasible_prob": float(oh_feas_prob),
            "optimum_prob": float(oh_opt_prob),
            "conditional_feasible_given_valid": float(oh_feas_prob / (oh_feas_prob + oh_infeas_prob)) if (oh_feas_prob + oh_infeas_prob) > 0 else 0.0,
        },
    }


def evaluate_shots_metrics(
    gamma: float,
    beta: float,
    seeds: List[int],
    shots_per_seed: int = 1024,
    p_cap: float = P_CAP,
    p_struct: float = P_STRUCT,
) -> dict:
    """Evaluate IDEAL_SHOTS empirical distribution using AerSimulator across seeds."""
    sim = AerSimulator()

    qc_cb = build_compact_binary_circuit(gamma=gamma, beta=beta, p_cap=p_cap, include_measurement=True).decompose()
    qc_oh = build_one_hot_circuit(gamma=gamma, beta=beta, p_cap=p_cap, p_struct=p_struct, include_measurement=True).decompose()

    cb_total_shots = 0
    cb_total_feas = 0
    cb_total_infeas = 0
    cb_total_opt = 0

    oh_total_shots = 0
    oh_total_struct_invalid = 0
    oh_total_infeas = 0
    oh_total_feas = 0
    oh_total_opt = 0

    for seed in seeds:
        # CB run
        res_cb = sim.run(qc_cb, shots=shots_per_seed, seed_simulator=seed).result()
        counts_cb = res_cb.get_counts()
        for bitstr, cnt in counts_cb.items():
            cb_total_shots += cnt
            a = decode_compact_binary_bitstring(bitstr)
            eval_res = evaluate_assignment(a, p_cap=p_cap)
            if eval_res.is_feasible:
                cb_total_feas += cnt
                if a == ("R1", "R2", "R3"):
                    cb_total_opt += cnt
            else:
                cb_total_infeas += cnt

        # OH run
        res_oh = sim.run(qc_oh, shots=shots_per_seed, seed_simulator=seed).result()
        counts_oh = res_oh.get_counts()
        for bitstr, cnt in counts_oh.items():
            oh_total_shots += cnt
            a = decode_one_hot_bitstring(bitstr)
            if a is None:
                oh_total_struct_invalid += cnt
            else:
                eval_res = evaluate_assignment(a, p_cap=p_cap)
                if eval_res.is_feasible:
                    oh_total_feas += cnt
                    if a == ("R1", "R2", "R3"):
                        oh_total_opt += cnt
                else:
                    oh_total_infeas += cnt

    return {
        "evidence_class": "IDEAL_SHOTS",
        "gamma": gamma,
        "beta": beta,
        "num_seeds": len(seeds),
        "shots_per_seed": shots_per_seed,
        "total_shots": cb_total_shots,
        "compact_binary": {
            "total_shots": cb_total_shots,
            "structural_invalid_count": 0,
            "structural_invalid_prob": 0.0,
            "capacity_infeasible_count": cb_total_infeas,
            "capacity_infeasible_prob": cb_total_infeas / cb_total_shots,
            "feasible_count": cb_total_feas,
            "feasible_prob": cb_total_feas / cb_total_shots,
            "optimum_count": cb_total_opt,
            "optimum_prob": cb_total_opt / cb_total_shots,
        },
        "one_hot": {
            "total_shots": oh_total_shots,
            "structural_invalid_count": oh_total_struct_invalid,
            "structural_invalid_prob": oh_total_struct_invalid / oh_total_shots,
            "capacity_infeasible_count": oh_total_infeas,
            "capacity_infeasible_prob": oh_total_infeas / oh_total_shots,
            "feasible_count": oh_total_feas,
            "feasible_prob": oh_total_feas / oh_total_shots,
            "optimum_count": oh_total_opt,
            "optimum_prob": oh_total_opt / oh_total_shots,
            "conditional_feasible_given_valid": (
                oh_total_feas / (oh_total_feas + oh_total_infeas)
                if (oh_total_feas + oh_total_infeas) > 0
                else 0.0
            ),
        },
    }
