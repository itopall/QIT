"""Comprehensive unit and mock tests for Level 3 (L3) Authorization Barrier.

Governing contract: docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md §2.6 (BC-06).
Gates: Gate G-M3-4B-EXEC, Gate G-WP7.3.

Verifies:
1. Default-Deny & Bare-Text Rejection (R-01):
   - Missing, None, or empty tokens are strictly rejected.
   - Bare string tokens without cryptographic structure fail closed.
   - Unkeyed SHA-256 signatures are forbidden and rejected.
   - Production mode rejects execution fail-closed with BLOCKED_BY_AUTHORITY_DESIGN.
2. Cross-Tier Isolation:
   - L2 tokens are rejected by the L3 authorization guard.
   - L3 tokens are rejected by the L2 authorization guard.
3. Cryptographic Binding & Integrity (R-01, R-03, R-04):
   - Runtime Git HEAD verification independently of caller (R-03).
   - Bound Protocol SHA-256 verification.
   - Manifest content digest binding.
   - Algorithm scope verification (R-04).
   - Execution ID / Case ID scope verification (R-04).
   - Signature tampering detection (raises L3TokenIntegrityError).
   - Key mismatch rejection.
4. Replay Prevention (R-04):
   - Replay of consumed token raises L3ReplayDetectedError.
5. Fixture Inventory Scope:
   - All 32 Task 31B fixtures (fixture_01..fixture_32) permitted.
   - Fixtures outside 1..32 raise L3FixtureDeniedError.
6. Timeout Boundaries:
   - Timeout <= 30.0s allowed.
   - Timeout > 30.0s, negative, zero, NaN, Inf, non-numeric raise L3TimeoutExceededError.
"""

from __future__ import annotations

import json
import math
from typing import Any
import pytest

from experiments.m3.benchmark_harness import ExecutionDeniedError
import experiments.m3.l2_authorization as l2_auth
import experiments.m3.l3_authorization as l3_auth
from experiments.m3.l3_authorization import (
    AUTHORIZED_FIXTURES,
    CANONICAL_L3_TOKEN_STRING,
    CANONICAL_L3_SCOPE,
    EXPECTED_GIT_HEAD,
    EXPECTED_PROTOCOL_SHA256,
    MAX_L3_TIMEOUT_SECONDS,
    L3AlgorithmDeniedError,
    L3AuthorityDeniedError,
    L3AuthorizationError,
    L3AuthorizationGuard,
    L3AuthorizationToken,
    L3ExecutionScopeError,
    L3FixtureDeniedError,
    L3GitHeadMismatchError,
    L3ManifestMismatchError,
    L3ProtocolMismatchError,
    L3ReplayDetectedError,
    L3ReplayTracker,
    L3TimeoutExceededError,
    L3TokenIntegrityError,
    authorize,
    compute_l3_token_payload,
    compute_l3_token_signature,
    create_test_l3_token,
    create_l3_token,
    get_runtime_git_head,
)

SAMPLE_MANIFEST_DIGEST: str = "11112222333344445555666677778888aaaabbbbccccddddeeeeffff00001111"
OTHER_MANIFEST_DIGEST: str = "99998888777766665555444433332222aaaabbbbccccddddeeeeffff00002222"
TEST_SECRET_KEY: str = "test_human_authority_key_mock_31b_track4"


@pytest.fixture(autouse=True)
def reset_replay_tracker() -> None:
    """Ensure in-memory replay tracker is fresh for every test."""
    L3ReplayTracker.reset()


@pytest.fixture
def valid_l3_token() -> L3AuthorizationToken:
    """Construct a canonical test L3 token bound to SAMPLE_MANIFEST_DIGEST and current HEAD."""
    return create_test_l3_token(
        manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
        secret_key=TEST_SECRET_KEY,
    )


# ==============================================================================
# 1. Default-Deny, Bare-Text, and Authority Model Tests (R-01)
# ==============================================================================


