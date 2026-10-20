"""Unit tests for TrustedCleanupProof Cryptographic Foundation (TASK-07C.2-C5.1).

Validates:
1. RFC 8785 canonical serialization determinism, constraints, and Unicode lone surrogate rejection.
2. Ed25519 signing, public-key identity consistency (F-05), and public-only verification registry.
3. Every signed field mutation invalidates the signature (tested via inspect_proof_signature_for_testing).
4. Strict key validity timestamp enforcement and trusted internal clock vs test clock (F-01).
5. Chronological timestamp consistency: admitted <= verified <= created (F-03).
6. Mandatory replay tracking and rejection of replay bypasses (F-02).
7. Complete SQLite versioned schema contract enforcement (F-04).
8. Exhaustive relational row consistency verification during reconstruction (F-06).
"""

from __future__ import annotations

import concurrent.futures
import copy
import dataclasses
from datetime import datetime, timedelta, timezone
import json
import secrets
import sqlite3
import threading
import pytest

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

from experiments.m3.trusted_cleanup_proof import (
    CANONICAL_AUTHORITY_TYPES,
    LEGACY_C1_CLEANUP_PROOFS_COLUMNS,
    MIGRATED_C5_2_CLEANUP_PROOFS_COLUMNS,
    SCHEMA_VERSION_V1,
    SYNTHETIC_MOCK_PROOF_CLASSIFICATION,
    AuthorityInfo,
    CanonicalSerializationError,
    CgroupIdentityData,
    IncompatibleSchemaError,
    InMemoryNonceTracker,
    PhysicalCleanupObservations,
    ProofBindingMismatchError,
    ProofExpiredKeyError,
    ProofKeyError,
    ProofObservationError,
    ProofPayload,
    ProofReplayError,
    ProofRevokedKeyError,
    ProofSchemaError,
    ProofSignatureError,
    ProofTrustClassificationError,
    ProofUnadmittedCrashError,
    ProofValidationError,
    SyntheticKeyPair,
    SyntheticPublicKey,
    SyntheticKeyStore,
    TrustedCleanupProofV1,
    WorkerIdentity,
    canonicalize_jcs,
    create_synthetic_trusted_cleanup_proof,
    inspect_proof_signature_for_testing,
    parse_canonical_iso_timestamp,
    sign_proof_payload,
    validate_trusted_cleanup_proof,
    validate_trusted_cleanup_proof_for_testing,
    verify_sqlite_schema_compatibility,
)


class TestCanonicalJsonSerializer:
    """Tests for RFC 8785 (JCS) JSON canonicalization and Unicode handling."""

    def test_key_sorting_order(self) -> None:
        """Keys must be sorted lexicographically by UTF-16 code units."""
        data = {"z": 1, "a": 2, "m": 3, "b": 4}
        canonical = canonicalize_jcs(data).decode("utf-8")
        assert canonical == '{"a":2,"b":4,"m":3,"z":1}'

    def test_nested_key_sorting(self) -> None:
        """Nested objects must be recursively sorted."""
        data = {
            "outer_b": {"nested_z": 10, "nested_a": 20},
            "outer_a": [1, 2, {"k2": "v2", "k1": "v1"}],
        }
        canonical = canonicalize_jcs(data).decode("utf-8")
        assert canonical == '{"outer_a":[1,2,{"k1":"v1","k2":"v2"}],"outer_b":{"nested_a":20,"nested_z":10}}'

    def test_zero_whitespace(self) -> None:
        """Canonicalization must emit zero whitespace."""
        data = {"key": "value", "list": [1, 2, 3], "bool": True, "null": None}
        raw_bytes = canonicalize_jcs(data)
        assert b" " not in raw_bytes
        assert b"\n" not in raw_bytes
        assert b"\t" not in raw_bytes

    def test_float_prohibition(self) -> None:
        """Floats are strictly prohibited in canonical proof payloads to eliminate platform divergence."""
        data = {"metric": 3.14159}
        with pytest.raises(CanonicalSerializationError, match="Floating point values are prohibited"):
            canonicalize_jcs(data)

    def test_unsupported_type_rejection(self) -> None:
        """Unsupported object types fail closed with CanonicalSerializationError."""
        data = {"bad_obj": object()}
        with pytest.raises(CanonicalSerializationError, match="Unsupported data type"):
            canonicalize_jcs(data)

    def test_lone_surrogate_string_rejected(self) -> None:
        """Strings with lone surrogates must raise CanonicalSerializationError (Finding 5)."""
        data = {"invalid_unicode": "\ud800"}
        with pytest.raises(CanonicalSerializationError, match="lone surrogate or unencodable Unicode"):
            canonicalize_jcs(data)

    def test_lone_surrogate_dict_key_rejected(self) -> None:
        """Dictionary keys with lone surrogates must raise CanonicalSerializationError (Finding 5)."""
        data = {"\ud800": "val"}
        with pytest.raises(CanonicalSerializationError, match="Dictionary key Unicode encoding error"):
            canonicalize_jcs(data)

    def test_utf16_supplementary_character_sorting(self) -> None:
        """RFC 8785 mandates UTF-16 code unit sorting: surrogate pairs (U+10000) sort before U+FFFF."""
        data = {"\uffff": 1, "\U00010000": 2}
        canonical = canonicalize_jcs(data).decode("utf-8")
        assert canonical == '{"\U00010000":2,"\uffff":1}'


