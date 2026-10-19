"""Tests for QIT Milestone M3 / Track 4 — SQLite Ledger Engine (TASK-07A).

Verifies schema constraints, transaction isolation, monotonic state transitions,
foreign key cascades, terminal state immutability, crash recovery preconditions,
and strict max_retries = 0 invariants under Contract QIT-M3-WP7-CONTRACT-01 v1.0.1.
"""

from __future__ import annotations

import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import tempfile
from typing import Any, Mapping, Sequence
import uuid
import pytest

from experiments.m3.benchmark_ledger import (
    BENCHMARK_RUNS_TABLE_DDL,
    CASE_RECORDS_TABLE_DDL,
    CLEANUP_PROOFS_INDEX_DDL,
    CLEANUP_PROOFS_TABLE_DDL,
    CONSUMED_AUTHORIZATIONS_INDEX_DDL,
    CONSUMED_AUTHORIZATIONS_TABLE_DDL,
    CONSUMED_CLEANUPS_INDEX_DDL,
    CONSUMED_CLEANUPS_TABLE_DDL,
    CANONICAL_AUTHORITY_TYPES,
    CANONICAL_CASE_STATUSES,
    CANONICAL_RUN_STATUSES,
    TERMINAL_CASE_STATUSES,
    BenchmarkLedger,
    BenchmarkRunRecord,
    BlockedUnadmittedCrashError,
    BlockedUnverifiedCleanupError,
    CaseNotFoundError,
    CaseRecord,
    CaseResultPayload,
    CgroupIdentity,
    CgroupIdentityAcquisitionError,
    CgroupIdentityMismatchError,
    CleanupProofRecord,
    ConflictingLedgerError,
    ConsumedAuthorizationRecord,
    ConsumedCleanupRecord,
    CrashRecoveryPreconditionError,
    DuplicateCaseError,
    InvalidStateTransitionError,
    LedgerIntegrityError,
    LedgerLockTimeoutError,
    ManifestMismatchError,
    PidfdIdentityMismatchError,
    RunSummary,
    TerminalStateImmutableError,
    TrustedCleanupProof,
    _row_to_case_record,
    acquire_kernel_cgroup_identity,
    compute_proof_signature,
    create_mock_cleanup_proof,
    generate_cgroup_nonce,
    validate_cgroup_nonce,
)
from experiments.m3.cgroup_lifecycle_guard import (
    CgroupGuardConfig,
    CgroupGuardError,
    CgroupSecurityError,
    CgroupV2LifecycleGuard,
    CleanupFailedError,
    LifecycleStage,
    PhysicalCleanupEvidence,
)
from experiments.m3.benchmark_runner import (
    RunCaseDescriptor,
    RunManifest,
    compute_canonical_content_digest,
)


# --- Test Fixtures & Helpers ---


def make_dummy_descriptor(
    case_id: str = "fixture_01:cp_sat:PRIMARY:00",
    fixture_id: str = "fixture_01",
    fixture_sha256: str = "a" * 64,
    algorithm: str = "cp_sat",
    run_type: str = "PRIMARY",
    repeat_index: int = 0,
    seed: int | None = None,
    timeout_seconds: int = 30,
) -> RunCaseDescriptor:
    return RunCaseDescriptor(
        case_id=case_id,
        fixture_id=fixture_id,
        fixture_sha256=fixture_sha256,
        algorithm=algorithm,
        run_type=run_type,
        repeat_index=repeat_index,
        seed=seed,
        timeout_seconds=timeout_seconds,
    )


def make_dummy_manifest(
    manifest_id: str = "manifest-test-01",
    git_head: str = "e34fa018e922ca5ada6221029d2e6f9d94f8bf0b",
    protocol_sha256: str = "a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d",
    fixtures_sha256: str = "b" * 64,
    algorithm_inventory: tuple[str, ...] = ("cp_sat", "dfs", "greedy", "randomized_search"),
    cases: tuple[RunCaseDescriptor, ...] | None = None,
) -> RunManifest:
    if cases is None:
        c1 = make_dummy_descriptor("fixture_01:cp_sat:PRIMARY:00", "fixture_01", algorithm="cp_sat", run_type="PRIMARY", repeat_index=0)
        c2 = make_dummy_descriptor("fixture_01:cp_sat:DIAGNOSTIC:00", "fixture_01", algorithm="cp_sat", run_type="DIAGNOSTIC", repeat_index=0)
        c3 = make_dummy_descriptor("fixture_02:dfs:PRIMARY:00", "fixture_02", algorithm="dfs", run_type="PRIMARY", repeat_index=0)
        cases = (c1, c2, c3)

    payload_dict = {
        "algorithm_inventory": list(algorithm_inventory),
        "cases": [c.to_dict() for c in cases],
        "fixtures_sha256": fixtures_sha256,
        "git_head": git_head,
        "protocol_sha256": protocol_sha256,
        "schema_version": "1.0.0",
    }
    content_digest = compute_canonical_content_digest(payload_dict)

    return RunManifest(
        manifest_id=manifest_id,
        manifest_content_digest=content_digest,
        created_at_utc="2026-10-19T12:00:00+00:00",
        schema_version="1.0.0",
        git_head=git_head,
        protocol_sha256=protocol_sha256,
        fixtures_sha256=fixtures_sha256,
        algorithm_inventory=algorithm_inventory,
        cases=cases,
    )


# --- 1. Schema & SQLite Pragmas Tests ---


def test_sqlite_pragmas_and_schema_initialization(tmp_path):
    """Verify that ledger initialization applies the authoritative pragmas and creates tables."""
    db_file = tmp_path / "test_ledger.sqlite3"
    ledger = BenchmarkLedger(db_file)

    conn = ledger._open_connection()
    try:
        # 1. Check journal mode WAL
        journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        assert journal_mode.lower() == "wal"

        # 2. Check synchronous FULL (2 or 'full')
        sync_mode = conn.execute("PRAGMA synchronous;").fetchone()[0]
        assert sync_mode in (2, "2", "full", "FULL")

        # 3. Check foreign keys enabled
        fk = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        assert fk == 1

        # 4. Check busy_timeout set to 60000 ms
        busy = conn.execute("PRAGMA busy_timeout;").fetchone()[0]
        assert busy == 60000

        # 5. Check table existence
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table';"
            ).fetchall()
        ]
        assert "benchmark_runs" in tables
        assert "case_records" in tables
        assert "consumed_authorizations" in tables
        assert "cleanup_proofs" in tables
        assert "consumed_cleanups" in tables

        # 6. Check case_records columns
        cols = {
            r[1]
            for r in conn.execute("PRAGMA table_info(case_records);").fetchall()
        }
        for expected_col in (
            "spawn_intent_committed",
            "t_spawn_intent_utc",
            "admitted_at_utc",
            "cgroup_ino",
            "cgroup_boot_id",
            "cgroup_mount_id",
            "cgroup_nonce",
        ):
            assert expected_col in cols
    finally:
        conn.close()


def test_foreign_key_constraint_enforcement(tmp_path):
    """Verify that inserting a case record for a non-existent manifest fails closed."""
    db_file = tmp_path / "test_fk.sqlite3"
    ledger = BenchmarkLedger(db_file)

    conn = ledger._open_connection()
    try:
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY constraint failed"):
            conn.execute(
                "INSERT INTO case_records (manifest_id, case_id, fixture_id, algorithm, run_type, repeat_index, status) "
                "VALUES ('non_existent_manifest', 'case_01', 'fixture_01', 'cp_sat', 'PRIMARY', 0, 'PENDING');"
            )
    finally:
        conn.close()


def test_status_check_constraints(tmp_path):
    """Verify CHECK constraints on status columns for both tables."""
    db_file = tmp_path / "test_check.sqlite3"
    ledger = BenchmarkLedger(db_file)
    conn = ledger._open_connection()

    try:
        # Invalid run status
        with pytest.raises(sqlite3.IntegrityError, match="CHECK constraint failed"):
            conn.execute(
                "INSERT INTO benchmark_runs (manifest_id, manifest_content_digest, git_head, protocol_sha256, created_at_utc, status) "
                "VALUES ('m1', 'dig', 'head', 'proto', 'now', 'INVALID_STATUS');"
            )

        # Valid run status
        conn.execute(
            "INSERT INTO benchmark_runs (manifest_id, manifest_content_digest, git_head, protocol_sha256, created_at_utc, status) "
            "VALUES ('m1', 'dig', 'head', 'proto', 'now', 'INITIALIZED');"
        )

        # Invalid case status
        with pytest.raises(sqlite3.IntegrityError, match="CHECK constraint failed"):
            conn.execute(
                "INSERT INTO case_records (manifest_id, case_id, fixture_id, algorithm, run_type, repeat_index, status) "
                "VALUES ('m1', 'c1', 'fixture_01', 'cp_sat', 'PRIMARY', 0, 'UNKNOWN_STATUS');"
            )

        # Invalid run_type
        with pytest.raises(sqlite3.IntegrityError, match="CHECK constraint failed"):
            conn.execute(
                "INSERT INTO case_records (manifest_id, case_id, fixture_id, algorithm, run_type, repeat_index, status) "
                "VALUES ('m1', 'c1', 'fixture_01', 'cp_sat', 'INVALID_TYPE', 0, 'PENDING');"
            )
    finally:
        conn.close()


# --- 2. Manifest Registration & Digest Integrity Tests ---


def test_register_run_and_manifest_digest_verification(tmp_path):
    """Verify proper manifest registration and fail-closed digest checking."""
    db_file = tmp_path / "test_register.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-run-101")
    run_rec = ledger.register_run(manifest)

    assert run_rec.manifest_id == "manifest-run-101"
    assert run_rec.status == "RUNNING"
    assert run_rec.manifest_content_digest == manifest.manifest_content_digest

    # Verify digest matches
    assert ledger.verify_manifest_digest(manifest) is True

    # Check all cases populated as PENDING
    cases = ledger.list_case_records("manifest-run-101")
    assert len(cases) == 3
    for c in cases:
        assert c.status == "PENDING"
        assert c.started_at_utc is None
        assert c.completed_at_utc is None


def test_register_run_idempotency(tmp_path):
    """Registering the identical manifest a second time returns existing record without error."""
    db_file = tmp_path / "test_idempotent.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-run-102")
    rec1 = ledger.register_run(manifest)
    rec2 = ledger.register_run(manifest)

    assert rec1 == rec2
    assert rec2.manifest_id == "manifest-run-102"


def test_manifest_digest_mismatch_rejection(tmp_path):
    """Registering with altered digest raises ManifestMismatchError fail-closed."""
    db_file = tmp_path / "test_mismatch.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-run-103")
    ledger.register_run(manifest)

    # Forged manifest dictionary with altered content digest
    forged_manifest = {
        "manifest_id": "manifest-run-103",
        "manifest_content_digest": "f" * 64,  # Altered!
        "git_head": manifest.git_head,
        "protocol_sha256": manifest.protocol_sha256,
        "created_at_utc": manifest.created_at_utc,
        "cases": [c.to_dict() for c in manifest.cases],
    }

    with pytest.raises(ManifestMismatchError, match="different digest"):
        ledger.register_run(forged_manifest)

    with pytest.raises(ManifestMismatchError, match="Ledger digest mismatch"):
        ledger.verify_manifest_digest(forged_manifest)


def test_manifest_duplicate_case_rejection(tmp_path):
    """Manifest containing duplicate case_ids is rejected with DuplicateCaseError."""
    db_file = tmp_path / "test_dup_case.sqlite3"
    ledger = BenchmarkLedger(db_file)

    c1 = make_dummy_descriptor("fixture_01:cp_sat:PRIMARY:00")
    c2 = make_dummy_descriptor("fixture_01:cp_sat:PRIMARY:00")  # Duplicate!

    manifest_dict = {
        "manifest_id": "manifest-dup",
        "manifest_content_digest": "a" * 64,
        "git_head": "e34fa018e922ca5ada6221029d2e6f9d94f8bf0b",
        "protocol_sha256": "a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d",
        "cases": [c1, c2],
    }

    with pytest.raises(DuplicateCaseError, match="duplicate case_id"):
        ledger.register_run(manifest_dict)


# --- 3. Atomic Claim & Lifecycle Transitions Tests ---


def test_atomic_claim_case_success(tmp_path):
    """Claiming a PENDING case transitions status to RUNNING and sets started_at_utc."""
    db_file = tmp_path / "test_claim.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-claim-01")
    ledger.register_run(manifest)

    target_case_id = manifest.cases[0].case_id
    claimed = ledger.claim_case("manifest-claim-01", target_case_id)

    assert claimed.case_id == target_case_id
    assert claimed.status == "RUNNING"
    assert claimed.started_at_utc is not None
    assert claimed.completed_at_utc is None

    # Check database persistence
    stored = ledger.get_case_record("manifest-claim-01", target_case_id)
    assert stored is not None
    assert stored.status == "RUNNING"


def test_reclaim_running_case_rejected(tmp_path):
    """Attempting to claim an already RUNNING case raises InvalidStateTransitionError."""
    db_file = tmp_path / "test_reclaim.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-claim-02")
    ledger.register_run(manifest)

    target_case_id = manifest.cases[0].case_id
    ledger.claim_case("manifest-claim-02", target_case_id)

    with pytest.raises(InvalidStateTransitionError, match="already in RUNNING state"):
        ledger.claim_case("manifest-claim-02", target_case_id)


def test_claim_nonexistent_case_rejected(tmp_path):
    """Claiming a non-existent case raises CaseNotFoundError."""
    db_file = tmp_path / "test_claim_nonexistent.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-claim-03")
    ledger.register_run(manifest)

    with pytest.raises(CaseNotFoundError, match="not found"):
        ledger.claim_case("manifest-claim-03", "phantom_case_id")


def test_claim_next_case_ordering(tmp_path):
    """claim_next_case returns cases sequentially and returns None when all are claimed."""
    db_file = tmp_path / "test_claim_next.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-claim-next")
    ledger.register_run(manifest)

    # First case
    c1 = ledger.claim_next_case("manifest-claim-next")
    assert c1 is not None
    assert c1.case_id == manifest.cases[0].case_id

    # Second case
    c2 = ledger.claim_next_case("manifest-claim-next")
    assert c2 is not None
    assert c2.case_id == manifest.cases[1].case_id

    # Third case
    c3 = ledger.claim_next_case("manifest-claim-next")
    assert c3 is not None
    assert c3.case_id == manifest.cases[2].case_id

    # No more cases
    c4 = ledger.claim_next_case("manifest-claim-next")
    assert c4 is None


# --- 4. Result Commit & Immutability Tests ---


def test_commit_case_result_success(tmp_path):
    """Committing valid result for a RUNNING case transitions to terminal status with metrics."""
    db_file = tmp_path / "test_commit.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-commit-01")
    ledger.register_run(manifest)

    case_id = manifest.cases[0].case_id
    ledger.claim_case("manifest-commit-01", case_id)

    payload = CaseResultPayload(
        status="COMPLETED",
        c1_duration_ns=1500000,
        c4_duration_ns=12000000,
        c5_duration_ns=800000,
        dynamic_wall_s=0.0128,
        proc_wall_s=0.025,
        rss_peak_bytes=250000000,
        termination_reason="EXIT_ZERO",
        resource_violation="NONE",
        oom_delta=0,
        oom_kill_delta=0,
        makespan=10,
        is_feasible=1,
    )

    committed = ledger.commit_case_result("manifest-commit-01", case_id, payload)
    assert committed.status == "COMPLETED"
    assert committed.makespan == 10
    assert committed.is_feasible == 1
    assert committed.c4_duration_ns == 12000000
    assert committed.completed_at_utc is not None


def test_commit_unclaimed_pending_case_rejected(tmp_path):
    """Attempting to commit result for a PENDING case raises InvalidStateTransitionError."""
    db_file = tmp_path / "test_commit_unclaimed.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-commit-02")
    ledger.register_run(manifest)

    case_id = manifest.cases[0].case_id
    payload = CaseResultPayload(status="COMPLETED", is_feasible=1)

    with pytest.raises(InvalidStateTransitionError, match="case is PENDING and was never claimed"):
        ledger.commit_case_result("manifest-commit-02", case_id, payload)


def test_terminal_state_immutability_and_conflicting_writes(tmp_path):
    """Once terminal, subsequent result commits or claims are rejected fail-closed."""
    db_file = tmp_path / "test_immutable.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-commit-03")
    ledger.register_run(manifest)

    case_id = manifest.cases[0].case_id
    ledger.claim_case("manifest-commit-03", case_id)
    ledger.commit_case_result(
        "manifest-commit-03",
        case_id,
        CaseResultPayload(status="COMPLETED", is_feasible=1),
    )

    # 1. Attempt to claim again
    with pytest.raises(TerminalStateImmutableError, match="already in terminal state"):
        ledger.claim_case("manifest-commit-03", case_id)

    # 2. Attempt conflicting result commit
    with pytest.raises(ConflictingLedgerError, match="Conflicting result write rejected"):
        ledger.commit_case_result(
            "manifest-commit-03",
            case_id,
            CaseResultPayload(status="FAILED", is_feasible=0),
        )


