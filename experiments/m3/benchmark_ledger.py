"""QIT Milestone M3 / Track 4 — SQLite Ledger Engine (WP7.3 / TASK-07A).

Authoritative relational persistence, monotonic lifecycle transitions,
and data-layer crash recovery engine for Milestone M3 classical benchmark runs.

Governing Contracts & Documents:
- docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md §7 (ODD-01: SQLite Relational Schema & Durability)
- docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md §2.4 (BC-04: Atomic Ledger Integrity, Crash Recovery)
- docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0_2_MEMORY_CAUSALITY_ADDENDUM.md §2.3 (Non-Expansion Invariant)
- sources/decisions/DEC-0022-m3-wp7-budget-guard-architecture.md
- sources/decisions/DEC-0023-m3-wp7-asymmetric-cleanup-proof-architecture.md §4 (C5.2 proof persistence)
- docs/m3/QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md §9 (cleanup_proofs / consumed_cleanups)

Strict Operational Invariants:
1. Single Authoritative Persistence Store: All benchmark run metadata and case records
   are persisted strictly in SQLite under Section 7.1 relational schema.
2. Connection Configuration Pragma Rules: Every connection enforces:
   - PRAGMA journal_mode = WAL
   - PRAGMA synchronous = FULL
   - PRAGMA foreign_keys = ON
   - PRAGMA busy_timeout = 60000
3. Monotonic State Machine Transitions:
   PENDING -> RUNNING -> {COMPLETED, TIMEOUT, MEMORY_LIMIT_EXCEEDED, FAILED, CRASH_ABORTED}
   Governed strictly by serialized `BEGIN IMMEDIATE` transactions.
4. Terminal State Immutability: Once a case reaches a terminal state, its record
   is permanently sealed. Modification, re-claiming, or conflicting writes are rejected fail-closed.
5. Strict max_retries = 0 Crash Recovery: Cases found orphaned in RUNNING state
   can be permanently sealed as CRASH_ABORTED only when physical process/cgroup cleanup
   is explicitly confirmed by the caller (TASK-07C prerequisite). Automated rollbacks to
   PENDING or re-executions are strictly prohibited.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import sqlite3
from typing import Any, Iterator, Mapping, Sequence
import uuid

from cryptography.exceptions import InvalidSignature

from experiments.m3.trusted_cleanup_proof import (
    IncompatibleSchemaError,
    LEGACY_C1_CLEANUP_PROOFS_COLUMNS,
    MIGRATED_C5_2_CLEANUP_PROOFS_COLUMNS,
    ProofBindingMismatchError,
    ProofKeyError,
    ProofSchemaError,
    ProofSignatureError,
    SyntheticKeyStore,
    TrustedCleanupProofV1,
    authorize_persisted_proof_key,
    verify_sqlite_schema_compatibility,
)
from experiments.m3.benchmark_runner import (
    CANONICAL_ALGORITHMS,
    EXPECTED_GIT_HEAD,
    EXPECTED_PROTOCOL_SHA256,
    RunCaseDescriptor,
    RunManifest,
    compute_canonical_content_digest,
)

# --- Schema & Configuration Constants ---

LEDGER_SCHEMA_VERSION: str = "1.0.0"

# Authoritative run statuses (Contract §7.1 benchmark_runs CHECK constraint)
CANONICAL_RUN_STATUSES: frozenset[str] = frozenset(
    {"INITIALIZED", "RUNNING", "COMPLETED", "ABORTED"}
)

# Authoritative case statuses (Contract §7.1 case_records CHECK constraint)
CANONICAL_CASE_STATUSES: frozenset[str] = frozenset(
    {
        "PENDING",
        "RUNNING",
        "COMPLETED",
        "TIMEOUT",
        "MEMORY_LIMIT_EXCEEDED",
        "FAILED",
        "CRASH_ABORTED",
    }
)

# Terminal case statuses (immutable once committed)
TERMINAL_CASE_STATUSES: frozenset[str] = frozenset(
    {
        "COMPLETED",
        "TIMEOUT",
        "MEMORY_LIMIT_EXCEEDED",
        "FAILED",
        "CRASH_ABORTED",
    }
)

# Authoritative run types (Contract §7.1 case_records CHECK constraint)
CANONICAL_RUN_TYPES: frozenset[str] = frozenset({"PRIMARY", "DIAGNOSTIC"})

# Authoritative termination reasons (Contract §5.4)
CANONICAL_TERMINATION_REASONS: frozenset[str] = frozenset(
    {
        "EXIT_ZERO",
        "EXIT_NONZERO",
        "SIGKILL_WATCHDOG",
        "SIGKILL_STARTUP_TIMEOUT",
        "SIGKILL_KERNEL_OOM",
        "SIGKILL_SUPERVISOR_MEMORY",
        "WORKER_CRASH_SIGNAL",
        "UNKNOWN_TERMINATION",
    }
)

# Authoritative resource violations (Contract §5.4)
CANONICAL_RESOURCE_VIOLATIONS: frozenset[str] = frozenset(
    {
        "NONE",
        "MEMORY_LIMIT_CGROUP_OOM_KILL",
        "MEMORY_LIMIT_RSS_PEAK",
        "WALL_TIME_POLICY_EXCEEDED",
        "WATCHDOG_TIMEOUT_EXCEEDED",
        "STARTUP_TIMEOUT_EXCEEDED",
    }
)

# Authoritative authority types for cleanup proofs (Addendum §9.1)
CANONICAL_AUTHORITY_TYPES: frozenset[str] = frozenset(
    {"ISOLATED_SERVICE_UID", "NAMESPACED_DAEMON", "HUMAN_AUDITED_MANUAL"}
)

# SQLite DDL Statements exactly per Contract §7.1 and Addendum §9.1
BENCHMARK_RUNS_TABLE_DDL: str = """
CREATE TABLE IF NOT EXISTS benchmark_runs (
    manifest_id TEXT PRIMARY KEY,
    manifest_content_digest TEXT NOT NULL,
    git_head TEXT NOT NULL,
    protocol_sha256 TEXT NOT NULL,
    created_at_utc TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('INITIALIZED', 'RUNNING', 'COMPLETED', 'ABORTED'))
);
"""

CASE_RECORDS_TABLE_DDL: str = """
CREATE TABLE IF NOT EXISTS case_records (
    manifest_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    fixture_id TEXT NOT NULL,
    algorithm TEXT NOT NULL,
    run_type TEXT NOT NULL CHECK(run_type IN ('PRIMARY', 'DIAGNOSTIC')),
    repeat_index INTEGER NOT NULL,
    seed INTEGER,
    status TEXT NOT NULL CHECK(status IN (
        'PENDING', 'RUNNING', 'COMPLETED', 'TIMEOUT',
        'MEMORY_LIMIT_EXCEEDED', 'FAILED', 'CRASH_ABORTED'
    )),
    c1_duration_ns INTEGER,
    c4_duration_ns INTEGER,
    c5_duration_ns INTEGER,
    dynamic_wall_s REAL,
    proc_wall_s REAL,
    rss_peak_bytes INTEGER,
    termination_reason TEXT,
    resource_violation TEXT,
    oom_delta INTEGER,
    oom_kill_delta INTEGER,
    makespan INTEGER,
    is_feasible INTEGER CHECK(is_feasible IN (0, 1, NULL)),
    error_message TEXT,
    started_at_utc TEXT,
    completed_at_utc TEXT,
    spawn_intent_committed INTEGER DEFAULT 0 CHECK(spawn_intent_committed IN (0, 1)),
    t_spawn_intent_utc TEXT,
    admitted_at_utc TEXT,
    cgroup_ino INTEGER,
    cgroup_boot_id TEXT,
    cgroup_mount_id INTEGER,
    cgroup_nonce TEXT,
    PRIMARY KEY (manifest_id, case_id),
    FOREIGN KEY (manifest_id) REFERENCES benchmark_runs(manifest_id)
);
"""

CONSUMED_AUTHORIZATIONS_TABLE_DDL: str = """
CREATE TABLE IF NOT EXISTS consumed_authorizations (
    token_signature TEXT PRIMARY KEY,
    execution_id TEXT NOT NULL UNIQUE,
    manifest_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    consumed_at_utc TEXT NOT NULL,
    FOREIGN KEY (manifest_id, case_id) REFERENCES case_records(manifest_id, case_id)
);
"""

CONSUMED_AUTHORIZATIONS_INDEX_DDL: str = """
CREATE INDEX IF NOT EXISTS idx_consumed_auth_manifest_case
ON consumed_authorizations(manifest_id, case_id);
"""

# Canonical C5.2 cleanup_proofs table (14 columns, DEC-0023 §4.2 / Addendum §9.1.2).
# proof_payload stores the complete RFC 8785 canonical signed proof so the Ed25519
# signature can be re-verified from persisted state alone.
CLEANUP_PROOFS_TABLE_DDL: str = """
CREATE TABLE IF NOT EXISTS cleanup_proofs (
    proof_id TEXT PRIMARY KEY NOT NULL,
    manifest_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    cgroup_object_id INTEGER NOT NULL,
    boot_id TEXT NOT NULL,
    mount_id INTEGER NOT NULL,
    cgroup_path TEXT NOT NULL,
    primary_pid INTEGER NOT NULL,
    primary_starttime INTEGER NOT NULL,
    authority_type TEXT NOT NULL CHECK(authority_type IN ('ISOLATED_SERVICE_UID', 'NAMESPACED_DAEMON', 'HUMAN_AUDITED_MANUAL')),
    verified_at_utc TEXT NOT NULL,
    proof_signature TEXT NOT NULL UNIQUE,
    created_at_utc TEXT NOT NULL,
    proof_payload TEXT NOT NULL,
    FOREIGN KEY (manifest_id, case_id) REFERENCES case_records (manifest_id, case_id) ON DELETE RESTRICT
);
"""

# Historical C1 cleanup_proofs table (13 columns, Addendum §9.1.1). Retained only to
# recognise legacy databases; it is never created by the ledger and cannot persist C5.1 proofs.
LEGACY_C1_CLEANUP_PROOFS_TABLE_DDL: str = """
CREATE TABLE IF NOT EXISTS cleanup_proofs (
    proof_id TEXT PRIMARY KEY NOT NULL,
    manifest_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    cgroup_object_id INTEGER NOT NULL,
    boot_id TEXT NOT NULL,
    mount_id INTEGER NOT NULL,
    cgroup_path TEXT NOT NULL,
    primary_pid INTEGER NOT NULL,
    primary_starttime INTEGER NOT NULL,
    authority_type TEXT NOT NULL CHECK(authority_type IN ('ISOLATED_SERVICE_UID', 'NAMESPACED_DAEMON', 'HUMAN_AUDITED_MANUAL')),
    verified_at_utc TEXT NOT NULL,
    proof_signature TEXT NOT NULL UNIQUE,
    created_at_utc TEXT NOT NULL,
    FOREIGN KEY (manifest_id, case_id) REFERENCES case_records (manifest_id, case_id) ON DELETE RESTRICT
);
"""

# Schema classification outcomes for cleanup_proofs
CLEANUP_SCHEMA_ABSENT: str = "ABSENT"
CLEANUP_SCHEMA_LEGACY_C1: str = "LEGACY_C1"
CLEANUP_SCHEMA_CANONICAL_C5_2: str = "CANONICAL_C5_2"

CLEANUP_PROOFS_INDEX_DDL: str = """
CREATE INDEX IF NOT EXISTS idx_cleanup_proofs_case
ON cleanup_proofs (manifest_id, case_id);
"""

CONSUMED_CLEANUPS_TABLE_DDL: str = """
CREATE TABLE IF NOT EXISTS consumed_cleanups (
    proof_id TEXT PRIMARY KEY NOT NULL,
    manifest_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    consumed_at_utc TEXT NOT NULL,
    recovery_execution_id TEXT NOT NULL UNIQUE,
    FOREIGN KEY (proof_id) REFERENCES cleanup_proofs (proof_id) ON DELETE RESTRICT,
    FOREIGN KEY (manifest_id, case_id) REFERENCES case_records (manifest_id, case_id) ON DELETE RESTRICT
);
"""

CONSUMED_CLEANUPS_INDEX_DDL: str = """
CREATE UNIQUE INDEX IF NOT EXISTS uq_consumed_cleanups_case
ON consumed_cleanups (manifest_id, case_id);
"""

# SQLite Triggers for Relational-Level Immutability (Codex Medium Finding 1)
TRG_CLEANUP_PROOFS_NO_UPDATE: str = """
CREATE TRIGGER IF NOT EXISTS trg_cleanup_proofs_no_update
BEFORE UPDATE ON cleanup_proofs
BEGIN
    SELECT RAISE(ABORT, 'cleanup_proofs records are permanently immutable; UPDATE is forbidden');
END;
"""

TRG_CLEANUP_PROOFS_NO_DELETE: str = """
CREATE TRIGGER IF NOT EXISTS trg_cleanup_proofs_no_delete
BEFORE DELETE ON cleanup_proofs
BEGIN
    SELECT RAISE(ABORT, 'cleanup_proofs records are permanently immutable; DELETE is forbidden');
END;
"""

TRG_CONSUMED_CLEANUPS_NO_UPDATE: str = """
CREATE TRIGGER IF NOT EXISTS trg_consumed_cleanups_no_update
BEFORE UPDATE ON consumed_cleanups
BEGIN
    SELECT RAISE(ABORT, 'consumed_cleanups records are permanently immutable; UPDATE is forbidden');
END;
"""

TRG_CONSUMED_CLEANUPS_NO_DELETE: str = """
CREATE TRIGGER IF NOT EXISTS trg_consumed_cleanups_no_delete
BEFORE DELETE ON consumed_cleanups
BEGIN
    SELECT RAISE(ABORT, 'consumed_cleanups records are permanently immutable; DELETE is forbidden');
