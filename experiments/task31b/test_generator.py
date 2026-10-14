"""Tests for Task 31B Fixture Generation and Validation.

Tests are strictly classical, zero QAOA execution.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.task29b.offline import candidates, oracle
from experiments.task31b.generator import (
    EXPECTED_DIGESTS,
    generate_candidate_problem,
    seed_for,
    verify_task31a_integrity,
)
from scripts.task28a_pilot_oracle import check_schedule

FIXTURES_DIR = ROOT / "fixtures/task31b"
MANIFEST_PATH = ROOT / "experiments/task31b/fixture_manifest.json"
AUDIT_PATH = ROOT / "experiments/task31b/generator_audit.json"
SHA256_MANIFEST = FIXTURES_DIR / "sha256.json"


def test_task31a_protocol_integrity():
    """Verify that all Task 31A protocol files match the frozen canonical hashes."""
    digests = verify_task31a_integrity()
    assert digests == EXPECTED_DIGESTS


def test_seed_vectors():
    """Verify pre-registered test vectors for seed generation."""
    assert seed_for(1, 0) == 20271101
    assert seed_for(1, 1) == 20279020
    assert seed_for(1, 2) == 20286939
    assert seed_for(2, 0) == 20291101
    assert seed_for(16, 0) == 20571101
    assert seed_for(17, 0) == 20591101
    assert seed_for(32, 0) == 20891101
    assert seed_for(32, 499) == 24842682


def test_generator_reproducibility():
    """Verify that generate_candidate_problem is byte-identical across multiple calls."""
    seed1, prob1, t1 = generate_candidate_problem(1, 0)
    seed2, prob2, t2 = generate_candidate_problem(1, 0)
    assert seed1 == seed2 == 20271101
    assert t1 == t2
    assert json.dumps(prob1, sort_keys=True) == json.dumps(prob2, sort_keys=True)


def test_manifest_and_sha256_integrity():
    """Verify that all 32 generated fixture files match their sha256 manifest."""
    assert MANIFEST_PATH.exists()
    assert SHA256_MANIFEST.exists()

    manifest_data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    sha_manifest = json.loads(SHA256_MANIFEST.read_text(encoding="utf-8"))

    assert manifest_data["slots_accepted"] == 32
    assert manifest_data["slots_shortfall"] == 0
    assert manifest_data["group_a_accepted"] == 16
    assert manifest_data["group_b_accepted"] == 16
    assert len(manifest_data["fixtures"]) == 32
    assert len(sha_manifest) == 32

    for fixture_id, fixture_meta in manifest_data["fixtures"].items():
        fixture_dir = FIXTURES_DIR / fixture_id
        canonical_file = fixture_dir / "canonical.json"
        assert canonical_file.exists()

        content = canonical_file.read_bytes()
        digest = hashlib.sha256(content).hexdigest()

        assert digest == fixture_meta["canonical_sha256"]
        assert digest == fixture_meta["file_sha256"]
        assert sha_manifest[fixture_id]["canonical_sha256"] == digest
        assert sha_manifest[fixture_id]["files"]["canonical.json"] == digest


def test_oracle_feasibility_and_qubit_bounds():
    """Verify that independent oracle confirms all 32 fixtures and satisfies group constraints."""
    manifest_data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    for fixture_id, fixture_meta in manifest_data["fixtures"].items():
        canonical_file = FIXTURES_DIR / fixture_id / "canonical.json"
        payload = json.loads(canonical_file.read_text(encoding="utf-8"))

        problem = payload["problem"]
        T = payload["threshold_T"]
        meta = payload["metadata"]

        vars_list = candidates(problem, T)
        n = len(vars_list)
        assert n <= 18
        assert n == fixture_meta["n_qubits"]

        indep = oracle(problem, T, vars_list)
        n_feas = len(indep["feasible_masks"])
        assert n_feas == fixture_meta["n_feas"]

        group = fixture_meta["group"]
        if group == "A":
            assert n_feas == 1
        elif group == "B":
            assert 6 <= n_feas <= 20
        else:
            pytest.fail(f"Invalid group {group}")

        # Independent validator verification of all feasible schedules
        for mask in indep["feasible_masks"]:
            # reconstruct schedule
            schedule = []
            for i, v in enumerate(vars_list):
                if mask & (1 << i):
                    schedule.append({
                        "job_id": v[0],
                        "machine_id": v[1],
                        "start_time": v[2],
                        "completion_time": v[3],
                    })
            errors = check_schedule(problem, schedule)
            assert errors == [], f"Validation failed for {fixture_id}: {errors}"


def test_audit_log_completeness():
    """Verify that generator audit log contains all sequential attempts without gaps."""
    assert AUDIT_PATH.exists()
    audit_data = json.loads(AUDIT_PATH.read_text(encoding="utf-8"))

    assert len(audit_data) > 32
    accepted_count = sum(1 for entry in audit_data if entry.get("status") == "ACCEPTED")
    assert accepted_count == 32

    # Check slot sequence
    slots_seen = {entry["slot"] for entry in audit_data}
    assert slots_seen == set(range(1, 33))

    # Check that each slot has sequential attempts starting from 0
    slot_attempts: dict[int, list[int]] = {}
    for entry in audit_data:
        s = entry["slot"]
        a = entry["attempt"]
        slot_attempts.setdefault(s, []).append(a)

    for s in range(1, 33):
        attempts = slot_attempts[s]
        assert attempts == list(range(len(attempts)))
