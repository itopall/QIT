"""Milestone M3 / Task 1B: Qiskit Aer Full Campaign Infrastructure (Track 1).

Complete, controlled scientific campaign runner for Gate G-M3-1B:
- Matrix: 32 fixtures x 3 budgets (K in {256, 1024, 4096}) x 10 repeats (r in 0..9).
- Total Runs: Exactly 960.
- Total Shots: Exactly 1,720,320.
- Algorithm: Fixed-angle XY-QAOA, p=1, gamma=5pi/8, beta=15pi/8.
- Simulator: Local noiseless Qiskit Aer (AerSimulator(method='statevector')).
- Default Mode: DRY-RUN ONLY (Locked). Zero Aer simulation executed by default.
- Gate G-M3-1B Authorization: Requires dedicated campaign authorization token; rejects pilot tokens.
- Resource Guards: 30s per-run timeout, 900s campaign watchdog, 1 GiB cgroup v2 RAM ceiling.
- Reliability: Stop-on-first-failure, zero silent retries, atomic checkpoints, strict shot accounting.
- Integrity: Fixture and Task 31D reference SHA-256 validation before execution.
- Final Status: No final PASS verdict without 100% complete, verified 960-run execution.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import qiskit

from experiments.m3.pilot_resource_guard import (
    DEFAULT_MAX_RSS_BYTES,
    CampaignWatchdog,
    CgroupV2Manager,
    inspect_cgroup_environment,
    run_guarded_computation,
)
from experiments.m3.pilot_track1_shots import (
    account_shot_counts,
    build_qaoa_circuit,
    compute_wilson_score_interval,
    decode_mask_to_schedule,
    verify_schedule_with_oracle,
)
from experiments.task29b.offline import candidates, oracle

# Canonical paths
TASK31D_RESULTS_PATH = ROOT / "experiments/task31d/transfer_results.json"
FIXTURES_DIR = ROOT / "fixtures/task31b"
FIXTURES_SHA256_PATH = FIXTURES_DIR / "sha256.json"
DEFAULT_CHECKPOINT_PATH = ROOT / "experiments/m3/campaign_checkpoint.json"
DEFAULT_AUTHORIZATION_PATH = ROOT / "experiments/m3/authorization.json"

# Frozen Protocol Parameters
FROZEN_GAMMA: float = 5 * math.pi / 8
FROZEN_BETA: float = 15 * math.pi / 8
FROZEN_P: int = 1

# Frozen Campaign Experiment Matrix
ALL_FIXTURES: tuple[str, ...] = tuple(f"fixture_{i:02d}" for i in range(1, 33))
ALLOWED_SHOT_BUDGETS: tuple[int, ...] = (256, 1024, 4096)
ALLOWED_REPEATS: tuple[int, ...] = tuple(range(10))

TOTAL_CAMPAIGN_RUNS: int = len(ALL_FIXTURES) * len(ALLOWED_SHOT_BUDGETS) * len(ALLOWED_REPEATS)  # 32 * 3 * 10 = 960
TOTAL_CAMPAIGN_SHOTS: int = len(ALL_FIXTURES) * sum(ALLOWED_SHOT_BUDGETS) * len(ALLOWED_REPEATS)  # 1,720,320

# Resource Ceilings
PER_RUN_TIMEOUT_SEC: float = 30.0
CAMPAIGN_WATCHDOG_SEC: float = 900.0  # 15.0 minutes
MEMORY_LIMIT_BYTES: int = DEFAULT_MAX_RSS_BYTES  # 1 GiB (1,073,741,824 bytes)

# Cryptographic Baseline Digests
TASK31D_EXPECTED_SHA256: str = "207f06b2b3e304671691d68666585dbae89a089607cb643d860bdca322d8f470"

# Authorization Boundary Tokens
# NOTE: The full campaign MUST NOT accept the pilot's authorization token!
# A static token alone is NOT sufficient: separate explicit human authorization artifact is strictly mandatory.
PILOT_AUTHORIZATION_TOKEN: str = "G-M3-1B-PILOT:HUMAN_APPROVED_20261015"
CAMPAIGN_AUTHORIZATION_TOKEN: str = "G-M3-1B-CAMPAIGN:HUMAN_APPROVED_20261015"


class CampaignSecurityError(RuntimeError):
    """Raised when campaign security boundaries, allowlists, or authorization gates are violated."""
    pass


class CampaignIntegrityError(RuntimeError):
    """Raised when fixtures, manifests, checkpoints, or reference SHA-256 digests fail verification."""
    pass


class CampaignDurabilityError(CampaignIntegrityError):
    """Raised when filesystem durability guarantees (e.g. directory fsync) cannot be satisfied."""
    pass


class CampaignExecutionError(RuntimeError):
    """Raised when a run fails during execution, triggering fail-closed stop-on-first-failure."""
    pass


def compute_campaign_seed(slot: int, K: int, r: int) -> int:
    """Derive deterministic seed matching canonical M3 protocol scheme.

    Formula: Seed(slot, K, r) = 20261015 + 10000 * slot + 100 * round(log2(K)) + r
    Ensures disjoint, collision-free seeds across all 960 runs.
    """
    if slot < 1 or slot > 32:
        raise CampaignSecurityError(f"Slot {slot} out of range [1, 32]")
    if K not in ALLOWED_SHOT_BUDGETS:
        raise CampaignSecurityError(f"Shot budget {K} not in allowlist {ALLOWED_SHOT_BUDGETS}")
    if r not in ALLOWED_REPEATS:
        raise CampaignSecurityError(f"Repeat index {r} not in allowlist {ALLOWED_REPEATS}")
    log2_k = int(round(math.log2(K)))
    return 20261015 + 10000 * slot + 100 * log2_k + r


def verify_input_integrity() -> dict[str, Any]:
    """Verify byte-for-byte SHA-256 of Task 31D results and all 32 Task 31B fixtures."""
    # 1. Verify Task 31D results dataset
    if not TASK31D_RESULTS_PATH.exists():
        raise CampaignIntegrityError(f"Task 31D results dataset missing: {TASK31D_RESULTS_PATH}")
    task31d_bytes = TASK31D_RESULTS_PATH.read_bytes()
    task31d_sha256 = hashlib.sha256(task31d_bytes).hexdigest()
    if task31d_sha256 != TASK31D_EXPECTED_SHA256:
        raise CampaignIntegrityError(
            f"Task 31D results SHA-256 mismatch: expected {TASK31D_EXPECTED_SHA256}, got {task31d_sha256}"
        )

    # 2. Verify Task 31B SHA-256 manifest
    if not FIXTURES_SHA256_PATH.exists():
        raise CampaignIntegrityError(f"Task 31B sha256.json manifest missing: {FIXTURES_SHA256_PATH}")
    manifest = json.loads(FIXTURES_SHA256_PATH.read_text(encoding="utf-8"))

    # 3. Verify all 32 fixtures in full campaign
    fixture_hashes = {}
    for fix_id in ALL_FIXTURES:
        if fix_id not in manifest:
            raise CampaignIntegrityError(f"Fixture {fix_id} not in sha256.json manifest")
        cpath = FIXTURES_DIR / fix_id / "canonical.json"
        if not cpath.exists():
            raise CampaignIntegrityError(f"Fixture canonical.json missing for {fix_id}: {cpath}")
        raw_bytes = cpath.read_bytes()
        file_hash = hashlib.sha256(raw_bytes).hexdigest()
        expected_file_hash = manifest[fix_id]["files"]["canonical.json"]
        if file_hash != expected_file_hash:
            raise CampaignIntegrityError(
                f"File hash mismatch for {fix_id}: expected {expected_file_hash}, got {file_hash}"
            )
        fixture_hashes[fix_id] = file_hash

    return {
        "task31d_results_sha256": task31d_sha256,
        "fixtures_verified_count": len(fixture_hashes),
        "fixtures_verified": fixture_hashes,
    }


def load_campaign_fixture(fixture_id: str) -> dict[str, Any]:
    """Load and validate a single canonical campaign fixture."""
    if fixture_id not in ALL_FIXTURES:
        raise CampaignSecurityError(f"Fixture {fixture_id} not in campaign allowlist: {ALL_FIXTURES}")

    cpath = FIXTURES_DIR / fixture_id / "canonical.json"
    if not cpath.exists():
        raise CampaignIntegrityError(f"Fixture file missing: {cpath}")

    payload = json.loads(cpath.read_text(encoding="utf-8"))
    meta = payload.get("metadata", {})
    slot = meta.get("slot")
    expected_slot = int(fixture_id.split("_")[1])

    if slot != expected_slot:
        raise CampaignIntegrityError(
            f"Fixture slot mismatch for {fixture_id}: expected {expected_slot}, got {slot}"
        )

    return payload


def generate_campaign_manifest() -> dict[str, Any]:
    """Generate canonical 960-run full campaign manifest."""
    runs = []
    run_idx = 1
    total_shots = 0
    seen_seeds: set[int] = set()
    seen_combos: set[tuple[str, int, int]] = set()

    for fix_id in ALL_FIXTURES:
        slot = int(fix_id.split("_")[1])
        cpath = FIXTURES_DIR / fix_id / "canonical.json"
        qubits = None
        if cpath.exists():
            try:
                fpayload = json.loads(cpath.read_text(encoding="utf-8"))
                qubits = fpayload.get("metadata", {}).get("n_qubits")
            except Exception:
                qubits = None

        for k in ALLOWED_SHOT_BUDGETS:
            for r in ALLOWED_REPEATS:
                seed = compute_campaign_seed(slot, k, r)
                if seed in seen_seeds:
                    raise CampaignIntegrityError(f"Duplicate seed generated: {seed}")
                seen_seeds.add(seed)

                combo = (fix_id, k, r)
                if combo in seen_combos:
                    raise CampaignIntegrityError(f"Duplicate run configuration combo: {combo}")
                seen_combos.add(combo)

                runs.append(
                    {
                        "run_id": f"run_{run_idx:03d}",
                        "fixture_id": fix_id,
                        "slot": slot,
                        "n_qubits": qubits,
                        "shot_budget_K": k,
                        "repeat_r": r,
                        "seed": seed,
                        "timeout_sec": PER_RUN_TIMEOUT_SEC,
                    }
                )
                total_shots += k
                run_idx += 1

    if len(runs) != TOTAL_CAMPAIGN_RUNS:
        raise CampaignIntegrityError(
            f"Manifest run count mismatch: expected {TOTAL_CAMPAIGN_RUNS}, got {len(runs)}"
        )
    if total_shots != TOTAL_CAMPAIGN_SHOTS:
        raise CampaignIntegrityError(
            f"Manifest total shots mismatch: expected {TOTAL_CAMPAIGN_SHOTS}, got {total_shots}"
        )

    manifest = {
        "milestone": "M3",
        "task": "Task 1B Full Campaign",
        "gate": "G-M3-1B / FULL_CAMPAIGN_SAMPLING",
        "algorithm": {
            "name": "fixed_angle_xy_qaoa",
            "p": FROZEN_P,
            "gamma": FROZEN_GAMMA,
            "beta": FROZEN_BETA,
        },
        "resource_limits": {
            "max_runs": TOTAL_CAMPAIGN_RUNS,
            "max_total_shots": TOTAL_CAMPAIGN_SHOTS,
            "per_run_timeout_sec": PER_RUN_TIMEOUT_SEC,
            "campaign_watchdog_sec": CAMPAIGN_WATCHDOG_SEC,
            "max_rss_bytes": MEMORY_LIMIT_BYTES,
        },
        "total_runs": len(runs),
        "total_shots": total_shots,
        "runs": runs,
    }
    manifest["manifest_sha256"] = compute_manifest_sha256(manifest)
    return manifest


def compute_manifest_sha256(manifest: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 digest of the 960-run campaign manifest."""
    canonical_payload = {
        "algorithm": manifest.get("algorithm"),
        "resource_limits": manifest.get("resource_limits"),
        "total_runs": manifest.get("total_runs"),
        "total_shots": manifest.get("total_shots"),
        "runs": [
            {
                "run_id": r["run_id"],
                "fixture_id": r["fixture_id"],
                "slot": r["slot"],
                "shot_budget_K": r["shot_budget_K"],
                "repeat_r": r["repeat_r"],
                "seed": r["seed"],
            }
            for r in manifest.get("runs", [])
        ],
    }
    encoded = json.dumps(canonical_payload, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def validate_campaign_manifest(manifest: dict[str, Any]) -> None:
    """Validate that campaign manifest strictly satisfies all security, budget, and uniqueness bounds."""
    runs = manifest.get("runs", [])
    if len(runs) != TOTAL_CAMPAIGN_RUNS:
        raise CampaignSecurityError(
            f"Campaign manifest must have exactly {TOTAL_CAMPAIGN_RUNS} runs, got {len(runs)}"
        )

    seen_runs: set[tuple[str, int, int]] = set()
    seen_seeds: set[int] = set()
    seen_run_ids: set[str] = set()
    total_shots = 0

    for expected_idx, r in enumerate(runs, start=1):
        run_id = r.get("run_id")
        fix = r.get("fixture_id")
        k = r.get("shot_budget_K")
        rep = r.get("repeat_r")
        seed = r.get("seed")
        slot = r.get("slot")

        if run_id in seen_run_ids:
            raise CampaignSecurityError(f"Duplicate run_id in manifest: {run_id}")
        seen_run_ids.add(run_id)

        expected_run_id = f"run_{expected_idx:03d}"
        if run_id != expected_run_id:
            raise CampaignSecurityError(f"Run ID mismatch: expected {expected_run_id}, got {run_id}")

        if fix not in ALL_FIXTURES:
            raise CampaignSecurityError(f"Fixture {fix} not in campaign allowlist: {ALL_FIXTURES}")
        if k not in ALLOWED_SHOT_BUDGETS:
            raise CampaignSecurityError(f"Shot budget {k} not in allowlist: {ALLOWED_SHOT_BUDGETS}")
        if rep not in ALLOWED_REPEATS:
            raise CampaignSecurityError(f"Repeat index {rep} not in allowlist: {ALLOWED_REPEATS}")

        expected_slot = int(fix.split("_")[1])
        if slot != expected_slot:
            raise CampaignSecurityError(f"Slot mismatch for {fix}: expected {expected_slot}, got {slot}")

        expected_seed = compute_campaign_seed(slot, k, rep)
        if seed != expected_seed:
            raise CampaignSecurityError(f"Seed {seed} != expected {expected_seed} for {fix}, K={k}, r={rep}")

        if seed in seen_seeds:
            raise CampaignSecurityError(f"Seed collision detected: {seed}")
        seen_seeds.add(seed)

        key = (fix, k, rep)
        if key in seen_runs:
            raise CampaignSecurityError(f"Duplicate run configuration: {key}")
        seen_runs.add(key)

        total_shots += k

    if total_shots != TOTAL_CAMPAIGN_SHOTS:
        raise CampaignSecurityError(
            f"Campaign manifest total shots mismatch: expected {TOTAL_CAMPAIGN_SHOTS}, got {total_shots}"
        )

    expected_hash = compute_manifest_sha256(manifest)
    if "manifest_sha256" in manifest and manifest["manifest_sha256"] != expected_hash:
        raise CampaignSecurityError(
            f"Manifest SHA-256 mismatch: expected {expected_hash}, got {manifest['manifest_sha256']}"
        )


def compute_authorization_signature(
    claims: dict[str, Any],
    secret_key: bytes | str,
) -> str:
    """Compute HMAC-SHA256 signature over minimal canonical authorization scope:
    - gate
    - manifest_sha256
    - max_runs
    - max_total_shots
    - status
    """
    key_bytes = secret_key.encode("utf-8") if isinstance(secret_key, str) else secret_key
    scope = {
        "gate": str(claims["gate"]),
        "manifest_sha256": str(claims["manifest_sha256"]),
        "max_runs": int(claims["max_runs"]),
        "max_total_shots": int(claims["max_total_shots"]),
        "status": str(claims.get("status") or claims.get("approval_status")),
    }
    canonical_bytes = json.dumps(scope, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hmac.new(key_bytes, canonical_bytes, hashlib.sha256).hexdigest()


def verify_human_authorization(
    authorization_path: Path | str,
    manifest: dict[str, Any],
    manifest_sha256: str,
    authorization_token: str | None = None,
    *,
    verification_key: bytes | str | None = None,
) -> dict[str, Any]:
    """Verify separate explicit human authorization record for Gate G-M3-1B.

    FAIL-CLOSED REQUIREMENT:
    A static string token or editable JSON fields alone are strictly INSUFFICIENT to authorize execution.
    A dedicated, valid human approval record bound to Gate G-M3-1B, manifest SHA-256,
    exact run ceiling (960), exact shot budget (1,720,320), and status 'APPROVED' must be verified
    with a cryptographic HMAC-SHA256 signature using an external human verification key.
    """
    auth_file = Path(authorization_path)
    if not auth_file.exists():
        raise CampaignSecurityError(
            f"Human authorization record missing at {auth_file}. "
            "Gate G-M3-1B execution strictly requires a dedicated, valid human approval record. "
            "Static CLI flags or tokens alone cannot authorize simulation."
        )

    try:
        data = json.loads(auth_file.read_text(encoding="utf-8"))
    except Exception as exc:
        raise CampaignSecurityError(f"Corrupted or invalid JSON in authorization record at {auth_file}: {exc}") from exc

    if not isinstance(data, dict):
        raise CampaignSecurityError(f"Authorization record must be a JSON object: {auth_file}")

    # 1. Gate verification
    gate = data.get("gate")
    if gate != "G-M3-1B":
        raise CampaignSecurityError(f"Invalid gate '{gate}' in authorization record; expected 'G-M3-1B'.")

    # 2. Pilot rejection
    if "PILOT" in str(gate).upper() or data.get("is_pilot") is True:
        raise CampaignSecurityError("Pilot authorization artifact rejected for full campaign.")

    # 3. Explicit approval status
    status = data.get("status") or data.get("approval_status")
    if status != "APPROVED" or not data.get("explicit_human_approval", False):
        raise CampaignSecurityError("Explicit human approval is NOT confirmed as APPROVED in authorization record.")

    # 4. Manifest binding
    record_manifest_hash = data.get("manifest_sha256")
    if record_manifest_hash != manifest_sha256:
        raise CampaignSecurityError(
            f"Manifest SHA-256 mismatch in authorization record: expected {manifest_sha256}, got {record_manifest_hash}"
        )

    # 5. Budget binding
    max_runs = data.get("max_runs")
    if max_runs != TOTAL_CAMPAIGN_RUNS:
        raise CampaignSecurityError(f"Authorized max_runs mismatch: expected {TOTAL_CAMPAIGN_RUNS}, got {max_runs}")

    max_shots = data.get("max_total_shots")
    if max_shots != TOTAL_CAMPAIGN_SHOTS:
        raise CampaignSecurityError(f"Authorized max_total_shots mismatch: expected {TOTAL_CAMPAIGN_SHOTS}, got {max_shots}")

    # 6. Target fixtures binding
    target_fixtures_count = data.get("target_fixtures_count")
    if target_fixtures_count != len(ALL_FIXTURES):
        raise CampaignSecurityError(
            f"Authorized fixture count mismatch: expected {len(ALL_FIXTURES)}, got {target_fixtures_count}"
        )

    # 7. Human authority identification
    authorized_by = data.get("authorized_by")
    if not authorized_by or not str(authorized_by).strip():
        raise CampaignSecurityError("Authorization record missing 'authorized_by' human operator identifier.")

    timestamp_iso = data.get("timestamp_iso")
    if not timestamp_iso or not str(timestamp_iso).strip():
        raise CampaignSecurityError("Authorization record missing 'timestamp_iso'.")

    # 8. Token binding check if token provided in record or caller
    if "authorization_token" in data and authorization_token is not None:
        if authorization_token != data["authorization_token"]:
            raise CampaignSecurityError(
                f"Runtime authorization token does not match authorized token bound in {auth_file}."
            )

    # 9. Key check: key must NOT be embedded in source code / git repo
    key = verification_key or os.environ.get("QIT_CAMPAIGN_AUTH_KEY") or os.environ.get("M3_AUTH_KEY")
    if not key:
        raise CampaignSecurityError(
            "Authorization verification key missing or not provided. "
            "Gate G-M3-1B execution requires external human verification key."
        )

    # 10. Cryptographic HMAC signature check (prevents hardcoded tokens and editable JSON from passing alone)
    sig = data.get("signature") or data.get("hmac_sha256")
    if not sig or not isinstance(sig, str):
        raise CampaignSecurityError(
            "Cryptographic signature missing in authorization record. "
            "Static tokens or editable JSON fields alone are strictly INSUFFICIENT for Gate G-M3-1B."
        )

    expected_sig = compute_authorization_signature(
        claims={
            "gate": gate,
            "manifest_sha256": record_manifest_hash,
            "max_runs": max_runs,
            "max_total_shots": max_shots,
            "status": status,
        },
        secret_key=key,
    )
    if not hmac.compare_digest(sig, expected_sig):
        raise CampaignSecurityError(
            "Invalid authorization signature. Cryptographic human approval verification failed."
        )

    return data


class CheckpointManager:
    """Atomic, fail-closed checkpoint persistence manager for full campaign execution."""

    def __init__(self, checkpoint_path: Path | str = DEFAULT_CHECKPOINT_PATH):
        self.checkpoint_path = Path(checkpoint_path)

    def exists(self) -> bool:
        return self.checkpoint_path.exists()

    def load_and_validate(self, manifest: dict[str, Any]) -> dict[str, Any]:
        """Load and validate existing checkpoint against manifest.

        Fail-closed: Any corruption, missing fields, or invalid run references raise CampaignIntegrityError.
        """
        if not self.exists():
            return {
                "checkpoint_version": 1,
                "status": "NOT_STARTED",
                "completed_runs": {},
                "cumulative_shots": 0,
                "total_completed": 0,
                "created_at": time.time(),
                "updated_at": time.time(),
            }

        try:
            raw_text = self.checkpoint_path.read_text(encoding="utf-8")
            data = json.loads(raw_text)
        except Exception as exc:
            raise CampaignIntegrityError(f"Corrupted checkpoint JSON at {self.checkpoint_path}: {exc}") from exc

        # Basic schema validation
        if not isinstance(data, dict):
            raise CampaignIntegrityError(f"Checkpoint root must be a JSON object: {self.checkpoint_path}")

        completed_runs = data.get("completed_runs")
        if not isinstance(completed_runs, dict):
            raise CampaignIntegrityError("Checkpoint missing 'completed_runs' dictionary")

        # Verify each completed run matches manifest
        manifest_runs_by_id = {r["run_id"]: r for r in manifest.get("runs", [])}
        cumulative_shots = 0
        seen_seeds = set()

        for run_id, run_record in completed_runs.items():
            if run_id not in manifest_runs_by_id:
                raise CampaignIntegrityError(f"Checkpoint contains extraneous run_id not in manifest: {run_id}")
            m_run = manifest_runs_by_id[run_id]

            if run_record.get("fixture_id") != m_run["fixture_id"]:
                raise CampaignIntegrityError(f"Fixture mismatch in checkpoint for {run_id}")
            if run_record.get("shot_budget_K") != m_run["shot_budget_K"]:
                raise CampaignIntegrityError(f"Shot budget mismatch in checkpoint for {run_id}")
            if run_record.get("repeat_r") != m_run["repeat_r"]:
                raise CampaignIntegrityError(f"Repeat index mismatch in checkpoint for {run_id}")
            if run_record.get("seed") != m_run["seed"]:
                raise CampaignIntegrityError(f"Seed mismatch in checkpoint for {run_id}")

            seed = run_record["seed"]
            if seed in seen_seeds:
                raise CampaignIntegrityError(f"Duplicate seed found in checkpoint: {seed}")
            seen_seeds.add(seed)

            # Check shot conservation in accounting
            accounting = run_record.get("accounting", {})
            k = m_run["shot_budget_K"]
            if accounting.get("total_shots") != k:
                raise CampaignIntegrityError(f"Shot accounting discrepancy for {run_id}")
            feas = accounting.get("feasible_shots", 0)
            infeas = accounting.get("infeasible_onehot_shots", 0)
            leak = accounting.get("leakage_shots", 0)
            if feas + infeas + leak != k:
                raise CampaignIntegrityError(f"Shot conservation violation in checkpoint for {run_id}")

            cumulative_shots += k

        recorded_shots = data.get("cumulative_shots", 0)
        if recorded_shots != cumulative_shots:
            raise CampaignIntegrityError(
                f"Checkpoint cumulative shots mismatch: recorded {recorded_shots} != calculated {cumulative_shots}"
            )

        if len(completed_runs) != data.get("total_completed", len(completed_runs)):
            raise CampaignIntegrityError("Checkpoint total_completed count mismatch")

        return data

    def save_atomic(self, state: dict[str, Any]) -> None:
        """Atomically persist checkpoint using write-temp-then-rename and directory fsync.

        Durability Semantics & Operating System Boundaries:
        1. Write payload to temporary file in the identical parent directory.
        2. Flush Python user-space buffer and invoke os.fsync(tf.fileno()) to force the OS kernel
           to commit dirty page cache buffers to the underlying storage device.
        3. Atomically replace the destination file via os.replace(temp_path, self.checkpoint_path).
        4. Open the parent directory and invoke os.fsync(dir_fd) to ensure the directory entry
           update is committed to non-volatile storage metadata on POSIX filesystems.

        Operating System & Hardware Limitations:
        While fsync on file and directory commits state down to disk controller buffers on POSIX
        filesystems (ext4, xfs), hardware storage controllers with volatile write caches, lack of
        FUA (Force Unit Access) support in drive firmware, or sudden total power loss before drive
        write-buffer drain can still compromise byte integrity at the hardware layer. Absolute
        zero-loss guarantees under catastrophic hardware failure cannot be provided purely by
        user-space software.
        """
        state["updated_at"] = time.time()
        parent_dir = self.checkpoint_path.parent
        parent_dir.mkdir(parents=True, exist_ok=True)

        payload_bytes = json.dumps(state, indent=2).encode("utf-8")

        # 1. Write to temporary file in the same directory to guarantee atomic replace
        with tempfile.NamedTemporaryFile("wb", dir=parent_dir, delete=False, prefix="cp_tmp_", suffix=".json") as tf:
            tf.write(payload_bytes)
            tf.flush()
            os.fsync(tf.fileno())
            temp_path = Path(tf.name)

        # 2. Atomic replacement
        os.replace(temp_path, self.checkpoint_path)

        # 3. Directory fsync for directory entry persistence (fail-closed: do not silently swallow OSError)
        try:
            flags = os.O_RDONLY
            if hasattr(os, "O_DIRECTORY"):
                flags |= os.O_DIRECTORY
            dir_fd = os.open(str(parent_dir), flags)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError as exc:
            raise CampaignDurabilityError(
                f"Directory fsync failed for {parent_dir}; checkpoint cannot be considered durably persisted: {exc}"
            ) from exc


def execute_campaign_shot_run(
    run_config: dict[str, Any],
    problem: dict[str, Any],
    threshold_T: int,
    feasible_masks: set[int],
    *,
    capability_token: str | None = None,
    enforce_authorization_lock: bool = True,
) -> dict[str, Any]:
    """Execute a single Aer shot simulation run under strict security guard.

    THIS FUNCTION WILL FAIL CLOSED AND REFUSE EXECUTION UNLESS EXPLICITLY AUTHORIZED
    UNDER GATE G-M3-1B-CAMPAIGN.
    Rejects pilot authorization tokens and unauthorized calls.
    """
    if enforce_authorization_lock:
        raise CampaignSecurityError(
            "Aer shot execution is strictly UNAUTHORIZED under Gate G-M3-1B (Status: SIMULATION_NOT_AUTHORIZED). "
            "Approval of Gate G-M3-1B by Human Operator and Research Auditor is required."
        )

    if capability_token == PILOT_AUTHORIZATION_TOKEN:
        raise CampaignSecurityError(
            "Pilot authorization token rejected for full campaign. "
            "Full campaign execution requires dedicated Gate G-M3-1B token."
        )

    if capability_token != CAMPAIGN_AUTHORIZATION_TOKEN:
        raise CampaignSecurityError(
            "Invalid or missing campaign authorization token. Execution blocked."
        )

    # Validate run parameters
    fix_id = run_config.get("fixture_id")
    if fix_id not in ALL_FIXTURES:
        raise CampaignSecurityError(f"Fixture {fix_id} not in allowlist {ALL_FIXTURES}")
    k = run_config.get("shot_budget_K")
    if k not in ALLOWED_SHOT_BUDGETS:
        raise CampaignSecurityError(f"Shot budget {k} not in allowlist {ALLOWED_SHOT_BUDGETS}")
    rep = run_config.get("repeat_r")
    if rep not in ALLOWED_REPEATS:
        raise CampaignSecurityError(f"Repeat {rep} not in allowlist {ALLOWED_REPEATS}")
    slot = run_config.get("slot")
    expected_seed = compute_campaign_seed(slot, k, rep)
    seed = run_config.get("seed")
    if seed != expected_seed:
        raise CampaignSecurityError(f"Seed {seed} != expected {expected_seed}")

    # Build QAOA circuit using shared adapter from pilot infrastructure
    circuit, meta = build_qaoa_circuit(problem, threshold_T, gamma=FROZEN_GAMMA, beta=FROZEN_BETA, p=FROZEN_P)

    # Initialize AerSimulator (strictly gated)
    from qiskit_aer import AerSimulator

    simulator = AerSimulator(method="statevector", seed_simulator=seed)
    sim_circuit = circuit.decompose()
    job = simulator.run(sim_circuit, shots=k)
    result = job.result()
    counts = result.get_counts()

    # Full shot accounting
    accounting = account_shot_counts(
        counts=counts,
        variables=meta["variables"],
        problem=problem,
        feasible_masks=feasible_masks,
        total_shots=k,
    )

    return {
        "run_id": run_config.get("run_id"),
        "fixture_id": fix_id,
        "slot": slot,
        "n_qubits": meta["n_qubits"],
        "shot_budget_K": k,
        "repeat_r": rep,
        "seed": seed,
        "counts": counts,
        "accounting": accounting,
        "circuit_depth": meta["depth"],
        "circuit_num_gates": meta["num_gates"],
    }


def run_campaign(
    manifest: dict[str, Any] | None = None,
    *,
    dry_run: bool = True,
    authorize_simulation: bool = False,
    execute: bool = False,
    authorization_token: str | None = None,
    authorization_path: Path | str = DEFAULT_AUTHORIZATION_PATH,
    checkpoint_path: Path | str = DEFAULT_CHECKPOINT_PATH,
    mock_run_executor: Callable[..., dict[str, Any]] | None = None,
    verification_key: bytes | str | None = None,
) -> dict[str, Any]:
    """Execute Task 1B Full Campaign under strict security, resource, and durability rules.

    DEFAULT BEHAVIOR: Dry-run only. Zero Aer simulation executed.
    Real simulation requires explicit human authorization and future gate unlocking.
    Stop on first failure: Any failure terminates campaign immediately with zero silent retries.
    """
    # 1. Input integrity verification
    integrity = verify_input_integrity()

    # 2. Manifest generation and strict validation
    campaign_manifest = manifest or generate_campaign_manifest()
    validate_campaign_manifest(campaign_manifest)
    manifest_sha256 = campaign_manifest.get("manifest_sha256", compute_manifest_sha256(campaign_manifest))

    # 3. Checkpoint loading and validation
    cp_mgr = CheckpointManager(checkpoint_path)
    checkpoint_data = cp_mgr.load_and_validate(campaign_manifest)

    # 4. Host cgroup v2 environment inspection
    cgroup_env = inspect_cgroup_environment()

    # 5. Dry-run mode enforcement
    if dry_run or not execute or not authorize_simulation:
        return {
            "verdict": "READY",
            "execution_mode": "DRY_RUN",
            "simulation_authorized": False,
            "gate": "G-M3-1B / FULL_CAMPAIGN_PREPARATION",
            "status": "SIMULATION_NOT_AUTHORIZED",
            "integrity_verification": integrity,
            "campaign_manifest_summary": {
                "manifest_sha256": manifest_sha256,
                "total_runs": campaign_manifest["total_runs"],
                "total_shots": campaign_manifest["total_shots"],
                "fixtures_count": len(ALL_FIXTURES),
                "shot_budgets": list(ALLOWED_SHOT_BUDGETS),
                "repeats_per_cell": len(ALLOWED_REPEATS),
            },
            "checkpoint_status": {
                "exists": cp_mgr.exists(),
                "total_completed": checkpoint_data.get("total_completed", 0),
                "cumulative_shots": checkpoint_data.get("cumulative_shots", 0),
            },
            "cgroup_environment": cgroup_env,
            "shots_executed": 0,
            "runs_executed": 0,
            "message": "Dry-run completed successfully. All allowlists, manifest, and integrity checks passed. Simulation not authorized.",
        }

    # 6. Fail-closed: Reject pilot token explicitly
    if authorization_token == PILOT_AUTHORIZATION_TOKEN:
        raise CampaignSecurityError(
            "Pilot authorization token rejected for full campaign. "
            "Full campaign execution requires dedicated Gate G-M3-1B token and human authorization record."
        )

    # 7. Fail-closed: Explicit separate human authorization record verification
    # A static token or CLI flag alone is strictly INSUFFICIENT.
    human_auth_record = verify_human_authorization(
        authorization_path=authorization_path,
        manifest=campaign_manifest,
        manifest_sha256=manifest_sha256,
        authorization_token=authorization_token,
        verification_key=verification_key,
    )

    # 8. Fail-closed cgroup v2 verification (if not running with custom mock)
    if mock_run_executor is None and cgroup_env.get("delegation_status") != "DELEGATION_AVAILABLE":
        raise CampaignSecurityError(
            "Cgroup v2 delegation is unavailable; cannot enforce physical RSS ceiling. Simulation blocked."
        )

    # 9. Campaign Execution Setup
    task31d_payload = json.loads(TASK31D_RESULTS_PATH.read_text(encoding="utf-8"))
    task31d_fixtures = task31d_payload.get("fixtures", {})

    watchdog = CampaignWatchdog(CAMPAIGN_WATCHDOG_SEC)
    watchdog.start()
    cgroup_mgr = CgroupV2Manager()

    completed_runs_map = dict(checkpoint_data.get("completed_runs", {}))
    cumulative_shots = checkpoint_data.get("cumulative_shots", 0)

    checkpoint_data["status"] = "IN_PROGRESS"

    # Pre-cache problem and oracle masks for efficiency
    fixture_cache: dict[str, tuple[dict[str, Any], int, set[int]]] = {}
    for fix_id in ALL_FIXTURES:
        fpayload = load_campaign_fixture(fix_id)
        prob = fpayload["problem"]
        thresh_t = fpayload["threshold_T"]
        cands = candidates(prob, thresh_t)
        indep = oracle(prob, thresh_t, cands)
        feasible_masks = set(indep["feasible_masks"])
        fixture_cache[fix_id] = (prob, thresh_t, feasible_masks)

    runs_to_execute = [r for r in campaign_manifest["runs"] if r["run_id"] not in completed_runs_map]

    for run_cfg in runs_to_execute:
        # Check cumulative watchdog ceiling before launching next run
        watchdog.check()

        # Stop-on-first-failure guarantee: If any error occurs, do not catch/retry silently
        run_id = run_cfg["run_id"]
        fix_id = run_cfg["fixture_id"]
        k = run_cfg["shot_budget_K"]

        # Budget ceiling check
        if cumulative_shots + k > TOTAL_CAMPAIGN_SHOTS:
            raise CampaignSecurityError(
                f"Shot budget limit exceeded: {cumulative_shots + k} > {TOTAL_CAMPAIGN_SHOTS}"
            )

        problem, threshold_t, feasible_masks = fixture_cache[fix_id]

        try:
            if mock_run_executor is not None:
                # Used in simulation-free testing
                run_output = mock_run_executor(run_cfg, problem, threshold_t, feasible_masks)
            else:
                guarded_res = run_guarded_computation(
                    target_fn=execute_campaign_shot_run,
                    args=(run_cfg, problem, threshold_t, feasible_masks),
                    kwargs={
                        "capability_token": authorization_token,
                        "enforce_authorization_lock": False,
                    },
                    timeout_sec=PER_RUN_TIMEOUT_SEC,
                    watchdog=watchdog,
                    max_rss_bytes=MEMORY_LIMIT_BYTES,
                    enforce_cgroup=True,
                    cgroup_manager=cgroup_mgr,
                )
                run_output = guarded_res["result"]
                run_output["telemetry"] = {
                    "wall_time_sec": guarded_res["wall_time_sec"],
                    "peak_rss_bytes": guarded_res["peak_rss_bytes"],
                    "peak_rss_kib": guarded_res["peak_rss_kib"],
                    "exit_code": guarded_res["exit_code"],
                    "termination_signal": guarded_res["termination_signal"],
                    "terminal_status": guarded_res["terminal_status"],
                }

            # Enforce canonical metadata on run_output
            run_output["run_id"] = run_id
            run_output["fixture_id"] = fix_id
            run_output["slot"] = run_cfg["slot"]
            run_output["shot_budget_K"] = k
            run_output["repeat_r"] = run_cfg["repeat_r"]
            run_output["seed"] = run_cfg["seed"]

            # Verification of shot conservation
            acc = run_output["accounting"]
            if acc["feasible_shots"] + acc["infeasible_onehot_shots"] + acc["leakage_shots"] != k:
                raise CampaignIntegrityError(f"Shot conservation failed for run {run_id}")

            # Comparison against Task 31D ideal reference
            ideal_data = task31d_fixtures.get(fix_id, {})
            ideal_p_f = ideal_data.get("p_feasible_qaoa")
            obs_p_f = acc["empirical_p_feasible"]
            diff_p_f = (obs_p_f - ideal_p_f) if ideal_p_f is not None else None
            wilson_low, wilson_high = acc["wilson_ci_95"]
            covers = (wilson_low <= ideal_p_f <= wilson_high) if ideal_p_f is not None else False

            run_output["comparison"] = {
                "task31d_ideal_p_f": ideal_p_f,
                "task31d_p_uniform": ideal_data.get("p_uniform"),
                "observed_p_f": obs_p_f,
                "delta_vs_ideal": diff_p_f,
                "wilson_ci_95": [wilson_low, wilson_high],
                "covers_ideal": covers,
            }

            # Update checkpoint state and persist atomically
            completed_runs_map[run_id] = run_output
            cumulative_shots += k

            checkpoint_data["completed_runs"] = completed_runs_map
            checkpoint_data["total_completed"] = len(completed_runs_map)
            checkpoint_data["cumulative_shots"] = cumulative_shots
            cp_mgr.save_atomic(checkpoint_data)

        except Exception as exc:
            # STOP ON FIRST FAILURE: Record status in checkpoint, do NOT retry, fail closed immediately
            checkpoint_data["status"] = "STOPPED_ON_FAILURE"
            checkpoint_data["failure_details"] = {
                "failed_run_id": run_id,
                "fixture_id": fix_id,
                "error": str(exc),
                "timestamp": time.time(),
            }
            try:
                cp_mgr.save_atomic(checkpoint_data)
            except Exception:
                pass
            raise CampaignExecutionError(f"Campaign halted on first failure at {run_id} ({fix_id}): {exc}") from exc

    total_wall_time = watchdog.elapsed()
    total_completed = len(completed_runs_map)

    # STRICT REQUIREMENT: No final PASS verdict unless 100% of 960 runs completed!
    if total_completed != TOTAL_CAMPAIGN_RUNS or cumulative_shots != TOTAL_CAMPAIGN_SHOTS:
        checkpoint_data["status"] = "INCOMPLETE"
        cp_mgr.save_atomic(checkpoint_data)
        return {
            "verdict": "INCOMPLETE",
            "gate": "G-M3-1B / CAMPAIGN_INCOMPLETE",
            "execution_mode": "REAL_AER_SIMULATION",
            "simulation_authorized": True,
            "total_completed": total_completed,
            "total_planned": TOTAL_CAMPAIGN_RUNS,
            "cumulative_shots": cumulative_shots,
            "total_planned_shots": TOTAL_CAMPAIGN_SHOTS,
            "message": f"Campaign partial: {total_completed}/{TOTAL_CAMPAIGN_RUNS} runs completed.",
        }

    checkpoint_data["status"] = "COMPLETED"
    cp_mgr.save_atomic(checkpoint_data)

    return {
        "verdict": "PASS",
        "gate": "G-M3-1B / FULL_CAMPAIGN_EXECUTION",
        "execution_mode": "REAL_AER_SIMULATION",
        "simulation_authorized": True,
        "authorization_scope": {
            "authority": "HUMAN_APPROVED — FULL G-M3-1B AER CAMPAIGN",
            "fixtures": list(ALL_FIXTURES),
            "shot_budgets": list(ALLOWED_SHOT_BUDGETS),
            "allowed_repeats": list(ALLOWED_REPEATS),
            "total_runs": total_completed,
            "total_shots": cumulative_shots,
        },
        "integrity_verification": integrity,
        "campaign_telemetry": {
            "total_wall_time_sec": total_wall_time,
            "watchdog_limit_sec": CAMPAIGN_WATCHDOG_SEC,
            "peak_rss_kib_across_runs": max(
                (r.get("telemetry", {}).get("peak_rss_kib", 0) for r in completed_runs_map.values()),
                default=0,
            ),
        },
        "qiskit_version": str(getattr(qiskit, "__version__", "unknown")),
        "runs": [completed_runs_map[r["run_id"]] for r in campaign_manifest["runs"]],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="M3 Task 1B Full Campaign: 960-run Aer Shot Sampling Infrastructure")
    parser.add_argument("--dry-run", action="store_true", default=False, help="Perform dry-run without simulation")
    parser.add_argument("--execute", action="store_true", default=False, help="Attempt execution (strictly blocked without authorization)")
    parser.add_argument("--authorize-simulation", action="store_true", default=False, help="Explicit authorization flag")
    parser.add_argument("--authorization-token", type=str, default=None, help="Explicit campaign authorization token")
    parser.add_argument("--verification-key", type=str, default=None, help="External human authorization verification key")
    parser.add_argument("--authorization-path", type=str, default=str(DEFAULT_AUTHORIZATION_PATH), help="Path to human authorization artifact")
    parser.add_argument("--checkpoint-path", type=str, default=str(DEFAULT_CHECKPOINT_PATH), help="Path to atomic checkpoint file")
    parser.add_argument("--json", action="store_true", default=False, help="Output machine-readable JSON")
    cli_args = parser.parse_args()

    is_dry_run = True if not cli_args.execute else cli_args.dry_run

    try:
        result = run_campaign(
            dry_run=is_dry_run,
            authorize_simulation=cli_args.authorize_simulation,
            execute=cli_args.execute,
            authorization_token=cli_args.authorization_token,
            authorization_path=cli_args.authorization_path,
            checkpoint_path=cli_args.checkpoint_path,
            verification_key=cli_args.verification_key,
        )
        if cli_args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"VERDICT: {result['verdict']}")
            print(f"EXECUTION MODE: {result['execution_mode']}")
            print(f"GATE: {result['gate']}")
            print(f"STATUS: {result.get('status', result['verdict'])}")
            if "campaign_manifest_summary" in result:
                print(f"TOTAL RUNS IN MANIFEST: {result['campaign_manifest_summary']['total_runs']}")
                print(f"TOTAL SHOTS IN MANIFEST: {result['campaign_manifest_summary']['total_shots']}")
            elif "authorization_scope" in result:
                print(f"ACTUAL RUNS: {result['authorization_scope']['total_runs']}")
                print(f"ACTUAL TOTAL SHOTS: {result['authorization_scope']['total_shots']}")
            print(f"SHOTS EXECUTED: {result.get('shots_executed', result.get('authorization_scope', {}).get('total_shots', 0))}")
            if "cgroup_environment" in result:
                print(f"CGROUP DELEGATION: {result['cgroup_environment']['delegation_status']}")
            print(f"MESSAGE: {result.get('message', 'Campaign completed successfully.')}")
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