END;
"""

# SECURITY ARCHITECTURE NOTICE (RESIDUAL RISK §12.1.2 / RESIDUAL RISK GAP-01):
# The SQLite triggers above enforce relational append-only immutability within the SQLite engine.
# However, because all processes on this host run under the same OS user (UID 1000 'vest') without
# filesystem namespace isolation or a privileged daemon, an uncontained or malicious process with direct
# filesystem write access to the database file could bypass SQLite engine triggers. These in-engine
# triggers DO NOT constitute a true OS-level security boundary against a compromised same-UID process.


# --- Exception Hierarchy ---


class BenchmarkLedgerError(Exception):
    """Base exception for all SQLite Ledger errors."""


class ManifestMismatchError(BenchmarkLedgerError):
    """Raised when manifest content digest does not match recorded ledger digest."""


class CaseNotFoundError(BenchmarkLedgerError):
    """Raised when a case_id is not found in the ledger."""


class DuplicateCaseError(BenchmarkLedgerError):
    """Raised when attempting to insert a case_id that already exists in the manifest run."""


class InvalidStateTransitionError(BenchmarkLedgerError):
    """Raised on illegal lifecycle transitions (e.g. non-monotonic, unstarted claim, retry)."""


class TerminalStateImmutableError(BenchmarkLedgerError):
    """Raised when attempting to modify, re-claim, or overwrite an already terminal case record."""


class ConflictingLedgerError(BenchmarkLedgerError):
    """Raised when an incoming result conflicts with an existing terminal case outcome."""


class CrashRecoveryPreconditionError(BenchmarkLedgerError):
    """Raised when crash recovery sealing is attempted without verified physical cleanup."""


class BlockedUnverifiedCleanupError(BenchmarkLedgerError):
    """Raised when crash recovery is attempted without an active, verified OS trust boundary (NORM-07)."""


class BlockedUnadmittedCrashError(BenchmarkLedgerError):
    """Raised when crash recovery is attempted for a case that crashed prior to cgroup admission (NORM-05)."""


class CgroupIdentityMismatchError(BenchmarkLedgerError):
    """Raised when cgroup inode, boot_id, or mount_id does not match recorded pre-spawn tuple (NORM-03)."""


class CgroupIdentityAcquisitionError(BenchmarkLedgerError):
    """Raised when kernel-backed cgroup identity cannot be reliably acquired (NORM-03)."""


class PidfdIdentityMismatchError(BenchmarkLedgerError):
    """Raised when target process starttime does not match recorded spawn starttime (NORM-02)."""


class LedgerIntegrityError(BenchmarkLedgerError):
    """Raised on schema constraint, data type, or relational integrity violations."""


class LedgerLockTimeoutError(BenchmarkLedgerError):
    """Raised when database lock cannot be acquired within busy_timeout."""


# --- Data Models (Immutable Dataclasses) ---


@dataclass(frozen=True)
class BenchmarkRunRecord:
    """Immutable representation of a benchmark run record from `benchmark_runs`."""

    manifest_id: str
    manifest_content_digest: str
    git_head: str
    protocol_sha256: str
    created_at_utc: str
    status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CaseRecord:
    """Immutable representation of a benchmark case record from `case_records`."""

    manifest_id: str
    case_id: str
    fixture_id: str
    algorithm: str
    run_type: str
    repeat_index: int
    seed: int | None
    status: str
    c1_duration_ns: int | None = None
    c4_duration_ns: int | None = None
    c5_duration_ns: int | None = None
    dynamic_wall_s: float | None = None
    proc_wall_s: float | None = None
    rss_peak_bytes: int | None = None
    termination_reason: str | None = None
    resource_violation: str | None = None
    oom_delta: int | None = None
    oom_kill_delta: int | None = None
    makespan: int | None = None
    is_feasible: int | None = None
    error_message: str | None = None
    started_at_utc: str | None = None
    completed_at_utc: str | None = None
    spawn_intent_committed: int = 0
    t_spawn_intent_utc: str | None = None
    admitted_at_utc: str | None = None
    cgroup_ino: int | None = None
    cgroup_boot_id: str | None = None
    cgroup_mount_id: int | None = None
    cgroup_nonce: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CaseResultPayload:
    """Validated payload for committing a terminal case outcome."""

    status: str
    c1_duration_ns: int | None = None
    c4_duration_ns: int | None = None
    c5_duration_ns: int | None = None
    dynamic_wall_s: float | None = None
    proc_wall_s: float | None = None
    rss_peak_bytes: int | None = None
    termination_reason: str | None = None
    resource_violation: str | None = None
    oom_delta: int | None = None
    oom_kill_delta: int | None = None
    makespan: int | None = None
    is_feasible: int | None = None
    error_message: str | None = None
    completed_at_utc: str | None = None

    def __post_init__(self) -> None:
        if self.status not in ("COMPLETED", "TIMEOUT", "MEMORY_LIMIT_EXCEEDED", "FAILED"):
            if self.status == "CRASH_ABORTED":
                raise InvalidStateTransitionError(
                    "CRASH_ABORTED cannot be committed via regular result payload; "
                    "authoritative crash recovery requires a TrustedCleanupProof and verified OS authority under NORM-06/NORM-07."
                )
            raise InvalidStateTransitionError(
                f"Invalid terminal status: {self.status!r}. "
                "Must be one of: 'COMPLETED', 'TIMEOUT', 'MEMORY_LIMIT_EXCEEDED', 'FAILED'."
            )

        # Validate duration and metric non-negativity
        for name, val in [
            ("c1_duration_ns", self.c1_duration_ns),
            ("c4_duration_ns", self.c4_duration_ns),
            ("c5_duration_ns", self.c5_duration_ns),
            ("rss_peak_bytes", self.rss_peak_bytes),
            ("oom_delta", self.oom_delta),
            ("oom_kill_delta", self.oom_kill_delta),
        ]:
            if val is not None:
                if not isinstance(val, int) or isinstance(val, bool) or val < 0:
                    raise LedgerIntegrityError(f"{name} must be a non-negative integer, got {val!r}")

        if self.dynamic_wall_s is not None:
            if not isinstance(self.dynamic_wall_s, (int, float)) or isinstance(self.dynamic_wall_s, bool) or self.dynamic_wall_s < 0.0:
                raise LedgerIntegrityError(f"dynamic_wall_s must be non-negative, got {self.dynamic_wall_s!r}")

        if self.proc_wall_s is not None:
            if not isinstance(self.proc_wall_s, (int, float)) or isinstance(self.proc_wall_s, bool) or self.proc_wall_s < 0.0:
                raise LedgerIntegrityError(f"proc_wall_s must be non-negative, got {self.proc_wall_s!r}")

        if self.is_feasible is not None and self.is_feasible not in (0, 1):
            raise LedgerIntegrityError(f"is_feasible must be 0, 1, or None; got {self.is_feasible!r}")

        if self.termination_reason is not None and self.termination_reason not in CANONICAL_TERMINATION_REASONS:
            raise LedgerIntegrityError(
                f"Invalid termination_reason: {self.termination_reason!r}. "
                f"Must be one of {sorted(CANONICAL_TERMINATION_REASONS)}"
            )

        if self.resource_violation is not None and self.resource_violation not in CANONICAL_RESOURCE_VIOLATIONS:
            raise LedgerIntegrityError(
                f"Invalid resource_violation: {self.resource_violation!r}. "
                f"Must be one of {sorted(CANONICAL_RESOURCE_VIOLATIONS)}"
            )


@dataclass(frozen=True)
class RunSummary:
    """Aggregate campaign progress summary for a given manifest run."""

    manifest_id: str
    status: str
    total_cases: int
    pending_cases: int
    running_cases: int
    completed_cases: int
    timeout_cases: int
    memory_limit_exceeded_cases: int
    failed_cases: int
    crash_aborted_cases: int
    is_complete: bool
    has_crashes: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ConsumedAuthorizationRecord:
    """Immutable representation of a consumed authorization record from `consumed_authorizations`."""

    token_signature: str
    execution_id: str
    manifest_id: str
    case_id: str
    consumed_at_utc: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TrustedCleanupProof:
    """Authoritative physical cleanup proof (NORM-09 / Addendum §5)."""

    proof_id: str
    manifest_id: str
    case_id: str
    cgroup_object_id: int
    boot_id: str
    mount_id: int
    cgroup_path: str
    primary_pid: int
    primary_starttime: int
    authority_type: str
    verified_at_utc: str
    proof_signature: str
    created_at_utc: str

    def __post_init__(self) -> None:
        if self.authority_type not in CANONICAL_AUTHORITY_TYPES:
            raise ValueError(
                f"Invalid authority_type: {self.authority_type!r}. "
                f"Must be one of {sorted(CANONICAL_AUTHORITY_TYPES)}"
            )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CleanupProofRecord:
    """Immutable representation of a committed cleanup proof from `cleanup_proofs`."""

    proof_id: str
    manifest_id: str
    case_id: str
    cgroup_object_id: int
    boot_id: str
    mount_id: int
    cgroup_path: str
    primary_pid: int
    primary_starttime: int
    authority_type: str
    verified_at_utc: str
    proof_signature: str
    created_at_utc: str

    def __post_init__(self) -> None:
        if self.authority_type not in CANONICAL_AUTHORITY_TYPES:
            raise ValueError(
                f"Invalid authority_type: {self.authority_type!r}. "
                f"Must be one of {sorted(CANONICAL_AUTHORITY_TYPES)}"
            )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ConsumedCleanupRecord:
    """Immutable representation of a consumed cleanup proof from `consumed_cleanups`."""

    proof_id: str
    manifest_id: str
    case_id: str
    consumed_at_utc: str
    recovery_execution_id: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CgroupIdentity:
    """Immutable kernel-backed cgroup identity tuple (NORM-03).

    SliceIdentity = (boot_id, mount_id, cgroup_ino, nonce)
    """

    cgroup_ino: int
    cgroup_boot_id: str
    cgroup_mount_id: int
    cgroup_nonce: str
    cgroup_dev: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.cgroup_ino, int) or isinstance(self.cgroup_ino, bool) or self.cgroup_ino <= 0:
            raise LedgerIntegrityError(
                f"Invalid cgroup_ino: must be a positive integer, got {self.cgroup_ino!r}"
            )
        if not isinstance(self.cgroup_boot_id, str) or not self.cgroup_boot_id.strip():
            raise LedgerIntegrityError(
                f"Invalid cgroup_boot_id: must be a non-empty string, got {self.cgroup_boot_id!r}"
            )
        if not isinstance(self.cgroup_mount_id, int) or isinstance(self.cgroup_mount_id, bool) or self.cgroup_mount_id <= 0:
            raise LedgerIntegrityError(
                f"Invalid cgroup_mount_id: must be a positive integer, got {self.cgroup_mount_id!r}"
            )
        if not isinstance(self.cgroup_nonce, str) or not self.cgroup_nonce.strip():
            raise LedgerIntegrityError(
                f"Invalid cgroup_nonce: must be a non-empty string, got {self.cgroup_nonce!r}"
            )
        if self.cgroup_dev is not None:
            if not isinstance(self.cgroup_dev, int) or isinstance(self.cgroup_dev, bool) or self.cgroup_dev <= 0:
                raise LedgerIntegrityError(
                    f"Invalid cgroup_dev: must be a positive integer, got {self.cgroup_dev!r}"
                )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_tuple(self) -> tuple[int, str, int, str]:
        return (self.cgroup_ino, self.cgroup_boot_id, self.cgroup_mount_id, self.cgroup_nonce)


def compute_proof_signature(
    *,
    proof_id: str,
    manifest_id: str,
    case_id: str,
    cgroup_object_id: int,
    boot_id: str,
    mount_id: int,
    cgroup_path: str,
    primary_pid: int,
    primary_starttime: int,
    authority_type: str,
    verified_at_utc: str,
    secret: str,
) -> str:
    """Compute HMAC-SHA256 signature for physical cleanup proof fields (Addendum §5.2)."""
    canonical_repr = (
        f"{proof_id}|{manifest_id}|{case_id}|{cgroup_object_id}|{boot_id}|"
        f"{mount_id}|{cgroup_path}|{primary_pid}|{primary_starttime}|"
        f"{authority_type}|{verified_at_utc}"
    )
    return hmac.new(
        secret.encode("utf-8"),
        canonical_repr.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def create_mock_cleanup_proof(
    manifest_id: str,
    case_id: str,
    *,
    proof_id: str | None = None,
    cgroup_object_id: int = 123456,
    boot_id: str = "mock-boot-id-0001",
    mount_id: int = 42,
    cgroup_path: str = "/sys/fs/cgroup/qit_benchmark/case_test",
    primary_pid: int = 99999,
    primary_starttime: int = 1000,
    authority_type: str = "HUMAN_AUDITED_MANUAL",
    signing_secret: str = "mock-proof-secret-only-for-tests",
    verified_at_utc: str | None = None,
    created_at_utc: str | None = None,
) -> TrustedCleanupProof:
    """Generate a synthetic TrustedCleanupProof for isolated mock testing (Addendum §11)."""
    p_id = proof_id or str(uuid.uuid4())
    v_utc = verified_at_utc or _utc_now_iso()
    c_utc = created_at_utc or v_utc
    sig = compute_proof_signature(
        proof_id=p_id,
        manifest_id=manifest_id,
        case_id=case_id,
        cgroup_object_id=cgroup_object_id,
        boot_id=boot_id,
        mount_id=mount_id,
        cgroup_path=cgroup_path,
        primary_pid=primary_pid,
        primary_starttime=primary_starttime,
        authority_type=authority_type,
        verified_at_utc=v_utc,
        secret=signing_secret,
    )
    return TrustedCleanupProof(
        proof_id=p_id,
        manifest_id=manifest_id,
        case_id=case_id,
        cgroup_object_id=cgroup_object_id,
        boot_id=boot_id,
        mount_id=mount_id,
        cgroup_path=cgroup_path,
        primary_pid=primary_pid,
        primary_starttime=primary_starttime,
        authority_type=authority_type,
        verified_at_utc=v_utc,
        proof_signature=sig,
        created_at_utc=c_utc,
    )


# --- Helper Functions ---


def generate_cgroup_nonce() -> str:
    """Generate a fresh cryptographically secure 128-bit random token (32 hex characters)."""
    return secrets.token_hex(16)


def validate_cgroup_nonce(nonce: str) -> bool:
    """Validate that a nonce is a non-empty string representing 128 bits (32 hex characters)."""
    if not isinstance(nonce, str):
        return False
    s = nonce.strip()
    return len(s) == 32 and all(c in "0123456789abcdefABCDEF" for c in s)


def acquire_kernel_cgroup_identity(
    cgroup_path: Path | str,
    *,
    proc_root: Path | str = "/proc",
    dir_fd: int | None = None,
    nonce: str | None = None,
    enforce_cgroup2: bool = False,
) -> CgroupIdentity:
    """Acquire cgroup slice identity tuple from kernel observations (NORM-03).

    SliceIdentity = (boot_id, mount_id, cgroup_ino, nonce)

    Observes:
    - cgroup_ino: Obtained via os.fstat on directory descriptor (O_PATH | O_DIRECTORY | O_CLOEXEC).
    - boot_id: Read from {proc_root}/sys/kernel/random/boot_id.
    - mount_id: Resolved from {proc_root}/self/mountinfo matching cgroup path.
    - nonce: Fresh cryptographically secure 128-bit random token (32 hex characters).
    """
    path = Path(cgroup_path)
    if not path.exists():
        raise CgroupIdentityAcquisitionError(f"Cgroup path does not exist: {path}")

    # 1. Open directory descriptor with O_PATH | O_DIRECTORY | O_CLOEXEC and fstat inode
    close_fd = False
    if dir_fd is None:
        try:
            fd = os.open(str(path), os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
            close_fd = True
        except Exception as exc:
            raise CgroupIdentityAcquisitionError(
                f"Failed to open cgroup directory descriptor for {path}: {exc}"
            ) from exc
    else:
        fd = dir_fd

    try:
        st = os.fstat(fd)
        cgroup_ino = st.st_ino
        cgroup_dev = getattr(st, "st_dev", None)
        if not isinstance(cgroup_ino, int) or cgroup_ino <= 0:
            raise CgroupIdentityAcquisitionError(
                f"Kernel returned invalid inode {cgroup_ino!r} for cgroup slice {path}"
            )
    except Exception as exc:
        raise CgroupIdentityAcquisitionError(
            f"Failed to stat cgroup directory {path}: {exc}"
        ) from exc
    finally:
        if close_fd:
            try:
                os.close(fd)
            except Exception:
                pass

    # 2. Read boot_id from {proc_root}/sys/kernel/random/boot_id
    boot_id_path = Path(proc_root) / "sys" / "kernel" / "random" / "boot_id"
    if not boot_id_path.exists():
        raise CgroupIdentityAcquisitionError(
            f"Host kernel boot_id file missing at {boot_id_path}"
        )
    try:
        raw_boot = boot_id_path.read_text(encoding="utf-8").strip()
    except Exception as exc:
        raise CgroupIdentityAcquisitionError(
            f"Failed to read kernel boot_id from {boot_id_path}: {exc}"
        ) from exc
    if not raw_boot:
        raise CgroupIdentityAcquisitionError(
            f"Host kernel boot_id is empty at {boot_id_path}"
        )
    boot_id = raw_boot

    # 3. Resolve mount_id from {proc_root}/self/mountinfo
    mountinfo_path = Path(proc_root) / "self" / "mountinfo"
    if not mountinfo_path.exists():
        raise CgroupIdentityAcquisitionError(
            f"Mountinfo file missing at {mountinfo_path}"
        )
    try:
        resolved_target = path.resolve()
        best_mount_id: int | None = None
        best_mount_len = -1
        matched_fstype: str | None = None

        with open(mountinfo_path, "r", encoding="utf-8") as f:
            for line in f:
                parts = line.strip().split()
                if len(parts) < 5:
                    continue
                try:
                    m_id = int(parts[0])
                except ValueError:
                    continue
                mount_point = Path(parts[4]).resolve()
                try:
                    resolved_target.relative_to(mount_point)
                    match_len = len(str(mount_point))
                    if match_len > best_mount_len:
                        best_mount_len = match_len
                        best_mount_id = m_id
                        if "-" in parts:
                            sep_idx = parts.index("-")
                            if len(parts) > sep_idx + 1:
                                matched_fstype = parts[sep_idx + 1]
                except ValueError:
                    continue

        if best_mount_id is None:
            raise CgroupIdentityAcquisitionError(
                f"Could not resolve mount_id for path {path} in {mountinfo_path}"
            )
        if enforce_cgroup2 and matched_fstype != "cgroup2":
            raise CgroupIdentityAcquisitionError(
                f"Path {path} is mounted on filesystem type {matched_fstype!r}, expected 'cgroup2'"
            )
        mount_id = best_mount_id
    except CgroupIdentityAcquisitionError:
        raise
    except Exception as exc:
        raise CgroupIdentityAcquisitionError(
            f"Failed to parse mountinfo at {mountinfo_path}: {exc}"
        ) from exc

    # 4. Generate or validate 128-bit nonce
    if nonce is None:
        cgroup_nonce = generate_cgroup_nonce()
    else:
        if not isinstance(nonce, str) or not nonce.strip():
            raise LedgerIntegrityError(f"Invalid cgroup_nonce: must be non-empty string, got {nonce!r}")
        cgroup_nonce = nonce.strip()

    return CgroupIdentity(
        cgroup_ino=cgroup_ino,
        cgroup_boot_id=boot_id,
        cgroup_mount_id=mount_id,
        cgroup_nonce=cgroup_nonce,
        cgroup_dev=cgroup_dev,
    )


def _utc_now_iso() -> str:
    """Return ISO 8601 UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat()