class TestSyntheticKeyManagement:
    """Tests for synthetic key generation, public/private separation, and identity verification (F-05)."""

    def test_synthetic_key_generation(self) -> None:
        """Synthetic keys must be marked test-only and generate valid Ed25519 pairs."""
        kp = SyntheticKeyPair.generate("test-key-01")
        assert kp.key_id == "test-key-01"
        assert kp.is_test_only is True
        assert kp.status == "ACTIVE"
        assert len(kp.public_key_hex) == 64

    def test_public_key_separation(self) -> None:
        """Public key representation must not expose private key (Finding 6)."""
        kp = SyntheticKeyPair.generate("key-pub-sep-01")
        pub = kp.to_public_key()
        assert isinstance(pub, SyntheticPublicKey)
        assert not hasattr(pub, "private_key")
        assert pub.key_id == kp.key_id
        assert pub.public_key_hex == kp.public_key_hex

    def test_public_key_hex_mismatch_rejected(self) -> None:
        """Mismatched public_key_hex vs public_key object fails closed (F-05)."""
        kp = SyntheticKeyPair.generate("key-mismatch-01")
        forged_hex = "00" * 32
        with pytest.raises(ProofKeyError, match="Public key hex divergence"):
            SyntheticPublicKey(
                key_id="key-mismatch-01",
                public_key=kp.public_key,
                public_key_hex=forged_hex,
            )

    def test_key_pair_hex_mismatch_rejected(self) -> None:
        """Mismatched public_key_hex in SyntheticKeyPair fails closed (F-05)."""
        sk = ed25519.Ed25519PrivateKey.generate()
        pk = sk.public_key()
        forged_hex = "ff" * 32
        with pytest.raises(ProofKeyError, match="Public key hex divergence in key pair"):
            SyntheticKeyPair(
                key_id="kp-mismatch",
                private_key=sk,
                public_key=pk,
                public_key_hex=forged_hex,
            )

    def test_key_store_stores_only_public_keys(self) -> None:
        """Key store stores and returns strictly public keys (Finding 6)."""
        ks = SyntheticKeyStore()
        kp = SyntheticKeyPair.generate("key-store-01")
        ks.register_key(kp)

        retrieved = ks.get_key("key-store-01")
        assert isinstance(retrieved, SyntheticPublicKey)
        assert not hasattr(retrieved, "private_key")
        assert retrieved.public_key_hex == kp.public_key_hex

    def test_unknown_key_rejection(self) -> None:
        """Key store lookup for unregistered keys raises ProofKeyError."""
        ks = SyntheticKeyStore()
        with pytest.raises(ProofKeyError, match="Unknown or untrusted public_key_id"):
            ks.get_key("non-existent-key")

    def test_key_revocation(self) -> None:
        """Revoking a key updates its status and records revocation in the store."""
        ks = SyntheticKeyStore()
        kp = SyntheticKeyPair.generate("revocable-key")
        ks.register_key(kp)
        assert ks.is_revoked("revocable-key") is False

        ks.revoke_key("revocable-key")
        assert ks.is_revoked("revocable-key") is True
        assert ks.get_key("revocable-key").status == "REVOKED"

    def test_inconsistent_validity_interval_rejected(self) -> None:
        """Keys with not_before_utc > not_after_utc must fail initialization (Finding 2)."""
        with pytest.raises(ProofKeyError, match="Inconsistent key validity interval"):
            SyntheticKeyPair.generate(
                "invalid-interval-key",
                not_before_utc="2026-10-21T00:00:00Z",
                not_after_utc="2026-10-19T00:00:00Z",
            )

    def test_invalid_key_timestamp_format_rejected(self) -> None:
        """Timestamps without explicit UTC timezone must fail initialization."""
        with pytest.raises(ProofValidationError, match="must explicitly specify UTC timezone"):
            SyntheticKeyPair.generate(
                "bad-ts-key",
                not_before_utc="2026-10-20 12:00:00",
            )

    def test_unauthorized_authority_type_rejected(self) -> None:
        """Key cannot sign for an authority type not in its allowed_authority_types."""
        kp = SyntheticKeyPair.generate(
            "restricted-key",
            allowed_authority_types=frozenset({"ISOLATED_SERVICE_UID"}),
        )
        ks = SyntheticKeyStore()
        ks.register_key(kp)

        with pytest.raises(ProofKeyError, match="not authorized for authority_type"):
            create_synthetic_trusted_cleanup_proof(
                authority_type="HUMAN_AUDITED_MANUAL",
                key_pair=kp,
                key_store=ks,
            )