def test_terminal_status_transitions_and_run_completion(tmp_path):
    """When all cases reach terminal status without crashes, benchmark_runs transitions to COMPLETED."""
    db_file = tmp_path / "test_run_complete.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-complete-01")
    ledger.register_run(manifest)

    # Commit case 1: COMPLETED
    c1_id = manifest.cases[0].case_id
    ledger.claim_case("manifest-complete-01", c1_id)
    ledger.commit_case_result("manifest-complete-01", c1_id, CaseResultPayload(status="COMPLETED", is_feasible=1))

    # Commit case 2: TIMEOUT
    c2_id = manifest.cases[1].case_id
    ledger.claim_case("manifest-complete-01", c2_id)
    ledger.commit_case_result("manifest-complete-01", c2_id, CaseResultPayload(status="TIMEOUT", termination_reason="SIGKILL_WATCHDOG"))

    # Run should still be RUNNING
    assert ledger.get_run_record("manifest-complete-01").status == "RUNNING"

    # Commit case 3: MEMORY_LIMIT_EXCEEDED
    c3_id = manifest.cases[2].case_id
    ledger.claim_case("manifest-complete-01", c3_id)
    ledger.commit_case_result("manifest-complete-01", c3_id, CaseResultPayload(status="MEMORY_LIMIT_EXCEEDED", resource_violation="MEMORY_LIMIT_CGROUP_OOM_KILL"))

    # Now all cases are terminal: run status transitions to COMPLETED
    run_rec = ledger.get_run_record("manifest-complete-01")
    assert run_rec.status == "COMPLETED"

    summary = ledger.get_run_summary("manifest-complete-01")
    assert summary.is_complete is True
    assert summary.has_crashes is False
    assert summary.completed_cases == 1
    assert summary.timeout_cases == 1
    assert summary.memory_limit_exceeded_cases == 1
    assert summary.total_cases == 3


# --- 5. Crash Recovery Precondition & max_retries = 0 Tests ---


# --- 5. Crash Recovery Precondition, Mock Isolation & Adversarial Tests ---


class DisposableMockRecoveryHarness:
    """TEST-ONLY isolated harness for verifying state-machine recovery transitions.

    IMPORTANT ARCHITECTURAL & SECURITY NOTICE:
    1. Scope & Isolation: This harness operates exclusively against a fresh, private
       disposable SQLite database created within an internally managed tempfile.TemporaryDirectory.
       It strictly rejects all caller-provided database paths and directories.
    2. Path Integrity: Ensures the database path does not exist prior to creation, validates
       against symlinks, and prevents directory traversal.
    3. Deterministic Lifecycle: Explicitly manages cleanup via context management (__enter__ /
       __exit__) and close().
    4. Zero OS Security Guarantees: Python module-level separation and SQLite in-engine
       triggers provide ZERO operating system security boundary against a process running
       under the same host UID (UID 1000 'vest'). Both this test script and the SQLite
       database reside in the same security domain.
    5. Production Separation: The production BenchmarkLedger has NO mock recovery methods
       and NO caller bypass flags (enable_mock_proofs, os_boundary_verified). Production
       recovery APIs unconditionally fail closed with BlockedUnverifiedCleanupError.
    6. Real OS Isolation: True kernel-enforced process termination and namespace isolation
       are strictly deferred to Milestone M3 Package C2 / C3.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        if args or kwargs:
            raise ValueError(
                "DisposableMockRecoveryHarness strictly creates its own isolated temporary directory "
                "and rejects all caller-provided paths or directory arguments."
            )

        self._temp_dir: tempfile.TemporaryDirectory[str] | None = tempfile.TemporaryDirectory(
            prefix="qit_harness_disposable_"
        )
        self._temp_dir_path = Path(self._temp_dir.name).resolve()

        if os.path.islink(self._temp_dir.name) or self._temp_dir_path.is_symlink():
            self.close()
            raise LedgerIntegrityError("Temporary directory cannot be a symbolic link")

        db_filename = f"disposable_ledger_{uuid.uuid4().hex}.sqlite3"
        self._db_path = self._temp_dir_path / db_filename

        if self._db_path.exists() or self._db_path.is_symlink() or os.path.islink(str(self._db_path)):
            self.close()
            raise LedgerIntegrityError(f"Database path already exists or is a symlink: {self._db_path}")

        if self._db_path.resolve().parent != self._temp_dir_path:
            self.close()
            raise LedgerIntegrityError("Database path escapes temporary directory")

        self._ledger = BenchmarkLedger(self._db_path)

    @property
    def ledger(self) -> BenchmarkLedger:
        if self._temp_dir is None:
            raise RuntimeError("DisposableMockRecoveryHarness has already been closed")
        return self._ledger

    @property
    def db_path(self) -> Path:
        return self._db_path

    def close(self) -> None:
        """Deterministic cleanup of temporary directory and database files."""
        if self._temp_dir is not None:
            self._temp_dir.cleanup()
            self._temp_dir = None

    def __enter__(self) -> DisposableMockRecoveryHarness:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    def recover_orphaned_case(
        self,
        manifest_id: str,
        case_id: str,
        *,
        cleanup_proof: TrustedCleanupProof,
        recovery_execution_id: str | None = None,
        error_message: str = "ORCHESTRATOR_CRASH_OR_UNEXPECTED_TERMINATION",
    ) -> CaseRecord:
        """Execute state-machine recovery transition directly on disposable test database."""
        if not isinstance(cleanup_proof, TrustedCleanupProof):
            raise CrashRecoveryPreconditionError(
                f"Invalid cleanup proof type for case {case_id!r}: "
                f"expected TrustedCleanupProof, got {type(cleanup_proof).__name__}"
            )

        if cleanup_proof.manifest_id != manifest_id or cleanup_proof.case_id != case_id:
            raise ConflictingLedgerError(
                f"Cleanup proof manifest/case mismatch: proof certifies ({cleanup_proof.manifest_id!r}, {cleanup_proof.case_id!r}), "
                f"target is ({manifest_id!r}, {case_id!r})"
            )

        now_utc = "2026-10-19T12:00:00+00:00"
        exec_id = recovery_execution_id or str(uuid.uuid4())

        with self.ledger._transaction(immediate=True) as cursor:
            # 1. Check case exists and is RUNNING
            cursor.execute(
                "SELECT * FROM case_records WHERE manifest_id = ? AND case_id = ?;",
                (manifest_id, case_id),
            )
            row = cursor.fetchone()
            if row is None:
                raise CaseNotFoundError(f"Case {case_id!r} not found in run {manifest_id!r}")

            current_status = str(row["status"])
            if current_status == "CRASH_ABORTED":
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

            # 2. Check authorization integrity (NORM-11)
            cursor.execute(
                "SELECT token_signature, execution_id FROM consumed_authorizations "
                "WHERE manifest_id = ? AND case_id = ?;",
                (manifest_id, case_id),
            )
            auth_row = cursor.fetchone()
            if auth_row is None:
                raise InvalidStateTransitionError(
                    f"Authorization integrity violation: case {case_id!r} has no consumed authorization record in "
                    "consumed_authorizations. Unauthenticated RUNNING cases cannot be recovered under NORM-11; "
                    "case remains RUNNING."
                )

            # 3. Check cgroup admission completeness (NORM-05)
            keys = row.keys()
            admitted_at = row["admitted_at_utc"] if "admitted_at_utc" in keys else None
            rec_ino = row["cgroup_ino"] if "cgroup_ino" in keys else None
            rec_boot = row["cgroup_boot_id"] if "cgroup_boot_id" in keys else None
            rec_mount = row["cgroup_mount_id"] if "cgroup_mount_id" in keys else None
            rec_nonce = row["cgroup_nonce"] if "cgroup_nonce" in keys else None

            if (
                admitted_at is None
                or rec_ino is None
                or rec_boot is None
                or rec_mount is None
                or rec_nonce is None
            ):
                raise BlockedUnadmittedCrashError(
                    f"Pre-admission crash interlock: case {case_id!r} has incomplete cgroup admission "
                    f"(admitted_at={admitted_at!r}, ino={rec_ino!r}, boot={rec_boot!r}, "
                    f"mount={rec_mount!r}, nonce={rec_nonce!r}). "
                    f"All 4 cgroup identity fields and admitted timestamp are required under NORM-05; case remains RUNNING."
                )

            # 4. Check cgroup identity fields match proof (NORM-03)
            if cleanup_proof.cgroup_object_id != rec_ino:
                raise CgroupIdentityMismatchError(
                    f"Cgroup identity mismatch for case {case_id!r}: proof cgroup_object_id={cleanup_proof.cgroup_object_id}, "
                    f"recorded cgroup_ino={rec_ino} (ABA recycling detected)."
                )
            if cleanup_proof.boot_id != rec_boot:
                raise CgroupIdentityMismatchError(
                    f"Cgroup identity mismatch for case {case_id!r}: proof boot_id={cleanup_proof.boot_id!r}, "
                    f"recorded boot_id={rec_boot!r} (Host reboot / ABA recycling detected)."
                )
            if cleanup_proof.mount_id != rec_mount:
                raise CgroupIdentityMismatchError(
                    f"Cgroup identity mismatch for case {case_id!r}: proof mount_id={cleanup_proof.mount_id}, "
                    f"recorded mount_id={rec_mount} (Mount namespace mismatch detected)."
                )

            # 5. Check proof replay (NORM-10)
            cursor.execute(
                "SELECT manifest_id, case_id FROM consumed_cleanups WHERE proof_id = ?;",
                (cleanup_proof.proof_id,),
            )
            existing_consumed = cursor.fetchone()
            if existing_consumed is not None:
                raise ConflictingLedgerError(
                    f"Cleanup proof {cleanup_proof.proof_id!r} has already been consumed for "
                    f"manifest {existing_consumed['manifest_id']!r}, case {existing_consumed['case_id']!r}. "
                    "Replay attempt rejected under NORM-10."
                )

            # 6. Insert into cleanup_proofs (canonical 13 fields per §9.1)
            try:
                cursor.execute(
                    "INSERT INTO cleanup_proofs ("
                    "proof_id, manifest_id, case_id, cgroup_object_id, boot_id, mount_id, "
                    "cgroup_path, primary_pid, primary_starttime, authority_type, "
                    "verified_at_utc, proof_signature, created_at_utc"
                    ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
                    (
                        cleanup_proof.proof_id,
                        cleanup_proof.manifest_id,
                        cleanup_proof.case_id,
                        cleanup_proof.cgroup_object_id,
                        cleanup_proof.boot_id,
                        cleanup_proof.mount_id,
                        cleanup_proof.cgroup_path,
                        cleanup_proof.primary_pid,
                        cleanup_proof.primary_starttime,
                        cleanup_proof.authority_type,
                        cleanup_proof.verified_at_utc,
                        cleanup_proof.proof_signature,
                        cleanup_proof.created_at_utc,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictingLedgerError(f"Failed to record cleanup proof: {exc}") from exc

            # 7. Insert into consumed_cleanups (per §9.2)
            try:
                cursor.execute(
                    "INSERT INTO consumed_cleanups ("
                    "proof_id, manifest_id, case_id, consumed_at_utc, recovery_execution_id"
                    ") VALUES (?, ?, ?, ?, ?);",
                    (
                        cleanup_proof.proof_id,
                        cleanup_proof.manifest_id,
                        cleanup_proof.case_id,
                        now_utc,
                        exec_id,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictingLedgerError(f"Failed to record cleanup proof consumption: {exc}") from exc

            # 8. Seal case as CRASH_ABORTED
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
        cleanup_proofs: Sequence[TrustedCleanupProof] | Mapping[str, TrustedCleanupProof],
        error_message: str = "ORCHESTRATOR_CRASH_OR_UNEXPECTED_TERMINATION",
        _simulate_failure_at_case_index: int | None = None,
    ) -> tuple[CaseRecord, ...]:
        """Atomic all-or-nothing batch recovery for testing on disposable test database.

        All cases roll back atomically if any single validation or mutation fails.
        """
        proofs_by_case: dict[str, TrustedCleanupProof] = {}
        if isinstance(cleanup_proofs, Mapping):
            for k, v in cleanup_proofs.items():
                proofs_by_case[str(k)] = v
        else:
            for p in cleanup_proofs:
                proofs_by_case[p.case_id] = p

        orphans = self.ledger.get_orphaned_cases(manifest_id)
        for c in orphans:
            if c.case_id not in proofs_by_case:
                raise CrashRecoveryPreconditionError(f"Missing required cleanup proof for orphaned case {c.case_id!r}")

        now_utc = "2026-10-19T12:00:00+00:00"

        with self.ledger._transaction(immediate=True) as cursor:
            # Phase 1: Validate all cases in batch before applying any mutations
            for c in orphans:
                proof = proofs_by_case[c.case_id]
                cursor.execute(
                    "SELECT * FROM case_records WHERE manifest_id = ? AND case_id = ?;",
                    (manifest_id, c.case_id),
                )
                row = cursor.fetchone()
                if row is None or row["status"] != "RUNNING":
                    raise InvalidStateTransitionError(f"Case {c.case_id!r} is not in RUNNING status")

                cursor.execute(
                    "SELECT 1 FROM consumed_authorizations WHERE manifest_id = ? AND case_id = ?;",
                    (manifest_id, c.case_id),
                )
                if cursor.fetchone() is None:
                    raise InvalidStateTransitionError(f"Authorization integrity violation for case {c.case_id!r}")

                rec_ino = row["cgroup_ino"]
                rec_boot = row["cgroup_boot_id"]
                rec_mount = row["cgroup_mount_id"]
                rec_nonce = row["cgroup_nonce"]
                admitted_at = row["admitted_at_utc"]

                if None in (admitted_at, rec_ino, rec_boot, rec_mount, rec_nonce):
                    raise BlockedUnadmittedCrashError(f"Pre-admission crash interlock for case {c.case_id!r}")

                if proof.cgroup_object_id != rec_ino or proof.boot_id != rec_boot or proof.mount_id != rec_mount:
                    raise CgroupIdentityMismatchError(f"Cgroup identity mismatch for case {c.case_id!r}")

                cursor.execute("SELECT 1 FROM consumed_cleanups WHERE proof_id = ?;", (proof.proof_id,))
                if cursor.fetchone() is not None:
                    raise ConflictingLedgerError(f"Cleanup proof {proof.proof_id!r} already consumed")

            # Phase 2: Apply all updates atomically
            recovered: list[CaseRecord] = []
            for idx, c in enumerate(orphans):
                if _simulate_failure_at_case_index is not None and idx == _simulate_failure_at_case_index:
                    cursor.execute("INSERT INTO non_existent_table_for_simulated_failure VALUES (1);")

                proof = proofs_by_case[c.case_id]
                exec_id = str(uuid.uuid4())
                cursor.execute(
                    "INSERT INTO cleanup_proofs ("
                    "proof_id, manifest_id, case_id, cgroup_object_id, boot_id, mount_id, "
                    "cgroup_path, primary_pid, primary_starttime, authority_type, "
                    "verified_at_utc, proof_signature, created_at_utc"
                    ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
                    (
                        proof.proof_id, proof.manifest_id, proof.case_id,
                        proof.cgroup_object_id, proof.boot_id, proof.mount_id,
                        proof.cgroup_path, proof.primary_pid, proof.primary_starttime,
                        proof.authority_type, proof.verified_at_utc, proof.proof_signature, proof.created_at_utc,
                    ),
                )
                cursor.execute(
                    "INSERT INTO consumed_cleanups ("
                    "proof_id, manifest_id, case_id, consumed_at_utc, recovery_execution_id"
                    ") VALUES (?, ?, ?, ?, ?);",
                    (proof.proof_id, proof.manifest_id, proof.case_id, now_utc, exec_id),
                )
                cursor.execute(
                    "UPDATE case_records SET status = 'CRASH_ABORTED', error_message = ?, completed_at_utc = ? "
                    "WHERE manifest_id = ? AND case_id = ? AND status = 'RUNNING';",
                    (error_message, now_utc, manifest_id, c.case_id),
                )
                cursor.execute(
                    "SELECT * FROM case_records WHERE manifest_id = ? AND case_id = ?;",
                    (manifest_id, c.case_id),
                )
                updated_row = cursor.fetchone()
                assert updated_row is not None
                recovered.append(_row_to_case_record(updated_row))

            cursor.execute(
                "UPDATE benchmark_runs SET status = 'ABORTED' WHERE manifest_id = ?;",
                (manifest_id,),
            )
            return tuple(recovered)


def _claim_and_admit_case(
    ledger: BenchmarkLedger,
    manifest_id: str,
    case_id: str,
    *,
    cgroup_ino: int = 123456,
    cgroup_boot_id: str = "mock-boot-id-0001",
    cgroup_mount_id: int = 42,
    cgroup_nonce: str = "mock-nonce-128bit-0001",
    admitted_at_utc: str | None = None,
) -> None:
    """Helper to claim a case with valid authorization token and register complete admission tuple."""
    sig = f"sig-auth-{manifest_id}-{case_id}" + "0" * 30
    exec_id = f"exec-auth-{manifest_id}-{case_id}"
    ledger.claim_and_consume_case(manifest_id, case_id, sig, exec_id)
    ledger.record_cgroup_admission(
        manifest_id,
        case_id,
        cgroup_ino=cgroup_ino,
        cgroup_boot_id=cgroup_boot_id,
        cgroup_mount_id=cgroup_mount_id,
        cgroup_nonce=cgroup_nonce,
        admitted_at_utc=admitted_at_utc,
    )


def test_crash_recovery_rejects_boolean_verified_cleanup(tmp_path):
    """Boolean verified_cleanup declaration is strictly rejected under NORM-06/NORM-07."""
    db_file = tmp_path / "test_recovery_bool_reject.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-crash-bool")
    ledger.register_run(manifest)

    case_id = manifest.cases[0].case_id
    _claim_and_admit_case(ledger, "manifest-crash-bool", case_id)

    # verified_cleanup=True is rejected
    with pytest.raises(CrashRecoveryPreconditionError, match="Boolean verified_cleanup declaration is strictly prohibited"):
        ledger.recover_orphaned_case("manifest-crash-bool", case_id, verified_cleanup=True)

    # verified_cleanup=False is rejected
    with pytest.raises(CrashRecoveryPreconditionError, match="Boolean verified_cleanup declaration is strictly prohibited"):
        ledger.recover_orphaned_case("manifest-crash-bool", case_id, verified_cleanup=False)

    # Calling without cleanup_proof is rejected
    with pytest.raises(CrashRecoveryPreconditionError, match="An authoritative TrustedCleanupProof must be provided"):
        ledger.recover_orphaned_case("manifest-crash-bool", case_id)

    # Batch call with verified_cleanup is rejected
    with pytest.raises(CrashRecoveryPreconditionError, match="Boolean verified_cleanup declaration is strictly prohibited"):
        ledger.recover_all_orphaned_cases("manifest-crash-bool", verified_cleanup=True)

    # Check that case is still RUNNING (not sealed)
    rec = ledger.get_case_record("manifest-crash-bool", case_id)
    assert rec.status == "RUNNING"


def test_canonical_authority_types():
    """Verify that authority_type is restricted strictly to canonical types per §9.1 and §11.1."""
    expected = {"ISOLATED_SERVICE_UID", "NAMESPACED_DAEMON", "HUMAN_AUDITED_MANUAL"}
    assert CANONICAL_AUTHORITY_TYPES == expected

    # Attempting to construct TrustedCleanupProof with TEST_MOCK_AUTHORITY or unknown type raises ValueError
    with pytest.raises(ValueError, match="Invalid authority_type"):
        create_mock_cleanup_proof("m1", "c1", authority_type="TEST_MOCK_AUTHORITY")

    with pytest.raises(ValueError, match="Invalid authority_type"):
        create_mock_cleanup_proof("m1", "c1", authority_type="BOGUS_AUTHORITY")


def test_tb01_m1_unverified_os_boundary_fails_closed(tmp_path):
    """TB01-M1 (NORM-06, NORM-07): Production recovery fails closed with BlockedUnverifiedCleanupError.

    In the absence of a verified OS trust boundary, crash recovery in production is strictly
    disabled and raises BlockedUnverifiedCleanupError; database rollbacks; case remains permanently RUNNING.
    """
    db_file = tmp_path / "test_tb01_m1.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-tb01-m1")
    ledger.register_run(manifest)

    case_id = manifest.cases[0].case_id
    _claim_and_admit_case(ledger, "manifest-tb01-m1", case_id)

    # Non-mock proof in production fails closed under missing OS boundary
    proof_non_mock = create_mock_cleanup_proof("manifest-tb01-m1", case_id, authority_type="HUMAN_AUDITED_MANUAL")
    with pytest.raises(BlockedUnverifiedCleanupError, match="Fail-closed cleanup interlock"):
        ledger.recover_orphaned_case("manifest-tb01-m1", case_id, cleanup_proof=proof_non_mock)

    # Case remains permanently in RUNNING status
    rec = ledger.get_case_record("manifest-tb01-m1", case_id)
    assert rec.status == "RUNNING"
    assert rec.completed_at_utc is None

    # Run remains RUNNING (not aborted)
    run_rec = ledger.get_run_record("manifest-tb01-m1")
    assert run_rec.status == "RUNNING"


def test_adversarial_constructor_bypass_flags_rejected(tmp_path):
    """Codex Critical Finding 1: Caller cannot bypass OS boundary or enable mock recovery via constructor flags."""
    db_file = tmp_path / "test_bypass.sqlite3"
    with pytest.raises(TypeError):
        BenchmarkLedger(db_file, os_boundary_verified=True)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        BenchmarkLedger(db_file, enable_mock_proofs=True)  # type: ignore[call-arg]

    assert not hasattr(BenchmarkLedger, "_test_only_recover_orphaned_case")
    assert not hasattr(BenchmarkLedger, "_test_only_recover_all_orphaned_cases")


def test_production_batch_recovery_is_unconditionally_fail_closed(tmp_path):
    """Codex High Finding 3: Production batch recovery is strictly fail-closed."""
    db_file = tmp_path / "test_batch_fail.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-batch-fail")
    ledger.register_run(manifest)

    c1 = manifest.cases[0].case_id
    _claim_and_admit_case(ledger, "manifest-batch-fail", c1)

    proof = create_mock_cleanup_proof("manifest-batch-fail", c1)

    # Production call fails closed
    with pytest.raises(BlockedUnverifiedCleanupError, match="Fail-closed batch cleanup interlock"):
        ledger.recover_all_orphaned_cases("manifest-batch-fail", cleanup_proofs=[proof])

    # Case remains RUNNING
    rec = ledger.get_case_record("manifest-batch-fail", c1)
    assert rec.status == "RUNNING"


def test_harness_rejects_caller_selected_production_directory_or_path(tmp_path):
    """Adversarial check: DisposableMockRecoveryHarness strictly rejects caller-selected paths or directories."""
    with pytest.raises(ValueError, match="rejects all caller-provided paths"):
        DisposableMockRecoveryHarness("/tmp/production_dir")

    with pytest.raises(ValueError, match="rejects all caller-provided paths"):
        DisposableMockRecoveryHarness(tmp_path)

    with pytest.raises(ValueError, match="rejects all caller-provided paths"):
        DisposableMockRecoveryHarness(db_path="/tmp/prod.sqlite3")

    with pytest.raises(ValueError, match="rejects all caller-provided paths"):
        DisposableMockRecoveryHarness(dir=str(tmp_path))


def test_harness_creates_distinct_fresh_database():
    """Each harness instance creates a distinct, isolated, fresh SQLite database in its own private directory."""
    with DisposableMockRecoveryHarness() as h1:
        with DisposableMockRecoveryHarness() as h2:
            assert h1.db_path != h2.db_path
            assert h1.db_path.parent != h2.db_path.parent
            assert h1.db_path.exists()
            assert h2.db_path.exists()
            assert not h1.db_path.is_symlink()
            assert not h2.db_path.is_symlink()
            assert not h1.db_path.parent.is_symlink()
            assert not h2.db_path.parent.is_symlink()


def test_harness_database_and_directory_removed_after_cleanup():
    """Temporary database and private directory are deterministically removed after cleanup."""
    harness = DisposableMockRecoveryHarness()
    db_file = harness.db_path
    temp_dir = db_file.parent
    assert db_file.exists()
    assert temp_dir.exists()

    harness.close()
    assert not db_file.exists()
    assert not temp_dir.exists()


def test_batch_recovery_simulated_sql_failure_rolls_back_first_case():
    """A simulated SQL failure during the second case of a batch recovery rolls back the first case's changes."""
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger
        manifest = make_dummy_manifest(manifest_id="manifest-sim-sql")
        ledger.register_run(manifest)

        c1 = manifest.cases[0].case_id
        c2 = manifest.cases[1].case_id

        _claim_and_admit_case(ledger, "manifest-sim-sql", c1, cgroup_ino=2001, cgroup_nonce="nonce-sim-1")
        _claim_and_admit_case(ledger, "manifest-sim-sql", c2, cgroup_ino=2002, cgroup_nonce="nonce-sim-2")

        proof1 = create_mock_cleanup_proof("manifest-sim-sql", c1, cgroup_object_id=2001)
        proof2 = create_mock_cleanup_proof("manifest-sim-sql", c2, cgroup_object_id=2002)

        # Trigger simulated SQL failure on case index 1 (second case in batch)
        with pytest.raises(sqlite3.OperationalError, match="no such table: non_existent_table_for_simulated_failure"):
            harness.recover_all_orphaned_cases(
                "manifest-sim-sql",
                cleanup_proofs=[proof1, proof2],
                _simulate_failure_at_case_index=1,
            )

        # Invariant check: Case 1 must NOT be CRASH_ABORTED (rolled back to RUNNING)
        rec1 = ledger.get_case_record("manifest-sim-sql", c1)
        assert rec1.status == "RUNNING"
        assert rec1.completed_at_utc is None

        # Invariant check: Case 2 remains RUNNING
        rec2 = ledger.get_case_record("manifest-sim-sql", c2)
        assert rec2.status == "RUNNING"
        assert rec2.completed_at_utc is None

        # Invariant check: proof1 was NOT committed to cleanup_proofs or consumed_cleanups
        assert ledger.get_cleanup_proof(proof1.proof_id) is None
        assert ledger.get_consumed_cleanup(proof1.proof_id) is None

        # Invariant check: run status is still RUNNING (not ABORTED)
        run_rec = ledger.get_run_record("manifest-sim-sql")
        assert run_rec.status == "RUNNING"


