"""Unit tests for Level 2 (L2) Authorization Barrier.

Governing contract: docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md §2.6 (BC-06: Three-Tier Authorization Gating).
"""

from __future__ import annotations

import builtins
import os
import subprocess
from typing import Any

import pytest

from experiments.m3.benchmark_harness import ExecutionDeniedError
from experiments.m3.l2_authorization import (
    AUTHORIZED_FIXTURES,
    CANONICAL_L2_TOKEN_STRING,
    EXPECTED_GIT_HEAD,
    FORBIDDEN_L3_TOKEN_PREFIX,
    FORBIDDEN_L3_TOKEN_STRING,
    MAX_L2_TIMEOUT_SECONDS,
    L2AuthorizationError,
    L2AuthorizationGuard,
    L2AuthorizationToken,
    L2FixtureDeniedError,
    L2TimeoutExceededError,
    L2TokenIntegrityError,
    authorize,
    compute_l2_token_signature,
    get_active_l2_token,
    get_canonical_l2_token,
)


# ============================================================================
# 1. Exception Hierarchy Tests
# ============================================================================


def test_exception_hierarchy() -> None:
    """Verify clean exception hierarchy rooted in ExecutionDeniedError."""
    assert issubclass(L2AuthorizationError, ExecutionDeniedError)
    assert issubclass(L2FixtureDeniedError, L2AuthorizationError)
    assert issubclass(L2TimeoutExceededError, L2AuthorizationError)
    assert issubclass(L2TokenIntegrityError, L2AuthorizationError)

    # Broad catch on ExecutionDeniedError must intercept all L2 exceptions
    with pytest.raises(ExecutionDeniedError):
        raise L2FixtureDeniedError("fixture denied")

    with pytest.raises(ExecutionDeniedError):
        raise L2TimeoutExceededError("timeout exceeded")

    with pytest.raises(ExecutionDeniedError):
        raise L2TokenIntegrityError("token invalid")


# ============================================================================
# 2. Positive Authorization Cases
# ============================================================================


@pytest.mark.parametrize("fixture_id", ["fixture_01", "fixture_02"])
@pytest.mark.parametrize("timeout_seconds", [0.001, 1.0, 2.5, 4.999, 5.0])
def test_positive_authorization_string_token(fixture_id: str, timeout_seconds: float) -> None:
    """fixture_01 and fixture_02 with timeout <= 5.0s and valid string token succeed."""
    token = CANONICAL_L2_TOKEN_STRING
    result = L2AuthorizationGuard.authorize(fixture_id, timeout_seconds, token=token)
    assert result is True


@pytest.mark.parametrize("fixture_id", ["fixture_01", "fixture_02"])
def test_positive_authorization_canonical_token_object(fixture_id: str) -> None:
    """L2AuthorizationToken instance succeeds and exposes required metadata."""
    token = get_canonical_l2_token()
    assert isinstance(token, L2AuthorizationToken)
    assert isinstance(token, str)
    assert token == CANONICAL_L2_TOKEN_STRING
    assert token.token_str == CANONICAL_L2_TOKEN_STRING
    assert token.git_head == EXPECTED_GIT_HEAD
    assert token.expected_head == EXPECTED_GIT_HEAD
    assert token.tier == "L2"
    assert token.max_timeout_seconds == 5.0
    assert set(token.authorized_fixtures) == {"fixture_01", "fixture_02"}
    assert token.signature is not None

    result = L2AuthorizationGuard.authorize(fixture_id, 5.0, token=token)
    assert result is True


def test_positive_authorization_dict_token() -> None:
    """Valid structured dictionary token succeeds."""
    token_dict = {
        "token": CANONICAL_L2_TOKEN_STRING,
        "git_head": EXPECTED_GIT_HEAD,
        "authorized_fixtures": ["fixture_01", "fixture_02"],
        "max_timeout_seconds": 5.0,
        "tier": "L2",
    }
    assert L2AuthorizationGuard.authorize("fixture_01", 3.0, token=token_dict) is True
    assert L2AuthorizationGuard.authorize("fixture_02", 5.0, token=token_dict) is True