class TestTimestampConsistency:
    """Tests for chronological event order validation: admitted <= verified <= created (F-03)."""

    def test_chronological_ordering_success(self) -> None:
        """Valid ordering passes initialization."""
        proof, kp, ks = create_synthetic_trusted_cleanup_proof(
            admitted_at_utc="2026-10-20T10:00:00Z",
            verified_at_utc="2026-10-20T10:05:00Z",
            created_at_utc="2026-10-20T10:05:05Z",
        )
        assert proof.payload.admitted_at_utc == "2026-10-20T10:00:00Z"
        assert proof.payload.verified_at_utc == "2026-10-20T10:05:00Z"
        assert proof.payload.created_at_utc == "2026-10-20T10:05:05Z"

    def test_admitted_after_verified_rejected(self) -> None:
        """admitted_at_utc after verified_at_utc is an impossible sequence (F-03)."""
        with pytest.raises(ProofValidationError, match="admitted_at_utc .* is after verified_at_utc"):
            create_synthetic_trusted_cleanup_proof(
                admitted_at_utc="2026-10-20T10:10:00Z",
                verified_at_utc="2026-10-20T10:05:00Z",
                created_at_utc="2026-10-20T10:15:00Z",
            )

    def test_verified_after_created_rejected(self) -> None:
        """verified_at_utc after created_at_utc is an impossible sequence (F-03)."""
        with pytest.raises(ProofValidationError, match="verified_at_utc .* is after created_at_utc"):
            create_synthetic_trusted_cleanup_proof(
                admitted_at_utc="2026-10-20T10:00:00Z",
                verified_at_utc="2026-10-20T10:20:00Z",
                created_at_utc="2026-10-20T10:15:00Z",
            )