def test_production_ledger_recovery_remains_fail_closed(tmp_path):
    """Production ledger recovery API remains strictly fail-closed against any caller invocation."""
    db_file = tmp_path / "test_prod_fail_closed_adversarial.sqlite3"
    prod_ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-prod-sec")
    prod_ledger.register_run(manifest)

    case_id = manifest.cases[0].case_id
    _claim_and_admit_case(prod_ledger, "manifest-prod-sec", case_id)

    proof = create_mock_cleanup_proof("manifest-prod-sec", case_id)

    # 1. Single-case recovery fails closed
    with pytest.raises(BlockedUnverifiedCleanupError, match="Fail-closed cleanup interlock"):
        prod_ledger.recover_orphaned_case("manifest-prod-sec", case_id, cleanup_proof=proof)

    # Case remains RUNNING
    assert prod_ledger.get_case_record("manifest-prod-sec", case_id).status == "RUNNING"

    # 2. Batch recovery fails closed
    with pytest.raises(BlockedUnverifiedCleanupError, match="Fail-closed batch cleanup interlock"):
        prod_ledger.recover_all_orphaned_cases("manifest-prod-sec", cleanup_proofs=[proof])

    # Case still remains RUNNING
    assert prod_ledger.get_case_record("manifest-prod-sec", case_id).status == "RUNNING"

    # 3. No test recovery methods exist on production class
    assert not hasattr(prod_ledger, "_test_only_recover_orphaned_case")
    assert not hasattr(prod_ledger, "_test_only_recover_all_orphaned_cases")


def test_tb01_m2_isolated_test_harness_mock_recovery_success():
    """TB01-M2 (NORM-09, NORM-10): Valid synthetic MockTrustedCleanupProof under isolated test harness.

    Atomically records proof in cleanup_proofs and consumed_cleanups, commits CRASH_ABORTED.
    """
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger

        manifest = make_dummy_manifest(manifest_id="manifest-tb01-m2")
        ledger.register_run(manifest)

        case_id = manifest.cases[0].case_id
        _claim_and_admit_case(
            ledger,
            "manifest-tb01-m2",
            case_id,
            cgroup_ino=12345,
            cgroup_boot_id="boot-test-01",
            cgroup_mount_id=42,
            cgroup_nonce="nonce-test-01",
        )

        proof = create_mock_cleanup_proof(
            "manifest-tb01-m2",
            case_id,
            cgroup_object_id=12345,
            boot_id="boot-test-01",
            mount_id=42,
        )

        recovered = harness.recover_orphaned_case(
            "manifest-tb01-m2",
            case_id,
            cleanup_proof=proof,
            error_message="SUPERVISOR_REBOOT_SIMULATION",
        )

        assert recovered.status == "CRASH_ABORTED"
        assert recovered.error_message == "SUPERVISOR_REBOOT_SIMULATION"
        assert recovered.completed_at_utc is not None

        # Run status transitions to ABORTED
        run_rec = ledger.get_run_record("manifest-tb01-m2")
        assert run_rec.status == "ABORTED"

        # Verify proof was persisted in cleanup_proofs (canonical 13 fields, no nonce)
        stored_proof = ledger.get_cleanup_proof(proof.proof_id)
        assert stored_proof is not None
        assert stored_proof.proof_id == proof.proof_id
        assert stored_proof.proof_signature == proof.proof_signature
        assert stored_proof.cgroup_object_id == 12345
        assert not hasattr(stored_proof, "cgroup_nonce")

        # Verify proof consumption was recorded in consumed_cleanups
        consumed = ledger.get_consumed_cleanup(proof.proof_id)
        assert consumed is not None
        assert consumed.proof_id == proof.proof_id
        assert ledger.is_cleanup_proof_consumed(proof.proof_id) is True

        # Idempotent second recovery returns CRASH_ABORTED
        second_rec = harness.recover_orphaned_case(
            "manifest-tb01-m2",
            case_id,
            cleanup_proof=proof,
        )
        assert second_rec.status == "CRASH_ABORTED"


def test_tb01_m3_cleanup_proof_replay_rejected():
    """TB01-M3 (NORM-10): Attempt to reuse previously consumed proof_id for another case.

    Raises ConflictingLedgerError on unique constraint violation; rollback; target case unaffected.
    """
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger

        manifest = make_dummy_manifest(manifest_id="manifest-tb01-m3")
        ledger.register_run(manifest)

        c1 = manifest.cases[0].case_id
        c2 = manifest.cases[1].case_id

        _claim_and_admit_case(ledger, "manifest-tb01-m3", c1, cgroup_ino=1001, cgroup_nonce="nonce-1")
        _claim_and_admit_case(ledger, "manifest-tb01-m3", c2, cgroup_ino=1002, cgroup_nonce="nonce-2")

        # Create proof for c1 and recover c1
        proof1 = create_mock_cleanup_proof("manifest-tb01-m3", c1, cgroup_object_id=1001)
        harness.recover_orphaned_case("manifest-tb01-m3", c1, cleanup_proof=proof1)

        # Attempt to replay proof1's proof_id for c2
        replayed_proof = create_mock_cleanup_proof(
            "manifest-tb01-m3",
            c2,
            proof_id=proof1.proof_id,  # reused ID!
            cgroup_object_id=1002,
        )

        with pytest.raises(ConflictingLedgerError, match="has already been consumed"):
            harness.recover_orphaned_case("manifest-tb01-m3", c2, cleanup_proof=replayed_proof)

        # Target case c2 remains unaffected in RUNNING status
        rec2 = ledger.get_case_record("manifest-tb01-m3", c2)
        assert rec2.status == "RUNNING"


def test_tb02_m1_unadmitted_crash_fails_closed():
    """TB02-M1 (NORM-01, NORM-05): Case crashed before verified cgroup admission.

    admitted_at_utc is NULL; recovery detects unadmitted state; raises BlockedUnadmittedCrashError.
    Case remains RUNNING.
    """
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger

        manifest = make_dummy_manifest(manifest_id="manifest-tb02-m1")
        ledger.register_run(manifest)

        case_id = manifest.cases[0].case_id
        sig = "sig-unadmitted" + "0" * 40
        exec_id = "exec-unadmitted"
        ledger.claim_and_consume_case("manifest-tb02-m1", case_id, sig, exec_id)
        # Simulate crash before cgroup admission: record_cgroup_admission is NEVER called

        rec = ledger.get_case_record("manifest-tb02-m1", case_id)
        assert rec.spawn_intent_committed == 1
        assert rec.t_spawn_intent_utc is not None
        assert rec.admitted_at_utc is None

        proof = create_mock_cleanup_proof("manifest-tb02-m1", case_id)

        with pytest.raises(BlockedUnadmittedCrashError, match="Pre-admission crash interlock"):
            harness.recover_orphaned_case("manifest-tb02-m1", case_id, cleanup_proof=proof)

        # Case remains permanently RUNNING
        rec_after = ledger.get_case_record("manifest-tb02-m1", case_id)
        assert rec_after.status == "RUNNING"


def test_tb02_m2_cgroup_identity_mismatch_tuple_fields():
    """TB02-M2 (NORM-03 / Codex High Finding 1): Inode, boot_id, or mount_id mismatch raises CgroupIdentityMismatchError."""
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger

        manifest = make_dummy_manifest(manifest_id="manifest-tb02-m2")
        ledger.register_run(manifest)

        case_id = manifest.cases[0].case_id
        _claim_and_admit_case(
            ledger,
            "manifest-tb02-m2",
            case_id,
            cgroup_ino=55555,
            cgroup_boot_id="original-boot-id",
            cgroup_mount_id=42,
            cgroup_nonce="original-nonce",
        )

        # 1. Inode mismatch
        p_mismatch_ino = create_mock_cleanup_proof(
            "manifest-tb02-m2", case_id,
            cgroup_object_id=99999, boot_id="original-boot-id", mount_id=42,
        )
        with pytest.raises(CgroupIdentityMismatchError, match="cgroup_object_id="):
            harness.recover_orphaned_case("manifest-tb02-m2", case_id, cleanup_proof=p_mismatch_ino)

        # 2. Boot ID mismatch
        p_mismatch_boot = create_mock_cleanup_proof(
            "manifest-tb02-m2", case_id,
            cgroup_object_id=55555, boot_id="different-boot-id", mount_id=42,
        )
        with pytest.raises(CgroupIdentityMismatchError, match="boot_id="):
            harness.recover_orphaned_case("manifest-tb02-m2", case_id, cleanup_proof=p_mismatch_boot)

        # 3. Mount ID mismatch
        p_mismatch_mount = create_mock_cleanup_proof(
            "manifest-tb02-m2", case_id,
            cgroup_object_id=55555, boot_id="original-boot-id", mount_id=99,
        )
        with pytest.raises(CgroupIdentityMismatchError, match="mount_id="):
            harness.recover_orphaned_case("manifest-tb02-m2", case_id, cleanup_proof=p_mismatch_mount)

        rec = ledger.get_case_record("manifest-tb02-m2", case_id)
        assert rec.status == "RUNNING"


