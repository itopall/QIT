"""Simulation-Free Unit Tests for M3 Task 1B Full Campaign Infrastructure.

CRITICAL REQUIREMENTS:
- ZERO Aer quantum circuit simulations executed.
- ZERO statevectors allocated or evolved.
- ZERO real shots sampled.
- 0 Aer run / 0 shot.
- Fully offline, deterministic, and resource-bounded tests using mocks and synthetic data.
- Complete validation of human authorization barrier, atomic checkpoint durability,
  and offline scientific analysis.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import stat
import tempfile
import time
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from experiments.m3.analyze_campaign_track1_shots import (
    OVERDISPERSION_ALERT_THRESHOLD,
    analyze_campaign_results,
    apply_benjamini_hochberg,
    compute_exact_two_tailed_binomial_pvalue,
    compute_overdispersion,
    compute_p_zero,
    compute_wilson_score_interval,
)
from experiments.m3.campaign_track1_shots import (
    ALL_FIXTURES,
    ALLOWED_REPEATS,
    ALLOWED_SHOT_BUDGETS,
    CAMPAIGN_AUTHORIZATION_TOKEN,
    CAMPAIGN_WATCHDOG_SEC,
    DEFAULT_CHECKPOINT_PATH,
    FROZEN_BETA,
    FROZEN_GAMMA,
    FROZEN_P,
    MEMORY_LIMIT_BYTES,
    PER_RUN_TIMEOUT_SEC,
    PILOT_AUTHORIZATION_TOKEN,
    TASK31D_EXPECTED_SHA256,
    TASK31D_RESULTS_PATH,
    TOTAL_CAMPAIGN_RUNS,
    TOTAL_CAMPAIGN_SHOTS,
    CampaignDurabilityError,
    CampaignExecutionError,
    CampaignIntegrityError,
    CampaignSecurityError,
    CheckpointManager,
    compute_authorization_signature,
    compute_campaign_seed,
    compute_manifest_sha256,
    generate_campaign_manifest,
    load_campaign_fixture,
    run_campaign,
    validate_campaign_manifest,
    verify_human_authorization,
    verify_input_integrity,
)
from experiments.m3.pilot_resource_guard import (
    MemoryLimitExceededError,
    TimeoutError,
)

ROOT = Path(__file__).resolve().parents[2]

# Ephemeral test verification key (strictly for tests, never embedded in production)
TEST_AUTHORIZATION_KEY = b"test-ephemeral-mock-key-not-for-production"


@pytest.fixture(autouse=True)
def setup_test_auth_env(monkeypatch):
    """Provide external test authorization key via environment variable during tests."""
    monkeypatch.setenv("QIT_CAMPAIGN_AUTH_KEY", TEST_AUTHORIZATION_KEY.decode("utf-8"))


def create_mock_authorization_record(
    path: Path | str,
    manifest: dict[str, Any],
    *,
    gate: str = "G-M3-1B",
    approval_status: str = "APPROVED",
    explicit_approval: bool = True,
    authorized_by: str = "HumanOperator_Auditor_20261015",
    manifest_sha256: str | None = None,
    max_runs: int = TOTAL_CAMPAIGN_RUNS,
    max_total_shots: int = TOTAL_CAMPAIGN_SHOTS,
    target_fixtures_count: int = 32,
    token: str = CAMPAIGN_AUTHORIZATION_TOKEN,
    is_pilot: bool = False,
    secret_key: bytes | str | None = None,
    signature: str | None = None,
    sign: bool = True,
) -> Path:
    """Create a temporary human authorization record with HMAC signature for testing execution boundaries."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    m_hash = manifest_sha256 or manifest.get("manifest_sha256") or compute_manifest_sha256(manifest)
    payload = {
        "gate": gate,
        "is_pilot": is_pilot,
        "manifest_sha256": m_hash,
        "max_runs": max_runs,
        "max_total_shots": max_total_shots,
        "target_fixtures_count": target_fixtures_count,
        "approval_status": approval_status,
        "status": approval_status,
        "explicit_human_approval": explicit_approval,
        "authorized_by": authorized_by,
        "authorization_token": token,
        "timestamp_iso": "2026-10-15T21:45:00+03:00",
    }
    key = secret_key if secret_key is not None else TEST_AUTHORIZATION_KEY
    if signature is not None:
        payload["signature"] = signature
    elif sign:
        payload["signature"] = compute_authorization_signature(payload, key)
    p.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return p


# --- 1. Manifest Record Count and Total Shots Tests ---

def test_manifest_record_count_and_total_shots():
    """Verify that the generated manifest contains exactly 960 runs and 1,720,320 total shots."""
    manifest = generate_campaign_manifest()
    assert manifest["total_runs"] == 960
    assert len(manifest["runs"]) == 960
    assert manifest["total_shots"] == 1720320
    assert sum(r["shot_budget_K"] for r in manifest["runs"]) == 1720320
    assert "manifest_sha256" in manifest
    assert len(manifest["manifest_sha256"]) == 64

    # Verify distribution
    fixture_counts = {}
    budget_counts = {256: 0, 1024: 0, 4096: 0}
    for r in manifest["runs"]:
        fix = r["fixture_id"]
        fixture_counts[fix] = fixture_counts.get(fix, 0) + 1
        budget_counts[r["shot_budget_K"]] += 1

    assert len(fixture_counts) == 32
    assert all(cnt == 30 for cnt in fixture_counts.values())  # 3 budgets * 10 repeats = 30 per fixture
    assert budget_counts[256] == 320
    assert budget_counts[1024] == 320
    assert budget_counts[4096] == 320