class TestTrustedCleanupProofValidation:
    """Tests for trusted verification clock (F-01) and mandatory replay tracking (F-02)."""

    def test_valid_proof_verification_with_trusted_clock(self) -> None:
        """Normal validation succeeds using trusted internal UTC clock without caller clock (F-01)."""
        proof, kp, ks = create_synthetic_trusted_cleanup_proof()
        tracker = InMemoryNonceTracker()
        assert validate_trusted_cleanup_proof(
            proof,
            key_store=ks,
            nonce_tracker=tracker,
            expected_manifest_id=proof.payload.manifest_id,
            expected_case_id=proof.payload.case_id,
            expected_execution_id=proof.payload.execution_id,
            expected_authorization_id=proof.payload.authorization_id,
        ) is True
        assert tracker.is_consumed(proof.payload.proof_nonce) is True

    def test_rejection_when_nonce_tracker_omitted(self) -> None:
        """Omitting nonce_tracker fails closed (F-02: no replay bypass)."""
        proof, kp, ks = create_synthetic_trusted_cleanup_proof()
        with pytest.raises(ProofReplayError, match="Replay tracking is mandatory"):
            validate_trusted_cleanup_proof(proof, key_store=ks, nonce_tracker=None)  # type: ignore

    def test_nonce_replay_rejection(self) -> None:
        """Attempting to validate a proof with an already consumed nonce fails with ProofReplayError."""
        proof, kp, ks = create_synthetic_trusted_cleanup_proof()
        tracker = InMemoryNonceTracker()

        assert validate_trusted_cleanup_proof(proof, key_store=ks, nonce_tracker=tracker) is True

        with pytest.raises(ProofReplayError, match="Proof nonce replay detected"):
            validate_trusted_cleanup_proof(proof, key_store=ks, nonce_tracker=tracker)

    def test_revoked_key_rejection(self) -> None:
        """Proofs signed by a revoked key are rejected with ProofRevokedKeyError."""
        proof, kp, ks = create_synthetic_trusted_cleanup_proof()
        ks.revoke_key(kp.key_id)
        tracker = InMemoryNonceTracker()

        with pytest.raises(ProofRevokedKeyError, match="is revoked"):
            validate_trusted_cleanup_proof(proof, key_store=ks, nonce_tracker=tracker)

    def test_expired_key_status_rejection(self) -> None:
        """Proofs signed by a key with status=EXPIRED are rejected with ProofExpiredKeyError."""
        kp = SyntheticKeyPair.generate("expired-key", status="EXPIRED")
        ks = SyntheticKeyStore()
        ks.register_key(kp)
        proof, _, _ = create_synthetic_trusted_cleanup_proof(key_pair=kp, key_store=ks)
        tracker = InMemoryNonceTracker()

        with pytest.raises(ProofExpiredKeyError, match="is expired"):
            validate_trusted_cleanup_proof(proof, key_store=ks, nonce_tracker=tracker)

    def test_key_not_yet_active_rejected_via_test_clock(self) -> None:
        """Key used before not_before_utc fails closed in test interface (F-01)."""
        kp = SyntheticKeyPair.generate(
            "future-active-key",
            not_before_utc="2026-10-20T13:00:00Z",
        )
        ks = SyntheticKeyStore()
        ks.register_key(kp)
        proof, _, _ = create_synthetic_trusted_cleanup_proof(
            key_pair=kp,
            key_store=ks,
            admitted_at_utc="2026-10-20T11:50:00Z",
            verified_at_utc="2026-10-20T12:00:00Z",
            created_at_utc="2026-10-20T12:00:01Z",
        )
        tracker = InMemoryNonceTracker()

        with pytest.raises(ProofExpiredKeyError, match="was used before activation"):
            validate_trusted_cleanup_proof_for_testing(
                proof,
                key_store=ks,
                nonce_tracker=tracker,
                injected_verification_clock_utc="2026-10-20T12:00:05Z",
            )

    def test_key_expired_by_timestamp_rejected_via_test_clock(self) -> None:
        """Key used after not_after_utc fails closed in test interface (F-01)."""
        kp = SyntheticKeyPair.generate(
            "past-expiry-key",
            not_after_utc="2026-10-20T11:00:00Z",
        )
        ks = SyntheticKeyStore()
        ks.register_key(kp)
        proof, _, _ = create_synthetic_trusted_cleanup_proof(
            key_pair=kp,
            key_store=ks,
            admitted_at_utc="2026-10-20T11:50:00Z",
            verified_at_utc="2026-10-20T12:00:00Z",
            created_at_utc="2026-10-20T12:00:01Z",
        )
        tracker = InMemoryNonceTracker()

        with pytest.raises(ProofExpiredKeyError, match="was used after expiration"):
            validate_trusted_cleanup_proof_for_testing(
                proof,
                key_store=ks,
                nonce_tracker=tracker,
                injected_verification_clock_utc="2026-10-20T12:00:05Z",
            )

    def test_verification_time_key_expiry_enforced(self) -> None:
        """Key expired at verification time is rejected even if attestation was valid (F-01)."""
        kp = SyntheticKeyPair.generate(
            "expiring-key",
            not_after_utc="2026-10-20T12:30:00Z",
        )
        ks = SyntheticKeyStore()
        ks.register_key(kp)
        proof, _, _ = create_synthetic_trusted_cleanup_proof(
            key_pair=kp,
            key_store=ks,
            admitted_at_utc="2026-10-20T11:50:00Z",
            verified_at_utc="2026-10-20T12:00:00Z",
            created_at_utc="2026-10-20T12:00:01Z",
        )
        tracker = InMemoryNonceTracker()

        with pytest.raises(ProofExpiredKeyError, match="is expired at verification time"):
            validate_trusted_cleanup_proof_for_testing(
                proof,
                key_store=ks,
                nonce_tracker=tracker,
                injected_verification_clock_utc="2026-10-20T12:35:00Z",
            )

    def test_future_attestation_rejected(self) -> None:
        """Attestation timestamp in the future relative to verification clock fails closed."""
        proof, kp, ks = create_synthetic_trusted_cleanup_proof(
            admitted_at_utc="2026-10-20T12:50:00Z",
            verified_at_utc="2026-10-20T13:00:00Z",
            created_at_utc="2026-10-20T13:00:01Z",
        )
        tracker = InMemoryNonceTracker()
        with pytest.raises(ProofValidationError, match="is in the future relative to verification time"):
            validate_trusted_cleanup_proof_for_testing(
                proof,
                key_store=ks,
                nonce_tracker=tracker,
                injected_verification_clock_utc="2026-10-20T12:00:00Z",
            )

    def test_foreign_key_signature_rejection(self) -> None:
        """A signature generated by a different key than declared fails verification."""
        legit_kp = SyntheticKeyPair.generate("legit-key")
        attacker_kp = SyntheticKeyPair.generate("attacker-key")
        ks = SyntheticKeyStore()
        ks.register_key(legit_kp)

        proof, _, _ = create_synthetic_trusted_cleanup_proof(key_pair=legit_kp, key_store=ks)
        forged_sig = attacker_kp.sign(proof.payload.to_canonical_bytes())
        tampered_proof = TrustedCleanupProofV1(
            payload=proof.payload,
            proof_signature=forged_sig,
        )
        tracker = InMemoryNonceTracker()

        with pytest.raises(ProofSignatureError, match="Ed25519 cryptographic signature verification failed"):
            validate_trusted_cleanup_proof(tampered_proof, key_store=ks, nonce_tracker=tracker)

    def test_unadmitted_execution_rejected(self) -> None:
        """Admitted_at_utc missing raises ProofUnadmittedCrashError per NORM-04/NORM-05."""
        proof, kp, ks = create_synthetic_trusted_cleanup_proof()
        # Force admitted_at_utc to None
        mutated = dataclasses.replace(proof.payload, admitted_at_utc=None)
        tampered = sign_proof_payload(mutated, kp)
        tracker = InMemoryNonceTracker()
        with pytest.raises(ProofUnadmittedCrashError, match="Unadmitted crash detected"):
            validate_trusted_cleanup_proof(
                tampered,
                key_store=ks,
                nonce_tracker=tracker,
                require_cgroup_admission=True,
            )

    def test_trust_classification_mismatch_rejected(self) -> None:
        """Mismatched trust classification fails closed (Finding 4)."""
        proof, kp, ks = create_synthetic_trusted_cleanup_proof()
        tracker = InMemoryNonceTracker()
        with pytest.raises(ProofTrustClassificationError, match="Trust classification mismatch"):
            validate_trusted_cleanup_proof(
                proof,
                key_store=ks,
                nonce_tracker=tracker,
                expected_trust_classification="PRODUCTION_TRUSTED_PROOF",
            )