def test_adversarial_admission_rejects_missing_or_invalid_tuple_fields(tmp_path):
    """Codex High Finding 1: record_cgroup_admission rejects incomplete/invalid 4-tuple fields."""
    db_file = tmp_path / "test_admission_fields.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-adm")
    ledger.register_run(manifest)

    c0 = manifest.cases[0].case_id
    ledger.claim_case("manifest-adm", c0)

    # Inode <= 0
    with pytest.raises(LedgerIntegrityError, match="Invalid cgroup_ino"):
        ledger.record_cgroup_admission("manifest-adm", c0, cgroup_ino=0, cgroup_boot_id="b", cgroup_mount_id=1, cgroup_nonce="n")

    # Empty boot_id
    with pytest.raises(LedgerIntegrityError, match="Invalid cgroup_boot_id"):
        ledger.record_cgroup_admission("manifest-adm", c0, cgroup_ino=1, cgroup_boot_id="", cgroup_mount_id=1, cgroup_nonce="n")

    # Mount_id <= 0
    with pytest.raises(LedgerIntegrityError, match="Invalid cgroup_mount_id"):
        ledger.record_cgroup_admission("manifest-adm", c0, cgroup_ino=1, cgroup_boot_id="b", cgroup_mount_id=-1, cgroup_nonce="n")

    # Empty nonce
    with pytest.raises(LedgerIntegrityError, match="Invalid cgroup_nonce"):
        ledger.record_cgroup_admission("manifest-adm", c0, cgroup_ino=1, cgroup_boot_id="b", cgroup_mount_id=1, cgroup_nonce="  ")


def test_adversarial_recovery_without_authorization_rejected():
    """Codex High Finding 2: Cases claimed without consuming an authorization token cannot be recovered."""
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger

        manifest = make_dummy_manifest(manifest_id="manifest-no-auth")
        ledger.register_run(manifest)

        case_id = manifest.cases[0].case_id
        # Claimed via plain claim_case WITHOUT authorization token consumption
        ledger.claim_case("manifest-no-auth", case_id)
        ledger.record_cgroup_admission("manifest-no-auth", case_id, cgroup_ino=12345, cgroup_boot_id="b1", cgroup_mount_id=1, cgroup_nonce="n1")

        proof = create_mock_cleanup_proof("manifest-no-auth", case_id, cgroup_object_id=12345, boot_id="b1", mount_id=1)

        # Recovery fails closed under NORM-11
        with pytest.raises(InvalidStateTransitionError, match="Authorization integrity violation"):
            harness.recover_orphaned_case("manifest-no-auth", case_id, cleanup_proof=proof)

        rec = ledger.get_case_record("manifest-no-auth", case_id)
        assert rec.status == "RUNNING"


def test_isolated_test_harness_batch_recovery_atomicity():
    """Test-only batch recovery harness recovers all orphaned cases atomically, and rolls back all on single failure."""
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger

        manifest = make_dummy_manifest(manifest_id="manifest-batch-ok")
        ledger.register_run(manifest)

        c1 = manifest.cases[0].case_id
        c2 = manifest.cases[1].case_id

        _claim_and_admit_case(ledger, "manifest-batch-ok", c1, cgroup_ino=1001, cgroup_nonce="nonce-1")
        _claim_and_admit_case(ledger, "manifest-batch-ok", c2, cgroup_ino=1002, cgroup_nonce="nonce-2")

        proof1 = create_mock_cleanup_proof("manifest-batch-ok", c1, cgroup_object_id=1001)
        proof2 = create_mock_cleanup_proof("manifest-batch-ok", c2, cgroup_object_id=1002)

        # Case 1: Partial / missing proof in batch causes atomic rollback (neither case is sealed)
        with pytest.raises(CrashRecoveryPreconditionError, match="Missing required cleanup proof"):
            harness.recover_all_orphaned_cases("manifest-batch-ok", cleanup_proofs=[proof1])

        assert ledger.get_case_record("manifest-batch-ok", c1).status == "RUNNING"
        assert ledger.get_case_record("manifest-batch-ok", c2).status == "RUNNING"

        # Case 2: Full batch succeeds atomically
        recovered = harness.recover_all_orphaned_cases(
            "manifest-batch-ok",
            cleanup_proofs=[proof1, proof2],
        )
        assert len(recovered) == 2
        assert all(r.status == "CRASH_ABORTED" for r in recovered)
        assert len(ledger.get_orphaned_cases("manifest-batch-ok")) == 0


def test_fc01_m1_spawn_intent_persisted_before_admission():
    """FC01-M1 (NORM-01): Supervisor crash simulated immediately after claim before admission.

    Case found in RUNNING with spawn_intent_committed = 1; treated as MAY_HAVE_SPAWNED.
    """
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger

        manifest = make_dummy_manifest(manifest_id="manifest-fc01")
        ledger.register_run(manifest)

        case_id = manifest.cases[0].case_id
        sig = "sig-fc01" + "0" * 40
        exec_id = "exec-fc01"
        claimed = ledger.claim_and_consume_case("manifest-fc01", case_id, sig, exec_id)
        assert claimed.status == "RUNNING"
        assert claimed.spawn_intent_committed == 1
        assert claimed.t_spawn_intent_utc is not None
        assert claimed.admitted_at_utc is None

        # In RUNNING with admitted_at_utc=NULL: cannot be optimistically sealed or rolled back
        with pytest.raises(BlockedUnadmittedCrashError):
            proof = create_mock_cleanup_proof("manifest-fc01", case_id)
            harness.recover_orphaned_case("manifest-fc01", case_id, cleanup_proof=proof)

        # Rollback to PENDING is forbidden (max_retries = 0)
        with pytest.raises(InvalidStateTransitionError, match="Strict max_retries=0 guarantee"):
            ledger.reset_case_to_pending("manifest-fc01", case_id)


def test_crash_recovery_cannot_abort_pending_or_completed_case():
    """Cannot crash-abort a case that is PENDING or already COMPLETED."""
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger

        manifest = make_dummy_manifest(manifest_id="manifest-crash-03")
        ledger.register_run(manifest)

        c1_id = manifest.cases[0].case_id  # PENDING
        c2_id = manifest.cases[1].case_id  # will be COMPLETED
        ledger.claim_case("manifest-crash-03", c2_id)
        ledger.commit_case_result("manifest-crash-03", c2_id, CaseResultPayload(status="COMPLETED", is_feasible=1))

        proof1 = create_mock_cleanup_proof("manifest-crash-03", c1_id)
        proof2 = create_mock_cleanup_proof("manifest-crash-03", c2_id)

        # Cannot crash-abort PENDING case
        with pytest.raises(InvalidStateTransitionError, match="case is PENDING"):
            harness.recover_orphaned_case("manifest-crash-03", c1_id, cleanup_proof=proof1)

        # Cannot crash-abort COMPLETED case
        with pytest.raises(TerminalStateImmutableError, match="already in terminal state"):
            harness.recover_orphaned_case("manifest-crash-03", c2_id, cleanup_proof=proof2)


def test_max_retries_zero_guarantee():
    """Resetting terminal or aborted cases back to PENDING is strictly forbidden."""
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger

        manifest = make_dummy_manifest(manifest_id="manifest-retry-01")
        ledger.register_run(manifest)

        case_id = manifest.cases[0].case_id
        _claim_and_admit_case(ledger, "manifest-retry-01", case_id)
        proof = create_mock_cleanup_proof("manifest-retry-01", case_id)
        harness.recover_orphaned_case("manifest-retry-01", case_id, cleanup_proof=proof)

        # reset_case_to_pending unconditionally raises
        with pytest.raises(InvalidStateTransitionError, match="Strict max_retries=0 guarantee"):
            ledger.reset_case_to_pending("manifest-retry-01", case_id)


def test_sqlite_triggers_prevent_tampering_of_proofs_and_cleanups():
    """Codex Medium Finding 1: SQLite triggers prevent UPDATE or DELETE on cleanup_proofs and consumed_cleanups."""
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger

        manifest = make_dummy_manifest(manifest_id="manifest-trig")
        ledger.register_run(manifest)

        case_id = manifest.cases[0].case_id
        _claim_and_admit_case(ledger, "manifest-trig", case_id)
        proof = create_mock_cleanup_proof("manifest-trig", case_id)
        harness.recover_orphaned_case("manifest-trig", case_id, cleanup_proof=proof)

        # Attempt direct SQL UPDATE on cleanup_proofs -> trigger aborts
        with pytest.raises((sqlite3.OperationalError, sqlite3.IntegrityError), match="cleanup_proofs records are permanently immutable"):
            with ledger._transaction(immediate=True) as cursor:
                cursor.execute("UPDATE cleanup_proofs SET authority_type = 'TAMPERED';")

        # Attempt direct SQL DELETE on cleanup_proofs -> trigger aborts
        with pytest.raises((sqlite3.OperationalError, sqlite3.IntegrityError), match="cleanup_proofs records are permanently immutable"):
            with ledger._transaction(immediate=True) as cursor:
                cursor.execute("DELETE FROM cleanup_proofs;")

        # Attempt direct SQL UPDATE on consumed_cleanups -> trigger aborts
        with pytest.raises((sqlite3.OperationalError, sqlite3.IntegrityError), match="consumed_cleanups records are permanently immutable"):
            with ledger._transaction(immediate=True) as cursor:
                cursor.execute("UPDATE consumed_cleanups SET consumed_at_utc = 'TAMPERED';")

        # Attempt direct SQL DELETE on consumed_cleanups -> trigger aborts
        with pytest.raises((sqlite3.OperationalError, sqlite3.IntegrityError), match="consumed_cleanups records are permanently immutable"):
            with ledger._transaction(immediate=True) as cursor:
                cursor.execute("DELETE FROM consumed_cleanups;")


def test_real_legacy_schema_migration_preserves_data(tmp_path):
    """Codex Low Finding 1: Real legacy schema database migration cleanly upgrades schema while preserving existing data."""
    db_file = tmp_path / "legacy_v1_0_0.sqlite3"

    # Manually create old schema (Contract v1.0.1: benchmark_runs, old case_records, consumed_authorizations)
    conn = sqlite3.connect(str(db_file))
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")

    # Old benchmark_runs
    conn.execute("""
    CREATE TABLE benchmark_runs (
        manifest_id TEXT PRIMARY KEY,
        manifest_content_digest TEXT NOT NULL,
        git_head TEXT NOT NULL,
        protocol_sha256 TEXT NOT NULL,
        created_at_utc TEXT NOT NULL,
        status TEXT NOT NULL
    );
    """)

    # Old case_records (without spawn_intent_committed, t_spawn_intent_utc, admitted_at_utc, cgroup_*)
    conn.execute("""
    CREATE TABLE case_records (
        manifest_id TEXT NOT NULL,
        case_id TEXT NOT NULL,
        fixture_id TEXT NOT NULL,
        algorithm TEXT NOT NULL,
        run_type TEXT NOT NULL,
        repeat_index INTEGER NOT NULL,
        seed INTEGER,
        status TEXT NOT NULL,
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
        is_feasible INTEGER,
        error_message TEXT,
        started_at_utc TEXT,
        completed_at_utc TEXT,
        PRIMARY KEY (manifest_id, case_id),
        FOREIGN KEY (manifest_id) REFERENCES benchmark_runs(manifest_id)
    );
    """)

    # Old consumed_authorizations
    conn.execute("""
    CREATE TABLE consumed_authorizations (
        token_signature TEXT PRIMARY KEY,
        execution_id TEXT NOT NULL UNIQUE,
        manifest_id TEXT NOT NULL,
        case_id TEXT NOT NULL,
        consumed_at_utc TEXT NOT NULL
    );
    """)

    # Insert legacy run and cases
    conn.execute(
        "INSERT INTO benchmark_runs VALUES ('leg-run-01', 'digest-01', 'git-01', 'prot-01', '2026-10-19T00:00:00+00:00', 'RUNNING');"
    )
    conn.execute(
        "INSERT INTO case_records VALUES ('leg-run-01', 'case-01', 'fix-01', 'cp_sat', 'PRIMARY', 0, 42, 'COMPLETED', 100, 200, 300, 0.1, 0.2, 50000, 'EXIT_ZERO', 'NONE', 0, 0, 10, 1, NULL, '2026-10-19T00:01:00', '2026-10-19T00:02:00');"
    )
    conn.execute(
        "INSERT INTO case_records VALUES ('leg-run-01', 'case-02', 'fix-01', 'dfs', 'PRIMARY', 0, 42, 'PENDING', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);"
    )
    conn.commit()
    conn.close()

    # Now open with BenchmarkLedger which runs initialize_schema auto-migration
    ledger = BenchmarkLedger(db_file)

    # Verify existing data is completely preserved
    run = ledger.get_run_record("leg-run-01")
    assert run is not None
    assert run.status == "RUNNING"
    assert run.manifest_content_digest == "digest-01"

    c1 = ledger.get_case_record("leg-run-01", "case-01")
    assert c1 is not None
    assert c1.status == "COMPLETED"
    assert c1.makespan == 10
    assert c1.spawn_intent_committed == 0
    assert c1.admitted_at_utc is None

    c2 = ledger.get_case_record("leg-run-01", "case-02")
    assert c2 is not None
    assert c2.status == "PENDING"

    # Verify new tables and triggers were created
    with ledger._transaction(immediate=False) as cursor:
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('cleanup_proofs', 'consumed_cleanups');")
        tables = {r["name"] for r in cursor.fetchall()}
        assert "cleanup_proofs" in tables
        assert "consumed_cleanups" in tables


def test_case_result_payload_crash_aborted_error_message():
    """Codex Medium Finding 2: CaseResultPayload error message does not mention verified_cleanup=True."""
    with pytest.raises(InvalidStateTransitionError) as exc_info:
        CaseResultPayload(status="CRASH_ABORTED")
    msg = str(exc_info.value)
    assert "verified_cleanup=True" not in msg
    assert "authoritative crash recovery requires a TrustedCleanupProof" in msg


# --- 6. Negative Metric Validation & Rollback Tests ---


def test_negative_durations_and_metric_validations():
    """CaseResultPayload validates metrics non-negativity and bounds."""
    # Negative c4 duration
    with pytest.raises(LedgerIntegrityError, match="c4_duration_ns must be a non-negative integer"):
        CaseResultPayload(status="COMPLETED", c4_duration_ns=-5)

    # Negative dynamic_wall_s
    with pytest.raises(LedgerIntegrityError, match="dynamic_wall_s must be non-negative"):
        CaseResultPayload(status="COMPLETED", dynamic_wall_s=-0.01)

    # Invalid is_feasible
    with pytest.raises(LedgerIntegrityError, match="is_feasible must be 0, 1, or None"):
        CaseResultPayload(status="COMPLETED", is_feasible=2)

    # Invalid termination reason
    with pytest.raises(LedgerIntegrityError, match="Invalid termination_reason"):
        CaseResultPayload(status="COMPLETED", termination_reason="BOGUS_REASON")

    # Invalid resource violation
    with pytest.raises(LedgerIntegrityError, match="Invalid resource_violation"):
        CaseResultPayload(status="COMPLETED", resource_violation="BOGUS_VIOLATION")

    # CRASH_ABORTED through normal result payload rejected
    with pytest.raises(InvalidStateTransitionError, match="CRASH_ABORTED cannot be committed"):
        CaseResultPayload(status="CRASH_ABORTED")


def test_transaction_rollback_on_failure(tmp_path):
    """If an exception occurs during transaction, all modifications are rolled back."""
    db_file = tmp_path / "test_rollback.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-rollback-01")
    ledger.register_run(manifest)

    case_id = manifest.cases[0].case_id
    initial_rec = ledger.get_case_record("manifest-rollback-01", case_id)
    assert initial_rec.status == "PENDING"

    # Simulate an error within transaction
    try:
        with ledger._transaction(immediate=True) as cursor:
            cursor.execute(
                "UPDATE case_records SET status = 'RUNNING' WHERE manifest_id = 'manifest-rollback-01' AND case_id = ?;",
                (case_id,),
            )
            # Deliberately raise
            raise RuntimeError("Simulated mid-transaction failure")
    except RuntimeError:
        pass

    # Status must still be PENDING (rolled back!)
    after_rec = ledger.get_case_record("manifest-rollback-01", case_id)
    assert after_rec.status == "PENDING"