def _row_to_run_record(row: sqlite3.Row) -> BenchmarkRunRecord:
    """Map sqlite3.Row to immutable BenchmarkRunRecord."""
    return BenchmarkRunRecord(
        manifest_id=str(row["manifest_id"]),
        manifest_content_digest=str(row["manifest_content_digest"]),
        git_head=str(row["git_head"]),
        protocol_sha256=str(row["protocol_sha256"]),
        created_at_utc=str(row["created_at_utc"]),
        status=str(row["status"]),
    )


def _row_to_case_record(row: sqlite3.Row) -> CaseRecord:
    """Map sqlite3.Row to immutable CaseRecord."""
    keys = row.keys()
    return CaseRecord(
        manifest_id=str(row["manifest_id"]),
        case_id=str(row["case_id"]),
        fixture_id=str(row["fixture_id"]),
        algorithm=str(row["algorithm"]),
        run_type=str(row["run_type"]),
        repeat_index=int(row["repeat_index"]),
        seed=int(row["seed"]) if row["seed"] is not None else None,
        status=str(row["status"]),
        c1_duration_ns=int(row["c1_duration_ns"]) if row["c1_duration_ns"] is not None else None,
        c4_duration_ns=int(row["c4_duration_ns"]) if row["c4_duration_ns"] is not None else None,
        c5_duration_ns=int(row["c5_duration_ns"]) if row["c5_duration_ns"] is not None else None,
        dynamic_wall_s=float(row["dynamic_wall_s"]) if row["dynamic_wall_s"] is not None else None,
        proc_wall_s=float(row["proc_wall_s"]) if row["proc_wall_s"] is not None else None,
        rss_peak_bytes=int(row["rss_peak_bytes"]) if row["rss_peak_bytes"] is not None else None,
        termination_reason=str(row["termination_reason"]) if row["termination_reason"] is not None else None,
        resource_violation=str(row["resource_violation"]) if row["resource_violation"] is not None else None,
        oom_delta=int(row["oom_delta"]) if row["oom_delta"] is not None else None,
        oom_kill_delta=int(row["oom_kill_delta"]) if row["oom_kill_delta"] is not None else None,
        makespan=int(row["makespan"]) if row["makespan"] is not None else None,
        is_feasible=int(row["is_feasible"]) if row["is_feasible"] is not None else None,
        error_message=str(row["error_message"]) if row["error_message"] is not None else None,
        started_at_utc=str(row["started_at_utc"]) if row["started_at_utc"] is not None else None,
        completed_at_utc=str(row["completed_at_utc"]) if row["completed_at_utc"] is not None else None,
        spawn_intent_committed=int(row["spawn_intent_committed"]) if "spawn_intent_committed" in keys and row["spawn_intent_committed"] is not None else 0,
        t_spawn_intent_utc=str(row["t_spawn_intent_utc"]) if "t_spawn_intent_utc" in keys and row["t_spawn_intent_utc"] is not None else None,
        admitted_at_utc=str(row["admitted_at_utc"]) if "admitted_at_utc" in keys and row["admitted_at_utc"] is not None else None,
        cgroup_ino=int(row["cgroup_ino"]) if "cgroup_ino" in keys and row["cgroup_ino"] is not None else None,
        cgroup_boot_id=str(row["cgroup_boot_id"]) if "cgroup_boot_id" in keys and row["cgroup_boot_id"] is not None else None,
        cgroup_mount_id=int(row["cgroup_mount_id"]) if "cgroup_mount_id" in keys and row["cgroup_mount_id"] is not None else None,
        cgroup_nonce=str(row["cgroup_nonce"]) if "cgroup_nonce" in keys and row["cgroup_nonce"] is not None else None,
    )


def _row_to_consumed_auth_record(row: sqlite3.Row) -> ConsumedAuthorizationRecord:
    """Map sqlite3.Row to immutable ConsumedAuthorizationRecord."""
    return ConsumedAuthorizationRecord(
        token_signature=str(row["token_signature"]),
        execution_id=str(row["execution_id"]),
        manifest_id=str(row["manifest_id"]),
        case_id=str(row["case_id"]),
        consumed_at_utc=str(row["consumed_at_utc"]),
    )


def _row_to_cleanup_proof_record(row: sqlite3.Row) -> CleanupProofRecord:
    """Map sqlite3.Row to immutable CleanupProofRecord."""
    return CleanupProofRecord(
        proof_id=str(row["proof_id"]),
        manifest_id=str(row["manifest_id"]),
        case_id=str(row["case_id"]),
        cgroup_object_id=int(row["cgroup_object_id"]),
        boot_id=str(row["boot_id"]),
        mount_id=int(row["mount_id"]),
        cgroup_path=str(row["cgroup_path"]),
        primary_pid=int(row["primary_pid"]),
        primary_starttime=int(row["primary_starttime"]),
        authority_type=str(row["authority_type"]),
        verified_at_utc=str(row["verified_at_utc"]),
        proof_signature=str(row["proof_signature"]),
        created_at_utc=str(row["created_at_utc"]),
    )


def _row_to_consumed_cleanup_record(row: sqlite3.Row) -> ConsumedCleanupRecord:
    """Map sqlite3.Row to immutable ConsumedCleanupRecord."""
    return ConsumedCleanupRecord(
        proof_id=str(row["proof_id"]),
        manifest_id=str(row["manifest_id"]),
        case_id=str(row["case_id"]),
        consumed_at_utc=str(row["consumed_at_utc"]),
        recovery_execution_id=str(row["recovery_execution_id"]),
    )


# --- C5.2 Cleanup Proof Schema Validation (DEC-0023 §4, Addendum §9) ---

# Column specifications: name -> (declared type, notnull, primary-key position)
_LEGACY_C1_CLEANUP_PROOFS_COLUMN_SPEC: dict[str, tuple[str, int, int]] = {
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
}

_CANONICAL_CLEANUP_PROOFS_COLUMN_SPEC: dict[str, tuple[str, int, int]] = {
    **_LEGACY_C1_CLEANUP_PROOFS_COLUMN_SPEC,
    "proof_payload": ("TEXT", 1, 0),
}

_CONSUMED_CLEANUPS_COLUMN_SPEC: dict[str, tuple[str, int, int]] = {
    "proof_id": ("TEXT", 1, 1),
    "manifest_id": ("TEXT", 1, 0),
    "case_id": ("TEXT", 1, 0),
    "consumed_at_utc": ("TEXT", 1, 0),
    "recovery_execution_id": ("TEXT", 1, 0),
}

_AUTHORITY_TYPE_CHECK_FRAGMENT: str = (
    "check(authority_typein('isolated_service_uid','namespaced_daemon','human_audited_manual'))"
)

# trigger name -> (table, compacted lowercase event clause)
_REQUIRED_IMMUTABILITY_TRIGGERS: dict[str, tuple[str, str]] = {
    "trg_cleanup_proofs_no_update": ("cleanup_proofs", "beforeupdateoncleanup_proofs"),
    "trg_cleanup_proofs_no_delete": ("cleanup_proofs", "beforedeleteoncleanup_proofs"),
    "trg_consumed_cleanups_no_update": ("consumed_cleanups", "beforeupdateonconsumed_cleanups"),
    "trg_consumed_cleanups_no_delete": ("consumed_cleanups", "beforedeleteonconsumed_cleanups"),
}

assert set(_LEGACY_C1_CLEANUP_PROOFS_COLUMN_SPEC) == LEGACY_C1_CLEANUP_PROOFS_COLUMNS
assert set(_CANONICAL_CLEANUP_PROOFS_COLUMN_SPEC) == MIGRATED_C5_2_CLEANUP_PROOFS_COLUMNS