class TestSignedFieldTampering:
    """Verifies that mutating ANY signed field invalidates signature via inspect_proof_signature_for_testing (F-02)."""

    @pytest.fixture
    def base_proof_and_store(self) -> tuple[TrustedCleanupProofV1, SyntheticKeyPair, SyntheticKeyStore]:
        return create_synthetic_trusted_cleanup_proof()

    def _assert_tampered_fails(
        self,
        proof: TrustedCleanupProofV1,
        ks: SyntheticKeyStore,
        mutated_payload: ProofPayload,
    ) -> None:
        tampered_proof = TrustedCleanupProofV1(
            payload=mutated_payload,
            proof_signature=proof.proof_signature,
        )
        with pytest.raises(ProofSignatureError, match="Ed25519 cryptographic signature verification failed"):
            inspect_proof_signature_for_testing(tampered_proof, key_store=ks)

    def test_mutate_manifest_id(self, base_proof_and_store) -> None:
        proof, kp, ks = base_proof_and_store
        mutated = dataclasses.replace(proof.payload, manifest_id="M3-CAMPAIGN-MUTATED")
        self._assert_tampered_fails(proof, ks, mutated)

    def test_mutate_case_id(self, base_proof_and_store) -> None:
        proof, kp, ks = base_proof_and_store
        mutated = dataclasses.replace(proof.payload, case_id="CASE-TAMPERED-999")
        self._assert_tampered_fails(proof, ks, mutated)

    def test_mutate_execution_id(self, base_proof_and_store) -> None:
        proof, kp, ks = base_proof_and_store
        mutated = dataclasses.replace(proof.payload, execution_id="EXEC-FORGED-002")
        self._assert_tampered_fails(proof, ks, mutated)

    def test_mutate_authorization_id(self, base_proof_and_store) -> None:
        proof, kp, ks = base_proof_and_store
        mutated = dataclasses.replace(proof.payload, authorization_id="AUTH-FORGED-999")
        self._assert_tampered_fails(proof, ks, mutated)

    def test_mutate_worker_pid(self, base_proof_and_store) -> None:
        proof, kp, ks = base_proof_and_store
        mutated_worker = dataclasses.replace(proof.payload.worker_identity, primary_pid=99999)
        mutated = dataclasses.replace(proof.payload, worker_identity=mutated_worker)
        self._assert_tampered_fails(proof, ks, mutated)

    def test_mutate_worker_starttime(self, base_proof_and_store) -> None:
        proof, kp, ks = base_proof_and_store
        mutated_worker = dataclasses.replace(proof.payload.worker_identity, primary_starttime=123456789)
        mutated = dataclasses.replace(proof.payload, worker_identity=mutated_worker)
        self._assert_tampered_fails(proof, ks, mutated)

    def test_mutate_cgroup_object_id(self, base_proof_and_store) -> None:
        proof, kp, ks = base_proof_and_store
        mutated_cgroup = dataclasses.replace(proof.payload.cgroup_identity, cgroup_object_id=111111)
        mutated = dataclasses.replace(proof.payload, cgroup_identity=mutated_cgroup)
        self._assert_tampered_fails(proof, ks, mutated)

    def test_mutate_cgroup_boot_id(self, base_proof_and_store) -> None:
        proof, kp, ks = base_proof_and_store
        mutated_cgroup = dataclasses.replace(proof.payload.cgroup_identity, boot_id="boot-id-mutated-0000")
        mutated = dataclasses.replace(proof.payload, cgroup_identity=mutated_cgroup)
        self._assert_tampered_fails(proof, ks, mutated)

    def test_mutate_cgroup_path(self, base_proof_and_store) -> None:
        proof, kp, ks = base_proof_and_store
        mutated_cgroup = dataclasses.replace(proof.payload.cgroup_identity, cgroup_path="/sys/fs/cgroup/qit/case_fake")
        mutated = dataclasses.replace(proof.payload, cgroup_identity=mutated_cgroup)
        self._assert_tampered_fails(proof, ks, mutated)

    def test_mutate_nonce(self, base_proof_and_store) -> None:
        proof, kp, ks = base_proof_and_store
        mutated = dataclasses.replace(proof.payload, proof_nonce="0000000000000000000000000000000000000000000000000000000000000000")
        self._assert_tampered_fails(proof, ks, mutated)

    def test_mutate_admitted_at_utc(self, base_proof_and_store) -> None:
        proof, kp, ks = base_proof_and_store
        # Pick timestamp strictly <= verified_at_utc to satisfy post_init order check
        v_dt = parse_canonical_iso_timestamp(proof.payload.verified_at_utc, "verified_at_utc")
        earlier_iso = (v_dt - timedelta(seconds=20)).isoformat()
        mutated = dataclasses.replace(proof.payload, admitted_at_utc=earlier_iso)
        self._assert_tampered_fails(proof, ks, mutated)

    def test_mutate_observations_populated(self, base_proof_and_store) -> None:
        proof, kp, ks = base_proof_and_store
        mutated_obs = dataclasses.replace(proof.payload.cleanup_observations, cgroup_events_populated=1)
        mutated = dataclasses.replace(proof.payload, cleanup_observations=mutated_obs)
        self._assert_tampered_fails(proof, ks, mutated)


