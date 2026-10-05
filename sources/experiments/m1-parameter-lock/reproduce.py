"""Reproduce the M1 benchmark 25-point parameter evaluation and parameter lock."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np

# Locate canonical implementation directory
ROOT = Path(__file__).resolve().parent
IMPL_DIR = ROOT.parent.parent / "implementations" / "m1_gate_level"
sys.path.insert(0, str(IMPL_DIR))

import abstract_reference
import gate_circuits
import validation_metrics
from qiskit.quantum_info import Statevector

# Pinned inputs
CONFIG_CANONICAL_DIGEST = "1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16"
INSTANCE_DIGEST = "4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed"
QC_SPEC_DIGEST = "ef0ea84601929a3031c8baf8d8fd05a2adfa12e3447db8a739e30cd045a72f08"
ABSTRACT_REF_DIGEST = "060f66c37642eabff5a7841538289b11db1f0f10dab30c162259c26274f3e281"

# 25-point Cartesian grid
GAMMAS = [
    ("0", 0.0),
    ("pi/4", math.pi / 4),
    ("pi/2", math.pi / 2),
    ("pi", math.pi),
    ("3*pi/2", 3 * math.pi / 2),
]

BETAS = [
    ("0", 0.0),
    ("pi/(4*sqrt(2))", math.pi / (4 * math.sqrt(2))),
    ("pi/(2*sqrt(2))", math.pi / (2 * math.sqrt(2))),
    ("pi/sqrt(2)", math.pi / math.sqrt(2)),
    ("3*pi/(2*sqrt(2))", 3 * math.pi / (2 * math.sqrt(2))),
]


def canonical_bytes(data: object) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def run():
    table = []
    idx = 0
    for g_i, (g_sym, g_val) in enumerate(GAMMAS):
        for b_i, (b_sym, b_val) in enumerate(BETAS):
            psi = abstract_reference.full_state(g_val, b_val)
            probs = np.abs(psi) ** 2
            p00, p01, p10, p11 = float(probs[0]), float(probs[1]), float(probs[2]), float(probs[3])

            # Self checks
            assert abs((p00 + p01 + p10 + p11) - 1.0) < 1e-12
            assert abs(p11) < 1e-12
            p_feas = p00 + p01 + p10
            assert abs(p_feas - 1.0) < 1e-12
            exp_obj = float((4 * p00 + 1 * p01 + 2 * p10) / p_feas)

            row = {
                "grid_index": idx,
                "gamma_index": g_i,
                "beta_index": b_i,
                "gamma_symbolic": g_sym,
                "gamma_radians": float(g_val),
                "beta_symbolic": b_sym,
                "beta_radians": float(b_val),
                "probabilities": {
                    "00": p00,
                    "01": p01,
                    "10": p10,
                    "11": p11,
                },
                "p_feasible": p_feas,
                "p_improving": p01,
                "p_optimum": p01,
                "expected_feasible_objective": exp_obj,
            }
            table.append(row)
            idx += 1

    table_digest = hashlib.sha256(canonical_bytes(table)).hexdigest()

    # Selection rule: maximize P(01), tolerance 1e-12, tie-break: min gamma_index then min beta_index
    max_p01 = max(r["p_optimum"] for r in table)
    candidates = [r for r in table if abs(r["p_optimum"] - max_p01) <= 1e-12]
    winner = min(candidates, key=lambda r: (r["gamma_index"], r["beta_index"]))

    # Gate-level cross-check
    qc = gate_circuits.full_circuit(winner["gamma_radians"], winner["beta_radians"], measure=False)
    sv = Statevector.from_instruction(qc)
    psi_gate = np.array([sv.data[i] for i in range(4)], dtype=np.complex128)
    psi_abs = abstract_reference.full_state(winner["gamma_radians"], winner["beta_radians"])

    d_state = validation_metrics.state_distance(psi_gate, psi_abs)
    tv = validation_metrics.total_variation(psi_gate, psi_abs)
    gate_p01 = float(abs(sv.data[1]) ** 2)
    p_diff = abs(winner["p_optimum"] - gate_p01)

    print("CONFIG_CANONICAL_DIGEST", CONFIG_CANONICAL_DIGEST)
    print("INSTANCE_DIGEST", INSTANCE_DIGEST)
    print("QC_SPEC_DIGEST", QC_SPEC_DIGEST)
    print("ABSTRACT_REF_DIGEST", ABSTRACT_REF_DIGEST)
    print("TABLE_DIGEST", table_digest)
    print("EVALUATED_POINTS", len(table))
    print("MAX_P01", f"{max_p01:.16f}")
    print("TIED_CANDIDATE_COUNT", len(candidates))
    print("SELECTED_GRID_INDEX", winner["grid_index"])
    print("SELECTED_GAMMA", winner["gamma_symbolic"], f"{winner['gamma_radians']:.16f}")
    print("SELECTED_BETA", winner["beta_symbolic"], f"{winner['beta_radians']:.16f}")
    print("SELECTED_P_OPTIMUM", f"{winner['p_optimum']:.16f}")
    print("SELECTED_P_FEASIBLE", f"{winner['p_feasible']:.16f}")
    print("SELECTED_EXP_OBJ", f"{winner['expected_feasible_objective']:.16f}")
    print("CROSS_CHECK_D_STATE", f"{d_state:.2e}")
    print("CROSS_CHECK_TV", f"{tv:.2e}")
    print("CROSS_CHECK_P_DIFF", f"{p_diff:.2e}")

    # Verify parameter_lock.json if present
    lock_file = ROOT / "parameter_lock.json"
    if lock_file.exists():
        with open(lock_file) as f:
            lock_data = json.load(f)
        lock_bytes = canonical_bytes(lock_data)
        lock_digest = hashlib.sha256(lock_bytes).hexdigest()
        assert lock_data["provenance"]["table_digest"] == table_digest
        print("PARAMETER_LOCK_DIGEST", lock_digest)

    print("STATUS", "SUCCESS_PARAMETER_LOCKED")


if __name__ == "__main__":
    run()