def _compact_sql(sql: str | None) -> str:
    """Lowercase SQL text with all whitespace removed, for structural fragment checks."""
    return "".join((sql or "").split()).lower()


def _table_columns(cursor: sqlite3.Cursor, table: str) -> dict[str, tuple[str, int, int, Any]]:
    cursor.execute(f"PRAGMA table_info({table});")
    return {
        str(row[1]): (str(row[2]).upper(), int(row[3]), int(row[5]), row[4])
        for row in cursor.fetchall()
    }


def _require_columns(
    table: str,
    actual: Mapping[str, tuple[str, int, int, Any]],
    expected: Mapping[str, tuple[str, int, int]],
) -> None:
    if set(actual) != set(expected):
        raise IncompatibleSchemaError(
            f"Schema column mismatch for {table!r}: missing={sorted(set(expected) - set(actual))}, "
            f"extra={sorted(set(actual) - set(expected))}"
        )
    for name, spec in expected.items():
        act_type, act_notnull, act_pk, act_default = actual[name]
        if (act_type, act_notnull, act_pk) != spec:
            raise IncompatibleSchemaError(
                f"Column {table}.{name} mismatch: expected (type, notnull, pk)={spec}, "
                f"got {(act_type, act_notnull, act_pk)}"
            )
        if act_default is not None:
            raise IncompatibleSchemaError(
                f"Column {table}.{name} declares DEFAULT {act_default!r}; defaults are forbidden."
            )


def _unique_indexes(cursor: sqlite3.Cursor, table: str) -> dict[tuple[str, ...], str]:
    """Map the column tuple of every full UNIQUE index on table to its origin ('pk', 'u', 'c')."""
    cursor.execute(f"PRAGMA index_list({table});")
    found: dict[tuple[str, ...], str] = {}
    for idx in cursor.fetchall():
        if not int(idx[2]):
            continue
        if int(idx[4]):
            raise IncompatibleSchemaError(f"Partial UNIQUE index {idx[1]!r} on {table!r} is forbidden.")
        cursor.execute(f"PRAGMA index_info({idx[1]});")
        found[tuple(str(c[2]) for c in cursor.fetchall())] = str(idx[3])
    return found


def _foreign_keys(cursor: sqlite3.Cursor, table: str) -> set[tuple[str, tuple[tuple[str, str], ...], str]]:
    """Return {(referenced table, ((from, to), ...), ON DELETE action)} for table."""
    cursor.execute(f"PRAGMA foreign_key_list({table});")
    groups: dict[int, list[Any]] = {}
    for fk in cursor.fetchall():
        groups.setdefault(int(fk[0]), []).append(fk)
    result: set[tuple[str, tuple[tuple[str, str], ...], str]] = set()
    for rows in groups.values():
        rows.sort(key=lambda r: int(r[1]))
        result.add((
            str(rows[0][2]),
            tuple((str(r[3]), str(r[4])) for r in rows),
            str(rows[0][6]).upper(),
        ))
    return result


def _require_triggers(cursor: sqlite3.Cursor, table: str) -> None:
    for name, (trg_table, event) in _REQUIRED_IMMUTABILITY_TRIGGERS.items():
        if trg_table != table:
            continue
        cursor.execute(
            "SELECT tbl_name, sql FROM sqlite_master WHERE type = 'trigger' AND name = ?;",
            (name,),
        )
        row = cursor.fetchone()
        sql = _compact_sql(row[1]) if row is not None else ""
        if row is None or row[0] != table or event not in sql or "raise(abort" not in sql:
            raise IncompatibleSchemaError(
                f"Required immutability trigger {name!r} on {table!r} is missing or malformed."
            )


def _validate_cleanup_proofs_structure(
    cursor: sqlite3.Cursor,
    expected: Mapping[str, tuple[str, int, int]],
) -> None:
    _require_columns("cleanup_proofs", _table_columns(cursor, "cleanup_proofs"), expected)

    if _unique_indexes(cursor, "cleanup_proofs") != {("proof_id",): "pk", ("proof_signature",): "u"}:
        raise IncompatibleSchemaError(
            "cleanup_proofs must have exactly PRIMARY KEY(proof_id) and UNIQUE(proof_signature)."
        )

    cursor.execute("PRAGMA index_info(idx_cleanup_proofs_case);")
    if [str(c[2]) for c in cursor.fetchall()] != ["manifest_id", "case_id"]:
        raise IncompatibleSchemaError("Index idx_cleanup_proofs_case(manifest_id, case_id) is missing.")

    expected_fks = {(
        "case_records",
        (("manifest_id", "manifest_id"), ("case_id", "case_id")),
        "RESTRICT",
    )}
    if _foreign_keys(cursor, "cleanup_proofs") != expected_fks:
        raise IncompatibleSchemaError(
            "cleanup_proofs must have exactly FOREIGN KEY (manifest_id, case_id) REFERENCES "
            "case_records ON DELETE RESTRICT."
        )

    cursor.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'cleanup_proofs';")
    row = cursor.fetchone()
    if row is None or _AUTHORITY_TYPE_CHECK_FRAGMENT not in _compact_sql(row[0]):
        raise IncompatibleSchemaError("cleanup_proofs.authority_type CHECK constraint is missing or altered.")

    _require_triggers(cursor, "cleanup_proofs")


def _validate_consumed_cleanups_structure(cursor: sqlite3.Cursor) -> None:
    columns = _table_columns(cursor, "consumed_cleanups")
    if not columns:
        raise IncompatibleSchemaError("Table 'consumed_cleanups' does not exist.")
    _require_columns("consumed_cleanups", columns, _CONSUMED_CLEANUPS_COLUMN_SPEC)

    expected_unique = {
        ("proof_id",): "pk",
        ("recovery_execution_id",): "u",
        ("manifest_id", "case_id"): "c",
    }
    if _unique_indexes(cursor, "consumed_cleanups") != expected_unique:
        raise IncompatibleSchemaError(
            "consumed_cleanups must have exactly PRIMARY KEY(proof_id), UNIQUE(recovery_execution_id) "
            "and UNIQUE INDEX uq_consumed_cleanups_case(manifest_id, case_id)."
        )

    expected_fks = {
        ("cleanup_proofs", (("proof_id", "proof_id"),), "RESTRICT"),
        ("case_records", (("manifest_id", "manifest_id"), ("case_id", "case_id")), "RESTRICT"),
    }
    if _foreign_keys(cursor, "consumed_cleanups") != expected_fks:
        raise IncompatibleSchemaError("consumed_cleanups foreign keys are missing or altered.")

    _require_triggers(cursor, "consumed_cleanups")


def classify_cleanup_proofs_schema(cursor: sqlite3.Cursor) -> str:
    """Classify the cleanup proof schema as ABSENT, LEGACY_C1 or CANONICAL_C5_2.

    Every recognised schema is validated structurally (columns, types, NOT NULL, defaults,
    keys, indexes, foreign keys, CHECK constraint and immutability triggers) together with
    `consumed_cleanups`. Unknown, partial or malformed schemas raise IncompatibleSchemaError.
    """
    columns = set(_table_columns(cursor, "cleanup_proofs"))
    if not columns:
        if _table_columns(cursor, "consumed_cleanups"):
            raise IncompatibleSchemaError(
                "Malformed schema: 'consumed_cleanups' exists without 'cleanup_proofs'."
            )
        return CLEANUP_SCHEMA_ABSENT

    if columns == LEGACY_C1_CLEANUP_PROOFS_COLUMNS:
        _validate_cleanup_proofs_structure(cursor, _LEGACY_C1_CLEANUP_PROOFS_COLUMN_SPEC)
        _validate_consumed_cleanups_structure(cursor)
        return CLEANUP_SCHEMA_LEGACY_C1

    if columns == MIGRATED_C5_2_CLEANUP_PROOFS_COLUMNS:
        _validate_cleanup_proofs_structure(cursor, _CANONICAL_CLEANUP_PROOFS_COLUMN_SPEC)
        verify_sqlite_schema_compatibility(cursor, "cleanup_proofs")
        _validate_consumed_cleanups_structure(cursor)
        return CLEANUP_SCHEMA_CANONICAL_C5_2

    raise IncompatibleSchemaError(
        f"Unknown or partial cleanup_proofs schema with columns {sorted(columns)}; "
        "only the legacy C1 (13-column) and canonical C5.2 (14-column) schemas are recognised."
    )


def verify_canonical_cleanup_schema(cursor: sqlite3.Cursor) -> None:
    """Fail closed unless cleanup_proofs/consumed_cleanups match the canonical C5.2 schema."""
    kind = classify_cleanup_proofs_schema(cursor)
    if kind != CLEANUP_SCHEMA_CANONICAL_C5_2:
        raise IncompatibleSchemaError(
            f"cleanup_proofs schema is {kind}; C5.1 proofs may only be persisted into or read from "
            "the canonical C5.2 schema containing 'proof_payload TEXT NOT NULL'."
        )


def cleanup_proof_relational_row(proof: TrustedCleanupProofV1) -> dict[str, Any]:
    """Return the canonical 14-column row for a C5.1 proof, verified bidirectionally.

    The row is derived from the signed payload and then reconstructed back through
    TrustedCleanupProofV1.from_relational_row; any divergence fails closed. This helper only
    serializes. It performs no signature validation and authorizes nothing.
    """
    if not isinstance(proof, TrustedCleanupProofV1):
        raise IncompatibleSchemaError(
            f"Only C5.1 TrustedCleanupProofV1 proofs can be persisted, got {type(proof).__name__}."
        )
    row = proof.to_relational_row(schema_version="C5.2")
    if set(row) != MIGRATED_C5_2_CLEANUP_PROOFS_COLUMNS:
        raise IncompatibleSchemaError(f"Proof row does not match the C5.2 column set: {sorted(row)}")
    rebuilt = TrustedCleanupProofV1.from_relational_row(row)
    if rebuilt.to_json() != row["proof_payload"]:
        raise ProofBindingMismatchError("Proof payload does not round-trip to its canonical serialization.")
    return row


def trusted_cleanup_proof_from_row(
    row: Mapping[str, Any] | sqlite3.Row,
    *,
    key_store: SyntheticKeyStore,
) -> TrustedCleanupProofV1:
    """Reconstruct a persisted C5.1 proof, enforcing row/payload consistency (Addendum §9.3).

    The signing key must pass the C5.1 key lifecycle and authority checks (authorize_persisted_proof_key)
    and the Ed25519 signature is always re-verified against key_store; an unverified or
    unauthorized proof is never returned. Raises ProofKeyError when key_store is not a
    SyntheticKeyStore, lacks the signing key or the key is not allowed for the proof's authority_type,
    ProofRevokedKeyError for revoked keys, ProofExpiredKeyError for EXPIRED keys or when the
    attestation or the trusted UTC clock lies outside not_before_utc/not_after_utc,
    IncompatibleSchemaError for rows without the canonical 14 columns, ProofSchemaError for
    malformed payloads, ProofBindingMismatchError when any relational column or the stored text
    diverges from the canonical signed payload, and ProofSignatureError when the persisted
    signature fails re-verification. No nonce is consumed and nothing is authorized.
    """
    _require_verification_key_store(key_store)
    data = dict(zip(row.keys(), tuple(row))) if isinstance(row, sqlite3.Row) else dict(row)
    if set(data) != MIGRATED_C5_2_CLEANUP_PROOFS_COLUMNS:
        raise IncompatibleSchemaError(
            f"Persisted proof row does not have the canonical C5.2 columns: {sorted(data)}"
        )
    payload_text = data["proof_payload"]
    if not isinstance(payload_text, str):
        raise ProofSchemaError(f"proof_payload must be TEXT, got {type(payload_text).__name__}.")
    try:
        proof = TrustedCleanupProofV1.from_relational_row(data)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ProofSchemaError(f"Malformed persisted proof_payload: {exc!r}") from exc

    if proof.to_json() != payload_text:
        raise ProofBindingMismatchError(
            "Persisted proof_payload is not the exact RFC 8785 canonical serialization of the signed proof."
        )

    pub_key = authorize_persisted_proof_key(proof, key_store=key_store)
    try:
        pub_key.verify(bytes.fromhex(proof.proof_signature), proof.payload.to_canonical_bytes())
    except InvalidSignature as exc:
        raise ProofSignatureError("Persisted proof signature failed Ed25519 re-verification.") from exc
    return proof


def _require_verification_key_store(key_store: Any) -> None:
    """Fail closed unless a public-key SyntheticKeyStore is supplied as verification authority."""
    if not isinstance(key_store, SyntheticKeyStore):
        raise ProofKeyError(
            "Persisted proof retrieval requires a SyntheticKeyStore of public keys as verification "
            f"authority, got {type(key_store).__name__}; unverified proofs are never returned."
        )


# --- SQLite Ledger Implementation ---