class TestBindingMismatchRejection:
    """Verifies that mismatch with caller expected context fails closed."""

    def test_expected_manifest_mismatch(self) -> None:
        proof, kp, ks = create_synthetic_trusted_cleanup_proof(manifest_id="M3-001")
        tracker = InMemoryNonceTracker()
        with pytest.raises(ProofBindingMismatchError, match="Binding mismatch on manifest_id"):
            validate_trusted_cleanup_proof(proof, key_store=ks, nonce_tracker=tracker, expected_manifest_id="M3-002")

    def test_expected_case_mismatch(self) -> None:
        proof, kp, ks = create_synthetic_trusted_cleanup_proof(case_id="CASE-01")
        tracker = InMemoryNonceTracker()
        with pytest.raises(ProofBindingMismatchError, match="Binding mismatch on case_id"):
            validate_trusted_cleanup_proof(proof, key_store=ks, nonce_tracker=tracker, expected_case_id="CASE-02")

    def test_expected_execution_mismatch(self) -> None:
        proof, kp, ks = create_synthetic_trusted_cleanup_proof(execution_id="EXEC-01")
        tracker = InMemoryNonceTracker()
        with pytest.raises(ProofBindingMismatchError, match="Binding mismatch on execution_id"):
            validate_trusted_cleanup_proof(proof, key_store=ks, nonce_tracker=tracker, expected_execution_id="EXEC-02")

    def test_expected_authorization_mismatch(self) -> None:
        proof, kp, ks = create_synthetic_trusted_cleanup_proof(authorization_id="AUTH-01")
        tracker = InMemoryNonceTracker()
        with pytest.raises(ProofBindingMismatchError, match="Binding mismatch on authorization_id"):
            validate_trusted_cleanup_proof(proof, key_store=ks, nonce_tracker=tracker, expected_authorization_id="AUTH-02")

    def test_expected_boot_id_mismatch(self) -> None:
        proof, kp, ks = create_synthetic_trusted_cleanup_proof(boot_id="boot-01")
        tracker = InMemoryNonceTracker()
        with pytest.raises(ProofBindingMismatchError, match="Binding mismatch on boot_id"):
            validate_trusted_cleanup_proof(proof, key_store=ks, nonce_tracker=tracker, expected_boot_id="boot-02")

    def test_expected_cgroup_object_id_mismatch(self) -> None:
        proof, kp, ks = create_synthetic_trusted_cleanup_proof(cgroup_object_id=12345)
        tracker = InMemoryNonceTracker()
        with pytest.raises(ProofBindingMismatchError, match="Binding mismatch on cgroup_object_id"):
            validate_trusted_cleanup_proof(proof, key_store=ks, nonce_tracker=tracker, expected_cgroup_object_id=67890)


class TestIncompleteCleanupRejection:
    """Verifies that non-affirmative physical cleanup observations fail closed."""

    def test_reject_populated_nonzero(self) -> None:
        proof, kp, ks = create_synthetic_trusted_cleanup_proof(cgroup_events_populated=1)
        tracker = InMemoryNonceTracker()
        with pytest.raises(ProofObservationError, match="cgroup.events populated is 1, expected 0"):
            validate_trusted_cleanup_proof(proof, key_store=ks, nonce_tracker=tracker)

    def test_reject_procs_nonzero(self) -> None:
        proof, kp, ks = create_synthetic_trusted_cleanup_proof(cgroup_procs_count=2)
        tracker = InMemoryNonceTracker()
        with pytest.raises(ProofObservationError, match="cgroup.procs count is 2, expected 0"):
            validate_trusted_cleanup_proof(proof, key_store=ks, nonce_tracker=tracker)

    def test_reject_directory_not_removed(self) -> None:
        proof, kp, ks = create_synthetic_trusted_cleanup_proof(directory_removed=False)
        tracker = InMemoryNonceTracker()
        with pytest.raises(ProofObservationError, match="directory_removed is False"):
            validate_trusted_cleanup_proof(proof, key_store=ks, nonce_tracker=tracker)

    def test_reject_post_removal_not_enoent(self) -> None:
        proof, kp, ks = create_synthetic_trusted_cleanup_proof(post_removal_enoent=False)
        tracker = InMemoryNonceTracker()
        with pytest.raises(ProofObservationError, match="post_removal_enoent is False"):
            validate_trusted_cleanup_proof(proof, key_store=ks, nonce_tracker=tracker)

    def test_reject_worker_not_reaped(self) -> None:
        proof, kp, ks = create_synthetic_trusted_cleanup_proof(reaped=False)
        tracker = InMemoryNonceTracker()
        with pytest.raises(ProofObservationError, match="worker was not reaped"):
            validate_trusted_cleanup_proof(proof, key_store=ks, nonce_tracker=tracker)