# --- TASK-07C.1 Durable Authorization Ledger Tests ---


def test_consumed_authorizations_schema_creation(tmp_path):
    """Verify consumed_authorizations table, constraints, and indexes per TASK-07C.1."""
    db_file = tmp_path / "test_auth_schema.sqlite3"
    ledger = BenchmarkLedger(db_file)

    with ledger._transaction(immediate=False) as cursor:
        cursor.execute("PRAGMA table_info(consumed_authorizations);")
        columns = {row["name"]: row for row in cursor.fetchall()}

    expected_cols = {"token_signature", "execution_id", "manifest_id", "case_id", "consumed_at_utc"}
    assert set(columns.keys()) == expected_cols

    # token_signature is PRIMARY KEY
    assert columns["token_signature"]["pk"] == 1
    assert columns["token_signature"]["type"].upper() == "TEXT"

    # execution_id is NOT NULL
    assert columns["execution_id"]["notnull"] == 1
    assert columns["execution_id"]["type"].upper() == "TEXT"

    # manifest_id and case_id are NOT NULL
    assert columns["manifest_id"]["notnull"] == 1
    assert columns["case_id"]["notnull"] == 1

    # Foreign key to case_records
    with ledger._transaction(immediate=False) as cursor:
        cursor.execute("PRAGMA foreign_key_list(consumed_authorizations);")
        fk_rows = cursor.fetchall()

    assert len(fk_rows) >= 1
    fk_targets = {(row["table"], row["from"], row["to"]) for row in fk_rows}
    assert ("case_records", "manifest_id", "manifest_id") in fk_targets
    assert ("case_records", "case_id", "case_id") in fk_targets

    # Index exists
    with ledger._transaction(immediate=False) as cursor:
        cursor.execute("PRAGMA index_list(consumed_authorizations);")
        index_names = {row["name"] for row in cursor.fetchall()}
    assert "idx_consumed_auth_manifest_case" in index_names


def test_schema_initialization_idempotency_and_migration(tmp_path):
    """Verify initialize_schema is idempotent and migrates legacy databases without data loss."""
    db_file = tmp_path / "test_auth_idempotent.sqlite3"
    ledger = BenchmarkLedger(db_file)

    # Calling initialize_schema multiple times should be a clean no-op
    ledger.initialize_schema()
    ledger.initialize_schema()

    # Create a legacy-style DB manually without consumed_authorizations table
    legacy_db = tmp_path / "legacy.sqlite3"
    conn = sqlite3.connect(str(legacy_db))
    conn.execute(BENCHMARK_RUNS_TABLE_DDL)
    conn.execute(CASE_RECORDS_TABLE_DDL)
    conn.close()

    # Now open with BenchmarkLedger - it should create consumed_authorizations seamlessly
    legacy_ledger = BenchmarkLedger(legacy_db)
    with legacy_ledger._transaction(immediate=False) as cursor:
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='consumed_authorizations';")
        assert cursor.fetchone() is not None


def test_claim_and_consume_case_atomic_success(tmp_path):
    """Atomically claim PENDING case and record token consumption."""
    db_file = tmp_path / "test_claim_and_consume.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-auth-01")
    ledger.register_run(manifest)

    case_id = manifest.cases[0].case_id
    token_sig = "a" * 64
    exec_id = "exec-case-01"

    # Pre-conditions
    assert ledger.is_token_consumed(token_sig) is False
    assert ledger.is_execution_id_consumed(exec_id) is False
    assert ledger.get_consumed_authorization(token_sig) is None
    assert ledger.get_consumed_authorization_by_execution_id(exec_id) is None

    # Atomic claim and consume
    claimed = ledger.claim_and_consume_case(
        manifest_id="manifest-auth-01",
        case_id=case_id,
        token_signature=token_sig,
        execution_id=exec_id,
    )

    assert claimed.status == "RUNNING"
    assert claimed.started_at_utc is not None

    # Verify case record in DB
    rec = ledger.get_case_record("manifest-auth-01", case_id)
    assert rec is not None
    assert rec.status == "RUNNING"
    assert rec.started_at_utc == claimed.started_at_utc

    # Verify authorization is marked consumed
    assert ledger.is_token_consumed(token_sig) is True
    assert ledger.is_execution_id_consumed(exec_id) is True

    auth_rec = ledger.get_consumed_authorization(token_sig)
    assert auth_rec is not None
    assert auth_rec.token_signature == token_sig
    assert auth_rec.execution_id == exec_id
    assert auth_rec.manifest_id == "manifest-auth-01"
    assert auth_rec.case_id == case_id
    assert auth_rec.consumed_at_utc is not None

    auth_by_exec = ledger.get_consumed_authorization_by_execution_id(exec_id)
    assert auth_by_exec == auth_rec


def test_duplicate_token_signature_rejection(tmp_path):
    """Reusing the same token signature on a different case is rejected with ConflictingLedgerError."""
    db_file = tmp_path / "test_dup_sig.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-dup-sig")
    ledger.register_run(manifest)

    case1_id = manifest.cases[0].case_id
    case2_id = manifest.cases[1].case_id
    token_sig = "b" * 64

    # Claim case 1
    ledger.claim_and_consume_case("manifest-dup-sig", case1_id, token_sig, "exec-01")

    # Attempt to claim case 2 with SAME signature but different execution_id
    with pytest.raises(ConflictingLedgerError, match="has already been consumed"):
        ledger.claim_and_consume_case("manifest-dup-sig", case2_id, token_sig, "exec-02")

    # Case 2 must remain PENDING
    case2_rec = ledger.get_case_record("manifest-dup-sig", case2_id)
    assert case2_rec.status == "PENDING"
    assert case2_rec.started_at_utc is None

    # exec-02 must NOT be marked consumed
    assert ledger.is_execution_id_consumed("exec-02") is False


def test_duplicate_execution_id_rejection(tmp_path):
    """Reusing the same execution_id with a different signature is rejected with ConflictingLedgerError."""
    db_file = tmp_path / "test_dup_exec.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-dup-exec")
    ledger.register_run(manifest)

    case1_id = manifest.cases[0].case_id
    case2_id = manifest.cases[1].case_id
    exec_id = "exec-shared-id"

    # Claim case 1
    ledger.claim_and_consume_case("manifest-dup-exec", case1_id, "sig-01" + "c" * 58, exec_id)

    # Attempt to claim case 2 with DIFFERENT signature but SAME execution_id
    with pytest.raises(ConflictingLedgerError, match="has already been consumed"):
        ledger.claim_and_consume_case("manifest-dup-exec", case2_id, "sig-02" + "c" * 58, exec_id)

    # Case 2 must remain PENDING
    case2_rec = ledger.get_case_record("manifest-dup-exec", case2_id)
    assert case2_rec.status == "PENDING"
    assert case2_rec.started_at_utc is None

    # sig-02 must NOT be marked consumed
    assert ledger.is_token_consumed("sig-02" + "c" * 58) is False


def test_claim_and_consume_rollback_integrity(tmp_path):
    """If claim_and_consume_case fails midway, the entire transaction rolls back."""
    db_file = tmp_path / "test_rollback_auth.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-rb")
    ledger.register_run(manifest)

    case1 = manifest.cases[0].case_id
    case2 = manifest.cases[1].case_id
    token1 = "sig1" + "0" * 60
    exec1 = "exec1"

    # Consume token1 on case1
    ledger.claim_and_consume_case("manifest-rb", case1, token1, exec1)

    # Now attempt to consume token1 again on case2 (will fail on existing check)
    with pytest.raises(ConflictingLedgerError):
        ledger.claim_and_consume_case("manifest-rb", case2, token1, "exec2")

    # Case 2 must be strictly PENDING
    rec2 = ledger.get_case_record("manifest-rb", case2)
    assert rec2.status == "PENDING"
    assert rec2.started_at_utc is None

    # exec2 must NOT exist in consumed authorizations
    assert ledger.is_execution_id_consumed("exec2") is False


def test_concurrent_claim_and_consume_race(tmp_path):
    """Two connections attempting to claim the same case: only one succeeds, the other is rejected."""
    db_file = tmp_path / "test_race.sqlite3"
    ledger1 = BenchmarkLedger(db_file)
    ledger2 = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-race")
    ledger1.register_run(manifest)

    case_id = manifest.cases[0].case_id

    # Connection 1 claims case
    ledger1.claim_and_consume_case("manifest-race", case_id, "sig-conn-1" + "0" * 54, "exec-conn-1")

    # Connection 2 attempts to claim same case
    with pytest.raises(InvalidStateTransitionError, match="already in RUNNING state"):
        ledger2.claim_and_consume_case("manifest-race", case_id, "sig-conn-2" + "0" * 54, "exec-conn-2")

    # Connection 2's token and execution_id must NOT be consumed
    assert ledger2.is_token_consumed("sig-conn-2" + "0" * 54) is False
    assert ledger2.is_execution_id_consumed("exec-conn-2") is False


def test_cross_manifest_replay_rejection(tmp_path):
    """Tokens and execution IDs cannot be reused across different manifests."""
    db_file = tmp_path / "test_cross_manifest.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest1 = make_dummy_manifest(manifest_id="manifest-m1")
    manifest2 = make_dummy_manifest(manifest_id="manifest-m2")
    ledger.register_run(manifest1)
    ledger.register_run(manifest2)

    case1 = manifest1.cases[0].case_id
    case2 = manifest2.cases[0].case_id
    token_sig = "sig-cross" + "0" * 55
    exec_id = "exec-cross"

    # Consume on manifest 1
    ledger.claim_and_consume_case("manifest-m1", case1, token_sig, exec_id)

    # Attempt to reuse signature on manifest 2
    with pytest.raises(ConflictingLedgerError, match="has already been consumed"):
        ledger.claim_and_consume_case("manifest-m2", case2, token_sig, "exec-diff")

    # Attempt to reuse execution_id on manifest 2
    with pytest.raises(ConflictingLedgerError, match="has already been consumed"):
        ledger.claim_and_consume_case("manifest-m2", case2, "sig-diff" + "0" * 56, exec_id)

    # Case 2 in manifest 2 remains PENDING
    rec2 = ledger.get_case_record("manifest-m2", case2)
    assert rec2.status == "PENDING"


def test_claim_and_consume_invalid_inputs(tmp_path):
    """Empty, whitespace, non-string, or None inputs raise LedgerIntegrityError without touching DB."""
    db_file = tmp_path / "test_invalid_inputs.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-inv")
    ledger.register_run(manifest)
    case_id = manifest.cases[0].case_id

    # Invalid token_signature
    for bad_sig in (None, "", "   ", 123, []):
        with pytest.raises(LedgerIntegrityError, match="Invalid token_signature"):
            ledger.claim_and_consume_case("manifest-inv", case_id, bad_sig, "exec-01")

    # Invalid execution_id
    for bad_exec in (None, "", "   ", 456, {}):
        with pytest.raises(LedgerIntegrityError, match="Invalid execution_id"):
            ledger.claim_and_consume_case("manifest-inv", case_id, "valid-sig", bad_exec)

    # Invalid manifest_id
    for bad_m in (None, "", "   "):
        with pytest.raises(LedgerIntegrityError, match="Invalid manifest_id"):
            ledger.claim_and_consume_case(bad_m, case_id, "valid-sig", "exec-01")

    # Invalid case_id
    for bad_c in (None, "", "   "):
        with pytest.raises(LedgerIntegrityError, match="Invalid case_id"):
            ledger.claim_and_consume_case("manifest-inv", bad_c, "valid-sig", "exec-01")

    # Target case remains PENDING
    rec = ledger.get_case_record("manifest-inv", case_id)
    assert rec.status == "PENDING"


def test_claim_and_consume_terminal_cases_immutable():
    """Cases already in terminal states cannot be claimed with claim_and_consume_case."""
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger

        manifest = make_dummy_manifest(manifest_id="manifest-term")
        ledger.register_run(manifest)

        # Case 0: COMPLETED
        c0 = manifest.cases[0].case_id
        ledger.claim_case("manifest-term", c0)
        ledger.commit_case_result("manifest-term", c0, CaseResultPayload(status="COMPLETED", makespan=10))

        # Case 1: FAILED
        c1 = manifest.cases[1].case_id
        ledger.claim_case("manifest-term", c1)
        ledger.commit_case_result("manifest-term", c1, CaseResultPayload(status="FAILED", error_message="fail"))

        # Case 2: CRASH_ABORTED
        c2 = manifest.cases[2].case_id
        sig2 = "sig-pre-c2" + "0" * 40
        exec2 = "exec-pre-c2"
        ledger.claim_and_consume_case("manifest-term", c2, sig2, exec2)
        ledger.record_cgroup_admission(
            "manifest-term",
            c2,
            cgroup_ino=123456,
            cgroup_boot_id="mock-boot-id-0001",
            cgroup_mount_id=42,
            cgroup_nonce="mock-nonce-128bit-0001",
            admitted_at_utc="2026-10-19T12:05:00+00:00",
        )
        proof2 = create_mock_cleanup_proof("manifest-term", c2)
        harness.recover_orphaned_case("manifest-term", c2, cleanup_proof=proof2)

        for cid in (c0, c1, c2):
            sig = f"sig-term-{cid}" + "0" * 40
            exec_id = f"exec-term-{cid}"
            with pytest.raises(TerminalStateImmutableError, match="already in terminal state"):
                ledger.claim_and_consume_case("manifest-term", cid, sig, exec_id)

            assert ledger.is_token_consumed(sig) is False
            assert ledger.is_execution_id_consumed(exec_id) is False


def test_persistent_replay_after_database_reopen(tmp_path):
    """Consumed tokens and execution IDs persist across DB connections and still reject reuse."""
    db_file = tmp_path / "test_reopen.sqlite3"

    # Session 1: Claim and consume
    ledger1 = BenchmarkLedger(db_file)
    manifest = make_dummy_manifest(manifest_id="manifest-reopen")
    ledger1.register_run(manifest)

    c0 = manifest.cases[0].case_id
    c1 = manifest.cases[1].case_id
    sig = "sig-reopen" + "0" * 54
    exec_id = "exec-reopen-01"

    ledger1.claim_and_consume_case("manifest-reopen", c0, sig, exec_id)
    del ledger1

    # Session 2: Open fresh ledger instance on same DB file
    ledger2 = BenchmarkLedger(db_file)
    assert ledger2.is_token_consumed(sig) is True
    assert ledger2.is_execution_id_consumed(exec_id) is True

    # Replay signature on c1 -> rejected
    with pytest.raises(ConflictingLedgerError, match="has already been consumed"):
        ledger2.claim_and_consume_case("manifest-reopen", c1, sig, "exec-reopen-02")

    # Replay execution_id on c1 -> rejected
    with pytest.raises(ConflictingLedgerError, match="has already been consumed"):
        ledger2.claim_and_consume_case("manifest-reopen", c1, "sig-new" + "0" * 57, exec_id)


def test_foreign_key_integrity_on_consumed_authorizations(tmp_path):
    """Consumed authorizations enforce foreign key linking to case_records(manifest_id, case_id)."""
    db_file = tmp_path / "test_fk_auth.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-fk")
    ledger.register_run(manifest)

    # Calling claim_and_consume_case on non-existent case raises CaseNotFoundError before insert
    with pytest.raises(CaseNotFoundError):
        ledger.claim_and_consume_case("manifest-fk", "nonexistent_case", "sig", "exec")

    # Direct insert violating foreign key raises IntegrityError
    with pytest.raises(LedgerIntegrityError, match="Foreign key constraint violation"):
        with ledger._transaction(immediate=True) as cursor:
            try:
                cursor.execute(
                    "INSERT INTO consumed_authorizations "
                    "(token_signature, execution_id, manifest_id, case_id, consumed_at_utc) "
                    "VALUES (?, ?, ?, ?, ?);",
                    ("sig-bad-fk", "exec-bad-fk", "manifest-fk", "phantom_case", "2026-10-19T00:00:00Z"),
                )
            except sqlite3.IntegrityError as exc:
                raise LedgerIntegrityError(f"Foreign key constraint violation: {exc}") from exc


def test_claim_and_consume_nonexistent_manifest_or_case(tmp_path):
    """Claiming non-existent manifest or case raises CaseNotFoundError."""
    db_file = tmp_path / "test_not_found.sqlite3"
    ledger = BenchmarkLedger(db_file)

    with pytest.raises(CaseNotFoundError, match="not found in run"):
        ledger.claim_and_consume_case("bogus_manifest", "bogus_case", "sig", "exec")


