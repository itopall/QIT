"""Task 31D: Strong Authorization Barrier.

Validates that any attempt to execute real QAOA statevector simulations is
bound by a verified, non-trivial cryptographic authorization artifact.
Missing, malformed, forged, or stale artifacts terminate fail-closed immediately.
No bypass, debug flag, or environment variable override is permitted.
"""

from __future__ import annotations

import copy
import errno
import hashlib
import hmac
import json
import math
import os
import subprocess
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]

TASK31A_MANIFEST_DIGEST = "5842812a24f5b3e3cf424737b0706a200289e2e1862f3dea8d5540fa6e8d258d"
TASK31B_FIXTURES_DIGEST = "340e600034651963427b381755513d214f9414e673176b8671ba75cfa96229f7"
AUTHORIZED_FIXTURES: tuple[str, ...] = tuple(f"fixture_{i:02d}" for i in range(1, 33))
PRODUCTION_LEDGER_RELPATH = "experiments/task31d/budget.sqlite3"
DEFAULT_AUTH_PATH = ROOT / "experiments/task31d/authorization.json"
PRODUCTION_LEDGER_PATH = (ROOT / PRODUCTION_LEDGER_RELPATH).resolve()

FROZEN_GAMMA = 5 * math.pi / 8
FROZEN_BETA = 15 * math.pi / 8
FROZEN_P = 1
FROZEN_EVALUATOR_ID = "ideal_statevector_qaoa_p1"
EXPECTED_EXPERIMENT_ID = "Task 31D-E2"
EXPECTED_SCOPE = "production_experiment_execution"


class UnauthorizedExecutionError(RuntimeError):
    """Raised when execution authorization is absent, malformed, forged, or invalid."""
    pass


class ExecutionCapabilityError(RuntimeError):
    """Raised when an execution capability is missing, forged, mismatched, stale, reused, or invalid."""
    pass


def verify_production_ledger_path(path: Path | str) -> Path:
    """Verify that path refers to the canonical production SQLite ledger.

    Rejects symlinks, parent directory symlinks, alternate database files,
    and relative-path alias trickery.
    """
    p = Path(path)
    if p.is_symlink():
        raise ExecutionCapabilityError(
            f"Security violation: production ledger path must not be a symlink: {path}"
        )
    if p.parent.is_symlink():
        raise ExecutionCapabilityError(
            f"Security violation: production ledger parent directory must not be a symlink: {p.parent}"
        )
    resolved = p.resolve()
    if resolved != PRODUCTION_LEDGER_PATH:
        raise ExecutionCapabilityError(
            f"Security violation: path '{path}' (resolved: '{resolved}') is not the canonical production ledger ('{PRODUCTION_LEDGER_PATH}')."
        )
    return resolved


class QuantumExecutionCapability:
    """Narrow execution capability authorizing a single real statevector evolution attempt.

    Binds the approved human authorization claims, the canonical production ledger,
    the specific fixture, the reservation ID, and the atomic claim token.
    """

    def __init__(
        self,
        fixture_id: str,
        reservation_id: str,
        claim_token: str,
        ledger_path: Path | str,
        authorization_claims: dict[str, Any],
        evaluator_id: str = FROZEN_EVALUATOR_ID,
        approved_revision: str | None = None,
    ):
        self._fixture_id = str(fixture_id)
        self._reservation_id = str(reservation_id)
        self._claim_token = str(claim_token)
        self._ledger_path = Path(ledger_path)
        self._authorization_claims = copy.deepcopy(authorization_claims)
        self._evaluator_id = str(evaluator_id)
        self._approved_revision = str(approved_revision or authorization_claims.get("approved_revision", ""))
        self._consumed = False

    @property
    def fixture_id(self) -> str:
        return self._fixture_id

    @property
    def reservation_id(self) -> str:
        return self._reservation_id

    @property
    def claim_token(self) -> str:
        return self._claim_token

    @property
    def ledger_path(self) -> Path:
        return self._ledger_path

    @property
    def authorization_claims(self) -> dict[str, Any]:
        return copy.deepcopy(self._authorization_claims)

    @property
    def evaluator_id(self) -> str:
        return self._evaluator_id

    @property
    def approved_revision(self) -> str:
        return self._approved_revision

    @property
    def is_consumed(self) -> bool:
        return self._consumed

    def mark_consumed(self) -> None:
        if self._consumed:
            raise ExecutionCapabilityError("Reused reservation rejected: capability has already been consumed.")
        self._consumed = True


