"""Task 31B: Deterministic Fixture Generator and Oracle Validator.

Strictly adheres to frozen Task 31A protocol (experiments/task31a/).
Zero QAOA evaluations.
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

from experiments.task29b.offline import build, candidates, oracle

TASK31A_DIR = ROOT / "experiments/task31a"
EXPECTED_DIGESTS = {
    "preregistration.md": "617b5ccebf80793ad44eb42d806091a8b2ec987bde59360bb1021a90a15c80de",
    "statistical_analysis_plan.md": "d0b95a3b125893f6ebcdc0d277630e0fc9e86084a9e8f2dc2a67f7f1cc4074fc",
    "fixture_design.md": "363f99b84c362ada76a9c41628798e9834ce6b8c0745d19c8170f2e60a9f273f",
    "resource_budget.md": "d688c1083e80e36484c541a23c206bfbb8ed7c359a2d4ece21b5bd32057e832f",
}

MOD = (1 << 31) - 1

FIXTURES_DIR = ROOT / "fixtures/task31b"
EXPERIMENTS_DIR = ROOT / "experiments/task31b"


def verify_task31a_integrity() -> dict[str, str]:
    digests = {}
    for filename, expected in EXPECTED_DIGESTS.items():
        path = TASK31A_DIR / filename
        if not path.exists():
            raise FileNotFoundError(f"Missing protocol file: {path}")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != expected:
            raise ValueError(f"Hash mismatch for {filename}! Expected {expected}, got {digest}")
        digests[filename] = digest
    return digests


def seed_for(s: int, a: int) -> int:
    return (20271101 + 20000 * (s - 1) + 7919 * a) % MOD


def generate_candidate_problem(s: int, a: int) -> tuple[int, dict, int]:
    seed = seed_for(s, a)
    rng = random.Random(seed)

    # 1. J
    jobs = ["J1", "J2", "J3"]

    # 2. M
    machines = ["M1", "M2"]

    # 3. H
    H = rng.randint(7, 10)

    # 4. T
    T = rng.randint(max(4, H - 3), H - 1)

    # 5. release
    release_times = {j: rng.randint(0, max(0, T - 3)) for j in jobs}

    # 6. due
    due_dates = {j: rng.randint(release_times[j] + 2, H) for j in jobs}

    # 7. eligibility and processing times
    job_eligibility = {j: ["M1", "M2"] for j in jobs}
    processing_times = {}
    for j in jobs:
        processing_times[j] = {}
        for m in ["M1", "M2"]:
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
    protocol_digests = verify_task31a_integrity()

    audit_log = []
    manifest = {
        "protocol_version": "v1.0.0-task31a-canonical",
        "protocol_digests": protocol_digests,
        "total_slots": 32,
        "slots_accepted": 0,
        "slots_shortfall": 0,
        "group_a_accepted": 0,
        "group_b_accepted": 0,
        "fixtures": {},
    }
    manifest_sha256 = {}

    accepted_problems = []

    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENTS_DIR.mkdir(parents=True, exist_ok=True)

    for s in range(1, 33):
        group = "A" if s <= 16 else "B"
        slot_accepted = False

        for a in range(500):
            seed, problem, T = generate_candidate_problem(s, a)
            vars_list = candidates(problem, T)
            n = len(vars_list)

            # Gate C1: Qubit bound
            if n > 18:
                audit_log.append({
                    "slot": s,
                    "group": group,
                    "attempt": a,
                    "seed": seed,
                    "status": "REJECTED",
                    "reason": "REJECT_QUBIT_BOUND_EXCEEDED",
                    "metrics": {"n_qubits": n},
                })
                continue

            # Gate C2: Non-triviality
            if any(len([v for v in vars_list if v[0] == j]) < 2 for j in problem["jobs"]):
                audit_log.append({
                    "slot": s,
                    "group": group,
                    "attempt": a,
                    "seed": seed,
                    "status": "REJECTED",
                    "reason": "REJECT_TRIVIAL_CANDIDATE",
                    "metrics": {"n_qubits": n},
                })
                continue

            # Gate C3: Combinations bound
            comb = 1
            for j in problem["jobs"]:
                comb *= len([v for v in vars_list if v[0] == j])
            if comb > 200000:
                audit_log.append({
                    "slot": s,
                    "group": group,
                    "attempt": a,
                    "seed": seed,
                    "status": "REJECTED",
                    "reason": "REJECT_COMBINATION_CEILING_EXCEEDED",
                    "metrics": {"n_qubits": n, "combinations": comb},
                })
                continue

            # Gate C4: Duplicate rejection
            is_dup = False
            for prev in accepted_problems:
                p_prev = prev["problem"]
                if (
                    p_prev["processing_times"] == problem["processing_times"]
                    and p_prev["release_times"] == problem["release_times"]
                    and p_prev["machine_calendars"] == problem["machine_calendars"]
                    and prev["T"] == T
                ):
                    is_dup = True
                    break
            if is_dup:
                audit_log.append({
                    "slot": s,
                    "group": group,
                    "attempt": a,
                    "seed": seed,
                    "status": "REJECTED",
                    "reason": "REJECT_DUPLICATE_INSTANCE",
                    "metrics": {"n_qubits": n, "combinations": comb},
                })
                continue

            # Gate C5: Independent Oracle feasibility check
            indep = oracle(problem, T, vars_list)
            n_feas = len(indep["feasible_masks"])

            target_ok = (n_feas == 1) if group == "A" else (6 <= n_feas <= 20)
            if not target_ok:
                audit_log.append({
                    "slot": s,
                    "group": group,
                    "attempt": a,
                    "seed": seed,
                    "status": "REJECTED",
                    "reason": "REJECT_FEASIBILITY_COUNT_OUT_OF_BAND",
                    "metrics": {"n_qubits": n, "combinations": comb, "n_feas": n_feas},
                })
                continue

            # QUBO vs Oracle strict set equality verification
            model = build(problem, T)
            z = (np.arange(1 << n)[:, None] >> np.arange(n)) & 1
            energies = model["constant"] + z @ np.array(model["linear"])
            for (i, k), coeff in model["quadratic"].items():
                energies += coeff * (z[:, i] * z[:, k])
            zero_masks = {int(mask) for mask in np.flatnonzero(energies == 0)}

            if zero_masks != indep["feasible_masks"]:
                audit_log.append({
                    "slot": s,
                    "group": group,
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
            accepted_problems.append({"slot": s, "group": group, "problem": problem, "T": T})

            # Calculate one-hot state space size
            one_hot_states = comb

            # Save canonical fixture file
            fixture_dir = FIXTURES_DIR / problem["problem_id"]
            fixture_dir.mkdir(parents=True, exist_ok=True)
            canonical_file = fixture_dir / "canonical.json"

            full_payload = {
                "problem": problem,
                "threshold_T": T,
                "metadata": {
                    "slot": s,
                    "group": group,
                    "attempt": a,
                    "seed": seed,
                    "n_qubits": n,
                    "one_hot_states": one_hot_states,
                    "n_feas": n_feas,
                },
            }
            canonical_bytes = canonical_dumps(full_payload)
            canonical_file.write_bytes(canonical_bytes)

            file_digest = hashlib.sha256(canonical_bytes).hexdigest()
            canonical_digest = hashlib.sha256(canonical_bytes).hexdigest()

            audit_log.append({
                "slot": s,
                "group": group,
                "attempt": a,
                "seed": seed,
                "status": "ACCEPTED",
                "fixture_id": problem["problem_id"],
                "metrics": {
                    "n_qubits": n,
                    "combinations": comb,
                    "n_feas": n_feas,
                    "qubo_zero_energy_count": len(zero_masks),
                },
                "sha256": canonical_digest,
            })

            manifest["fixtures"][problem["problem_id"]] = {
                "slot": s,
                "group": group,
                "attempt": a,
                "seed": seed,
                "problem_id": problem["problem_id"],
                "n_jobs": len(problem["jobs"]),
                "n_machines": len(problem["machines"]),
                "horizon": problem["horizon"],
                "threshold_T": T,
                "n_qubits": n,
                "one_hot_states": one_hot_states,
                "n_feas": n_feas,
                "file_sha256": file_digest,
                "canonical_sha256": canonical_digest,
                "oracle_qubo_equality": True,
            }
            manifest_sha256[problem["problem_id"]] = {
                "canonical_sha256": canonical_digest,
                "files": {
                    "canonical.json": file_digest,
                },
            }
            manifest["slots_accepted"] += 1
            if group == "A":
                manifest["group_a_accepted"] += 1
            else:
                manifest["group_b_accepted"] += 1
            break

        if not slot_accepted:
            manifest["slots_shortfall"] += 1
            audit_log.append({
                "slot": s,
                "group": group,
                "status": "SHORTFALL_REPORTED",
                "attempts_exhausted": 500,
            })
            manifest["fixtures"][f"slot_{s:02d}"] = {
                "slot": s,
                "group": group,
                "status": "SHORTFALL_REPORTED",
                "attempts_exhausted": 500,
            }

    # Save manifest and audit log
    (EXPERIMENTS_DIR / "generator_audit.json").write_text(
        json.dumps(audit_log, indent=2), encoding="utf-8"
    )
    (EXPERIMENTS_DIR / "fixture_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    (FIXTURES_DIR / "sha256.json").write_text(
        json.dumps(manifest_sha256, indent=2), encoding="utf-8"
    )

    return manifest


if __name__ == "__main__":
    result = run_generation()
    print(f"Generated and validated {result['slots_accepted']} / {result['total_slots']} fixtures.")
    print(f"Group A: {result['group_a_accepted']}/16, Group B: {result['group_b_accepted']}/16.")
    print(f"Shortfalls: {result['slots_shortfall']}")