# --- 2. Seed Derivation, Uniqueness, and Collision-Free Verification ---

def test_seed_uniqueness_and_no_collision():
    """Verify that all 960 seeds derived from canonical scheme are strictly unique."""
    manifest = generate_campaign_manifest()
    seeds = [r["seed"] for r in manifest["runs"]]

    assert len(seeds) == 960
    assert len(set(seeds)) == 960, "Seed collision detected among manifest runs!"

    # Verify mathematical formula for a selection of slots and budgets
    # Slot 1: K=256 -> log2=8 -> 20261015 + 10000*1 + 800 + 0 = 20271815
    assert compute_campaign_seed(1, 256, 0) == 20271815
    # Slot 1: K=1024 -> log2=10 -> 20261015 + 10000*1 + 1000 + 5 = 20272020
    assert compute_campaign_seed(1, 1024, 5) == 20272020
    # Slot 32: K=4096 -> log2=12 -> 20261015 + 10000*32 + 1200 + 9 = 20582224
    assert compute_campaign_seed(32, 4096, 9) == 20582224


# --- 3. Combination Uniqueness Tests ---

def test_fixture_k_repeat_combinations_unique():
    """Verify that every (fixture_id, K, repeat_r) triplet in the manifest is unique."""
    manifest = generate_campaign_manifest()
    combos = [(r["fixture_id"], r["shot_budget_K"], r["repeat_r"]) for r in manifest["runs"]]

    assert len(combos) == 960
    assert len(set(combos)) == 960, "Duplicate (fixture, K, repeat) combination detected!"


# --- 4. Manifest Validation and Missing/Extra Run Rejection ---

def test_manifest_validation_rejects_missing_or_extra_runs():
    """Verify fail-closed rejection if manifest is missing runs or has extra runs."""
    manifest = generate_campaign_manifest()

    # Missing a run
    truncated = copy.deepcopy(manifest)
    truncated["runs"].pop()
    with pytest.raises(CampaignSecurityError, match="must have exactly 960 runs"):
        validate_campaign_manifest(truncated)

    # Extra run
    extra = copy.deepcopy(manifest)
    extra_run = dict(extra["runs"][0])
    extra_run["run_id"] = "run_961"
    extra["runs"].append(extra_run)
    with pytest.raises(CampaignSecurityError, match="must have exactly 960 runs"):
        validate_campaign_manifest(extra)


def test_manifest_validation_rejects_invalid_parameters():
    """Verify rejection of invalid fixture, shot budget, or repeat index."""
    manifest = generate_campaign_manifest()

    # Unauthorized fixture
    bad_fix = copy.deepcopy(manifest)
    bad_fix["runs"][0]["fixture_id"] = "fixture_99"
    with pytest.raises(CampaignSecurityError, match="not in campaign allowlist"):
        validate_campaign_manifest(bad_fix)

    # Unauthorized shot budget
    bad_k = copy.deepcopy(manifest)
    bad_k["runs"][0]["shot_budget_K"] = 512
    with pytest.raises(CampaignSecurityError, match="Shot budget 512 not in allowlist"):
        validate_campaign_manifest(bad_k)

    # Unauthorized repeat index
    bad_rep = copy.deepcopy(manifest)
    bad_rep["runs"][0]["repeat_r"] = 10
    with pytest.raises(CampaignSecurityError, match="Repeat index 10 not in allowlist"):
        validate_campaign_manifest(bad_rep)


# --- 5. Human Authorization and Security Barrier Tests ---

def test_default_dry_run_locked_execution():
    """Verify that default execution is strictly locked to dry-run mode without simulation."""
    res = run_campaign(dry_run=True, execute=False, authorize_simulation=False)
    assert res["verdict"] == "READY"
    assert res["execution_mode"] == "DRY_RUN"
    assert res["simulation_authorized"] is False
    assert res["status"] == "SIMULATION_NOT_AUTHORIZED"
    assert res["shots_executed"] == 0
    assert res["runs_executed"] == 0
    assert res["campaign_manifest_summary"]["total_runs"] == 960
    assert res["campaign_manifest_summary"]["total_shots"] == 1720320


def test_reject_pilot_authorization_token():
    """Verify that full campaign explicitly REJECTS pilot's authorization token."""
    with pytest.raises(CampaignSecurityError, match="Pilot authorization token rejected for full campaign"):
        run_campaign(
            dry_run=False,
            execute=True,
            authorize_simulation=True,
            authorization_token=PILOT_AUTHORIZATION_TOKEN,
        )