class TestDefaultDenyAndAuthorityDesign:
    """Verify that execution is denied by default and authority model fails closed."""

    def test_default_deny_when_token_is_none(self) -> None:
        """Missing token raises L3TokenIntegrityError."""
        with pytest.raises(L3TokenIntegrityError) as exc:
            authorize("fixture_01", 10.0, token=None, manifest_content_digest=SAMPLE_MANIFEST_DIGEST)
        assert issubclass(L3TokenIntegrityError, ExecutionDeniedError)
        assert "Missing L3 authorization token" in str(exc.value)

    def test_bare_text_token_string_rejected(self) -> None:
        """A bare text token without cryptographic structure is rejected fail-closed."""
        with pytest.raises(L3TokenIntegrityError) as exc:
            authorize(
                "fixture_01",
                10.0,
                token=CANONICAL_L3_TOKEN_STRING,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
            )
        assert "Bare text token rejected" in str(exc.value)

    def test_empty_string_token_rejected(self) -> None:
        """Empty string token is rejected."""
        with pytest.raises(L3TokenIntegrityError):
            authorize("fixture_01", 10.0, token="", manifest_content_digest=SAMPLE_MANIFEST_DIGEST)

    def test_whitespace_string_token_rejected(self) -> None:
        """Whitespace string token is rejected."""
        with pytest.raises(L3TokenIntegrityError):
            authorize("fixture_01", 10.0, token="   ", manifest_content_digest=SAMPLE_MANIFEST_DIGEST)

    def test_unkeyed_signature_computation_strictly_forbidden(self) -> None:
        """Attempting to compute an L3 signature without a secret key raises ValueError (R-01)."""
        with pytest.raises(ValueError) as exc:
            compute_l3_token_signature(
                token_str=CANONICAL_L3_TOKEN_STRING,
                git_head=get_runtime_git_head(),
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                secret_key=None,
            )
        assert "Unkeyed digest is strictly forbidden" in str(exc.value)

    def test_unkeyed_create_l3_token_strictly_forbidden(self) -> None:
        """Factory helper requires secret_key; unkeyed creation fails (R-01)."""
        with pytest.raises(ValueError) as exc:
            create_l3_token(manifest_content_digest=SAMPLE_MANIFEST_DIGEST, secret_key=None)
        assert "Unkeyed token generation is forbidden" in str(exc.value)

    def test_production_mode_blocks_execution_by_authority_design(
        self, valid_l3_token: L3AuthorizationToken
    ) -> None:
        """In production mode without external authority infrastructure, L3 execution is blocked (R-01)."""
        with pytest.raises(L3AuthorityDeniedError) as exc:
            # allow_test_authority is False by default
            L3AuthorizationGuard.authorize(
                "fixture_01",
                10.0,
                token=valid_l3_token,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                allow_test_authority=False,
            )
        assert "BLOCKED_BY_AUTHORITY_DESIGN" in str(exc.value)

    def test_test_token_rejected_in_production_mode(
        self, valid_l3_token: L3AuthorizationToken
    ) -> None:
        """A test token is explicitly rejected when presented to production gate."""
        with pytest.raises(L3AuthorityDeniedError) as exc:
            authorize(
                "fixture_01",
                10.0,
                token=valid_l3_token,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                allow_test_authority=False,
            )
        assert "BLOCKED_BY_AUTHORITY_DESIGN" in str(exc.value)
        assert "Test authorization tokens are strictly forbidden" in str(exc.value)


# ==============================================================================
# 2. Cross-Tier Isolation Tests (L2 vs L3)
# ==============================================================================