class TestRelationalLedgerCompatibilityAndSchemaContract:
    """Verifies complete versioned schema contract and row-level consistency (F-04, F-06)."""

    def test_to_relational_row_migrated_c5_2(self) -> None:
        """C5.2 relational row dictionary matches 14 columns including proof_payload."""
        proof, kp, ks = create_synthetic_trusted_cleanup_proof()
        row = proof.to_relational_row(schema_version="C5.2")

        assert set(row.keys()) == MIGRATED_C5_2_CLEANUP_PROOFS_COLUMNS
        assert len(row.keys()) == 14
        assert "proof_payload" in row
        assert row["authority_type"] in CANONICAL_AUTHORITY_TYPES
        assert len(row["proof_signature"]) == 128

    def test_to_relational_row_c1_rejected(self) -> None:
        """Requesting unmigrated C1 row fails closed with IncompatibleSchemaError."""
        proof, kp, ks = create_synthetic_trusted_cleanup_proof()
        with pytest.raises(IncompatibleSchemaError, match="Legacy C1 schema .* is incompatible"):
            proof.to_relational_row(schema_version="C1")

    def test_to_legacy_lossy_row(self) -> None:
        """Lossy legacy row explicitly outputs exactly 13 columns."""
        proof, kp, ks = create_synthetic_trusted_cleanup_proof()
        lossy = proof.to_legacy_lossy_row()
        assert set(lossy.keys()) == LEGACY_C1_CLEANUP_PROOFS_COLUMNS
        assert len(lossy.keys()) == 13
        assert "proof_payload" not in lossy

    def test_mock_sqlite_legacy_c1_insertion_rejected(self) -> None:
        """Direct insertion into unmigrated C1 SQLite table is rejected fail-closed."""
        conn = sqlite3.connect(":memory:")
        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE cleanup_proofs (
                proof_id TEXT PRIMARY KEY NOT NULL,
                manifest_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                cgroup_object_id INTEGER NOT NULL,
                boot_id TEXT NOT NULL,
                mount_id INTEGER NOT NULL,
                cgroup_path TEXT NOT NULL,
                primary_pid INTEGER NOT NULL,
                primary_starttime INTEGER NOT NULL,
                authority_type TEXT NOT NULL,
                verified_at_utc TEXT NOT NULL,
                proof_signature TEXT NOT NULL UNIQUE,
                created_at_utc TEXT NOT NULL
            );
            """
        )
        conn.commit()

        with pytest.raises(IncompatibleSchemaError, match="legacy C1 schema .* missing 'proof_payload'"):
            verify_sqlite_schema_compatibility(cursor)

    def test_mock_sqlite_complete_c5_2_contract_enforced(self) -> None:
        """Complete schema checks enforce columns, types, NOT NULL, PK, UNIQUE, and FK (F-04)."""
        conn = sqlite3.connect(":memory:")
        cursor = conn.cursor()

        # 1. Missing FOREIGN KEY to case_records
        cursor.execute(
            """
            CREATE TABLE cleanup_proofs (
                proof_id TEXT PRIMARY KEY NOT NULL,
                manifest_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                cgroup_object_id INTEGER NOT NULL,
                boot_id TEXT NOT NULL,
                mount_id INTEGER NOT NULL,
                cgroup_path TEXT NOT NULL,
                primary_pid INTEGER NOT NULL,
                primary_starttime INTEGER NOT NULL,
                authority_type TEXT NOT NULL,
                verified_at_utc TEXT NOT NULL,
                proof_signature TEXT NOT NULL UNIQUE,
                created_at_utc TEXT NOT NULL,
                proof_payload TEXT NOT NULL
            );
            """
        )
        with pytest.raises(IncompatibleSchemaError, match="missing required foreign key referencing 'case_records'"):
            verify_sqlite_schema_compatibility(cursor)

        cursor.execute("DROP TABLE cleanup_proofs;")

        # 2. Missing UNIQUE on proof_signature
        cursor.execute(
            """
            CREATE TABLE cleanup_proofs (
                proof_id TEXT PRIMARY KEY NOT NULL,
                manifest_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                cgroup_object_id INTEGER NOT NULL,
                boot_id TEXT NOT NULL,
                mount_id INTEGER NOT NULL,
                cgroup_path TEXT NOT NULL,
                primary_pid INTEGER NOT NULL,
                primary_starttime INTEGER NOT NULL,
                authority_type TEXT NOT NULL,
                verified_at_utc TEXT NOT NULL,
                proof_signature TEXT NOT NULL,
                created_at_utc TEXT NOT NULL,
                proof_payload TEXT NOT NULL,
                FOREIGN KEY (manifest_id, case_id) REFERENCES case_records (manifest_id, case_id) ON DELETE RESTRICT
            );
            """
        )
        with pytest.raises(IncompatibleSchemaError, match="missing UNIQUE constraint on 'proof_signature'"):
            verify_sqlite_schema_compatibility(cursor)

        cursor.execute("DROP TABLE cleanup_proofs;")

        # 3. Fully compliant C5.2 table
        cursor.execute(
            """
            CREATE TABLE cleanup_proofs (
                proof_id TEXT PRIMARY KEY NOT NULL,
                manifest_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                cgroup_object_id INTEGER NOT NULL,
                boot_id TEXT NOT NULL,
                mount_id INTEGER NOT NULL,
                cgroup_path TEXT NOT NULL,
                primary_pid INTEGER NOT NULL,
                primary_starttime INTEGER NOT NULL,
                authority_type TEXT NOT NULL,
                verified_at_utc TEXT NOT NULL,
                proof_signature TEXT NOT NULL UNIQUE,
                created_at_utc TEXT NOT NULL,
                proof_payload TEXT NOT NULL,
                FOREIGN KEY (manifest_id, case_id) REFERENCES case_records (manifest_id, case_id) ON DELETE RESTRICT
            );
            """
        )
        assert verify_sqlite_schema_compatibility(cursor) is True

    def test_mock_sqlite_migrated_c5_2_roundtrip_and_reverification(self) -> None:
        """Migrated C5.2 SQLite table accepts row and allows complete signature re-verification."""
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE cleanup_proofs (
                proof_id TEXT PRIMARY KEY NOT NULL,
                manifest_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                cgroup_object_id INTEGER NOT NULL,
                boot_id TEXT NOT NULL,
                mount_id INTEGER NOT NULL,
                cgroup_path TEXT NOT NULL,
                primary_pid INTEGER NOT NULL,
                primary_starttime INTEGER NOT NULL,
                authority_type TEXT NOT NULL,
                verified_at_utc TEXT NOT NULL,
                proof_signature TEXT NOT NULL UNIQUE,
                created_at_utc TEXT NOT NULL,
                proof_payload TEXT NOT NULL,
                FOREIGN KEY (manifest_id, case_id) REFERENCES case_records (manifest_id, case_id) ON DELETE RESTRICT
            );
            """
        )
        conn.commit()

        assert verify_sqlite_schema_compatibility(cursor) is True

        proof, kp, ks = create_synthetic_trusted_cleanup_proof()
        row = proof.to_relational_row(schema_version="C5.2")
        cols = ", ".join(row.keys())
        placeholders = ", ".join("?" for _ in row)
        cursor.execute(f"INSERT INTO cleanup_proofs ({cols}) VALUES ({placeholders})", tuple(row.values()))
        conn.commit()

        cursor.execute("SELECT * FROM cleanup_proofs WHERE proof_id = ?", (proof.payload.proof_id,))
        fetched = dict(cursor.fetchone())

        reconstructed = TrustedCleanupProofV1.from_relational_row(fetched)
        assert reconstructed.payload.proof_id == proof.payload.proof_id
        assert reconstructed.proof_signature == proof.proof_signature

        tracker = InMemoryNonceTracker()
        assert validate_trusted_cleanup_proof(reconstructed, key_store=ks, nonce_tracker=tracker) is True

    def test_relational_row_field_tampering_rejected(self) -> None:
        """Tampering with ANY relational column during reconstruction raises ProofBindingMismatchError (F-06)."""
        proof, _, _ = create_synthetic_trusted_cleanup_proof()
        base_row = proof.to_relational_row(schema_version="C5.2")

        tamper_cases = [
            ("case_id", "CASE-TAMPERED-001"),
            ("manifest_id", "MANIFEST-TAMPERED-001"),
            ("authority_type", "NAMESPACED_DAEMON"),
            ("cgroup_object_id", 9999999),
            ("boot_id", "forged-boot-id"),
            ("mount_id", 999),
            ("cgroup_path", "/sys/fs/cgroup/fake"),
            ("primary_pid", 11111),
            ("primary_starttime", 22222),
            ("verified_at_utc", "2026-10-20T00:00:00Z"),
            ("created_at_utc", "2026-10-20T00:00:00Z"),
            ("proof_signature", "00" * 64),
        ]

        for field_name, bad_val in tamper_cases:
            tampered_row = dict(base_row)
            tampered_row[field_name] = bad_val
            with pytest.raises(ProofBindingMismatchError, match=f"Relational row consistency violation for field {field_name!r}"):
                TrustedCleanupProofV1.from_relational_row(tampered_row)