def test_execution_blocked_without_human_authorization_artifact(tmp_path):
    """Verify that static token or CLI flag alone is strictly INSUFFICIENT to authorize execution."""
    authorization_path = tmp_path / "missing-authorization.json"
    assert not authorization_path.exists()

    with pytest.raises(CampaignSecurityError, match="Human authorization record missing"):
        run_campaign(
            dry_run=False,
            execute=True,
            authorize_simulation=True,
            authorization_token=CAMPAIGN_AUTHORIZATION_TOKEN,
            authorization_path=authorization_path,
            checkpoint_path=tmp_path / "checkpoint.json",
        )


def test_authorization_record_validation_rules():
    """Verify granular fail-closed validation of human authorization artifact."""
    manifest = generate_campaign_manifest()
    m_hash = manifest["manifest_sha256"]

    with tempfile.TemporaryDirectory() as tmpdir:
        auth_path = Path(tmpdir) / "auth.json"

        # 1. Invalid Gate
        create_mock_authorization_record(auth_path, manifest, gate="G-M3-PILOT")
        with pytest.raises(CampaignSecurityError, match="Invalid gate"):
            verify_human_authorization(auth_path, manifest, m_hash, CAMPAIGN_AUTHORIZATION_TOKEN)

        # 2. Pilot artifact rejection
        create_mock_authorization_record(auth_path, manifest, gate="G-M3-1B", is_pilot=True)
        with pytest.raises(CampaignSecurityError, match="Pilot authorization artifact rejected"):
            verify_human_authorization(auth_path, manifest, m_hash, CAMPAIGN_AUTHORIZATION_TOKEN)

        # 3. Manifest hash mismatch
        create_mock_authorization_record(auth_path, manifest, manifest_sha256="wrong_hash_1234")
        with pytest.raises(CampaignSecurityError, match="Manifest SHA-256 mismatch"):
            verify_human_authorization(auth_path, manifest, m_hash, CAMPAIGN_AUTHORIZATION_TOKEN)

        # 4. Run budget mismatch
        create_mock_authorization_record(auth_path, manifest, max_runs=500)
        with pytest.raises(CampaignSecurityError, match="Authorized max_runs mismatch"):
            verify_human_authorization(auth_path, manifest, m_hash, CAMPAIGN_AUTHORIZATION_TOKEN)

        # 5. Shot budget mismatch
        create_mock_authorization_record(auth_path, manifest, max_total_shots=1000000)
        with pytest.raises(CampaignSecurityError, match="Authorized max_total_shots mismatch"):
            verify_human_authorization(auth_path, manifest, m_hash, CAMPAIGN_AUTHORIZATION_TOKEN)

        # 6. Explicit approval not granted
        create_mock_authorization_record(auth_path, manifest, explicit_approval=False)
        with pytest.raises(CampaignSecurityError, match="Explicit human approval is NOT confirmed"):
            verify_human_authorization(auth_path, manifest, m_hash, CAMPAIGN_AUTHORIZATION_TOKEN)

        # 7. Missing operator identity
        create_mock_authorization_record(auth_path, manifest, authorized_by="")
        with pytest.raises(CampaignSecurityError, match="missing 'authorized_by'"):
            verify_human_authorization(auth_path, manifest, m_hash, CAMPAIGN_AUTHORIZATION_TOKEN)

        # 8. Token mismatch
        create_mock_authorization_record(auth_path, manifest)
        with pytest.raises(CampaignSecurityError, match="Runtime authorization token does not match"):
            verify_human_authorization(auth_path, manifest, m_hash, authorization_token="WRONG_TOKEN")

        # 9. Missing cryptographic signature
        create_mock_authorization_record(auth_path, manifest, sign=False)
        with pytest.raises(CampaignSecurityError, match="Cryptographic signature missing"):
            verify_human_authorization(auth_path, manifest, m_hash, CAMPAIGN_AUTHORIZATION_TOKEN)

        # 10. Invalid cryptographic signature
        create_mock_authorization_record(auth_path, manifest, signature="bad_sig_" * 8)
        with pytest.raises(CampaignSecurityError, match="Invalid authorization signature"):
            verify_human_authorization(auth_path, manifest, m_hash, CAMPAIGN_AUTHORIZATION_TOKEN)

        # 11. Signed with different secret key
        create_mock_authorization_record(auth_path, manifest, secret_key=b"attacker_unauthorized_key")
        with pytest.raises(CampaignSecurityError, match="Invalid authorization signature"):
            verify_human_authorization(auth_path, manifest, m_hash, CAMPAIGN_AUTHORIZATION_TOKEN)

        # 12. Valid authorization record passes cleanly
        create_mock_authorization_record(auth_path, manifest)
        auth_data = verify_human_authorization(auth_path, manifest, m_hash, CAMPAIGN_AUTHORIZATION_TOKEN)
        assert auth_data["gate"] == "G-M3-1B"
        assert auth_data["approval_status"] == "APPROVED"