class TestCrossTierIsolation:
    """Verify strict mutual exclusion between L2 smoke tokens and L3 benchmark tokens."""

    def test_l2_token_rejected_by_l3_guard(self) -> None:
        """L2 canonical token is strictly rejected by L3 guard."""
        with pytest.raises(L3TokenIntegrityError) as exc:
            authorize(
                "fixture_01",
                5.0,
                token=l2_auth.CANONICAL_L2_TOKEN_STRING,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                secret_key=TEST_SECRET_KEY,
            )
        assert "Forbidden L2 token" in str(exc.value)

    def test_l2_structured_dict_rejected_by_l3_guard(self) -> None:
        """L2 dictionary structure is rejected by L3 guard."""
        l2_dict = l2_auth.get_canonical_l2_token().to_dict()
        with pytest.raises(L3TokenIntegrityError) as exc:
            authorize(
                "fixture_01",
                5.0,
                token=l2_dict,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                secret_key=TEST_SECRET_KEY,
            )
        assert "Forbidden L2 token" in str(exc.value) or "Invalid tier" in str(exc.value)

    def test_l3_token_rejected_by_l2_guard(self, valid_l3_token: L3AuthorizationToken) -> None:
        """L3 structured token dictionary is strictly rejected by L2 guard."""
        with pytest.raises(l2_auth.L2TokenIntegrityError):
            l2_auth.authorize("fixture_01", 5.0, token=valid_l3_token.to_dict())

    def test_l3_token_cannot_be_instantiated_with_l2_tier(self) -> None:
        """Attempting to construct an L3 token with tier='L2' raises L3TokenIntegrityError."""
        with pytest.raises(L3TokenIntegrityError):
            L3AuthorizationToken(
                token_str=CANONICAL_L3_TOKEN_STRING,
                git_head=get_runtime_git_head(),
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                tier="L2",
                signature="0" * 64,
            )

    def test_l3_token_cannot_be_instantiated_with_l2_token_string(self) -> None:
        """Attempting to construct an L3 token with L2 token string raises L3TokenIntegrityError."""
        with pytest.raises(L3TokenIntegrityError):
            L3AuthorizationToken(
                token_str=l2_auth.CANONICAL_L2_TOKEN_STRING,
                git_head=get_runtime_git_head(),
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                tier="L3",
                signature="0" * 64,
            )


# ==============================================================================
# 3. Cryptographic Binding, Scope, and Git HEAD Tests (R-01, R-03, R-04)
# ==============================================================================