class TestReplayConcurrencyAndEncoding:
    """Tests for concurrency safety, encoding validation, and malformed inputs."""

    def test_concurrent_mock_nonce_consumption(self) -> None:
        """Multiple concurrent threads attempting to consume the same nonce: exactly one succeeds."""
        tracker = InMemoryNonceTracker()
        nonce = secrets.token_hex(32)

        results: list[bool] = []
        errors: list[Exception] = []

        def worker() -> None:
            try:
                tracker.check_and_consume(nonce)
                results.append(True)
            except ProofReplayError as e:
                errors.append(e)

        threads = [threading.Thread(target=worker) for _ in range(12)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(results) == 1
        assert len(errors) == 11

    def test_invalid_nonce_length_and_encoding(self) -> None:
        """Invalid nonce lengths and non-hex characters must fail validation."""
        tracker = InMemoryNonceTracker()
        with pytest.raises(ProofSchemaError, match="must be a 64-character hex string"):
            tracker.check_and_consume("abc")

        with pytest.raises(ProofSchemaError, match="must be a 64-character hex string"):
            tracker.check_and_consume("z" * 64)

    def test_invalid_signature_length_and_encoding(self) -> None:
        """Invalid Ed25519 signature format must raise ProofSchemaError."""
        proof, _, _ = create_synthetic_trusted_cleanup_proof()
        with pytest.raises(ProofSchemaError, match="must be a 128-character hex string"):
            TrustedCleanupProofV1(payload=proof.payload, proof_signature="abc")

        with pytest.raises(ProofSchemaError, match="contains invalid non-hex characters"):
            TrustedCleanupProofV1(payload=proof.payload, proof_signature="z" * 128)