def test_tampered_signed_authorization_rejected():
    """Verify that tampering with any signed field (manifest, runs, shots, status, gate) causes fail-closed rejection."""
    manifest = generate_campaign_manifest()
    m_hash = manifest["manifest_sha256"]

    with tempfile.TemporaryDirectory() as tmpdir:
        auth_path = Path(tmpdir) / "auth.json"

        # Legitimate signature for baseline
        create_mock_authorization_record(auth_path, manifest)
        valid_data = json.loads(auth_path.read_text(encoding="utf-8"))

        # 1. Tamper manifest_sha256 in file without regenerating signature
        tampered_manifest = dict(valid_data)
        tampered_manifest["manifest_sha256"] = "a" * 64
        auth_path.write_text(json.dumps(tampered_manifest), encoding="utf-8")
        with pytest.raises(CampaignSecurityError, match="Manifest SHA-256 mismatch"):
            verify_human_authorization(auth_path, manifest, m_hash)

        # 2. Tamper max_runs in file without regenerating signature
        tampered_runs = dict(valid_data)
        tampered_runs["max_runs"] = 961
        auth_path.write_text(json.dumps(tampered_runs), encoding="utf-8")
        with pytest.raises(CampaignSecurityError, match="Authorized max_runs mismatch"):
            verify_human_authorization(auth_path, manifest, m_hash)

        # 3. Tamper max_total_shots in file without regenerating signature
        tampered_shots = dict(valid_data)
        tampered_shots["max_total_shots"] = 1720321
        auth_path.write_text(json.dumps(tampered_shots), encoding="utf-8")
        with pytest.raises(CampaignSecurityError, match="Authorized max_total_shots mismatch"):
            verify_human_authorization(auth_path, manifest, m_hash)

        # 4. Tamper status in file without regenerating signature
        tampered_status = dict(valid_data)
        tampered_status["approval_status"] = "REJECTED"
        tampered_status["status"] = "REJECTED"
        auth_path.write_text(json.dumps(tampered_status), encoding="utf-8")
        with pytest.raises(CampaignSecurityError, match="Explicit human approval is NOT confirmed"):
            verify_human_authorization(auth_path, manifest, m_hash)


def test_authorization_rejected_when_verification_key_missing(monkeypatch):
    """Verify fail-closed rejection if verification key is absent from both parameter and environment."""
    manifest = generate_campaign_manifest()
    m_hash = manifest["manifest_sha256"]

    with tempfile.TemporaryDirectory() as tmpdir:
        auth_path = Path(tmpdir) / "auth.json"
        create_mock_authorization_record(auth_path, manifest)

        # Delete environment keys
        monkeypatch.delenv("QIT_CAMPAIGN_AUTH_KEY", raising=False)
        monkeypatch.delenv("M3_AUTH_KEY", raising=False)

        with pytest.raises(CampaignSecurityError, match="Authorization verification key missing"):
            verify_human_authorization(auth_path, manifest, m_hash, verification_key=None)


def test_directory_fsync_error_visibility():
    """Verify that OSError during directory fsync is explicitly reported via CampaignDurabilityError."""
    with tempfile.TemporaryDirectory() as tmpdir:
        cp_path = Path(tmpdir) / "subdir" / "cp.json"
        cp_mgr = CheckpointManager(cp_path)
        test_state = {"status": "IN_PROGRESS", "completed_runs": {}}

        original_fsync = os.fsync

        def mock_fsync_fail_on_dir(fd):
            st = os.fstat(fd)
            if stat.S_ISDIR(st.st_mode):
                raise OSError("Simulated hardware write barrier failure on directory metadata")
            original_fsync(fd)

        with patch("experiments.m3.campaign_track1_shots.os.fsync", side_effect=mock_fsync_fail_on_dir):
            with pytest.raises(CampaignDurabilityError, match="Directory fsync failed"):
                cp_mgr.save_atomic(test_state)


# --- 6. Fail-Closed Budget Overshoot Tests ---

def test_fail_closed_on_budget_overshoot():
    """Verify fail-closed behavior if cumulative shots exceed 1,720,320."""
    manifest = generate_campaign_manifest()

    with tempfile.TemporaryDirectory() as tmpdir:
        cp_path = Path(tmpdir) / "cp.json"
        auth_path = Path(tmpdir) / "auth.json"
        create_mock_authorization_record(auth_path, manifest)

        # Create checkpoint with almost full budget
        mock_runs = {}
        for i in range(1, 959):
            mock_runs[f"run_{i:03d}"] = {
                "fixture_id": manifest["runs"][i - 1]["fixture_id"],
                "shot_budget_K": manifest["runs"][i - 1]["shot_budget_K"],
                "repeat_r": manifest["runs"][i - 1]["repeat_r"],
                "seed": manifest["runs"][i - 1]["seed"],
                "accounting": {
                    "total_shots": manifest["runs"][i - 1]["shot_budget_K"],
                    "feasible_shots": 10,
                    "infeasible_onehot_shots": manifest["runs"][i - 1]["shot_budget_K"] - 10,
                    "leakage_shots": 0,
                    "empirical_p_feasible": 10 / manifest["runs"][i - 1]["shot_budget_K"],
                    "wilson_ci_95": [0.01, 0.05],
                },
            }

        cum_shots = sum(r["accounting"]["total_shots"] for r in mock_runs.values())
        cp_mgr = CheckpointManager(cp_path)
        cp_mgr.save_atomic(
            {
                "checkpoint_version": 1,
                "status": "IN_PROGRESS",
                "completed_runs": mock_runs,
                "cumulative_shots": cum_shots,
                "total_completed": len(mock_runs),
            }
        )

        # Alter manifest so next run exceeds budget
        altered_manifest = copy.deepcopy(manifest)
        altered_manifest["runs"][958]["shot_budget_K"] = 9999999

        with pytest.raises(CampaignSecurityError):
            run_campaign(
                manifest=altered_manifest,
                dry_run=False,
                execute=True,
                authorize_simulation=True,
                authorization_token=CAMPAIGN_AUTHORIZATION_TOKEN,
                authorization_path=auth_path,
                checkpoint_path=cp_path,
                mock_run_executor=lambda *args: {},
            )