class TestCryptographicBinding:
    """Verify binding to runtime Git HEAD, protocol SHA-256, manifest, algorithm, and scopes."""

    def test_valid_token_and_matching_manifest_passes(
        self, valid_l3_token: L3AuthorizationToken
    ) -> None:
        """Valid token matching manifest digest and secret key succeeds in test mode."""
        assert authorize(
            "fixture_01",
            15.0,
            token=valid_l3_token,
            manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
            secret_key=TEST_SECRET_KEY,
        ) is True

    def test_valid_token_as_dict_passes(
        self, valid_l3_token: L3AuthorizationToken
    ) -> None:
        """Valid token passed as a dictionary succeeds."""
        assert authorize(
            "fixture_02",
            20.0,
            token=valid_l3_token.to_dict(),
            manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
            secret_key=TEST_SECRET_KEY,
        ) is True

    def test_valid_token_as_json_string_passes(
        self, valid_l3_token: L3AuthorizationToken
    ) -> None:
        """Valid token serialized as a JSON string succeeds."""
        json_str = json.dumps(valid_l3_token.to_dict())
        assert authorize(
            "fixture_03",
            25.0,
            token=json_str,
            manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
            secret_key=TEST_SECRET_KEY,
        ) is True

    def test_tampered_signature_rejected(
        self, valid_l3_token: L3AuthorizationToken
    ) -> None:
        """Modifying the signature causes fail-closed rejection."""
        t_dict = valid_l3_token.to_dict()
        t_dict["signature"] = "0" * 64
        with pytest.raises(L3TokenIntegrityError) as exc:
            authorize(
                "fixture_01",
                10.0,
                token=t_dict,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                secret_key=TEST_SECRET_KEY,
            )
        assert "Tampered token signature" in str(exc.value)

    def test_wrong_secret_key_rejected(
        self, valid_l3_token: L3AuthorizationToken
    ) -> None:
        """Verification with incorrect secret key fails signature check."""
        with pytest.raises(L3TokenIntegrityError) as exc:
            authorize(
                "fixture_01",
                10.0,
                token=valid_l3_token,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                secret_key="completely_wrong_key",
            )
        assert "Tampered token signature" in str(exc.value)

    def test_manifest_digest_mismatch_rejected(
        self, valid_l3_token: L3AuthorizationToken
    ) -> None:
        """Executing against a different manifest than bound in token is rejected."""
        with pytest.raises(L3ManifestMismatchError) as exc:
            authorize(
                "fixture_01",
                10.0,
                token=valid_l3_token,
                manifest_content_digest=OTHER_MANIFEST_DIGEST,
                secret_key=TEST_SECRET_KEY,
            )
        assert "Manifest digest mismatch" in str(exc.value)

    def test_invalid_manifest_digest_format_rejected(self) -> None:
        """Non-hex or non-64-char manifest digest raises L3ManifestMismatchError."""
        with pytest.raises(L3ManifestMismatchError):
            create_test_l3_token(manifest_content_digest="not-a-sha256", secret_key=TEST_SECRET_KEY)

    def test_git_head_mismatch_rejected(self) -> None:
        """Token bound to a Git HEAD different from runtime HEAD raises L3GitHeadMismatchError (R-03)."""
        bad_head = "0" * 40
        token_bad = create_test_l3_token(
            manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
            git_head=bad_head,
            secret_key=TEST_SECRET_KEY,
        )
        with pytest.raises(L3GitHeadMismatchError) as exc:
            authorize(
                "fixture_01",
                10.0,
                token=token_bad,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                secret_key=TEST_SECRET_KEY,
            )
        assert "Git HEAD mismatch" in str(exc.value)

    def test_caller_git_head_spoofing_rejected(
        self, valid_l3_token: L3AuthorizationToken
    ) -> None:
        """Caller passing a spoofed --git-head that contradicts runtime HEAD is rejected (R-03)."""
        spoofed_head = "1" * 40
        with pytest.raises(L3GitHeadMismatchError) as exc:
            authorize(
                "fixture_01",
                10.0,
                token=valid_l3_token,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                git_head=spoofed_head,
                secret_key=TEST_SECRET_KEY,
            )
        assert "Caller Git HEAD mismatch" in str(exc.value)

    def test_protocol_sha256_mismatch_rejected(self) -> None:
        """Token bound to a non-canonical protocol SHA-256 raises L3ProtocolMismatchError."""
        bad_proto = "f" * 64
        token_bad = create_test_l3_token(
            manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
            protocol_sha256=bad_proto,
            secret_key=TEST_SECRET_KEY,
        )
        with pytest.raises(L3ProtocolMismatchError) as exc:
            authorize(
                "fixture_01",
                10.0,
                token=token_bad,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                secret_key=TEST_SECRET_KEY,
            )
        assert "Protocol SHA-256 mismatch" in str(exc.value)

    def test_algorithm_scope_mismatch_rejected(self) -> None:
        """Token restricted to 'greedy' raises L3AlgorithmDeniedError if 'cp_sat' is requested (R-04)."""
        token_greedy = create_test_l3_token(
            manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
            algorithm="greedy",
            secret_key=TEST_SECRET_KEY,
        )
        # Authorizing for 'greedy' succeeds
        assert authorize(
            "fixture_01",
            10.0,
            token=token_greedy,
            manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
            algorithm="greedy",
            secret_key=TEST_SECRET_KEY,
        ) is True

        # Authorizing for 'cp_sat' fails
        with pytest.raises(L3AlgorithmDeniedError) as exc:
            authorize(
                "fixture_02",
                10.0,
                token=token_greedy,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                algorithm="cp_sat",
                secret_key=TEST_SECRET_KEY,
            )
        assert "Algorithm scope mismatch" in str(exc.value)

    def test_execution_id_scope_mismatch_rejected(self) -> None:
        """Token bound to execution_id='case_01' fails when requested for 'case_02' (R-04)."""
        token_case1 = create_test_l3_token(
            manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
            execution_id="case_01",
            secret_key=TEST_SECRET_KEY,
        )
        # Matching execution_id succeeds
        assert authorize(
            "fixture_01",
            10.0,
            token=token_case1,
            manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
            case_id="case_01",
            secret_key=TEST_SECRET_KEY,
        ) is True

        # Non-matching execution_id fails
        with pytest.raises(L3ExecutionScopeError) as exc:
            authorize(
                "fixture_02",
                10.0,
                token=token_case1,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                case_id="case_02",
                secret_key=TEST_SECRET_KEY,
            )
        assert "Execution ID mismatch" in str(exc.value)