def test_positive_guard_invocation_interfaces() -> None:
    """Verify classmethod, instance method, callable instance, and helper function."""
    token = get_canonical_l2_token()

    # Classmethod interface
    assert L2AuthorizationGuard.authorize("fixture_01", 5.0, token=token) is True

    # Standalone module function
    assert authorize("fixture_01", 5.0, token=token) is True

    # Instance interface with explicit token in authorize call
    guard_no_default = L2AuthorizationGuard()
    assert guard_no_default.authorize("fixture_01", 5.0, token=token) is True

    # Instance interface with configured default token
    guard_with_token = L2AuthorizationGuard(token=token)
    assert guard_with_token.authorize("fixture_01", 5.0) is True
    assert guard_with_token.authorize("fixture_02", 2.0) is True

    # Callable instance interface
    assert guard_with_token("fixture_01", 4.0) is True
    assert guard_no_default("fixture_02", 3.0, token=token) is True

    # Alias check
    assert get_active_l2_token() == get_canonical_l2_token()


# ============================================================================
# 3. Negative Cases: Fixture Rejections (Fail-Closed)
# ============================================================================


@pytest.mark.parametrize("denied_fixture", ["fixture_03", "fixture_08", "fixture_32"])
def test_negative_denied_fixture_03_08_32(denied_fixture: str) -> None:
    """fixture_03, fixture_08, fixture_32 fail-closed with L2FixtureDeniedError."""
    token = get_canonical_l2_token()
    with pytest.raises(L2FixtureDeniedError, match="DENIED under Level 2 authorization"):
        L2AuthorizationGuard.authorize(denied_fixture, 5.0, token=token)


@pytest.mark.parametrize(
    "invalid_fixture",
    [
        "",
        "   ",
        None,
        "synthetic",
        "synthetic_fixture_01",
        "fixture_00",
        "fixture_99",
        "fixture_01_synthetic",
        "FIXTURE_01",  # Case-sensitive exact match
        123,
        ["fixture_01"],
    ],
)
def test_negative_empty_none_synthetic_fixtures(invalid_fixture: Any) -> None:
    """Empty, None, synthetic, or malformed fixture names fail-closed with L2FixtureDeniedError."""
    token = get_canonical_l2_token()
    with pytest.raises(L2FixtureDeniedError):
        L2AuthorizationGuard.authorize(invalid_fixture, 5.0, token=token)


# ============================================================================
# 4. Negative Cases: Timeout Violations (Fail-Closed)
# ============================================================================


@pytest.mark.parametrize("timeout_seconds", [5.000001, 5.001, 5.1, 10.0, 30.0, 32.0, 100.0])
def test_negative_timeout_exceeded(timeout_seconds: float) -> None:
    """timeout_seconds > 5.0s fail-closed with L2TimeoutExceededError."""
    token = get_canonical_l2_token()
    with pytest.raises(L2TimeoutExceededError, match="exceeds Level 2 ceiling"):
        L2AuthorizationGuard.authorize("fixture_01", timeout_seconds, token=token)


@pytest.mark.parametrize(
    "invalid_timeout",
    [
        0,
        0.0,
        -0.0001,
        -1.0,
        -10.0,
        None,
        float("nan"),
        float("inf"),
        float("-inf"),
        True,   # Booleans must not pass as numeric
        False,
        "5.0",  # String representations must be rejected
        [5.0],
    ],
)
def test_negative_timeout_invalid_or_non_positive(invalid_timeout: Any) -> None:
    """timeout_seconds <= 0, None, NaN, inf, or non-numeric fail-closed with L2TimeoutExceededError."""
    token = get_canonical_l2_token()
    with pytest.raises(L2TimeoutExceededError):
        L2AuthorizationGuard.authorize("fixture_01", invalid_timeout, token=token)


# ============================================================================
# 5. Negative Cases: Token Missing, Empty, Invalid, or Spoofed
# ============================================================================


def test_negative_missing_token() -> None:
    """Missing token (None) fails-closed with L2TokenIntegrityError."""
    guard = L2AuthorizationGuard()
    with pytest.raises(L2TokenIntegrityError, match="Missing L2 authorization token"):
        guard.authorize("fixture_01", 5.0, token=None)

    # Calling guard with no default token and no passed token
    with pytest.raises(L2TokenIntegrityError, match="Missing L2 authorization token"):
        guard.authorize("fixture_01", 5.0)


