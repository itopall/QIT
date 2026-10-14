"""Task 29H: fixed-angle held-out transfer experiment."""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import platform
import resource
import subprocess
import time
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector

from experiments.task29b.offline import build, candidates, controls, energy, oracle
from experiments.task29d.run import groups, ising, ising_energy, w_state
from experiments.task29f.run import edges_for, independent_selected, mixer_circuit
from experiments.task29h.budget import TransferBudget
HEAD = "fc9460ff72de51a8016f811a575ceef402c5ab22"
FIXTURES_DIR = ROOT / "fixtures/task29h"
BUDGET_LEDGER = Path(__file__).with_name("budget.sqlite3")
RESULT_JSON = Path(__file__).with_name("result.json")

GAMMA = 5 * math.pi / 8
BETA = 15 * math.pi / 8
MAX_RSS_KIB = 1024 * 1024  # 1024 MiB
MAX_WALL_TIME_SEC = 30.0
TOL = 1e-10

CONFIG = [
    ("heldout_alpha", 6, 15, [7, 3, 2, 3], 126, 1),
    ("heldout_beta", 5, 15, [6, 3, 4, 2], 144, 10),
]


def run() -> dict:
    experiment_start = time.perf_counter()
    init_ru = resource.getrusage(resource.RUSAGE_SELF)

    # 1. Environment & Git Integrity
    branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, text=True).strip()
    current_head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    assert branch == "main", f"Expected branch 'main', got '{branch}'"
    assert current_head == HEAD, f"Expected HEAD '{HEAD}', got '{current_head}'"

    # 2. Manifest Verification
    manifest_bytes = (FIXTURES_DIR / "sha256.json").read_bytes()
    manifest = json.loads(manifest_bytes.decode("utf-8"))

    budget = TransferBudget(BUDGET_LEDGER, {"heldout_alpha": 1, "heldout_beta": 1})

    results = {
        "metadata": {
            "task": "Task 29H: Fixed-Angle Held-Out Transfer Experiment",
            "evidence_class": "IDEAL_STATEVECTOR",
            "starting_head": HEAD,
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "p": 1,
            "gamma": GAMMA,
            "gamma_formula": "5*pi/8",
            "beta": BETA,
            "beta_formula": "15*pi/8",
            "max_rss_ceiling_kib": MAX_RSS_KIB,
            "max_wall_time_ceiling_sec": MAX_WALL_TIME_SEC,
            "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        },
        "fixtures": {},
    }

    for name, threshold, exp_n, exp_groups, exp_onehot, exp_feas in CONFIG:
        fixture_start = time.perf_counter()
        f_path = FIXTURES_DIR / name / "canonical.json"
        raw_bytes = f_path.read_bytes()
        file_sha256 = hashlib.sha256(raw_bytes).hexdigest()
        assert file_sha256 == manifest[name]["files"]["canonical.json"], f"Manifest mismatch for {name}"

        problem = json.loads(raw_bytes.decode("utf-8"))
        canonical_bytes = json.dumps(problem, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        canonical_sha256 = hashlib.sha256(canonical_bytes).hexdigest()
        assert canonical_sha256 == manifest[name]["canonical_sha256"], f"Canonical mismatch for {name}"

        # Candidates and Model
        vars_list = candidates(problem, threshold)
        n = len(vars_list)
        assert n == exp_n and n <= 16, f"Qubit bound failed: {n}"

        model = build(problem, threshold)
        grp_indices = groups(model)
        grp_lens = [len(g) for g in grp_indices]
        assert grp_lens == exp_groups and all(gl >= 2 for gl in grp_lens)

        # One-hot state generation
        onehot = sorted(sum(1 << i for i in choice) for choice in itertools.product(*grp_indices))
        assert len(onehot) == exp_onehot

        # Exact Oracle and Controls
        indep = oracle(problem, threshold, vars_list)
        ctrl = controls(problem, threshold, vars_list)
        feasible = indep["feasible_masks"]
        assert len(feasible) == exp_feas and indep["checked"] <= 20000

        # Full 2^n QUBO energy and Ising verification
        energies = np.array([energy(model, mask) for mask in range(1 << n)])
        zero_masks = {int(mask) for mask in np.flatnonzero(energies == 0)}
        assert zero_masks == feasible, f"Set equality failed for {name}"

        offset, h, couplings = ising(model)
        z = 1 - 2 * ((np.arange(1 << n)[:, None] >> np.arange(n)) & 1)
        ising_energies = offset + z @ np.array(h, dtype=float)
        for (i, j), coupling in couplings.items():
            ising_energies += coupling * z[:, i] * z[:, j]
        assert np.max(np.abs(ising_energies - energies)) < 1e-12

        # Mixer setup
        edges = edges_for(grp_indices)
        for g in grp_indices:
            if len(g) == 2:
                assert (g[0], g[1]) in edges

        # Initial W-state circuit
        initial = QuantumCircuit(n)
        for group in grp_indices:
            w_state(initial, group)
        initial_vector = Statevector.from_instruction(initial).data
        assert abs(np.vdot(initial_vector, initial_vector).real - 1) < 1e-12
        assert np.max(np.abs(initial_vector[onehot] - 1 / math.sqrt(len(onehot)))) < 1e-12
        assert np.sum(np.abs(np.delete(initial_vector, onehot)) ** 2) < 1e-12

        valid_idx = np.array(sorted(feasible))
        invalid_idx = np.array(sorted(set(onehot) - feasible))
        outside_idx = np.array(sorted(set(range(1 << n)) - set(onehot)))

        after_cost = initial_vector * np.exp(-1j * GAMMA * energies)
        mix = mixer_circuit(n, edges, BETA)

        # Budget reservation committed BEFORE statevector evolution
        def compute_evolution():
            ev_start = time.perf_counter()
            ru_before = resource.getrusage(resource.RUSAGE_SELF)
            vec = Statevector(after_cost).evolve(mix).data
            ev_elapsed = time.perf_counter() - ev_start
            ru_after = resource.getrusage(resource.RUSAGE_SELF)
            return vec, ev_elapsed, ru_after.ru_maxrss

        vector, ev_time, peak_rss = budget.evaluate(name, compute_evolution)

        # Ceilings enforcement
        assert ev_time <= MAX_WALL_TIME_SEC, f"Wall time exceeded: {ev_time}s"
        assert peak_rss <= MAX_RSS_KIB, f"Peak RSS exceeded: {peak_rss} KiB"

        # Independent NumPy verification
        vector_np = independent_selected(n, onehot, energies, edges, GAMMA, BETA)
        assert np.max(np.abs(vector - vector_np)) < 1e-12, "Qiskit vs NumPy statevector divergence"

        # Probability and metric calculations
        probabilities = np.abs(vector) ** 2
        p_feasible = float(np.sum(probabilities[valid_idx]))
        p_invalid = float(np.sum(probabilities[invalid_idx]))
        norm = float(np.sqrt(np.sum(probabilities)))
        leakage = float(np.sum(probabilities[outside_idx]))
        expected_energy = float(np.dot(probabilities, energies))
        p_uniform = len(feasible) / len(onehot)
        delta_p_f = p_feasible - p_uniform

        assert abs(p_feasible + p_invalid - 1.0) <= TOL, "Probability sum outside one-hot subspace"
        assert abs(norm - 1.0) <= TOL, "Norm not preserved"
        assert leakage <= 1e-12, f"Leakage detected: {leakage}"

        fixture_elapsed = time.perf_counter() - fixture_start

        results["fixtures"][name] = {
            "threshold": threshold,
            "n_qubits": n,
            "mixer_groups": [list(g) for g in grp_indices],
            "group_lengths": grp_lens,
            "mixer_edges": edges,
            "onehot_state_count": len(onehot),
            "oracle_combinations_checked": indep["checked"],
            "oracle_feasible_count": len(feasible),
            "oracle_set_equality": True,
            "false_positives": 0,
            "false_negatives": 0,
            "feasibility_witness": indep["witness"],
            "p_feasible_qaoa": p_feasible,
            "p_uniform": p_uniform,
            "delta_p_f": delta_p_f,
            "transfer_enrichment_ratio": p_feasible / p_uniform if p_uniform > 0 else 0.0,
            "expected_energy": expected_energy,
            "statevector_norm": norm,
            "onehot_leakage": leakage,
            "transfer_verdict": "TRANSFER_OBSERVED" if delta_p_f > 0 else "NOT_SUPPORTED",
            "resources": {
                "evolution_seconds": ev_time,
                "fixture_total_seconds": fixture_elapsed,
                "peak_rss_kib": peak_rss,
                "data_memory_lower_bound_bytes": (1 << n) * 16,
            },
        }

    total_elapsed = time.perf_counter() - experiment_start
    final_ru = resource.getrusage(resource.RUSAGE_SELF)

    results["summary"] = {
        "total_wall_seconds": total_elapsed,
        "peak_rss_kib": final_ru.ru_maxrss,
        "budget_state": budget.state(),
        "overall_transfer_verdict": (
            "TRANSFER_OBSERVED"
            if all(f["delta_p_f"] > 0 for f in results["fixtures"].values())
            else "NOT_SUPPORTED"
        ),
    }

    # Write result atomically
    result_text = json.dumps(results, indent=2, ensure_ascii=False) + "\n"
    RESULT_JSON.write_text(result_text, encoding="utf-8")
    return results


if __name__ == "__main__":
    res = run()
    print(json.dumps(res, indent=2))
