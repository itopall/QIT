"""QIT Milestone M3 / Track 4 — SQLite Ledger Engine (WP7.3 / TASK-07A).

Authoritative relational persistence, monotonic lifecycle transitions,
and data-layer crash recovery engine for Milestone M3 classical benchmark runs.

Governing Contracts & Documents:
- docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md §7 (ODD-01: SQLite Relational Schema & Durability)
- docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md §2.4 (BC-04: Atomic Ledger Integrity, Crash Recovery)
- docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0_2_MEMORY_CAUSALITY_ADDENDUM.md §2.3 (Non-Expansion Invariant)
- sources/decisions/DEC-0022-m3-wp7-budget-guard-architecture.md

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
import json
from pathlib import Path
import sqlite3
from typing import Any, Iterator, Mapping, Sequence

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

# SQLite DDL Statements exactly per Contract §7.1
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
                    "use recover_orphaned_case() with verified_cleanup=True."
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


# --- Helper Functions ---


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


# --- SQLite Ledger Implementation ---


class BenchmarkLedger:
    """SQLite Ledger engine for Track 4 benchmark runs.

    Manages relational schema, transaction isolation, monotonic state transitions,
    and safe data-layer crash recovery.
    """

    def __init__(self, db_path: Path | str, auto_initialize: bool = True) -> None:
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
        """Create benchmark_runs, case_records, and consumed_authorizations tables if not exist."""
        with self._transaction(immediate=True) as cursor:
            cursor.execute(BENCHMARK_RUNS_TABLE_DDL)
            cursor.execute(CASE_RECORDS_TABLE_DDL)
            cursor.execute(CONSUMED_AUTHORIZATIONS_TABLE_DDL)
            cursor.execute(CONSUMED_AUTHORIZATIONS_INDEX_DDL)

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
                "UPDATE case_records SET status = 'RUNNING', started_at_utc = ? "
                "WHERE manifest_id = ? AND case_id = ? AND status = 'PENDING';",
                (now_utc, manifest_id, case_id),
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
    ) -> CaseRecord:
        """Atomically claim a PENDING case to RUNNING and record authorization token consumption.

        Governing Invariant (TASK-07C.1 / BC-04 / BC-06):
        - A single atomic transaction:
          1. Validates inputs (non-empty strings, valid types).
          2. Verifies case exists and is strictly in PENDING state.
          3. Enforces uniqueness of token_signature (prevents token reuse/replay).
          4. Enforces uniqueness of execution_id (prevents execution ID replay).
          5. Records consumption in `consumed_authorizations` bound to (manifest_id, case_id).
          6. Transitions `case_records.status` to 'RUNNING' with started_at_utc.
        - Fail-closed: On any failure, all modifications roll back atomically,
          preserving the case in PENDING status with zero consumption recorded.

        Args:
            manifest_id: The manifest identifier.
            case_id: The case identifier.
            token_signature: The cryptographic signature of the authorization token.
            execution_id: The unique execution identifier.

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

            cursor.execute(
                "UPDATE case_records SET status = 'RUNNING', started_at_utc = ? "
                "WHERE manifest_id = ? AND case_id = ? AND status = 'PENDING';",
                (now_utc, manifest_id_clean, case_id_clean),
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
                "UPDATE case_records SET status = 'RUNNING', started_at_utc = ? "
                "WHERE manifest_id = ? AND case_id = ? AND status = 'PENDING';",
                (now_utc, manifest_id, case_id),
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
        verified_cleanup: bool,
        error_message: str = "ORCHESTRATOR_CRASH_OR_UNEXPECTED_TERMINATION",
    ) -> CaseRecord:
        """Atomically transition an orphaned RUNNING case to CRASH_ABORTED.

        Strict Contract Invariant (Section 4.4):
        - `verified_cleanup` MUST be explicitly True, confirming that the caller
          (TASK-07C supervisor) has already killed all cgroup processes and verified
          the cgroup slice was completely emptied and removed via rmdir.
        - The ledger itself does NOT perform OS process kills or cgroup rmdir.
        - Attempting recovery without verified_cleanup=True raises CrashRecoveryPreconditionError.
        - max_retries = 0: The case is permanently sealed; it is never transitioned back to PENDING.

        Raises:
            CrashRecoveryPreconditionError: If verified_cleanup is False or missing.
            CaseNotFoundError: If (manifest_id, case_id) does not exist.
            TerminalStateImmutableError: If case is already in a non-crash terminal state.
            InvalidStateTransitionError: If case is PENDING.
        """
        if verified_cleanup is not True:
            raise CrashRecoveryPreconditionError(
                f"Crash recovery precondition failed for case {case_id!r}: "
                f"Physical process and cgroup cleanup must be verified before sealing status as CRASH_ABORTED. "
                f"Got verified_cleanup={verified_cleanup!r}."
            )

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
            if current_status == "CRASH_ABORTED":
                # Idempotent recovery
                return _row_to_case_record(row)

            if current_status in TERMINAL_CASE_STATUSES:
                raise TerminalStateImmutableError(
                    f"Cannot crash-abort case {case_id!r}: already in terminal state {current_status!r}"
                )

            if current_status == "PENDING":
                raise InvalidStateTransitionError(
                    f"Cannot crash-abort case {case_id!r}: case is PENDING and was never running"
                )

            if current_status != "RUNNING":
                raise InvalidStateTransitionError(
                    f"Cannot crash-abort case {case_id!r}: unexpected current status {current_status!r}"
                )

            cursor.execute(
                "UPDATE case_records SET status = 'CRASH_ABORTED', error_message = ?, completed_at_utc = ? "
                "WHERE manifest_id = ? AND case_id = ? AND status = 'RUNNING';",
                (error_message, now_utc, manifest_id, case_id),
            )

            if cursor.rowcount != 1:
                raise ConflictingLedgerError(
                    f"Atomic crash recovery failed: expected rowcount 1, got {cursor.rowcount}"
                )

            # Mark run status as ABORTED
            cursor.execute(
                "UPDATE benchmark_runs SET status = 'ABORTED' WHERE manifest_id = ?;",
                (manifest_id,),
            )

            cursor.execute(
                "SELECT * FROM case_records WHERE manifest_id = ? AND case_id = ?;",
                (manifest_id, case_id),
            )
            updated_row = cursor.fetchone()
            assert updated_row is not None
            return _row_to_case_record(updated_row)

    def recover_all_orphaned_cases(
        self,
        manifest_id: str,
        *,
        verified_cleanup: bool,
        error_message: str = "ORCHESTRATOR_CRASH_OR_UNEXPECTED_TERMINATION",
    ) -> tuple[CaseRecord, ...]:
        """Atomically recover all orphaned RUNNING cases for a run under verified cleanup."""
        orphans = self.get_orphaned_cases(manifest_id)
        recovered: list[CaseRecord] = []
        for c in orphans:
            rec = self.recover_orphaned_case(
                manifest_id=manifest_id,
                case_id=c.case_id,
                verified_cleanup=verified_cleanup,
                error_message=error_message,
            )
            recovered.append(rec)
        return tuple(recovered)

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