# --- 7. Timeout and OOM Fail-Closed & Stop-on-First-Failure Tests ---

def test_stop_on_first_failure_timeout():
    """Verify that a timeout on any run stops the campaign immediately without retry."""
    manifest = generate_campaign_manifest()

    with tempfile.TemporaryDirectory() as tmpdir:
        cp_path = Path(tmpdir) / "cp.json"
        auth_path = Path(tmpdir) / "auth.json"
        create_mock_authorization_record(auth_path, manifest)

        call_count = 0

        def failing_mock_executor(run_cfg, problem, thresh, masks):
            nonlocal call_count
            call_count += 1
            if call_count == 3:
                raise TimeoutError("Run timed out after 30s")
            return {
                "run_id": run_cfg["run_id"],
                "fixture_id": run_cfg["fixture_id"],
                "shot_budget_K": run_cfg["shot_budget_K"],
                "accounting": {
                    "total_shots": run_cfg["shot_budget_K"],
                    "feasible_shots": 20,
                    "infeasible_onehot_shots": run_cfg["shot_budget_K"] - 20,
                    "leakage_shots": 0,
                    "empirical_p_feasible": 20 / run_cfg["shot_budget_K"],
                    "wilson_ci_95": [0.01, 0.05],
                },
            }

        with pytest.raises(CampaignExecutionError, match="Campaign halted on first failure at run_003"):
            run_campaign(
                manifest=manifest,
                dry_run=False,
                execute=True,
                authorize_simulation=True,
                authorization_token=CAMPAIGN_AUTHORIZATION_TOKEN,
                authorization_path=auth_path,
                checkpoint_path=cp_path,
                mock_run_executor=failing_mock_executor,
            )

        assert call_count == 3

        cp_mgr = CheckpointManager(cp_path)
        data = cp_mgr.load_and_validate(manifest)
        assert data["status"] == "STOPPED_ON_FAILURE"
        assert data["total_completed"] == 2
        assert data["failure_details"]["failed_run_id"] == "run_003"


def test_stop_on_first_failure_oom():
    """Verify that OOM error on any run stops campaign immediately and records failure."""
    manifest = generate_campaign_manifest()

    with tempfile.TemporaryDirectory() as tmpdir:
        cp_path = Path(tmpdir) / "cp.json"
        auth_path = Path(tmpdir) / "auth.json"
        create_mock_authorization_record(auth_path, manifest)

        def oom_mock_executor(run_cfg, problem, thresh, masks):
            raise MemoryLimitExceededError("Subprocess exceeded 1024 MiB RSS ceiling")

        with pytest.raises(CampaignExecutionError, match="Campaign halted on first failure at run_001"):
            run_campaign(
                manifest=manifest,
                dry_run=False,
                execute=True,
                authorize_simulation=True,
                authorization_token=CAMPAIGN_AUTHORIZATION_TOKEN,
                authorization_path=auth_path,
                checkpoint_path=cp_path,
                mock_run_executor=oom_mock_executor,
            )

        cp_mgr = CheckpointManager(cp_path)
        data = cp_mgr.load_and_validate(manifest)
        assert data["status"] == "STOPPED_ON_FAILURE"
        assert data["total_completed"] == 0
        assert data["failure_details"]["failed_run_id"] == "run_001"


# --- 8. Checkpoint Integrity and Corrupted Checkpoint Rejection ---