def verify_reservation_record(
    db_path: Path | str,
    fixture_id: str,
    reservation_id: str,
    claim_token: str | None = None,
) -> None:
    """Verify SQLite reservation state on disk.

    Ensures:
    - Database exists.
    - Fixture reservation exists.
    - Status is 'CLAIMED' and claimed_at IS NOT NULL.
    - Status is not 'COMPLETED', 'FAILED', or 'RESULT_PERSISTENCE_FAILED'.
    - If claim_token is provided, it matches the recorded claim_token.
    - Budget row has used == 1, lifecycle_state == 'CLAIMED', active_reservation_id == reservation_id.
    - Fixture has no completed result in completed_results.
    """
    path = Path(db_path)
    if not path.exists():
        raise ExecutionCapabilityError(f"Ledger database does not exist: {path}")

    import sqlite3

    with sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True) as conn:
        # Check budget table
        try:
            b_row = conn.execute(
                "SELECT used, limit_count, lifecycle_state, active_reservation_id FROM budget WHERE fixture = ?",
                (fixture_id,),
            ).fetchone()
        except sqlite3.OperationalError as exc:
            raise ExecutionCapabilityError(f"Failed to query budget table: {exc}") from exc

        if b_row is None:
            raise ExecutionCapabilityError(f"No budget record committed for fixture {fixture_id}.")

        used, limit_count, b_state, active_res_id = b_row
        if used != 1:
            raise ExecutionCapabilityError(f"Invalid budget usage for {fixture_id}: used={used} != 1.")
        if active_res_id != reservation_id:
            raise ExecutionCapabilityError(
                f"Active reservation mismatch for {fixture_id}: {active_res_id} != {reservation_id}."
            )
        if b_state == "COMPLETED":
            raise ExecutionCapabilityError(f"Already completed reservation rejected for {fixture_id}.")
        if b_state in ("FAILED", "RESULT_PERSISTENCE_FAILED"):
            raise ExecutionCapabilityError(f"Failed reservation rejected for {fixture_id}: state={b_state}.")
        if b_state not in ("CLAIMED", "ADMITTED"):
            raise ExecutionCapabilityError(
                f"Reservation for {fixture_id} is in state '{b_state}', expected 'CLAIMED'."
            )

        # Check reservations table
        try:
            r_row = conn.execute(
                "SELECT status, claimed_at, claim_token FROM reservations WHERE reservation_id = ? AND fixture = ?",
                (reservation_id, fixture_id),
            ).fetchone()
        except sqlite3.OperationalError as exc:
            raise ExecutionCapabilityError(f"Failed to query reservations table: {exc}") from exc

        if r_row is None:
            raise ExecutionCapabilityError(f"Reservation record {reservation_id} not found for {fixture_id}.")

        r_status, r_claimed_at, r_claim_token = r_row
        if r_status == "COMPLETED":
            raise ExecutionCapabilityError(f"Already completed reservation rejected: {reservation_id}.")
        if r_status in ("FAILED", "RESULT_PERSISTENCE_FAILED"):
            raise ExecutionCapabilityError(f"Failed reservation rejected: {reservation_id} (status={r_status}).")
        if r_status not in ("CLAIMED", "ADMITTED") or r_claimed_at is None:
            raise ExecutionCapabilityError(
                f"Reservation {reservation_id} has not been claimed for execution (status={r_status})."
            )
        if claim_token is not None and r_claim_token != claim_token:
            raise ExecutionCapabilityError(
                f"Forged capability rejected: claim token mismatch for reservation {reservation_id}."
            )

        # Check completed_results table
        try:
            c_row = conn.execute(
                "SELECT 1 FROM completed_results WHERE fixture = ?",
                (fixture_id,),
            ).fetchone()
            if c_row is not None:
                raise ExecutionCapabilityError(
                    f"Already completed reservation rejected: fixture {fixture_id} already has a committed result."
                )
        except sqlite3.OperationalError:
            pass


