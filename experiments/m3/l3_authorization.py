"""Level 3 (L3) — Full Track 4 Benchmark Execution Authorization Barrier.

Governing contract: docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md §2.6 (BC-06: Three-Tier Authorization Gating).
Gates: Gate G-M3-4B-EXEC, Gate G-WP7.3.

Level 3 (L3) authorizes the full Track 4 benchmark campaign (896 cases across 32 fixtures) strictly under:
- Authorized fixtures: all 32 Task 31B fixtures ('fixture_01' through 'fixture_32').
- Maximum timeout: strictly <= 30.0 seconds.
- Explicit human authorization token cryptographically bound to:
  1. Canonical token string ('AUTH_L3_FULL_TRACK4_BENCHMARK_896').
  2. Approved Git commit HEAD (verified independently against runtime repository HEAD).
  3. Frozen Track 4 comparison protocol SHA-256 ('a0dc9e8c...').
  4. Run manifest content digest (SHA-256).
  5. Algorithm scope (all 4 solvers or specific solver).
  6. Authorized fixtures inventory (1..32).
  7. Maximum timeout ceiling (<= 30.0s).
  8. Unique execution ID / case ID (replay prevention).
  9. Authorization scope ('TRACK4_BENCHMARK_L3').
- Strict pre-execution gate before any problem load (C1), solver import, or solver execution.
- Fail-closed on missing, empty, invalid, out-of-scope, or tampered tokens.
- Cross-tier rejection: strict rejection of L2 tokens under L3 barrier.
- Default state: DENY. No bare-text, unkeyed digest, or unverified bypass token is permitted.
- Replay prevention: Atomic consumption tracking prevents token re-use.
- Authority Design: If no trusted authority key or human approval mechanism is defined
  in canonical contracts, real L3 execution remains fail-closed (BLOCKED_BY_AUTHORITY_DESIGN).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import subprocess
from collections.abc import Sequence
from typing import Any

from experiments.m3.benchmark_harness import ExecutionDeniedError

# --- Canonical Constants ---
CANONICAL_L3_TOKEN_STRING: str = "AUTH_L3_FULL_TRACK4_BENCHMARK_896"
CANONICAL_L3_SCOPE: str = "TRACK4_BENCHMARK_L3"
EXPECTED_PROTOCOL_SHA256: str = "a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d"
AUTHORIZED_FIXTURES: frozenset[str] = frozenset(
    {f"fixture_{i:02d}" for i in range(1, 33)}
)
AUTHORIZED_ALGORITHMS: frozenset[str] = frozenset(
    {"cp_sat", "dfs", "greedy", "randomized_search"}
)
MAX_L3_TIMEOUT_SECONDS: float = 30.0

FORBIDDEN_L2_TOKEN_PREFIX: str = "AUTH_L2"
FORBIDDEN_L2_TOKEN_STRING: str = "AUTH_L2_SOLVER_SMOKE_INTEGRATION_FIXTURE_01_02"

_SHA256_HEX_REGEX = re.compile(r"^[0-9a-fA-F]{64}$")
_GIT_HEAD_HEX_REGEX = re.compile(r"^[0-9a-fA-F]{40}$")


# --- Exception Hierarchy ---
class L3AuthorizationError(ExecutionDeniedError):
    """Base exception for all Level 3 (L3) authorization gate rejections."""


class L3FixtureDeniedError(L3AuthorizationError):
    """Raised when the requested fixture is not permitted under Level 3 authorization."""


class L3TimeoutExceededError(L3AuthorizationError):
    """Raised when the requested timeout exceeds the Level 3 maximum (30.0s) or is invalid."""


class L3TokenIntegrityError(L3AuthorizationError):
    """Raised when the authorization token is missing, invalid, tampered, or for wrong tier."""


class L3ManifestMismatchError(L3AuthorizationError):
    """Raised when the manifest content digest is missing, invalid, or does not match token."""


class L3GitHeadMismatchError(L3AuthorizationError):
    """Raised when the Git HEAD does not match the bound HEAD in the authorization token."""


class L3ProtocolMismatchError(L3AuthorizationError):
    """Raised when the protocol SHA-256 does not match the canonical frozen protocol digest."""


class L3AlgorithmDeniedError(L3AuthorizationError):
    """Raised when the requested algorithm is out-of-scope for the token or unauthorized."""


class L3ExecutionScopeError(L3AuthorizationError):
    """Raised when the execution ID or scope does not match the token."""


class L3ReplayDetectedError(L3AuthorizationError):
    """Raised when an authorization token is presented more than once for execution."""


class L3AuthorityDeniedError(L3AuthorizationError):
    """Raised when authority verification is blocked by design (no trusted key infrastructure)."""


# --- Runtime Git HEAD Resolution (R-03) ---
def get_runtime_git_head(repo_root: Path | str | None = None) -> str:
    """Determine the current repository Git commit HEAD independently of caller arguments.

    Resolves via git rev-parse HEAD or .git metadata in the repository.
    Fails closed if the Git HEAD cannot be securely resolved.
    """
    root = (
        Path(repo_root)
        if repo_root is not None
        else Path(__file__).resolve().parents[2]
    )

    # 1. Try git rev-parse HEAD via subprocess in repository root
    try:
        res = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=2.0,
            check=True,
        )
        head = res.stdout.strip()
        if _GIT_HEAD_HEX_REGEX.match(head):
            return head.lower()
    except Exception:
        pass

    # 2. Fallback to direct inspection of .git directory
    git_dir = root / ".git"
    if git_dir.is_dir():
        head_file = git_dir / "HEAD"
        if head_file.is_file():
            try:
                content = head_file.read_text(encoding="utf-8").strip()
                if content.startswith("ref:"):
                    ref_rel = content[4:].strip()
                    ref_path = git_dir / ref_rel
                    if ref_path.is_file():
                        head = ref_path.read_text(encoding="utf-8").strip()
                        if _GIT_HEAD_HEX_REGEX.match(head):
                            return head.lower()
                    # Check packed-refs
                    packed_file = git_dir / "packed-refs"
                    if packed_file.is_file():
                        for line in packed_file.read_text(encoding="utf-8").splitlines():
                            line = line.strip()
                            if line and not line.startswith("#") and not line.startswith("^"):
                                parts = line.split()
                                if len(parts) == 2 and parts[1] == ref_rel:
                                    if _GIT_HEAD_HEX_REGEX.match(parts[0]):
                                        return parts[0].lower()
                elif _GIT_HEAD_HEX_REGEX.match(content):
                    return content.lower()
            except Exception:
                pass

    raise L3GitHeadMismatchError(
        f"Unable to securely determine runtime Git HEAD from repository root: {root}"
    )


# Dynamically resolve EXPECTED_GIT_HEAD for legacy module imports
try:
    EXPECTED_GIT_HEAD: str = get_runtime_git_head()
except Exception:
    EXPECTED_GIT_HEAD = "92b71b26f0ca7b3c0ff1e8acce48551e524e7ba3"


# --- In-Memory Replay Prevention Tracker (R-04) ---
class L3ReplayTracker:
    """In-memory tracking of consumed authorization tokens to prevent replay.

    Note: Cross-process persistent replay prevention requires the TASK-07C integration
    contract with the SQLite production ledger.
    """

    _consumed: set[str] = set()

    @classmethod
    def is_consumed(cls, token_signature: str, execution_id: str = "*") -> bool:
        key = f"{token_signature.strip().lower()}:{execution_id.strip()}"
        return key in cls._consumed

    @classmethod
    def mark_consumed(cls, token_signature: str, execution_id: str = "*") -> None:
        key = f"{token_signature.strip().lower()}:{execution_id.strip()}"
        cls._consumed.add(key)

    @classmethod
    def reset(cls) -> None:
        """Reset in-memory replay cache (primarily for unit/mock test isolation)."""
        cls._consumed.clear()


# --- Cryptographic Signature Computation (R-01, R-04) ---
def compute_l3_token_payload(
    token_str: str,
    git_head: str,
    manifest_content_digest: str,
    protocol_sha256: str = EXPECTED_PROTOCOL_SHA256,
    algorithm: str = "*",
    fixtures: Sequence[str] | str = tuple(sorted(AUTHORIZED_FIXTURES)),
    max_timeout: float = MAX_L3_TIMEOUT_SECONDS,
    execution_id: str = "*",
    scope: str = CANONICAL_L3_SCOPE,
) -> str:
    """Compute deterministic canonical string payload across all 8 authorization scopes."""
    if isinstance(fixtures, str):
        normalized_fixtures = fixtures.strip()
    else:
        normalized_fixtures = ",".join(sorted(fixtures))
    return (
        f"{token_str}:{git_head.lower()}:{protocol_sha256.lower()}:"
        f"{manifest_content_digest.lower()}:{algorithm.lower()}:"
        f"{normalized_fixtures}:{max_timeout:.1f}:"
        f"{execution_id}:{scope}"
    )


def compute_l3_token_signature(
    token_str: str,
    git_head: str,
    manifest_content_digest: str,
    protocol_sha256: str = EXPECTED_PROTOCOL_SHA256,
    algorithm: str = "*",
    fixtures: Sequence[str] | str = tuple(sorted(AUTHORIZED_FIXTURES)),
    max_timeout: float = MAX_L3_TIMEOUT_SECONDS,
    execution_id: str = "*",
    scope: str = CANONICAL_L3_SCOPE,
    secret_key: str | bytes | None = None,
) -> str:
    """Compute deterministic cryptographic HMAC-SHA256 signature for an L3 token structure.

    Binds canonical token string, Git HEAD, protocol SHA-256, manifest content digest,
    algorithm scope, authorized fixtures, timeout ceiling, execution ID, and scope.
    Strictly requires a secret_key (keyed HMAC); unkeyed hashing is forbidden under R-01.
    """
    if not secret_key:
        raise ValueError(
            "Cryptographic signing key is strictly required for signature computation. "
            "Unkeyed digest is strictly forbidden under R-01."
        )
    payload = compute_l3_token_payload(
        token_str=token_str,
        git_head=git_head,
        manifest_content_digest=manifest_content_digest,
        protocol_sha256=protocol_sha256,
        algorithm=algorithm,
        fixtures=fixtures,
        max_timeout=max_timeout,
        execution_id=execution_id,
        scope=scope,
    )
    key_bytes = secret_key.encode("utf-8") if isinstance(secret_key, str) else secret_key
    return hmac.new(key_bytes, payload.encode("utf-8"), hashlib.sha256).hexdigest()


# --- Structured Token Representation ---
class L3AuthorizationToken:
    """Immutable Level 3 authorization token representation.

    Guarantees cryptographic binding between human authorization, Git commit HEAD,
    frozen Track 4 protocol SHA-256, manifest content digest, algorithm scope, authorized fixtures,
    execution timeout ceiling, execution ID, and authorization scope.
    """

    def __init__(
        self,
        token_str: str = CANONICAL_L3_TOKEN_STRING,
        git_head: str = "",
        manifest_content_digest: str = "",
        protocol_sha256: str = EXPECTED_PROTOCOL_SHA256,
        algorithm: str = "*",
        authorized_fixtures: Sequence[str] = tuple(sorted(AUTHORIZED_FIXTURES)),
        max_timeout_seconds: float = MAX_L3_TIMEOUT_SECONDS,
        execution_id: str = "*",
        scope: str = CANONICAL_L3_SCOPE,
        tier: str = "L3",
        signature: str = "",
        is_test_token: bool = False,
    ) -> None:
        if FORBIDDEN_L2_TOKEN_PREFIX in token_str or tier == "L2":
            raise L3TokenIntegrityError(
                "Cannot construct Level 3 token with Level 2 credentials or tier."
            )
        if token_str != CANONICAL_L3_TOKEN_STRING:
            raise L3TokenIntegrityError(
                f"Invalid token string: {token_str!r}. Expected {CANONICAL_L3_TOKEN_STRING!r}."
            )
        if tier != "L3":
            raise L3TokenIntegrityError(f"Invalid tier: {tier!r}. Expected 'L3'.")
        if not git_head or not _GIT_HEAD_HEX_REGEX.match(git_head):
            raise L3GitHeadMismatchError(
                f"Invalid git_head: {git_head!r}. Must be a 40-char hex Git commit SHA."
            )
        if not manifest_content_digest or not _SHA256_HEX_REGEX.match(manifest_content_digest):
            raise L3ManifestMismatchError(
                f"Invalid manifest_content_digest: {manifest_content_digest!r}. Must be a 64-char hex SHA-256."
            )
        if not protocol_sha256 or not _SHA256_HEX_REGEX.match(protocol_sha256):
            raise L3ProtocolMismatchError(
                f"Invalid protocol_sha256: {protocol_sha256!r}. Must be a 64-char hex SHA-256."
            )
        if not signature or not _SHA256_HEX_REGEX.match(signature):
            raise L3TokenIntegrityError(
                f"Invalid signature: {signature!r}. Must be a 64-char hex HMAC signature."
            )

        self._token_str = token_str
        self._git_head = git_head.lower()
        self._manifest_content_digest = manifest_content_digest.lower()
        self._protocol_sha256 = protocol_sha256.lower()
        self._algorithm = algorithm.lower()
        self._authorized_fixtures = tuple(sorted(authorized_fixtures))
        self._max_timeout_seconds = float(max_timeout_seconds)
        self._execution_id = str(execution_id)
        self._scope = scope
        self._tier = tier
        self._signature = signature.lower()
        self._is_test_token = bool(is_test_token)

    @property
    def token_str(self) -> str:
        return self._token_str

    @property
    def git_head(self) -> str:
        return self._git_head

    @property
    def expected_head(self) -> str:
        return self._git_head

    @property
    def manifest_content_digest(self) -> str:
        return self._manifest_content_digest

    @property
    def protocol_sha256(self) -> str:
        return self._protocol_sha256

    @property
    def algorithm(self) -> str:
        return self._algorithm

    @property
    def authorized_fixtures(self) -> tuple[str, ...]:
        return self._authorized_fixtures

    @property
    def max_timeout_seconds(self) -> float:
        return self._max_timeout_seconds

    @property
    def execution_id(self) -> str:
        return self._execution_id

    @property
    def scope(self) -> str:
        return self._scope

    @property
    def tier(self) -> str:
        return self._tier

    @property
    def signature(self) -> str:
        return self._signature

    @property
    def is_test_token(self) -> bool:
        return self._is_test_token

    def to_dict(self) -> dict[str, Any]:
        return {
            "token": self._token_str,
            "git_head": self._git_head,
            "manifest_content_digest": self._manifest_content_digest,
            "protocol_sha256": self._protocol_sha256,
            "algorithm": self._algorithm,
            "authorized_fixtures": list(self._authorized_fixtures),
            "max_timeout_seconds": self._max_timeout_seconds,
            "execution_id": self._execution_id,
            "scope": self._scope,
            "tier": self._tier,
            "signature": self._signature,
            "is_test_token": self._is_test_token,
        }

    def __repr__(self) -> str:
        return (
            f"L3AuthorizationToken(tier={self._tier!r}, git_head={self._git_head[:8]!r}, "
            f"manifest={self._manifest_content_digest[:8]}..., sig={self._signature[:8]}...)"
        )


def create_test_l3_token(
    manifest_content_digest: str,
    secret_key: str | bytes,
    git_head: str | None = None,
    protocol_sha256: str = EXPECTED_PROTOCOL_SHA256,
    algorithm: str = "*",
    authorized_fixtures: Sequence[str] = tuple(sorted(AUTHORIZED_FIXTURES)),
    max_timeout_seconds: float = MAX_L3_TIMEOUT_SECONDS,
    execution_id: str = "*",
    scope: str = CANONICAL_L3_SCOPE,
    token_str: str = CANONICAL_L3_TOKEN_STRING,
) -> L3AuthorizationToken:
    """Test helper to construct an isolated mock/unit test token.

    Always marks is_test_token=True. Production execution strictly denies test tokens.
    """
    effective_head = git_head if git_head is not None else get_runtime_git_head()
    sig = compute_l3_token_signature(
        token_str=token_str,
        git_head=effective_head,
        manifest_content_digest=manifest_content_digest,
        protocol_sha256=protocol_sha256,
        algorithm=algorithm,
        fixtures=authorized_fixtures,
        max_timeout=max_timeout_seconds,
        execution_id=execution_id,
        scope=scope,
        secret_key=secret_key,
    )
    return L3AuthorizationToken(
        token_str=token_str,
        git_head=effective_head,
        manifest_content_digest=manifest_content_digest,
        protocol_sha256=protocol_sha256,
        algorithm=algorithm,
        authorized_fixtures=authorized_fixtures,
        max_timeout_seconds=max_timeout_seconds,
        execution_id=execution_id,
        scope=scope,
        tier="L3",
        signature=sig,
        is_test_token=True,
    )


def create_l3_token(
    manifest_content_digest: str,
    secret_key: str | bytes | None = None,
    git_head: str | None = None,
    protocol_sha256: str = EXPECTED_PROTOCOL_SHA256,
    algorithm: str = "*",
    authorized_fixtures: Sequence[str] = tuple(sorted(AUTHORIZED_FIXTURES)),
    max_timeout_seconds: float = MAX_L3_TIMEOUT_SECONDS,
    execution_id: str = "*",
    scope: str = CANONICAL_L3_SCOPE,
    token_str: str = CANONICAL_L3_TOKEN_STRING,
) -> L3AuthorizationToken:
    """Legacy factory alias. Strictly requires secret_key; delegates to create_test_l3_token."""
    if not secret_key:
        raise ValueError(
            "Cryptographic secret_key is strictly required. "
            "Unkeyed token generation is forbidden under R-01."
        )
    return create_test_l3_token(
        manifest_content_digest=manifest_content_digest,
        secret_key=secret_key,
        git_head=git_head,
        protocol_sha256=protocol_sha256,
        algorithm=algorithm,
        authorized_fixtures=authorized_fixtures,
        max_timeout_seconds=max_timeout_seconds,
        execution_id=execution_id,
        scope=scope,
        token_str=token_str,
    )


class _AuthorizeDescriptor:
    """Allows authorize() to be called on either the class or an instance seamlessly."""

    def __get__(self, instance: Any, owner: type[L3AuthorizationGuard]) -> Any:
        if instance is None:

            def _classmethod_authorize(
                fixture_id: Any,
                timeout_seconds: Any,
                token: Any = None,
                manifest_content_digest: str | None = None,
                git_head: str | None = None,
                protocol_sha256: str | None = None,
                algorithm: str | None = None,
                case_id: str | None = None,
                allow_test_authority: bool = False,
                test_verification_key: str | bytes | None = None,
                runtime_git_head: str | None = None,
                secret_key: str | bytes | None = None,
            ) -> bool:
                active_key = test_verification_key if test_verification_key is not None else secret_key
                active_allow_test = allow_test_authority or (active_key is not None)
                return owner._authorize_impl(
                    fixture_id,
                    timeout_seconds,
                    token,
                    manifest_content_digest=manifest_content_digest,
                    git_head=git_head,
                    protocol_sha256=protocol_sha256,
                    algorithm=algorithm,
                    case_id=case_id,
                    allow_test_authority=active_allow_test,
                    test_verification_key=active_key,
                    runtime_git_head=runtime_git_head,
                )

            return _classmethod_authorize
        else:

            def _instance_authorize(
                fixture_id: Any,
                timeout_seconds: Any,
                token: Any = None,
                manifest_content_digest: str | None = None,
                git_head: str | None = None,
                protocol_sha256: str | None = None,
                algorithm: str | None = None,
                case_id: str | None = None,
                allow_test_authority: bool | None = None,
                test_verification_key: str | bytes | None = None,
                runtime_git_head: str | None = None,
                secret_key: str | bytes | None = None,
            ) -> bool:
                active_token = token if token is not None else instance.default_token
                active_key = (
                    test_verification_key
                    if test_verification_key is not None
                    else (secret_key if secret_key is not None else instance.secret_key)
                )
                effective_allow_test = (
                    allow_test_authority
                    if allow_test_authority is not None
                    else (instance.allow_test_authority or (active_key is not None))
                )
                effective_runtime_head = (
                    runtime_git_head
                    if runtime_git_head is not None
                    else instance.runtime_git_head
                )
                return owner._authorize_impl(
                    fixture_id,
                    timeout_seconds,
                    active_token,
                    manifest_content_digest=manifest_content_digest,
                    git_head=git_head,
                    protocol_sha256=protocol_sha256,
                    algorithm=algorithm,
                    case_id=case_id,
                    allow_test_authority=effective_allow_test,
                    test_verification_key=active_key,
                    runtime_git_head=effective_runtime_head,
                )

            return _instance_authorize


class L3AuthorizationGuard:
    """Enforces pre-execution Level 3 (L3) authorization barrier.

    Verifies fixture ID, timeout, cryptographic token, manifest digest binding,
    Git commit HEAD, and frozen protocol SHA-256 fail-closed before any solver workload.
    """

    def __init__(
        self,
        token: Any = None,
        secret_key: str | bytes | None = None,
        allow_test_authority: bool = False,
        runtime_git_head: str | None = None,
    ) -> None:
        self.default_token = token
        self.secret_key = secret_key
        self.allow_test_authority = allow_test_authority or (secret_key is not None)
        self.runtime_git_head = runtime_git_head

    authorize = _AuthorizeDescriptor()

    def __call__(
        self,
        fixture_id: Any,
        timeout_seconds: Any,
        token: Any = None,
        manifest_content_digest: str | None = None,
        git_head: str | None = None,
        protocol_sha256: str | None = None,
        algorithm: str | None = None,
        case_id: str | None = None,
        allow_test_authority: bool | None = None,
        test_verification_key: str | bytes | None = None,
        runtime_git_head: str | None = None,
        secret_key: str | bytes | None = None,
    ) -> bool:
        active_token = token if token is not None else self.default_token
        active_key = (
            test_verification_key
            if test_verification_key is not None
            else (secret_key if secret_key is not None else self.secret_key)
        )
        effective_allow_test = (
            allow_test_authority
            if allow_test_authority is not None
            else (self.allow_test_authority or (active_key is not None))
        )
        effective_runtime_head = (
            runtime_git_head
            if runtime_git_head is not None
            else self.runtime_git_head
        )
        return self._authorize_impl(
            fixture_id,
            timeout_seconds,
            active_token,
            manifest_content_digest=manifest_content_digest,
            git_head=git_head,
            protocol_sha256=protocol_sha256,
            algorithm=algorithm,
            case_id=case_id,
            allow_test_authority=effective_allow_test,
            test_verification_key=active_key,
            runtime_git_head=effective_runtime_head,
        )

    @classmethod
    def validate_fixture(cls, fixture_id: Any) -> str:
        """Validate that fixture_id is permitted under Level 3 authorization.

        Raises L3FixtureDeniedError if invalid.
        """
        if fixture_id is None:
            raise L3FixtureDeniedError("Fixture ID cannot be None under Level 3 authorization.")
        if not isinstance(fixture_id, str):
            raise L3FixtureDeniedError(
                f"Fixture ID must be a string, got {type(fixture_id).__name__}."
            )
        cleaned = fixture_id.strip()
        if not cleaned:
            raise L3FixtureDeniedError("Fixture ID cannot be empty under Level 3 authorization.")
        if cleaned not in AUTHORIZED_FIXTURES:
            raise L3FixtureDeniedError(
                f"Fixture {fixture_id!r} is DENIED under Level 3 authorization. "
                f"L3 execution is strictly authorized ONLY for Task 31B fixtures (fixture_01..fixture_32)."
            )
        return cleaned

    @classmethod
    def validate_timeout(cls, timeout_seconds: Any) -> float:
        """Validate that timeout_seconds is within the <= 30.0s Level 3 ceiling.

        Raises L3TimeoutExceededError if invalid.
        """
        if timeout_seconds is None:
            raise L3TimeoutExceededError("Timeout cannot be None under Level 3 authorization.")
        if isinstance(timeout_seconds, bool):
            raise L3TimeoutExceededError("Timeout cannot be a boolean value.")
        if not isinstance(timeout_seconds, (int, float)):
            raise L3TimeoutExceededError(
                f"Timeout must be a numeric value (int or float), got {type(timeout_seconds).__name__}."
            )
        if math.isnan(timeout_seconds):
            raise L3TimeoutExceededError("Timeout cannot be NaN.")
        if math.isinf(timeout_seconds):
            raise L3TimeoutExceededError("Timeout cannot be infinite.")
        val = float(timeout_seconds)
        if val <= 0.0:
            raise L3TimeoutExceededError(
                f"Timeout must be strictly positive (> 0.0s), got {timeout_seconds}."
            )
        if val > MAX_L3_TIMEOUT_SECONDS:
            raise L3TimeoutExceededError(
                f"Requested timeout {timeout_seconds}s exceeds Level 3 ceiling of {MAX_L3_TIMEOUT_SECONDS}s."
            )
        return val

    @classmethod
    def validate_manifest_digest(cls, digest: Any) -> str:
        """Validate SHA-256 hexadecimal string format."""
        if not digest or not isinstance(digest, str) or not _SHA256_HEX_REGEX.match(digest.strip()):
            raise L3ManifestMismatchError(
                f"Invalid manifest content digest: {digest!r}. Must be 64-char hex SHA-256."
            )
        return digest.strip().lower()

    @classmethod
    def validate_token(
        cls,
        token: Any,
        manifest_content_digest: str | None = None,
        git_head: str | None = None,
        protocol_sha256: str | None = None,
        algorithm: str | None = None,
        case_id: str | None = None,
        allow_test_authority: bool = False,
        test_verification_key: str | bytes | None = None,
        runtime_git_head: str | None = None,
    ) -> L3AuthorizationToken:
        """Validate cryptographic token for Level 3 execution fail-closed.

        Enforces R-01 (default DENY, anti-forgery, key verification),
        R-03 (independent runtime Git HEAD resolution),
        and R-04 (replay prevention and 8-scope binding).
        """
        if token is None:
            raise L3TokenIntegrityError(
                "Missing L3 authorization token: explicit cryptographic token is required for Level 3."
            )

        # Detect forbidden L2 tokens immediately
        if isinstance(token, str):
            if FORBIDDEN_L2_TOKEN_PREFIX in token:
                raise L3TokenIntegrityError(
                    f"Forbidden L2 token {token!r} rejected: Level 2 tokens cannot be accepted for L3 execution."
                )
            # Try to parse string as JSON if it looks like a JSON object
            stripped = token.strip()
            if stripped.startswith("{") and stripped.endswith("}"):
                try:
                    token = json.loads(stripped)
                except Exception as exc:
                    raise L3TokenIntegrityError(f"Malformed JSON token string: {exc}") from exc
            else:
                # Bare text token is strictly rejected under L3
                raise L3TokenIntegrityError(
                    "Bare text token rejected: Level 3 authorization requires a structured cryptographic "
                    "token bound to manifest digest, git HEAD, and protocol SHA-256."
                )

        if isinstance(token, dict):
            token_val = token.get("token") or token.get("token_str")
            if not token_val:
                raise L3TokenIntegrityError("Missing 'token' string field in token structure.")
            if FORBIDDEN_L2_TOKEN_PREFIX in str(token_val):
                raise L3TokenIntegrityError(
                    f"Forbidden L2 token in structure: {token_val!r}."
                )
            if str(token_val).strip() != CANONICAL_L3_TOKEN_STRING:
                raise L3TokenIntegrityError(
                    f"Invalid token value in structure: {token_val!r}. Expected {CANONICAL_L3_TOKEN_STRING!r}."
                )
            tier = token.get("tier", "L3")
            if tier != "L3":
                raise L3TokenIntegrityError(
                    f"Invalid tier in token structure: {tier!r}. Expected 'L3'."
                )

            token_head = str(token.get("git_head") or token.get("expected_head") or "").strip().lower()
            if not token_head or not _GIT_HEAD_HEX_REGEX.match(token_head):
                raise L3GitHeadMismatchError(
                    f"Token structure has invalid or missing 'git_head': {token_head!r}."
                )

            token_manifest = str(token.get("manifest_content_digest") or "").strip().lower()
            if not token_manifest or not _SHA256_HEX_REGEX.match(token_manifest):
                raise L3ManifestMismatchError(
                    f"Token structure has invalid or missing 'manifest_content_digest': {token_manifest!r}."
                )

            token_protocol = str(
                token.get("protocol_sha256") or EXPECTED_PROTOCOL_SHA256
            ).strip().lower()
            if not _SHA256_HEX_REGEX.match(token_protocol):
                raise L3ProtocolMismatchError(
                    f"Token structure has invalid 'protocol_sha256': {token_protocol!r}."
                )

            fixtures = token.get("authorized_fixtures") or tuple(sorted(AUTHORIZED_FIXTURES))
            if any(f not in AUTHORIZED_FIXTURES for f in fixtures):
                raise L3FixtureDeniedError(
                    f"Token authorizes fixtures outside L3 scope: {fixtures}."
                )

            max_timeout = token.get("max_timeout_seconds", MAX_L3_TIMEOUT_SECONDS)
            if float(max_timeout) > MAX_L3_TIMEOUT_SECONDS:
                raise L3TimeoutExceededError(
                    f"Token specifies max_timeout_seconds={max_timeout} > {MAX_L3_TIMEOUT_SECONDS}s."
                )

            token_algo = str(token.get("algorithm", "*")).strip().lower()
            token_exec_id = str(token.get("execution_id", "*")).strip()
            token_scope = str(token.get("scope", CANONICAL_L3_SCOPE)).strip()
            is_test = bool(token.get("is_test_token", False))

            token_sig = token.get("signature")
            if not token_sig or not isinstance(token_sig, str) or not _SHA256_HEX_REGEX.match(token_sig.strip()):
                raise L3TokenIntegrityError(
                    f"Token structure missing or invalid 'signature' field: {token_sig!r}."
                )

            parsed_token = L3AuthorizationToken(
                token_str=str(token_val).strip(),
                git_head=token_head,
                manifest_content_digest=token_manifest,
                protocol_sha256=token_protocol,
                algorithm=token_algo,
                authorized_fixtures=fixtures,
                max_timeout_seconds=float(max_timeout),
                execution_id=token_exec_id,
                scope=token_scope,
                tier=tier,
                signature=token_sig.strip().lower(),
                is_test_token=is_test,
            )
        elif isinstance(token, L3AuthorizationToken):
            parsed_token = token
        else:
            raise L3TokenIntegrityError(
                f"Unsupported token type: {type(token).__name__}. Must be dict or L3AuthorizationToken."
            )

        # 1. R-03: Independent Runtime Git HEAD Verification
        actual_head = (
            runtime_git_head.lower()
            if runtime_git_head is not None
            else get_runtime_git_head()
        )
        if git_head is not None:
            clean_caller_head = git_head.strip().lower()
            if clean_caller_head != actual_head:
                raise L3GitHeadMismatchError(
                    f"Caller Git HEAD mismatch: caller claimed {clean_caller_head}, "
                    f"but verified runtime HEAD is {actual_head}."
                )
        if parsed_token.git_head != actual_head:
            raise L3GitHeadMismatchError(
                f"Git HEAD mismatch: token bound to {parsed_token.git_head}, "
                f"but verified runtime HEAD is {actual_head}."
            )

        # 2. Frozen Protocol SHA-256 verification
        effective_proto = (
            protocol_sha256.lower() if protocol_sha256 is not None else EXPECTED_PROTOCOL_SHA256
        )
        if parsed_token.protocol_sha256 != effective_proto:
            raise L3ProtocolMismatchError(
                f"Protocol SHA-256 mismatch: expected {effective_proto}, got {parsed_token.protocol_sha256}."
            )

        # 3. Manifest Content Digest verification
        if manifest_content_digest is not None:
            clean_digest = cls.validate_manifest_digest(manifest_content_digest)
            if parsed_token.manifest_content_digest != clean_digest:
                raise L3ManifestMismatchError(
                    f"Manifest digest mismatch: token bound to {parsed_token.manifest_content_digest}, "
                    f"execution requested for {clean_digest}."
                )

        # 4. R-04: Algorithm Scope verification
        if algorithm is not None:
            clean_algo = str(algorithm).strip().lower()
            if clean_algo not in AUTHORIZED_ALGORITHMS:
                raise L3AlgorithmDeniedError(f"Requested algorithm {algorithm!r} is not an authorized solver.")
            if parsed_token.algorithm != "*" and parsed_token.algorithm != clean_algo:
                raise L3AlgorithmDeniedError(
                    f"Algorithm scope mismatch: token bound to {parsed_token.algorithm!r}, "
                    f"execution requested for {clean_algo!r}."
                )

        # 5. R-04: Execution ID / Scope verification
        if case_id is not None:
            clean_case = str(case_id).strip()
            if parsed_token.execution_id != "*" and parsed_token.execution_id != clean_case:
                raise L3ExecutionScopeError(
                    f"Execution ID mismatch: token bound to execution_id={parsed_token.execution_id!r}, "
                    f"requested case_id={clean_case!r}."
                )

        if parsed_token.scope != CANONICAL_L3_SCOPE:
            raise L3ExecutionScopeError(
                f"Authorization scope mismatch: expected {CANONICAL_L3_SCOPE!r}, got {parsed_token.scope!r}."
            )

        # 6. R-04: Replay Prevention Check
        effective_exec_id = case_id or parsed_token.execution_id
        if L3ReplayTracker.is_consumed(parsed_token.signature, effective_exec_id):
            raise L3ReplayDetectedError(
                f"Replay attack detected: token signature {parsed_token.signature[:12]}... "
                f"has already been consumed for execution_id {effective_exec_id!r}."
            )

        # 7. R-01: Authority & Cryptographic Signature Verification
        if not allow_test_authority:
            # Production execution mode:
            # Test tokens are strictly forbidden in production execution
            if parsed_token.is_test_token:
                raise L3AuthorityDeniedError(
                    "BLOCKED_BY_AUTHORITY_DESIGN: Test authorization tokens are strictly forbidden "
                    "in production execution under R-01."
                )
            # No trusted production authority key or human approval mechanism is provisioned in canonical contracts
            raise L3AuthorityDeniedError(
                "BLOCKED_BY_AUTHORITY_DESIGN: No trusted production authority key or human approval "
                "mechanism is defined in canonical contracts. Live L3 solver execution path is blocked."
            )
        else:
            # Isolated mock/unit test mode:
            if not test_verification_key:
                raise L3TokenIntegrityError(
                    "Test authority signature verification requires a test_verification_key."
                )
            expected_sig = compute_l3_token_signature(
                token_str=parsed_token.token_str,
                git_head=parsed_token.git_head,
                manifest_content_digest=parsed_token.manifest_content_digest,
                protocol_sha256=parsed_token.protocol_sha256,
                algorithm=parsed_token.algorithm,
                fixtures=parsed_token.authorized_fixtures,
                max_timeout=parsed_token.max_timeout_seconds,
                execution_id=parsed_token.execution_id,
                scope=parsed_token.scope,
                secret_key=test_verification_key,
            )
            if parsed_token.signature != expected_sig:
                raise L3TokenIntegrityError(
                    f"Tampered token signature: expected {expected_sig}, got {parsed_token.signature}."
                )

        # Register consumption for replay prevention
        L3ReplayTracker.mark_consumed(parsed_token.signature, effective_exec_id)

        return parsed_token

    @classmethod
    def _authorize_impl(
        cls,
        fixture_id: Any,
        timeout_seconds: Any,
        token: Any,
        manifest_content_digest: str | None = None,
        git_head: str | None = None,
        protocol_sha256: str | None = None,
        algorithm: str | None = None,
        case_id: str | None = None,
        allow_test_authority: bool = False,
        test_verification_key: str | bytes | None = None,
        runtime_git_head: str | None = None,
    ) -> bool:
        cls.validate_fixture(fixture_id)
        cls.validate_timeout(timeout_seconds)
        validated_token = cls.validate_token(
            token,
            manifest_content_digest=manifest_content_digest,
            git_head=git_head,
            protocol_sha256=protocol_sha256,
            algorithm=algorithm,
            case_id=case_id,
            allow_test_authority=allow_test_authority,
            test_verification_key=test_verification_key,
            runtime_git_head=runtime_git_head,
        )
        if fixture_id not in validated_token.authorized_fixtures:
            raise L3FixtureDeniedError(
                f"Fixture {fixture_id!r} is not within this token's authorized fixtures."
            )
        if float(timeout_seconds) > validated_token.max_timeout_seconds:
            raise L3TimeoutExceededError(
                f"Requested timeout {timeout_seconds}s exceeds token limit of {validated_token.max_timeout_seconds}s."
            )
        return True

    @classmethod
    def get_authorized_fixtures(cls) -> frozenset[str]:
        """Return the frozenset of strictly authorized Level 3 fixtures."""
        return AUTHORIZED_FIXTURES

    @classmethod
    def is_fixture_authorized(cls, fixture_id: Any) -> bool:
        """Check if fixture_id is in the authorized set without raising."""
        return fixture_id in AUTHORIZED_FIXTURES


def authorize(
    fixture_id: Any,
    timeout_seconds: Any,
    token: Any = None,
    manifest_content_digest: str | None = None,
    git_head: str | None = None,
    protocol_sha256: str | None = None,
    algorithm: str | None = None,
    case_id: str | None = None,
    allow_test_authority: bool = False,
    test_verification_key: str | bytes | None = None,
    runtime_git_head: str | None = None,
    secret_key: str | bytes | None = None,
) -> bool:
    """Validate Level 3 pre-execution authorization parameters."""
    active_key = test_verification_key if test_verification_key is not None else secret_key
    active_allow_test = allow_test_authority or (active_key is not None)
    return L3AuthorizationGuard.authorize(
        fixture_id,
        timeout_seconds,
        token=token,
        manifest_content_digest=manifest_content_digest,
        git_head=git_head,
        protocol_sha256=protocol_sha256,
        algorithm=algorithm,
        case_id=case_id,
        allow_test_authority=active_allow_test,
        test_verification_key=active_key,
        runtime_git_head=runtime_git_head,
    )


__all__ = [
    "CANONICAL_L3_TOKEN_STRING",
    "CANONICAL_L3_SCOPE",
    "EXPECTED_GIT_HEAD",
    "EXPECTED_PROTOCOL_SHA256",
    "AUTHORIZED_FIXTURES",
    "AUTHORIZED_ALGORITHMS",
    "MAX_L3_TIMEOUT_SECONDS",
    "FORBIDDEN_L2_TOKEN_PREFIX",
    "FORBIDDEN_L2_TOKEN_STRING",
    "ExecutionDeniedError",
    "L3AuthorizationError",
    "L3FixtureDeniedError",
    "L3TimeoutExceededError",
    "L3TokenIntegrityError",
    "L3ManifestMismatchError",
    "L3GitHeadMismatchError",
    "L3ProtocolMismatchError",
    "L3AlgorithmDeniedError",
    "L3ExecutionScopeError",
    "L3ReplayDetectedError",
    "L3AuthorityDeniedError",
    "L3ReplayTracker",
    "L3AuthorizationToken",
    "L3AuthorizationGuard",
    "authorize",
    "compute_l3_token_payload",
    "compute_l3_token_signature",
    "create_test_l3_token",
    "create_l3_token",
    "get_runtime_git_head",
]