def test_corrupted_checkpoint_rejected():
    """Verify fail-closed behavior when checkpoint is corrupted or structurally invalid."""
    manifest = generate_campaign_manifest()

    with tempfile.TemporaryDirectory() as tmpdir:
        cp_path = Path(tmpdir) / "cp.json"

        # 1. Invalid JSON
        cp_path.write_text("{ corrupted invalid json ...", encoding="utf-8")
        cp_mgr = CheckpointManager(cp_path)
        with pytest.raises(CampaignIntegrityError, match="Corrupted checkpoint JSON"):
            cp_mgr.load_and_validate(manifest)

        # 2. Shot accounting mismatch in run record
        bad_accounting = {
            "checkpoint_version": 1,
            "status": "IN_PROGRESS",
            "total_completed": 1,
            "cumulative_shots": 256,
            "completed_runs": {
                "run_001": {
                    "fixture_id": "fixture_01",
                    "shot_budget_K": 256,
                    "repeat_r": 0,
                    "seed": compute_campaign_seed(1, 256, 0),
                    "accounting": {
                        "total_shots": 256,
                        "feasible_shots": 10,
                        "infeasible_onehot_shots": 100,  # 10 + 100 != 256
                        "leakage_shots": 0,
                    },
                }
            },
        }
        cp_path.write_text(json.dumps(bad_accounting), encoding="utf-8")
        with pytest.raises(CampaignIntegrityError, match="Shot conservation violation in checkpoint"):
            cp_mgr.load_and_validate(manifest)

        # 3. Cumulative shot mismatch
        bad_cum = copy.deepcopy(bad_accounting)
        bad_cum["completed_runs"]["run_001"]["accounting"]["infeasible_onehot_shots"] = 246
        bad_cum["cumulative_shots"] = 999
        cp_path.write_text(json.dumps(bad_cum), encoding="utf-8")
        with pytest.raises(CampaignIntegrityError, match="cumulative shots mismatch"):
            cp_mgr.load_and_validate(manifest)


# --- 9. No Double Accounting on Resume ---

def test_no_double_accounting_on_resume():
    """Verify that resumed execution never double-counts shots or re-executes completed runs."""
    manifest = generate_campaign_manifest()

    with tempfile.TemporaryDirectory() as tmpdir:
        cp_path = Path(tmpdir) / "cp.json"
        auth_path = Path(tmpdir) / "auth.json"
        create_mock_authorization_record(auth_path, manifest)

        executed_run_ids = []

        def mock_executor(run_cfg, problem, thresh, masks):
            rid = run_cfg["run_id"]
            executed_run_ids.append(rid)
            k = run_cfg["shot_budget_K"]
            return {
                "run_id": rid,
                "fixture_id": run_cfg["fixture_id"],
                "slot": run_cfg["slot"],
                "shot_budget_K": k,
                "repeat_r": run_cfg["repeat_r"],
                "seed": run_cfg["seed"],
                "accounting": {
                    "total_shots": k,
                    "feasible_shots": 5,
                    "infeasible_onehot_shots": k - 5,
                    "leakage_shots": 0,
                    "empirical_p_feasible": 5 / k,
                    "wilson_ci_95": [0.001, 0.05],
                },
            }

        pass1_count = 0

        def pass1_executor(*args):
            nonlocal pass1_count
            pass1_count += 1
            if pass1_count > 5:
                raise RuntimeError("Simulated interruption after 5 runs")
            return mock_executor(*args)

        with pytest.raises(CampaignExecutionError):
            run_campaign(
                manifest=manifest,
                dry_run=False,
                execute=True,
                authorize_simulation=True,
                authorization_token=CAMPAIGN_AUTHORIZATION_TOKEN,
                authorization_path=auth_path,
                checkpoint_path=cp_path,
                mock_run_executor=pass1_executor,
            )

        assert len(executed_run_ids) == 5
        executed_run_ids.clear()

        cp_mgr = CheckpointManager(cp_path)
        cp_data = cp_mgr.load_and_validate(manifest)
        assert cp_data["total_completed"] == 5

        pass2_count = 0

        def pass2_executor(*args):
            nonlocal pass2_count
            pass2_count += 1
            if pass2_count > 5:
                raise RuntimeError("Simulated interruption after 10 total runs")
            return mock_executor(*args)

        with pytest.raises(CampaignExecutionError):
            run_campaign(
                manifest=manifest,
                dry_run=False,
                execute=True,
                authorize_simulation=True,
                authorization_token=CAMPAIGN_AUTHORIZATION_TOKEN,
                authorization_path=auth_path,
                checkpoint_path=cp_path,
                mock_run_executor=pass2_executor,
            )

        assert executed_run_ids == [f"run_{i:03d}" for i in range(6, 11)]

        cp_data2 = cp_mgr.load_and_validate(manifest)
        assert cp_data2["total_completed"] == 10
        expected_shots = sum(manifest["runs"][i]["shot_budget_K"] for i in range(10))
        assert cp_data2["cumulative_shots"] == expected_shots


# --- 10. Partial Campaign Incomplete Status (Never PASS) ---