@pytest.mark.parametrize("empty_token", ["", "   ", "\t\n"])
def test_negative_empty_token(empty_token: str) -> None:
    """Empty or whitespace token strings fail-closed with L2TokenIntegrityError."""
    with pytest.raises(L2TokenIntegrityError, match="cannot be empty"):
        L2AuthorizationGuard.authorize("fixture_01", 5.0, token=empty_token)


@pytest.mark.parametrize(
    "invalid_token",
    [
        "INVALID_TOKEN_STRING",
        "AUTH_L2_UNKNOWN_MOCK",
        "AUTH_L2_SOLVER_SMOKE_INTEGRATION_FIXTURE_03",
        "TOKEN_SPOOFED_12345",
        12345,
        ("AUTH_L2_SOLVER_SMOKE_INTEGRATION_FIXTURE_01_02",),
    ],
)
def test_negative_invalid_or_spoofed_token_string(invalid_token: Any) -> None:
    """Invalid, unrecognized, or spoofed token strings fail-closed with L2TokenIntegrityError."""
    with pytest.raises(L2TokenIntegrityError):
        L2AuthorizationGuard.authorize("fixture_01", 5.0, token=invalid_token)


# ============================================================================
# 6. Negative Cases: L3 Tokens Strictly Prohibited Under L2
# ============================================================================


@pytest.mark.parametrize(
    "l3_token",
    [
        FORBIDDEN_L3_TOKEN_STRING,
        "AUTH_L3_FULL_TRACK4_BENCHMARK_896",
        "AUTH_L3_ANY_CAMPAIGN",
        f"{FORBIDDEN_L3_TOKEN_PREFIX}_TEST",
    ],
)
def test_negative_l3_tokens_strictly_prohibited(l3_token: str) -> None:
    """L3 campaign tokens must strictly not be produced or accepted as L2."""
    with pytest.raises(L2TokenIntegrityError, match="Level 3 tokens cannot be accepted"):
        L2AuthorizationGuard.authorize("fixture_01", 5.0, token=l3_token)

    # Attempting to construct L2AuthorizationToken with L3 token or tier fails
    with pytest.raises(L2TokenIntegrityError):
        L2AuthorizationToken(token_str=l3_token)

    with pytest.raises(L2TokenIntegrityError):
        L2AuthorizationToken(tier="L3")


def test_canonical_factory_never_generates_l3() -> None:
    """get_canonical_l2_token strictly returns an L2 token, never an L3 token."""
    token = get_canonical_l2_token()
    assert token.tier == "L2"
    assert FORBIDDEN_L3_TOKEN_PREFIX not in token.token_str
    assert token.token_str != FORBIDDEN_L3_TOKEN_STRING


# ============================================================================
# 7. Negative Cases: Tampered Structured Tokens
# ============================================================================


def test_negative_tampered_git_head_in_token_structure() -> None:
    """Token with mismatched or tampered git HEAD fails-closed."""
    tampered_dict = {
        "token": CANONICAL_L2_TOKEN_STRING,
        "git_head": "0000000000000000000000000000000000000000",
        "tier": "L2",
    }
    with pytest.raises(L2TokenIntegrityError, match="Git HEAD mismatch"):
        L2AuthorizationGuard.authorize("fixture_01", 5.0, token=tampered_dict)

    # Tampered L2AuthorizationToken object
    tampered_obj = L2AuthorizationToken(git_head="deadbeef" * 5)
    with pytest.raises(L2TokenIntegrityError, match="Git HEAD mismatch"):
        L2AuthorizationGuard.authorize("fixture_01", 5.0, token=tampered_obj)


def test_negative_tampered_signature_in_token_structure() -> None:
    """Token with corrupted cryptographic signature fails-closed."""
    tampered_dict = {
        "token": CANONICAL_L2_TOKEN_STRING,
        "git_head": EXPECTED_GIT_HEAD,
        "tier": "L2",
        "signature": "corrupted_signature_hash_1234567890",
    }
    with pytest.raises(L2TokenIntegrityError, match="Tampered token signature"):
        L2AuthorizationGuard.authorize("fixture_01", 5.0, token=tampered_dict)


def test_negative_tampered_timeout_in_token_structure() -> None:
    """Token structure claiming max_timeout_seconds > 5.0s fails-closed."""
    tampered_dict = {
        "token": CANONICAL_L2_TOKEN_STRING,
        "git_head": EXPECTED_GIT_HEAD,
        "max_timeout_seconds": 30.0,
        "tier": "L2",
    }
    with pytest.raises(L2TokenIntegrityError, match="max_timeout_seconds=30.0 > 5.0s"):
        L2AuthorizationGuard.authorize("fixture_01", 5.0, token=tampered_dict)