class BenchmarkLedger:
    """SQLite Ledger engine for Track 4 benchmark runs.

    Manages relational schema, transaction isolation, monotonic state transitions,
    and safe data-layer crash recovery.
    """

    def __init__(
        self,
        db_path: Path | str,
        auto_initialize: bool = True,
    ) -> None:
        """Initialize ledger pointing to SQLite database path.

        Args:
            db_path: Path to the SQLite database file.
            auto_initialize: If True, automatically creates schema tables on init.
        """
        self._db_path = Path(db_path).resolve()
        if auto_initialize:
            self.initialize_schema()

    @property
    def db_path(self) -> Path:
        """Absolute Path to the underlying SQLite database."""
        return self._db_path

    def _open_connection(self) -> sqlite3.Connection:
        """Open a raw SQLite connection and configure authoritative pragmas.

        Connection Pragma Lifecycle:
        - Applied immediately upon opening every connection before any SQL query.
        - isolation_level=None enables explicit autocommit mode so transaction boundaries
          (BEGIN IMMEDIATE / COMMIT / ROLLBACK) are strictly controlled in code.
        """
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            conn = sqlite3.connect(
                str(self._db_path),
                timeout=60.0,
                isolation_level=None,
                check_same_thread=False,
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = FULL;")
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA busy_timeout = 60000;")
            return conn
        except sqlite3.OperationalError as exc:
            msg = str(exc).lower()
            if "locked" in msg or "busy" in msg:
                raise LedgerLockTimeoutError(f"Database lock acquisition failed: {exc}") from exc
            raise BenchmarkLedgerError(f"Failed to open database at {self._db_path}: {exc}") from exc

    @contextmanager
    def _transaction(self, immediate: bool = True) -> Iterator[sqlite3.Cursor]:
        """Context manager managing an explicit SQLite transaction boundary.

        Enforces atomic commit/rollback:
        - Issues 'BEGIN IMMEDIATE;' to acquire exclusive write lock immediately.
        - Commits on normal block exit.
        - Executes 'ROLLBACK;' on any exception before re-raising.
        - Closes the connection on exit.
        """
        conn = self._open_connection()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute("BEGIN IMMEDIATE;" if immediate else "BEGIN;")
            except sqlite3.OperationalError as exc:
                msg = str(exc).lower()
                if "locked" in msg or "busy" in msg:
                    raise LedgerLockTimeoutError(f"Failed to acquire transaction lock: {exc}") from exc
                raise BenchmarkLedgerError(f"Transaction initialization failed: {exc}") from exc

            try:
                yield cursor
                cursor.execute("COMMIT;")
            except Exception:
                try:
                    cursor.execute("ROLLBACK;")
                except Exception:
                    pass
                raise
        finally:
            conn.close()

    def initialize_schema(self) -> None:
        """Create schema tables and indexes if not exist, and migrate columns if needed.

        cleanup_proofs is created with the canonical C5.2 14-column schema. An existing legacy
        C1 (13-column) table is left untouched: this production ledger provides no migration
        path (H2-A), so C5.1 proofs cannot be persisted into it. Upgrading a persistent ledger
        requires an explicit, versioned, independently audited migration plan (Addendum §9).
        Unknown, partial or malformed cleanup schemas raise IncompatibleSchemaError and the
        transaction is rolled back without mutation.
        """
        with self._transaction(immediate=True) as cursor:
            existing = set(_table_columns(cursor, "cleanup_proofs"))
            if existing and existing not in (
                LEGACY_C1_CLEANUP_PROOFS_COLUMNS,
                MIGRATED_C5_2_CLEANUP_PROOFS_COLUMNS,
            ):
                raise IncompatibleSchemaError(
                    f"Unknown or partial cleanup_proofs schema with columns {sorted(existing)}."
                )
            self._create_schema(cursor)
            classify_cleanup_proofs_schema(cursor)

    def get_trusted_cleanup_proof(
        self,
        proof_id: str,
        *,
        key_store: SyntheticKeyStore,
    ) -> TrustedCleanupProofV1 | None:
        """Read a persisted C5.1 proof with row/payload consistency and signature checks (read-only).

        key_store is mandatory: ProofKeyError is raised before any database access when it is not a
        SyntheticKeyStore. The signing key must pass the C5.1 lifecycle and authority checks
        (REVOKED/EXPIRED status, not_before_utc/not_after_utc, allowed_authority_types) and the
        persisted Ed25519 signature is always re-verified. Returns None when proof_id is absent.
        Reading a proof consumes no nonce and never authorizes recovery.
        """
        _require_verification_key_store(key_store)
        if not isinstance(proof_id, str) or not proof_id.strip():
            return None
        with self._transaction(immediate=False) as cursor:
            verify_canonical_cleanup_schema(cursor)
            cursor.execute("SELECT * FROM cleanup_proofs WHERE proof_id = ?;", (proof_id.strip(),))
            row = cursor.fetchone()
            return trusted_cleanup_proof_from_row(row, key_store=key_store) if row is not None else None

    def _create_schema(self, cursor: sqlite3.Cursor) -> None:
        """Create all ledger tables, indexes and triggers inside the caller's transaction."""
        cursor.execute(BENCHMARK_RUNS_TABLE_DDL)
        cursor.execute(CASE_RECORDS_TABLE_DDL)
        cursor.execute(CONSUMED_AUTHORIZATIONS_TABLE_DDL)
        cursor.execute(CONSUMED_AUTHORIZATIONS_INDEX_DDL)
        cursor.execute(CLEANUP_PROOFS_TABLE_DDL)
        cursor.execute(CLEANUP_PROOFS_INDEX_DDL)
        cursor.execute(CONSUMED_CLEANUPS_TABLE_DDL)
        cursor.execute(CONSUMED_CLEANUPS_INDEX_DDL)

        # Relational-level immutability triggers (Codex Medium Finding 1)
        cursor.execute(TRG_CLEANUP_PROOFS_NO_UPDATE)
        cursor.execute(TRG_CLEANUP_PROOFS_NO_DELETE)
        cursor.execute(TRG_CONSUMED_CLEANUPS_NO_UPDATE)
        cursor.execute(TRG_CONSUMED_CLEANUPS_NO_DELETE)

        # Ensure backward-compatible column migration on case_records if opened on older database
        cursor.execute("PRAGMA table_info(case_records);")
        existing_cols = {row["name"] for row in cursor.fetchall()}
        if "spawn_intent_committed" not in existing_cols:
            cursor.execute(
                "ALTER TABLE case_records ADD COLUMN spawn_intent_committed INTEGER DEFAULT 0 CHECK(spawn_intent_committed IN (0, 1));"
            )
        if "t_spawn_intent_utc" not in existing_cols:
            cursor.execute("ALTER TABLE case_records ADD COLUMN t_spawn_intent_utc TEXT;")
        if "admitted_at_utc" not in existing_cols:
            cursor.execute("ALTER TABLE case_records ADD COLUMN admitted_at_utc TEXT;")
        if "cgroup_ino" not in existing_cols:
            cursor.execute("ALTER TABLE case_records ADD COLUMN cgroup_ino INTEGER;")
        if "cgroup_boot_id" not in existing_cols:
            cursor.execute("ALTER TABLE case_records ADD COLUMN cgroup_boot_id TEXT;")
        if "cgroup_mount_id" not in existing_cols:
            cursor.execute("ALTER TABLE case_records ADD COLUMN cgroup_mount_id INTEGER;")
        if "cgroup_nonce" not in existing_cols:
            cursor.execute("ALTER TABLE case_records ADD COLUMN cgroup_nonce TEXT;")

    def register_run(
        self,
        manifest: RunManifest | Mapping[str, Any],
    ) -> BenchmarkRunRecord:
        """Register a new benchmark run and populate all cases as PENDING.

        Atomically:
        1. Validates manifest cryptographic content digest.
        2. Checks if manifest_id already exists in `benchmark_runs`:
           - If it exists with matching digest, returns existing record idempotently.
           - If it exists with conflicting digest, raises ManifestMismatchError.
        3. Inserts benchmark_runs row with status 'INITIALIZED'.
        4. Inserts all manifest cases into case_records with status 'PENDING'.
        5. Updates benchmark_runs status to 'RUNNING'.

        Args:
            manifest: A verified RunManifest instance or canonical manifest dictionary.

        Returns:
            BenchmarkRunRecord of the registered run.

        Raises:
            ManifestMismatchError: If manifest digest or git head conflicts with recorded values.
            DuplicateCaseError: If manifest contains duplicate case_ids.
            LedgerIntegrityError: On invalid schema types or constraint breaches.
        """
        # 1. Extract and validate manifest components
        if isinstance(manifest, RunManifest):
            manifest_id = manifest.manifest_id
            content_digest = manifest.manifest_content_digest
            git_head = manifest.git_head
            protocol_sha256 = manifest.protocol_sha256
            created_at_utc = manifest.created_at_utc
            cases = list(manifest.cases)

            # Recompute content digest to ensure integrity
            expected_digest = compute_canonical_content_digest(manifest.canonical_payload_dict())
            if content_digest != expected_digest:
                raise ManifestMismatchError(
                    f"Manifest content digest mismatch: declared {content_digest!r}, computed {expected_digest!r}"
                )
        elif isinstance(manifest, Mapping):
            manifest_id = str(manifest.get("manifest_id") or "")
            content_digest = str(manifest.get("manifest_content_digest") or "")
            git_head = str(manifest.get("git_head") or "")
            protocol_sha256 = str(manifest.get("protocol_sha256") or "")
            created_at_utc = str(manifest.get("created_at_utc") or _utc_now_iso())
            raw_cases = manifest.get("cases") or []
            cases = []
            for c in raw_cases:
                if isinstance(c, RunCaseDescriptor):
                    cases.append(c)
                elif isinstance(c, Mapping):
                    cases.append(
                        RunCaseDescriptor(
                            case_id=str(c["case_id"]),
                            fixture_id=str(c["fixture_id"]),
                            fixture_sha256=str(c.get("fixture_sha256") or "0" * 64),
                            algorithm=str(c["algorithm"]),
                            run_type=str(c["run_type"]),
                            repeat_index=int(c["repeat_index"]),
                            seed=int(c["seed"]) if c.get("seed") is not None else None,
                            timeout_seconds=int(c.get("timeout_seconds", 30)),
                        )
                    )
                else:
                    raise LedgerIntegrityError(f"Unsupported case descriptor type: {type(c).__name__}")
        else:
            raise LedgerIntegrityError(f"Unsupported manifest type: {type(manifest).__name__}")

        if not manifest_id or not content_digest or not git_head or not protocol_sha256:
            raise LedgerIntegrityError("Manifest must contain non-empty manifest_id, content_digest, git_head, protocol_sha256")

        # 2. Check duplicate case_ids within the manifest itself
        seen_case_ids: set[str] = set()
        for c in cases:
            if c.case_id in seen_case_ids:
                raise DuplicateCaseError(f"Manifest contains duplicate case_id: {c.case_id!r}")
            seen_case_ids.add(c.case_id)

        # 3. Atomic Database Insertion
        with self._transaction(immediate=True) as cursor:
            cursor.execute(
                "SELECT manifest_id, manifest_content_digest, git_head, protocol_sha256, created_at_utc, status "
                "FROM benchmark_runs WHERE manifest_id = ?;",
                (manifest_id,),
            )
            existing_run = cursor.fetchone()

            if existing_run is not None:
                recorded_digest = str(existing_run["manifest_content_digest"])
                if recorded_digest != content_digest:
                    raise ManifestMismatchError(
                        f"Database already contains run {manifest_id!r} with different digest: "
                        f"recorded {recorded_digest!r}, incoming {content_digest!r}"
                    )
                recorded_git = str(existing_run["git_head"])
                if recorded_git != git_head:
                    raise ManifestMismatchError(
                        f"Database already contains run {manifest_id!r} with different git_head: "
                        f"recorded {recorded_git!r}, incoming {git_head!r}"
                    )
                # Idempotent return
                return _row_to_run_record(existing_run)

            # Insert new benchmark_runs row
            cursor.execute(
                "INSERT INTO benchmark_runs (manifest_id, manifest_content_digest, git_head, protocol_sha256, created_at_utc, status) "
                "VALUES (?, ?, ?, ?, ?, 'INITIALIZED');",
                (manifest_id, content_digest, git_head, protocol_sha256, created_at_utc),
            )

            # Insert all cases as PENDING
            case_insert_rows = [
                (
                    manifest_id,
                    c.case_id,
                    c.fixture_id,
                    c.algorithm,
                    c.run_type,
                    c.repeat_index,
                    c.seed,
                    "PENDING",
                )
                for c in cases
            ]

            cursor.executemany(
                "INSERT INTO case_records (manifest_id, case_id, fixture_id, algorithm, run_type, repeat_index, seed, status) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
                case_insert_rows,
            )

            # Transition run to RUNNING
            cursor.execute(
                "UPDATE benchmark_runs SET status = 'RUNNING' WHERE manifest_id = ?;",
                (manifest_id,),
            )

            cursor.execute(
                "SELECT manifest_id, manifest_content_digest, git_head, protocol_sha256, created_at_utc, status "
                "FROM benchmark_runs WHERE manifest_id = ?;",
                (manifest_id,),
            )
            created_run = cursor.fetchone()
            assert created_run is not None
            return _row_to_run_record(created_run)

    def verify_manifest_digest(
        self,
        manifest: RunManifest | Mapping[str, Any],
    ) -> bool:
        """Verify that an active manifest's digest matches the recorded ledger digest.

        Fails closed with ManifestMismatchError if not matching or run does not exist.
        """
        if isinstance(manifest, RunManifest):
            manifest_id = manifest.manifest_id
            content_digest = manifest.manifest_content_digest
            expected_digest = compute_canonical_content_digest(manifest.canonical_payload_dict())
            if content_digest != expected_digest:
                raise ManifestMismatchError(
                    f"Manifest self-check failed: declared {content_digest!r} != computed {expected_digest!r}"
                )
        else:
            manifest_id = str(manifest.get("manifest_id") or "")
            content_digest = str(manifest.get("manifest_content_digest") or "")

        run_rec = self.get_run_record(manifest_id)
        if run_rec is None:
            raise ManifestMismatchError(f"No run found in ledger for manifest_id {manifest_id!r}")

        if run_rec.manifest_content_digest != content_digest:
            raise ManifestMismatchError(
                f"Ledger digest mismatch for {manifest_id!r}: recorded {run_rec.manifest_content_digest!r}, "
                f"manifest {content_digest!r}"
            )

        return True

    def get_run_record(self, manifest_id: str) -> BenchmarkRunRecord | None:
        """Retrieve the BenchmarkRunRecord for manifest_id, or None if not found."""
        with self._transaction(immediate=False) as cursor:
            cursor.execute(
                "SELECT manifest_id, manifest_content_digest, git_head, protocol_sha256, created_at_utc, status "
                "FROM benchmark_runs WHERE manifest_id = ?;",
                (manifest_id,),
            )
            row = cursor.fetchone()
            return _row_to_run_record(row) if row is not None else None

    def get_case_record(self, manifest_id: str, case_id: str) -> CaseRecord | None:
        """Retrieve a single CaseRecord by (manifest_id, case_id), or None if not found."""
        with self._transaction(immediate=False) as cursor:
            cursor.execute(
                "SELECT * FROM case_records WHERE manifest_id = ? AND case_id = ?;",
                (manifest_id, case_id),
            )
            row = cursor.fetchone()
            return _row_to_case_record(row) if row is not None else None

    def list_case_records(
        self,
        manifest_id: str,
        status: str | None = None,
    ) -> tuple[CaseRecord, ...]:
        """List case records for a manifest run, optionally filtered by status."""
        with self._transaction(immediate=False) as cursor:
            if status is not None:
                cursor.execute(
                    "SELECT * FROM case_records WHERE manifest_id = ? AND status = ? ORDER BY rowid ASC;",
                    (manifest_id, status),
                )
            else:
                cursor.execute(
                    "SELECT * FROM case_records WHERE manifest_id = ? ORDER BY rowid ASC;",
                    (manifest_id,),
                )
            rows = cursor.fetchall()
            return tuple(_row_to_case_record(r) for r in rows)

    def claim_case(self, manifest_id: str, case_id: str) -> CaseRecord:
        """Atomically transition a case from PENDING to RUNNING.

        Preconditions:
        - Case must exist.
        - Case status must be strictly PENDING.

        Raises:
            CaseNotFoundError: If (manifest_id, case_id) does not exist.
            TerminalStateImmutableError: If case is already in a terminal state.
            InvalidStateTransitionError: If case is already RUNNING.
        """
        now_utc = _utc_now_iso()
        with self._transaction(immediate=True) as cursor:
            cursor.execute(
                "SELECT * FROM case_records WHERE manifest_id = ? AND case_id = ?;",
                (manifest_id, case_id),
            )
            row = cursor.fetchone()
            if row is None:
                raise CaseNotFoundError(f"Case {case_id!r} not found in run {manifest_id!r}")

            current_status = str(row["status"])
            if current_status in TERMINAL_CASE_STATUSES:
                raise TerminalStateImmutableError(
                    f"Cannot claim case {case_id!r}: already in terminal state {current_status!r}"
                )
            if current_status == "RUNNING":
                raise InvalidStateTransitionError(
                    f"Cannot claim case {case_id!r}: already in RUNNING state (started at {row['started_at_utc']})"
                )
            if current_status != "PENDING":
                raise InvalidStateTransitionError(
                    f"Cannot claim case {case_id!r}: unexpected current status {current_status!r}"
                )

            cursor.execute(
                "UPDATE case_records SET status = 'RUNNING', started_at_utc = ?, "
                "spawn_intent_committed = 1, t_spawn_intent_utc = ? "
                "WHERE manifest_id = ? AND case_id = ? AND status = 'PENDING';",
                (now_utc, now_utc, manifest_id, case_id),
            )

            if cursor.rowcount != 1:
                raise InvalidStateTransitionError(
                    f"Atomic claim race: rowcount was {cursor.rowcount}, expected 1"
                )

            cursor.execute(
                "SELECT * FROM case_records WHERE manifest_id = ? AND case_id = ?;",
                (manifest_id, case_id),
            )
            updated_row = cursor.fetchone()
            assert updated_row is not None
            return _row_to_case_record(updated_row)

    def claim_and_consume_case(
        self,
        manifest_id: str,
        case_id: str,
        token_signature: str,
        execution_id: str,
        *,
        cgroup_identity: CgroupIdentity | Mapping[str, Any] | None = None,
    ) -> CaseRecord:
        """Atomically claim a PENDING case to RUNNING and record authorization token consumption.

        Governing Invariant (TASK-07C.1 / BC-04 / BC-06 / NORM-01 / NORM-03):
        - A single atomic transaction:
          1. Validates inputs (non-empty strings, valid types).
          2. Verifies case exists and is strictly in PENDING state.
          3. Enforces uniqueness of token_signature (prevents token reuse/replay).
          4. Enforces uniqueness of execution_id (prevents execution ID replay).
          5. Records consumption in `consumed_authorizations` bound to (manifest_id, case_id).
          6. Transitions `case_records.status` to 'RUNNING' with started_at_utc and spawn_intent_committed = 1.
          7. If cgroup_identity is provided, durably registers the pre-spawn identity tuple.
        - Fail-closed: On any failure, all modifications roll back atomically,
          preserving the case in PENDING status with zero consumption recorded.

        Args:
            manifest_id: The manifest identifier.
            case_id: The case identifier.
            token_signature: The cryptographic signature of the authorization token.
            execution_id: The unique execution identifier.
            cgroup_identity: Optional kernel-backed cgroup identity tuple.

        Returns:
            The updated CaseRecord in RUNNING status.

        Raises:
            LedgerIntegrityError: If any argument is empty, non-string, or violates relational integrity.
            CaseNotFoundError: If (manifest_id, case_id) does not exist.
            TerminalStateImmutableError: If case is already in a terminal state.
            InvalidStateTransitionError: If case is already RUNNING or not PENDING.
            ConflictingLedgerError: If token_signature or execution_id has already been consumed.
        """
        if not isinstance(manifest_id, str) or not manifest_id.strip():
            raise LedgerIntegrityError(f"Invalid manifest_id: must be non-empty string, got {manifest_id!r}")
        if not isinstance(case_id, str) or not case_id.strip():
            raise LedgerIntegrityError(f"Invalid case_id: must be non-empty string, got {case_id!r}")
        if not isinstance(token_signature, str) or not token_signature.strip():
            raise LedgerIntegrityError(f"Invalid token_signature: must be non-empty string, got {token_signature!r}")
        if not isinstance(execution_id, str) or not execution_id.strip():
            raise LedgerIntegrityError(f"Invalid execution_id: must be non-empty string, got {execution_id!r}")

        ino: int | None = None
        boot: str | None = None
        mnt: int | None = None
        nonce: str | None = None
        if cgroup_identity is not None:
            if isinstance(cgroup_identity, CgroupIdentity):
                ino = cgroup_identity.cgroup_ino
                boot = cgroup_identity.cgroup_boot_id.strip()
                mnt = cgroup_identity.cgroup_mount_id
                nonce = cgroup_identity.cgroup_nonce.strip()
            elif isinstance(cgroup_identity, Mapping):
                ino = cgroup_identity.get("cgroup_ino")
                b_val = cgroup_identity.get("cgroup_boot_id")
                boot = b_val.strip() if isinstance(b_val, str) else None
                mnt = cgroup_identity.get("cgroup_mount_id")
                n_val = cgroup_identity.get("cgroup_nonce")
                nonce = n_val.strip() if isinstance(n_val, str) else None
            else:
                raise LedgerIntegrityError(
                    f"Invalid cgroup_identity type: expected CgroupIdentity or mapping, got {type(cgroup_identity).__name__}"
                )
            if not isinstance(ino, int) or isinstance(ino, bool) or ino <= 0:
                raise LedgerIntegrityError(f"Invalid cgroup_ino: must be positive integer, got {ino!r}")
            if not isinstance(boot, str) or not boot:
                raise LedgerIntegrityError(f"Invalid cgroup_boot_id: must be non-empty string, got {boot!r}")
            if not isinstance(mnt, int) or isinstance(mnt, bool) or mnt <= 0:
                raise LedgerIntegrityError(f"Invalid cgroup_mount_id: must be positive integer, got {mnt!r}")
            if not isinstance(nonce, str) or not nonce:
                raise LedgerIntegrityError(f"Invalid cgroup_nonce: must be non-empty string, got {nonce!r}")

        token_sig = token_signature.strip()
        exec_id = execution_id.strip()
        manifest_id_clean = manifest_id.strip()
        case_id_clean = case_id.strip()
        now_utc = _utc_now_iso()

        with self._transaction(immediate=True) as cursor:
            cursor.execute(
                "SELECT * FROM case_records WHERE manifest_id = ? AND case_id = ?;",
                (manifest_id_clean, case_id_clean),
            )
            row = cursor.fetchone()
            if row is None:
                raise CaseNotFoundError(f"Case {case_id_clean!r} not found in run {manifest_id_clean!r}")

            current_status = str(row["status"])
            if current_status in TERMINAL_CASE_STATUSES:
                raise TerminalStateImmutableError(
                    f"Cannot claim case {case_id_clean!r}: already in terminal state {current_status!r}"
                )
            if current_status == "RUNNING":
                raise InvalidStateTransitionError(
                    f"Cannot claim case {case_id_clean!r}: already in RUNNING state (started at {row['started_at_utc']})"
                )
            if current_status != "PENDING":
                raise InvalidStateTransitionError(
                    f"Cannot claim case {case_id_clean!r}: unexpected current status {current_status!r}"
                )

            cursor.execute(
                "SELECT token_signature, execution_id, manifest_id, case_id FROM consumed_authorizations "
                "WHERE token_signature = ? OR execution_id = ? LIMIT 1;",
                (token_sig, exec_id),
            )
            existing_auth = cursor.fetchone()
            if existing_auth is not None:
                if str(existing_auth["token_signature"]) == token_sig:
                    raise ConflictingLedgerError(
                        f"Authorization token signature {token_sig!r} has already been consumed "
                        f"for manifest {existing_auth['manifest_id']!r}, case {existing_auth['case_id']!r}."
                    )
                else:
                    raise ConflictingLedgerError(
                        f"Execution ID {exec_id!r} has already been consumed "
                        f"for manifest {existing_auth['manifest_id']!r}, case {existing_auth['case_id']!r}."
                    )

            try:
                cursor.execute(
                    "INSERT INTO consumed_authorizations "
                    "(token_signature, execution_id, manifest_id, case_id, consumed_at_utc) "
                    "VALUES (?, ?, ?, ?, ?);",
                    (token_sig, exec_id, manifest_id_clean, case_id_clean, now_utc),
                )
            except sqlite3.IntegrityError as exc:
                msg = str(exc).lower()
                if "unique" in msg or "primary key" in msg:
                    raise ConflictingLedgerError(
                        f"Authorization token signature {token_sig!r} or execution_id {exec_id!r} conflict: {exc}"
                    ) from exc
                if "foreign key" in msg:
                    raise LedgerIntegrityError(
                        f"Foreign key constraint violation for case ({manifest_id_clean!r}, {case_id_clean!r}): {exc}"
                    ) from exc
                raise LedgerIntegrityError(f"Ledger integrity violation: {exc}") from exc

            if cgroup_identity is not None:
                cursor.execute(
                    "UPDATE case_records SET status = 'RUNNING', started_at_utc = ?, "
                    "spawn_intent_committed = 1, t_spawn_intent_utc = ?, "
                    "cgroup_ino = ?, cgroup_boot_id = ?, cgroup_mount_id = ?, cgroup_nonce = ? "
                    "WHERE manifest_id = ? AND case_id = ? AND status = 'PENDING';",
                    (now_utc, now_utc, ino, boot, mnt, nonce, manifest_id_clean, case_id_clean),
                )
            else:
                cursor.execute(
                    "UPDATE case_records SET status = 'RUNNING', started_at_utc = ?, "
                    "spawn_intent_committed = 1, t_spawn_intent_utc = ? "
                    "WHERE manifest_id = ? AND case_id = ? AND status = 'PENDING';",
                    (now_utc, now_utc, manifest_id_clean, case_id_clean),
                )
            if cursor.rowcount != 1:
                raise InvalidStateTransitionError(
                    f"Atomic claim race: rowcount was {cursor.rowcount}, expected 1"
                )

            cursor.execute(
                "SELECT * FROM case_records WHERE manifest_id = ? AND case_id = ?;",
                (manifest_id_clean, case_id_clean),
            )
            updated_row = cursor.fetchone()
            assert updated_row is not None
            return _row_to_case_record(updated_row)

    def register_cgroup_identity(
        self,
        manifest_id: str,
        case_id: str,
        identity: CgroupIdentity | Mapping[str, Any],
    ) -> CaseRecord:
        """Durably register kernel-backed cgroup identity before worker spawn (NORM-03).

        Requires case in RUNNING status with committed spawn intent (spawn_intent_committed = 1).
        Registers cgroup_ino, cgroup_boot_id, cgroup_mount_id, cgroup_nonce while leaving
        admitted_at_utc NULL (pre-admission state, MAY_HAVE_SPAWNED).
        """
        if not isinstance(manifest_id, str) or not manifest_id.strip():
            raise LedgerIntegrityError(f"Invalid manifest_id: must be non-empty string, got {manifest_id!r}")
        if not isinstance(case_id, str) or not case_id.strip():
            raise LedgerIntegrityError(f"Invalid case_id: must be non-empty string, got {case_id!r}")

        manifest_id_clean = manifest_id.strip()
        case_id_clean = case_id.strip()

        if isinstance(identity, CgroupIdentity):
            ino = identity.cgroup_ino
            boot = identity.cgroup_boot_id.strip()
            mnt = identity.cgroup_mount_id
            nonce = identity.cgroup_nonce.strip()
        elif isinstance(identity, Mapping):
            ino = identity.get("cgroup_ino")
            b_val = identity.get("cgroup_boot_id")
            boot = b_val.strip() if isinstance(b_val, str) else None
            mnt = identity.get("cgroup_mount_id")
            n_val = identity.get("cgroup_nonce")
            nonce = n_val.strip() if isinstance(n_val, str) else None
        else:
            raise LedgerIntegrityError(
                f"Invalid identity type for case {case_id_clean!r}: expected CgroupIdentity or mapping, got {type(identity).__name__}"
            )

        if not isinstance(ino, int) or isinstance(ino, bool) or ino <= 0:
            raise LedgerIntegrityError(f"Invalid cgroup_ino: must be positive integer, got {ino!r}")
        if not isinstance(boot, str) or not boot:
            raise LedgerIntegrityError(f"Invalid cgroup_boot_id: must be non-empty string, got {boot!r}")
        if not isinstance(mnt, int) or isinstance(mnt, bool) or mnt <= 0:
            raise LedgerIntegrityError(f"Invalid cgroup_mount_id: must be positive integer, got {mnt!r}")
        if not isinstance(nonce, str) or not nonce:
            raise LedgerIntegrityError(f"Invalid cgroup_nonce: must be non-empty string, got {nonce!r}")

        with self._transaction(immediate=True) as cursor:
            cursor.execute(
                "SELECT * FROM case_records WHERE manifest_id = ? AND case_id = ?;",
                (manifest_id_clean, case_id_clean),
            )
            row = cursor.fetchone()
            if row is None:
                raise CaseNotFoundError(f"Case {case_id_clean!r} not found in run {manifest_id_clean!r}")

            status = str(row["status"])
            if status != "RUNNING":
                raise InvalidStateTransitionError(
                    f"Cannot register cgroup identity for case {case_id_clean!r}: status is {status!r}, expected 'RUNNING'"
                )

            keys = row.keys()
            spawn_intent = int(row["spawn_intent_committed"]) if "spawn_intent_committed" in keys and row["spawn_intent_committed"] is not None else 0
            if spawn_intent != 1:
                raise InvalidStateTransitionError(
                    f"Cannot register cgroup identity for case {case_id_clean!r}: spawn intent was not committed (spawn_intent_committed=0)"
                )

            # Check if identity was already registered
            existing_ino = row["cgroup_ino"] if "cgroup_ino" in keys else None
            if existing_ino is not None:
                existing_boot = str(row["cgroup_boot_id"]) if row["cgroup_boot_id"] is not None else ""
                existing_mnt = row["cgroup_mount_id"] if "cgroup_mount_id" in keys else None
                existing_nonce = str(row["cgroup_nonce"]) if row["cgroup_nonce"] is not None else ""
                if (
                    existing_ino != ino
                    or existing_boot != boot
                    or existing_mnt != mnt
                    or existing_nonce != nonce
                ):
                    raise CgroupIdentityMismatchError(
                        f"Cannot register conflicting cgroup identity for case {case_id_clean!r}: "
                        f"existing=({existing_ino}, {existing_boot!r}, {existing_mnt}, {existing_nonce!r}), "
                        f"incoming=({ino}, {boot!r}, {mnt}, {nonce!r})"
                    )
                return _row_to_case_record(row)

            cursor.execute(
                "UPDATE case_records SET cgroup_ino = ?, cgroup_boot_id = ?, "
                "cgroup_mount_id = ?, cgroup_nonce = ? "
                "WHERE manifest_id = ? AND case_id = ? AND status = 'RUNNING';",
                (ino, boot, mnt, nonce, manifest_id_clean, case_id_clean),
            )
            if cursor.rowcount != 1:
                raise InvalidStateTransitionError(
                    f"Atomic identity registration race: rowcount was {cursor.rowcount}, expected 1"
                )

            cursor.execute(
                "SELECT * FROM case_records WHERE manifest_id = ? AND case_id = ?;",
                (manifest_id_clean, case_id_clean),
            )
            updated_row = cursor.fetchone()
            assert updated_row is not None
            return _row_to_case_record(updated_row)

    def is_token_consumed(self, token_signature: str) -> bool:
        """Check whether an authorization token signature has already been consumed."""
        if not isinstance(token_signature, str) or not token_signature.strip():
            return False
        with self._transaction(immediate=False) as cursor:
            cursor.execute(
                "SELECT 1 FROM consumed_authorizations WHERE token_signature = ? LIMIT 1;",
                (token_signature.strip(),),
            )
            return cursor.fetchone() is not None

    def is_execution_id_consumed(self, execution_id: str) -> bool:
        """Check whether an execution_id has already been consumed."""
        if not isinstance(execution_id, str) or not execution_id.strip():
            return False
        with self._transaction(immediate=False) as cursor:
            cursor.execute(
                "SELECT 1 FROM consumed_authorizations WHERE execution_id = ? LIMIT 1;",
                (execution_id.strip(),),
            )
            return cursor.fetchone() is not None

    def get_consumed_authorization(self, token_signature: str) -> ConsumedAuthorizationRecord | None:
        """Retrieve consumed authorization record by token_signature, or None if not found."""
        if not isinstance(token_signature, str) or not token_signature.strip():
            return None
        with self._transaction(immediate=False) as cursor:
            cursor.execute(
                "SELECT token_signature, execution_id, manifest_id, case_id, consumed_at_utc "
                "FROM consumed_authorizations WHERE token_signature = ?;",
                (token_signature.strip(),),
            )
            row = cursor.fetchone()
            return _row_to_consumed_auth_record(row) if row is not None else None

    def get_consumed_authorization_by_execution_id(self, execution_id: str) -> ConsumedAuthorizationRecord | None:
        """Retrieve consumed authorization record by execution_id, or None if not found."""
        if not isinstance(execution_id, str) or not execution_id.strip():
            return None
        with self._transaction(immediate=False) as cursor:
            cursor.execute(
                "SELECT token_signature, execution_id, manifest_id, case_id, consumed_at_utc "
                "FROM consumed_authorizations WHERE execution_id = ?;",
                (execution_id.strip(),),
            )
            row = cursor.fetchone()
            return _row_to_consumed_auth_record(row) if row is not None else None

    def claim_next_case(self, manifest_id: str) -> CaseRecord | None:
        """Atomically find and claim the next PENDING case in canonical plan order.

        Returns None if no PENDING cases remain.
        """
        now_utc = _utc_now_iso()
        with self._transaction(immediate=True) as cursor:
            cursor.execute(
                "SELECT case_id FROM case_records WHERE manifest_id = ? AND status = 'PENDING' "
                "ORDER BY rowid ASC LIMIT 1;",
                (manifest_id,),
            )
            row = cursor.fetchone()
            if row is None:
                return None

            case_id = str(row["case_id"])
            cursor.execute(
                "UPDATE case_records SET status = 'RUNNING', started_at_utc = ?, "
                "spawn_intent_committed = 1, t_spawn_intent_utc = ? "
                "WHERE manifest_id = ? AND case_id = ? AND status = 'PENDING';",
                (now_utc, now_utc, manifest_id, case_id),
            )
            if cursor.rowcount != 1:
                return None

            cursor.execute(
                "SELECT * FROM case_records WHERE manifest_id = ? AND case_id = ?;",
                (manifest_id, case_id),
            )
            updated_row = cursor.fetchone()
            assert updated_row is not None
            return _row_to_case_record(updated_row)

    def record_cgroup_admission(
        self,
        manifest_id: str,
        case_id: str,
        *,
        identity: CgroupIdentity | None = None,
        cgroup_ino: int | None = None,
        cgroup_boot_id: str | None = None,
        cgroup_mount_id: int | None = None,
        cgroup_nonce: str | None = None,
        admitted_at_utc: str | None = None,
    ) -> CaseRecord:
        """Atomically record cgroup admission timestamp and immutable cgroup identity tuple.

        Governing Invariants (NORM-01, NORM-03, NORM-05, TB-02):
        - Bridges the pre-admission gap [T_spawn, T_admitted].
        - Transitions the case from unadmitted (MAY_HAVE_SPAWNED) to admitted cgroup slice.
        - Requires committed pre-spawn intent (spawn_intent_committed = 1).
        - Strictly prevents repeated admission attempts (fail-closed if already admitted).
        - Verifies identity matches any recorded pre-spawn identity tuple (NORM-03).
        - Durably records the cgroup identity tuple:
          SliceIdentity = (boot_id, mount_id, cgroup_ino, nonce)
        - Strictly requires all 4 identity tuple fields. Partial or null fields are rejected fail-closed.
        """
        if identity is not None:
            cgroup_ino = identity.cgroup_ino
            cgroup_boot_id = identity.cgroup_boot_id
            cgroup_mount_id = identity.cgroup_mount_id
            cgroup_nonce = identity.cgroup_nonce

        # Strictly validate all 4 identity fields (Codex High Finding 1)
        if not isinstance(cgroup_ino, int) or isinstance(cgroup_ino, bool) or cgroup_ino <= 0:
            raise LedgerIntegrityError(
                f"Invalid cgroup_ino for case {case_id!r}: must be a positive integer, got {cgroup_ino!r}"
            )
        if not isinstance(cgroup_boot_id, str) or not cgroup_boot_id.strip():
            raise LedgerIntegrityError(
                f"Invalid cgroup_boot_id for case {case_id!r}: must be a non-empty string, got {cgroup_boot_id!r}"
            )
        if not isinstance(cgroup_mount_id, int) or isinstance(cgroup_mount_id, bool) or cgroup_mount_id <= 0:
            raise LedgerIntegrityError(
                f"Invalid cgroup_mount_id for case {case_id!r}: must be a positive integer, got {cgroup_mount_id!r}"
            )
        if not isinstance(cgroup_nonce, str) or not cgroup_nonce.strip():
            raise LedgerIntegrityError(
                f"Invalid cgroup_nonce for case {case_id!r}: must be a non-empty string, got {cgroup_nonce!r}"
            )

        now_utc = admitted_at_utc or _utc_now_iso()
        with self._transaction(immediate=True) as cursor:
            cursor.execute(
                "SELECT * FROM case_records WHERE manifest_id = ? AND case_id = ?;",
                (manifest_id, case_id),
            )
            row = cursor.fetchone()
            if row is None:
                raise CaseNotFoundError(f"Case {case_id!r} not found in run {manifest_id!r}")

            current_status = str(row["status"])
            if current_status != "RUNNING":
                raise InvalidStateTransitionError(
                    f"Cannot record admission for case {case_id!r}: status is {current_status!r}, expected 'RUNNING'"
                )

            keys = row.keys()
            spawn_intent = int(row["spawn_intent_committed"]) if "spawn_intent_committed" in keys and row["spawn_intent_committed"] is not None else 0
            if spawn_intent != 1:
                raise InvalidStateTransitionError(
                    f"Cannot record admission for case {case_id!r}: pre-spawn intent was not committed (spawn_intent_committed=0)"
                )

            existing_admitted = row["admitted_at_utc"] if "admitted_at_utc" in keys else None
            if existing_admitted is not None:
                raise InvalidStateTransitionError(
                    f"Cannot record admission for case {case_id!r}: case was already admitted at {existing_admitted}; "
                    f"repeated admission attempts are strictly forbidden."
                )

            rec_ino = row["cgroup_ino"] if "cgroup_ino" in keys else None
            if rec_ino is not None:
                rec_boot = str(row["cgroup_boot_id"]) if row["cgroup_boot_id"] is not None else ""
                rec_mount = row["cgroup_mount_id"] if "cgroup_mount_id" in keys else None
                rec_nonce = str(row["cgroup_nonce"]) if row["cgroup_nonce"] is not None else ""
                if (
                    rec_ino != cgroup_ino
                    or rec_boot != cgroup_boot_id.strip()
                    or rec_mount != cgroup_mount_id
                    or rec_nonce != cgroup_nonce.strip()
                ):
                    raise CgroupIdentityMismatchError(
                        f"Cgroup identity mismatch for case {case_id!r}: recorded pre-spawn identity "
                        f"({rec_ino}, {rec_boot!r}, {rec_mount}, {rec_nonce!r}) does not match admission identity "
                        f"({cgroup_ino}, {cgroup_boot_id.strip()!r}, {cgroup_mount_id}, {cgroup_nonce.strip()!r})"
                    )

            cursor.execute(
                "UPDATE case_records SET admitted_at_utc = ?, cgroup_ino = ?, "
                "cgroup_boot_id = ?, cgroup_mount_id = ?, cgroup_nonce = ? "
                "WHERE manifest_id = ? AND case_id = ? AND status = 'RUNNING';",
                (now_utc, cgroup_ino, cgroup_boot_id.strip(), cgroup_mount_id, cgroup_nonce.strip(), manifest_id, case_id),
            )
            if cursor.rowcount != 1:
                raise InvalidStateTransitionError(
                    f"Atomic admission update race: rowcount was {cursor.rowcount}, expected 1"
                )

            cursor.execute(
                "SELECT * FROM case_records WHERE manifest_id = ? AND case_id = ?;",
                (manifest_id, case_id),
            )
            updated_row = cursor.fetchone()
            assert updated_row is not None
            return _row_to_case_record(updated_row)

    def commit_case_result(
        self,
        manifest_id: str,
        case_id: str,
        result: CaseResultPayload | Mapping[str, Any],
    ) -> CaseRecord:
        """Atomically commit a terminal execution result for a RUNNING case.

        Preconditions:
        - Case must exist.
        - Case status must be strictly RUNNING.
        - Result payload must satisfy validation criteria.

        Raises:
            CaseNotFoundError: If (manifest_id, case_id) does not exist.
            TerminalStateImmutableError: If case is already in a terminal state.
            ConflictingLedgerError: If attempting to overwrite a terminal outcome.
            InvalidStateTransitionError: If case is PENDING (unclaimed) or result status is invalid.
            LedgerIntegrityError: On metric constraint violations.
        """
        # Validate result payload
        if isinstance(result, CaseResultPayload):
            payload = result
        elif isinstance(result, Mapping):
            payload = CaseResultPayload(
                status=str(result.get("status") or ""),
                c1_duration_ns=result.get("c1_duration_ns"),
                c4_duration_ns=result.get("c4_duration_ns"),
                c5_duration_ns=result.get("c5_duration_ns"),
                dynamic_wall_s=result.get("dynamic_wall_s"),
                proc_wall_s=result.get("proc_wall_s"),
                rss_peak_bytes=result.get("rss_peak_bytes"),
                termination_reason=result.get("termination_reason"),
                resource_violation=result.get("resource_violation"),
                oom_delta=result.get("oom_delta"),
                oom_kill_delta=result.get("oom_kill_delta"),
                makespan=result.get("makespan"),
                is_feasible=result.get("is_feasible"),
                error_message=result.get("error_message"),
                completed_at_utc=result.get("completed_at_utc"),
            )
        else:
            raise LedgerIntegrityError(f"Unsupported result payload type: {type(result).__name__}")

        completed_at = payload.completed_at_utc or _utc_now_iso()

        with self._transaction(immediate=True) as cursor:
            cursor.execute(
                "SELECT * FROM case_records WHERE manifest_id = ? AND case_id = ?;",
                (manifest_id, case_id),
            )
            row = cursor.fetchone()
            if row is None:
                raise CaseNotFoundError(f"Case {case_id!r} not found in run {manifest_id!r}")

            current_status = str(row["status"])
            if current_status in TERMINAL_CASE_STATUSES:
                raise ConflictingLedgerError(
                    f"Conflicting result write rejected for {case_id!r}: "
                    f"case is already in immutable terminal state {current_status!r}"
                )

            if current_status == "PENDING":
                raise InvalidStateTransitionError(
                    f"Cannot commit result for {case_id!r}: case is PENDING and was never claimed as RUNNING"
                )

            if current_status != "RUNNING":
                raise InvalidStateTransitionError(
                    f"Cannot commit result for {case_id!r}: unexpected current status {current_status!r}"
                )

            cursor.execute(
                "UPDATE case_records SET "
                "status = ?, c1_duration_ns = ?, c4_duration_ns = ?, c5_duration_ns = ?, "
                "dynamic_wall_s = ?, proc_wall_s = ?, rss_peak_bytes = ?, "
                "termination_reason = ?, resource_violation = ?, oom_delta = ?, oom_kill_delta = ?, "
                "makespan = ?, is_feasible = ?, error_message = ?, completed_at_utc = ? "
                "WHERE manifest_id = ? AND case_id = ? AND status = 'RUNNING';",
                (
                    payload.status,
                    payload.c1_duration_ns,
                    payload.c4_duration_ns,
                    payload.c5_duration_ns,
                    payload.dynamic_wall_s,
                    payload.proc_wall_s,
                    payload.rss_peak_bytes,
                    payload.termination_reason,
                    payload.resource_violation,
                    payload.oom_delta,
                    payload.oom_kill_delta,
                    payload.makespan,
                    payload.is_feasible,
                    payload.error_message,
                    completed_at,
                    manifest_id,
                    case_id,
                ),
            )

            if cursor.rowcount != 1:
                raise ConflictingLedgerError(
                    f"Atomic result commit failed: expected rowcount 1, got {cursor.rowcount}"
                )

            # Check if all cases for this run are now terminal
            cursor.execute(
                "SELECT COUNT(*) as pending_count FROM case_records "
                "WHERE manifest_id = ? AND status IN ('PENDING', 'RUNNING');",
                (manifest_id,),
            )
            pending_count = int(cursor.fetchone()["pending_count"])
            if pending_count == 0:
                # Check if any case was CRASH_ABORTED
                cursor.execute(
                    "SELECT COUNT(*) as crash_count FROM case_records "
                    "WHERE manifest_id = ? AND status = 'CRASH_ABORTED';",
                    (manifest_id,),
                )
                crash_count = int(cursor.fetchone()["crash_count"])
                final_run_status = "ABORTED" if crash_count > 0 else "COMPLETED"
                cursor.execute(
                    "UPDATE benchmark_runs SET status = ? WHERE manifest_id = ?;",
                    (final_run_status, manifest_id),
                )

            cursor.execute(
                "SELECT * FROM case_records WHERE manifest_id = ? AND case_id = ?;",
                (manifest_id, case_id),
            )
            updated_row = cursor.fetchone()
            assert updated_row is not None
            return _row_to_case_record(updated_row)

    def get_run_summary(self, manifest_id: str) -> RunSummary:
        """Compute aggregate progress summary for a given manifest run."""
        with self._transaction(immediate=False) as cursor:
            cursor.execute(
                "SELECT status FROM benchmark_runs WHERE manifest_id = ?;",
                (manifest_id,),
            )
            run_row = cursor.fetchone()
            if run_row is None:
                raise BenchmarkLedgerError(f"Run {manifest_id!r} not found in benchmark_runs")
            run_status = str(run_row["status"])

            cursor.execute(
                "SELECT status, COUNT(*) as cnt FROM case_records WHERE manifest_id = ? GROUP BY status;",
                (manifest_id,),
            )
            status_counts: dict[str, int] = {s: 0 for s in CANONICAL_CASE_STATUSES}
            total = 0
            for r in cursor.fetchall():
                st = str(r["status"])
                cnt = int(r["cnt"])
                status_counts[st] = cnt
                total += cnt

            pending = status_counts["PENDING"]
            running = status_counts["RUNNING"]
            completed = status_counts["COMPLETED"]
            timeout = status_counts["TIMEOUT"]
            mem_limit = status_counts["MEMORY_LIMIT_EXCEEDED"]
            failed = status_counts["FAILED"]
            crash_aborted = status_counts["CRASH_ABORTED"]

            is_complete = total > 0 and pending == 0 and running == 0
            has_crashes = crash_aborted > 0

            return RunSummary(
                manifest_id=manifest_id,
                status=run_status,
                total_cases=total,
                pending_cases=pending,
                running_cases=running,
                completed_cases=completed,
                timeout_cases=timeout,
                memory_limit_exceeded_cases=mem_limit,
                failed_cases=failed,
                crash_aborted_cases=crash_aborted,
                is_complete=is_complete,
                has_crashes=has_crashes,
            )

    # --- Crash Recovery (Data Layer Only) ---

    def get_orphaned_cases(self, manifest_id: str) -> tuple[CaseRecord, ...]:
        """Find cases left in RUNNING status (indicating unexpected orchestrator crash)."""
        return self.list_case_records(manifest_id, status="RUNNING")

    def recover_orphaned_case(
        self,
        manifest_id: str,
        case_id: str,
        *,
        cleanup_proof: TrustedCleanupProof | None = None,
        recovery_execution_id: str | None = None,
        error_message: str = "ORCHESTRATOR_CRASH_OR_UNEXPECTED_TERMINATION",
        **kwargs: Any,
    ) -> CaseRecord:
        """Production Crash Recovery API (Strictly Fail-Closed in Milestone M3 / Host Single-UID).

        Governing Contract Invariants (NORM-06, NORM-07, NORM-12):
        1. Raw boolean declarations (verified_cleanup = True/False) are strictly prohibited under NORM-07.
        2. In the absence of an isolated system privilege boundary (separate UID, daemon, or mount namespace),
           automated crash recovery in production is completely deactivated under NORM-12.
        3. Even if caller provides caller flags or mock proofs, this production recovery API strictly fails closed
           with BlockedUnverifiedCleanupError. The case remains permanently in RUNNING status.
        4. Mock proofs are strictly forbidden in this production method.
        5. C5.1 TrustedCleanupProofV1 proofs (signed SYNTHETIC_TEST_ONLY_MOCK_PROOF) are accepted only as
           input types and are equally blocked: synthetic evidence never authorizes production recovery.
        """
        # 1. Prohibit raw boolean declaration (NORM-07)
        if "verified_cleanup" in kwargs:
            raise CrashRecoveryPreconditionError(
                f"Crash recovery precondition failed for case {case_id!r}: "
                "Boolean verified_cleanup declaration is strictly prohibited under NORM-06/NORM-07 "
                "and cannot be treated as physical cleanup proof. An authoritative TrustedCleanupProof is required."
            )

        # 2. Require TrustedCleanupProof
        if cleanup_proof is None:
            raise CrashRecoveryPreconditionError(
                f"Crash recovery precondition failed for case {case_id!r}: "
                "An authoritative TrustedCleanupProof must be provided before sealing status as CRASH_ABORTED."
            )

        if not isinstance(cleanup_proof, (TrustedCleanupProof, TrustedCleanupProofV1)):
            raise CrashRecoveryPreconditionError(
                f"Invalid cleanup proof type for case {case_id!r}: "
                f"expected TrustedCleanupProof or TrustedCleanupProofV1, got {type(cleanup_proof).__name__}"
            )

        # 3. Strictly fail-closed production interlock (Codex Critical Finding 1 / NORM-06, NORM-07, NORM-12)
        # GAP-01/B1 is open; single-user host UID 1000 cannot verify physical OS cleanup boundary.
        raise BlockedUnverifiedCleanupError(
            f"Fail-closed cleanup interlock: No verified operating system trust boundary active on host "
            f"(GAP-01/B1 open; single-user deployment UID 1000). Automated in-band crash recovery is strictly "
            f"prohibited under NORM-06/NORM-07/NORM-12. Case {case_id!r} remains permanently in RUNNING status."
        )

    def recover_all_orphaned_cases(
        self,
        manifest_id: str,
        *,
        cleanup_proofs: Sequence[TrustedCleanupProof] | Mapping[str, TrustedCleanupProof] | None = None,
        error_message: str = "ORCHESTRATOR_CRASH_OR_UNEXPECTED_TERMINATION",
        **kwargs: Any,
    ) -> tuple[CaseRecord, ...]:
        """Production Batch Crash Recovery API (Strictly Fail-Closed / Codex High Finding 3).

        Governing Contract Invariants (NORM-06, NORM-07, NORM-12):
        Partial recovery and unverified batch recoveries are strictly prohibited.
        This production method unconditionally fails closed with BlockedUnverifiedCleanupError.
        All orphaned cases in manifest remain permanently in RUNNING status.
        """
        if "verified_cleanup" in kwargs:
            raise CrashRecoveryPreconditionError(
                "Boolean verified_cleanup declaration is strictly prohibited under NORM-06/NORM-07 "
                "and cannot be treated as physical cleanup proof."
            )

        raise BlockedUnverifiedCleanupError(
            f"Fail-closed batch cleanup interlock: Automated batch crash recovery is strictly disabled under "
            f"NORM-06/NORM-07/NORM-12 (no verified OS trust boundary on host; partial recovery prohibited). "
            f"All orphaned cases in manifest {manifest_id!r} remain RUNNING."
        )

    def get_cleanup_proof(self, proof_id: str) -> CleanupProofRecord | None:
        """Retrieve a CleanupProofRecord by proof_id, or None if not found."""
        if not isinstance(proof_id, str) or not proof_id.strip():
            return None
        with self._transaction(immediate=False) as cursor:
            cursor.execute(
                "SELECT * FROM cleanup_proofs WHERE proof_id = ?;",
                (proof_id.strip(),),
            )
            row = cursor.fetchone()
            return _row_to_cleanup_proof_record(row) if row is not None else None

    def get_consumed_cleanup(self, proof_id: str) -> ConsumedCleanupRecord | None:
        """Retrieve a ConsumedCleanupRecord by proof_id, or None if not found."""
        if not isinstance(proof_id, str) or not proof_id.strip():
            return None
        with self._transaction(immediate=False) as cursor:
            cursor.execute(
                "SELECT * FROM consumed_cleanups WHERE proof_id = ?;",
                (proof_id.strip(),),
            )
            row = cursor.fetchone()
            return _row_to_consumed_cleanup_record(row) if row is not None else None

    def is_cleanup_proof_consumed(self, proof_id: str) -> bool:
        """Check whether a cleanup proof has already been consumed."""
        if not isinstance(proof_id, str) or not proof_id.strip():
            return False
        with self._transaction(immediate=False) as cursor:
            cursor.execute(
                "SELECT 1 FROM consumed_cleanups WHERE proof_id = ? LIMIT 1;",
                (proof_id.strip(),),
            )
            return cursor.fetchone() is not None

    def reset_case_to_pending(self, manifest_id: str, case_id: str) -> None:
        """Strictly prohibited by contract invariant max_retries = 0. Always raises."""
        raise InvalidStateTransitionError(
            f"Strict max_retries=0 guarantee: reset_case_to_pending is forbidden. "
            f"Case {case_id!r} cannot be re-executed or rolled back to PENDING."
        )

    def mark_run_status(self, manifest_id: str, status: str) -> BenchmarkRunRecord:
        """Update overall run status in benchmark_runs table."""
        if status not in CANONICAL_RUN_STATUSES:
            raise InvalidStateTransitionError(
                f"Invalid run status: {status!r}. Must be one of {sorted(CANONICAL_RUN_STATUSES)}"
            )

        with self._transaction(immediate=True) as cursor:
            cursor.execute(
                "SELECT * FROM benchmark_runs WHERE manifest_id = ?;",
                (manifest_id,),
            )
            row = cursor.fetchone()
            if row is None:
                raise BenchmarkLedgerError(f"Run {manifest_id!r} not found in benchmark_runs")

            cursor.execute(
                "UPDATE benchmark_runs SET status = ? WHERE manifest_id = ?;",
                (status, manifest_id),
            )
            cursor.execute(
                "SELECT * FROM benchmark_runs WHERE manifest_id = ?;",
                (manifest_id,),
            )
            updated_row = cursor.fetchone()
            assert updated_row is not None
            return _row_to_run_record(updated_row)
