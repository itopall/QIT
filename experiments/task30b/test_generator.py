"""Tests for Task 30B Fixture Generation and Validation.

Tests are strictly classical, zero QAOA execution.
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.task29b.offline import candidates, oracle
from experiments.task30b.generator import (
    EXPECTED_PROTOCOL_SHA256,
    PROTOCOL_PATH,
    generate_candidate_problem,
    seed_for,
    verify_protocol_integrity,
)
from scripts.task28a_pilot_oracle import check_schedule

FIXTURES_DIR = ROOT / "fixtures/task30b"
MANIFEST_PATH = ROOT / "experiments/task30b/fixture_manifest.json"
AUDIT_PATH = ROOT / "experiments/task30b/generator_audit.json"
SHA256_MANIFEST = FIXTURES_DIR / "sha256.json"


def test_protocol_integrity():
    """Verify that protocol.md matches the frozen canonical hash."""
    assert verify_protocol_integrity() == EXPECTED_PROTOCOL_SHA256


def test_seed_vectors():
    """Verify pre-registered test vectors for seed generation."""
    assert seed_for(1, 0) == 20271015
    assert seed_for(1, 1) == 20278934
    assert seed_for(1, 2) == 20286853
    assert seed_for(2, 0) == 20281015
    assert seed_for(2, 3) == 20304772
    assert seed_for(5, 0) == 20311015
    assert seed_for(9, 0) == 20351015
    assert seed_for(12, 0) == 20381015
    assert seed_for(12, 99) == 21164996


def test_generator_reproducibility():
    """Verify that generate_candidate_problem is byte-identical across multiple calls."""
    seed1, prob1, t1 = generate_candidate_problem(1, 0)
    seed2, prob2, t2 = generate_candidate_problem(1, 0)
    assert seed1 == seed2 == 20271015
    assert t1 == t2
    assert json.dumps(prob1, sort_keys=True) == json.dumps(prob2, sort_keys=True)


def test_manifest_and_sha256_integrity():
    """Verify that all generated fixture files match their sha256 manifest."""
    assert MANIFEST_PATH.exists()
    assert SHA256_MANIFEST.exists()

    manifest_data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    sha_manifest = json.loads(SHA256_MANIFEST.read_text(encoding="utf-8"))

    assert manifest_data["protocol_sha256"] == EXPECTED_PROTOCOL_SHA256
    assert manifest_data["slots_accepted"] == 10
    assert manifest_data["slots_shortfall"] == 2

    for fixture_id, fixture_meta in manifest_data["fixtures"].items():
        if fixture_meta.get("status") == "SHORTFALL_REPORTED":
            continue

        fixture_dir = FIXTURES_DIR / fixture_id
        canonical_file = fixture_dir / "canonical.json"
        assert canonical_file.exists()

        file_bytes = canonical_file.read_bytes()
        file_sha = hashlib.sha256(file_bytes).hexdigest()
        assert file_sha == sha_manifest[fixture_id]["files"]["canonical.json"]

        problem = json.loads(file_bytes.decode("utf-8"))
        canonical_bytes = json.dumps(
            problem, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        canonical_sha = hashlib.sha256(canonical_bytes).hexdigest()
        assert canonical_sha == sha_manifest[fixture_id]["canonical_sha256"]


def test_fixture_invariants_and_oracle_validation():
    """Verify that every generated fixture satisfies hard bounds and oracle validity."""
    manifest_data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    for fixture_id, meta in manifest_data["fixtures"].items():
        if meta.get("status") == "SHORTFALL_REPORTED":
            continue

        canonical_path = FIXTURES_DIR / fixture_id / "canonical.json"
        problem = json.loads(canonical_path.read_text(encoding="utf-8"))
        threshold_T = meta["threshold_T"]

        # Required fields
        assert problem["problem_type"] == "parallel_machine_scheduling"
        assert problem["time_unit"] == "minute"
        assert len(problem["jobs"]) in [3, 4]
        assert len(problem["machines"]) in [2, 3]

        # Candidates and qubit bound
        vars_list = candidates(problem, threshold_T)
        n = len(vars_list)
        assert n == meta["n_qubits"]
        assert n <= 18

        # Underconstrained check
        for j in problem["jobs"]:
            job_cands = [v for v in vars_list if v[0] == j]
            assert len(job_cands) >= 2

        # Oracle feasibility
        indep = oracle(problem, threshold_T, vars_list)
        feasible_masks = indep["feasible_masks"]
        assert len(feasible_masks) == meta["n_feas"]

        # Tier bounds
        tier = meta["tier"]
        if tier == 1:
            assert len(feasible_masks) == 1
        elif tier == 2:
            assert 2 <= len(feasible_masks) <= 5
        elif tier == 3:
            assert 6 <= len(feasible_masks) <= 20

        # Independent schedule validation on every feasible mask
        var_by_idx = {i: v for i, v in enumerate(vars_list)}
        for mask in feasible_masks:
            schedule = []
            for i in range(n):
                if (mask >> i) & 1:
                    j_id, m_id, s_time, e_time = var_by_idx[i]
                    schedule.append({
                        "job_id": j_id,
                        "machine_id": m_id,
                        "start_time": s_time,
                        "completion_time": e_time,
                    })
            # External oracle check
            errors = check_schedule(problem, schedule)
            assert errors == [], f"Oracle rejected valid schedule: {errors}"


def test_audit_log_completeness():
    """Verify that audit log records all slots and attempts accurately."""
    audit_data = json.loads(AUDIT_PATH.read_text(encoding="utf-8"))
    assert len(audit_data) > 0

    slots_seen = set()
    for entry in audit_data:
        slots_seen.add(entry["slot"])

    assert slots_seen == set(range(1, 13))

    # Slots 2 and 3 must record SHORTFALL_REPORTED
    shortfall_slots = [
        entry["slot"] for entry in audit_data if entry.get("status") == "SHORTFALL_REPORTED"
    ]
    assert 2 in shortfall_slots
    assert 3 in shortfall_slots
