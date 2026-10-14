"""Task 30B: Deterministic Fixture Generator and Oracle Validator.

Strictly adheres to frozen experiments/task30a/protocol.md (v1.0.0-canonical).
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.task29b.offline import build, candidates, energy, oracle

PROTOCOL_PATH = ROOT / "experiments/task30a/protocol.md"
EXPECTED_PROTOCOL_SHA256 = "68d93c3b4bd80d0e28bc75c1d6dd9537b81df465edce936aa8b385e75258faa4"
MOD = (1 << 31) - 1

FIXTURES_DIR = ROOT / "fixtures/task30b"
EXPERIMENTS_DIR = ROOT / "experiments/task30b"


def verify_protocol_integrity() -> str:
    content = PROTOCOL_PATH.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    if digest != EXPECTED_PROTOCOL_SHA256:
        raise ValueError(
            f"Protocol hash mismatch! Expected {EXPECTED_PROTOCOL_SHA256}, got {digest}"
        )
    return digest


def seed_for(s: int, a: int) -> int:
    return (20271015 + 10000 * (s - 1) + 7919 * a) % MOD


def generate_candidate_problem(s: int, a: int) -> tuple[int, dict, int]:
    seed = seed_for(s, a)
    rng = random.Random(seed)

    # 1. J
    j_len = rng.randint(3, 4)
    jobs = [f"J{i+1}" for i in range(j_len)]

    # 2. M
    m_len = rng.randint(2, 3)
    machines = [f"M{i+1}" for i in range(m_len)]

    # 3. H
    H = rng.randint(8, 12)

    # 4. T
    T = rng.randint(max(4, H - 4), H - 1)

    # 5. release
    release_times = {j: rng.randint(0, max(0, T - 4)) for j in jobs}

    # 6. due
    due_dates = {j: rng.randint(release_times[j] + 2, H) for j in jobs}

    # 7. eligibility and proc times
    job_eligibility = {}
    processing_times = {}
    for j in jobs:
        k_j = rng.randint(2, m_len)
        E_j = sorted(rng.sample(machines, k_j))
        job_eligibility[j] = E_j
        processing_times[j] = {}
        for m in E_j:
            p_val = rng.randint(2, min(4, max(2, T - release_times[j])))
            processing_times[j][m] = p_val

    # 8. calendars
    machine_calendars = {}
    for m in machines:
        available = [[0, H]]
        n_maint = rng.randint(0, 1)
        if n_maint == 1:
            d_m = rng.randint(1, 2)
            s_m = rng.randint(1, H - d_m - 1)
            maint = [[s_m, s_m + d_m]]
        else:
            maint = []
        machine_calendars[m] = {"available": available, "maintenance": maint}

    problem = {
        "problem_id": f"fixture_{s:02d}",
        "problem_type": "parallel_machine_scheduling",
        "jobs": jobs,
        "machines": machines,
        "processing_times": processing_times,
        "job_eligibility": job_eligibility,
        "release_times": release_times,
        "due_dates": due_dates,
        "machine_calendars": machine_calendars,
        "horizon": H,
        "time_unit": "minute",
    }
    return seed, problem, T


def canonical_dumps(obj: dict) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def run_generation() -> dict:
    protocol_sha = verify_protocol_integrity()

    audit_log = []
    manifest = {
        "protocol_version": "v1.0.0-canonical",
        "protocol_sha256": protocol_sha,
        "total_slots": 12,
        "slots_accepted": 0,
        "slots_shortfall": 0,
        "fixtures": {},
    }
    manifest_sha256 = {}

    for s in range(1, 13):
        tier = 1 if s <= 4 else (2 if s <= 8 else 3)
        slot_accepted = False

        for a in range(100):
            seed, problem, T = generate_candidate_problem(s, a)
            vars_list = candidates(problem, T)
            n = len(vars_list)

            # Check 1: Qubit bound
            if n > 18:
                audit_log.append({
                    "slot": s,
                    "tier": tier,
                    "attempt": a,
                    "seed": seed,
                    "status": "REJECTED",
                    "reason": "REJECT_QUBIT_BOUND_EXCEEDED",
                    "metrics": {"n_qubits": n},
                })
                continue

            # Check 2: Minimum 2 candidates per job
            if any(len([v for v in vars_list if v[0] == j]) < 2 for j in problem["jobs"]):
                audit_log.append({
                    "slot": s,
                    "tier": tier,
                    "attempt": a,
                    "seed": seed,
                    "status": "REJECTED",
                    "reason": "REJECT_UNDERCONSTRAINED_SINGLE_CANDIDATE",
                    "metrics": {"n_qubits": n},
                })
                continue

            # Check 3: Combinations bound
            comb = 1
            for j in problem["jobs"]:
                comb *= len([v for v in vars_list if v[0] == j])
            if comb > 200000:
                audit_log.append({
                    "slot": s,
                    "tier": tier,
                    "attempt": a,
                    "seed": seed,
                    "status": "REJECTED",
                    "reason": "REJECT_ORACLE_COMBINATIONS_EXCEEDED",
                    "metrics": {"n_qubits": n, "combinations": comb},
                })
                continue

            # Check 4: Oracle feasibility
            indep = oracle(problem, T, vars_list)
            n_feas = len(indep["feasible_masks"])

            target_match = False
            if tier == 1 and n_feas == 1:
                target_match = True
            elif tier == 2 and 2 <= n_feas <= 5:
                target_match = True
            elif tier == 3 and 6 <= n_feas <= 20:
                target_match = True

            if not target_match:
                audit_log.append({
                    "slot": s,
                    "tier": tier,
                    "attempt": a,
                    "seed": seed,
                    "status": "REJECTED",
                    "reason": "REJECT_N_FEAS_OUT_OF_TIER",
                    "metrics": {"n_qubits": n, "combinations": comb, "n_feas": n_feas},
                })
                continue

            # Check 5: Strict QUBO vs Oracle set equality
            model = build(problem, T)
            z = (np.arange(1 << n)[:, None] >> np.arange(n)) & 1
            energies = model["constant"] + z @ np.array(model["linear"])
            for (i, k), coeff in model["quadratic"].items():
                energies += coeff * (z[:, i] * z[:, k])
            zero_masks = {int(mask) for mask in np.flatnonzero(energies == 0)}

            if zero_masks != indep["feasible_masks"]:
                audit_log.append({
                    "slot": s,
                    "tier": tier,
                    "attempt": a,
                    "seed": seed,
                    "status": "REJECTED",
                    "reason": "REJECT_QUBO_ORACLE_MISMATCH",
                    "metrics": {
                        "n_qubits": n,
                        "combinations": comb,
                        "n_feas_oracle": n_feas,
                        "n_feas_qubo": len(zero_masks),
                    },
                })
                continue

            # Accepted!
            slot_accepted = True
            audit_log.append({
                "slot": s,
                "tier": tier,
                "attempt": a,
                "seed": seed,
                "status": "ACCEPTED",
                "fixture_id": problem["problem_id"],
                "metrics": {
                    "n_qubits": n,
                    "combinations": comb,
                    "n_feas": n_feas,
                    "qubo_zero_energy_count": len(zero_masks),
                    "threshold_T": T,
                },
            })

            # Save fixture canonical.json
            fixture_id = problem["problem_id"]
            fixture_dir = FIXTURES_DIR / fixture_id
            fixture_dir.mkdir(parents=True, exist_ok=True)
            canonical_path = fixture_dir / "canonical.json"

            # Clean output JSON (formatted with indentation 2 for human readability)
            raw_text = json.dumps(problem, ensure_ascii=False, indent=2) + "\n"
            canonical_path.write_text(raw_text, encoding="utf-8")

            # Compute hashes
            file_bytes = canonical_path.read_bytes()
            file_sha = hashlib.sha256(file_bytes).hexdigest()
            canon_bytes = canonical_dumps(problem)
            canon_sha = hashlib.sha256(canon_bytes).hexdigest()

            manifest_sha256[fixture_id] = {
                "canonical_sha256": canon_sha,
                "files": {
                    "canonical.json": file_sha,
                },
            }

            manifest["fixtures"][fixture_id] = {
                "slot": s,
                "tier": tier,
                "attempt": a,
                "seed": seed,
                "problem_id": fixture_id,
                "n_jobs": len(problem["jobs"]),
                "n_machines": len(problem["machines"]),
                "horizon": problem["horizon"],
                "threshold_T": T,
                "n_qubits": n,
                "one_hot_states": comb,
                "n_feas": n_feas,
                "file_sha256": file_sha,
                "canonical_sha256": canon_sha,
                "oracle_qubo_equality": True,
            }
            manifest["slots_accepted"] += 1
            break

        if not slot_accepted:
            manifest["slots_shortfall"] += 1
            manifest["fixtures"][f"slot_{s:02d}"] = {
                "slot": s,
                "tier": tier,
                "status": "SHORTFALL_REPORTED",
                "attempts_exhausted": 100,
            }
            audit_log.append({
                "slot": s,
                "tier": tier,
                "status": "SHORTFALL_REPORTED",
                "attempts_exhausted": 100,
            })

    # Save artifacts
    (EXPERIMENTS_DIR / "generator_audit.json").write_text(
        json.dumps(audit_log, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (EXPERIMENTS_DIR / "fixture_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (FIXTURES_DIR / "sha256.json").write_text(
        json.dumps(manifest_sha256, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    return manifest


if __name__ == "__main__":
    result = run_generation()
    print(f"Generation complete: {result['slots_accepted']}/12 accepted, {result['slots_shortfall']} shortfall.")
