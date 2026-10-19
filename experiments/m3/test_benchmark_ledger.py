"""Tests for QIT Milestone M3 / Track 4 — SQLite Ledger Engine (TASK-07A).

Verifies schema constraints, transaction isolation, monotonic state transitions,
foreign key cascades, terminal state immutability, crash recovery preconditions,
and strict max_retries = 0 invariants under Contract QIT-M3-WP7-CONTRACT-01 v1.0.1.
"""

from __future__ import annotations

import sqlite3
from typing import Any
import pytest

from experiments.m3.benchmark_ledger import (
    BENCHMARK_RUNS_TABLE_DDL,
    CASE_RECORDS_TABLE_DDL,
    CONSUMED_AUTHORIZATIONS_INDEX_DDL,
    CONSUMED_AUTHORIZATIONS_TABLE_DDL,
    CANONICAL_CASE_STATUSES,
    CANONICAL_RUN_STATUSES,
    BenchmarkLedger,
    BenchmarkRunRecord,
    CaseNotFoundError,
    CaseRecord,
    CaseResultPayload,
    ConflictingLedgerError,
    ConsumedAuthorizationRecord,
    CrashRecoveryPreconditionError,
    DuplicateCaseError,
    InvalidStateTransitionError,
    LedgerIntegrityError,
    LedgerLockTimeoutError,
    ManifestMismatchError,
    RunSummary,
    TerminalStateImmutableError,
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


def test_crash_recovery_precondition_required(tmp_path):
    """recover_orphaned_case fails closed if verified_cleanup is False or missing."""
    db_file = tmp_path / "test_recovery_precond.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-crash-01")
    ledger.register_run(manifest)

    case_id = manifest.cases[0].case_id
    ledger.claim_case("manifest-crash-01", case_id)

    # Attempt recovery with verified_cleanup=False
    with pytest.raises(CrashRecoveryPreconditionError, match="cleanup must be verified"):
        ledger.recover_orphaned_case(
            "manifest-crash-01",
            case_id,
            verified_cleanup=False,
        )

    # Check that case is still RUNNING (not sealed without cleanup)
    rec = ledger.get_case_record("manifest-crash-01", case_id)
    assert rec.status == "RUNNING"


def test_crash_recovery_verified_cleanup_success(tmp_path):
    """When verified_cleanup=True, orphaned RUNNING case is sealed as CRASH_ABORTED."""
    db_file = tmp_path / "test_recovery_success.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-crash-02")
    ledger.register_run(manifest)

    case_id = manifest.cases[0].case_id
    ledger.claim_case("manifest-crash-02", case_id)

    # Verify orphans list
    orphans = ledger.get_orphaned_cases("manifest-crash-02")
    assert len(orphans) == 1
    assert orphans[0].case_id == case_id

    # Recover with verified cleanup
    recovered = ledger.recover_orphaned_case(
        "manifest-crash-02",
        case_id,
        verified_cleanup=True,
        error_message="SUPERVISOR_REBOOT_SIMULATION",
    )

    assert recovered.status == "CRASH_ABORTED"
    assert recovered.error_message == "SUPERVISOR_REBOOT_SIMULATION"
    assert recovered.completed_at_utc is not None

    # Run status transitions to ABORTED
    run_rec = ledger.get_run_record("manifest-crash-02")
    assert run_rec.status == "ABORTED"

    # Idempotent second recovery
    second_rec = ledger.recover_orphaned_case(
        "manifest-crash-02",
        case_id,
        verified_cleanup=True,
    )
    assert second_rec.status == "CRASH_ABORTED"


def test_crash_recovery_cannot_abort_pending_or_completed_case(tmp_path):
    """Cannot crash-abort a case that is PENDING or already COMPLETED."""
    db_file = tmp_path / "test_recovery_invalid.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-crash-03")
    ledger.register_run(manifest)

    c1_id = manifest.cases[0].case_id  # PENDING
    c2_id = manifest.cases[1].case_id  # will be COMPLETED
    ledger.claim_case("manifest-crash-03", c2_id)
    ledger.commit_case_result("manifest-crash-03", c2_id, CaseResultPayload(status="COMPLETED", is_feasible=1))

    # Cannot crash-abort PENDING case
    with pytest.raises(InvalidStateTransitionError, match="case is PENDING"):
        ledger.recover_orphaned_case("manifest-crash-03", c1_id, verified_cleanup=True)

    # Cannot crash-abort COMPLETED case
    with pytest.raises(TerminalStateImmutableError, match="already in terminal state"):
        ledger.recover_orphaned_case("manifest-crash-03", c2_id, verified_cleanup=True)


def test_max_retries_zero_guarantee(tmp_path):
    """Resetting terminal or aborted cases back to PENDING is strictly forbidden."""
    db_file = tmp_path / "test_max_retries.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-retry-01")
    ledger.register_run(manifest)

    case_id = manifest.cases[0].case_id
    ledger.claim_case("manifest-retry-01", case_id)
    ledger.recover_orphaned_case("manifest-retry-01", case_id, verified_cleanup=True)

    # reset_case_to_pending unconditionally raises
    with pytest.raises(InvalidStateTransitionError, match="Strict max_retries=0 guarantee"):
        ledger.reset_case_to_pending("manifest-retry-01", case_id)


def test_recover_all_orphaned_cases(tmp_path):
    """recover_all_orphaned_cases recovers multiple running cases atomically."""
    db_file = tmp_path / "test_recover_all.sqlite3"
    ledger = BenchmarkLedger(db_file)

    manifest = make_dummy_manifest(manifest_id="manifest-recover-all")
    ledger.register_run(manifest)

    # Claim two cases
    ledger.claim_case("manifest-recover-all", manifest.cases[0].case_id)
    ledger.claim_case("manifest-recover-all", manifest.cases[1].case_id)

    orphans = ledger.get_orphaned_cases("manifest-recover-all")
    assert len(orphans) == 2

    recovered = ledger.recover_all_orphaned_cases(
        "manifest-recover-all",
        verified_cleanup=True,
    )
    assert len(recovered) == 2
    assert all(r.status == "CRASH_ABORTED" for r in recovered)

    assert len(ledger.get_orphaned_cases("manifest-recover-all")) == 0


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


def test_claim_and_consume_terminal_cases_immutable(tmp_path):
    """Cases already in terminal states cannot be claimed with claim_and_consume_case."""
    db_file = tmp_path / "test_auth_terminal.sqlite3"
    ledger = BenchmarkLedger(db_file)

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
    ledger.claim_case("manifest-term", c2)
    ledger.recover_orphaned_case("manifest-term", c2, verified_cleanup=True)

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