# ==============================================================================
# 4. Replay Prevention Tests (R-04)
# ==============================================================================


class TestReplayPrevention:
    """Verify that tokens cannot be reused once consumed."""

    def test_token_replay_rejected(self, valid_l3_token: L3AuthorizationToken) -> None:
        """Presenting the same token signature for the same execution is blocked fail-closed."""
        # First use succeeds
        assert authorize(
            "fixture_01",
            10.0,
            token=valid_l3_token,
            manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
            case_id="case_repeat_test",
            secret_key=TEST_SECRET_KEY,
        ) is True

        # Second use with same token and case_id is detected as replay
        with pytest.raises(L3ReplayDetectedError) as exc:
            authorize(
                "fixture_01",
                10.0,
                token=valid_l3_token,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                case_id="case_repeat_test",
                secret_key=TEST_SECRET_KEY,
            )
        assert "Replay attack detected" in str(exc.value)


# ==============================================================================
# 5. Fixture Inventory Scope Tests (32 Fixtures)
# ==============================================================================


class TestFixtureInventoryScope:
    """Verify that all 32 Task 31B fixtures are authorized and others denied."""

    def test_all_32_task31b_fixtures_authorized(
        self, valid_l3_token: L3AuthorizationToken
    ) -> None:
        """Every fixture from fixture_01 through fixture_32 is permitted under L3."""
        assert len(AUTHORIZED_FIXTURES) == 32
        for i in range(1, 33):
            fix_id = f"fixture_{i:02d}"
            assert fix_id in AUTHORIZED_FIXTURES
            assert (
                authorize(
                    fix_id,
                    1.0,
                    token=valid_l3_token,
                    manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                    case_id=f"case_fixture_{i:02d}",
                    secret_key=TEST_SECRET_KEY,
                )
                is True
            )

    @pytest.mark.parametrize(
        "invalid_fixture",
        [
            "fixture_00",
            "fixture_33",
            "fixture_99",
            "fixture_invalid",
            "",
            "   ",
        ],
    )
    def test_out_of_scope_fixture_denied(
        self, invalid_fixture: str, valid_l3_token: L3AuthorizationToken
    ) -> None:
        """Fixtures outside 1..32 raise L3FixtureDeniedError."""
        with pytest.raises(L3FixtureDeniedError):
            authorize(
                invalid_fixture,
                5.0,
                token=valid_l3_token,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                secret_key=TEST_SECRET_KEY,
            )

    def test_non_string_fixture_denied(
        self, valid_l3_token: L3AuthorizationToken
    ) -> None:
        """Non-string fixture ID raises L3FixtureDeniedError."""
        with pytest.raises(L3FixtureDeniedError):
            authorize(
                123,  # type: ignore[arg-type]
                5.0,
                token=valid_l3_token,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                secret_key=TEST_SECRET_KEY,
            )

    def test_none_fixture_denied(
        self, valid_l3_token: L3AuthorizationToken
    ) -> None:
        """None fixture ID raises L3FixtureDeniedError."""
        with pytest.raises(L3FixtureDeniedError):
            authorize(
                None,
                5.0,
                token=valid_l3_token,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                secret_key=TEST_SECRET_KEY,
            )


# ==============================================================================
# 6. Timeout Boundary Tests (<= 30.0s)
# ==============================================================================