def test_partial_campaign_never_produces_pass():
    """Verify that an interrupted or incomplete campaign never returns verdict PASS."""
    manifest = generate_campaign_manifest()

    with tempfile.TemporaryDirectory() as tmpdir:
        cp_path = Path(tmpdir) / "cp.json"
        auth_path = Path(tmpdir) / "auth.json"
        create_mock_authorization_record(auth_path, manifest)

        count = 0

        def partial_executor(run_cfg, problem, thresh, masks):
            nonlocal count
            count += 1
            if count > 20:
                raise RuntimeError("Interrupted at 20")
            k = run_cfg["shot_budget_K"]
            return {
                "run_id": run_cfg["run_id"],
                "fixture_id": run_cfg["fixture_id"],
                "slot": run_cfg["slot"],
                "shot_budget_K": k,
                "repeat_r": run_cfg["repeat_r"],
                "seed": run_cfg["seed"],
                "accounting": {
                    "total_shots": k,
                    "feasible_shots": 5,
                    "infeasible_onehot_shots": k - 5,
                    "leakage_shots": 0,
                    "empirical_p_feasible": 5 / k,
                    "wilson_ci_95": [0.001, 0.05],
                },
            }

        with pytest.raises(CampaignExecutionError):
            run_campaign(
                manifest=manifest,
                dry_run=False,
                execute=True,
                authorize_simulation=True,
                authorization_token=CAMPAIGN_AUTHORIZATION_TOKEN,
                authorization_path=auth_path,
                checkpoint_path=cp_path,
                mock_run_executor=partial_executor,
            )

        cp_mgr = CheckpointManager(cp_path)
        cp_data = cp_mgr.load_and_validate(manifest)
        assert cp_data["status"] != "PASS"
        assert cp_data["status"] == "STOPPED_ON_FAILURE"
        assert cp_data["total_completed"] == 20


# --- 11. Full Mock Campaign Completion Produces PASS ---

def test_full_mock_campaign_completion_produces_pass():
    """Verify that completing all 960 runs with mock produces PASS verdict with exact accounting."""
    manifest = generate_campaign_manifest()

    with tempfile.TemporaryDirectory() as tmpdir:
        cp_path = Path(tmpdir) / "cp.json"
        auth_path = Path(tmpdir) / "auth.json"
        create_mock_authorization_record(auth_path, manifest)

        # Fast synthetic executor (0 Aer run / 0 shot)
        def synthetic_executor(run_cfg, problem, thresh, masks):
            k = run_cfg["shot_budget_K"]
            feas = int(round(k * 0.15))
            return {
                "run_id": run_cfg["run_id"],
                "fixture_id": run_cfg["fixture_id"],
                "slot": run_cfg["slot"],
                "n_qubits": run_cfg.get("n_qubits"),
                "shot_budget_K": k,
                "repeat_r": run_cfg["repeat_r"],
                "seed": run_cfg["seed"],
                "counts": {"0": k},
                "accounting": {
                    "total_shots": k,
                    "feasible_shots": feas,
                    "infeasible_onehot_shots": k - feas,
                    "leakage_shots": 0,
                    "empirical_p_feasible": feas / k,
                    "empirical_p_leakage": 0.0,
                    "wilson_ci_95": [0.12, 0.18],
                },
                "circuit_depth": 50,
                "circuit_num_gates": 120,
                "telemetry": {
                    "wall_time_sec": 0.001,
                    "peak_rss_bytes": 1024 * 1024 * 100,
                    "peak_rss_kib": 102400,
                    "exit_code": 0,
                    "termination_signal": None,
                    "terminal_status": "COMPLETED",
                },
            }

        res = run_campaign(
            manifest=manifest,
            dry_run=False,
            execute=True,
            authorize_simulation=True,
            authorization_token=CAMPAIGN_AUTHORIZATION_TOKEN,
            authorization_path=auth_path,
            checkpoint_path=cp_path,
            mock_run_executor=synthetic_executor,
        )

        assert res["verdict"] == "PASS"
        assert res["gate"] == "G-M3-1B / FULL_CAMPAIGN_EXECUTION"
        assert res["authorization_scope"]["total_runs"] == 960
        assert res["authorization_scope"]["total_shots"] == 1720320
        assert len(res["runs"]) == 960

        cp_mgr = CheckpointManager(cp_path)
        cp_data = cp_mgr.load_and_validate(manifest)
        assert cp_data["status"] == "COMPLETED"
        assert cp_data["total_completed"] == 960
        assert cp_data["cumulative_shots"] == 1720320


# --- 12. Input Reference SHA-256 Validation ---

def test_input_reference_sha256_validation():
    """Verify input integrity verification against Task 31D and all 32 Task 31B fixtures."""
    integrity = verify_input_integrity()
    assert integrity["task31d_results_sha256"] == TASK31D_EXPECTED_SHA256
    assert integrity["fixtures_verified_count"] == 32
    assert len(integrity["fixtures_verified"]) == 32

    with patch("experiments.m3.campaign_track1_shots.TASK31D_EXPECTED_SHA256", "invalid_digest_1234"):
        with pytest.raises(CampaignIntegrityError, match="Task 31D results SHA-256 mismatch"):
            verify_input_integrity()


# --- 13. Offline Scientific Analysis Tool Validation ---

def test_scientific_analysis_tool_rejects_incomplete_campaign():
    """Verify that offline analysis tool refuses to declare scientific PASS on incomplete data."""
    # Empty data
    res_empty = analyze_campaign_results({"runs": []})
    assert res_empty["verdict"] == "INCOMPLETE_DATA_SHORTFALL"
    assert res_empty["scientific_concordance"] == "INCONCLUSIVE"
    assert "0/960" in res_empty["error"]

    # Partial data (e.g. 500 runs)
    fake_runs = [{"fixture_id": "fixture_01", "shot_budget_K": 256} for _ in range(500)]
    res_partial = analyze_campaign_results({"runs": fake_runs})
    assert res_partial["verdict"] == "INCOMPLETE_DATA_SHORTFALL"
    assert res_partial["scientific_concordance"] == "INCONCLUSIVE"
    assert "500/960" in res_partial["error"]