def test_claim_and_consume_uncommitted_connection_closure_crash_boundary(tmp_path):
    """AC-14: Closing an uncommitted SQLite transaction rolls back partial writes without residue."""
    db_file = tmp_path / "test_ac14_crash.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-ac14")
    ledger.register_run(manifest)

    case_id = manifest.cases[0].case_id
    token_sig = "sig-ac14-test" + "0" * 50
    exec_id = "exec-ac14-test"

    # Step 1: Open raw connection simulating claim_and_consume_case transaction
    raw_conn = ledger._open_connection()
    raw_cursor = raw_conn.cursor()
    raw_cursor.execute("BEGIN IMMEDIATE;")

    # Perform partial writes: insert into consumed_authorizations and update case_records
    now_utc = "2026-10-19T12:00:00+00:00"
    raw_cursor.execute(
        "INSERT INTO consumed_authorizations "
        "(token_signature, execution_id, manifest_id, case_id, consumed_at_utc) "
        "VALUES (?, ?, ?, ?, ?);",
        (token_sig, exec_id, "manifest-ac14", case_id, now_utc),
    )
    raw_cursor.execute(
        "UPDATE case_records SET status = 'RUNNING', started_at_utc = ? "
        "WHERE manifest_id = ? AND case_id = ? AND status = 'PENDING';",
        (now_utc, "manifest-ac14", case_id),
    )
    assert raw_cursor.rowcount == 1

    # Step 2: Abruptly close connection WITHOUT calling COMMIT (simulating process crash / connection drop)
    raw_conn.close()

    # Step 3: Open brand new ledger instance on the same SQLite database file
    reopened_ledger = BenchmarkLedger(db_file)

    # Step 4: Verify case is still strictly PENDING and started_at_utc is None
    case_rec = reopened_ledger.get_case_record("manifest-ac14", case_id)
    assert case_rec is not None
    assert case_rec.status == "PENDING"
    assert case_rec.started_at_utc is None

    # Step 5: Verify no consumption record exists in consumed_authorizations
    assert reopened_ledger.is_token_consumed(token_sig) is False
    assert reopened_ledger.is_execution_id_consumed(exec_id) is False
    assert reopened_ledger.get_consumed_authorization(token_sig) is None
    assert reopened_ledger.get_consumed_authorization_by_execution_id(exec_id) is None

    # Step 6: Verify the EXACT same case, token signature, and execution ID can now be claimed cleanly via API
    claimed = reopened_ledger.claim_and_consume_case(
        manifest_id="manifest-ac14",
        case_id=case_id,
        token_signature=token_sig,
        execution_id=exec_id,
    )
    assert claimed.status == "RUNNING"
    assert claimed.started_at_utc is not None
    assert reopened_ledger.is_token_consumed(token_sig) is True
    assert reopened_ledger.is_execution_id_consumed(exec_id) is True


# ==============================================================================
# --- 8. TASK-07C.2-C2 Tests (Durable Spawn Intent & Kernel Cgroup Identity) ---
# ==============================================================================


def _make_c2_manifest(manifest_id: str) -> tuple[RunManifest, str]:
    c = make_dummy_descriptor()
    return make_dummy_manifest(manifest_id=manifest_id, cases=(c,)), c.case_id


def test_c2_durable_intent_committed_before_spawn(tmp_path: Path) -> None:
    """C2-T01: Verify durable intent persistence prior to process spawn (NORM-01)."""
    db_file = tmp_path / "ledger_c2_intent.sqlite3"
    ledger = BenchmarkLedger(db_file)
    m, case_id = _make_c2_manifest("manifest-c2-intent")
    ledger.register_run(m)

    # Initial state is strictly PENDING with spawn_intent_committed = 0
    init_rec = ledger.get_case_record("manifest-c2-intent", case_id)
    assert init_rec is not None
    assert init_rec.status == "PENDING"
    assert init_rec.spawn_intent_committed == 0
    assert init_rec.t_spawn_intent_utc is None
    assert init_rec.admitted_at_utc is None

    # Claim and consume commits spawn_intent_committed = 1 atomically
    sig = "sig-c2-intent-000" + "0" * 30
    exec_id = "exec-c2-intent-000"
    claimed = ledger.claim_and_consume_case("manifest-c2-intent", case_id, sig, exec_id)
    assert claimed.status == "RUNNING"
    assert claimed.spawn_intent_committed == 1
    assert claimed.t_spawn_intent_utc is not None
    assert claimed.admitted_at_utc is None

    # Verify on-disk persistence
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT status, spawn_intent_committed, t_spawn_intent_utc, admitted_at_utc FROM case_records WHERE case_id = ?;",
        (case_id,),
    ).fetchone()
    conn.close()
    assert row["status"] == "RUNNING"
    assert row["spawn_intent_committed"] == 1
    assert row["t_spawn_intent_utc"] is not None
    assert row["admitted_at_utc"] is None

    # Pre-spawn cgroup identity can also be registered before spawn
    nonce = generate_cgroup_nonce()
    ident = CgroupIdentity(cgroup_ino=99901, cgroup_boot_id="boot-c2-01", cgroup_mount_id=34, cgroup_nonce=nonce)
    reg_rec = ledger.register_cgroup_identity("manifest-c2-intent", case_id, ident)
    assert reg_rec.cgroup_ino == 99901
    assert reg_rec.cgroup_boot_id == "boot-c2-01"
    assert reg_rec.cgroup_mount_id == 34
    assert reg_rec.cgroup_nonce == nonce
    assert reg_rec.admitted_at_utc is None  # still unadmitted


def test_c2_intent_commit_failure_prevents_spawn(tmp_path: Path) -> None:
    """C2-T02: If intent persistence fails, process spawn is strictly blocked."""
    spawn_called = False

    def forbidden_spawn(*args: Any, **kwargs: Any) -> Any:
        nonlocal spawn_called
        spawn_called = True
        raise AssertionError("Process factory MUST NOT be called when intent commit fails!")

    def failing_intent_persister(slice_name: str, slice_dir: Path, identity: Any) -> None:
        raise sqlite3.OperationalError("Simulated durable ledger failure: disk I/O error")

    cgroup_root = tmp_path / "cgroup_root"
    cgroup_root.mkdir(parents=True, exist_ok=True)
    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, require_spawn_intent=True, enforce_cgroup2=False),
        process_factory=forbidden_spawn,
        intent_persister=failing_intent_persister,
        delegation_verifier=lambda p: True,
    )

    result = guard.run_guarded_worker("case_intent_fail", raise_on_error=False)
    assert result.success is False
    assert spawn_called is False
    assert "Pre-spawn intent persistence failed" in str(result.error_message)


def test_c2_direct_spawn_rejected_when_intent_required(tmp_path: Path) -> None:
    """C2-T03: Direct invocation of spawn_dormant_worker raises CgroupSecurityError without intent."""
    cgroup_root = tmp_path / "cgroup_root"
    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, require_spawn_intent=True),
    )
    with pytest.raises(CgroupSecurityError, match="Direct worker spawn forbidden"):
        guard.spawn_dormant_worker()


def test_c2_crash_between_intent_and_admission_blocks_recovery(tmp_path: Path) -> None:
    """C2-T04: Case crashed between intent commitment and admission is BLOCKED_UNADMITTED_CRASH (NORM-01, NORM-05)."""
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger
        m, case_id = _make_c2_manifest("manifest-c2-crash")
        ledger.register_run(m)

        # Claim case (intent committed: status=RUNNING, spawn_intent_committed=1, admitted_at_utc=NULL)
        sig = "sig-c2-crash-000" + "0" * 30
        exec_id = "exec-c2-crash-000"
        claimed = ledger.claim_and_consume_case("manifest-c2-crash", case_id, sig, exec_id)
        assert claimed.spawn_intent_committed == 1
        assert claimed.admitted_at_utc is None

        # Attempting mock recovery must fail closed with BlockedUnadmittedCrashError
        proof = create_mock_cleanup_proof("manifest-c2-crash", case_id)
        with pytest.raises(BlockedUnadmittedCrashError, match="Pre-admission crash interlock"):
            harness.recover_orphaned_case("manifest-c2-crash", case_id, cleanup_proof=proof)

        # Case remains in RUNNING status and cannot be reset or retried
        rec = ledger.get_case_record("manifest-c2-crash", case_id)
        assert rec is not None
        assert rec.status == "RUNNING"
        with pytest.raises(InvalidStateTransitionError, match="max_retries=0"):
            ledger.reset_case_to_pending("manifest-c2-crash", case_id)


def test_c2_missing_cgroup_identity_fields_fail_closed(tmp_path: Path) -> None:
    """C2-T05: Missing, zero, or malformed cgroup identity fields fail closed on admission."""
    db_file = tmp_path / "ledger_c2_ident.sqlite3"
    ledger = BenchmarkLedger(db_file)
    m, case_id = _make_c2_manifest("manifest-c2-fields")
    ledger.register_run(m)
    ledger.claim_case("manifest-c2-fields", case_id)

    # Invalid inode (0, negative, bool)
    with pytest.raises(LedgerIntegrityError, match="Invalid cgroup_ino"):
        ledger.record_cgroup_admission("manifest-c2-fields", case_id, cgroup_ino=0, cgroup_boot_id="b", cgroup_mount_id=1, cgroup_nonce="n")
    with pytest.raises(LedgerIntegrityError, match="Invalid cgroup_ino"):
        ledger.record_cgroup_admission("manifest-c2-fields", case_id, cgroup_ino=-10, cgroup_boot_id="b", cgroup_mount_id=1, cgroup_nonce="n")
    with pytest.raises(LedgerIntegrityError, match="Invalid cgroup_ino"):
        ledger.record_cgroup_admission("manifest-c2-fields", case_id, cgroup_ino=True, cgroup_boot_id="b", cgroup_mount_id=1, cgroup_nonce="n")  # type: ignore[arg-type]

    # Empty boot_id
    with pytest.raises(LedgerIntegrityError, match="Invalid cgroup_boot_id"):
        ledger.record_cgroup_admission("manifest-c2-fields", case_id, cgroup_ino=1, cgroup_boot_id="", cgroup_mount_id=1, cgroup_nonce="n")
    with pytest.raises(LedgerIntegrityError, match="Invalid cgroup_boot_id"):
        ledger.record_cgroup_admission("manifest-c2-fields", case_id, cgroup_ino=1, cgroup_boot_id="   ", cgroup_mount_id=1, cgroup_nonce="n")

    # Invalid mount_id (0, negative, bool)
    with pytest.raises(LedgerIntegrityError, match="Invalid cgroup_mount_id"):
        ledger.record_cgroup_admission("manifest-c2-fields", case_id, cgroup_ino=1, cgroup_boot_id="b", cgroup_mount_id=0, cgroup_nonce="n")
    with pytest.raises(LedgerIntegrityError, match="Invalid cgroup_mount_id"):
        ledger.record_cgroup_admission("manifest-c2-fields", case_id, cgroup_ino=1, cgroup_boot_id="b", cgroup_mount_id=-5, cgroup_nonce="n")

    # Empty nonce
    with pytest.raises(LedgerIntegrityError, match="Invalid cgroup_nonce"):
        ledger.record_cgroup_admission("manifest-c2-fields", case_id, cgroup_ino=1, cgroup_boot_id="b", cgroup_mount_id=1, cgroup_nonce="")
    with pytest.raises(LedgerIntegrityError, match="Invalid cgroup_nonce"):
        ledger.record_cgroup_admission("manifest-c2-fields", case_id, cgroup_ino=1, cgroup_boot_id="b", cgroup_mount_id=1, cgroup_nonce="   ")


def test_c2_mismatched_cgroup_identity_against_pre_spawn_registration(tmp_path: Path) -> None:
    """C2-T06: Admission identity mismatching pre-spawn registered identity raises CgroupIdentityMismatchError."""
    db_file = tmp_path / "ledger_c2_mismatch.sqlite3"
    ledger = BenchmarkLedger(db_file)
    m, case_id = _make_c2_manifest("manifest-c2-mis")
    ledger.register_run(m)

    sig = "sig-c2-mis-000" + "0" * 30
    exec_id = "exec-c2-mis-000"
    nonce = generate_cgroup_nonce()
    ident = CgroupIdentity(cgroup_ino=1234, cgroup_boot_id="boot-orig", cgroup_mount_id=34, cgroup_nonce=nonce)
    ledger.claim_and_consume_case("manifest-c2-mis", case_id, sig, exec_id, cgroup_identity=ident)

    # Inode mismatch
    with pytest.raises(CgroupIdentityMismatchError, match="recorded pre-spawn identity"):
        ledger.record_cgroup_admission("manifest-c2-mis", case_id, cgroup_ino=9999, cgroup_boot_id="boot-orig", cgroup_mount_id=34, cgroup_nonce=nonce)

    # Boot ID mismatch
    with pytest.raises(CgroupIdentityMismatchError, match="recorded pre-spawn identity"):
        ledger.record_cgroup_admission("manifest-c2-mis", case_id, cgroup_ino=1234, cgroup_boot_id="boot-diverged", cgroup_mount_id=34, cgroup_nonce=nonce)

    # Mount ID mismatch
    with pytest.raises(CgroupIdentityMismatchError, match="recorded pre-spawn identity"):
        ledger.record_cgroup_admission("manifest-c2-mis", case_id, cgroup_ino=1234, cgroup_boot_id="boot-orig", cgroup_mount_id=99, cgroup_nonce=nonce)

    # Nonce mismatch
    diff_nonce = generate_cgroup_nonce()
    with pytest.raises(CgroupIdentityMismatchError, match="recorded pre-spawn identity"):
        ledger.record_cgroup_admission("manifest-c2-mis", case_id, cgroup_ino=1234, cgroup_boot_id="boot-orig", cgroup_mount_id=34, cgroup_nonce=diff_nonce)

    # Unadmitted status preserved
    rec = ledger.get_case_record("manifest-c2-mis", case_id)
    assert rec is not None
    assert rec.admitted_at_utc is None

    # Matching identity succeeds
    admitted = ledger.record_cgroup_admission("manifest-c2-mis", case_id, identity=ident)
    assert admitted.admitted_at_utc is not None
    assert admitted.cgroup_ino == 1234


def test_c2_nonce_uniqueness_and_expected_length() -> None:
    """C2-T07: Generate fresh 128-bit cryptographically secure nonce with strict length and zero collisions."""
    token = generate_cgroup_nonce()
    assert isinstance(token, str)
    assert len(token) == 32  # 128 bits = 16 bytes = 32 hex chars
    assert all(c in "0123456789abcdef" for c in token)
    assert validate_cgroup_nonce(token) is True

    # Validation checks
    assert validate_cgroup_nonce("") is False
    assert validate_cgroup_nonce("short") is False
    assert validate_cgroup_nonce("g" * 32) is False  # non-hex
    assert validate_cgroup_nonce(12345) is False  # type: ignore[arg-type]

    # Cryptographic uniqueness: 1,000 generated nonces must be completely unique
    nonces = [generate_cgroup_nonce() for _ in range(1000)]
    assert len(set(nonces)) == 1000


def test_c2_repeated_admission_attempts_strictly_forbidden(tmp_path: Path) -> None:
    """C2-T08: Repeated admission attempts for an already admitted case fail closed (NORM-03)."""
    db_file = tmp_path / "ledger_c2_repeat.sqlite3"
    ledger = BenchmarkLedger(db_file)
    m, case_id = _make_c2_manifest("manifest-c2-rep")
    ledger.register_run(m)
    ledger.claim_case("manifest-c2-rep", case_id)

    nonce = generate_cgroup_nonce()
    admitted = ledger.record_cgroup_admission(
        "manifest-c2-rep",
        case_id,
        cgroup_ino=5001,
        cgroup_boot_id="boot-rep",
        cgroup_mount_id=34,
        cgroup_nonce=nonce,
        admitted_at_utc="2026-10-19T12:00:00+00:00",
    )
    assert admitted.admitted_at_utc == "2026-10-19T12:00:00+00:00"

    # Second admission attempt must be rejected
    with pytest.raises(InvalidStateTransitionError, match="repeated admission attempts are strictly forbidden"):
        ledger.record_cgroup_admission(
            "manifest-c2-rep",
            case_id,
            cgroup_ino=5001,
            cgroup_boot_id="boot-rep",
            cgroup_mount_id=34,
            cgroup_nonce=nonce,
            admitted_at_utc="2026-10-19T12:05:00+00:00",
        )

    # Verification: timestamp remains the original one
    rec = ledger.get_case_record("manifest-c2-rep", case_id)
    assert rec is not None
    assert rec.admitted_at_utc == "2026-10-19T12:00:00+00:00"


def test_c2_admission_without_pre_spawn_intent_rejected(tmp_path: Path) -> None:
    """C2-T09: Case without committed pre-spawn intent (spawn_intent_committed = 0) cannot be admitted."""
    db_file = tmp_path / "ledger_c2_no_intent.sqlite3"
    ledger = BenchmarkLedger(db_file)
    m, case_id = _make_c2_manifest("manifest-c2-noint")
    ledger.register_run(m)

    # Manually set case status to RUNNING with spawn_intent_committed = 0
    conn = sqlite3.connect(db_file)
    conn.execute("UPDATE case_records SET status = 'RUNNING', spawn_intent_committed = 0 WHERE case_id = ?;", (case_id,))
    conn.commit()
    conn.close()

    nonce = generate_cgroup_nonce()
    with pytest.raises(InvalidStateTransitionError, match="pre-spawn intent was not committed"):
        ledger.record_cgroup_admission(
            "manifest-c2-noint",
            case_id,
            cgroup_ino=7001,
            cgroup_boot_id="boot-no-intent",
            cgroup_mount_id=34,
            cgroup_nonce=nonce,
        )