def test_negative_tampered_fixtures_in_token_structure() -> None:
    """Token structure claiming fixtures outside fixture_01/02 fails-closed."""
    tampered_dict = {
        "token": CANONICAL_L2_TOKEN_STRING,
        "git_head": EXPECTED_GIT_HEAD,
        "authorized_fixtures": ["fixture_01", "fixture_03"],
        "tier": "L2",
    }
    with pytest.raises(L2TokenIntegrityError, match="authorizes fixtures outside L2 scope"):
        L2AuthorizationGuard.authorize("fixture_01", 5.0, token=tampered_dict)


# ============================================================================
# 8. Pre-Execution Isolation: Zero Processes Spawning & Zero cgroup Access
# ============================================================================


def test_pre_execution_gate_zero_processes_zero_cgroup_access(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify that authorization check never spawns processes or opens cgroups."""
    # 1. Intercept all subprocess / process creation mechanisms
    def forbidden_spawn(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("Process creation attempted during authorization check!")

    monkeypatch.setattr(subprocess, "Popen", forbidden_spawn)
    monkeypatch.setattr(subprocess, "run", forbidden_spawn)
    monkeypatch.setattr(subprocess, "call", forbidden_spawn)
    monkeypatch.setattr(subprocess, "check_call", forbidden_spawn)
    monkeypatch.setattr(subprocess, "check_output", forbidden_spawn)
    monkeypatch.setattr(os, "system", forbidden_spawn)
    if hasattr(os, "fork"):
        monkeypatch.setattr(os, "fork", forbidden_spawn)
    if hasattr(os, "posix_spawn"):
        monkeypatch.setattr(os, "posix_spawn", forbidden_spawn)
    if hasattr(os, "posix_spawnp"):
        monkeypatch.setattr(os, "posix_spawnp", forbidden_spawn)

    # 2. Intercept filesystem operations targeting cgroups
    real_open = builtins.open

    def guarded_open(file: Any, *args: Any, **kwargs: Any) -> Any:
        file_str = str(file)
        if "/sys/fs/cgroup" in file_str or "cgroup" in file_str:
            raise AssertionError(f"cgroup access attempted during authorization: {file_str}")
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", guarded_open)

    token = get_canonical_l2_token()

    # Positive checks under complete process & cgroup lock
    assert L2AuthorizationGuard.authorize("fixture_01", 5.0, token=token) is True
    assert L2AuthorizationGuard.authorize("fixture_02", 1.5, token=token) is True

    # Negative checks under complete process & cgroup lock
    with pytest.raises(L2FixtureDeniedError):
        L2AuthorizationGuard.authorize("fixture_03", 5.0, token=token)

    with pytest.raises(L2TimeoutExceededError):
        L2AuthorizationGuard.authorize("fixture_01", 10.0, token=token)

    with pytest.raises(L2TokenIntegrityError):
        L2AuthorizationGuard.authorize("fixture_01", 5.0, token="INVALID")


# ============================================================================
# 9. Guard Inspection Helpers & Signature Utility
# ============================================================================


def test_guard_helpers_and_signatures() -> None:
    """Test get_authorized_fixtures and is_fixture_authorized helpers."""
    assert AUTHORIZED_FIXTURES == frozenset({"fixture_01", "fixture_02"})
    assert MAX_L2_TIMEOUT_SECONDS == 5.0
    assert L2AuthorizationGuard.get_authorized_fixtures() == AUTHORIZED_FIXTURES
    assert L2AuthorizationGuard.is_fixture_authorized("fixture_01") is True
    assert L2AuthorizationGuard.is_fixture_authorized("fixture_02") is True
    assert L2AuthorizationGuard.is_fixture_authorized("fixture_03") is False
    assert L2AuthorizationGuard.is_fixture_authorized("synthetic") is False

    # Signature computation stability
    sig1 = compute_l2_token_signature("TOKEN", "HEAD", ("fixture_01", "fixture_02"), 5.0)
    sig2 = compute_l2_token_signature("TOKEN", "HEAD", ("fixture_02", "fixture_01"), 5.0)
    assert sig1 == sig2  # Sorting invariant