def test_scientific_analysis_tool_full_96_cell_evaluation():
    """Verify that offline analysis tool evaluates all 96 cells, Wilson CI, exact p-values, FDR, and limitations."""
    manifest = generate_campaign_manifest()

    # Generate synthetic 960-run campaign payload matching Task 31D ideal proportions
    t31d_payload = json.loads(TASK31D_RESULTS_PATH.read_text(encoding="utf-8"))["fixtures"]

    synthetic_runs = []
    for r in manifest["runs"]:
        fix = r["fixture_id"]
        k = r["shot_budget_K"]
        ideal_p_f = t31d_payload[fix]["p_feasible_qaoa"]
        # Perfectly consistent count
        feas = int(round(k * ideal_p_f))
        synthetic_runs.append(
            {
                "run_id": r["run_id"],
                "fixture_id": fix,
                "slot": r["slot"],
                "shot_budget_K": k,
                "repeat_r": r["repeat_r"],
                "seed": r["seed"],
                "accounting": {
                    "total_shots": k,
                    "feasible_shots": feas,
                    "infeasible_onehot_shots": k - feas,
                    "leakage_shots": 0,
                    "empirical_p_feasible": feas / k,
                    "wilson_ci_95": compute_wilson_score_interval(feas, k),
                },
            }
        )

    assert len(synthetic_runs) == 960
    analysis = analyze_campaign_results({"runs": synthetic_runs})

    assert analysis["verdict"] == "PASS"
    assert analysis["scientific_concordance"] == "SUPPORTED"
    assert "aggregate_summary" in analysis

    agg = analysis["aggregate_summary"]
    assert agg["total_cells_evaluated"] == 96
    assert agg["total_runs_analyzed"] == 960
    assert agg["total_shots_analyzed"] == 1720320
    assert agg["wilson_ci_95_coverage_rate"] == 1.0  # 96/96 covered
    assert agg["bh_fdr_q05_rejections"] == 0
    assert agg["bonferroni_rejections"] == 0
    assert agg["bonferroni_alpha_threshold"] == 0.05 / 96

    # Verify cell evaluation structure
    assert len(analysis["cells"]) == 96
    first_cell = analysis["cells"][0]
    assert first_cell["num_repeats"] == 10
    assert "wilson_ci_95" in first_cell
    assert "exact_binomial_pvalue" in first_cell
    assert "overdispersion" in first_cell
    assert "zero_success_risk" in first_cell
    assert "multiplicity_control" in first_cell

    # Verify explicit scientific limitations
    limits = analysis["scientific_limitations"]
    assert "concordance_interpretation" in limits
    assert "overdispersion_semantics" in limits
    assert "small_count_boundary" in limits
    assert "quantum_advantage_claim" in limits
    assert "STRICTLY NONE" in limits["quantum_advantage_claim"]


# --- 14. Baseline Data Invariance Checks ---

def test_pilot_results_remain_unmodified():
    """Verify that pilot results and telemetry remain byte-for-byte identical."""
    pilot_res_path = ROOT / "experiments/m3/pilot_shot_results.json"
    pilot_tel_path = ROOT / "experiments/m3/pilot_telemetry.json"

    assert pilot_res_path.exists()
    assert pilot_tel_path.exists()

    expected_res_sha256 = "5aeba0847f2131954ffe40f556a91e77673c08c66fb8c9623a7e365174ae7b55"
    expected_tel_sha256 = "ce587efe98e615f5ba41e4e93a291d8ffba414cf1d509a8cc0112925cb41e293"

    actual_res_sha256 = hashlib.sha256(pilot_res_path.read_bytes()).hexdigest()
    actual_tel_sha256 = hashlib.sha256(pilot_tel_path.read_bytes()).hexdigest()

    assert actual_res_sha256 == expected_res_sha256
    assert actual_tel_sha256 == expected_tel_sha256


def test_canonical_task31_results_remain_unmodified():
    """Verify that canonical Task 31B/31C/31D results remain byte-for-byte identical."""
    t31d_path = ROOT / "experiments/task31d/transfer_results.json"
    t31b_path = ROOT / "fixtures/task31b/sha256.json"

    assert t31d_path.exists()
    assert t31b_path.exists()

    expected_t31d_sha256 = "207f06b2b3e304671691d68666585dbae89a089607cb643d860bdca322d8f470"
    expected_t31b_sha256 = "340e600034651963427b381755513d214f9414e673176b8671ba75cfa96229f7"

    actual_t31d_sha256 = hashlib.sha256(t31d_path.read_bytes()).hexdigest()
    actual_t31b_sha256 = hashlib.sha256(t31b_path.read_bytes()).hexdigest()

    assert actual_t31d_sha256 == expected_t31d_sha256
    assert actual_t31b_sha256 == expected_t31b_sha256
