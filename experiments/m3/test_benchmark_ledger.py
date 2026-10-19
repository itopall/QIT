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
    CANONICAL_CASE_STATUSES,
    CANONICAL_RUN_STATUSES,
    BenchmarkLedger,
    BenchmarkRunRecord,
    CaseNotFoundError,
    CaseRecord,
    CaseResultPayload,
    ConflictingLedgerError,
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
