"""Task 30D: Controlled Ideal QAOA Transfer Experiment.

Executes fixed-angle (p=1, gamma=5pi/8, beta=15pi/8) feasible-subspace XY-QAOA
on the 10 frozen Task 30B fixtures under fail-closed SQLite budget control.
Adheres strictly to experiments/task30a/protocol.md and subsequent addenda.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import platform
import resource
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import qiskit
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.task29b.offline import build, candidates, energy, oracle
from experiments.task29d.run import ising, w_state
from experiments.task29f.run import edges_for, mixer_circuit, independent_selected

PROTOCOL_PATH = ROOT / "experiments/task30a/protocol.md"
SHORTFALL_ADDENDUM_PATH = ROOT / "experiments/task30a/shortfall_addendum_v1.md"
RANDOMIZED_SEARCH_ADDENDUM_PATH = ROOT / "experiments/task30a/randomized_search_addendum_v1.md"
FIXTURES_MANIFEST_PATH = ROOT / "fixtures/task30b/sha256.json"
FIXTURE_MANIFEST_30B = ROOT / "experiments/task30b/fixture_manifest.json"
OUTPUT_DIR = ROOT / "experiments/task30d"
BUDGET_LEDGER_PATH = OUTPUT_DIR / "budget.sqlite3"

GAMMA = 5 * math.pi / 8
BETA = 15 * math.pi / 8
MAX_RSS_KIB = 1024 * 1024  # 1024 MiB
MAX_WALL_TIME_SEC = 30.0
TOL = 1e-10

EXPECTED_HASHES = {
    "protocol.md": "68d93c3b4bd80d0e28bc75c1d6dd9537b81df465edce936aa8b385e75258faa4",
    "shortfall_addendum_v1.md": "18939daf1b51816e6be97bd4af865ce57196052edf40b85203545a930f9ccf4f",
    "randomized_search_addendum_v1.md": "2798981c54afcfd651b865f4dc4a0c25196e1ef418fa60fd1a7055b27225239d",
}

AUTHORIZED_FIXTURES = [
    "fixture_01",
    "fixture_04",
    "fixture_05",
    "fixture_06",
    "fixture_07",
    "fixture_08",
    "fixture_09",
    "fixture_10",
    "fixture_11",
    "fixture_12",
]


class TransferBudgetExceeded(RuntimeError):
    pass


class TransferBudget:
    """Persistent, fail-closed transfer evaluation budget for Task 30D."""

    def __init__(self, path: Path, fixture_limits: dict[str, int] | None = None):
        self.path = path
        self.fixture_limits = fixture_limits or {fix_id: 1 for fix_id in AUTHORIZED_FIXTURES}

    def evaluate(self, fixture: str, compute):
        """Reserve one evaluation durably for `fixture` before calling compute.

        A failed compute still consumes its reservation. SQLite's write lock keeps
        concurrent processes from admitting evaluations against the same count.
        """
        limit = self.fixture_limits.get(fixture)
        if limit is None:
            raise ValueError(f"Unknown fixture '{fixture}'")
        with sqlite3.connect(self.path) as connection:
            connection.execute("PRAGMA synchronous=FULL")
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS budget "
                "(fixture TEXT PRIMARY KEY, used INTEGER NOT NULL, limit_count INTEGER NOT NULL)"
            )
            row = connection.execute(
                "SELECT used, limit_count FROM budget WHERE fixture = ?", (fixture,)
            ).fetchone()
            if row is None:
                row = (0, limit)
                connection.execute("INSERT INTO budget VALUES (?, 0, ?)", (fixture, limit))
            if row[1] != limit:
                raise ValueError(f"Budget limit in ledger ({row[1]}) differs from current limit ({limit})")
            if row[0] >= limit:
                raise TransferBudgetExceeded(
                    f"Transfer budget exhausted for {fixture}: {row[0]}/{limit} evaluations"
                )
            connection.execute("UPDATE budget SET used = used + 1 WHERE fixture = ?", (fixture,))
            connection.commit()
        return compute()

    def state(self) -> dict[str, dict[str, int]]:
        with sqlite3.connect(self.path) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS budget "
                "(fixture TEXT PRIMARY KEY, used INTEGER NOT NULL, limit_count INTEGER NOT NULL)"
            )
            rows = connection.execute("SELECT fixture, used, limit_count FROM budget").fetchall()
            return {r[0]: {"used": r[1], "limit": r[2]} for r in rows}


def verify_integrity() -> dict[str, str]:
    """Verify SHA-256 hashes of protocol documents and all 10 canonical fixtures."""
    digests = {}
    for filename, expected_hash in EXPECTED_HASHES.items():
        if filename == "protocol.md":
            path = PROTOCOL_PATH
        elif filename == "shortfall_addendum_v1.md":
            path = SHORTFALL_ADDENDUM_PATH
        else:
            path = RANDOMIZED_SEARCH_ADDENDUM_PATH
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected_hash:
            raise ValueError(f"Hash mismatch on {filename}: expected {expected_hash}, got {actual}")
        digests[filename] = actual

    fixtures_manifest = json.loads(FIXTURES_MANIFEST_PATH.read_text(encoding="utf-8"))
    for fix_id in AUTHORIZED_FIXTURES:
        if fix_id not in fixtures_manifest:
            raise ValueError(f"Fixture {fix_id} missing from {FIXTURES_MANIFEST_PATH}")
        expected_file_hash = fixtures_manifest[fix_id]["files"]["canonical.json"]
        expected_canonical_hash = fixtures_manifest[fix_id]["canonical_sha256"]

        file_bytes = (ROOT / "fixtures/task30b" / fix_id / "canonical.json").read_bytes()
        actual_file_hash = hashlib.sha256(file_bytes).hexdigest()
        if actual_file_hash != expected_file_hash:
            raise ValueError(f"Fixture {fix_id} file hash mismatch: expected {expected_file_hash}, got {actual_file_hash}")

        obj = json.loads(file_bytes.decode("utf-8"))
        canonical_bytes = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        actual_canonical_hash = hashlib.sha256(canonical_bytes).hexdigest()
        if actual_canonical_hash != expected_canonical_hash:
            raise ValueError(f"Fixture {fix_id} canonical hash mismatch: expected {expected_canonical_hash}, got {actual_canonical_hash}")
        digests[f"{fix_id}_canonical_sha256"] = actual_canonical_hash

    return digests


def run_transfer() -> dict:
    """Execute Task 30D controlled ideal QAOA transfer on all 10 fixtures."""
    experiment_start = time.perf_counter()
    init_ru = resource.getrusage(resource.RUSAGE_SELF)

    print("Verifying protocol and fixture integrity...")
    integrity_hashes = verify_integrity()
    print("Integrity verified: all hashes match canonical references.")

    branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, text=True).strip()
    current_head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    assert branch == "main", f"Expected branch 'main', got '{branch}'"

    # Initialize isolated Task 30D budget ledger
    budget = TransferBudget(BUDGET_LEDGER_PATH, {fix_id: 1 for fix_id in AUTHORIZED_FIXTURES})

    manifest_30b = json.loads(FIXTURE_MANIFEST_30B.read_text(encoding="utf-8"))
    fixtures_meta = manifest_30b["fixtures"]

    results = {
        "metadata": {
            "task": "Task 30D: Controlled Ideal QAOA Transfer Experiment",
            "evidence_class": "IDEAL_STATEVECTOR",
            "starting_head": current_head,
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "qiskit_version": qiskit.__version__,
            "p": 1,
            "gamma": GAMMA,
            "gamma_formula": "5*pi/8",
            "beta": BETA,
            "beta_formula": "15*pi/8",
            "max_rss_ceiling_kib": MAX_RSS_KIB,
            "max_wall_time_ceiling_sec": MAX_WALL_TIME_SEC,
            "integrity_hashes": integrity_hashes,
        },
        "fixtures": {},
        "summary": {},
    }

    for fix_id in AUTHORIZED_FIXTURES:
        fixture_start = time.perf_counter()
        meta = fixtures_meta[fix_id]
        slot = meta["slot"]
        tier = meta["tier"]
        threshold = meta["threshold_T"]
        exp_n = meta["n_qubits"]
        exp_feas = meta["n_feas"]
        exp_onehot = meta["one_hot_states"]

        prob_path = ROOT / "fixtures/task30b" / fix_id / "canonical.json"
        problem = json.loads(prob_path.read_text(encoding="utf-8"))

        print(f"\nProcessing {fix_id} (Slot {slot}, Tier {tier}, T={threshold}, Qubits={exp_n})...")

        # 1. Variables and Model
        vars_list = candidates(problem, threshold)
        n = len(vars_list)
        assert n == exp_n and n <= 18, f"Qubit bound failed: {n} > 18"

        model = build(problem, threshold)
        grp_indices = [
            tuple(i for i, row in enumerate(model["variables"]) if row[0] == job)
            for job in problem["jobs"]
        ]
        grp_lens = [len(g) for g in grp_indices]
        assert all(gl >= 2 for gl in grp_lens), f"Group with <2 candidates in {fix_id}"

        # 2. One-hot states and Exact Oracle
        onehot = sorted(sum(1 << i for i in choice) for choice in itertools.product(*grp_indices))
        assert len(onehot) == exp_onehot, f"Onehot state count mismatch: {len(onehot)} vs {exp_onehot}"

        indep = oracle(problem, threshold, vars_list)
        feasible = indep["feasible_masks"]
        assert len(feasible) == exp_feas, f"Feasible count mismatch: {len(feasible)} vs {exp_feas}"

        # 3. QUBO energies and Ising verification
        energies = np.array([energy(model, mask) for mask in range(1 << n)])
        zero_masks = {int(mask) for mask in np.flatnonzero(energies == 0)}
        assert zero_masks == feasible, f"Set equality failed for {fix_id}"

        offset, h, couplings = ising(model)
        z = 1 - 2 * ((np.arange(1 << n)[:, None] >> np.arange(n)) & 1)
        ising_energies = offset + z @ np.array(h, dtype=float)
        for (i, j), coupling in couplings.items():
            ising_energies += coupling * z[:, i] * z[:, j]
        assert np.max(np.abs(ising_energies - energies)) < 1e-12, f"Ising energy mismatch for {fix_id}"

        # 4. Mixer edges
        edges = edges_for(grp_indices)

        # 5. Initial W-state circuit
        initial = QuantumCircuit(n)
        for group in grp_indices:
            w_state(initial, group)
        initial_vector = Statevector.from_instruction(initial).data
        assert abs(np.vdot(initial_vector, initial_vector).real - 1) < 1e-12, f"Initial norm not 1 for {fix_id}"
        assert np.max(np.abs(initial_vector[onehot] - 1 / math.sqrt(len(onehot)))) < 1e-12, f"Initial onehot amplitudes mismatch for {fix_id}"
        assert np.sum(np.abs(np.delete(initial_vector, onehot)) ** 2) < 1e-12, f"Initial leakage for {fix_id}"

        valid_idx = np.array(sorted(feasible))
        invalid_idx = np.array(sorted(set(onehot) - feasible))
        outside_idx = np.array(sorted(set(range(1 << n)) - set(onehot)))

        after_cost = initial_vector * np.exp(-1j * GAMMA * energies)
        mix = mixer_circuit(n, edges, BETA)

        # 6. Fail-closed budget reservation BEFORE statevector evolution
        print(f"  Attempting fail-closed budget reservation for {fix_id}...")
        def compute_evolution():
            ev_start = time.perf_counter()
            vec = Statevector(after_cost).evolve(mix).data
            ev_elapsed = time.perf_counter() - ev_start
            ru_after = resource.getrusage(resource.RUSAGE_SELF)
            return vec, ev_elapsed, ru_after.ru_maxrss

        vector, ev_time, peak_rss = budget.evaluate(fix_id, compute_evolution)
        print(f"  Evaluation completed in {ev_time:.3f}s (Peak RSS: {peak_rss} KiB).")

        # Ceilings enforcement
        assert ev_time <= MAX_WALL_TIME_SEC, f"Wall time exceeded: {ev_time}s"
        assert peak_rss <= MAX_RSS_KIB, f"Peak RSS exceeded: {peak_rss} KiB"

        # 7. Independent NumPy verification (same parameter state, no second budget draw)
        vector_np = independent_selected(n, onehot, energies, edges, GAMMA, BETA)
        np_divergence = float(np.max(np.abs(vector - vector_np)))
        assert np_divergence < 1e-12, f"Qiskit vs NumPy statevector divergence: {np_divergence}"

        # 8. Probability and metric calculations
        probabilities = np.abs(vector) ** 2
        p_feasible = float(np.sum(probabilities[valid_idx]))
        p_invalid = float(np.sum(probabilities[invalid_idx]))
        norm = float(np.sqrt(np.sum(probabilities)))
        leakage = float(np.sum(probabilities[outside_idx]))
        expected_energy = float(np.dot(probabilities, energies))
        p_uniform = len(feasible) / len(onehot)
        delta_p_f = p_feasible - p_uniform
        enrichment_ratio = p_feasible / p_uniform if p_uniform > 0 else 0.0

        assert abs(p_feasible + p_invalid - 1.0) <= TOL, "Probability sum outside one-hot subspace"
        assert abs(norm - 1.0) <= TOL, "Norm not preserved"
        assert leakage <= 1e-12, f"Leakage detected: {leakage}"

        fixture_elapsed = time.perf_counter() - fixture_start
        transfer_sign = "POSITIVE" if delta_p_f > 0 else ("ZERO" if delta_p_f == 0 else "NEGATIVE")

        print(f"  Result: P_F={p_feasible:.6f}, P_unif={p_uniform:.6f}, ΔP_F={delta_p_f:+.6f} ({transfer_sign}), Ratio={enrichment_ratio:.3f}x")

        results["fixtures"][fix_id] = {
            "slot": slot,
            "tier": tier,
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
            "transfer_sign": transfer_sign,
            "transfer_enrichment_ratio": enrichment_ratio,
            "expected_energy": expected_energy,
            "statevector_norm": norm,
            "onehot_leakage": leakage,
            "qiskit_numpy_max_divergence": np_divergence,
            "qaoa_evolution_wall_time_sec": ev_time,
            "fixture_total_wall_time_sec": fixture_elapsed,
            "peak_rss_kib": peak_rss,
            "budget_spent": 1,
            "budget_limit": 1,
        }

    total_experiment_time = time.perf_counter() - experiment_start

    # Summary statistics
    deltas = [f["delta_p_f"] for f in results["fixtures"].values()]
    positive_count = sum(1 for d in deltas if d > 0)
    negative_count = sum(1 for d in deltas if d < 0)
    zero_count = sum(1 for d in deltas if d == 0)

    results["summary"] = {
        "total_fixtures": len(AUTHORIZED_FIXTURES),
        "total_qaoa_evaluations": len(AUTHORIZED_FIXTURES),
        "evaluations_per_fixture_limit": 1,
        "total_experiment_wall_time_sec": total_experiment_time,
        "positive_transfer_count": positive_count,
        "negative_transfer_count": negative_count,
        "zero_transfer_count": zero_count,
        "mean_delta_p_f": float(np.mean(deltas)),
        "median_delta_p_f": float(np.median(deltas)),
        "min_delta_p_f": float(np.min(deltas)),
        "max_delta_p_f": float(np.max(deltas)),
        "budget_ledger_state": budget.state(),
    }

    out_file = OUTPUT_DIR / "transfer_results.json"
    out_file.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nAll 10 transfer evaluations successfully completed.")
    print(f"Results written to {out_file} (Total time: {total_experiment_time:.2f}s)")
    return results


if __name__ == "__main__":
    run_transfer()