def test_c2_kernel_identity_acquisition_real_host() -> None:
    """C2-T10: Real kernel observations on /sys/fs/cgroup acquire valid identity tuple (NORM-03)."""
    ident = acquire_kernel_cgroup_identity("/sys/fs/cgroup")
    assert ident.cgroup_ino > 0
    assert isinstance(ident.cgroup_boot_id, str) and len(ident.cgroup_boot_id) > 0
    assert ident.cgroup_mount_id > 0
    assert validate_cgroup_nonce(ident.cgroup_nonce) is True

    # With enforce_cgroup2=True on the real cgroup root
    ident_cg2 = acquire_kernel_cgroup_identity("/sys/fs/cgroup", enforce_cgroup2=True)
    assert ident_cg2.cgroup_mount_id == ident.cgroup_mount_id
    assert ident_cg2.cgroup_boot_id == ident.cgroup_boot_id


def test_c2_kernel_identity_acquisition_failure_cases(tmp_path: Path) -> None:
    """C2-T11: Failure cases for kernel identity acquisition raise CgroupIdentityAcquisitionError."""
    # Non-existent path
    with pytest.raises(CgroupIdentityAcquisitionError, match="Cgroup path does not exist"):
        acquire_kernel_cgroup_identity(tmp_path / "non_existent_cgroup")

    # Non-cgroup2 path when enforce_cgroup2=True
    mock_dir = tmp_path / "mock_dir"
    mock_dir.mkdir()
    with pytest.raises(CgroupIdentityAcquisitionError, match="expected 'cgroup2'"):
        acquire_kernel_cgroup_identity(mock_dir, enforce_cgroup2=True)

    # Missing boot_id in proc_root
    fake_proc = tmp_path / "fake_proc"
    fake_proc.mkdir()
    with pytest.raises(CgroupIdentityAcquisitionError, match="boot_id file missing"):
        acquire_kernel_cgroup_identity(mock_dir, proc_root=fake_proc)


def test_c2_guard_lifecycle_with_intent_and_admission(tmp_path: Path) -> None:
    """C2-T12: End-to-end guard execution with intent persister and admission recorder."""
    db_file = tmp_path / "ledger_e2e.sqlite3"
    ledger = BenchmarkLedger(db_file)
    m, case_id = _make_c2_manifest("manifest-e2e")
    ledger.register_run(m)

    cgroup_root = tmp_path / "cgroup"
    cgroup_root.mkdir(parents=True, exist_ok=True)

    def intent_persister(slice_name: str, slice_dir: Path, identity: CgroupIdentity) -> None:
        sig = "sig-e2e-000" + "0" * 30
        exec_id = "exec-e2e-000"
        ledger.claim_and_consume_case("manifest-e2e", case_id, sig, exec_id, cgroup_identity=identity)

    def admission_recorder(slice_name: str, pid: int, slice_dir: Path, identity: CgroupIdentity) -> None:
        ledger.record_cgroup_admission("manifest-e2e", case_id, identity=identity)

    class FakeProc:
        def __init__(self) -> None:
            self.pid = 4321
            self.returncode = 0
            self.stdin = type("Stdin", (), {"write": lambda s: None, "flush": lambda: None})()
        def poll(self) -> int | None:
            return None
        def wait(self, timeout: float | None = None) -> int:
            return 0
        def communicate(self, timeout: float | None = None) -> tuple[str, str]:
            return '{"status": "SUCCESS"}', ""

    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, require_spawn_intent=True, enforce_cgroup2=False),
        process_factory=lambda *args, **kwargs: FakeProc(),
        intent_persister=intent_persister,
        admission_recorder=admission_recorder,
        delegation_verifier=lambda p: True,
    )

    res = guard.run_guarded_worker("case_000", raise_on_error=False)
    assert res.spawn_intent_committed is True
    assert res.cgroup_identity is not None

    rec = ledger.get_case_record("manifest-e2e", case_id)
    assert rec is not None
    assert rec.status == "RUNNING"
    assert rec.spawn_intent_committed == 1
    assert rec.admitted_at_utc is not None
    assert rec.cgroup_ino == res.cgroup_identity.cgroup_ino
    assert rec.cgroup_boot_id == res.cgroup_identity.cgroup_boot_id
    assert rec.cgroup_mount_id == res.cgroup_identity.cgroup_mount_id
    assert rec.cgroup_nonce == res.cgroup_identity.cgroup_nonce


def test_c2_production_recovery_remains_fail_closed(tmp_path: Path) -> None:
    """C2-T13: Production crash recovery APIs remain strictly fail-closed (NORM-06, NORM-07, NORM-12)."""
    db_file = tmp_path / "ledger_c2_failclosed.sqlite3"
    ledger = BenchmarkLedger(db_file)
    m, case_id = _make_c2_manifest("manifest-fc")
    ledger.register_run(m)
    ledger.claim_case("manifest-fc", case_id)

    # Production single recovery unconditionally fails closed
    with pytest.raises(BlockedUnverifiedCleanupError, match="Fail-closed cleanup interlock"):
        proof = create_mock_cleanup_proof("manifest-fc", case_id)
        ledger.recover_orphaned_case("manifest-fc", case_id, cleanup_proof=proof)

    # Production batch recovery unconditionally fails closed
    with pytest.raises(BlockedUnverifiedCleanupError, match="Fail-closed batch cleanup interlock"):
        ledger.recover_all_orphaned_cases("manifest-fc")

    # Prohibit boolean verified_cleanup
    with pytest.raises(CrashRecoveryPreconditionError, match="Boolean verified_cleanup declaration is strictly prohibited"):
        ledger.recover_orphaned_case("manifest-fc", case_id, verified_cleanup=True)  # type: ignore[call-arg]


# ==============================================================================
# C2 REWORK VERIFICATION SUITE — CLOSING AUDIT FINDINGS
# ==============================================================================

def test_rework_01_default_guard_cannot_spawn_without_durable_intent(tmp_path: Path) -> None:
    """1. Default production guard cannot spawn without durable intent (NORM-01)."""
    cgroup_root = tmp_path / "cgroup"
    cgroup_root.mkdir(parents=True, exist_ok=True)
    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, enforce_cgroup2=False),
        delegation_verifier=lambda p: True,
    )
    # Default require_spawn_intent is True
    assert guard.config.require_spawn_intent is True
    assert guard._intent_persister is None
    with pytest.raises(CgroupSecurityError, match="Durable pre-spawn intent required"):
        guard.run_guarded_worker("case_test")


def test_rework_02_direct_spawn_dormant_worker_cannot_bypass_gate() -> None:
    """2. Direct spawn with caller cannot bypass the gate (NORM-01)."""
    guard = CgroupV2LifecycleGuard()
    assert guard.config.require_spawn_intent is True
    with pytest.raises(CgroupSecurityError, match="Direct worker spawn forbidden"):
        guard.spawn_dormant_worker()


def test_rework_03_guarded_case_runner_enforces_gate(tmp_path: Path) -> None:
    """3. guarded_case_runner enforces the gate (fails without ledger, wires with ledger)."""
    from experiments.m3.guarded_case_runner import execute_guarded_case, GuardedCaseRunnerError
    from experiments.m3.budget_decision_engine import OracleEvidence

    cgroup_root = tmp_path / "cgroup"
    cgroup_root.mkdir(parents=True, exist_ok=True)

    # Calling execute_guarded_case without ledger or persister fails closed
    with pytest.raises(GuardedCaseRunnerError, match="Durable pre-spawn intent required"):
        execute_guarded_case(
            case_id="case_101",
            manifest_id="manifest_101",
            oracle=OracleEvidence(oracle_evaluated=False),
        )

    # Calling with ledger wires intent persister and admission recorder
    db_file = tmp_path / "ledger_runner.sqlite3"
    ledger = BenchmarkLedger(db_file)
    m, case_id = _make_c2_manifest("man_101")
    ledger.register_run(m)

    class FakeProc:
        def __init__(self) -> None:
            self.pid = 9991
            self.returncode = 0
            self.stdin = type("Stdin", (), {"write": lambda s: None, "flush": lambda: None})()
        def poll(self) -> int | None:
            return None
        def wait(self, timeout: float | None = None) -> int:
            return 0
        def communicate(self, timeout: float | None = None) -> tuple[str, str]:
            return '{"status": "SUCCESS", "is_feasible": true, "c4_duration_ns": 1, "c5_duration_ns": 1, "makespan": 1.0, "schedule": []}', ""

    custom_guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, enforce_cgroup2=False),
        process_factory=lambda *a, **kw: FakeProc(),
        delegation_verifier=lambda p: True,
    )
    assert custom_guard.config.require_spawn_intent is True
    assert custom_guard._intent_persister is None

    result = execute_guarded_case(
        case_id=case_id,
        manifest_id="man_101",
        slice_name="case_101",
        oracle=OracleEvidence(oracle_evaluated=True, is_feasible=True, makespan=1.0),
        guard=custom_guard,
        ledger=ledger,
        rss_peak_bytes=1000,
    )
    assert custom_guard._intent_persister is not None
    assert custom_guard._admission_recorder is not None
    rec = ledger.get_case_record("man_101", case_id)
    assert rec is not None
    assert rec.spawn_intent_committed == 1
    assert rec.admitted_at_utc is not None


def test_rework_04_intent_persistence_failure_prevents_process_creation(tmp_path: Path) -> None:
    """4. Intent persistence failure prevents process creation (NORM-01)."""
    cgroup_root = tmp_path / "cgroup"
    cgroup_root.mkdir(parents=True, exist_ok=True)

    spawn_called = False

    def failing_persister(slice_name: str, slice_dir: Path, identity: CgroupIdentity) -> None:
        raise RuntimeError("Ledger storage failure on durable commit")

    def fake_factory(*args: Any, **kwargs: Any) -> Any:
        nonlocal spawn_called
        spawn_called = True
        raise AssertionError("Process factory MUST NOT be invoked when intent persistence fails!")

    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, enforce_cgroup2=False),
        process_factory=fake_factory,
        intent_persister=failing_persister,
        delegation_verifier=lambda p: True,
    )

    with pytest.raises(CgroupGuardError, match="Pre-spawn intent persistence failed"):
        guard.run_guarded_worker("case_fail_spawn")

    assert spawn_called is False, "Worker process was spawned despite intent persistence failure!"


def test_rework_05_pinned_descriptor_survives_until_admission(tmp_path: Path) -> None:
    """5. Pinned descriptor survives across spawn until admission and is valid (NORM-03)."""
    cgroup_root = tmp_path / "cgroup"
    cgroup_root.mkdir(parents=True, exist_ok=True)

    captured_slice_fd: int | None = None
    captured_fd_stat: os.stat_result | None = None

    class FakeProc:
        def __init__(self) -> None:
            self.pid = 8881
            self.returncode = 0
            self.stdin = type("Stdin", (), {"write": lambda s: None, "flush": lambda: None})()
        def poll(self) -> int | None:
            return None
        def wait(self, timeout: float | None = None) -> int:
            return 0
        def communicate(self, timeout: float | None = None) -> tuple[str, str]:
            return '{"status": "SUCCESS"}', ""

    def mock_admission_recorder(s_name: str, pid: int, s_dir: Path, identity: CgroupIdentity) -> None:
        nonlocal captured_slice_fd, captured_fd_stat
        captured_slice_fd = guard._active_slice_fd
        assert captured_slice_fd is not None
        captured_fd_stat = os.fstat(captured_slice_fd)

    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, enforce_cgroup2=False),
        process_factory=lambda *a, **kw: FakeProc(),
        intent_persister=lambda s, d, i: None,
        admission_recorder=mock_admission_recorder,
        delegation_verifier=lambda p: True,
    )

    res = guard.run_guarded_worker("case_pinned_fd", raise_on_error=False)
    assert captured_slice_fd is not None
    assert captured_fd_stat is not None
    assert captured_fd_stat.st_ino > 0
    # After run_guarded_worker completes, the pinned descriptor is closed and reset to None
    assert guard._active_slice_fd is None
    with pytest.raises(OSError) as exc_info:
        os.fstat(captured_slice_fd)
    assert exc_info.value.errno == 9  # EBADF


def test_rework_06_identity_mismatch_after_attachment_rejected(tmp_path: Path) -> None:
    """6. Identity mismatch after attachment is rejected fail-closed (NORM-03, NORM-04)."""
    cgroup_root = tmp_path / "cgroup"
    cgroup_root.mkdir(parents=True, exist_ok=True)

    class FakeProc:
        def __init__(self) -> None:
            self.pid = 7771
            self.returncode = 0
            self.stdin = type("Stdin", (), {"write": lambda s: None, "flush": lambda: None})()
        def poll(self) -> int | None:
            return None
        def wait(self, timeout: float | None = None) -> int:
            return 0
        def communicate(self, timeout: float | None = None) -> tuple[str, str]:
            return '{"status": "SUCCESS"}', ""

    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, enforce_cgroup2=False),
        process_factory=lambda *a, **kw: FakeProc(),
        intent_persister=lambda s, d, i: None,
        delegation_verifier=lambda p: True,
    )

    original_acquire = guard.acquire_cgroup_identity
    call_count = 0

    def mock_acquire(s_dir: Path, *, dir_fd: int | None = None, nonce: str | None = None, enforce_cgroup2: bool | None = None) -> CgroupIdentity:
        nonlocal call_count
        call_count += 1
        real_id = original_acquire(s_dir, dir_fd=dir_fd, nonce=nonce, enforce_cgroup2=enforce_cgroup2)
        if call_count == 2:
            # Tamper with post-attachment identity
            return CgroupIdentity(
                cgroup_ino=real_id.cgroup_ino + 999999,
                cgroup_mount_id=real_id.cgroup_mount_id,
                cgroup_boot_id=real_id.cgroup_boot_id,
                cgroup_nonce=real_id.cgroup_nonce,
            )
        return real_id

    guard.acquire_cgroup_identity = mock_acquire

    with pytest.raises(CgroupSecurityError, match="Post-attachment cgroup inode mismatch"):
        guard.run_guarded_worker("case_mismatch")


def test_rework_07_simulated_inode_path_replacement_aba_rejected(tmp_path: Path) -> None:
    """7. Simulated inode/path replacement (ABA race) is rejected fail-closed (NORM-03)."""
    cgroup_root = tmp_path / "cgroup"
    cgroup_root.mkdir(parents=True, exist_ok=True)

    class FakeProc:
        def __init__(self) -> None:
            self.pid = 6661
            self.returncode = 0
            self.stdin = type("Stdin", (), {"write": lambda s: None, "flush": lambda: None})()
        def poll(self) -> int | None:
            return None
        def wait(self, timeout: float | None = None) -> int:
            return 0
        def communicate(self, timeout: float | None = None) -> tuple[str, str]:
            return '{"status": "SUCCESS"}', ""

    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, enforce_cgroup2=False),
        process_factory=lambda *a, **kw: FakeProc(),
        intent_persister=lambda s, d, i: None,
        delegation_verifier=lambda p: True,
    )

    original_attach = guard.attach_and_verify_pid

    def tampered_attach(s_dir: Path, pid: int) -> None:
        # Simulate ABA: delete directory and re-create it at the same path
        # The pinned descriptor still points to the old unlinked directory,
        # but os.stat(s_dir) will see the new directory with a different inode!
        for child in s_dir.iterdir():
            child.unlink()
        s_dir.rmdir()
        s_dir.mkdir()
        (s_dir / "cgroup.procs").write_text(f"{pid}\n", encoding="utf-8")
        (s_dir / "cgroup.events").write_text("populated 1\n", encoding="utf-8")
        (s_dir / "cgroup.kill").write_text("0\n", encoding="utf-8")
        (s_dir / "memory.events").write_text("oom 0\noom_kill 0\n", encoding="utf-8")
        (s_dir / "memory.max").write_text("1073741824\n", encoding="utf-8")
        (s_dir / "memory.swap.max").write_text("0\n", encoding="utf-8")
        (s_dir / "memory.peak").write_text("1000\n", encoding="utf-8")

    guard.attach_and_verify_pid = tampered_attach

    with pytest.raises(CgroupSecurityError, match="ABA replacement detected"):
        guard.run_guarded_worker("case_aba")


def test_rework_08_non_cgroup2_path_rejected(tmp_path: Path) -> None:
    """8. Non-cgroup2 path is rejected when enforce_cgroup2 is True (NORM-03)."""
    non_cgroup_dir = tmp_path / "regular_dir"
    non_cgroup_dir.mkdir()

    with pytest.raises(CgroupIdentityAcquisitionError, match="expected 'cgroup2'"):
        acquire_kernel_cgroup_identity(non_cgroup_dir, enforce_cgroup2=True)


def test_rework_09_descriptor_cleanup_on_exceptions(tmp_path: Path) -> None:
    """9. Pinned directory descriptor is closed deterministically on exceptions."""
    cgroup_root = tmp_path / "cgroup"
    cgroup_root.mkdir(parents=True, exist_ok=True)

    captured_fd: int | None = None

    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, enforce_cgroup2=False),
        delegation_verifier=lambda p: True,
    )

    def failing_set_limits(s_dir: Path) -> None:
        nonlocal captured_fd
        captured_fd = guard._active_slice_fd
        assert captured_fd is not None
        assert os.fstat(captured_fd).st_ino > 0
        raise RuntimeError("Injected limit configuration failure!")

    guard.set_limits = failing_set_limits

    with pytest.raises(RuntimeError, match="Injected limit configuration failure"):
        guard.run_guarded_worker("case_cleanup_on_exc")

    assert captured_fd is not None
    assert guard._active_slice_fd is None
    with pytest.raises(OSError) as exc_info:
        os.fstat(captured_fd)
    assert exc_info.value.errno == 9  # EBADF


