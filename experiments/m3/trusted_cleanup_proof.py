"""TrustedCleanupProof Cryptographic Foundation (TASK-07C.2-C5.1).

Defines the versioned TrustedCleanupProof data model, RFC 8785 (JCS) canonical
serialization, Ed25519 signing/verification with synthetic test keys, public-only
verification registries, and rigorous fail-closed validation per canonical WP7 security
specifications:
- docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md
- docs/m3/QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md
- sources/decisions/DEC-0022-m3-wp7-budget-guard-architecture.md
- C4 Architecture Specification (Accepted by Independent Codex Audit)
- C5.1 Codex Independent Security Audit Remediation (Rework 1 & 2)

SECURITY NOTICE:
- All keys provided herein are SYNTHETIC TEST-ONLY keys.
- Production automated crash recovery remains strictly disabled (NORM-12).
- GAP-01 (signal causality) remains strictly OPEN.
- max_retries = 0 remains strictly immutable.
- In-memory nonce tracking is TEST_HARNESS_ONLY; durable replay resistance
  requires the C5.2 SQLite relational ledger under atomic BEGIN IMMEDIATE transactions.
- admitted_at_utc is an attestation inside telemetry; independent cgroup admission
  verification requires kernel cgroup lifecycle guard evidence (C2/C3).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
import secrets
import sqlite3
import threading
from typing import Any, Mapping, Sequence
import uuid

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

# Canonical schema version
SCHEMA_VERSION_V1: str = "qit-cleanup-proof-v1.0.0"

# Authoritative authority types per Addendum §9.1
CANONICAL_AUTHORITY_TYPES: frozenset[str] = frozenset(
    {"ISOLATED_SERVICE_UID", "NAMESPACED_DAEMON", "HUMAN_AUDITED_MANUAL"}
)

# Trust classification tag (Explicitly not trusted production proof)
SYNTHETIC_MOCK_PROOF_CLASSIFICATION: str = "SYNTHETIC_TEST_ONLY_MOCK_PROOF"

# C1 Legacy Schema (13 columns) - Addendum §9.1 baseline
LEGACY_C1_CLEANUP_PROOFS_COLUMNS: frozenset[str] = frozenset(
    {
        "proof_id",
        "manifest_id",
        "case_id",
        "cgroup_object_id",
        "boot_id",
        "mount_id",
        "cgroup_path",
        "primary_pid",
        "primary_starttime",
        "authority_type",
        "verified_at_utc",
        "proof_signature",
        "created_at_utc",
    }
)

# C5.2 Migrated Schema (14 columns) - Required for full cryptographic re-verification
MIGRATED_C5_2_CLEANUP_PROOFS_COLUMNS: frozenset[str] = frozenset(
    LEGACY_C1_CLEANUP_PROOFS_COLUMNS | {"proof_payload"}
)


# --- Exception Hierarchy ---


class TrustedCleanupProofError(Exception):
    """Base exception for all TrustedCleanupProof operations."""


class CanonicalSerializationError(TrustedCleanupProofError):
    """Raised when data cannot be canonicalized according to RFC 8785."""


class IncompatibleSchemaError(TrustedCleanupProofError):
    """Raised when SQLite schema is incompatible with C5.1 cryptographic proof persistence."""


class ProofValidationError(TrustedCleanupProofError):
    """Base exception for proof validation failures."""


class ProofSchemaError(ProofValidationError):
    """Raised when schema version, structure, or required fields are invalid."""


class ProofSignatureError(ProofValidationError):
    """Raised when cryptographic signature verification fails."""


class ProofReplayError(ProofValidationError):
    """Raised when a proof nonce or proof_id has already been consumed or replay tracking is absent."""


class ProofKeyError(ProofValidationError):
    """Raised when key is unknown, malformed, or untrusted."""


class ProofRevokedKeyError(ProofKeyError):
    """Raised when a signing key has been revoked."""


class ProofExpiredKeyError(ProofKeyError):
    """Raised when a signing key is expired or used before activation."""


class ProofBindingMismatchError(ProofValidationError):
    """Raised when execution_id, authorization_id, or case bindings diverge."""


class ProofObservationError(ProofValidationError):
    """Raised when physical cleanup observations are incomplete or fail to prove cleanup."""


class ProofTrustClassificationError(ProofValidationError):
    """Raised when proof trust classification is mismatched or invalid."""


class ProofUnadmittedCrashError(ProofValidationError):
    """Raised when execution admission evidence is missing (NORM-04, NORM-05)."""


# --- Timestamp Helper ---


def parse_canonical_iso_timestamp(ts: str, field_name: str) -> datetime:
    """Strictly parse a UTC ISO-8601 timestamp string.

    Invariants:
    1. Must be a non-empty string.
    2. Must explicitly specify UTC timezone ('Z' or '+00:00' or '-00:00').
    3. Must be parseable as ISO-8601 datetime.
    4. Must have UTC offset equal to zero.
    """
    if not isinstance(ts, str) or not ts.strip():
        raise ProofValidationError(f"{field_name} must be a non-empty string timestamp.")
    clean = ts.strip()
    if not (clean.endswith("Z") or clean.endswith("+00:00") or clean.endswith("-00:00")):
        raise ProofValidationError(
            f"{field_name} must explicitly specify UTC timezone ('Z' or '+00:00'), got: {ts!r}"
        )
    # Python 3.10 compatibility for trailing Z
    clean_iso = clean[:-1] + "+00:00" if clean.endswith("Z") else clean
    try:
        dt = datetime.fromisoformat(clean_iso)
    except ValueError as e:
        raise ProofValidationError(f"Invalid ISO-8601 timestamp for {field_name}: {ts!r}") from e

    if dt.tzinfo is None or dt.utcoffset() != timedelta(0):
        raise ProofValidationError(f"{field_name} must have a valid zero UTC offset, got: {ts!r}")
    return dt


# --- RFC 8785 (JCS) Canonical Serializer ---


def canonicalize_jcs(val: Any) -> bytes:
    """Serialize a JSON-compatible Python data structure into RFC 8785 (JCS) canonical UTF-8 bytes.

    Invariants:
    1. Object keys are sorted lexicographically by their UTF-16 code units.
    2. Zero extraneous whitespace (no spaces after colons or commas).
    3. Strings are serialized without escaping non-ASCII characters unless required by RFC 8259.
    4. Numbers must be integers (floats are prohibited in canonical proof payloads to eliminate
       floating-point representation divergences across platforms).
    5. Booleans output as 'true' or 'false', None outputs as 'null'.
    6. Invalid Unicode (lone surrogates) raises CanonicalSerializationError.
    """
    if isinstance(val, dict):
        try:
            sorted_items = sorted(val.items(), key=lambda kv: kv[0].encode("utf-16be"))
        except UnicodeEncodeError as e:
            raise CanonicalSerializationError(f"Dictionary key Unicode encoding error: {e}") from e

        parts = []
        for k, v in sorted_items:
            if not isinstance(k, str):
                raise CanonicalSerializationError(f"Dictionary keys must be strings, got {type(k).__name__}")
            try:
                k_json = json.dumps(k, ensure_ascii=False)
                k_json.encode("utf-8")
            except UnicodeEncodeError as e:
                raise CanonicalSerializationError(f"Dictionary key contains unencodable Unicode: {e}") from e

            v_bytes = canonicalize_jcs(v).decode("utf-8")
            parts.append(f"{k_json}:{v_bytes}")
        return ("{" + ",".join(parts) + "}").encode("utf-8")

    elif isinstance(val, (list, tuple)):
        parts = [canonicalize_jcs(x).decode("utf-8") for x in val]
        return ("[" + ",".join(parts) + "]").encode("utf-8")

    elif isinstance(val, str):
        try:
            s_json = json.dumps(val, ensure_ascii=False)
            return s_json.encode("utf-8")
        except UnicodeEncodeError as e:
            raise CanonicalSerializationError(f"String contains lone surrogate or unencodable Unicode: {e}") from e

    elif isinstance(val, bool):
        return b"true" if val else b"false"

    elif val is None:
        return b"null"

    elif isinstance(val, int):
        # Python bool is a subclass of int, handled above
        return str(val).encode("utf-8")

    elif isinstance(val, float):
        raise CanonicalSerializationError(
            "Floating point values are prohibited in canonical proof payloads to ensure cross-platform determinism."
        )

    else:
        raise CanonicalSerializationError(f"Unsupported data type for canonical serialization: {type(val).__name__}")


# --- Synthetic Test Key Management (Public/Private Key Separation) ---


@dataclass(frozen=True)
class SyntheticPublicKey:
    """Public key representation for verification registries without private key material."""

    key_id: str
    public_key: ed25519.Ed25519PublicKey
    public_key_hex: str
    status: str = "ACTIVE"  # ACTIVE, REVOKED, EXPIRED
    is_test_only: bool = True
    created_at_utc: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    revoked_at_utc: str | None = None
    not_before_utc: str | None = None
    not_after_utc: str | None = None
    allowed_authority_types: frozenset[str] = CANONICAL_AUTHORITY_TYPES

    def __post_init__(self) -> None:
        if not self.is_test_only:
            raise TrustedCleanupProofError("Production keys are prohibited; all keys must be synthetic test-only.")
        if self.status not in ("ACTIVE", "REVOKED", "EXPIRED"):
            raise ValueError(f"Invalid key status: {self.status!r}")
        if not isinstance(self.key_id, str) or not self.key_id.strip():
            raise ProofKeyError("key_id must be a non-empty string.")
        if len(self.public_key_hex) != 64 or not re.fullmatch(r"[0-9a-fA-F]{64}", self.public_key_hex):
            raise ProofKeyError("public_key_hex must be 64 hex characters (32 bytes).")

        # Public key object vs hex identity consistency check (F-05)
        raw_bytes = self.public_key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        expected_hex = raw_bytes.hex().lower()
        if self.public_key_hex.lower() != expected_hex:
            raise ProofKeyError(
                f"Public key hex divergence: declared public_key_hex ({self.public_key_hex!r}) "
                f"does not match actual Ed25519 public key bytes ({expected_hex!r})."
            )

        # Validate timestamps if present
        if self.not_before_utc is not None:
            parse_canonical_iso_timestamp(self.not_before_utc, "not_before_utc")
        if self.not_after_utc is not None:
            parse_canonical_iso_timestamp(self.not_after_utc, "not_after_utc")
        if self.not_before_utc is not None and self.not_after_utc is not None:
            nb = parse_canonical_iso_timestamp(self.not_before_utc, "not_before_utc")
            na = parse_canonical_iso_timestamp(self.not_after_utc, "not_after_utc")
            if nb > na:
                raise ProofKeyError(
                    f"Inconsistent key validity interval: not_before_utc ({self.not_before_utc}) "
                    f"is after not_after_utc ({self.not_after_utc})"
                )

    def verify(self, signature_bytes: bytes, data_bytes: bytes) -> None:
        """Verify Ed25519 signature against data bytes."""
        self.public_key.verify(signature_bytes, data_bytes)

    @classmethod
    def from_raw_bytes(
        cls,
        key_id: str,
        raw_bytes: bytes,
        *,
        status: str = "ACTIVE",
        not_before_utc: str | None = None,
        not_after_utc: str | None = None,
        allowed_authority_types: frozenset[str] = CANONICAL_AUTHORITY_TYPES,
    ) -> SyntheticPublicKey:
        """Construct a SyntheticPublicKey from 32 raw Ed25519 public key bytes."""
        if len(raw_bytes) != 32:
            raise ProofKeyError(f"Expected 32 bytes for Ed25519 public key, got {len(raw_bytes)}")
        pk = ed25519.Ed25519PublicKey.from_public_bytes(raw_bytes)
        return cls(
            key_id=key_id,
            public_key=pk,
            public_key_hex=raw_bytes.hex(),
            status=status,
            not_before_utc=not_before_utc,
            not_after_utc=not_after_utc,
            allowed_authority_types=allowed_authority_types,
        )


@dataclass(frozen=True)
class SyntheticKeyPair:
    """Synthetic test-only Ed25519 key pair for signing."""

    key_id: str
    private_key: ed25519.Ed25519PrivateKey
    public_key: ed25519.Ed25519PublicKey
    public_key_hex: str
    status: str = "ACTIVE"  # ACTIVE, REVOKED, EXPIRED
    is_test_only: bool = True
    created_at_utc: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    revoked_at_utc: str | None = None
    not_before_utc: str | None = None
    not_after_utc: str | None = None
    allowed_authority_types: frozenset[str] = CANONICAL_AUTHORITY_TYPES

    def __post_init__(self) -> None:
        if not self.is_test_only:
            raise TrustedCleanupProofError("Production keys are prohibited; all keys must be synthetic test-only.")
        if self.status not in ("ACTIVE", "REVOKED", "EXPIRED"):
            raise ValueError(f"Invalid key status: {self.status!r}")

        # Public key object vs hex identity consistency check (F-05)
        raw_bytes = self.public_key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        expected_hex = raw_bytes.hex().lower()
        if self.public_key_hex.lower() != expected_hex:
            raise ProofKeyError(
                f"Public key hex divergence in key pair: declared public_key_hex ({self.public_key_hex!r}) "
                f"does not match actual Ed25519 public key bytes ({expected_hex!r})."
            )

        if self.not_before_utc is not None:
            parse_canonical_iso_timestamp(self.not_before_utc, "not_before_utc")
        if self.not_after_utc is not None:
            parse_canonical_iso_timestamp(self.not_after_utc, "not_after_utc")
        if self.not_before_utc is not None and self.not_after_utc is not None:
            nb = parse_canonical_iso_timestamp(self.not_before_utc, "not_before_utc")
            na = parse_canonical_iso_timestamp(self.not_after_utc, "not_after_utc")
            if nb > na:
                raise ProofKeyError(
                    f"Inconsistent key validity interval: not_before_utc ({self.not_before_utc}) "
                    f"is after not_after_utc ({self.not_after_utc})"
                )

    def to_public_key(self) -> SyntheticPublicKey:
        """Extract public key material for verification registry without private key."""
        return SyntheticPublicKey(
            key_id=self.key_id,
            public_key=self.public_key,
            public_key_hex=self.public_key_hex,
            status=self.status,
            is_test_only=self.is_test_only,
            created_at_utc=self.created_at_utc,
            revoked_at_utc=self.revoked_at_utc,
            not_before_utc=self.not_before_utc,
            not_after_utc=self.not_after_utc,
            allowed_authority_types=self.allowed_authority_types,
        )

    @classmethod
    def generate(
        cls,
        key_id: str,
        *,
        status: str = "ACTIVE",
        not_before_utc: str | None = None,
        not_after_utc: str | None = None,
        allowed_authority_types: frozenset[str] = CANONICAL_AUTHORITY_TYPES,
    ) -> SyntheticKeyPair:
        """Generate a new synthetic test Ed25519 key pair."""
        sk = ed25519.Ed25519PrivateKey.generate()
        pk = sk.public_key()
        raw_pk = pk.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        return cls(
            key_id=key_id,
            private_key=sk,
            public_key=pk,
            public_key_hex=raw_pk.hex(),
            status=status,
            not_before_utc=not_before_utc,
            not_after_utc=not_after_utc,
            allowed_authority_types=allowed_authority_types,
        )

    def sign(self, data: bytes) -> str:
        """Sign canonical data bytes and return 128-hex-character signature string."""
        sig_bytes = self.private_key.sign(data)
        if len(sig_bytes) != 64:
            raise ProofSignatureError(f"Expected 64-byte Ed25519 signature, got {len(sig_bytes)}")
        return sig_bytes.hex()


class SyntheticKeyStore:
    """In-memory registry of synthetic test public keys for verification.

    Notice: The key store only stores and dispenses SyntheticPublicKey instances.
    Verification routines have zero access to private signing keys.
    """

    def __init__(self) -> None:
        self._keys: dict[str, SyntheticPublicKey] = {}
        self._revoked_key_ids: set[str] = set()

    def register_key(self, key: SyntheticPublicKey | SyntheticKeyPair) -> None:
        """Register a synthetic public key into the store."""
        if isinstance(key, SyntheticKeyPair):
            pub = key.to_public_key()
        elif isinstance(key, SyntheticPublicKey):
            pub = key
        else:
            raise ProofKeyError(f"Expected SyntheticPublicKey or SyntheticKeyPair, got {type(key).__name__}")

        self._keys[pub.key_id] = pub
        if pub.status == "REVOKED":
            self._revoked_key_ids.add(pub.key_id)

    def revoke_key(self, key_id: str) -> None:
        """Mark a registered key as revoked."""
        if key_id not in self._keys:
            raise ProofKeyError(f"Cannot revoke unknown key_id: {key_id!r}")
        orig = self._keys[key_id]
        revoked = SyntheticPublicKey(
            key_id=orig.key_id,
            public_key=orig.public_key,
            public_key_hex=orig.public_key_hex,
            status="REVOKED",
            is_test_only=True,
            created_at_utc=orig.created_at_utc,
            revoked_at_utc=datetime.now(timezone.utc).isoformat(),
            not_before_utc=orig.not_before_utc,
            not_after_utc=orig.not_after_utc,
            allowed_authority_types=orig.allowed_authority_types,
        )
        self._keys[key_id] = revoked
        self._revoked_key_ids.add(key_id)

    def get_key(self, key_id: str) -> SyntheticPublicKey:
        """Retrieve public key by key_id or raise ProofKeyError."""
        if key_id not in self._keys:
            raise ProofKeyError(f"Unknown or untrusted public_key_id: {key_id!r}")
        return self._keys[key_id]

    def is_revoked(self, key_id: str) -> bool:
        """Check if key is explicitly revoked."""
        return key_id in self._revoked_key_ids


# --- Nonce Tracker (Anti-Replay) ---


class InMemoryNonceTracker:
    """TEST_HARNESS_ONLY in-memory tracker ensuring proof nonces are consumed at most once.

    SECURITY WARNING:
    1. THIS TRACKER IS STRICTLY FOR TEST HARNESS USAGE (TEST_HARNESS_ONLY).
    2. All tracked nonces are lost upon process restart.
    3. Durable, crash-resilient replay prevention requires the C5.2 SQLite relational
       ledger under atomic BEGIN IMMEDIATE transactions on the `consumed_cleanups` table
       per Addendum §9.1 and NORM-10.
    """

    TEST_HARNESS_ONLY: bool = True

    def __init__(self) -> None:
        self._consumed_nonces: set[str] = set()
        self._lock = threading.Lock()

    def _validate_nonce(self, nonce: str) -> str:
        if not isinstance(nonce, str) or not nonce.strip():
            raise ProofValidationError("Proof nonce must be a non-empty string.")
        clean = nonce.strip().lower()
        if len(clean) != 64 or not re.fullmatch(r"[0-9a-f]{64}", clean):
            raise ProofSchemaError(
                f"Proof nonce must be a 64-character hex string (256-bit), got {len(clean)} chars."
            )
        return clean

    def is_consumed(self, nonce: str) -> bool:
        """Check whether nonce has already been consumed."""
        clean = self._validate_nonce(nonce)
        with self._lock:
            return clean in self._consumed_nonces

    def check_and_consume(self, nonce: str) -> None:
        """Atomically check and consume nonce, raising ProofReplayError if already seen."""
        clean = self._validate_nonce(nonce)
        with self._lock:
            if clean in self._consumed_nonces:
                raise ProofReplayError(f"Proof nonce replay detected: {nonce!r} has already been consumed.")
            self._consumed_nonces.add(clean)

    def consume(self, nonce: str) -> None:
        """Consume nonce atomically or raise ProofReplayError if already seen."""
        self.check_and_consume(nonce)


# --- Data Models ---


@dataclass(frozen=True)
class WorkerIdentity:
    """Immutable worker process identity bound to execution."""

    primary_pid: int
    primary_starttime: int
    reaped: bool
    exit_code: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.primary_pid, int) or isinstance(self.primary_pid, bool) or self.primary_pid <= 0:
            raise ProofSchemaError(f"primary_pid must be a positive integer, got {self.primary_pid!r}")
        if not isinstance(self.primary_starttime, int) or isinstance(self.primary_starttime, bool) or self.primary_starttime < 0:
            raise ProofSchemaError(f"primary_starttime must be a non-negative integer, got {self.primary_starttime!r}")
        if not isinstance(self.reaped, bool):
            raise ProofSchemaError(f"reaped must be a boolean, got {self.reaped!r}")
        if self.exit_code is not None and (not isinstance(self.exit_code, int) or isinstance(self.exit_code, bool)):
            raise ProofSchemaError(f"exit_code must be an integer or None, got {self.exit_code!r}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "exit_code": self.exit_code,
            "primary_pid": self.primary_pid,
            "primary_starttime": self.primary_starttime,
            "reaped": self.reaped,
        }


@dataclass(frozen=True)
class CgroupIdentityData:
    """Immutable cgroup v2 identity tuple bound to execution."""

    cgroup_object_id: int
    cgroup_path: str
    boot_id: str
    mount_id: int
    cgroup_nonce: str

    def __post_init__(self) -> None:
        if not isinstance(self.cgroup_object_id, int) or isinstance(self.cgroup_object_id, bool) or self.cgroup_object_id <= 0:
            raise ProofSchemaError(f"cgroup_object_id must be a positive integer, got {self.cgroup_object_id!r}")
        if not isinstance(self.cgroup_path, str) or not self.cgroup_path.strip():
            raise ProofSchemaError(f"cgroup_path must be a non-empty string, got {self.cgroup_path!r}")
        if not isinstance(self.boot_id, str) or not self.boot_id.strip():
            raise ProofSchemaError(f"boot_id must be a non-empty string, got {self.boot_id!r}")
        if not isinstance(self.mount_id, int) or isinstance(self.mount_id, bool) or self.mount_id <= 0:
            raise ProofSchemaError(f"mount_id must be a positive integer, got {self.mount_id!r}")
        if not isinstance(self.cgroup_nonce, str) or not self.cgroup_nonce.strip():
            raise ProofSchemaError(f"cgroup_nonce must be a non-empty string, got {self.cgroup_nonce!r}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "boot_id": self.boot_id,
            "cgroup_nonce": self.cgroup_nonce,
            "cgroup_object_id": self.cgroup_object_id,
            "cgroup_path": self.cgroup_path,
            "mount_id": self.mount_id,
        }


@dataclass(frozen=True)
class PhysicalCleanupObservations:
    """Immutable kernel cleanup observations certifying destruction."""

    cgroup_events_populated: int
    cgroup_procs_count: int
    directory_removed: bool
    post_removal_enoent: bool

    def __post_init__(self) -> None:
        if not isinstance(self.cgroup_events_populated, int) or isinstance(self.cgroup_events_populated, bool):
            raise ProofSchemaError("cgroup_events_populated must be an integer.")
        if not isinstance(self.cgroup_procs_count, int) or isinstance(self.cgroup_procs_count, bool):
            raise ProofSchemaError("cgroup_procs_count must be an integer.")
        if not isinstance(self.directory_removed, bool):
            raise ProofSchemaError("directory_removed must be a boolean.")
        if not isinstance(self.post_removal_enoent, bool):
            raise ProofSchemaError("post_removal_enoent must be a boolean.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "cgroup_events_populated": self.cgroup_events_populated,
            "cgroup_procs_count": self.cgroup_procs_count,
            "directory_removed": self.directory_removed,
            "post_removal_enoent": self.post_removal_enoent,
        }


@dataclass(frozen=True)
class AuthorityInfo:
    """Immutable signing authority metadata."""

    authority_identity: str
    authority_type: str
    public_key_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.authority_identity, str) or not self.authority_identity.strip():
            raise ProofSchemaError("authority_identity must be a non-empty string.")
        if self.authority_type not in CANONICAL_AUTHORITY_TYPES:
            raise ProofSchemaError(
                f"Invalid authority_type: {self.authority_type!r}. "
                f"Must be one of {sorted(CANONICAL_AUTHORITY_TYPES)}"
            )
        if not isinstance(self.public_key_id, str) or not self.public_key_id.strip():
            raise ProofSchemaError("public_key_id must be a non-empty string.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "authority_identity": self.authority_identity,
            "authority_type": self.authority_type,
            "public_key_id": self.public_key_id,
        }


@dataclass(frozen=True)
class ProofPayload:
    """The complete unsigned payload bound to execution, physical observations, and trust classification.

    Notice: trust_classification is part of ProofPayload so it is cryptographically signed.
    Notice: admitted_at_utc is a signed attestation in telemetry; it does not constitute
            independent kernel verification of cgroup admission (F-03).
    """

    schema_version: str
    proof_id: str
    proof_nonce: str
    manifest_id: str
    case_id: str
    execution_id: str
    authorization_id: str
    worker_identity: WorkerIdentity
    cgroup_identity: CgroupIdentityData
    cleanup_observations: PhysicalCleanupObservations
    authority: AuthorityInfo
    verified_at_utc: str
    created_at_utc: str
    trust_classification: str = SYNTHETIC_MOCK_PROOF_CLASSIFICATION
    admitted_at_utc: str | None = None

    def __post_init__(self) -> None:
        if self.schema_version != SCHEMA_VERSION_V1:
            raise ProofSchemaError(
                f"Unsupported schema_version: {self.schema_version!r}, expected {SCHEMA_VERSION_V1!r}"
            )
        if not isinstance(self.proof_id, str) or not self.proof_id.strip():
            raise ProofSchemaError("proof_id must be a non-empty string.")

        # Nonce format validation
        if not isinstance(self.proof_nonce, str) or len(self.proof_nonce.strip()) != 64:
            raise ProofSchemaError(
                f"proof_nonce must be a 64-character hex string (256-bit), got "
                f"{len(self.proof_nonce.strip()) if isinstance(self.proof_nonce, str) else type(self.proof_nonce)} chars."
            )
        if not re.fullmatch(r"[0-9a-fA-F]{64}", self.proof_nonce.strip()):
            raise ProofSchemaError("proof_nonce contains invalid non-hex characters.")

        # Trust classification validation (Finding 4)
        if not isinstance(self.trust_classification, str) or not self.trust_classification.strip():
            raise ProofTrustClassificationError("trust_classification must be a non-empty string.")
        if self.trust_classification != SYNTHETIC_MOCK_PROOF_CLASSIFICATION:
            raise ProofTrustClassificationError(
                f"C5.1 only permits synthetic mock proofs with trust_classification="
                f"{SYNTHETIC_MOCK_PROOF_CLASSIFICATION!r}, got {self.trust_classification!r}"
            )

        # Timestamp validations and chronological ordering (F-03)
        v_dt = parse_canonical_iso_timestamp(self.verified_at_utc, "verified_at_utc")
        c_dt = parse_canonical_iso_timestamp(self.created_at_utc, "created_at_utc")
        if self.admitted_at_utc is not None:
            a_dt = parse_canonical_iso_timestamp(self.admitted_at_utc, "admitted_at_utc")
            if a_dt > v_dt:
                raise ProofValidationError(
                    f"Impossible timestamp sequence: admitted_at_utc ({self.admitted_at_utc}) "
                    f"is after verified_at_utc ({self.verified_at_utc})."
                )
        if v_dt > c_dt:
            raise ProofValidationError(
                f"Impossible timestamp sequence: verified_at_utc ({self.verified_at_utc}) "
                f"is after created_at_utc ({self.created_at_utc})."
            )

        for name, val in [
            ("manifest_id", self.manifest_id),
            ("case_id", self.case_id),
            ("execution_id", self.execution_id),
            ("authorization_id", self.authorization_id),
        ]:
            if not isinstance(val, str) or not val.strip():
                raise ProofSchemaError(f"{name} must be a non-empty string.")

    def to_dict(self) -> dict[str, Any]:
        """Convert payload to standard JSON-compatible dictionary."""
        return {
            "admitted_at_utc": self.admitted_at_utc,
            "authority": self.authority.to_dict(),
            "authorization_id": self.authorization_id,
            "case_id": self.case_id,
            "cgroup_identity": self.cgroup_identity.to_dict(),
            "cleanup_observations": self.cleanup_observations.to_dict(),
            "created_at_utc": self.created_at_utc,
            "execution_id": self.execution_id,
            "manifest_id": self.manifest_id,
            "proof_id": self.proof_id,
            "proof_nonce": self.proof_nonce.lower(),
            "schema_version": self.schema_version,
            "trust_classification": self.trust_classification,
            "verified_at_utc": self.verified_at_utc,
            "worker_identity": self.worker_identity.to_dict(),
        }

    def to_canonical_bytes(self) -> bytes:
        """Produce the RFC 8785 canonical UTF-8 bytes for signing and verification."""
        return canonicalize_jcs(self.to_dict())


@dataclass(frozen=True)
class TrustedCleanupProofV1:
    """The complete authoritative, cryptographically signed TrustedCleanupProof."""

    payload: ProofPayload
    proof_signature: str

    def __post_init__(self) -> None:
        if not isinstance(self.proof_signature, str) or len(self.proof_signature.strip()) != 128:
            raise ProofSchemaError(
                f"proof_signature must be a 128-character hex string (64 bytes Ed25519), "
                f"got {len(self.proof_signature.strip()) if isinstance(self.proof_signature, str) else type(self.proof_signature)}."
            )
        if not re.fullmatch(r"[0-9a-fA-F]{128}", self.proof_signature.strip()):
            raise ProofSchemaError("proof_signature contains invalid non-hex characters.")

    @property
    def trust_classification(self) -> str:
        """Cryptographically signed trust classification."""
        return self.payload.trust_classification

    def to_dict(self) -> dict[str, Any]:
        """Convert signed proof to JSON-compatible dictionary."""
        d = self.payload.to_dict()
        d["proof_signature"] = self.proof_signature.lower()
        return d

    def to_json(self) -> str:
        """Serialize signed proof to JSON string with canonical formatting."""
        return canonicalize_jcs(self.to_dict()).decode("utf-8")

    def to_relational_row(self, *, schema_version: str = "C5.2") -> dict[str, Any]:
        """Map proof fields to relational dictionary according to specified schema contract.

        Args:
            schema_version: 'C5.2' (default) returns the full 14-column migrated row.
                            'C1' is rejected because C1 lacks 'proof_payload' required for re-verification.

        Raises:
            IncompatibleSchemaError: If schema_version is 'C1' or unmigrated, because
                                     C1 drops proof_payload making signature re-verification impossible.
        """
        if schema_version == "C1":
            raise IncompatibleSchemaError(
                "Legacy C1 schema (13 columns) is incompatible with C5.1 cryptographic proofs: "
                "C1 lacks the 'proof_payload' column. Inserting into C1 causes information loss and "
                "prevents cryptographic signature re-verification. C5.2 schema migration is required."
            )
        elif schema_version != "C5.2":
            raise IncompatibleSchemaError(f"Unsupported relational schema version: {schema_version!r}")

        return {
            "proof_id": self.payload.proof_id,
            "manifest_id": self.payload.manifest_id,
            "case_id": self.payload.case_id,
            "cgroup_object_id": self.payload.cgroup_identity.cgroup_object_id,
            "boot_id": self.payload.cgroup_identity.boot_id,
            "mount_id": self.payload.cgroup_identity.mount_id,
            "cgroup_path": self.payload.cgroup_identity.cgroup_path,
            "primary_pid": self.payload.worker_identity.primary_pid,
            "primary_starttime": self.payload.worker_identity.primary_starttime,
            "authority_type": self.payload.authority.authority_type,
            "verified_at_utc": self.payload.verified_at_utc,
            "proof_signature": self.proof_signature.lower(),
            "created_at_utc": self.payload.created_at_utc,
            "proof_payload": self.to_json(),
        }

    def to_legacy_lossy_row(self) -> dict[str, Any]:
        """Explicitly lossy 13-column representation matching legacy C1 schema.

        WARNING: This representation discards execution_id, authorization_id, nonces,
        observations, and authority_identity. Signatures CANNOT be re-verified from this row alone.
        """
        row = self.to_relational_row(schema_version="C5.2")
        del row["proof_payload"]
        return row

    @classmethod
    def from_json(cls, json_str: str) -> TrustedCleanupProofV1:
        """Deserialize and reconstruct TrustedCleanupProofV1 from canonical JSON."""
        data = json.loads(json_str)
        worker_id = WorkerIdentity(
            primary_pid=data["worker_identity"]["primary_pid"],
            primary_starttime=data["worker_identity"]["primary_starttime"],
            reaped=data["worker_identity"]["reaped"],
            exit_code=data["worker_identity"].get("exit_code"),
        )
        cgroup_id = CgroupIdentityData(
            cgroup_object_id=data["cgroup_identity"]["cgroup_object_id"],
            cgroup_path=data["cgroup_identity"]["cgroup_path"],
            boot_id=data["cgroup_identity"]["boot_id"],
            mount_id=data["cgroup_identity"]["mount_id"],
            cgroup_nonce=data["cgroup_identity"]["cgroup_nonce"],
        )
        obs = PhysicalCleanupObservations(
            cgroup_events_populated=data["cleanup_observations"]["cgroup_events_populated"],
            cgroup_procs_count=data["cleanup_observations"]["cgroup_procs_count"],
            directory_removed=data["cleanup_observations"]["directory_removed"],
            post_removal_enoent=data["cleanup_observations"]["post_removal_enoent"],
        )
        auth = AuthorityInfo(
            authority_identity=data["authority"]["authority_identity"],
            authority_type=data["authority"]["authority_type"],
            public_key_id=data["authority"]["public_key_id"],
        )
        payload = ProofPayload(
            schema_version=data["schema_version"],
            proof_id=data["proof_id"],
            proof_nonce=data["proof_nonce"],
            manifest_id=data["manifest_id"],
            case_id=data["case_id"],
            execution_id=data["execution_id"],
            authorization_id=data["authorization_id"],
            worker_identity=worker_id,
            cgroup_identity=cgroup_id,
            cleanup_observations=obs,
            authority=auth,
            verified_at_utc=data["verified_at_utc"],
            created_at_utc=data["created_at_utc"],
            trust_classification=data["trust_classification"],
            admitted_at_utc=data.get("admitted_at_utc"),
        )
        return cls(
            payload=payload,
            proof_signature=data["proof_signature"],
        )

    @classmethod
    def from_relational_row(cls, row: Mapping[str, Any]) -> TrustedCleanupProofV1:
        """Reconstruct a TrustedCleanupProofV1 from a database row.

        Enforces complete bidirectional relational consistency (F-06):
        Compares EVERY duplicated relational column against the signed payload field.

        Raises:
            IncompatibleSchemaError: If 'proof_payload' column is missing (e.g. legacy C1 row).
            ProofBindingMismatchError: If any relational column diverges from the embedded proof_payload.
        """
        if "proof_payload" not in row or not row["proof_payload"]:
            raise IncompatibleSchemaError(
                "Cannot reconstruct verifiable TrustedCleanupProofV1 from legacy C1 record: "
                "missing 'proof_payload' column. Legacy schema does not store payload required "
                "for cryptographic signature re-verification."
            )
        proof = cls.from_json(row["proof_payload"])
        p = proof.payload

        # Compare EVERY duplicated relational column against internal signed payload fields (F-06)
        comparisons = [
            ("proof_id", row.get("proof_id"), p.proof_id),
            ("manifest_id", row.get("manifest_id"), p.manifest_id),
            ("case_id", row.get("case_id"), p.case_id),
            ("cgroup_object_id", row.get("cgroup_object_id"), p.cgroup_identity.cgroup_object_id),
            ("boot_id", row.get("boot_id"), p.cgroup_identity.boot_id),
            ("mount_id", row.get("mount_id"), p.cgroup_identity.mount_id),
            ("cgroup_path", row.get("cgroup_path"), p.cgroup_identity.cgroup_path),
            ("primary_pid", row.get("primary_pid"), p.worker_identity.primary_pid),
            ("primary_starttime", row.get("primary_starttime"), p.worker_identity.primary_starttime),
            ("authority_type", row.get("authority_type"), p.authority.authority_type),
            ("verified_at_utc", row.get("verified_at_utc"), p.verified_at_utc),
            ("created_at_utc", row.get("created_at_utc"), p.created_at_utc),
            ("proof_signature", str(row.get("proof_signature", "")).lower(), proof.proof_signature.lower()),
        ]

        for field_name, row_val, payload_val in comparisons:
            if row_val != payload_val:
                raise ProofBindingMismatchError(
                    f"Relational row consistency violation for field {field_name!r}: "
                    f"row column has {row_val!r}, but signed payload contains {payload_val!r}."
                )
        return proof


def verify_sqlite_schema_compatibility(cursor: sqlite3.Cursor, table_name: str = "cleanup_proofs") -> bool:
    """Inspect SQLite table schema and verify complete versioned compatibility with C5.2 proof persistence.

    Enforces (F-04):
    1. Table existence and exactly 14 declared columns.
    2. Column types match (TEXT, INTEGER).
    3. NOT NULL constraints on all 14 columns.
    4. PRIMARY KEY on proof_id.
    5. UNIQUE constraint on proof_signature.
    6. FOREIGN KEY to case_records(manifest_id, case_id) ON DELETE RESTRICT.

    Raises:
        IncompatibleSchemaError: If any schema element is missing, superficial, or incompatible.
    """
    cursor.execute(f"PRAGMA table_info({table_name});")
    table_info = cursor.fetchall()
    if not table_info:
        raise IncompatibleSchemaError(f"Table {table_name!r} does not exist in SQLite database.")

    # Expected column specifications: name -> (type, notnull, pk)
    expected_cols: dict[str, tuple[str, int, int]] = {
        "proof_id": ("TEXT", 1, 1),
        "manifest_id": ("TEXT", 1, 0),
        "case_id": ("TEXT", 1, 0),
        "cgroup_object_id": ("INTEGER", 1, 0),
        "boot_id": ("TEXT", 1, 0),
        "mount_id": ("INTEGER", 1, 0),
        "cgroup_path": ("TEXT", 1, 0),
        "primary_pid": ("INTEGER", 1, 0),
        "primary_starttime": ("INTEGER", 1, 0),
        "authority_type": ("TEXT", 1, 0),
        "verified_at_utc": ("TEXT", 1, 0),
        "proof_signature": ("TEXT", 1, 0),
        "created_at_utc": ("TEXT", 1, 0),
        "proof_payload": ("TEXT", 1, 0),
    }

    actual_cols: dict[str, tuple[str, int, int]] = {
        row[1]: (row[2].upper(), row[3], row[5]) for row in table_info
    }

    # 1. Check for legacy C1 schema or missing proof_payload
    if "proof_payload" not in actual_cols:
        raise IncompatibleSchemaError(
            f"Table {table_name!r} has legacy C1 schema ({len(actual_cols)} columns, missing 'proof_payload'). "
            "Direct insertion is rejected fail-closed to prevent cryptographic unverifiability. "
            "C5.2 schema migration (adding 'proof_payload TEXT NOT NULL') is required."
        )

    # 2. Check complete column set match
    if set(actual_cols.keys()) != set(expected_cols.keys()):
        missing = set(expected_cols.keys()) - set(actual_cols.keys())
        extra = set(actual_cols.keys()) - set(expected_cols.keys())
        raise IncompatibleSchemaError(
            f"Schema column mismatch for {table_name!r}: missing={missing}, extra={extra}"
        )

    # 3. Check types, notnull, and primary key
    for col_name, (exp_type, exp_notnull, exp_pk) in expected_cols.items():
        act_type, act_notnull, act_pk = actual_cols[col_name]
        if act_type != exp_type:
            raise IncompatibleSchemaError(
                f"Column {col_name!r} type mismatch: expected {exp_type}, got {act_type}"
            )
        if act_notnull != exp_notnull:
            raise IncompatibleSchemaError(
                f"Column {col_name!r} NOT NULL constraint mismatch: expected {exp_notnull}, got {act_notnull}"
            )
        if act_pk != exp_pk:
            raise IncompatibleSchemaError(
                f"Column {col_name!r} PRIMARY KEY constraint mismatch: expected pk={exp_pk}, got {act_pk}"
            )

    # 4. Check UNIQUE constraint on proof_signature
    cursor.execute(f"PRAGMA index_list({table_name});")
    indexes = cursor.fetchall()
    has_unique_sig = False
    for idx in indexes:
        is_unique = idx[2]
        idx_name = idx[1]
        if is_unique:
            cursor.execute(f"PRAGMA index_info({idx_name});")
            idx_cols = [c[2] for c in cursor.fetchall()]
            if idx_cols == ["proof_signature"]:
                has_unique_sig = True
                break
    if not has_unique_sig:
        raise IncompatibleSchemaError(
            f"Table {table_name!r} missing UNIQUE constraint on 'proof_signature'."
        )

    # 5. Check FOREIGN KEY to case_records(manifest_id, case_id) ON DELETE RESTRICT
    cursor.execute(f"PRAGMA foreign_key_list({table_name});")
    fks = cursor.fetchall()
    fk_by_table: dict[str, list[Any]] = {}
    for fk in fks:
        ref_table = fk[2]
        fk_by_table.setdefault(ref_table, []).append(fk)

    if "case_records" not in fk_by_table:
        raise IncompatibleSchemaError(
            f"Table {table_name!r} missing required foreign key referencing 'case_records'."
        )

    case_fks = fk_by_table["case_records"]
    from_cols = {fk[3] for fk in case_fks}
    to_cols = {fk[4] for fk in case_fks}
    on_deletes = {fk[6].upper() for fk in case_fks}

    if from_cols != {"manifest_id", "case_id"} or to_cols != {"manifest_id", "case_id"}:
        raise IncompatibleSchemaError(
            f"Foreign key to case_records must bind (manifest_id, case_id), got from={from_cols}, to={to_cols}"
        )
    if on_deletes != {"RESTRICT"}:
        raise IncompatibleSchemaError(
            f"Foreign key to case_records must specify ON DELETE RESTRICT, got {on_deletes}"
        )

    return True


# --- Signing and Validation Functions ---


def sign_proof_payload(
    payload: ProofPayload,
    key_pair: SyntheticKeyPair,
) -> TrustedCleanupProofV1:
    """Sign a ProofPayload using a synthetic Ed25519 key pair."""
    if not isinstance(payload, ProofPayload):
        raise ProofValidationError(f"Expected ProofPayload, got {type(payload).__name__}")
    if not isinstance(key_pair, SyntheticKeyPair):
        raise ProofKeyError(f"Expected SyntheticKeyPair, got {type(key_pair).__name__}")
    if payload.authority.public_key_id != key_pair.key_id:
        raise ProofBindingMismatchError(
            f"Key ID mismatch: payload specifies public_key_id={payload.authority.public_key_id!r}, "
            f"but signing key has key_id={key_pair.key_id!r}"
        )
    if payload.authority.authority_type not in key_pair.allowed_authority_types:
        raise ProofKeyError(
            f"Signing key {key_pair.key_id!r} is not authorized for authority_type "
            f"{payload.authority.authority_type!r}"
        )

    canonical_bytes = payload.to_canonical_bytes()
    sig_hex = key_pair.sign(canonical_bytes)
    return TrustedCleanupProofV1(
        payload=payload,
        proof_signature=sig_hex,
    )


def _authorize_signing_key(
    payload: ProofPayload,
    *,
    key_store: SyntheticKeyStore,
    verification_clock_utc: datetime | str | None,
) -> SyntheticPublicKey:
    """Resolve the signing key and enforce its lifecycle and authority authorization (steps 4-6).

    Shared by proof validation and persisted-proof retrieval so both apply one C5.1 key trust
    model. Performs no signature verification and no nonce consumption.
    """
    # 4. Authority Type Check
    if payload.authority.authority_type not in CANONICAL_AUTHORITY_TYPES:
        raise ProofSchemaError(f"Unauthorized authority_type: {payload.authority.authority_type!r}")

    # 5. Public Key Lookup and Authority Binding Check (Finding 6)
    key_id = payload.authority.public_key_id
    pub_key = key_store.get_key(key_id)
    if not isinstance(pub_key, SyntheticPublicKey):
        raise ProofKeyError(f"Expected SyntheticPublicKey in key_store, got {type(pub_key).__name__}")
    if pub_key.status == "REVOKED" or key_store.is_revoked(key_id):
        raise ProofRevokedKeyError(f"Signing key {key_id!r} is revoked.")
    if pub_key.status == "EXPIRED":
        raise ProofExpiredKeyError(f"Signing key {key_id!r} is expired.")
    if payload.authority.authority_type not in pub_key.allowed_authority_types:
        raise ProofKeyError(
            f"Key {key_id!r} is not authorized for authority_type {payload.authority.authority_type!r}"
        )

    # 6. Strict Key Validity and Timestamp Enforcement (F-01, Finding 2)
    if verification_clock_utc is None:
        curr_dt = datetime.now(timezone.utc)
    elif isinstance(verification_clock_utc, str):
        curr_dt = parse_canonical_iso_timestamp(verification_clock_utc, "verification_clock_utc")
    elif isinstance(verification_clock_utc, datetime):
        if verification_clock_utc.tzinfo is None or verification_clock_utc.utcoffset() != timedelta(0):
            raise ProofValidationError("verification_clock_utc datetime must have zero UTC offset.")
        curr_dt = verification_clock_utc
    else:
        raise ProofValidationError(f"Invalid verification_clock_utc type: {type(verification_clock_utc).__name__}")

    v_dt = parse_canonical_iso_timestamp(payload.verified_at_utc, "verified_at_utc")

    # Reject future attestation timestamps relative to verification clock (allowing 60s tolerance for clock drift)
    if v_dt > curr_dt + timedelta(seconds=60):
        raise ProofValidationError(
            f"Attestation timestamp verified_at_utc ({payload.verified_at_utc}) is in the future "
            f"relative to verification time ({curr_dt.isoformat()})."
        )

    # Enforce key activation (not_before_utc)
    if pub_key.not_before_utc is not None:
        nb_dt = parse_canonical_iso_timestamp(pub_key.not_before_utc, "not_before_utc")
        if v_dt < nb_dt:
            raise ProofExpiredKeyError(
                f"Signing key {key_id!r} was used before activation: attestation at "
                f"{payload.verified_at_utc} < not_before {pub_key.not_before_utc}"
            )
        if curr_dt < nb_dt:
            raise ProofExpiredKeyError(
                f"Signing key {key_id!r} is not yet active at verification time: "
                f"{curr_dt.isoformat()} < not_before {pub_key.not_before_utc}"
            )

    # Enforce key expiration (not_after_utc)
    if pub_key.not_after_utc is not None:
        na_dt = parse_canonical_iso_timestamp(pub_key.not_after_utc, "not_after_utc")
        if v_dt > na_dt:
            raise ProofExpiredKeyError(
                f"Signing key {key_id!r} was used after expiration: attestation at "
                f"{payload.verified_at_utc} > not_after {pub_key.not_after_utc}"
            )
        if curr_dt > na_dt:
            raise ProofExpiredKeyError(
                f"Signing key {key_id!r} is expired at verification time: "
                f"{curr_dt.isoformat()} > not_after {pub_key.not_after_utc}"
            )

    return pub_key


def _validate_proof_internal(
    proof: TrustedCleanupProofV1,
    *,
    key_store: SyntheticKeyStore,
    nonce_tracker: InMemoryNonceTracker,
    verification_clock_utc: datetime | str | None,
    expected_manifest_id: str | None,
    expected_case_id: str | None,
    expected_execution_id: str | None,
    expected_authorization_id: str | None,
    expected_boot_id: str | None,
    expected_cgroup_object_id: int | None,
    expected_trust_classification: str,
    require_cgroup_admission: bool,
) -> bool:
    """Core verification engine shared by standard and test validation entry points."""
    if not isinstance(proof, TrustedCleanupProofV1):
        raise ProofValidationError(f"Expected TrustedCleanupProofV1, got {type(proof).__name__}")

    # 1. Anti-Replay Check - Fail Closed on Missing/Invalid Tracker (F-02)
    if not isinstance(nonce_tracker, InMemoryNonceTracker):
        raise ProofReplayError(
            "Replay tracking is mandatory: nonce_tracker must be provided as an instance of "
            "InMemoryNonceTracker. In-memory tracking is TEST_HARNESS_ONLY; durable replay prevention "
            "requires C5.2 SQLite consumed_cleanups."
        )

    payload = proof.payload

    if nonce_tracker.is_consumed(payload.proof_nonce):
        raise ProofReplayError(f"Proof nonce replay detected: {payload.proof_nonce!r} has already been consumed.")

    # 2. Schema Version Check
    if payload.schema_version != SCHEMA_VERSION_V1:
        raise ProofSchemaError(
            f"Unsupported schema_version: {payload.schema_version!r}, expected {SCHEMA_VERSION_V1!r}"
        )

    # 3. Signed Trust Classification Check (Finding 4)
    if payload.trust_classification != expected_trust_classification:
        raise ProofTrustClassificationError(
            f"Trust classification mismatch: proof has {payload.trust_classification!r}, "
            f"expected {expected_trust_classification!r}"
        )

    # 4-6. Authority Type, Key Lifecycle, Authority Binding and Validity Window Checks
    pub_key = _authorize_signing_key(payload, key_store=key_store, verification_clock_utc=verification_clock_utc)

    # 7. Cryptographic Signature Verification
    canonical_bytes = payload.to_canonical_bytes()
    try:
        sig_bytes = bytes.fromhex(proof.proof_signature)
    except ValueError as e:
        raise ProofSignatureError(f"Failed to decode hex signature: {e}") from e

    try:
        pub_key.verify(sig_bytes, canonical_bytes)
    except InvalidSignature as e:
        raise ProofSignatureError("Ed25519 cryptographic signature verification failed: signature mismatch.") from e

    # 8. Admission Evidence Check (NORM-04, NORM-05)
    if require_cgroup_admission:
        if payload.admitted_at_utc is None:
            raise ProofUnadmittedCrashError(
                f"Unadmitted crash detected for case {payload.case_id!r}: admitted_at_utc is None. "
                "Per NORM-04/NORM-05, empty cgroup telemetry does not prove termination of pre-admission descendants. "
                "Automated cleanup proof validation is blocked fail-closed."
            )
        parse_canonical_iso_timestamp(payload.admitted_at_utc, "admitted_at_utc")

    # 9. Physical Cleanup Observations Check
    obs = payload.cleanup_observations
    if obs.cgroup_events_populated != 0:
        raise ProofObservationError(
            f"Incomplete cleanup: cgroup.events populated is {obs.cgroup_events_populated}, expected 0."
        )
    if obs.cgroup_procs_count != 0:
        raise ProofObservationError(
            f"Incomplete cleanup: cgroup.procs count is {obs.cgroup_procs_count}, expected 0."
        )
    if not obs.directory_removed:
        raise ProofObservationError("Incomplete cleanup: directory_removed is False.")
    if not obs.post_removal_enoent:
        raise ProofObservationError("Incomplete cleanup: post_removal_enoent is False.")
    if not payload.worker_identity.reaped:
        raise ProofObservationError("Incomplete cleanup: worker was not reaped.")

    # 10. Execution and Authorization Binding Checks
    if expected_manifest_id is not None and payload.manifest_id != expected_manifest_id:
        raise ProofBindingMismatchError(
            f"Binding mismatch on manifest_id: proof has {payload.manifest_id!r}, expected {expected_manifest_id!r}"
        )
    if expected_case_id is not None and payload.case_id != expected_case_id:
        raise ProofBindingMismatchError(
            f"Binding mismatch on case_id: proof has {payload.case_id!r}, expected {expected_case_id!r}"
        )
    if expected_execution_id is not None and payload.execution_id != expected_execution_id:
        raise ProofBindingMismatchError(
            f"Binding mismatch on execution_id: proof has {payload.execution_id!r}, expected {expected_execution_id!r}"
        )
    if expected_authorization_id is not None and payload.authorization_id != expected_authorization_id:
        raise ProofBindingMismatchError(
            f"Binding mismatch on authorization_id: proof has {payload.authorization_id!r}, expected {expected_authorization_id!r}"
        )
    if expected_boot_id is not None and payload.cgroup_identity.boot_id != expected_boot_id:
        raise ProofBindingMismatchError(
            f"Binding mismatch on boot_id: proof has {payload.cgroup_identity.boot_id!r}, expected {expected_boot_id!r}"
        )
    if expected_cgroup_object_id is not None and payload.cgroup_identity.cgroup_object_id != expected_cgroup_object_id:
        raise ProofBindingMismatchError(
            f"Binding mismatch on cgroup_object_id: proof has {payload.cgroup_identity.cgroup_object_id}, expected {expected_cgroup_object_id}"
        )

    # 11. Atomic Nonce Consumption
    nonce_tracker.check_and_consume(payload.proof_nonce)

    return True


def validate_trusted_cleanup_proof(
    proof: TrustedCleanupProofV1,
    *,
    key_store: SyntheticKeyStore,
    nonce_tracker: InMemoryNonceTracker,
    expected_manifest_id: str | None = None,
    expected_case_id: str | None = None,
    expected_execution_id: str | None = None,
    expected_authorization_id: str | None = None,
    expected_boot_id: str | None = None,
    expected_cgroup_object_id: int | None = None,
    expected_trust_classification: str = SYNTHETIC_MOCK_PROOF_CLASSIFICATION,
    require_cgroup_admission: bool = True,
) -> bool:
    """Validate a TrustedCleanupProof fail-closed against cryptographic and kernel observation rules (F-01).

    Uses a trusted internal UTC clock (datetime.now(timezone.utc)).
    Caller control over verification time is strictly prohibited in this public entry point.
    Replay tracking via nonce_tracker is mandatory (F-02).
    """
    return _validate_proof_internal(
        proof=proof,
        key_store=key_store,
        nonce_tracker=nonce_tracker,
        verification_clock_utc=None,
        expected_manifest_id=expected_manifest_id,
        expected_case_id=expected_case_id,
        expected_execution_id=expected_execution_id,
        expected_authorization_id=expected_authorization_id,
        expected_boot_id=expected_boot_id,
        expected_cgroup_object_id=expected_cgroup_object_id,
        expected_trust_classification=expected_trust_classification,
        require_cgroup_admission=require_cgroup_admission,
    )


def authorize_persisted_proof_key(
    proof: TrustedCleanupProofV1,
    *,
    key_store: SyntheticKeyStore,
) -> SyntheticPublicKey:
    """Enforce C5.1 key lifecycle and authority authorization for a persisted proof (read-only).

    Applies the same checks as validate_trusted_cleanup_proof steps 4-6 (canonical authority_type,
    known key, REVOKED/EXPIRED status, allowed_authority_types, not_before_utc/not_after_utc for
    both the attestation and the trusted internal UTC clock, future attestation rejection) and
    returns the authorized public key. Caller control over verification time is not offered.

    WARNING: The Ed25519 signature is NOT verified here and no nonce is consumed; the caller must
    verify the signature with the returned key. Passing this check authorizes no recovery.
    """
    if not isinstance(proof, TrustedCleanupProofV1):
        raise ProofValidationError(f"Expected TrustedCleanupProofV1, got {type(proof).__name__}")
    return _authorize_signing_key(proof.payload, key_store=key_store, verification_clock_utc=None)


def validate_trusted_cleanup_proof_for_testing(
    proof: TrustedCleanupProofV1,
    *,
    key_store: SyntheticKeyStore,
    nonce_tracker: InMemoryNonceTracker,
    injected_verification_clock_utc: datetime | str,
    expected_manifest_id: str | None = None,
    expected_case_id: str | None = None,
    expected_execution_id: str | None = None,
    expected_authorization_id: str | None = None,
    expected_boot_id: str | None = None,
    expected_cgroup_object_id: int | None = None,
    expected_trust_classification: str = SYNTHETIC_MOCK_PROOF_CLASSIFICATION,
    require_cgroup_admission: bool = True,
) -> bool:
    """TEST_ONLY verification interface permitting deterministic clock injection (F-01).

    WARNING: DO NOT USE IN PRODUCTION PATHS. This interface is strictly for unit testing
    temporal boundary conditions (expired keys, not-yet-active keys, future attestation).
    """
    if injected_verification_clock_utc is None:
        raise ProofValidationError("injected_verification_clock_utc must be specified in test validation interface.")
    return _validate_proof_internal(
        proof=proof,
        key_store=key_store,
        nonce_tracker=nonce_tracker,
        verification_clock_utc=injected_verification_clock_utc,
        expected_manifest_id=expected_manifest_id,
        expected_case_id=expected_case_id,
        expected_execution_id=expected_execution_id,
        expected_authorization_id=expected_authorization_id,
        expected_boot_id=expected_boot_id,
        expected_cgroup_object_id=expected_cgroup_object_id,
        expected_trust_classification=expected_trust_classification,
        require_cgroup_admission=require_cgroup_admission,
    )


def inspect_proof_signature_for_testing(
    proof: TrustedCleanupProofV1,
    key_store: SyntheticKeyStore,
) -> bool:
    """TEST_ONLY inspection operation for verifying Ed25519 signature integrity in isolation (F-02).

    WARNING: THIS FUNCTION CANNOT AUTHORIZE PROOF CONSUMPTION OR CRASH RECOVERY.
    It performs no replay checks, no timestamp validations, and no physical evidence checks.
    """
    if not isinstance(proof, TrustedCleanupProofV1):
        raise ProofValidationError(f"Expected TrustedCleanupProofV1, got {type(proof).__name__}")
    key_id = proof.payload.authority.public_key_id
    pub_key = key_store.get_key(key_id)
    canonical_bytes = proof.payload.to_canonical_bytes()
    try:
        sig_bytes = bytes.fromhex(proof.proof_signature)
    except ValueError as e:
        raise ProofSignatureError(f"Failed to decode hex signature: {e}") from e

    try:
        pub_key.verify(sig_bytes, canonical_bytes)
    except InvalidSignature as e:
        raise ProofSignatureError("Ed25519 cryptographic signature verification failed: signature mismatch.") from e
    return True


# --- Factory Helper for Synthetic Test Proofs ---


def create_synthetic_trusted_cleanup_proof(
    *,
    manifest_id: str = "M3-CAMPAIGN-001",
    case_id: str = "CASE-TRACK1-042",
    execution_id: str = "EXEC-20261020-001",
    authorization_id: str = "AUTH-M3-WP7-20261018-01",
    primary_pid: int = 48120,
    primary_starttime: int = 1829401,
    exit_code: int = -9,
    cgroup_object_id: int = 981240,
    cgroup_path: str = "/sys/fs/cgroup/qit/case_CASE-TRACK1-042",
    boot_id: str = "7b8243f6-4f4b-4b2a-a0f1-0987654321ab",
    mount_id: int = 34,
    cgroup_nonce: str = "a1b2c3d4e5f60718",
    authority_identity: str = "qit-broker-v1@node-01",
    authority_type: str = "ISOLATED_SERVICE_UID",
    key_pair: SyntheticKeyPair | None = None,
    key_store: SyntheticKeyStore | None = None,
    proof_id: str | None = None,
    proof_nonce: str | None = None,
    cgroup_events_populated: int = 0,
    cgroup_procs_count: int = 0,
    directory_removed: bool = True,
    post_removal_enoent: bool = True,
    reaped: bool = True,
    verified_at_utc: str | None = None,
    created_at_utc: str | None = None,
    admitted_at_utc: str | None = None,
    trust_classification: str = SYNTHETIC_MOCK_PROOF_CLASSIFICATION,
) -> tuple[TrustedCleanupProofV1, SyntheticKeyPair, SyntheticKeyStore]:
    """Generate a valid synthetic TrustedCleanupProofV1 with registered test key pair."""
    kp = key_pair or SyntheticKeyPair.generate("key-synthetic-ed25519-01")
    ks = key_store or SyntheticKeyStore()
    if kp.key_id not in ks._keys:
        ks.register_key(kp)

    # Establish consistent chronological default timestamps: admitted <= verified <= created
    now = datetime.now(timezone.utc)
    a_iso = admitted_at_utc if admitted_at_utc is not None else (now - timedelta(seconds=10)).isoformat()
    v_iso = verified_at_utc or (now - timedelta(seconds=5)).isoformat()
    c_iso = created_at_utc or now.isoformat()

    pid_str = proof_id or str(uuid.uuid4())
    pnonce = proof_nonce or secrets.token_hex(32)

    payload = ProofPayload(
        schema_version=SCHEMA_VERSION_V1,
        proof_id=pid_str,
        proof_nonce=pnonce,
        manifest_id=manifest_id,
        case_id=case_id,
        execution_id=execution_id,
        authorization_id=authorization_id,
        worker_identity=WorkerIdentity(
            primary_pid=primary_pid,
            primary_starttime=primary_starttime,
            reaped=reaped,
            exit_code=exit_code,
        ),
        cgroup_identity=CgroupIdentityData(
            cgroup_object_id=cgroup_object_id,
            cgroup_path=cgroup_path,
            boot_id=boot_id,
            mount_id=mount_id,
            cgroup_nonce=cgroup_nonce,
        ),
        cleanup_observations=PhysicalCleanupObservations(
            cgroup_events_populated=cgroup_events_populated,
            cgroup_procs_count=cgroup_procs_count,
            directory_removed=directory_removed,
            post_removal_enoent=post_removal_enoent,
        ),
        authority=AuthorityInfo(
            authority_identity=authority_identity,
            authority_type=authority_type,
            public_key_id=kp.key_id,
        ),
        verified_at_utc=v_iso,
        created_at_utc=c_iso,
        trust_classification=trust_classification,
        admitted_at_utc=a_iso,
    )

    proof = sign_proof_payload(payload, kp)
    return proof, kp, ks