def verify_execution_capability(
    capability: Any,
    prepared: dict[str, Any],
    allow_custom_ledger_for_test: bool = False,
) -> None:
    """Verify execution capability against all human authorization, revision, fixture, and SQLite claims."""
    # 1. Type validation
    if capability is None:
        raise ExecutionCapabilityError(
            "Guarded execution error: valid execution capability required (valid reservation_token required). "
            "Caller-controlled reservation tokens are strictly forbidden."
        )
    if not isinstance(capability, QuantumExecutionCapability):
        raise ExecutionCapabilityError(
            f"Arbitrary reservation token rejected: expected QuantumExecutionCapability, got {type(capability).__name__}. "
            f"Valid execution capability required (valid reservation_token required)."
        )

    # 2. In-memory single-use guard
    if capability.is_consumed:
        raise ExecutionCapabilityError("Reused reservation rejected: capability has already been consumed.")

    # 3. Fixture binding
    prep_fixture = prepared.get("problem_id")
    if capability.fixture_id != prep_fixture:
        raise ExecutionCapabilityError(
            f"Capability for another fixture rejected: capability fixture '{capability.fixture_id}' != prepared fixture '{prep_fixture}'."
        )

    # 4. Evaluator identity
    if capability.evaluator_id != FROZEN_EVALUATOR_ID:
        raise ExecutionCapabilityError(
            f"Capability for incorrect evaluator identity rejected: '{capability.evaluator_id}' != '{FROZEN_EVALUATOR_ID}'."
        )
    prep_eval = prepared.get("metadata", {}).get("evaluator_id")
    if prep_eval != FROZEN_EVALUATOR_ID:
        raise ExecutionCapabilityError(
            f"Prepared evaluator identity mismatch: '{prep_eval}' != '{FROZEN_EVALUATOR_ID}'."
        )

    # 5. Scientific configuration
    if prepared.get("p") != FROZEN_P:
        raise ExecutionCapabilityError(f"Scientific configuration mismatch: p={prepared.get('p')} != {FROZEN_P}.")
    if abs(prepared.get("gamma", 0.0) - FROZEN_GAMMA) > 1e-12:
        raise ExecutionCapabilityError(f"Scientific configuration mismatch: gamma={prepared.get('gamma')} != {FROZEN_GAMMA}.")
    if abs(prepared.get("beta", 0.0) - FROZEN_BETA) > 1e-12:
        raise ExecutionCapabilityError(f"Scientific configuration mismatch: beta={prepared.get('beta')} != {FROZEN_BETA}.")

    # 6. Authorization claims
    claims = capability.authorization_claims
    if not isinstance(claims, dict):
        raise ExecutionCapabilityError("Missing or malformed authorization claims in capability.")

    if claims.get("experiment_id") != EXPECTED_EXPERIMENT_ID:
        raise ExecutionCapabilityError(
            f"Capability for another experiment rejected: experiment_id '{claims.get('experiment_id')}' != '{EXPECTED_EXPERIMENT_ID}'."
        )
    if claims.get("scope") != EXPECTED_SCOPE:
        raise ExecutionCapabilityError(
            f"Invalid execution scope in capability: '{claims.get('scope')}' != '{EXPECTED_SCOPE}'."
        )
    if claims.get("task31a_manifest_sha256") != TASK31A_MANIFEST_DIGEST:
        raise ExecutionCapabilityError("Stale or invalid Task 31A manifest digest in capability claims.")
    if claims.get("task31b_fixtures_sha256") != TASK31B_FIXTURES_DIGEST:
        raise ExecutionCapabilityError("Stale or invalid Task 31B fixtures digest in capability claims.")
    if capability.fixture_id not in claims.get("authorized_fixtures", []):
        raise ExecutionCapabilityError(f"Fixture '{capability.fixture_id}' not authorized in claims.")

    current_head = get_current_git_head()
    if claims.get("approved_revision") != current_head:
        raise ExecutionCapabilityError(
            f"Capability for stale Git revision rejected: claims approved for '{claims.get('approved_revision')}', current HEAD is '{current_head}'."
        )
    if capability.approved_revision != current_head:
        raise ExecutionCapabilityError(
            f"Capability for stale Git revision rejected: capability approved for '{capability.approved_revision}', current HEAD is '{current_head}'."
        )

    # 7. Production ledger path
    if not allow_custom_ledger_for_test:
        verify_production_ledger_path(capability.ledger_path)

    # 8. Database records: atomically admit execution in durable SQLite state
    from experiments.task31d.budget import admit_execution_reservation
    admit_execution_reservation(
        capability.ledger_path,
        capability.fixture_id,
        capability.reservation_id,
        capability.claim_token,
    )

    # 9. Mark consumed
    capability.mark_consumed()