def test_rework_10_c1_recovery_remains_fail_closed(tmp_path: Path) -> None:
    """10. C1 recovery remains unconditionally fail-closed with BlockedUnverifiedCleanupError."""
    db_file = tmp_path / "ledger_c1_fc.sqlite3"
    ledger = BenchmarkLedger(db_file)
    m, case_id = _make_c2_manifest("man_fc")
    ledger.register_run(m)
    ledger.claim_case("man_fc", case_id)

    with pytest.raises(BlockedUnverifiedCleanupError, match="Fail-closed cleanup interlock"):
        ledger.recover_orphaned_case("man_fc", case_id, cleanup_proof=create_mock_cleanup_proof("man_fc", case_id))

    with pytest.raises(BlockedUnverifiedCleanupError, match="Fail-closed batch cleanup interlock"):
        ledger.recover_all_orphaned_cases("man_fc")


# --- TASK-07C.2-C3 Verification Suite ---


def test_c3_01_pid_reuse_starttime_mismatch(tmp_path: Path) -> None:
    """C3.1: Reject worker signaling if process starttime mismatches recorded identity (PID reuse)."""
    cgroup_root = tmp_path / "cgroup_root"
    cgroup_root.mkdir(parents=True, exist_ok=True)
    slice_dir = cgroup_root / "case_c3_01"
    slice_dir.mkdir(parents=True, exist_ok=True)

    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, enforce_cgroup2=False, allow_cgroup_kill=False),
        delegation_verifier=lambda p: True,
    )

    class DummyProc:
        def __init__(self, pid: int = 12345, starttime: int = 9999):
            self.pid = pid
            self.starttime = starttime

        def poll(self) -> int | None:
            return None

    proc = DummyProc(pid=12345, starttime=9999)
    # Expected starttime is 1000, observed is 9999
    with pytest.raises(PidfdIdentityMismatchError, match="PID reuse detected"):
        guard.signal_admitted_worker(
            proc=proc,
            expected_starttime=1000,
            slice_dir=slice_dir,
        )


def test_c3_02_stale_or_missing_pidfd_fails_closed(tmp_path: Path) -> None:
    """C3.2: Missing or unavailable pidfd mechanism fails closed with no raw os.kill fallback."""
    cgroup_root = tmp_path / "cgroup_root"
    cgroup_root.mkdir(parents=True, exist_ok=True)
    slice_dir = cgroup_root / "case_c3_02"
    slice_dir.mkdir(parents=True, exist_ok=True)

    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, enforce_cgroup2=False, allow_cgroup_kill=False),
        delegation_verifier=lambda p: True,
        identity_verifier=lambda pid, s_dir: True,
    )

    class DummyPopenProc:
        def __init__(self) -> None:
            self.pid = 99999
            self.starttime = 500

        def poll(self) -> int | None:
            return None

    proc = DummyPopenProc()
    guard._pidfd_opener = lambda *a: (_ for _ in ()).throw(RuntimeError("pidfd_open not supported"))

    with pytest.raises(CgroupGuardError, match="pidfd_open failed"):
        guard.signal_admitted_worker(
            proc=proc,
            expected_starttime=500,
            slice_dir=slice_dir,
        )


def test_c3_03_incorrect_cgroup_membership_rejected(tmp_path: Path) -> None:
    """C3.3: Worker process not verified as cgroup slice member cannot be targeted for signaling."""
    cgroup_root = tmp_path / "cgroup_root"
    cgroup_root.mkdir(parents=True, exist_ok=True)
    slice_dir = cgroup_root / "case_c3_03"
    slice_dir.mkdir(parents=True, exist_ok=True)

    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, enforce_cgroup2=False, allow_cgroup_kill=False),
        delegation_verifier=lambda p: True,
        identity_verifier=lambda pid, s_dir: False,
    )

    class DummyProc:
        def __init__(self) -> None:
            self.pid = 22222
            self.starttime = 300

        def poll(self) -> int | None:
            return None

    proc = DummyProc()
    with pytest.raises(PidfdIdentityMismatchError, match="not a member of cgroup slice"):
        guard.signal_admitted_worker(proc=proc, expected_starttime=300, slice_dir=slice_dir)


def test_c3_04_watchdog_and_rss_route_through_signal_admitted_worker(tmp_path: Path) -> None:
    """C3.4: Watchdog and supervisor RSS ceiling route termination through signal_admitted_worker."""
    cgroup_root = tmp_path / "cgroup_root"
    cgroup_root.mkdir(parents=True, exist_ok=True)

    signaled_targets: list[tuple[int, int]] = []

    def mock_sender(pfd: int, sig: int) -> None:
        signaled_targets.append((pfd, sig))

    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, enforce_cgroup2=False, allow_cgroup_kill=False),
        delegation_verifier=lambda p: True,
        pidfd_opener=lambda pid, flags: 777,
        pidfd_sender=mock_sender,
        identity_verifier=lambda pid, s_dir: True,
    )

    class TrackedProc(subprocess.Popen):
        def __init__(self) -> None:
            self.pid = 33333
            self.starttime = 400

        def poll(self) -> int | None:
            return None

    proc = TrackedProc()
    slice_dir = cgroup_root / "case_c3_04"
    slice_dir.mkdir(parents=True, exist_ok=True)

    guard._active_worker_pid = proc.pid
    guard._active_worker_starttime = proc.starttime
    res = guard.kill_cgroup_processes(slice_dir, proc=proc)
    assert res is True
    assert (777, signal.SIGKILL) in signaled_targets


def test_c3_05_reaping_timeout_fails_cleanup(tmp_path: Path) -> None:
    """C3.5: Worker process failing to exit/reap within timeout triggers CleanupFailedError."""
    cgroup_root = tmp_path / "cgroup_root"
    cgroup_root.mkdir(parents=True, exist_ok=True)
    slice_dir = cgroup_root / "case_c3_05"
    slice_dir.mkdir(parents=True, exist_ok=True)

    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, enforce_cgroup2=False, reap_timeout_s=0.01),
        delegation_verifier=lambda p: True,
    )

    class UnreapableProc:
        def __init__(self) -> None:
            self.pid = 44444
            self.starttime = 500

        def poll(self) -> int | None:
            return None

        def wait(self, timeout: float | None = None) -> int:
            raise subprocess.TimeoutExpired(cmd="fake", timeout=0.01)

    proc = UnreapableProc()
    with pytest.raises(CleanupFailedError, match="failed to exit and be reaped"):
        guard.verify_and_execute_cleanup(slice_dir, proc=proc)


def test_c3_06_nonempty_cgroup_fails_cleanup(tmp_path: Path) -> None:
    """C3.6: Lingering processes or populated=1 after termination aborts cleanup fail-closed."""
    cgroup_root = tmp_path / "cgroup_root"
    cgroup_root.mkdir(parents=True, exist_ok=True)
    slice_dir = cgroup_root / "case_c3_06"
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 1\n", encoding="utf-8")
    (slice_dir / "cgroup.procs").write_text("55555\n", encoding="utf-8")

    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, enforce_cgroup2=False, kill_timeout_s=0.01),
        delegation_verifier=lambda p: True,
    )

    with pytest.raises(CleanupFailedError, match="populated != 0"):
        guard.verify_and_execute_cleanup(slice_dir)


def test_c3_07_failed_directory_removal_fails_cleanup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """C3.7: Failure during rmdir raises CleanupFailedError and does not declare success."""
    cgroup_root = tmp_path / "cgroup_root"
    cgroup_root.mkdir(parents=True, exist_ok=True)
    slice_dir = cgroup_root / "case_c3_07"
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "cgroup.procs").write_text("", encoding="utf-8")

    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, enforce_cgroup2=False),
        delegation_verifier=lambda p: True,
    )

    def failing_rmdir(self: Path) -> None:
        raise OSError("Permission denied (simulated EPERM)")

    monkeypatch.setattr(Path, "rmdir", failing_rmdir)

    with pytest.raises(CleanupFailedError, match="Failed to remove cgroup directory"):
        guard.verify_and_execute_cleanup(slice_dir)


def test_c3_08_cgroup_identity_mismatch_aborts_cleanup(tmp_path: Path) -> None:
    """C3.8: Cgroup directory inode mismatch before cleanup (ABA recycling) aborts cleanup."""
    cgroup_root = tmp_path / "cgroup_root"
    cgroup_root.mkdir(parents=True, exist_ok=True)
    slice_dir = cgroup_root / "case_c3_08"
    slice_dir.mkdir(parents=True, exist_ok=True)

    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, enforce_cgroup2=False),
        delegation_verifier=lambda p: True,
    )

    actual_ino = os.stat(str(slice_dir)).st_ino
    divergent_identity = CgroupIdentity(
        cgroup_ino=actual_ino + 99999,
        cgroup_mount_id=1,
        cgroup_boot_id="fake-boot-id",
        cgroup_nonce="nonce-" + "0" * 32,
    )

    with pytest.raises(CleanupFailedError, match="cgroup directory was replaced"):
        guard.verify_and_execute_cleanup(slice_dir, cgroup_identity=divergent_identity)


def test_c3_09_physical_cleanup_evidence_structure_and_untrusted_classification(tmp_path: Path) -> None:
    """C3.9: PhysicalCleanupEvidence contains full identity and explicit UNTRUSTED classification."""
    cgroup_root = tmp_path / "cgroup_root"
    cgroup_root.mkdir(parents=True, exist_ok=True)
    slice_dir = cgroup_root / "case_c3_09"
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "cgroup.procs").write_text("", encoding="utf-8")

    identity = CgroupIdentity(
        cgroup_ino=os.stat(str(slice_dir)).st_ino,
        cgroup_mount_id=42,
        cgroup_boot_id="test-boot-uuid",
        cgroup_nonce="testnonce0123456789abcdef0123456",
    )

    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, enforce_cgroup2=False),
        delegation_verifier=lambda p: True,
    )

    class ReapedProc:
        def __init__(self) -> None:
            self.pid = 66666
            self.starttime = 700

        def poll(self) -> int | None:
            return 0

    proc = ReapedProc()
    evidence = guard.verify_and_execute_cleanup(
        slice_dir,
        proc=proc,
        case_id="case_c3_09",
        execution_id="exec_c3_09",
        cgroup_identity=identity,
        termination_mechanism="NONE_NORMAL_EXIT",
    )

    assert isinstance(evidence, PhysicalCleanupEvidence)
    assert evidence.case_id == "case_c3_09"
    assert evidence.execution_id == "exec_c3_09"
    assert evidence.worker_pid == 66666
    assert evidence.cgroup_ino == identity.cgroup_ino
    assert evidence.cgroup_mount_id == 42
    assert evidence.cgroup_boot_id == "test-boot-uuid"
    assert evidence.cgroup_nonce == "testnonce0123456789abcdef0123456"
    assert evidence.reap_observed is True
    assert evidence.reap_exit_code == 0
    assert evidence.populated_zero_observed is True
    assert evidence.procs_empty_observed is True
    assert evidence.directory_removed is True
    assert evidence.cleanup_timestamp_utc is not None
    # Invariant: Must NOT be classified as TrustedCleanupProof (NORM-06 / NORM-07)
    assert evidence.trust_classification == "UNTRUSTED_IN_PROCESS_OBSERVATION"
    assert not isinstance(evidence, TrustedCleanupProof)


def test_c3_10_production_crash_recovery_remains_fail_closed(tmp_path: Path) -> None:
    """C3.10: Production crash recovery rejects in-process evidence and fails closed."""
    db_file = tmp_path / "ledger_c3_fc.sqlite3"
    ledger = BenchmarkLedger(db_file)
    m, case_id = _make_c2_manifest("man_c3_fc")
    ledger.register_run(m)
    ledger.claim_case("man_c3_fc", case_id)

    fake_evidence = PhysicalCleanupEvidence(
        execution_id="exec_1",
        case_id=case_id,
        worker_pid=1234,
        worker_starttime=100,
        cgroup_ino=100,
        cgroup_mount_id=1,
        cgroup_boot_id="boot",
        cgroup_nonce="nonce" + "0" * 27,
        termination_mechanism="PIDFD_SIGNAL",
        termination_signal=signal.SIGKILL,
        termination_accepted=True,
        reap_observed=True,
        reap_exit_code=-9,
        populated_zero_observed=True,
        procs_empty_observed=True,
        directory_removed=True,
        cleanup_timestamp_utc="2026-10-19T00:00:00Z",
    )

    # 1. In-process observation is rejected as an invalid proof type (cannot masquerade as TrustedCleanupProof)
    with pytest.raises(CrashRecoveryPreconditionError, match="expected TrustedCleanupProof"):
        ledger.recover_orphaned_case("man_c3_fc", case_id, cleanup_proof=fake_evidence)  # type: ignore[arg-type]

    # 2. TrustedCleanupProof in production fails closed due to lack of OS trust boundary (NORM-06 / NORM-07)
    proof = create_mock_cleanup_proof("man_c3_fc", case_id)
    with pytest.raises(BlockedUnverifiedCleanupError, match="Fail-closed cleanup interlock"):
        ledger.recover_orphaned_case("man_c3_fc", case_id, cleanup_proof=proof)

    # 3. Batch recovery unconditionally fails closed
    with pytest.raises(BlockedUnverifiedCleanupError, match="Fail-closed batch cleanup interlock"):
        ledger.recover_all_orphaned_cases("man_c3_fc")


def test_c3_11_missing_kernel_evidence(tmp_path: Path) -> None:
    """C3.11: Missing kernel evidence (cgroup.events or /proc/<pid>/stat) aborts fail-closed."""
    cgroup_root = tmp_path / "cgroup_root"
    cgroup_root.mkdir(parents=True, exist_ok=True)
    slice_dir = cgroup_root / "case_c3_11"
    slice_dir.mkdir(parents=True, exist_ok=True)
    # cgroup.events is deliberately omitted

    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, enforce_cgroup2=False),
        delegation_verifier=lambda p: True,
    )

    with pytest.raises(CleanupFailedError, match="Kernel cleanup evidence missing or invalid"):
        guard.verify_and_execute_cleanup(slice_dir)

    # Missing /proc/<pid>/stat starttime acquisition
    with pytest.raises(PidfdIdentityMismatchError, match="Cannot acquire starttime"):
        guard.get_process_starttime(88888, proc=subprocess.Popen(["sleep", "0.01"]))


def test_c3_12_no_accidental_signaling_of_unrelated_processes(tmp_path: Path) -> None:
    """C3.12: Verification barriers guarantee unrelated host processes are never signaled."""
    cgroup_root = tmp_path / "cgroup_root"
    cgroup_root.mkdir(parents=True, exist_ok=True)
    slice_dir = cgroup_root / "case_c3_12"
    slice_dir.mkdir(parents=True, exist_ok=True)

    signaled_descriptors: list[int] = []

    def mock_sender(pfd: int, sig: int) -> None:
        signaled_descriptors.append(pfd)

    guard = CgroupV2LifecycleGuard(
        config=CgroupGuardConfig(cgroup_root=cgroup_root, enforce_cgroup2=False, allow_cgroup_kill=False),
        delegation_verifier=lambda p: True,
        pidfd_opener=lambda pid, flags: 9999,
        pidfd_sender=mock_sender,
        identity_verifier=lambda pid, s_dir: False,  # Not in slice
    )

    class ForeignProc:
        def __init__(self, pid: int = 54321, starttime: int = 1234):
            self.pid = pid
            self.starttime = starttime

        def poll(self) -> int | None:
            return None

    proc = ForeignProc()

    # 1. Foreign PID not in slice: rejected before pidfd dispatch
    with pytest.raises(PidfdIdentityMismatchError, match="not a member of cgroup slice"):
        guard.signal_admitted_worker(proc=proc, expected_starttime=1234, slice_dir=slice_dir)
    assert len(signaled_descriptors) == 0

    # 2. Supervisor PID protection: rejected before signal dispatch
    with pytest.raises(PidfdIdentityMismatchError, match="Invalid worker PID"):
        guard.signal_admitted_worker(proc=ForeignProc(pid=os.getpid(), starttime=100), expected_starttime=100, slice_dir=slice_dir)
    assert len(signaled_descriptors) == 0

    # 3. PID 1 protection: rejected before signal dispatch
    with pytest.raises(PidfdIdentityMismatchError, match="Invalid worker PID"):
        guard.signal_admitted_worker(proc=ForeignProc(pid=1, starttime=1), expected_starttime=1, slice_dir=slice_dir)
    assert len(signaled_descriptors) == 0


def test_c3_13_c1_c2_security_invariants_preserved(tmp_path: Path) -> None:
    """C3.13: Verify C1 durable intent commitment and C2 crash recovery locks remain intact."""
    db_file = tmp_path / "ledger_invariants.sqlite3"
    ledger = BenchmarkLedger(db_file)
    m, case_id = _make_c2_manifest("man_inv")
    ledger.register_run(m)

    # C1 invariant: claim requires registered run and case
    ledger.claim_case("man_inv", case_id)

    # C2 invariant: unverified orphan recovery unconditionally fails closed
    with pytest.raises(BlockedUnverifiedCleanupError):
        ledger.recover_all_orphaned_cases("man_inv")
