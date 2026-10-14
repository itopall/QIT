"""Task 31D: Strong Authorization Barrier.

Validates that any attempt to execute real QAOA statevector simulations is
bound by a verified, non-trivial cryptographic authorization artifact.
Missing, malformed, forged, or stale artifacts terminate fail-closed immediately.
No bypass, debug flag, or environment variable override is permitted.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]

TASK31A_MANIFEST_DIGEST = "5842812a24f5b3e3cf424737b0706a200289e2e1862f3dea8d5540fa6e8d258d"
TASK31B_FIXTURES_DIGEST = "340e600034651963427b381755513d214f9414e673176b8671ba75cfa96229f7"
AUTHORIZED_FIXTURES: tuple[str, ...] = tuple(f"fixture_{i:02d}" for i in range(1, 33))
PRODUCTION_LEDGER_RELPATH = "experiments/task31d/budget.sqlite3"
DEFAULT_AUTH_PATH = ROOT / "experiments/task31d/authorization.json"

FROZEN_GAMMA = 5 * math.pi / 8
FROZEN_BETA = 15 * math.pi / 8
FROZEN_P = 1
FROZEN_EVALUATOR_ID = "ideal_statevector_qaoa_p1"
EXPECTED_EXPERIMENT_ID = "Task 31D-E2"
EXPECTED_SCOPE = "production_experiment_execution"


class UnauthorizedExecutionError(RuntimeError):
    """Raised when execution authorization is absent, malformed, forged, or invalid."""
    pass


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
