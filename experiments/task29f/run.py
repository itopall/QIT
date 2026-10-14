"""Task 29F: frozen 16 x 16 ideal XY-QAOA landscape, no shots."""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import platform
import subprocess
import time
from pathlib import Path

import numpy as np
import qiskit
import qiskit_aer
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector

from experiments.task29b.offline import FIXTURES, build, controls, energy, oracle
from experiments.task29d.run import groups, ising, w_state
from experiments.task29f.budget import GridBudget


ROOT = Path(__file__).resolve().parents[2]
HEAD = "2d8a15fe78df4b3b98491fb35387389c1edc4060"
FIXTURE_SHA256 = "aec7e3ea0af04f85cd95606e63b92a43a437a849176499ab29bbdf6a19b5c5da"
TOL = 1e-10
PRIOR_FAILED_GRID_EVALUATIONS = 2  # Initial gamma=0 assertion failed at (k,l)=(0,1).
GRID_BUDGET = 256
HISTORICAL_GRID_EVALUATIONS = 258  # 2 failed-run + 256 retained; immutable protocol debt.
BUDGET_LEDGER = Path(__file__).with_name("budget.sqlite3")


def edges_for(groups_):
    return [(group[k], group[(k + 1) % len(group)])
            for group in groups_ for k in range(len(group) if len(group) > 2 else 1)]


def mixer_circuit(n, edges, beta):
    circuit = QuantumCircuit(n)
    for i, j in edges:
        circuit.rxx(beta, i, j)
        circuit.ryy(beta, i, j)
    return circuit


def independent_selected(n, onehot_masks, energies, edges, gamma, beta):
    """Independent NumPy calculation: direct phase and explicit XY pair rotations."""
    vector = np.zeros(1 << n, dtype=complex)
    vector[onehot_masks] = 1 / math.sqrt(len(onehot_masks))
    vector *= np.exp(-1j * gamma * energies)
    c, s = math.cos(beta), -1j * math.sin(beta)
    for i, j in edges:
        next_vector = vector.copy()
        bit_i, bit_j = 1 << i, 1 << j
        for mask in range(1 << n):
            if mask & bit_i and not mask & bit_j:
                partner = mask ^ bit_i ^ bit_j
                a, b = vector[mask], vector[partner]
                next_vector[mask] = c * a + s * b
                next_vector[partner] = s * a + c * b
        vector = next_vector
    return vector


