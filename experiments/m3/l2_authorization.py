"""Level 2 (L2) — Solver Smoke Integration Authorization Barrier.

Governing contract: docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md §2.6 (BC-06: Three-Tier Authorization Gating).

Level 2 (L2) authorizes solver smoke integration strictly for:
- Authorized fixtures: 'fixture_01' and 'fixture_02' only.
- Maximum timeout: strictly <= 5.0 seconds.
- Explicit human authorization token or approved L2 structure bound to expected HEAD.
- Strict pre-execution gate before any worker process or cgroup is spawned.
- Fail-closed on missing, empty, invalid, or tampered tokens.
- Rejection of L3 benchmark tokens.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence
from typing import Any

from experiments.m3.benchmark_harness import ExecutionDeniedError


# Canonical Constants
CANONICAL_L2_TOKEN_STRING: str = "AUTH_L2_SOLVER_SMOKE_INTEGRATION_FIXTURE_01_02"
EXPECTED_GIT_HEAD: str = "e34fa018e922ca5ada6221029d2e6f9d94f8bf0b"
AUTHORIZED_FIXTURES: frozenset[str] = frozenset({"fixture_01", "fixture_02"})
MAX_L2_TIMEOUT_SECONDS: float = 5.0
FORBIDDEN_L3_TOKEN_PREFIX: str = "AUTH_L3"
FORBIDDEN_L3_TOKEN_STRING: str = "AUTH_L3_FULL_TRACK4_BENCHMARK_896"


# Exception Hierarchy
class L2AuthorizationError(ExecutionDeniedError):
    """Base exception for all Level 2 (L2) authorization gate rejections."""


class L2FixtureDeniedError(L2AuthorizationError):
    """Raised when the requested fixture is not permitted under Level 2 authorization."""


class L2TimeoutExceededError(L2AuthorizationError):
    """Raised when the requested timeout exceeds the Level 2 maximum (5.0s) or is invalid."""


class L2TokenIntegrityError(L2AuthorizationError):
    """Raised when the authorization token is missing, invalid, tampered, or for wrong tier."""


def compute_l2_token_signature(
    token_str: str,
    git_head: str,
    fixtures: Sequence[str] = ("fixture_01", "fixture_02"),
    max_timeout: float = 5.0,
) -> str:
    """Compute deterministic cryptographic signature for an L2 token structure."""
    normalized_fixtures = ",".join(sorted(fixtures))
    payload = f"{token_str}:{git_head}:{normalized_fixtures}:{max_timeout:.1f}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


CANONICAL_L2_SIGNATURE: str = compute_l2_token_signature(
    CANONICAL_L2_TOKEN_STRING,
    EXPECTED_GIT_HEAD,
    ("fixture_01", "fixture_02"),
    MAX_L2_TIMEOUT_SECONDS,
)


class L2AuthorizationToken(str):
    """Immutable Level 2 authorization token representation.

    Inherits from str so that token == CANONICAL_L2_TOKEN_STRING evaluates to True,
    while also providing structured inspection fields.
    """

    def __new__(
        cls,
        token_str: str = CANONICAL_L2_TOKEN_STRING,
        git_head: str = EXPECTED_GIT_HEAD,
        authorized_fixtures: Sequence[str] = ("fixture_01", "fixture_02"),
        max_timeout_seconds: float = MAX_L2_TIMEOUT_SECONDS,
        tier: str = "L2",
        signature: str | None = None,
    ) -> L2AuthorizationToken:
        if FORBIDDEN_L3_TOKEN_PREFIX in token_str or tier == "L3":
            raise L2TokenIntegrityError(
                "Cannot construct Level 2 token with L3 tier or credentials."
            )
        instance = super().__new__(cls, token_str)
        instance._token_str = token_str
        instance._git_head = git_head
        instance._authorized_fixtures = tuple(sorted(authorized_fixtures))
        instance._max_timeout_seconds = float(max_timeout_seconds)
        instance._tier = tier
        instance._signature = signature or compute_l2_token_signature(
            token_str, git_head, instance._authorized_fixtures, instance._max_timeout_seconds
        )
        return instance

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
    def authorized_fixtures(self) -> tuple[str, ...]:
        return self._authorized_fixtures

    @property
    def max_timeout_seconds(self) -> float:
        return self._max_timeout_seconds

    @property
    def tier(self) -> str:
        return self._tier

    @property
    def signature(self) -> str:
        return self._signature

    def to_dict(self) -> dict[str, Any]:
        return {
            "token": self._token_str,
            "git_head": self._git_head,
            "authorized_fixtures": list(self._authorized_fixtures),
            "max_timeout_seconds": self._max_timeout_seconds,
            "tier": self._tier,
            "signature": self._signature,
        }


def get_canonical_l2_token() -> L2AuthorizationToken:
    """Factory helper to obtain the canonical active L2 authorization token."""
    return L2AuthorizationToken()


def get_active_l2_token() -> L2AuthorizationToken:
    """Alias for get_canonical_l2_token."""
    return get_canonical_l2_token()


class _AuthorizeDescriptor:
    """Allows authorize() to be called on either the class or an instance seamlessly."""

    def __get__(self, instance: Any, owner: type[L2AuthorizationGuard]) -> Any:
        if instance is None:
            def _classmethod_authorize(
                fixture_id: Any,
                timeout_seconds: Any,
                token: Any = None,
            ) -> bool:
                return owner._authorize_impl(fixture_id, timeout_seconds, token)

            return _classmethod_authorize
        else:
            def _instance_authorize(
                fixture_id: Any,
                timeout_seconds: Any,
                token: Any = None,
            ) -> bool:
                active_token = token if token is not None else instance.default_token
                return owner._authorize_impl(fixture_id, timeout_seconds, active_token)

            return _instance_authorize


class L2AuthorizationGuard:
    """Enforces pre-execution Level 2 (L2) authorization barrier.

    Verifies fixture ID, timeout, and authorization token fail-closed before
    any worker process or cgroup is allocated or spawned.
    """

    def __init__(self, token: Any = None) -> None:
        self.default_token = token

    authorize = _AuthorizeDescriptor()

    def __call__(self, fixture_id: Any, timeout_seconds: Any, token: Any = None) -> bool:
        active_token = token if token is not None else self.default_token
        return self._authorize_impl(fixture_id, timeout_seconds, active_token)

    @classmethod
    def validate_fixture(cls, fixture_id: Any) -> str:
        """Validate that fixture_id is permitted under Level 2 authorization.

        Raises L2FixtureDeniedError if invalid.
        """
        if fixture_id is None:
            raise L2FixtureDeniedError("Fixture ID cannot be None under Level 2 authorization.")
        if not isinstance(fixture_id, str):
            raise L2FixtureDeniedError(
                f"Fixture ID must be a string, got {type(fixture_id).__name__}."
            )
        cleaned = fixture_id.strip()
        if not cleaned:
            raise L2FixtureDeniedError("Fixture ID cannot be empty under Level 2 authorization.")
        if fixture_id not in AUTHORIZED_FIXTURES:
            raise L2FixtureDeniedError(
                f"Fixture '{fixture_id}' is DENIED under Level 2 authorization. "
                f"L2 execution is strictly authorized ONLY for {sorted(AUTHORIZED_FIXTURES)}."
            )
        return fixture_id

    @classmethod
    def validate_timeout(cls, timeout_seconds: Any) -> float:
        """Validate that timeout_seconds is within the <= 5.0s Level 2 ceiling.

        Raises L2TimeoutExceededError if invalid.
        """
        if timeout_seconds is None:
            raise L2TimeoutExceededError("Timeout cannot be None under Level 2 authorization.")
        if isinstance(timeout_seconds, bool):
            raise L2TimeoutExceededError("Timeout cannot be a boolean value.")
        if not isinstance(timeout_seconds, (int, float)):
            raise L2TimeoutExceededError(
                f"Timeout must be a numeric value (int or float), got {type(timeout_seconds).__name__}."
            )
        if math.isnan(timeout_seconds):
            raise L2TimeoutExceededError("Timeout cannot be NaN.")
        if math.isinf(timeout_seconds):
            raise L2TimeoutExceededError("Timeout cannot be infinite.")
        val = float(timeout_seconds)
        if val <= 0.0:
            raise L2TimeoutExceededError(
                f"Timeout must be strictly positive (> 0.0s), got {timeout_seconds}."
            )
        if val > MAX_L2_TIMEOUT_SECONDS:
            raise L2TimeoutExceededError(
                f"Requested timeout {timeout_seconds}s exceeds Level 2 ceiling of {MAX_L2_TIMEOUT_SECONDS}s."
            )
        return val

    @classmethod
    def validate_token(cls, token: Any) -> L2AuthorizationToken:
        """Validate human authorization token for Level 2 execution.

        Raises L2TokenIntegrityError if missing, invalid, tampered, or L3 token.
        """
        if token is None:
            raise L2TokenIntegrityError(
                "Missing L2 authorization token: explicit human approval token is required."
            )

        if isinstance(token, L2AuthorizationToken):
            if token.token_str != CANONICAL_L2_TOKEN_STRING:
                raise L2TokenIntegrityError(
                    f"Invalid token string in L2AuthorizationToken: '{token.token_str}'."
                )
            if token.tier != "L2":
                raise L2TokenIntegrityError(f"Invalid tier: '{token.tier}'. Expected 'L2'.")
            if token.git_head != EXPECTED_GIT_HEAD:
                raise L2TokenIntegrityError(
                    f"Git HEAD mismatch: expected {EXPECTED_GIT_HEAD}, got {token.git_head}."
                )
            if any(f not in AUTHORIZED_FIXTURES for f in token.authorized_fixtures):
                raise L2TokenIntegrityError(
                    f"Token specifies unauthorized fixtures: {token.authorized_fixtures}."
                )
            if token.max_timeout_seconds > MAX_L2_TIMEOUT_SECONDS:
                raise L2TokenIntegrityError(
                    f"Token timeout {token.max_timeout_seconds}s exceeds {MAX_L2_TIMEOUT_SECONDS}s."
                )
            expected_sig = compute_l2_token_signature(
                token.token_str,
                token.git_head,
                token.authorized_fixtures,
                token.max_timeout_seconds,
            )
            if token.signature != expected_sig:
                raise L2TokenIntegrityError(
                    f"Tampered token signature: expected {expected_sig}, got {token.signature}."
                )
            return token

        # Detect forbidden L3 tokens immediately
        if isinstance(token, str):
            if FORBIDDEN_L3_TOKEN_PREFIX in token:
                raise L2TokenIntegrityError(
                    f"Forbidden L3 token '{token}' rejected: Level 3 tokens cannot be accepted for L2."
                )
            if not token.strip():
                raise L2TokenIntegrityError("L2 authorization token cannot be empty.")
            if token.strip() != CANONICAL_L2_TOKEN_STRING:
                raise L2TokenIntegrityError(
                    f"Invalid L2 authorization token: '{token}'. Token mismatch or spoofed token."
                )
            return L2AuthorizationToken(token_str=token.strip())

        if isinstance(token, dict):
            token_val = token.get("token") or token.get("token_str")
            if not token_val:
                raise L2TokenIntegrityError("Missing 'token' string field in token structure.")
            if FORBIDDEN_L3_TOKEN_PREFIX in str(token_val):
                raise L2TokenIntegrityError(
                    f"Forbidden L3 token in structure: '{token_val}'."
                )
            if str(token_val).strip() != CANONICAL_L2_TOKEN_STRING:
                raise L2TokenIntegrityError(
                    f"Invalid token value in structure: '{token_val}'."
                )
            tier = token.get("tier", "L2")
            if tier != "L2":
                raise L2TokenIntegrityError(
                    f"Invalid tier in token structure: '{tier}'. Expected 'L2'."
                )
            git_head = token.get("git_head") or token.get("expected_head")
            if git_head is not None and git_head != EXPECTED_GIT_HEAD:
                raise L2TokenIntegrityError(
                    f"Git HEAD mismatch in token: expected {EXPECTED_GIT_HEAD}, got {git_head}."
                )
            max_timeout = token.get("max_timeout_seconds")
            if max_timeout is not None and float(max_timeout) > MAX_L2_TIMEOUT_SECONDS:
                raise L2TokenIntegrityError(
                    f"Token specifies max_timeout_seconds={max_timeout} > {MAX_L2_TIMEOUT_SECONDS}s."
                )
            fixtures = token.get("authorized_fixtures")
            if fixtures is not None:
                if any(f not in AUTHORIZED_FIXTURES for f in fixtures):
                    raise L2TokenIntegrityError(
                        f"Token authorizes fixtures outside L2 scope: {fixtures}."
                    )
            sig = token.get("signature")
            if sig is not None:
                expected_sig = compute_l2_token_signature(
                    CANONICAL_L2_TOKEN_STRING,
                    git_head or EXPECTED_GIT_HEAD,
                    fixtures or ("fixture_01", "fixture_02"),
                    float(max_timeout or MAX_L2_TIMEOUT_SECONDS),
                )
                if sig != expected_sig:
                    raise L2TokenIntegrityError(
                        f"Tampered token signature: expected {expected_sig}, got {sig}."
                    )
            return L2AuthorizationToken(
                token_str=str(token_val).strip(),
                git_head=git_head or EXPECTED_GIT_HEAD,
                authorized_fixtures=fixtures or ("fixture_01", "fixture_02"),
                max_timeout_seconds=float(max_timeout or MAX_L2_TIMEOUT_SECONDS),
                tier=tier,
                signature=sig,
            )

        raise L2TokenIntegrityError(
            f"Unsupported token type: {type(token).__name__}. Must be str, dict, or L2AuthorizationToken."
        )

    @classmethod
    def _authorize_impl(cls, fixture_id: Any, timeout_seconds: Any, token: Any) -> bool:
        cls.validate_token(token)
        cls.validate_fixture(fixture_id)
        cls.validate_timeout(timeout_seconds)
        return True

    @classmethod
    def get_authorized_fixtures(cls) -> frozenset[str]:
        """Return the frozenset of strictly authorized Level 2 fixtures."""
        return AUTHORIZED_FIXTURES

    @classmethod
    def is_fixture_authorized(cls, fixture_id: Any) -> bool:
        """Check if fixture_id is in the authorized set without raising."""
        return fixture_id in AUTHORIZED_FIXTURES


def authorize(fixture_id: Any, timeout_seconds: Any, token: Any = None) -> bool:
    """Validate Level 2 pre-execution authorization parameters."""
    return L2AuthorizationGuard.authorize(fixture_id, timeout_seconds, token=token)


__all__ = [
    "CANONICAL_L2_SIGNATURE",
    "CANONICAL_L2_TOKEN_STRING",
    "EXPECTED_GIT_HEAD",
    "AUTHORIZED_FIXTURES",
    "MAX_L2_TIMEOUT_SECONDS",
    "FORBIDDEN_L3_TOKEN_PREFIX",
    "FORBIDDEN_L3_TOKEN_STRING",
    "ExecutionDeniedError",
    "L2AuthorizationError",
    "L2FixtureDeniedError",
    "L2TimeoutExceededError",
    "L2TokenIntegrityError",
    "L2AuthorizationToken",
    "L2AuthorizationGuard",
    "authorize",
    "compute_l2_token_signature",
    "get_canonical_l2_token",
    "get_active_l2_token",
]