class TestTimeoutBoundaries:
    """Verify that timeout is strictly positive and <= 30.0s."""

    @pytest.mark.parametrize("valid_timeout", [0.001, 1.0, 5.0, 15.0, 29.9, 30.0])
    def test_valid_timeouts_permitted(
        self, valid_timeout: float, valid_l3_token: L3AuthorizationToken
    ) -> None:
        """Timeouts within (0, 30.0] are permitted."""
        assert (
            authorize(
                "fixture_01",
                valid_timeout,
                token=valid_l3_token,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                case_id=f"case_timeout_{valid_timeout}",
                secret_key=TEST_SECRET_KEY,
            )
            is True
        )

    @pytest.mark.parametrize("exceeded_timeout", [30.0001, 30.1, 32.0, 60.0, 300.0])
    def test_exceeded_timeout_denied(
        self, exceeded_timeout: float, valid_l3_token: L3AuthorizationToken
    ) -> None:
        """Timeouts > 30.0s raise L3TimeoutExceededError."""
        with pytest.raises(L3TimeoutExceededError) as exc:
            authorize(
                "fixture_01",
                exceeded_timeout,
                token=valid_l3_token,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                secret_key=TEST_SECRET_KEY,
            )
        assert "exceeds Level 3 ceiling of 30.0s" in str(exc.value)

    @pytest.mark.parametrize("invalid_timeout", [0.0, -0.1, -10.0, math.nan, math.inf, -math.inf])
    def test_non_positive_or_special_timeout_denied(
        self, invalid_timeout: float, valid_l3_token: L3AuthorizationToken
    ) -> None:
        """Non-positive, NaN, or Inf timeouts raise L3TimeoutExceededError."""
        with pytest.raises(L3TimeoutExceededError):
            authorize(
                "fixture_01",
                invalid_timeout,
                token=valid_l3_token,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                secret_key=TEST_SECRET_KEY,
            )

    def test_none_timeout_denied(self, valid_l3_token: L3AuthorizationToken) -> None:
        """None timeout raises L3TimeoutExceededError."""
        with pytest.raises(L3TimeoutExceededError):
            authorize(
                "fixture_01",
                None,
                token=valid_l3_token,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                secret_key=TEST_SECRET_KEY,
            )

    def test_boolean_timeout_denied(self, valid_l3_token: L3AuthorizationToken) -> None:
        """Boolean timeout raises L3TimeoutExceededError."""
        with pytest.raises(L3TimeoutExceededError):
            authorize(
                "fixture_01",
                True,
                token=valid_l3_token,
                manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
                secret_key=TEST_SECRET_KEY,
            )


# ==============================================================================
# 7. Guard Instance & Descriptor Tests
# ==============================================================================


class TestGuardInstanceAndDescriptor:
    """Verify L3AuthorizationGuard instance and callable behavior."""

    def test_guard_instance_with_default_token(
        self, valid_l3_token: L3AuthorizationToken
    ) -> None:
        """L3AuthorizationGuard can be instantiated with a default token and secret key."""
        guard = L3AuthorizationGuard(token=valid_l3_token, secret_key=TEST_SECRET_KEY)
        assert guard(
            "fixture_10",
            25.0,
            manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
            case_id="case_guard_inst_1",
        ) is True
        assert guard.authorize(
            "fixture_10",
            25.0,
            manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
            case_id="case_guard_inst_2",
        ) is True

    def test_guard_fixture_helpers(self) -> None:
        """Verify get_authorized_fixtures and is_fixture_authorized."""
        assert L3AuthorizationGuard.is_fixture_authorized("fixture_01") is True
        assert L3AuthorizationGuard.is_fixture_authorized("fixture_32") is True
        assert L3AuthorizationGuard.is_fixture_authorized("fixture_33") is False
        assert len(L3AuthorizationGuard.get_authorized_fixtures()) == 32


# ==============================================================================
# 8. Runtime Git HEAD Resolution Tests (R-03)
# ==============================================================================


class TestRuntimeGitHeadResolution:
    """Verify independent Git HEAD determination from environment."""

    def test_get_runtime_git_head_returns_valid_sha(self) -> None:
        """Runtime Git HEAD resolution returns a 40-character hexadecimal SHA."""
        head = get_runtime_git_head()
        assert isinstance(head, str)
        assert len(head) == 40
        assert all(c in "0123456789abcdefABCDEF" for c in head)