def evaluate():
    start = time.perf_counter()
    assert subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT,
                                   text=True).strip() == "main"
    assert subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                   text=True).strip() == HEAD
    fixture_path = FIXTURES / "base" / "canonical.json"
    raw = fixture_path.read_bytes()
    manifest = json.loads((FIXTURES / "sha256.json").read_text())
    digest = hashlib.sha256(raw).hexdigest()
    assert digest == FIXTURE_SHA256 == manifest["base"]["files"]["canonical.json"]
    canonical_digest = hashlib.sha256(json.dumps(json.loads(raw), sort_keys=True,
        separators=(",", ":")).encode()).hexdigest()
    assert canonical_digest == manifest["base"]["canonical_sha256"]
    problem = json.loads(raw)
    model = build(problem, 10)
    n = len(model["variables"])
    group_indices = groups(model)
    assert n == 11 and list(map(len, group_indices)) == [3, 2, 3, 3]
    onehot = sorted(sum(1 << i for i in choice)
                    for choice in itertools.product(*group_indices))
    independent = oracle(problem, 10, model["variables"])
    backtracking = controls(problem, 10, model["variables"])
    feasible = independent["feasible_masks"]
    assert len(onehot) == 54 and len(feasible) == independent["feasible"] == 24
    assert independent["checked"] == 4860 and backtracking["backtracking_feasible"]
    energies = np.array([energy(model, mask) for mask in range(1 << n)])
    assert {int(mask) for mask in np.flatnonzero(energies == 0)} == feasible
    assert set(energies[onehot]) == {0, 1}
    offset, h, couplings = ising(model)
    z = 1 - 2 * ((np.arange(1 << n)[:, None] >> np.arange(n)) & 1)
    ising_energies = offset + z @ np.array(h, dtype=float)
    for (i, j), coupling in couplings.items():
        ising_energies += coupling * z[:, i] * z[:, j]
    assert np.max(np.abs(ising_energies - energies)) < 1e-12
    initial = QuantumCircuit(n)
    for group in group_indices:
        w_state(initial, group)
    initial_vector = Statevector.from_instruction(initial).data
    assert abs(np.vdot(initial_vector, initial_vector).real - 1) < 1e-12
    assert np.max(np.abs(initial_vector[onehot] - 1 / math.sqrt(54))) < 1e-12
    assert np.sum(np.abs(np.delete(initial_vector, onehot)) ** 2) < 1e-12
    edges = edges_for(group_indices)
    assert edges == [(0, 1), (1, 2), (2, 0), (3, 4), (5, 6), (6, 7),
                     (7, 5), (8, 9), (9, 10), (10, 8)]
    mixers = [mixer_circuit(n, edges, l * math.pi / 8) for l in range(16)]
    valid_idx = np.array(sorted(feasible))
    invalid_idx = np.array(sorted(set(onehot) - feasible))
    outside_idx = np.array(sorted(set(range(1 << n)) - set(onehot)))
    budget = GridBudget(BUDGET_LEDGER, GRID_BUDGET, HISTORICAL_GRID_EVALUATIONS)
    rows = []
    for k in range(16):
        gamma = k * math.pi / 8
        after_cost = initial_vector * np.exp(-1j * gamma * energies)
        for l, mix in enumerate(mixers):
            point_start = time.perf_counter()
            vector = budget.evaluate(lambda: Statevector(after_cost).evolve(mix).data)
            probabilities = np.abs(vector) ** 2
            pf = float(np.sum(probabilities[valid_idx]))
            pi = float(np.sum(probabilities[invalid_idx]))
            norm = float(np.sqrt(np.sum(probabilities)))
            leakage = float(np.sum(probabilities[outside_idx]))
            expected_energy = float(np.dot(probabilities, energies))
            assert abs(pf + pi - 1) <= TOL
            assert abs(expected_energy - (1 - pf)) <= TOL
            assert abs(norm - 1) <= TOL
            assert leakage <= 1e-12
            if l == 0:
                assert abs(pf - 24 / 54) <= TOL
            rows.append({"k": k, "l": l, "gamma": gamma, "beta": l * math.pi / 8,
                         "p_feasible": pf, "p_invalid": pi, "expected_energy": expected_energy,
                         "statevector_norm": norm, "onehot_leakage": leakage,
                         "compute_seconds": time.perf_counter() - point_start})
    assert len(rows) == 256
    maximum = max(row["p_feasible"] for row in rows)
    # Floating point equivalents are treated as ties at the validation tolerance.
    tied = [row for row in rows if maximum - row["p_feasible"] <= TOL]
    selected = min(tied, key=lambda row: (row["gamma"], row["beta"]))
    selected_vector = independent_selected(n, onehot, energies, edges,
                                            selected["gamma"], selected["beta"])
    selected_probabilities = np.abs(selected_vector) ** 2
    second_pf = float(np.sum(selected_probabilities[valid_idx]))
    second_energy = float(np.dot(selected_probabilities, energies))
    second_norm = float(np.sqrt(np.sum(selected_probabilities)))
    second_leakage = float(np.sum(selected_probabilities[outside_idx]))
    assert abs(second_pf - selected["p_feasible"]) <= TOL
    assert abs(second_energy - selected["expected_energy"]) <= TOL
    assert abs(second_norm - selected["statevector_norm"]) <= TOL
    assert abs(second_leakage - selected["onehot_leakage"]) <= TOL
    frozen = json.loads((ROOT / "experiments/task29d/result.json").read_text())
    assert frozen["qaoa"]["valid"] == 403 and frozen["qaoa"]["invalid"] == 3693
    assert frozen["provenance"]["fixture_sha256"] == digest
    baseline = 24 / 54
    shot_rate = 403 / 4096
    return {
        "scope": "Task 29F; IDEAL_STATEVECTOR; base; T=10; p=1; 16x16 fixed grid",
        "provenance": {"head": HEAD, "branch": "main", "fixture_file_sha256": digest,
                       "fixture_canonical_sha256": canonical_digest,
                       "fixture_manifest_sha256": hashlib.sha256((FIXTURES / "sha256.json").read_bytes()).hexdigest(),
                       "task29d_result_sha256": hashlib.sha256((ROOT / "experiments/task29d/result.json").read_bytes()).hexdigest(),
                       "python": platform.python_version(), "qiskit": qiskit.__version__,
                       "qiskit_aer": qiskit_aer.__version__, "numpy": np.__version__,
                       "grid_command": "python3 -m experiments.task29f.run",
                       "grid_command_exit_code": 0,
                       "simulator": "qiskit.quantum_info.Statevector; local ideal"},
        "model": {"logical_qubits": n, "onehot_states": len(onehot), "valid_states": len(feasible),
                  "invalid_states": len(invalid_idx), "ring_edges": edges,
                  "bit_order": "mask bit i = q_i; displayed rightmost bit = q0",
                  "cost": "exp(-i gamma E), E from unchanged Task 29B QUBO/Task 29D Ising",
                  "mixer": "ordered RXX(beta), RYY(beta) per edge; W initial state",
                  "oracle_combinations": independent["checked"],
                  "backtracking_feasible": backtracking["backtracking_feasible"],
                  "backtracking_nodes": backtracking["backtracking_nodes"],
                  "energy_equivalence_max_error": float(np.max(np.abs(ising_energies - energies)))},
        "grid": {"k_values": list(range(16)), "l_values": list(range(16)),
                 "angle_formula": "gamma=k*pi/8, beta=l*pi/8", "evaluations": 256,
                 "tie_rule": "maximum P_F; values within 1e-10 are numerical ties; smallest (gamma,beta)",
                 "tied_points": len(tied), "points": rows},
        "selected": selected,
        "independent_selected": {"method": "NumPy direct cost phase and explicit XY two-amplitude rotations",
                                 "evaluations": 1, "p_feasible": second_pf,
                                 "expected_energy": second_energy, "statevector_norm": second_norm,
                                 "onehot_leakage": second_leakage,
                                 "p_feasible_difference": second_pf - selected["p_feasible"]},
        "controls": {"uniform_onehot_theoretical": baseline,
                     "task29d_frozen_shots": "403/4096", "task29d_frozen_rate": shot_rate,
                     "selected_minus_uniform": selected["p_feasible"] - baseline,
                     "selected_minus_task29d_shot_rate": selected["p_feasible"] - shot_rate,
                     "beta_zero_max_p_error": max(abs(row["p_feasible"] - baseline) for row in rows if row["l"] == 0),
                     "gamma_zero_line": [{"l": row["l"], "beta": row["beta"],
                                           "p_feasible": row["p_feasible"]}
                                          for row in rows if row["k"] == 0]},
        "invariants": {"max_partition_error": max(abs(row["p_feasible"] + row["p_invalid"] - 1) for row in rows),
                       "max_energy_error": max(abs(row["expected_energy"] - (1-row["p_feasible"])) for row in rows),
                       "max_norm_error": max(abs(row["statevector_norm"] - 1) for row in rows),
                       "max_onehot_leakage": max(row["onehot_leakage"] for row in rows)},
        "resources": {"retained_grid_evaluations": 256,
                      "prior_failed_grid_evaluations": PRIOR_FAILED_GRID_EVALUATIONS,
                      "total_grid_evaluations": 256 + PRIOR_FAILED_GRID_EVALUATIONS,
                      "grid_budget_compliant": False,
                      "independent_selected_evaluations": 1,
                      "shots": 0, "qpu": False, "paid_service": False,
                      "wall_seconds": time.perf_counter() - start,
                      "sum_grid_compute_seconds": sum(row["compute_seconds"] for row in rows)},
        "technical_verdict": "REWORK",
        "research_outcome": "IMPROVED" if selected["p_feasible"] > shot_rate + TOL else "NOT IMPROVED",
    }


def main():
    path = Path(__file__).with_name("result.json")
    path.write_text(json.dumps(evaluate(), indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