def get_current_git_head() -> str:
    """Read the current git commit revision directly from git."""
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip()
    except Exception as exc:
        raise UnauthorizedExecutionError(f"Cannot determine git HEAD: {exc}") from exc


def compute_authorization_digest(claims: dict[str, Any], secret: bytes) -> str:
    """Compute HMAC-SHA256 signature over canonically serialized claims."""
    canonical_bytes = json.dumps(
        claims, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")
    return hmac.new(secret, canonical_bytes, hashlib.sha256).hexdigest()


def validate_authorization(
    auth_path: Path | None = None,
    secret: bytes | None = None,
    current_head: str | None = None,
) -> dict[str, Any]:
    """Validate the production authorization artifact against all scientific and revision bindings.

    Fails closed if:
    - Artifact does not exist
    - Malformed JSON
    - Experiment ID != 'Task 31D-E2'
    - Task 31A protocol manifest digest mismatch
    - Task 31B fixture inventory digest mismatch
    - Evaluator identity mismatch
    - Gamma, beta, or depth p mismatch
    - Authorized fixtures list mismatch
    - Production ledger path mismatch
    - Git revision mismatch against current HEAD
    - Cryptographic HMAC signature invalid or unverified
    """
    path = auth_path or DEFAULT_AUTH_PATH
    if not path.exists():
        raise UnauthorizedExecutionError(
            f"Execution authorization artifact missing at {path}. "
            f"{EXPECTED_EXPERIMENT_ID} requires separate explicit human authorization."
        )

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise UnauthorizedExecutionError(f"Malformed authorization artifact: {exc}") from exc

    if not isinstance(payload, dict):
        raise UnauthorizedExecutionError("Authorization artifact must be a JSON dictionary.")

    # 1. Structural claims verification
    claims = payload.get("claims")
    signature = payload.get("signature")
    if not isinstance(claims, dict) or not isinstance(signature, str):
        raise UnauthorizedExecutionError(
            "Authorization artifact must contain 'claims' dictionary and 'signature' string."
        )

    # 2. Experiment ID and scope
    if claims.get("experiment_id") != EXPECTED_EXPERIMENT_ID:
        raise UnauthorizedExecutionError(
            f"Invalid experiment_id: {claims.get('experiment_id')} != '{EXPECTED_EXPERIMENT_ID}'"
        )
    if claims.get("scope") != EXPECTED_SCOPE:
        raise UnauthorizedExecutionError(
            f"Invalid scope: {claims.get('scope')} != '{EXPECTED_SCOPE}'"
        )

    # 3. Protocol and dataset bindings
    if claims.get("task31a_manifest_sha256") != TASK31A_MANIFEST_DIGEST:
        raise UnauthorizedExecutionError("Stale or invalid Task 31A manifest digest in authorization.")
    if claims.get("task31b_fixtures_sha256") != TASK31B_FIXTURES_DIGEST:
        raise UnauthorizedExecutionError("Stale or invalid Task 31B fixtures digest in authorization.")

    # 4. Evaluator and parameter locks
    if claims.get("evaluator_id") != FROZEN_EVALUATOR_ID:
        raise UnauthorizedExecutionError(f"Evaluator mismatch: {claims.get('evaluator_id')}")
    if claims.get("p") != FROZEN_P:
        raise UnauthorizedExecutionError("Depth p mismatch in authorization.")
    if abs(claims.get("gamma", 0.0) - FROZEN_GAMMA) > 1e-12:
        raise UnauthorizedExecutionError("Gamma angle mismatch in authorization.")
    if abs(claims.get("beta", 0.0) - FROZEN_BETA) > 1e-12:
        raise UnauthorizedExecutionError("Beta angle mismatch in authorization.")

    # 5. Ledger and fixture list
    if claims.get("production_ledger_path") != PRODUCTION_LEDGER_RELPATH:
        raise UnauthorizedExecutionError(f"Production ledger path mismatch: {claims.get('production_ledger_path')}")
    if tuple(claims.get("authorized_fixtures", [])) != AUTHORIZED_FIXTURES:
        raise UnauthorizedExecutionError("Authorized fixture set mismatch in authorization.")
    if claims.get("max_evaluations") != 32:
        raise UnauthorizedExecutionError("Evaluation budget cap must be exactly 32.")

    # 6. Revision binding
    expected_rev = current_head or get_current_git_head()
    approved_rev = claims.get("approved_revision")
    if not approved_rev or approved_rev != expected_rev:
        raise UnauthorizedExecutionError(
            f"Stale revision: authorization approved for {approved_rev}, but HEAD is {expected_rev}"
        )

    # 7. Cryptographic signature check (fails closed if secret missing or signature mismatch)
    if not secret:
        raise UnauthorizedExecutionError(
            "Authorization verification secret not provided. Production execution cannot be unlocked."
        )

    expected_sig = compute_authorization_digest(claims, secret)
    if not hmac.compare_digest(signature, expected_sig):
        raise UnauthorizedExecutionError("Authorization signature verification failed: signature is invalid.")

    return claims


def create_authorization_artifact(
    output_path: Path | str | None = None,
    secret: bytes | None = None,
    expected_head: str | None = None,
) -> Path:
    """Safely create and validate a production authorization artifact.

    Guarantees:
    - Preflight verification of Git revision against expected HEAD.
    - Verification of frozen Task 31A manifest and Task 31B fixture digests.
    - Exact 32 authorized fixture IDs.
    - Rejection of symlinks and parent directory symlinks.
    - Rejection of collisions with production ledger, sidecars, or frozen directories.
    - No-clobber semantics: fails closed if target exists or is created concurrently.
    - Avoids partial artifacts via atomic temporary file creation with link/unlink.
    - File permissions set to restrictive 0600.
    - Post-creation validation using canonical validate_authorization().
    - Never logs, prints, or exposes the secret.
    """
    raw_path = Path(output_path) if output_path is not None else DEFAULT_AUTH_PATH
    if raw_path.is_symlink() or os.path.islink(str(raw_path)):
        raise UnauthorizedExecutionError(
            f"Security violation: authorization path must not be a symlink: {raw_path}"
        )
    if raw_path.parent.is_symlink() or os.path.islink(str(raw_path.parent)):
        raise UnauthorizedExecutionError(
            f"Security violation: authorization parent directory must not be a symlink: {raw_path.parent}"
        )

    resolved = raw_path.resolve()
    abs_path = Path(os.path.abspath(raw_path))

    # Reject collisions with ledgers and protected trees
    from experiments.task31d.budget import (
        FORBIDDEN_HISTORICAL_PATHS,
        PROTECTED_EXPORT_DIRECTORIES,
        PRODUCTION_LEDGER_PATH,
        get_sqlite_sidecars,
    )
    protected_files = {
        *get_sqlite_sidecars(PRODUCTION_LEDGER_PATH),
    }
    for hist in FORBIDDEN_HISTORICAL_PATHS:
        protected_files.update(get_sqlite_sidecars(hist))

    for candidate in (resolved, abs_path):
        if candidate in protected_files:
            raise UnauthorizedExecutionError(
                f"Security violation: authorization destination collides with protected ledger or sidecar: {candidate}"
            )
        for prot_dir in PROTECTED_EXPORT_DIRECTORIES:
            try:
                candidate.relative_to(prot_dir)
                raise UnauthorizedExecutionError(
                    f"Security violation: authorization destination inside protected directory: {candidate} (protected: {prot_dir})"
                )
            except ValueError:
                pass

    if os.path.lexists(str(raw_path)) or raw_path.exists():
        raise UnauthorizedExecutionError(
            f"Authorization artifact destination already exists: {raw_path}. Overwrite is forbidden."
        )

    # 1. Verify Git HEAD
    current_head = get_current_git_head()
    if expected_head is not None and current_head != expected_head:
        raise UnauthorizedExecutionError(
            f"Git HEAD mismatch: current HEAD is '{current_head}', expected '{expected_head}'"
        )

    # 2. Verify frozen Task 31A manifest digest
    manifest_path = ROOT / "experiments/task31a/freeze_manifest.md"
    if not manifest_path.exists():
        raise UnauthorizedExecutionError(f"Task 31A manifest missing: {manifest_path}")
    actual_manifest_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    if actual_manifest_sha != TASK31A_MANIFEST_DIGEST:
        raise UnauthorizedExecutionError(
            f"Task 31A manifest digest mismatch: {actual_manifest_sha} != {TASK31A_MANIFEST_DIGEST}"
        )

    # 3. Verify frozen Task 31B fixtures digest
    fixtures_path = ROOT / "fixtures/task31b/sha256.json"
    if not fixtures_path.exists():
        raise UnauthorizedExecutionError(f"Task 31B fixtures manifest missing: {fixtures_path}")
    actual_fixtures_sha = hashlib.sha256(fixtures_path.read_bytes()).hexdigest()
    if actual_fixtures_sha != TASK31B_FIXTURES_DIGEST:
        raise UnauthorizedExecutionError(
            f"Task 31B fixtures digest mismatch: {actual_fixtures_sha} != {TASK31B_FIXTURES_DIGEST}"
        )

    # 4. Verify canonical fixture inventory
    if len(AUTHORIZED_FIXTURES) != 32 or AUTHORIZED_FIXTURES != tuple(f"fixture_{i:02d}" for i in range(1, 33)):
        raise UnauthorizedExecutionError("Authorized fixtures must be exactly fixture_01 through fixture_32.")

    # 5. Secret validation
    if not secret or not secret.strip():
        raise UnauthorizedExecutionError(
            "Empty or missing authorization secret. Authorization artifact cannot be created."
        )

    # 6. Construct canonical claims
    claims = {
        "experiment_id": EXPECTED_EXPERIMENT_ID,
        "scope": EXPECTED_SCOPE,
        "production_execution_approved": True,
        "approved_revision": current_head,
        "task31a_manifest_sha256": TASK31A_MANIFEST_DIGEST,
        "task31b_fixtures_sha256": TASK31B_FIXTURES_DIGEST,
        "evaluator_id": FROZEN_EVALUATOR_ID,
        "p": FROZEN_P,
        "gamma": FROZEN_GAMMA,
        "beta": FROZEN_BETA,
        "production_ledger_path": PRODUCTION_LEDGER_RELPATH,
        "authorized_fixtures": list(AUTHORIZED_FIXTURES),
        "max_evaluations": 32,
    }

    # 7. Compute signature
    sig = compute_authorization_digest(claims, secret)
    payload = {
        "claims": claims,
        "signature": sig,
    }
    serialized = json.dumps(payload, indent=2, ensure_ascii=True) + "\n"

    # 8. Atomic publication with 0600 permissions and no-clobber semantics
    target_dir = raw_path.parent
    target_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = target_dir / f".tmp_auth_{uuid.uuid4().hex}"

    try:
        fd = os.open(tmp_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            os.write(fd, serialized.encode("utf-8"))
        finally:
            os.close(fd)
        os.chmod(tmp_path, 0o600)

        # Atomic publication: link to raw_path fails if raw_path exists (no-clobber)
        try:
            os.link(tmp_path, raw_path)
        except (FileExistsError, OSError) as link_err:
            if isinstance(link_err, FileExistsError) or getattr(link_err, "errno", None) == errno.EEXIST:
                raise UnauthorizedExecutionError(
                    f"Authorization artifact destination already exists; overwrite is forbidden: {raw_path}"
                ) from link_err
            if getattr(link_err, "errno", None) in (errno.EOPNOTSUPP, errno.ENOSYS):
                # Fallback for systems without hard links: O_CREAT | O_EXCL direct write
                fd_direct = os.open(raw_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                try:
                    os.write(fd_direct, serialized.encode("utf-8"))
                finally:
                    os.close(fd_direct)
                os.chmod(raw_path, 0o600)
            else:
                raise UnauthorizedExecutionError(
                    f"Failed to publish authorization artifact: {link_err}"
                ) from link_err
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass

    # 9. Verify restrictive permissions on published artifact
    st = raw_path.stat()
    mode = st.st_mode & 0o777
    if mode != 0o600:
        raw_path.unlink(missing_ok=True)
        raise UnauthorizedExecutionError(
            f"Security violation: insecure artifact permissions {oct(mode)}, expected 0o600."
        )

    # 10. Post-creation validation
    try:
        validate_authorization(auth_path=raw_path, secret=secret, current_head=current_head)
    except Exception as val_exc:
        raw_path.unlink(missing_ok=True)
        raise UnauthorizedExecutionError(
            f"Post-creation authorization validation failed: {val_exc}"
        ) from val_exc

    return raw_path

