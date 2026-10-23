"""Tests for QIT Milestone M3 / Track 4 — SQLite Ledger Engine (TASK-07A).

Verifies schema constraints, transaction isolation, monotonic state transitions,
foreign key cascades, terminal state immutability, crash recovery preconditions,
and strict max_retries = 0 invariants under Contract QIT-M3-WP7-CONTRACT-01 v1.0.1.
"""

from __future__ import annotations

import dataclasses
from datetime import datetime, timedelta, timezone
import inspect
import json
import os
from pathlib import Path
import signal
import sqlite3
import stat
import subprocess
import tempfile
import threading
from typing import Any, Iterator, Mapping, Sequence
import uuid
import pytest

import experiments.m3.benchmark_ledger as benchmark_ledger_module
from experiments.m3.benchmark_ledger import (
    BENCHMARK_RUNS_TABLE_DDL,
    CASE_RECORDS_TABLE_DDL,
    CLEANUP_PROOFS_INDEX_DDL,
    CLEANUP_PROOFS_TABLE_DDL,
    CLEANUP_SCHEMA_ABSENT,
    CLEANUP_SCHEMA_CANONICAL_C5_2,
    CLEANUP_SCHEMA_LEGACY_C1,
    CONSUMED_AUTHORIZATIONS_INDEX_DDL,
    CONSUMED_AUTHORIZATIONS_TABLE_DDL,
    CONSUMED_CLEANUPS_INDEX_DDL,
    CONSUMED_CLEANUPS_TABLE_DDL,
    CANONICAL_AUTHORITY_TYPES,
    CANONICAL_CASE_STATUSES,
    CANONICAL_RUN_STATUSES,
    LEGACY_C1_CLEANUP_PROOFS_TABLE_DDL,
    TERMINAL_CASE_STATUSES,
    TRG_CLEANUP_PROOFS_NO_DELETE,
    TRG_CLEANUP_PROOFS_NO_UPDATE,
    TRG_CONSUMED_CLEANUPS_NO_DELETE,
    TRG_CONSUMED_CLEANUPS_NO_UPDATE,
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
    classify_cleanup_proofs_schema,
    cleanup_proof_relational_row,
    compute_proof_signature,
    create_mock_cleanup_proof,
    generate_cgroup_nonce,
    trusted_cleanup_proof_from_row,
    validate_cgroup_nonce,
    verify_canonical_cleanup_schema,
)
from experiments.m3.trusted_cleanup_proof import (
    SYNTHETIC_MOCK_PROOF_CLASSIFICATION,
    IncompatibleSchemaError,
    InMemoryNonceTracker,
    PhysicalCleanupObservations,
    ProofBindingMismatchError,
    ProofExpiredKeyError,
    ProofKeyError,
    ProofObservationError,
    ProofRevokedKeyError,
    ProofSchemaError,
    ProofSignatureError,
    ProofTrustClassificationError,
    ProofUnadmittedCrashError,
    ProofValidationError,
    SyntheticKeyPair,
    SyntheticKeyStore,
    SyntheticPublicKey,
    TrustedCleanupProofV1,
    WorkerIdentity,
    authorize_persisted_proof_key,
    create_synthetic_trusted_cleanup_proof,
    inspect_proof_signature_for_testing,
    parse_canonical_iso_timestamp,
    sign_proof_payload,
    validate_trusted_cleanup_proof,
    verify_sqlite_schema_compatibility,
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


# Column order used for synthetic C5.2 proof insertion (canonical 14-column schema)
_C5_2_CLEANUP_PROOF_INSERT_COLUMNS: tuple[str, ...] = (
    "proof_id", "manifest_id", "case_id", "cgroup_object_id", "boot_id", "mount_id",
    "cgroup_path", "primary_pid", "primary_starttime", "authority_type",
    "verified_at_utc", "proof_signature", "created_at_utc", "proof_payload",
)


def _require_synthetic_recovery_inputs(case_id: str, cleanup_proof: Any, key_store: Any) -> None:
    """TEST-ONLY: synthetic recovery accepts only signed C5.1 proofs and a public-key registry."""
    if not isinstance(cleanup_proof, TrustedCleanupProofV1):
        raise CrashRecoveryPreconditionError(
            f"Invalid cleanup proof type for case {case_id!r}: "
            f"expected C5.1 TrustedCleanupProofV1, got {type(cleanup_proof).__name__}"
        )
    if not isinstance(key_store, SyntheticKeyStore):
        raise CrashRecoveryPreconditionError(
            f"Synthetic recovery for case {case_id!r} requires a SyntheticKeyStore of public keys, "
            f"got {type(key_store).__name__}"
        )


def _normalize_proof_nonce(nonce: str) -> str:
    """TEST-ONLY: durable replay key for a proof nonce (trim + lowercase, as InMemoryNonceTracker)."""
    return nonce.strip().lower()


def _durable_utc_instant(case_id: str, column: str, value: Any) -> datetime:
    """TEST-ONLY: normalize a durable case_records timestamp to a UTC instant, fail-closed.

    Missing, non-text, naive, non-zero-offset or unparseable values raise LedgerIntegrityError.
    UTC-equivalent spellings ('Z', '+00:00', '-00:00', any fractional precision) compare as instants.
    """
    if not isinstance(value, str):
        raise LedgerIntegrityError(
            f"Durable {column} for case {case_id!r} is missing or not TEXT ({value!r}); case remains RUNNING."
        )
    try:
        return parse_canonical_iso_timestamp(value, column)
    except ProofValidationError as exc:
        raise LedgerIntegrityError(
            f"Durable {column} for case {case_id!r} is not a canonical UTC timestamp ({value!r}); case remains RUNNING."
        ) from exc


def _synthetic_recover_case_in_transaction(
    cursor: sqlite3.Cursor,
    *,
    manifest_id: str,
    case_id: str,
    cleanup_proof: TrustedCleanupProofV1,
    key_store: SyntheticKeyStore,
    recovery_execution_id: str,
    error_message: str,
) -> CaseRecord:
    """TEST-ONLY synthetic recovery of one orphaned case inside the caller's BEGIN IMMEDIATE transaction.

    Strictly private to DisposableMockRecoveryHarness. It never authorizes production recovery:
    the production BenchmarkLedger recovery APIs remain unconditionally BlockedUnverifiedCleanupError.

    Order of enforcement:
    0. Canonical C5.2 schema (IncompatibleSchemaError otherwise).
    1. Terminal-state Policy B: every terminal state, CRASH_ABORTED included, is immutable. A well-formed
       retry (C5.1 TrustedCleanupProofV1 plus SyntheticKeyStore) raises TerminalStateImmutableError
       before any proof content is evaluated; no idempotent success exists. Malformed input (wrong proof
       type or key_store) is rejected earlier by the harness with CrashRecoveryPreconditionError. Either
       way the terminal case is never mutated.
    2. Proof target, NORM-11 authorization, NORM-05 admission and NORM-03 cgroup identity
       (cgroup_object_id, boot_id, mount_id, cgroup_nonce) bound to durable case records, and
       durable chronology t_spawn_intent_utc <= admitted_at_utc on normalized UTC instants.
    3. Complete C5.1 validation with execution_id bound to the durable consumed authorization,
       using only the trusted internal clock (no caller-supplied verification time exists here).
    3b. Temporal binding (F2): the signed admitted_at_utc equals the durable admission instant and
       the signed verified_at_utc is not before the durable spawn intent or durable admission.
    4. Durable replay rejection on proof_id, proof_signature, proof_nonce (trimmed, lowercased) and case (NORM-10).
    5. Proof row, consumption row and RUNNING -> CRASH_ABORTED transition in the same transaction.
    """
    verify_canonical_cleanup_schema(cursor)
    payload = cleanup_proof.payload

    # 1. Case existence and terminal immutability (Policy B)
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
            f"Cannot crash-abort case {case_id!r}: already in terminal state {current_status!r} "
            "(Policy B: terminal states are immutable; recovery retries are rejected)"
        )
    if current_status == "PENDING":
        raise InvalidStateTransitionError(
            f"Cannot crash-abort case {case_id!r}: case is PENDING and was never running"
        )
    if current_status != "RUNNING":
        raise InvalidStateTransitionError(
            f"Cannot crash-abort case {case_id!r}: unexpected current status {current_status!r}"
        )

    # 2a. Proof must certify exactly this target case
    if payload.manifest_id != manifest_id or payload.case_id != case_id:
        raise ConflictingLedgerError(
            f"Cleanup proof manifest/case mismatch: proof certifies ({payload.manifest_id!r}, {payload.case_id!r}), "
            f"target is ({manifest_id!r}, {case_id!r})"
        )

    # 2b. Authorization integrity (NORM-11); the durable execution_id binds the proof
    cursor.execute(
        "SELECT execution_id FROM consumed_authorizations WHERE manifest_id = ? AND case_id = ?;",
        (manifest_id, case_id),
    )
    auth_rows = cursor.fetchall()
    if len(auth_rows) != 1:
        raise InvalidStateTransitionError(
            f"Authorization integrity violation: case {case_id!r} has {len(auth_rows)} consumed authorization "
            "record(s) in consumed_authorizations (exactly 1 required under NORM-11); case remains RUNNING."
        )
    durable_execution_id = str(auth_rows[0]["execution_id"])

    # 2c. Cgroup admission completeness (NORM-05)
    admitted_at = row["admitted_at_utc"]
    rec_ino = row["cgroup_ino"]
    rec_boot = row["cgroup_boot_id"]
    rec_mount = row["cgroup_mount_id"]
    rec_nonce = row["cgroup_nonce"]
    if None in (admitted_at, rec_ino, rec_boot, rec_mount, rec_nonce):
        raise BlockedUnadmittedCrashError(
            f"Pre-admission crash interlock: case {case_id!r} has incomplete cgroup admission "
            f"(admitted_at={admitted_at!r}, ino={rec_ino!r}, boot={rec_boot!r}, "
            f"mount={rec_mount!r}, nonce={rec_nonce!r}). "
            f"All 4 cgroup identity fields and admitted timestamp are required under NORM-05; case remains RUNNING."
        )

    # 2c'. Durable chronology: spawn intent precedes admission (instants, never string order)
    durable_spawn_dt = _durable_utc_instant(case_id, "t_spawn_intent_utc", row["t_spawn_intent_utc"])
    durable_admitted_dt = _durable_utc_instant(case_id, "admitted_at_utc", admitted_at)
    if durable_admitted_dt < durable_spawn_dt:
        raise LedgerIntegrityError(
            f"Impossible durable chronology for case {case_id!r}: admitted_at_utc ({admitted_at}) precedes "
            f"t_spawn_intent_utc ({row['t_spawn_intent_utc']}); case remains RUNNING."
        )

    # 2d. Cgroup object identity bound to the pre-spawn durable record (NORM-03)
    ident = payload.cgroup_identity
    for field_name, proof_value, record_name, record_value in (
        ("cgroup_object_id", ident.cgroup_object_id, "cgroup_ino", rec_ino),
        ("boot_id", ident.boot_id, "cgroup_boot_id", rec_boot),
        ("mount_id", ident.mount_id, "cgroup_mount_id", rec_mount),
        ("cgroup_nonce", ident.cgroup_nonce, "cgroup_nonce", rec_nonce),
    ):
        if proof_value != record_value:
            raise CgroupIdentityMismatchError(
                f"Cgroup identity mismatch for case {case_id!r}: proof {field_name}={proof_value!r}, "
                f"recorded {record_name}={record_value!r} (ABA reuse / identity substitution detected)."
            )

    # 3. Complete C5.1 validation contract: Ed25519 signature over RFC 8785 bytes, key status and
    #    validity on the trusted clock, signed SYNTHETIC trust classification, admission attestation,
    #    worker reaping and physical cleanup observations, plus execution/cgroup bindings.
    #    The per-call nonce tracker only satisfies the C5.1 API; the durable ledger is the replay authority.
    validate_trusted_cleanup_proof(
        cleanup_proof,
        key_store=key_store,
        nonce_tracker=InMemoryNonceTracker(),
        expected_manifest_id=manifest_id,
        expected_case_id=case_id,
        expected_execution_id=durable_execution_id,
        expected_boot_id=rec_boot,
        expected_cgroup_object_id=rec_ino,
        expected_trust_classification=SYNTHETIC_MOCK_PROOF_CLASSIFICATION,
        require_cgroup_admission=True,
    )

    # 3b. Temporal binding of the (now authenticated) signed timestamps to durable records (F2)
    proof_admitted_dt = parse_canonical_iso_timestamp(payload.admitted_at_utc, "admitted_at_utc")
    proof_verified_dt = parse_canonical_iso_timestamp(payload.verified_at_utc, "verified_at_utc")
    if proof_admitted_dt != durable_admitted_dt:
        raise ProofBindingMismatchError(
            f"Temporal binding mismatch for case {case_id!r}: proof admitted_at_utc ({payload.admitted_at_utc}) "
            f"differs from durable admitted_at_utc ({admitted_at})."
        )
    if proof_verified_dt < durable_spawn_dt:
        raise ProofBindingMismatchError(
            f"Impossible cleanup chronology for case {case_id!r}: proof verified_at_utc ({payload.verified_at_utc}) "
            f"precedes durable t_spawn_intent_utc ({row['t_spawn_intent_utc']})."
        )
    if proof_verified_dt < durable_admitted_dt:
        raise ProofBindingMismatchError(
            f"Impossible cleanup chronology for case {case_id!r}: proof verified_at_utc ({payload.verified_at_utc}) "
            f"precedes durable admitted_at_utc ({admitted_at})."
        )

    # 4. Durable replay rejection (NORM-10), evaluated inside the serialized write transaction
    cursor.execute(
        "SELECT manifest_id, case_id FROM consumed_cleanups WHERE proof_id = ?;",
        (payload.proof_id,),
    )
    existing_consumed = cursor.fetchone()
    if existing_consumed is not None:
        raise ConflictingLedgerError(
            f"Cleanup proof {payload.proof_id!r} has already been consumed for "
            f"manifest {existing_consumed['manifest_id']!r}, case {existing_consumed['case_id']!r}. "
            "Replay attempt rejected under NORM-10."
        )
    cursor.execute(
        "SELECT proof_id FROM cleanup_proofs WHERE proof_id = ? OR proof_signature = ?;",
        (payload.proof_id, cleanup_proof.proof_signature.lower()),
    )
    if cursor.fetchone() is not None:
        raise ConflictingLedgerError(
            f"Cleanup proof {payload.proof_id!r} (or its signature) has already been recorded. "
            "Replay attempt rejected under NORM-10."
        )
    # Nonces compare trimmed and lowercased, exactly as InMemoryNonceTracker does; the persisted
    # signed payloads are read verbatim and never rewritten.
    proof_nonce_key = _normalize_proof_nonce(payload.proof_nonce)
    cursor.execute(
        "SELECT proof_id, json_extract(proof_payload, '$.proof_nonce') AS proof_nonce FROM cleanup_proofs;"
    )
    for nonce_row in cursor.fetchall():
        stored_nonce = nonce_row["proof_nonce"]
        if not isinstance(stored_nonce, str):
            raise LedgerIntegrityError(
                f"Persisted proof {nonce_row['proof_id']!r} has no TEXT proof_nonce in proof_payload; "
                "replay state cannot be established and the case remains RUNNING."
            )
        if _normalize_proof_nonce(stored_nonce) == proof_nonce_key:
            raise ConflictingLedgerError(
                f"Proof nonce has already been consumed by persisted proof {nonce_row['proof_id']!r}. "
                "Replay attempt rejected under NORM-10."
            )
    cursor.execute(
        "SELECT proof_id FROM consumed_cleanups WHERE manifest_id = ? AND case_id = ?;",
        (manifest_id, case_id),
    )
    if cursor.fetchone() is not None:
        raise ConflictingLedgerError(
            f"Case {case_id!r} already has a consumed cleanup proof. Replay attempt rejected under NORM-10."
        )

    # 5. Persist proof, consumption and transition atomically
    proof_row = cleanup_proof_relational_row(cleanup_proof)
    try:
        cursor.execute(
            f"INSERT INTO cleanup_proofs ({', '.join(_C5_2_CLEANUP_PROOF_INSERT_COLUMNS)}) "
            f"VALUES ({', '.join('?' for _ in _C5_2_CLEANUP_PROOF_INSERT_COLUMNS)});",
            tuple(proof_row[col] for col in _C5_2_CLEANUP_PROOF_INSERT_COLUMNS),
        )
    except sqlite3.IntegrityError as exc:
        raise ConflictingLedgerError(f"Failed to record cleanup proof: {exc}") from exc

    # Persisted state must reconstruct and re-verify the identical signed proof
    cursor.execute("SELECT * FROM cleanup_proofs WHERE proof_id = ?;", (payload.proof_id,))
    persisted = trusted_cleanup_proof_from_row(cursor.fetchone(), key_store=key_store)
    if persisted.to_json() != cleanup_proof.to_json():
        raise ProofBindingMismatchError("Persisted cleanup proof diverges from the validated signed proof.")

    consumed_at_utc = datetime.now(timezone.utc).isoformat()
    try:
        cursor.execute(
            "INSERT INTO consumed_cleanups ("
            "proof_id, manifest_id, case_id, consumed_at_utc, recovery_execution_id"
            ") VALUES (?, ?, ?, ?, ?);",
            (payload.proof_id, manifest_id, case_id, consumed_at_utc, recovery_execution_id),
        )
    except sqlite3.IntegrityError as exc:
        raise ConflictingLedgerError(f"Failed to record cleanup proof consumption: {exc}") from exc

    cursor.execute(
        "UPDATE case_records SET status = 'CRASH_ABORTED', error_message = ?, completed_at_utc = ? "
        "WHERE manifest_id = ? AND case_id = ? AND status = 'RUNNING';",
        (error_message, consumed_at_utc, manifest_id, case_id),
    )
    if cursor.rowcount != 1:
        raise ConflictingLedgerError(
            f"Atomic crash recovery failed: expected rowcount 1, got {cursor.rowcount}"
        )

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
    7. C5.2 Synthetic Recovery: Recovery accepts only Ed25519-signed C5.1 TrustedCleanupProofV1
       proofs classified SYNTHETIC_TEST_ONLY_MOCK_PROOF, validated against a public-key
       SyntheticKeyStore and the durable case/authorization/cgroup records, and persists the
       14-column proof, its consumption and the CRASH_ABORTED transition in one BEGIN IMMEDIATE
       transaction. Terminal states are immutable (Policy B): well-formed retries raise
       TerminalStateImmutableError, while malformed input (wrong proof type or key_store) raises
       CrashRecoveryPreconditionError before the database is touched; no terminal case is ever
       mutated. Success here grants no production authorization.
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
        cleanup_proof: TrustedCleanupProofV1,
        key_store: SyntheticKeyStore,
        recovery_execution_id: str | None = None,
        error_message: str = "ORCHESTRATOR_CRASH_OR_UNEXPECTED_TERMINATION",
    ) -> CaseRecord:
        """Synthetic single-case recovery on the disposable database (one BEGIN IMMEDIATE transaction)."""
        _require_synthetic_recovery_inputs(case_id, cleanup_proof, key_store)
        exec_id = recovery_execution_id or str(uuid.uuid4())
        with self.ledger._transaction(immediate=True) as cursor:
            return _synthetic_recover_case_in_transaction(
                cursor,
                manifest_id=manifest_id,
                case_id=case_id,
                cleanup_proof=cleanup_proof,
                key_store=key_store,
                recovery_execution_id=exec_id,
                error_message=error_message,
            )

    def recover_all_orphaned_cases(
        self,
        manifest_id: str,
        *,
        cleanup_proofs: Sequence[TrustedCleanupProofV1] | Mapping[str, TrustedCleanupProofV1],
        key_store: SyntheticKeyStore,
        error_message: str = "ORCHESTRATOR_CRASH_OR_UNEXPECTED_TERMINATION",
        _simulate_failure_at_case_index: int | None = None,
    ) -> tuple[CaseRecord, ...]:
        """Atomic all-or-nothing synthetic batch recovery on the disposable database.

        All cases roll back atomically if any single validation or mutation fails.
        """
        proofs_by_case: dict[str, TrustedCleanupProofV1] = {}
        if isinstance(cleanup_proofs, Mapping):
            for k, v in cleanup_proofs.items():
                proofs_by_case[str(k)] = v
        else:
            for p in cleanup_proofs:
                if not isinstance(p, TrustedCleanupProofV1):
                    raise CrashRecoveryPreconditionError(
                        f"Invalid cleanup proof type in batch: expected TrustedCleanupProofV1, got {type(p).__name__}"
                    )
                proofs_by_case[p.payload.case_id] = p

        orphans = self.ledger.get_orphaned_cases(manifest_id)
        for c in orphans:
            if c.case_id not in proofs_by_case:
                raise CrashRecoveryPreconditionError(f"Missing required cleanup proof for orphaned case {c.case_id!r}")
            _require_synthetic_recovery_inputs(c.case_id, proofs_by_case[c.case_id], key_store)

        with self.ledger._transaction(immediate=True) as cursor:
            recovered: list[CaseRecord] = []
            for idx, c in enumerate(orphans):
                if _simulate_failure_at_case_index is not None and idx == _simulate_failure_at_case_index:
                    cursor.execute("INSERT INTO non_existent_table_for_simulated_failure VALUES (1);")
                recovered.append(
                    _synthetic_recover_case_in_transaction(
                        cursor,
                        manifest_id=manifest_id,
                        case_id=c.case_id,
                        cleanup_proof=proofs_by_case[c.case_id],
                        key_store=key_store,
                        recovery_execution_id=str(uuid.uuid4()),
                        error_message=error_message,
                    )
                )
            return tuple(recovered)

# --- TEST-ONLY synthetic C5.2-B cleanup_proofs migration (H2-A) ---

# Migration statement for an empty C1 table: NOT NULL without DEFAULT, so SQLite itself
# refuses the change if any row exists and no historical payload can ever be fabricated.
CLEANUP_PROOFS_ADD_PAYLOAD_COLUMN_SQL: str = (
    "ALTER TABLE cleanup_proofs ADD COLUMN proof_payload TEXT NOT NULL;"
)

# _synthetic_migrate_empty_cleanup_proofs_table() outcomes
MIGRATION_CREATED_CANONICAL_SCHEMA: str = "CREATED_CANONICAL_SCHEMA"
MIGRATION_MIGRATED_EMPTY_C1_TABLE: str = "MIGRATED_EMPTY_C1_TABLE"
MIGRATION_ALREADY_CANONICAL: str = "ALREADY_CANONICAL"


def _require_foreign_key_integrity(cursor: sqlite3.Cursor) -> None:
    cursor.execute("PRAGMA foreign_key_check;")
    violations = cursor.fetchall()
    if violations:
        raise LedgerIntegrityError(
            f"PRAGMA foreign_key_check reported {len(violations)} violation(s): "
            f"{[tuple(v) for v in violations[:5]]}"
        )


def _synthetic_migrate_empty_cleanup_proofs_table(ledger: BenchmarkLedger) -> str:
    """Upgrade cleanup_proofs to the canonical C5.2 schema without fabricating proofs (TEST-ONLY).

    Reachable only through DisposableMigrationHarness, i.e. on a database file the harness itself
    created exclusively inside its private temporary directory. Runs under a single BEGIN IMMEDIATE
    transaction with PRAGMA foreign_keys = ON:
    - Fresh database (no cleanup_proofs): creates the canonical 14-column schema.
    - Legacy C1 table that is empty inside the transaction: ALTER TABLE ADD COLUMN
      proof_payload TEXT NOT NULL (no DEFAULT); existing keys, indexes, foreign keys and
      triggers are kept. No table is recreated or dropped and foreign keys are never disabled.
    - Legacy C1 table containing any row: IncompatibleSchemaError, no mutation.
    - Already canonical: validated, no mutation.
    - Unknown or malformed schema: IncompatibleSchemaError, no mutation.
    The resulting schema is validated and PRAGMA foreign_key_check must be clean before COMMIT.
    """
    with ledger._transaction(immediate=True) as cursor:
        cursor.execute("PRAGMA foreign_keys;")
        fk_row = cursor.fetchone()
        if fk_row is None or int(fk_row[0]) != 1:
            raise LedgerIntegrityError(
                "Migration refused: PRAGMA foreign_keys must be ON for the migrating connection."
            )

        kind = classify_cleanup_proofs_schema(cursor)
        if kind == CLEANUP_SCHEMA_ABSENT:
            ledger._create_schema(cursor)
            outcome = MIGRATION_CREATED_CANONICAL_SCHEMA
        elif kind == CLEANUP_SCHEMA_LEGACY_C1:
            cursor.execute("SELECT COUNT(*) FROM cleanup_proofs;")
            proof_rows = int(cursor.fetchone()[0])
            cursor.execute("SELECT COUNT(*) FROM consumed_cleanups;")
            consumed_rows = int(cursor.fetchone()[0])
            if proof_rows or consumed_rows:
                raise IncompatibleSchemaError(
                    f"Refusing C5.2 migration of populated legacy C1 cleanup tables "
                    f"(cleanup_proofs={proof_rows}, consumed_cleanups={consumed_rows}): "
                    "historical proofs lack signed proof_payload and cannot be reconstructed."
                )
            cursor.execute(CLEANUP_PROOFS_ADD_PAYLOAD_COLUMN_SQL)
            outcome = MIGRATION_MIGRATED_EMPTY_C1_TABLE
        else:
            outcome = MIGRATION_ALREADY_CANONICAL

        # Looked up on the production module so tests can inject validation failures there
        benchmark_ledger_module.verify_canonical_cleanup_schema(cursor)
        _require_foreign_key_integrity(cursor)
        return outcome


class DisposableMigrationHarness:
    """TEST-ONLY owner of a private disposable SQLite database for synthetic C5.2-B migration.

    H2-A: the production BenchmarkLedger exposes no cleanup_proofs migration. Migration exists
    only here and only on the database file this harness created itself with O_CREAT | O_EXCL |
    O_NOFOLLOW (mode 0600) inside a fresh tempfile.TemporaryDirectory (mode 0700). Callers cannot
    supply a path, so no persistent ledger can be targeted through this API. Like
    DisposableMockRecoveryHarness, this is test isolation, not an OS security boundary against a
    process running under the same UID. Success here grants no persistent or production migration.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        if args or kwargs:
            raise ValueError(
                "DisposableMigrationHarness strictly creates its own isolated temporary database "
                "and rejects all caller-provided paths or directory arguments."
            )
        self._temp_dir: tempfile.TemporaryDirectory[str] | None = tempfile.TemporaryDirectory(
            prefix="qit_migration_disposable_"
        )
        self._temp_dir_path = Path(self._temp_dir.name).resolve()
        if self._temp_dir_path.is_symlink():
            self.close()
            raise LedgerIntegrityError("Temporary directory cannot be a symbolic link")

        self._db_path = self._temp_dir_path / f"disposable_migration_{uuid.uuid4().hex}.sqlite3"
        fd = os.open(self._db_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        self._ledger = BenchmarkLedger(self._db_path, auto_initialize=False)

    @property
    def ledger(self) -> BenchmarkLedger:
        if self._temp_dir is None:
            raise RuntimeError("DisposableMigrationHarness has already been closed")
        return self._ledger

    @property
    def db_path(self) -> Path:
        return self._db_path

    def migrate_empty_cleanup_proofs_table(self) -> str:
        """Run the synthetic migration on this harness's own disposable database only."""
        return _synthetic_migrate_empty_cleanup_proofs_table(self.ledger)

    def close(self) -> None:
        if self._temp_dir is not None:
            self._temp_dir.cleanup()
            self._temp_dir = None

    def __enter__(self) -> DisposableMigrationHarness:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass


@pytest.fixture
def migration() -> Iterator[DisposableMigrationHarness]:
    with DisposableMigrationHarness() as harness:
        yield harness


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
    """Helper to claim a case with valid authorization token and register complete admission tuple.

    The durable admitted_at_utc is remembered so _make_v1_proof can sign the same admission instant.
    """
    sig = f"sig-auth-{manifest_id}-{case_id}" + "0" * 30
    exec_id = f"exec-auth-{manifest_id}-{case_id}"
    ledger.claim_and_consume_case(manifest_id, case_id, sig, exec_id)
    admitted = ledger.record_cgroup_admission(
        manifest_id,
        case_id,
        cgroup_ino=cgroup_ino,
        cgroup_boot_id=cgroup_boot_id,
        cgroup_mount_id=cgroup_mount_id,
        cgroup_nonce=cgroup_nonce,
        admitted_at_utc=admitted_at_utc,
    )
    assert admitted.admitted_at_utc is not None
    _FIXTURE_DURABLE_ADMISSIONS[(manifest_id, case_id)] = admitted.admitted_at_utc


# (manifest_id, case_id) -> durable admitted_at_utc of the most recent _claim_and_admit_case call.
_FIXTURE_DURABLE_ADMISSIONS: dict[tuple[str, str], str] = {}


def _synthetic_keys(key_id: str = "key-synthetic-ed25519-ledger") -> tuple[SyntheticKeyPair, SyntheticKeyStore]:
    """Fresh synthetic Ed25519 key pair and a public-only key store containing it."""
    key_pair = SyntheticKeyPair.generate(key_id)
    key_store = SyntheticKeyStore()
    key_store.register_key(key_pair.to_public_key())
    return key_pair, key_store


def _make_v1_proof(
    manifest_id: str,
    case_id: str,
    *,
    keys: tuple[SyntheticKeyPair, SyntheticKeyStore] | None = None,
    execution_id: str | None = None,
    cgroup_object_id: int = 123456,
    boot_id: str = "mock-boot-id-0001",
    mount_id: int = 42,
    cgroup_nonce: str = "mock-nonce-128bit-0001",
    **overrides: Any,
) -> tuple[TrustedCleanupProofV1, SyntheticKeyStore]:
    """Signed synthetic C5.1 proof bound to the identity written by _claim_and_admit_case defaults.

    Default timestamps follow a physically possible order against the durable record:
    t_spawn_intent <= admitted (signed value == durable admission) <= verified == created <= now.
    """
    key_pair, key_store = keys or _synthetic_keys()
    now_iso = datetime.now(timezone.utc).isoformat()
    overrides.setdefault("admitted_at_utc", _FIXTURE_DURABLE_ADMISSIONS.get((manifest_id, case_id)))
    overrides.setdefault("verified_at_utc", now_iso)
    overrides.setdefault("created_at_utc", now_iso)
    proof, _, _ = create_synthetic_trusted_cleanup_proof(
        manifest_id=manifest_id,
        case_id=case_id,
        execution_id=execution_id or f"exec-auth-{manifest_id}-{case_id}",
        cgroup_object_id=cgroup_object_id,
        boot_id=boot_id,
        mount_id=mount_id,
        cgroup_nonce=cgroup_nonce,
        key_pair=key_pair,
        key_store=key_store,
        **overrides,
    )
    return proof, key_store


def _resign(proof: TrustedCleanupProofV1, key_pair: SyntheticKeyPair, **payload_changes: Any) -> TrustedCleanupProofV1:
    """Re-sign a modified payload with a legitimate key (valid signature over altered content)."""
    return sign_proof_payload(dataclasses.replace(proof.payload, **payload_changes), key_pair)


def _tamper(proof: TrustedCleanupProofV1, **payload_changes: Any) -> TrustedCleanupProofV1:
    """Alter signed payload content while keeping the original signature."""
    return TrustedCleanupProofV1(
        payload=dataclasses.replace(proof.payload, **payload_changes),
        proof_signature=proof.proof_signature,
    )


def _cleanup_row_counts(ledger: BenchmarkLedger) -> tuple[int, int]:
    with ledger._transaction(immediate=False) as cursor:
        cursor.execute("SELECT COUNT(*) FROM cleanup_proofs;")
        proofs = int(cursor.fetchone()[0])
        cursor.execute("SELECT COUNT(*) FROM consumed_cleanups;")
        consumed = int(cursor.fetchone()[0])
    return proofs, consumed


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

        keys = _synthetic_keys()
        proof1, key_store = _make_v1_proof("manifest-sim-sql", c1, keys=keys, cgroup_object_id=2001, cgroup_nonce="nonce-sim-1")
        proof2, _ = _make_v1_proof("manifest-sim-sql", c2, keys=keys, cgroup_object_id=2002, cgroup_nonce="nonce-sim-2")

        # Trigger simulated SQL failure on case index 1 (second case in batch)
        with pytest.raises(sqlite3.OperationalError, match="no such table: non_existent_table_for_simulated_failure"):
            harness.recover_all_orphaned_cases(
                "manifest-sim-sql",
                cleanup_proofs=[proof1, proof2],
                key_store=key_store,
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
        assert ledger.get_cleanup_proof(proof1.payload.proof_id) is None
        assert ledger.get_consumed_cleanup(proof1.payload.proof_id) is None
        assert _cleanup_row_counts(ledger) == (0, 0)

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

        proof, key_store = _make_v1_proof(
            "manifest-tb01-m2",
            case_id,
            cgroup_object_id=12345,
            boot_id="boot-test-01",
            mount_id=42,
            cgroup_nonce="nonce-test-01",
        )

        recovered = harness.recover_orphaned_case(
            "manifest-tb01-m2",
            case_id,
            cleanup_proof=proof,
            key_store=key_store,
            error_message="SUPERVISOR_REBOOT_SIMULATION",
        )

        assert recovered.status == "CRASH_ABORTED"
        assert recovered.error_message == "SUPERVISOR_REBOOT_SIMULATION"
        assert recovered.completed_at_utc is not None

        # Run status transitions to ABORTED
        run_rec = ledger.get_run_record("manifest-tb01-m2")
        assert run_rec.status == "ABORTED"

        # Verify proof was persisted in cleanup_proofs (13 relational columns + signed proof_payload)
        proof_id = proof.payload.proof_id
        stored_proof = ledger.get_cleanup_proof(proof_id)
        assert stored_proof is not None
        assert stored_proof.proof_id == proof_id
        assert stored_proof.proof_signature == proof.proof_signature
        assert stored_proof.cgroup_object_id == 12345
        assert not hasattr(stored_proof, "cgroup_nonce")
        persisted = ledger.get_trusted_cleanup_proof(proof_id, key_store=key_store)
        assert persisted is not None
        assert persisted.to_json() == proof.to_json()
        assert persisted.payload.cgroup_identity.cgroup_nonce == "nonce-test-01"

        # Verify proof consumption was recorded in consumed_cleanups
        consumed = ledger.get_consumed_cleanup(proof_id)
        assert consumed is not None
        assert consumed.proof_id == proof_id
        assert ledger.is_cleanup_proof_consumed(proof_id) is True

        # Policy B: a second recovery of the sealed case is rejected, never an idempotent success
        with pytest.raises(TerminalStateImmutableError, match="already in terminal state 'CRASH_ABORTED'"):
            harness.recover_orphaned_case(
                "manifest-tb01-m2",
                case_id,
                cleanup_proof=proof,
                key_store=key_store,
            )
        assert ledger.get_case_record("manifest-tb01-m2", case_id).error_message == "SUPERVISOR_REBOOT_SIMULATION"
        assert _cleanup_row_counts(ledger) == (1, 1)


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
        keys = _synthetic_keys()
        proof1, key_store = _make_v1_proof("manifest-tb01-m3", c1, keys=keys, cgroup_object_id=1001, cgroup_nonce="nonce-1")
        harness.recover_orphaned_case("manifest-tb01-m3", c1, cleanup_proof=proof1, key_store=key_store)

        # Attempt to replay proof1's proof_id for c2 (validly signed, otherwise correctly bound)
        replayed_proof, _ = _make_v1_proof(
            "manifest-tb01-m3",
            c2,
            keys=keys,
            proof_id=proof1.payload.proof_id,  # reused ID!
            cgroup_object_id=1002,
            cgroup_nonce="nonce-2",
        )

        with pytest.raises(ConflictingLedgerError, match="has already been consumed"):
            harness.recover_orphaned_case("manifest-tb01-m3", c2, cleanup_proof=replayed_proof, key_store=key_store)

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

        proof, key_store = _make_v1_proof("manifest-tb02-m1", case_id, execution_id=exec_id)

        with pytest.raises(BlockedUnadmittedCrashError, match="Pre-admission crash interlock"):
            harness.recover_orphaned_case("manifest-tb02-m1", case_id, cleanup_proof=proof, key_store=key_store)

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

        keys = _synthetic_keys()
        bound = dict(cgroup_object_id=55555, boot_id="original-boot-id", mount_id=42, cgroup_nonce="original-nonce")

        # 1. Inode mismatch
        p_mismatch_ino, key_store = _make_v1_proof("manifest-tb02-m2", case_id, keys=keys, **{**bound, "cgroup_object_id": 99999})
        with pytest.raises(CgroupIdentityMismatchError, match="cgroup_object_id="):
            harness.recover_orphaned_case("manifest-tb02-m2", case_id, cleanup_proof=p_mismatch_ino, key_store=key_store)

        # 2. Boot ID mismatch
        p_mismatch_boot, _ = _make_v1_proof("manifest-tb02-m2", case_id, keys=keys, **{**bound, "boot_id": "different-boot-id"})
        with pytest.raises(CgroupIdentityMismatchError, match="boot_id="):
            harness.recover_orphaned_case("manifest-tb02-m2", case_id, cleanup_proof=p_mismatch_boot, key_store=key_store)

        # 3. Mount ID mismatch
        p_mismatch_mount, _ = _make_v1_proof("manifest-tb02-m2", case_id, keys=keys, **{**bound, "mount_id": 99})
        with pytest.raises(CgroupIdentityMismatchError, match="mount_id="):
            harness.recover_orphaned_case("manifest-tb02-m2", case_id, cleanup_proof=p_mismatch_mount, key_store=key_store)

        # 4. Cgroup nonce mismatch (C5.2 binding of the pre-spawn nonce)
        p_mismatch_nonce, _ = _make_v1_proof("manifest-tb02-m2", case_id, keys=keys, **{**bound, "cgroup_nonce": "substituted-nonce"})
        with pytest.raises(CgroupIdentityMismatchError, match="cgroup_nonce="):
            harness.recover_orphaned_case("manifest-tb02-m2", case_id, cleanup_proof=p_mismatch_nonce, key_store=key_store)

        rec = ledger.get_case_record("manifest-tb02-m2", case_id)
        assert rec.status == "RUNNING"
        assert _cleanup_row_counts(ledger) == (0, 0)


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

        proof, key_store = _make_v1_proof(
            "manifest-no-auth", case_id, cgroup_object_id=12345, boot_id="b1", mount_id=1, cgroup_nonce="n1",
        )

        # Recovery fails closed under NORM-11
        with pytest.raises(InvalidStateTransitionError, match="Authorization integrity violation"):
            harness.recover_orphaned_case("manifest-no-auth", case_id, cleanup_proof=proof, key_store=key_store)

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

        keys = _synthetic_keys()
        proof1, key_store = _make_v1_proof("manifest-batch-ok", c1, keys=keys, cgroup_object_id=1001, cgroup_nonce="nonce-1")
        proof2, _ = _make_v1_proof("manifest-batch-ok", c2, keys=keys, cgroup_object_id=1002, cgroup_nonce="nonce-2")

        # Case 1: Partial / missing proof in batch causes atomic rollback (neither case is sealed)
        with pytest.raises(CrashRecoveryPreconditionError, match="Missing required cleanup proof"):
            harness.recover_all_orphaned_cases("manifest-batch-ok", cleanup_proofs=[proof1], key_store=key_store)

        assert ledger.get_case_record("manifest-batch-ok", c1).status == "RUNNING"
        assert ledger.get_case_record("manifest-batch-ok", c2).status == "RUNNING"

        # Case 1b: One invalid proof (tampered signature) rolls back the whole batch
        with pytest.raises(ProofSignatureError):
            harness.recover_all_orphaned_cases(
                "manifest-batch-ok",
                cleanup_proofs=[proof1, _tamper(proof2, execution_id="exec-forged")],
                key_store=key_store,
            )
        assert ledger.get_case_record("manifest-batch-ok", c1).status == "RUNNING"
        assert _cleanup_row_counts(ledger) == (0, 0)

        # Case 2: Full batch succeeds atomically
        recovered = harness.recover_all_orphaned_cases(
            "manifest-batch-ok",
            cleanup_proofs=[proof1, proof2],
            key_store=key_store,
        )
        assert len(recovered) == 2
        assert all(r.status == "CRASH_ABORTED" for r in recovered)
        assert len(ledger.get_orphaned_cases("manifest-batch-ok")) == 0
        assert _cleanup_row_counts(ledger) == (2, 2)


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
            proof, key_store = _make_v1_proof("manifest-fc01", case_id, execution_id=exec_id)
            harness.recover_orphaned_case("manifest-fc01", case_id, cleanup_proof=proof, key_store=key_store)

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

        keys = _synthetic_keys()
        proof1, key_store = _make_v1_proof("manifest-crash-03", c1_id, keys=keys)
        proof2, _ = _make_v1_proof("manifest-crash-03", c2_id, keys=keys)

        # Cannot crash-abort PENDING case
        with pytest.raises(InvalidStateTransitionError, match="case is PENDING"):
            harness.recover_orphaned_case("manifest-crash-03", c1_id, cleanup_proof=proof1, key_store=key_store)

        # Cannot crash-abort COMPLETED case
        with pytest.raises(TerminalStateImmutableError, match="already in terminal state"):
            harness.recover_orphaned_case("manifest-crash-03", c2_id, cleanup_proof=proof2, key_store=key_store)


def test_max_retries_zero_guarantee():
    """Resetting terminal or aborted cases back to PENDING is strictly forbidden."""
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger

        manifest = make_dummy_manifest(manifest_id="manifest-retry-01")
        ledger.register_run(manifest)

        case_id = manifest.cases[0].case_id
        _claim_and_admit_case(ledger, "manifest-retry-01", case_id)
        proof, key_store = _make_v1_proof("manifest-retry-01", case_id)
        harness.recover_orphaned_case("manifest-retry-01", case_id, cleanup_proof=proof, key_store=key_store)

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
        proof, key_store = _make_v1_proof("manifest-trig", case_id)
        harness.recover_orphaned_case("manifest-trig", case_id, cleanup_proof=proof, key_store=key_store)

        # Attempt direct SQL UPDATE on cleanup_proofs -> trigger aborts
        with pytest.raises((sqlite3.OperationalError, sqlite3.IntegrityError), match="cleanup_proofs records are permanently immutable"):
            with ledger._transaction(immediate=True) as cursor:
                cursor.execute("UPDATE cleanup_proofs SET authority_type = 'TAMPERED';")

        # Attempt direct SQL UPDATE of the signed proof_payload -> trigger aborts
        with pytest.raises((sqlite3.OperationalError, sqlite3.IntegrityError), match="cleanup_proofs records are permanently immutable"):
            with ledger._transaction(immediate=True) as cursor:
                cursor.execute("UPDATE cleanup_proofs SET proof_payload = '{}';")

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
        # Admission is recorded after the durable spawn intent (physically possible ordering)
        admitted2 = ledger.record_cgroup_admission(
            "manifest-term",
            c2,
            cgroup_ino=123456,
            cgroup_boot_id="mock-boot-id-0001",
            cgroup_mount_id=42,
            cgroup_nonce="mock-nonce-128bit-0001",
        )
        proof2, key_store = _make_v1_proof(
            "manifest-term", c2, execution_id=exec2, admitted_at_utc=admitted2.admitted_at_utc
        )
        harness.recover_orphaned_case("manifest-term", c2, cleanup_proof=proof2, key_store=key_store)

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
        proof, key_store = _make_v1_proof("manifest-c2-crash", case_id, execution_id=exec_id)
        with pytest.raises(BlockedUnadmittedCrashError, match="Pre-admission crash interlock"):
            harness.recover_orphaned_case("manifest-c2-crash", case_id, cleanup_proof=proof, key_store=key_store)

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


# ==============================================================================
# TASK-07C.2-C5.2-B — DURABLE ED25519 CLEANUP PROOF LEDGER VERIFICATION SUITE
# All databases are disposable (tmp_path or DisposableMockRecoveryHarness).
# ==============================================================================

_ALL_CLEANUP_TRIGGERS: tuple[str, ...] = (
    TRG_CLEANUP_PROOFS_NO_UPDATE,
    TRG_CLEANUP_PROOFS_NO_DELETE,
    TRG_CONSUMED_CLEANUPS_NO_UPDATE,
    TRG_CONSUMED_CLEANUPS_NO_DELETE,
)

_CANONICAL_COLUMN_ORDER: list[str] = [
    "proof_id", "manifest_id", "case_id", "cgroup_object_id", "boot_id", "mount_id",
    "cgroup_path", "primary_pid", "primary_starttime", "authority_type",
    "verified_at_utc", "proof_signature", "created_at_utc", "proof_payload",
]


def _create_raw_ledger_db(
    db_path: Path,
    *,
    cleanup_ddl: str | None = LEGACY_C1_CLEANUP_PROOFS_TABLE_DDL,
    cleanup_index: bool = True,
    consumed: bool = True,
    consumed_index: bool = True,
    triggers: Sequence[str] = _ALL_CLEANUP_TRIGGERS,
) -> None:
    """Create a ledger database directly with SQL (default: complete legacy C1 cleanup schema)."""
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        for ddl in (BENCHMARK_RUNS_TABLE_DDL, CASE_RECORDS_TABLE_DDL,
                    CONSUMED_AUTHORIZATIONS_TABLE_DDL, CONSUMED_AUTHORIZATIONS_INDEX_DDL):
            conn.execute(ddl)
        if cleanup_ddl is not None:
            conn.execute(cleanup_ddl)
            if cleanup_index:
                conn.execute(CLEANUP_PROOFS_INDEX_DDL)
        if consumed:
            conn.execute(CONSUMED_CLEANUPS_TABLE_DDL)
            if consumed_index:
                conn.execute(CONSUMED_CLEANUPS_INDEX_DDL)
        for trg in triggers:
            conn.execute(trg)
        conn.commit()
    finally:
        conn.close()


def _db_snapshot(db_path: Path) -> tuple[tuple[str, ...], int]:
    """Full logical dump (schema + data) and schema cookie, used to prove zero mutation."""
    conn = sqlite3.connect(str(db_path))
    try:
        return tuple(conn.iterdump()), int(conn.execute("PRAGMA schema_version;").fetchone()[0])
    finally:
        conn.close()


def _cleanup_columns(db_path: Path) -> list[tuple[str, str, int, Any]]:
    conn = sqlite3.connect(str(db_path))
    try:
        return [(r[1], r[2], r[3], r[4]) for r in conn.execute("PRAGMA table_info(cleanup_proofs);")]
    finally:
        conn.close()


def _insert_raw_proof_row(ledger: BenchmarkLedger, row: Mapping[str, Any]) -> None:
    with ledger._transaction(immediate=True) as cursor:
        cols = list(row)
        cursor.execute(
            f"INSERT INTO cleanup_proofs ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)});",
            tuple(row[c] for c in cols),
        )


def _registered_ledger(db_path: Path, manifest_id: str, n_cases: int = 3) -> tuple[BenchmarkLedger, list[str]]:
    cases = tuple(
        make_dummy_descriptor(f"fixture_01:cp_sat:PRIMARY:{i:02d}", "fixture_01", repeat_index=i)
        for i in range(n_cases)
    )
    manifest = make_dummy_manifest(manifest_id=manifest_id, cases=cases)
    ledger = BenchmarkLedger(db_path)
    ledger.register_run(manifest)
    return ledger, [c.case_id for c in manifest.cases]


def _harness_case(harness: DisposableMockRecoveryHarness, manifest_id: str, n_cases: int = 3) -> list[str]:
    cases = tuple(
        make_dummy_descriptor(f"fixture_01:cp_sat:PRIMARY:{i:02d}", "fixture_01", repeat_index=i)
        for i in range(n_cases)
    )
    manifest = make_dummy_manifest(manifest_id=manifest_id, cases=cases)
    harness.ledger.register_run(manifest)
    return [c.case_id for c in manifest.cases]


# --- 1. Fresh canonical 14-column schema ---


def test_c5_2_fresh_ledger_creates_canonical_14_column_schema(migration: DisposableMigrationHarness) -> None:
    db_file = migration.db_path
    ledger = BenchmarkLedger(db_file)

    cols = _cleanup_columns(db_file)
    assert [c[0] for c in cols] == _CANONICAL_COLUMN_ORDER
    assert cols[-1] == ("proof_payload", "TEXT", 1, None)
    assert all(c[2] == 1 for c in cols)

    with ledger._transaction(immediate=False) as cursor:
        assert verify_sqlite_schema_compatibility(cursor) is True
        assert classify_cleanup_proofs_schema(cursor) == CLEANUP_SCHEMA_CANONICAL_C5_2
        cursor.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' ORDER BY name;")
        assert {r[0] for r in cursor.fetchall()} == {
            "trg_cleanup_proofs_no_delete", "trg_cleanup_proofs_no_update",
            "trg_consumed_cleanups_no_delete", "trg_consumed_cleanups_no_update",
        }

    # Idempotent re-initialization and explicit migration are no-ops on a canonical database
    before = _db_snapshot(db_file)
    BenchmarkLedger(db_file).initialize_schema()
    assert migration.migrate_empty_cleanup_proofs_table() == MIGRATION_ALREADY_CANONICAL
    assert _db_snapshot(db_file) == before


def test_c5_2_migration_on_fresh_database_creates_canonical_schema(migration: DisposableMigrationHarness) -> None:
    db_file = migration.db_path
    ledger = migration.ledger
    assert _cleanup_columns(db_file) == []

    assert migration.migrate_empty_cleanup_proofs_table() == MIGRATION_CREATED_CANONICAL_SCHEMA
    assert [c[0] for c in _cleanup_columns(db_file)] == _CANONICAL_COLUMN_ORDER
    assert migration.migrate_empty_cleanup_proofs_table() == MIGRATION_ALREADY_CANONICAL

    with ledger._transaction(immediate=False) as cursor:
        verify_canonical_cleanup_schema(cursor)
        cursor.execute("PRAGMA foreign_key_check;")
        assert cursor.fetchall() == []


# --- 2. Empty C1 migration success ---


def test_c5_2_empty_c1_table_migrates_in_place_and_accepts_proofs(migration: DisposableMigrationHarness) -> None:
    db_file = migration.db_path
    _create_raw_ledger_db(db_file)
    assert [c[0] for c in _cleanup_columns(db_file)] == _CANONICAL_COLUMN_ORDER[:-1]

    # Opening a legacy C1 database leaves cleanup_proofs untouched (no implicit migration)
    ledger, case_ids = _registered_ledger(db_file, "manifest-c52-mig")
    with ledger._transaction(immediate=False) as cursor:
        assert classify_cleanup_proofs_schema(cursor) == CLEANUP_SCHEMA_LEGACY_C1
        cursor.execute("SELECT rootpage FROM sqlite_master WHERE name = 'cleanup_proofs';")
        rootpage_before = cursor.fetchone()[0]
    _claim_and_admit_case(ledger, "manifest-c52-mig", case_ids[0])

    # Direct C5.1 persistence into the unmigrated C1 table is rejected fail-closed
    proof, key_store = _make_v1_proof("manifest-c52-mig", case_ids[0])
    with pytest.raises(IncompatibleSchemaError, match="LEGACY_C1"):
        with ledger._transaction(immediate=True) as cursor:
            _synthetic_recover_case_in_transaction(
                cursor, manifest_id="manifest-c52-mig", case_id=case_ids[0], cleanup_proof=proof,
                key_store=key_store, recovery_execution_id="rexec-legacy", error_message="X",
            )
    with pytest.raises(IncompatibleSchemaError):
        ledger.get_trusted_cleanup_proof(proof.payload.proof_id, key_store=key_store)

    assert migration.migrate_empty_cleanup_proofs_table() == MIGRATION_MIGRATED_EMPTY_C1_TABLE

    cols = _cleanup_columns(db_file)
    assert [c[0] for c in cols] == _CANONICAL_COLUMN_ORDER
    assert cols[-1] == ("proof_payload", "TEXT", 1, None)
    with ledger._transaction(immediate=False) as cursor:
        assert classify_cleanup_proofs_schema(cursor) == CLEANUP_SCHEMA_CANONICAL_C5_2
        # ALTER TABLE ADD COLUMN, not table recreation: same b-tree root page
        cursor.execute("SELECT rootpage FROM sqlite_master WHERE name = 'cleanup_proofs';")
        assert cursor.fetchone()[0] == rootpage_before
        cursor.execute("SELECT sql FROM sqlite_master WHERE name = 'cleanup_proofs';")
        sql = cursor.fetchone()[0]
        assert "proof_payload TEXT NOT NULL" in sql and "DEFAULT" not in sql.upper()

    # Pre-existing ledger state is preserved
    assert ledger.get_case_record("manifest-c52-mig", case_ids[0]).status == "RUNNING"
    assert ledger.get_run_record("manifest-c52-mig").status == "RUNNING"

    # The migrated schema persists and re-verifies complete C5.1 proofs
    with ledger._transaction(immediate=True) as cursor:
        recovered = _synthetic_recover_case_in_transaction(
            cursor, manifest_id="manifest-c52-mig", case_id=case_ids[0], cleanup_proof=proof,
            key_store=key_store, recovery_execution_id="rexec-migrated", error_message="X",
        )
    assert recovered.status == "CRASH_ABORTED"
    persisted = ledger.get_trusted_cleanup_proof(proof.payload.proof_id, key_store=key_store)
    assert persisted is not None and persisted.to_json() == proof.to_json()

    # Immutability triggers survived the migration
    with pytest.raises(sqlite3.IntegrityError, match="permanently immutable"):
        with ledger._transaction(immediate=True) as cursor:
            cursor.execute("UPDATE cleanup_proofs SET proof_payload = 'x';")

    assert migration.migrate_empty_cleanup_proofs_table() == MIGRATION_ALREADY_CANONICAL


# --- 3. Populated C1 migration rejection without mutation ---


def test_c5_2_populated_c1_table_rejected_without_mutation(migration: DisposableMigrationHarness) -> None:
    db_file = migration.db_path
    _create_raw_ledger_db(db_file)
    ledger, case_ids = _registered_ledger(db_file, "manifest-c52-pop")
    _claim_and_admit_case(ledger, "manifest-c52-pop", case_ids[0])

    legacy = create_mock_cleanup_proof("manifest-c52-pop", case_ids[0])
    _insert_raw_proof_row(ledger, legacy.to_dict())

    before = _db_snapshot(db_file)
    with pytest.raises(IncompatibleSchemaError, match="populated legacy C1"):
        migration.migrate_empty_cleanup_proofs_table()
    assert _db_snapshot(db_file) == before

    # Re-opening the ledger also leaves the populated legacy table untouched
    BenchmarkLedger(db_file)
    assert _db_snapshot(db_file) == before
    assert [c[0] for c in _cleanup_columns(db_file)] == _CANONICAL_COLUMN_ORDER[:-1]
    assert ledger.get_cleanup_proof(legacy.proof_id) is not None
    with pytest.raises(IncompatibleSchemaError):
        ledger.get_trusted_cleanup_proof(legacy.proof_id, key_store=_synthetic_keys()[1])

    # SQLite itself also refuses the NOT NULL column without DEFAULT on a non-empty table
    conn = sqlite3.connect(str(db_file))
    try:
        with pytest.raises(sqlite3.OperationalError, match="NOT NULL"):
            conn.execute(CLEANUP_PROOFS_ADD_PAYLOAD_COLUMN_SQL)
    finally:
        conn.close()
    assert _db_snapshot(db_file) == before


# --- 4. Unknown and malformed schema rejection ---


def _variant(base: str, old: str, new: str) -> str:
    assert old in base, old
    return base.replace(old, new)


_MALFORMED_SCHEMA_VARIANTS: dict[str, dict[str, Any]] = {
    "nullable_payload": dict(
        cleanup_ddl=_variant(CLEANUP_PROOFS_TABLE_DDL, "proof_payload TEXT NOT NULL", "proof_payload TEXT"),
        init_rejects=True,
    ),
    "payload_with_default": dict(
        cleanup_ddl=_variant(CLEANUP_PROOFS_TABLE_DDL, "proof_payload TEXT NOT NULL", "proof_payload TEXT NOT NULL DEFAULT ''"),
        init_rejects=True,
    ),
    "payload_wrong_type": dict(
        cleanup_ddl=_variant(CLEANUP_PROOFS_TABLE_DDL, "proof_payload TEXT NOT NULL", "proof_payload INTEGER NOT NULL"),
        init_rejects=True,
    ),
    "signature_not_unique": dict(
        cleanup_ddl=_variant(CLEANUP_PROOFS_TABLE_DDL, "proof_signature TEXT NOT NULL UNIQUE", "proof_signature TEXT NOT NULL"),
        init_rejects=True,
    ),
    "extra_column": dict(
        cleanup_ddl=_variant(CLEANUP_PROOFS_TABLE_DDL, "proof_payload TEXT NOT NULL,", "proof_payload TEXT NOT NULL,\n    extra_col TEXT,"),
        init_rejects=True,
    ),
    "partial_12_columns": dict(
        cleanup_ddl=_variant(LEGACY_C1_CLEANUP_PROOFS_TABLE_DDL, "    created_at_utc TEXT NOT NULL,\n", ""),
        init_rejects=True,
    ),
    "cascade_foreign_key": dict(
        cleanup_ddl=_variant(CLEANUP_PROOFS_TABLE_DDL, "ON DELETE RESTRICT", "ON DELETE CASCADE"),
        init_rejects=True,
    ),
    "missing_authority_check": dict(
        cleanup_ddl=_variant(
            CLEANUP_PROOFS_TABLE_DDL,
            " CHECK(authority_type IN ('ISOLATED_SERVICE_UID', 'NAMESPACED_DAEMON', 'HUMAN_AUDITED_MANUAL'))",
            "",
        ),
        init_rejects=True,
    ),
    "legacy_missing_immutability_trigger": dict(
        triggers=(TRG_CLEANUP_PROOFS_NO_UPDATE, TRG_CONSUMED_CLEANUPS_NO_UPDATE, TRG_CONSUMED_CLEANUPS_NO_DELETE),
        init_rejects=False,
    ),
    "consumed_cleanups_without_cleanup_proofs": dict(
        cleanup_ddl=None,
        triggers=(TRG_CONSUMED_CLEANUPS_NO_UPDATE, TRG_CONSUMED_CLEANUPS_NO_DELETE),
        init_rejects=False,
    ),
    "consumed_cleanups_missing_case_uniqueness": dict(
        cleanup_ddl=CLEANUP_PROOFS_TABLE_DDL,
        consumed_index=False,
        init_rejects=False,
    ),
}


@pytest.mark.parametrize("variant", sorted(_MALFORMED_SCHEMA_VARIANTS))
def test_c5_2_unknown_or_malformed_schema_rejected_without_mutation(
    migration: DisposableMigrationHarness, variant: str,
) -> None:
    spec = dict(_MALFORMED_SCHEMA_VARIANTS[variant])
    init_rejects = spec.pop("init_rejects")
    db_file = migration.db_path
    _create_raw_ledger_db(db_file, **spec)
    before = _db_snapshot(db_file)

    with pytest.raises(IncompatibleSchemaError):
        migration.migrate_empty_cleanup_proofs_table()
    assert _db_snapshot(db_file) == before

    if init_rejects:
        with pytest.raises(IncompatibleSchemaError):
            BenchmarkLedger(db_file)
        assert _db_snapshot(db_file) == before


# --- 5. Foreign-key validation and rollback ---


def test_c5_2_migration_foreign_key_check_failure_rolls_back(migration: DisposableMigrationHarness) -> None:
    db_file = migration.db_path
    _create_raw_ledger_db(db_file)
    conn = sqlite3.connect(str(db_file))
    try:
        conn.execute("PRAGMA foreign_keys = OFF;")
        conn.execute(
            "INSERT INTO consumed_authorizations VALUES ('sig-dangling', 'exec-dangling', 'no-run', 'no-case', '2026-10-19T00:00:00+00:00');"
        )
        conn.commit()
    finally:
        conn.close()
    before = _db_snapshot(db_file)

    with pytest.raises(LedgerIntegrityError, match="foreign_key_check"):
        migration.migrate_empty_cleanup_proofs_table()

    # The ALTER TABLE was rolled back together with the failed check
    assert _db_snapshot(db_file) == before
    assert [c[0] for c in _cleanup_columns(db_file)] == _CANONICAL_COLUMN_ORDER[:-1]


def test_c5_2_migration_requires_foreign_keys_on(
    migration: DisposableMigrationHarness, monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_file = migration.db_path
    _create_raw_ledger_db(db_file)
    before = _db_snapshot(db_file)
    ledger = migration.ledger

    original_open = ledger._open_connection

    def open_with_foreign_keys_disabled() -> sqlite3.Connection:
        conn = original_open()
        conn.execute("PRAGMA foreign_keys = OFF;")
        return conn

    monkeypatch.setattr(ledger, "_open_connection", open_with_foreign_keys_disabled)
    with pytest.raises(LedgerIntegrityError, match="foreign_keys must be ON"):
        migration.migrate_empty_cleanup_proofs_table()
    assert _db_snapshot(db_file) == before


def test_c5_2_migration_post_alter_validation_failure_rolls_back(
    migration: DisposableMigrationHarness, monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_file = migration.db_path
    _create_raw_ledger_db(db_file)
    before = _db_snapshot(db_file)

    def failing_validation(cursor: sqlite3.Cursor) -> None:
        cursor.execute("PRAGMA table_info(cleanup_proofs);")
        assert len(cursor.fetchall()) == 14  # the ALTER TABLE already ran inside the transaction
        raise IncompatibleSchemaError("injected post-migration validation failure")

    monkeypatch.setattr(benchmark_ledger_module, "verify_canonical_cleanup_schema", failing_validation)
    with pytest.raises(IncompatibleSchemaError, match="injected"):
        migration.migrate_empty_cleanup_proofs_table()
    assert _db_snapshot(db_file) == before


def test_c5_2_proof_tables_enforce_foreign_keys(tmp_path: Path) -> None:
    ledger, case_ids = _registered_ledger(tmp_path / "fk.sqlite3", "manifest-c52-fk")

    # A proof row for a non-existent case violates the case_records foreign key
    orphan_proof, _ = _make_v1_proof("manifest-c52-fk", "no-such-case")
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        _insert_raw_proof_row(ledger, cleanup_proof_relational_row(orphan_proof))

    # A consumption row for an unrecorded proof violates the cleanup_proofs foreign key
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        with ledger._transaction(immediate=True) as cursor:
            cursor.execute(
                "INSERT INTO consumed_cleanups VALUES ('ghost-proof', 'manifest-c52-fk', ?, '2026-10-19T00:00:00+00:00', 'rexec-ghost');",
                (case_ids[0],),
            )

    # ON DELETE RESTRICT protects the case referenced by a persisted proof
    _claim_and_admit_case(ledger, "manifest-c52-fk", case_ids[0])
    proof, _ = _make_v1_proof("manifest-c52-fk", case_ids[0])
    _insert_raw_proof_row(ledger, cleanup_proof_relational_row(proof))
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        with ledger._transaction(immediate=True) as cursor:
            cursor.execute("DELETE FROM consumed_authorizations WHERE case_id = ?;", (case_ids[0],))
            cursor.execute("DELETE FROM case_records WHERE case_id = ?;", (case_ids[0],))
    assert ledger.get_case_record("manifest-c52-fk", case_ids[0]) is not None


# --- 6. Signed payload and relational row consistency ---


def test_c5_2_persisted_row_matches_signed_payload_bidirectionally() -> None:
    with DisposableMockRecoveryHarness() as harness:
        case_ids = _harness_case(harness, "manifest-c52-row")
        _claim_and_admit_case(harness.ledger, "manifest-c52-row", case_ids[0])
        proof, key_store = _make_v1_proof("manifest-c52-row", case_ids[0])
        harness.recover_orphaned_case("manifest-c52-row", case_ids[0], cleanup_proof=proof, key_store=key_store)

        with harness.ledger._transaction(immediate=False) as cursor:
            cursor.execute("SELECT * FROM cleanup_proofs WHERE proof_id = ?;", (proof.payload.proof_id,))
            row = cursor.fetchone()
        stored = dict(zip(row.keys(), tuple(row)))

        # Relational columns -> signed payload, and signed payload -> relational columns
        assert stored == proof.to_relational_row()
        assert stored["proof_payload"] == proof.to_json()
        signed = json.loads(stored["proof_payload"])
        assert signed["worker_identity"]["primary_pid"] == stored["primary_pid"]
        assert signed["cgroup_identity"]["cgroup_object_id"] == stored["cgroup_object_id"]
        assert signed["authority"]["authority_type"] == stored["authority_type"]
        assert signed["proof_signature"] == stored["proof_signature"]
        assert signed["trust_classification"] == SYNTHETIC_MOCK_PROOF_CLASSIFICATION

        rebuilt = trusted_cleanup_proof_from_row(row, key_store=key_store)
        assert rebuilt == TrustedCleanupProofV1.from_json(proof.to_json())


def test_c5_2_malformed_or_mismatched_rows_are_rejected(tmp_path: Path) -> None:
    keys = _synthetic_keys()
    proof, key_store = _make_v1_proof("m-row", "c-row", keys=keys)
    good = proof.to_relational_row()
    assert trusted_cleanup_proof_from_row(good, key_store=key_store).to_json() == proof.to_json()

    def with_changes(**changes: Any) -> dict[str, Any]:
        return {**good, **changes}

    payload_dict = json.loads(good["proof_payload"])
    other_sig = ("0" if good["proof_signature"][0] != "0" else "1") + good["proof_signature"][1:]
    altered_sig_payload = json.dumps({**payload_dict, "proof_signature": other_sig}, sort_keys=True, separators=(",", ":"))
    altered_pid_payload = json.dumps(
        {**payload_dict, "worker_identity": {**payload_dict["worker_identity"], "primary_pid": 7}},
        sort_keys=True, separators=(",", ":"),
    )

    cases: list[tuple[dict[str, Any], type[Exception], SyntheticKeyStore]] = [
        (with_changes(primary_pid=good["primary_pid"] + 1), ProofBindingMismatchError, key_store),
        (with_changes(cgroup_object_id=good["cgroup_object_id"] + 1), ProofBindingMismatchError, key_store),
        (with_changes(cgroup_path="/sys/fs/cgroup/elsewhere"), ProofBindingMismatchError, key_store),
        (with_changes(boot_id="other-boot"), ProofBindingMismatchError, key_store),
        (with_changes(case_id="other-case"), ProofBindingMismatchError, key_store),
        (with_changes(proof_signature=other_sig), ProofBindingMismatchError, key_store),
        (with_changes(verified_at_utc="2026-01-01T00:00:00+00:00"), ProofBindingMismatchError, key_store),
        (with_changes(primary_pid=str(good["primary_pid"])), ProofBindingMismatchError, key_store),
        (with_changes(proof_payload=json.dumps(payload_dict, indent=2, sort_keys=True)), ProofBindingMismatchError, key_store),
        (with_changes(proof_payload=json.dumps({**payload_dict, "injected": 1}, sort_keys=True, separators=(",", ":"))), ProofBindingMismatchError, key_store),
        (with_changes(proof_payload="{not json"), ProofSchemaError, key_store),
        (with_changes(proof_payload=json.dumps({k: v for k, v in payload_dict.items() if k != "worker_identity"})), ProofSchemaError, key_store),
        (with_changes(proof_payload=json.dumps([payload_dict])), ProofSchemaError, key_store),
        (with_changes(proof_payload=b"bytes"), ProofSchemaError, key_store),
        (with_changes(proof_payload=""), IncompatibleSchemaError, key_store),
        ({k: v for k, v in good.items() if k != "proof_payload"}, IncompatibleSchemaError, key_store),
        ({**good, "extra": 1}, IncompatibleSchemaError, key_store),
        # Row and payload altered consistently: only signature re-verification can detect it
        (with_changes(proof_signature=other_sig, proof_payload=altered_sig_payload), ProofSignatureError, key_store),
        (with_changes(primary_pid=7, proof_payload=altered_pid_payload), ProofSignatureError, key_store),
        (good, ProofKeyError, SyntheticKeyStore()),
    ]
    for row, expected, store in cases:
        with pytest.raises(expected):
            trusted_cleanup_proof_from_row(row, key_store=store)

    # Same enforcement on the durable read path for a tampered row persisted in SQLite
    ledger, case_ids = _registered_ledger(tmp_path / "tampered_row.sqlite3", "manifest-c52-tamper")
    _claim_and_admit_case(ledger, "manifest-c52-tamper", case_ids[0])
    persisted_proof, store = _make_v1_proof("manifest-c52-tamper", case_ids[0])
    tampered_row = {**cleanup_proof_relational_row(persisted_proof), "primary_pid": 1}
    _insert_raw_proof_row(ledger, tampered_row)
    with pytest.raises(ProofBindingMismatchError, match="primary_pid"):
        ledger.get_trusted_cleanup_proof(persisted_proof.payload.proof_id, key_store=store)


def test_c5_2_relational_row_helper_rejects_non_c5_1_proofs() -> None:
    with pytest.raises(IncompatibleSchemaError, match="TrustedCleanupProofV1"):
        cleanup_proof_relational_row(create_mock_cleanup_proof("m", "c"))  # type: ignore[arg-type]
    proof, _ = _make_v1_proof("m", "c")
    row = cleanup_proof_relational_row(proof)
    assert list(row) == _CANONICAL_COLUMN_ORDER


# --- 7. Full C5.1 validation enforcement ---


def test_c5_2_harness_enforces_complete_c5_1_validation() -> None:
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger
        case_ids = _harness_case(harness, "manifest-c52-val")
        cid = case_ids[0]
        _claim_and_admit_case(ledger, "manifest-c52-val", cid)
        key_pair, key_store = keys = _synthetic_keys()
        proof, _ = _make_v1_proof("manifest-c52-val", cid, keys=keys)
        obs = proof.payload.cleanup_observations
        now = datetime.now(timezone.utc)

        future_ts = (now + timedelta(hours=1)).isoformat()
        unadmitted = _resign(proof, key_pair, admitted_at_utc=None)
        production_payload = dataclasses.replace(proof.payload, proof_nonce=os.urandom(32).hex())
        object.__setattr__(production_payload, "trust_classification", "PRODUCTION_TRUSTED_PROOF")
        production_classified = sign_proof_payload(production_payload, key_pair)

        restricted_pair = SyntheticKeyPair.generate("key-human-only", allowed_authority_types=frozenset({"HUMAN_AUDITED_MANUAL"}))
        restricted_store = SyntheticKeyStore()
        restricted_store.register_key(restricted_pair.to_public_key())
        restricted_payload = dataclasses.replace(
            proof.payload,
            authority=dataclasses.replace(proof.payload.authority, public_key_id="key-human-only"),
        )
        unauthorized_authority = TrustedCleanupProofV1(
            payload=restricted_payload,
            proof_signature=restricted_pair.sign(restricted_payload.to_canonical_bytes()),
        )

        expired_pair = SyntheticKeyPair.generate(
            "key-expired",
            not_before_utc=(now - timedelta(days=2)).isoformat(),
            not_after_utc=(now - timedelta(days=1)).isoformat(),
        )
        expired_store = SyntheticKeyStore()
        expired_store.register_key(expired_pair.to_public_key())
        expired_proof, _ = _make_v1_proof("manifest-c52-val", cid, keys=(expired_pair, expired_store))

        revoked_pair, revoked_store = _synthetic_keys("key-revoked")
        revoked_proof, _ = _make_v1_proof("manifest-c52-val", cid, keys=(revoked_pair, revoked_store))
        revoked_store.revoke_key("key-revoked")

        attempts: list[tuple[TrustedCleanupProofV1, SyntheticKeyStore, type[Exception]]] = [
            (_tamper(proof, worker_identity=dataclasses.replace(proof.payload.worker_identity, primary_pid=1)), key_store, ProofSignatureError),
            (_tamper(proof, proof_nonce=os.urandom(32).hex()), key_store, ProofSignatureError),
            (TrustedCleanupProofV1(payload=proof.payload, proof_signature="ab" * 64), key_store, ProofSignatureError),
            (proof, SyntheticKeyStore(), ProofKeyError),
            (revoked_proof, revoked_store, ProofRevokedKeyError),
            (expired_proof, expired_store, ProofExpiredKeyError),
            (unauthorized_authority, restricted_store, ProofKeyError),
            (production_classified, key_store, ProofTrustClassificationError),
            (unadmitted, key_store, ProofUnadmittedCrashError),
            (_resign(proof, key_pair, verified_at_utc=future_ts, created_at_utc=future_ts), key_store, ProofValidationError),
            (_resign(proof, key_pair, cleanup_observations=dataclasses.replace(obs, cgroup_procs_count=1)), key_store, ProofObservationError),
            (_resign(proof, key_pair, cleanup_observations=dataclasses.replace(obs, cgroup_events_populated=1)), key_store, ProofObservationError),
            (_resign(proof, key_pair, cleanup_observations=dataclasses.replace(obs, directory_removed=False)), key_store, ProofObservationError),
            (_resign(proof, key_pair, cleanup_observations=dataclasses.replace(obs, post_removal_enoent=False)), key_store, ProofObservationError),
            (_resign(proof, key_pair, worker_identity=WorkerIdentity(48120, 1829401, reaped=False, exit_code=None)), key_store, ProofObservationError),
        ]
        for bad_proof, store, expected in attempts:
            with pytest.raises(expected):
                harness.recover_orphaned_case("manifest-c52-val", cid, cleanup_proof=bad_proof, key_store=store)
            assert ledger.get_case_record("manifest-c52-val", cid).status == "RUNNING"
            assert _cleanup_row_counts(ledger) == (0, 0)

        # Rejected attempts consumed nothing durable: the genuine proof still recovers the case
        recovered = harness.recover_orphaned_case("manifest-c52-val", cid, cleanup_proof=proof, key_store=key_store)
        assert recovered.status == "CRASH_ABORTED"


def test_c5_2_harness_rejects_legacy_c1_proofs_and_private_key_material() -> None:
    with DisposableMockRecoveryHarness() as harness:
        case_ids = _harness_case(harness, "manifest-c52-c1")
        _claim_and_admit_case(harness.ledger, "manifest-c52-c1", case_ids[0])
        legacy = create_mock_cleanup_proof("manifest-c52-c1", case_ids[0])
        proof, key_store = _make_v1_proof("manifest-c52-c1", case_ids[0])

        with pytest.raises(CrashRecoveryPreconditionError, match="expected C5.1 TrustedCleanupProofV1"):
            harness.recover_orphaned_case("manifest-c52-c1", case_ids[0], cleanup_proof=legacy, key_store=key_store)  # type: ignore[arg-type]
        with pytest.raises(CrashRecoveryPreconditionError, match="SyntheticKeyStore"):
            harness.recover_orphaned_case("manifest-c52-c1", case_ids[0], cleanup_proof=proof, key_store=None)  # type: ignore[arg-type]
        with pytest.raises(CrashRecoveryPreconditionError, match="expected TrustedCleanupProofV1"):
            harness.recover_all_orphaned_cases("manifest-c52-c1", cleanup_proofs=[legacy], key_store=key_store)  # type: ignore[list-item]
        assert harness.ledger.get_case_record("manifest-c52-c1", case_ids[0]).status == "RUNNING"
        assert _cleanup_row_counts(harness.ledger) == (0, 0)


# --- 8. Execution ID and cgroup nonce mismatch rejection ---


def test_c5_2_execution_id_and_cgroup_nonce_bound_to_durable_records() -> None:
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger
        case_ids = _harness_case(harness, "manifest-c52-bind")
        c0, c1 = case_ids[0], case_ids[1]
        _claim_and_admit_case(ledger, "manifest-c52-bind", c0, cgroup_ino=7001, cgroup_nonce="nonce-bind-0")
        _claim_and_admit_case(ledger, "manifest-c52-bind", c1, cgroup_ino=7002, cgroup_nonce="nonce-bind-1")
        keys = _synthetic_keys()
        key_store = keys[1]

        # execution_id of another (genuine) authorization is rejected
        wrong_exec, _ = _make_v1_proof("manifest-c52-bind", c0, keys=keys, cgroup_object_id=7001,
                                       cgroup_nonce="nonce-bind-0", execution_id=f"exec-auth-manifest-c52-bind-{c1}")
        with pytest.raises(ProofBindingMismatchError, match="execution_id"):
            harness.recover_orphaned_case("manifest-c52-bind", c0, cleanup_proof=wrong_exec, key_store=key_store)

        # Fabricated execution_id is rejected
        fabricated_exec, _ = _make_v1_proof("manifest-c52-bind", c0, keys=keys, cgroup_object_id=7001,
                                            cgroup_nonce="nonce-bind-0", execution_id="exec-fabricated")
        with pytest.raises(ProofBindingMismatchError, match="execution_id"):
            harness.recover_orphaned_case("manifest-c52-bind", c0, cleanup_proof=fabricated_exec, key_store=key_store)

        # cgroup_nonce of another case is rejected
        wrong_nonce, _ = _make_v1_proof("manifest-c52-bind", c0, keys=keys, cgroup_object_id=7001, cgroup_nonce="nonce-bind-1")
        with pytest.raises(CgroupIdentityMismatchError, match="cgroup_nonce="):
            harness.recover_orphaned_case("manifest-c52-bind", c0, cleanup_proof=wrong_nonce, key_store=key_store)

        # A valid proof for case c1 cannot recover case c0
        proof_for_c1, _ = _make_v1_proof("manifest-c52-bind", c1, keys=keys, cgroup_object_id=7002, cgroup_nonce="nonce-bind-1")
        with pytest.raises(ConflictingLedgerError, match="manifest/case mismatch"):
            harness.recover_orphaned_case("manifest-c52-bind", c0, cleanup_proof=proof_for_c1, key_store=key_store)

        assert ledger.get_case_record("manifest-c52-bind", c0).status == "RUNNING"
        assert _cleanup_row_counts(ledger) == (0, 0)

        correct, _ = _make_v1_proof("manifest-c52-bind", c0, keys=keys, cgroup_object_id=7001, cgroup_nonce="nonce-bind-0")
        assert harness.recover_orphaned_case(
            "manifest-c52-bind", c0, cleanup_proof=correct, key_store=key_store
        ).status == "CRASH_ABORTED"


# --- 9. Atomic proof persistence and consumption ---


def test_c5_2_proof_consumption_and_transition_share_one_immediate_transaction(monkeypatch: pytest.MonkeyPatch) -> None:
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger
        case_ids = _harness_case(harness, "manifest-c52-atomic")
        _claim_and_admit_case(ledger, "manifest-c52-atomic", case_ids[0])
        proof, key_store = _make_v1_proof("manifest-c52-atomic", case_ids[0])

        statements: list[str] = []
        original_open = ledger._open_connection

        def traced_open() -> sqlite3.Connection:
            conn = original_open()
            conn.set_trace_callback(statements.append)
            return conn

        monkeypatch.setattr(ledger, "_open_connection", traced_open)
        harness.recover_orphaned_case("manifest-c52-atomic", case_ids[0], cleanup_proof=proof, key_store=key_store)
        monkeypatch.undo()

        tx = [s.strip() for s in statements]
        assert tx[0] == "BEGIN IMMEDIATE;" and tx[-1] == "COMMIT;"
        assert sum(s.startswith(("BEGIN", "COMMIT", "ROLLBACK")) for s in tx) == 2
        writes = [s.split("(")[0].split(" SET ")[0].strip() for s in tx if s.startswith(("INSERT", "UPDATE"))]
        assert writes == [
            "INSERT INTO cleanup_proofs",
            "INSERT INTO consumed_cleanups",
            "UPDATE case_records",
            "UPDATE benchmark_runs",
        ]


def test_c5_2_failure_after_proof_insert_rolls_back_everything() -> None:
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger
        case_ids = _harness_case(harness, "manifest-c52-rollback")
        c0, c1 = case_ids[0], case_ids[1]
        _claim_and_admit_case(ledger, "manifest-c52-rollback", c0, cgroup_ino=8001, cgroup_nonce="nonce-rb-0")
        _claim_and_admit_case(ledger, "manifest-c52-rollback", c1, cgroup_ino=8002, cgroup_nonce="nonce-rb-1")
        keys = _synthetic_keys()
        p0, key_store = _make_v1_proof("manifest-c52-rollback", c0, keys=keys, cgroup_object_id=8001, cgroup_nonce="nonce-rb-0")
        p1, _ = _make_v1_proof("manifest-c52-rollback", c1, keys=keys, cgroup_object_id=8002, cgroup_nonce="nonce-rb-1")

        harness.recover_orphaned_case("manifest-c52-rollback", c0, cleanup_proof=p0, key_store=key_store,
                                      recovery_execution_id="rexec-shared")

        # consumed_cleanups.recovery_execution_id UNIQUE fails after the cleanup_proofs INSERT succeeded
        with pytest.raises(ConflictingLedgerError, match="Failed to record cleanup proof consumption"):
            harness.recover_orphaned_case("manifest-c52-rollback", c1, cleanup_proof=p1, key_store=key_store,
                                          recovery_execution_id="rexec-shared")

        assert ledger.get_cleanup_proof(p1.payload.proof_id) is None
        assert ledger.get_consumed_cleanup(p1.payload.proof_id) is None
        rec1 = ledger.get_case_record("manifest-c52-rollback", c1)
        assert rec1.status == "RUNNING" and rec1.completed_at_utc is None
        assert _cleanup_row_counts(ledger) == (1, 1)


# --- 10. Replay and concurrent consumption rejection ---


def test_c5_2_durable_replay_rejection_by_nonce_and_identity() -> None:
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger
        case_ids = _harness_case(harness, "manifest-c52-replay")
        c0, c1, c2 = case_ids
        for i, cid in enumerate(case_ids):
            _claim_and_admit_case(ledger, "manifest-c52-replay", cid, cgroup_ino=9000 + i, cgroup_nonce=f"nonce-rp-{i}")
        keys = _synthetic_keys()
        key_store = keys[1]

        def bound(i: int, **kw: Any) -> TrustedCleanupProofV1:
            return _make_v1_proof("manifest-c52-replay", case_ids[i], keys=keys,
                                  cgroup_object_id=9000 + i, cgroup_nonce=f"nonce-rp-{i}", **kw)[0]

        p0 = bound(0)
        harness.recover_orphaned_case("manifest-c52-replay", c0, cleanup_proof=p0, key_store=key_store)

        # Fresh, validly signed proof for another case that reuses the consumed 256-bit proof nonce
        with pytest.raises(ConflictingLedgerError, match="nonce has already been consumed"):
            harness.recover_orphaned_case("manifest-c52-replay", c1, cleanup_proof=bound(1, proof_nonce=p0.payload.proof_nonce),
                                          key_store=key_store)
        # Reused proof_id
        with pytest.raises(ConflictingLedgerError, match="has already been consumed"):
            harness.recover_orphaned_case("manifest-c52-replay", c1, cleanup_proof=bound(1, proof_id=p0.payload.proof_id),
                                          key_store=key_store)

        # Durability: a new ledger connection on the same disposable file still rejects the replay
        reopened = BenchmarkLedger(harness.db_path)
        with pytest.raises(ConflictingLedgerError, match="nonce has already been consumed"):
            with reopened._transaction(immediate=True) as cursor:
                _synthetic_recover_case_in_transaction(
                    cursor, manifest_id="manifest-c52-replay", case_id=c2,
                    cleanup_proof=bound(2, proof_nonce=p0.payload.proof_nonce.upper()), key_store=key_store,
                    recovery_execution_id="rexec-reopen", error_message="X",
                )
        assert ledger.get_case_record("manifest-c52-replay", c1).status == "RUNNING"
        assert ledger.get_case_record("manifest-c52-replay", c2).status == "RUNNING"
        assert _cleanup_row_counts(ledger) == (1, 1)


def _race(n: int, fn: Any) -> tuple[list[Any], list[BaseException]]:
    barrier = threading.Barrier(n)
    results: list[Any] = []
    errors: list[BaseException] = []
    lock = threading.Lock()

    def worker(i: int) -> None:
        barrier.wait()
        try:
            out = fn(i)
            with lock:
                results.append(out)
        except BaseException as exc:  # noqa: BLE001 - collected for assertion
            with lock:
                errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=120)
    assert not any(t.is_alive() for t in threads)
    return results, errors


def test_c5_2_concurrent_consumption_of_one_proof_has_single_winner() -> None:
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger
        case_ids = _harness_case(harness, "manifest-c52-race")
        _claim_and_admit_case(ledger, "manifest-c52-race", case_ids[0])
        proof, key_store = _make_v1_proof("manifest-c52-race", case_ids[0])

        results, errors = _race(8, lambda i: harness.recover_orphaned_case(
            "manifest-c52-race", case_ids[0], cleanup_proof=proof, key_store=key_store,
            recovery_execution_id=f"rexec-race-{i}",
        ))
        assert len(results) == 1 and results[0].status == "CRASH_ABORTED"
        assert len(errors) == 7 and all(isinstance(e, TerminalStateImmutableError) for e in errors)
        assert _cleanup_row_counts(ledger) == (1, 1)


def test_c5_2_concurrent_cross_case_proof_id_reuse_has_single_winner() -> None:
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger
        case_ids = _harness_case(harness, "manifest-c52-xrace")
        _claim_and_admit_case(ledger, "manifest-c52-xrace", case_ids[0], cgroup_ino=6001, cgroup_nonce="nonce-x-0")
        _claim_and_admit_case(ledger, "manifest-c52-xrace", case_ids[1], cgroup_ino=6002, cgroup_nonce="nonce-x-1")
        keys = _synthetic_keys()
        shared_id = str(uuid.uuid4())
        proofs = [
            _make_v1_proof("manifest-c52-xrace", case_ids[i], keys=keys, proof_id=shared_id,
                           cgroup_object_id=6001 + i, cgroup_nonce=f"nonce-x-{i}")[0]
            for i in range(2)
        ]

        results, errors = _race(2, lambda i: harness.recover_orphaned_case(
            "manifest-c52-xrace", case_ids[i], cleanup_proof=proofs[i], key_store=keys[1],
        ))
        assert len(results) == 1 and len(errors) == 1
        assert isinstance(errors[0], ConflictingLedgerError)
        statuses = sorted(ledger.get_case_record("manifest-c52-xrace", c).status for c in case_ids[:2])
        assert statuses == ["CRASH_ABORTED", "RUNNING"]
        assert _cleanup_row_counts(ledger) == (1, 1)


# --- 11. Terminal immutability (Policy B) ---


def test_c5_2_policy_b_crash_aborted_rejects_valid_invalid_tampered_and_replayed_proofs() -> None:
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger
        case_ids = _harness_case(harness, "manifest-c52-policy-b")
        cid, other = case_ids[0], case_ids[1]
        _claim_and_admit_case(ledger, "manifest-c52-policy-b", cid)
        key_pair, key_store = keys = _synthetic_keys()
        proof, _ = _make_v1_proof("manifest-c52-policy-b", cid, keys=keys)
        harness.recover_orphaned_case("manifest-c52-policy-b", cid, cleanup_proof=proof, key_store=key_store,
                                      recovery_execution_id="rexec-policy-b", error_message="SEALED")
        sealed = ledger.get_case_record("manifest-c52-policy-b", cid)
        snapshot = _db_snapshot(harness.db_path)

        retries: list[tuple[TrustedCleanupProofV1, str | None, SyntheticKeyStore]] = [
            (proof, None, key_store),                                            # exact replay
            (proof, "rexec-policy-b", key_store),                                # matching recovery_execution_id
            (_make_v1_proof("manifest-c52-policy-b", cid, keys=keys)[0], None, key_store),  # fresh valid proof
            (_make_v1_proof("manifest-c52-policy-b", cid, keys=keys, proof_id=proof.payload.proof_id)[0], None, key_store),
            (_tamper(proof, execution_id="exec-forged"), None, key_store),       # tampered signature
            (_resign(proof, key_pair, cleanup_observations=dataclasses.replace(
                proof.payload.cleanup_observations, cgroup_procs_count=3)), None, key_store),  # invalid evidence
            (_make_v1_proof("manifest-c52-policy-b", other, keys=keys)[0], None, key_store),  # bound elsewhere
            (proof, None, SyntheticKeyStore()),                                  # unverifiable key
        ]
        for retry, rexec, store in retries:
            with pytest.raises(TerminalStateImmutableError, match="already in terminal state 'CRASH_ABORTED'"):
                harness.recover_orphaned_case("manifest-c52-policy-b", cid, cleanup_proof=retry, key_store=store,
                                              recovery_execution_id=rexec, error_message="OVERWRITE")

        assert ledger.get_case_record("manifest-c52-policy-b", cid) == sealed
        assert _db_snapshot(harness.db_path) == snapshot


@pytest.mark.parametrize("terminal_status", ["COMPLETED", "FAILED", "TIMEOUT", "MEMORY_LIMIT_EXCEEDED"])
def test_c5_2_policy_b_other_terminal_states_reject_valid_proofs(terminal_status: str) -> None:
    payloads = {
        "COMPLETED": CaseResultPayload(status="COMPLETED", is_feasible=1),
        "FAILED": CaseResultPayload(status="FAILED", error_message="solver failure"),
        "TIMEOUT": CaseResultPayload(status="TIMEOUT", termination_reason="SIGKILL_WATCHDOG"),
        "MEMORY_LIMIT_EXCEEDED": CaseResultPayload(status="MEMORY_LIMIT_EXCEEDED", resource_violation="MEMORY_LIMIT_CGROUP_OOM_KILL"),
    }
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger
        case_ids = _harness_case(harness, "manifest-c52-terminal")
        _claim_and_admit_case(ledger, "manifest-c52-terminal", case_ids[0])
        ledger.commit_case_result("manifest-c52-terminal", case_ids[0], payloads[terminal_status])
        proof, key_store = _make_v1_proof("manifest-c52-terminal", case_ids[0])

        with pytest.raises(TerminalStateImmutableError, match=f"already in terminal state '{terminal_status}'"):
            harness.recover_orphaned_case("manifest-c52-terminal", case_ids[0], cleanup_proof=proof, key_store=key_store)
        assert ledger.get_case_record("manifest-c52-terminal", case_ids[0]).status == terminal_status
        assert _cleanup_row_counts(ledger) == (0, 0)


# --- 12. Production recovery remains unconditionally blocked ---


def test_c5_2_production_recovery_blocks_valid_signed_synthetic_proofs(tmp_path: Path) -> None:
    ledger, case_ids = _registered_ledger(tmp_path / "prod_blocked.sqlite3", "manifest-c52-prod")
    _claim_and_admit_case(ledger, "manifest-c52-prod", case_ids[0])
    proof, key_store = _make_v1_proof("manifest-c52-prod", case_ids[0])

    # The proof is fully valid under C5.1 (validated on a throwaway tracker) ...
    assert validate_trusted_cleanup_proof(
        proof, key_store=key_store, nonce_tracker=InMemoryNonceTracker(),
        expected_manifest_id="manifest-c52-prod", expected_case_id=case_ids[0],
    ) is True
    before = _db_snapshot(ledger.db_path)

    # ... yet production recovery is unconditionally blocked, single and batch
    with pytest.raises(BlockedUnverifiedCleanupError, match="Fail-closed cleanup interlock"):
        ledger.recover_orphaned_case("manifest-c52-prod", case_ids[0], cleanup_proof=proof)  # type: ignore[arg-type]
    with pytest.raises(BlockedUnverifiedCleanupError, match="Fail-closed batch cleanup interlock"):
        ledger.recover_all_orphaned_cases("manifest-c52-prod", cleanup_proofs=[proof])  # type: ignore[list-item]
    with pytest.raises(BlockedUnverifiedCleanupError, match="Fail-closed batch cleanup interlock"):
        ledger.recover_all_orphaned_cases("manifest-c52-prod", cleanup_proofs={case_ids[0]: proof})  # type: ignore[dict-item]

    assert ledger.get_case_record("manifest-c52-prod", case_ids[0]).status == "RUNNING"
    assert ledger.get_run_record("manifest-c52-prod").status == "RUNNING"
    assert _db_snapshot(ledger.db_path) == before


def test_c5_2_synthetic_harness_success_grants_no_production_authorization() -> None:
    with DisposableMockRecoveryHarness() as harness:
        ledger = harness.ledger
        case_ids = _harness_case(harness, "manifest-c52-noauth")
        c0, c1 = case_ids[0], case_ids[1]
        _claim_and_admit_case(ledger, "manifest-c52-noauth", c0, cgroup_ino=5001, cgroup_nonce="nonce-na-0")
        _claim_and_admit_case(ledger, "manifest-c52-noauth", c1, cgroup_ino=5002, cgroup_nonce="nonce-na-1")
        keys = _synthetic_keys()
        p0, key_store = _make_v1_proof("manifest-c52-noauth", c0, keys=keys, cgroup_object_id=5001, cgroup_nonce="nonce-na-0")
        p1, _ = _make_v1_proof("manifest-c52-noauth", c1, keys=keys, cgroup_object_id=5002, cgroup_nonce="nonce-na-1")

        harness.recover_orphaned_case("manifest-c52-noauth", c0, cleanup_proof=p0, key_store=key_store)

        with pytest.raises(BlockedUnverifiedCleanupError):
            ledger.recover_orphaned_case("manifest-c52-noauth", c1, cleanup_proof=p1)  # type: ignore[arg-type]
        with pytest.raises(BlockedUnverifiedCleanupError):
            ledger.recover_all_orphaned_cases("manifest-c52-noauth", cleanup_proofs=[p1])  # type: ignore[list-item]
        assert ledger.get_case_record("manifest-c52-noauth", c1).status == "RUNNING"
        assert _cleanup_row_counts(ledger) == (1, 1)


def test_c5_2_production_ledger_exposes_no_recovery_bypass_surface() -> None:
    assert list(inspect.signature(BenchmarkLedger.__init__).parameters) == ["self", "db_path", "auto_initialize"]
    assert list(inspect.signature(BenchmarkLedger.recover_orphaned_case).parameters) == [
        "self", "manifest_id", "case_id", "cleanup_proof", "recovery_execution_id", "error_message", "kwargs",
    ]
    assert list(inspect.signature(BenchmarkLedger.recover_all_orphaned_cases).parameters) == [
        "self", "manifest_id", "cleanup_proofs", "error_message", "kwargs",
    ]
    forbidden = ("synthetic", "mock", "bypass", "test_only", "os_boundary", "harness")
    assert [n for n in dir(BenchmarkLedger) if any(f in n.lower() for f in forbidden)] == []
    module_recovery = [
        n for n, obj in vars(benchmark_ledger_module).items()
        if callable(obj) and "recover" in n.lower()
        and not (isinstance(obj, type) and issubclass(obj, BaseException))
    ]
    assert module_recovery == []
    source = inspect.getsource(benchmark_ledger_module)
    assert "INSERT INTO cleanup_proofs" not in source
    assert "INSERT INTO consumed_cleanups" not in source
    assert "_synthetic_recover_case_in_transaction" not in source

    # Unknown keyword bypass attempts are swallowed by **kwargs and still fail closed
    with DisposableMockRecoveryHarness() as harness:
        case_ids = _harness_case(harness, "manifest-c52-kw")
        _claim_and_admit_case(harness.ledger, "manifest-c52-kw", case_ids[0])
        proof, _ = _make_v1_proof("manifest-c52-kw", case_ids[0])
        for flag in ("os_boundary_verified", "enable_mock_proofs", "synthetic_ok", "force"):
            with pytest.raises(BlockedUnverifiedCleanupError):
                harness.ledger.recover_orphaned_case("manifest-c52-kw", case_ids[0], cleanup_proof=proof, **{flag: True})  # type: ignore[arg-type]
        assert harness.ledger.get_case_record("manifest-c52-kw", case_ids[0]).status == "RUNNING"


# ==============================================================================
# TASK-07C.2-C5.2-B REWORK — F2 TEMPORAL BINDING OF SIGNED PROOFS TO DURABLE RECORDS
# ==============================================================================


def _forge_signed(proof: TrustedCleanupProofV1, key_pair: SyntheticKeyPair, **fields: Any) -> TrustedCleanupProofV1:
    """Validly sign a payload whose fields bypass ProofPayload.__post_init__ (impossible orderings)."""
    payload = dataclasses.replace(proof.payload)
    for name, value in fields.items():
        object.__setattr__(payload, name, value)
    return sign_proof_payload(payload, key_pair)


def _spawn_intent_instant(ledger: BenchmarkLedger, manifest_id: str, case_id: str) -> datetime:
    rec = ledger.get_case_record(manifest_id, case_id)
    assert rec is not None and rec.t_spawn_intent_utc is not None
    return parse_canonical_iso_timestamp(rec.t_spawn_intent_utc, "t_spawn_intent_utc")


def _claim_with_admission_at(
    ledger: BenchmarkLedger, manifest_id: str, case_id: str, admitted_at_utc: Any = None,
) -> datetime:
    """Claim a case, then record admission with an exact (possibly hostile) durable timestamp.

    Returns the durable spawn-intent instant. admitted_at_utc may be a callable of that instant.
    """
    ledger.claim_and_consume_case(
        manifest_id, case_id, f"sig-auth-{manifest_id}-{case_id}" + "0" * 30, f"exec-auth-{manifest_id}-{case_id}"
    )
    spawn = _spawn_intent_instant(ledger, manifest_id, case_id)
    value = admitted_at_utc(spawn) if callable(admitted_at_utc) else admitted_at_utc
    rec = ledger.record_cgroup_admission(
        manifest_id, case_id, cgroup_ino=123456, cgroup_boot_id="mock-boot-id-0001",
        cgroup_mount_id=42, cgroup_nonce="mock-nonce-128bit-0001", admitted_at_utc=value,
    )
    assert rec.admitted_at_utc is not None
    _FIXTURE_DURABLE_ADMISSIONS[(manifest_id, case_id)] = rec.admitted_at_utc
    return spawn


def _assert_rejected_without_mutation(
    harness: DisposableMockRecoveryHarness,
    manifest_id: str,
    case_id: str,
    proof: TrustedCleanupProofV1,
    key_store: SyntheticKeyStore,
    expected: type[Exception],
    match: str | None = None,
) -> None:
    before = _db_snapshot(harness.db_path)
    with pytest.raises(expected, match=match):
        harness.recover_orphaned_case(manifest_id, case_id, cleanup_proof=proof, key_store=key_store)
    assert _db_snapshot(harness.db_path) == before
    assert harness.ledger.get_case_record(manifest_id, case_id).status == "RUNNING"
    assert _cleanup_row_counts(harness.ledger) == (0, 0)


def test_c5_2b_f2_proof_timeline_preceding_durable_admission_is_rejected() -> None:
    """Original F2 defect: a self-consistent proof whose whole timeline predates durable admission."""
    with DisposableMockRecoveryHarness() as harness:
        m = "manifest-f2-pre"
        cid = _harness_case(harness, m)[0]
        _claim_and_admit_case(harness.ledger, m, cid)
        durable = parse_canonical_iso_timestamp(_FIXTURE_DURABLE_ADMISSIONS[(m, cid)], "admitted_at_utc")
        keys = _synthetic_keys()
        stale, key_store = _make_v1_proof(
            m, cid, keys=keys,
            admitted_at_utc=(durable - timedelta(seconds=10)).isoformat(),
            verified_at_utc=(durable - timedelta(seconds=5)).isoformat(),
            created_at_utc=(durable - timedelta(seconds=5)).isoformat(),
        )
        _assert_rejected_without_mutation(harness, m, cid, stale, key_store, ProofBindingMismatchError,
                                          "differs from durable admitted_at_utc")

        genuine, _ = _make_v1_proof(m, cid, keys=keys)
        assert harness.recover_orphaned_case(m, cid, cleanup_proof=genuine, key_store=key_store).status == "CRASH_ABORTED"


def test_c5_2b_f2_cleanup_verified_before_admission_is_rejected() -> None:
    with DisposableMockRecoveryHarness() as harness:
        m = "manifest-f2-vba"
        cid = _harness_case(harness, m)[0]
        spawn = _claim_with_admission_at(harness.ledger, m, cid, lambda s: (s + timedelta(seconds=10)).isoformat())
        key_pair, key_store = keys = _synthetic_keys()
        durable_admitted = _FIXTURE_DURABLE_ADMISSIONS[(m, cid)]
        base, _ = _make_v1_proof(m, cid, keys=keys, verified_at_utc=durable_admitted, created_at_utc=durable_admitted)

        # Signed admitted == durable admission, but verified lies between spawn intent and admission
        between = (spawn + timedelta(seconds=5)).isoformat()
        forged = _forge_signed(base, key_pair, verified_at_utc=between, created_at_utc=between)
        _assert_rejected_without_mutation(harness, m, cid, forged, key_store, ProofBindingMismatchError,
                                          "precedes durable admitted_at_utc")

        # One microsecond early, in the alternative 'Z' UTC spelling
        admitted_dt = parse_canonical_iso_timestamp(durable_admitted, "admitted_at_utc")
        one_us_early = (admitted_dt - timedelta(microseconds=1)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        forged_us = _forge_signed(base, key_pair, verified_at_utc=one_us_early, created_at_utc=one_us_early)
        _assert_rejected_without_mutation(harness, m, cid, forged_us, key_store, ProofBindingMismatchError,
                                          "precedes durable admitted_at_utc")


def test_c5_2b_f2_lexicographic_order_is_never_used() -> None:
    """Instants that sort the wrong way as strings are still compared correctly."""
    with DisposableMockRecoveryHarness() as harness:
        m = "manifest-f2-lex"
        cid = _harness_case(harness, m)[0]
        # Durable admission spelled '...T..:..:SS.500001+00:00'; verified spelled '...SS.500Z' is 1 µs earlier
        spawn = _claim_with_admission_at(
            harness.ledger, m, cid,
            lambda s: (s + timedelta(seconds=2)).replace(microsecond=500001).isoformat(),
        )
        key_pair, key_store = keys = _synthetic_keys()
        durable_admitted = _FIXTURE_DURABLE_ADMISSIONS[(m, cid)]
        base, _ = _make_v1_proof(m, cid, keys=keys, verified_at_utc=durable_admitted, created_at_utc=durable_admitted)
        verified = durable_admitted.replace(".500001+00:00", ".500Z")
        assert verified > durable_admitted  # string order says "after" ...
        assert parse_canonical_iso_timestamp(verified, "v") < parse_canonical_iso_timestamp(durable_admitted, "a")
        assert parse_canonical_iso_timestamp(verified, "v") > spawn  # ... and it is after spawn intent
        forged = _forge_signed(base, key_pair, verified_at_utc=verified, created_at_utc=verified)
        _assert_rejected_without_mutation(harness, m, cid, forged, key_store, ProofBindingMismatchError,
                                          "precedes durable admitted_at_utc")


def test_c5_2b_f2_cleanup_verified_before_spawn_intent_is_rejected() -> None:
    with DisposableMockRecoveryHarness() as harness:
        m = "manifest-f2-vbs"
        cid = _harness_case(harness, m)[0]
        spawn = _claim_with_admission_at(harness.ledger, m, cid)
        key_pair, key_store = keys = _synthetic_keys()
        base, _ = _make_v1_proof(m, cid, keys=keys)

        before_spawn = (spawn - timedelta(seconds=5)).isoformat()
        forged = _forge_signed(base, key_pair, verified_at_utc=before_spawn, created_at_utc=before_spawn)
        _assert_rejected_without_mutation(harness, m, cid, forged, key_store, ProofBindingMismatchError,
                                          "precedes durable t_spawn_intent_utc")

        # Self-consistent proof (admitted <= verified) entirely before spawn intent
        early, _ = _make_v1_proof(
            m, cid, keys=keys,
            admitted_at_utc=(spawn - timedelta(seconds=9)).isoformat(),
            verified_at_utc=before_spawn, created_at_utc=before_spawn,
        )
        _assert_rejected_without_mutation(harness, m, cid, early, key_store, ProofBindingMismatchError,
                                          "differs from durable admitted_at_utc")


def test_c5_2b_f2_signed_admission_must_equal_durable_admission() -> None:
    with DisposableMockRecoveryHarness() as harness:
        m = "manifest-f2-eq"
        cid = _harness_case(harness, m)[0]
        _claim_and_admit_case(harness.ledger, m, cid)
        durable = parse_canonical_iso_timestamp(_FIXTURE_DURABLE_ADMISSIONS[(m, cid)], "admitted_at_utc")
        keys = _synthetic_keys()
        verified = (durable + timedelta(seconds=1)).isoformat()
        for delta in (timedelta(microseconds=1), -timedelta(microseconds=1), -timedelta(seconds=1)):
            proof, key_store = _make_v1_proof(
                m, cid, keys=keys, admitted_at_utc=(durable + delta).isoformat(),
                verified_at_utc=verified, created_at_utc=verified,
            )
            _assert_rejected_without_mutation(harness, m, cid, proof, key_store, ProofBindingMismatchError,
                                              "differs from durable admitted_at_utc")


def test_c5_2b_f2_timezone_equivalent_timestamps_compare_as_instants() -> None:
    with DisposableMockRecoveryHarness() as harness:
        m = "manifest-f2-tz"
        case_ids = _harness_case(harness, m)
        keys = _synthetic_keys()
        spellings = [
            # (durable admitted spelling, signed admitted spelling)
            (lambda dt: dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ"), lambda dt: dt.isoformat()),
            (lambda dt: dt.isoformat(), lambda dt: dt.strftime("%Y-%m-%dT%H:%M:%S.%f-00:00")),
            (lambda dt: dt.strftime("%Y-%m-%dT%H:%M:%S.500000+00:00"), lambda dt: dt.strftime("%Y-%m-%dT%H:%M:%S.500Z")),
        ]
        for cid, (durable_fmt, signed_fmt) in zip(case_ids, spellings):
            spawn = _claim_with_admission_at(
                harness.ledger, m, cid,
                lambda s, f=durable_fmt: f((s + timedelta(seconds=1)).replace(microsecond=500000)),
            )
            instant = (spawn + timedelta(seconds=1)).replace(microsecond=500000)
            signed = signed_fmt(instant)
            assert signed != _FIXTURE_DURABLE_ADMISSIONS[(m, cid)]
            verified = (instant + timedelta(seconds=1)).isoformat()
            proof, key_store = _make_v1_proof(
                m, cid, keys=keys, admitted_at_utc=signed, verified_at_utc=verified, created_at_utc=verified,
            )
            assert harness.recover_orphaned_case(m, cid, cleanup_proof=proof, key_store=key_store).status == "CRASH_ABORTED"
        assert _cleanup_row_counts(harness.ledger) == (3, 3)


@pytest.mark.parametrize("durable_admitted", [
    "not-a-timestamp",
    "2026-10-22T12:00:00",            # naive: ambiguous instant
    "2026-10-22T15:00:00+03:00",      # non-UTC offset: rejected by the canonical UTC contract
    "2026-13-40T12:00:00+00:00",      # impossible calendar date
    "",
])
def test_c5_2b_f2_malformed_durable_admission_rejected_without_mutation(durable_admitted: str) -> None:
    with DisposableMockRecoveryHarness() as harness:
        m = "manifest-f2-bad-adm"
        cid = _harness_case(harness, m)[0]
        _claim_and_admit_case(harness.ledger, m, cid)
        keys = _synthetic_keys()
        proof, key_store = _make_v1_proof(m, cid, keys=keys)
        # The production admission API persists caller text as-is; corrupt it directly as an attacker could
        with harness.ledger._transaction(immediate=True) as cursor:
            cursor.execute("UPDATE case_records SET admitted_at_utc = ? WHERE case_id = ?;", (durable_admitted, cid))
        # Empty text is not NULL: it passes the NORM-05 presence check and must fail closed as non-canonical
        _assert_rejected_without_mutation(harness, m, cid, proof, key_store, LedgerIntegrityError, "admitted_at_utc")


@pytest.mark.parametrize("durable_spawn", [None, "garbage", "2026-10-22T12:00:00", "2026-10-22T15:00:00+03:00"])
def test_c5_2b_f2_missing_or_malformed_spawn_intent_rejected_without_mutation(durable_spawn: str | None) -> None:
    with DisposableMockRecoveryHarness() as harness:
        m = "manifest-f2-bad-spawn"
        cid = _harness_case(harness, m)[0]
        _claim_and_admit_case(harness.ledger, m, cid)
        proof, key_store = _make_v1_proof(m, cid)
        with harness.ledger._transaction(immediate=True) as cursor:
            cursor.execute("UPDATE case_records SET t_spawn_intent_utc = ? WHERE case_id = ?;", (durable_spawn, cid))
        _assert_rejected_without_mutation(harness, m, cid, proof, key_store, LedgerIntegrityError, "t_spawn_intent_utc")


def test_c5_2b_f2_durable_admission_before_spawn_intent_rejected() -> None:
    """record_cgroup_admission accepts a caller timestamp; an admission predating spawn intent fails closed."""
    with DisposableMockRecoveryHarness() as harness:
        m = "manifest-f2-adm-spawn"
        cid = _harness_case(harness, m)[0]
        spawn = _claim_with_admission_at(harness.ledger, m, cid, lambda s: (s - timedelta(seconds=30)).isoformat())
        keys = _synthetic_keys()
        key_store = keys[1]
        verified = (spawn + timedelta(seconds=1)).isoformat()
        proof, _ = _make_v1_proof(m, cid, keys=keys, verified_at_utc=verified, created_at_utc=verified)
        _assert_rejected_without_mutation(harness, m, cid, proof, key_store, LedgerIntegrityError,
                                          "Impossible durable chronology")


def test_c5_2b_f2_missing_or_malformed_signed_timestamps_rejected() -> None:
    with DisposableMockRecoveryHarness() as harness:
        m = "manifest-f2-bad-sig-ts"
        cid = _harness_case(harness, m)[0]
        _claim_and_admit_case(harness.ledger, m, cid)
        key_pair, key_store = keys = _synthetic_keys()
        base, _ = _make_v1_proof(m, cid, keys=keys)
        attempts: list[tuple[TrustedCleanupProofV1, type[Exception]]] = [
            (_resign(base, key_pair, admitted_at_utc=None), ProofUnadmittedCrashError),
            (_forge_signed(base, key_pair, admitted_at_utc="garbage"), ProofValidationError),
            (_forge_signed(base, key_pair, admitted_at_utc="2026-10-22T12:00:00"), ProofValidationError),
            (_forge_signed(base, key_pair, admitted_at_utc="2026-10-22T15:00:00+03:00"), ProofValidationError),
            (_forge_signed(base, key_pair, verified_at_utc="garbage"), ProofValidationError),
            (_forge_signed(base, key_pair, verified_at_utc=""), ProofValidationError),
        ]
        for bad, expected in attempts:
            _assert_rejected_without_mutation(harness, m, cid, bad, key_store, expected)
        assert harness.recover_orphaned_case(m, cid, cleanup_proof=base, key_store=key_store).status == "CRASH_ABORTED"


def test_c5_2b_f2_tampered_signed_timestamps_rejected() -> None:
    with DisposableMockRecoveryHarness() as harness:
        m = "manifest-f2-tamper"
        cid = _harness_case(harness, m)[0]
        _claim_and_admit_case(harness.ledger, m, cid)
        keys = _synthetic_keys()
        proof, key_store = _make_v1_proof(m, cid, keys=keys)
        p = proof.payload
        shift = lambda ts, d: (parse_canonical_iso_timestamp(ts, "t") + d).isoformat()  # noqa: E731
        tampered = [
            _tamper(proof, admitted_at_utc=shift(p.admitted_at_utc, -timedelta(microseconds=1))),
            _tamper(proof, verified_at_utc=shift(p.verified_at_utc, timedelta(seconds=1)),
                    created_at_utc=shift(p.created_at_utc, timedelta(seconds=1))),
            _tamper(proof, created_at_utc=shift(p.created_at_utc, timedelta(seconds=1))),
            # Same instant, different spelling: still different signed bytes
            _tamper(proof, admitted_at_utc=p.admitted_at_utc.replace("+00:00", "Z")),
        ]
        for bad in tampered:
            _assert_rejected_without_mutation(harness, m, cid, bad, key_store, ProofSignatureError)
        assert harness.recover_orphaned_case(m, cid, cleanup_proof=proof, key_store=key_store).status == "CRASH_ABORTED"


def test_c5_2b_f2_future_shifted_timeline_cannot_bypass_trusted_clock() -> None:
    """Moving durable admission and the proof into the future is rejected by the trusted C5.1 clock."""
    with DisposableMockRecoveryHarness() as harness:
        m = "manifest-f2-future"
        cid = _harness_case(harness, m)[0]
        _claim_with_admission_at(harness.ledger, m, cid, lambda s: (s + timedelta(hours=2)).isoformat())
        admitted = _FIXTURE_DURABLE_ADMISSIONS[(m, cid)]
        proof, key_store = _make_v1_proof(m, cid, verified_at_utc=admitted, created_at_utc=admitted)
        _assert_rejected_without_mutation(harness, m, cid, proof, key_store, ProofValidationError, "in the future")


def test_c5_2b_f2_recovery_exposes_no_caller_controlled_clock() -> None:
    for fn in (_synthetic_recover_case_in_transaction, DisposableMockRecoveryHarness.recover_orphaned_case,
               DisposableMockRecoveryHarness.recover_all_orphaned_cases):
        params = [n.lower() for n in inspect.signature(fn).parameters]
        assert not [n for n in params if any(f in n for f in ("clock", "now", "time", "_utc"))], (fn, params)
    source = inspect.getsource(_synthetic_recover_case_in_transaction)
    assert "validate_trusted_cleanup_proof(" in source
    assert "_for_testing" not in source and "verification_clock" not in source


def test_c5_2b_f2_batch_with_one_temporally_invalid_proof_rolls_back_all() -> None:
    with DisposableMockRecoveryHarness() as harness:
        m = "manifest-f2-batch"
        case_ids = _harness_case(harness, m)
        keys = _synthetic_keys()
        proofs: dict[str, TrustedCleanupProofV1] = {}
        for i, cid in enumerate(case_ids):
            _claim_and_admit_case(harness.ledger, m, cid, cgroup_ino=4100 + i, cgroup_nonce=f"nonce-f2b-{i}")
            proofs[cid], key_store = _make_v1_proof(m, cid, keys=keys, cgroup_object_id=4100 + i,
                                                    cgroup_nonce=f"nonce-f2b-{i}")
        last = case_ids[-1]
        durable = parse_canonical_iso_timestamp(_FIXTURE_DURABLE_ADMISSIONS[(m, last)], "admitted_at_utc")
        verified = (durable + timedelta(seconds=1)).isoformat()
        proofs[last], _ = _make_v1_proof(
            m, last, keys=keys, cgroup_object_id=4100 + len(case_ids) - 1, cgroup_nonce=f"nonce-f2b-{len(case_ids) - 1}",
            admitted_at_utc=(durable - timedelta(seconds=1)).isoformat(), verified_at_utc=verified, created_at_utc=verified,
        )
        before = _db_snapshot(harness.db_path)
        with pytest.raises(ProofBindingMismatchError, match="differs from durable admitted_at_utc"):
            harness.recover_all_orphaned_cases(m, cleanup_proofs=proofs, key_store=key_store)
        assert _db_snapshot(harness.db_path) == before
        assert all(harness.ledger.get_case_record(m, c).status == "RUNNING" for c in case_ids)
        assert harness.ledger.get_run_record(m).status == "RUNNING"


# ==============================================================================
# TASK-07C.2-C5.2-B FINAL HARDENING — H1 VERIFIED RETRIEVAL, H2 MIGRATION CONTRACT,
# H3 NONCE NORMALIZATION
# ==============================================================================


def _assert_required_keyword_only(fn: Any, name: str) -> None:
    param = inspect.signature(fn).parameters[name]
    assert param.kind is inspect.Parameter.KEYWORD_ONLY
    assert param.default is inspect.Parameter.empty


def test_c5_2b_h1_proof_retrieval_requires_verification_key_store(tmp_path: Path) -> None:
    _assert_required_keyword_only(BenchmarkLedger.get_trusted_cleanup_proof, "key_store")
    _assert_required_keyword_only(trusted_cleanup_proof_from_row, "key_store")

    # Missing verification authority is rejected before any database access
    absent_db = tmp_path / "never_opened.sqlite3"
    unopened = BenchmarkLedger(absent_db, auto_initialize=False)
    with pytest.raises(ProofKeyError, match="verification authority"):
        unopened.get_trusted_cleanup_proof("any-proof", key_store=None)  # type: ignore[arg-type]
    assert not absent_db.exists()

    with DisposableMockRecoveryHarness() as harness:
        m = "manifest-h1"
        cid = _harness_case(harness, m)[0]
        _claim_and_admit_case(harness.ledger, m, cid)
        keys = _synthetic_keys()
        proof, key_store = _make_v1_proof(m, cid, keys=keys)
        harness.recover_orphaned_case(m, cid, cleanup_proof=proof, key_store=key_store)
        proof_id = proof.payload.proof_id
        row = cleanup_proof_relational_row(proof)

        with pytest.raises(TypeError):
            harness.ledger.get_trusted_cleanup_proof(proof_id)  # type: ignore[call-arg]
        with pytest.raises(TypeError):
            trusted_cleanup_proof_from_row(row)  # type: ignore[call-arg]
        for bad in (None, {}, "key-store", keys[0], keys[0].to_public_key()):
            with pytest.raises(ProofKeyError, match="verification authority"):
                harness.ledger.get_trusted_cleanup_proof(proof_id, key_store=bad)  # type: ignore[arg-type]
            with pytest.raises(ProofKeyError, match="verification authority"):
                trusted_cleanup_proof_from_row(row, key_store=bad)  # type: ignore[arg-type]
            # An absent proof_id never masks the missing authority as a None result
            with pytest.raises(ProofKeyError, match="verification authority"):
                harness.ledger.get_trusted_cleanup_proof("absent-proof", key_store=bad)  # type: ignore[arg-type]

        # A key store without the signing key, or with an impostor key under the same id, fails closed
        with pytest.raises(ProofKeyError):
            harness.ledger.get_trusted_cleanup_proof(proof_id, key_store=SyntheticKeyStore())
        impostor_store = SyntheticKeyStore()
        impostor_store.register_key(SyntheticKeyPair.generate(proof.payload.authority.public_key_id).to_public_key())
        with pytest.raises(ProofSignatureError):
            harness.ledger.get_trusted_cleanup_proof(proof_id, key_store=impostor_store)

        persisted = harness.ledger.get_trusted_cleanup_proof(proof_id, key_store=key_store)
        assert persisted is not None and persisted.to_json() == proof.to_json()
        assert harness.ledger.get_trusted_cleanup_proof("absent-proof", key_store=key_store) is None


def _lifecycle_key_store(key_pair: SyntheticKeyPair, **lifecycle: Any) -> SyntheticKeyStore:
    """Public-only key store holding key_pair's genuine public bytes under altered lifecycle metadata."""
    store = SyntheticKeyStore()
    store.register_key(SyntheticPublicKey.from_raw_bytes(
        key_pair.key_id, bytes.fromhex(key_pair.to_public_key().public_key_hex), **lifecycle,
    ))
    return store


def test_c5_2b_h1_proof_retrieval_enforces_key_lifecycle_and_authority() -> None:
    """S-1/H1: a valid Ed25519 signature alone never returns a persisted proof (C5.1 key trust model)."""
    with DisposableMockRecoveryHarness() as harness:
        m = "manifest-h1-lifecycle"
        cid = _harness_case(harness, m)[0]
        _claim_and_admit_case(harness.ledger, m, cid)
        keys = _synthetic_keys()
        proof, key_store = _make_v1_proof(m, cid, keys=keys)
        harness.recover_orphaned_case(m, cid, cleanup_proof=proof, key_store=key_store)
        proof_id = proof.payload.proof_id
        assert proof.payload.authority.authority_type == "ISOLATED_SERVICE_UID"
        before = _db_snapshot(harness.db_path)

        now = datetime.now(timezone.utc)
        revoked_after_persist = _lifecycle_key_store(keys[0])
        revoked_after_persist.revoke_key(keys[0].key_id)
        cases: list[tuple[str, SyntheticKeyStore, type[Exception], str]] = [
            ("revoked via revoke_key", revoked_after_persist, ProofRevokedKeyError, "revoked"),
            ("REVOKED status", _lifecycle_key_store(keys[0], status="REVOKED"), ProofRevokedKeyError, "revoked"),
            ("EXPIRED status", _lifecycle_key_store(keys[0], status="EXPIRED"), ProofExpiredKeyError, "expired"),
            ("past not_after_utc",
             _lifecycle_key_store(keys[0], not_after_utc=(now - timedelta(days=1)).isoformat()),
             ProofExpiredKeyError, "after expiration"),
            ("future not_before_utc",
             _lifecycle_key_store(keys[0], not_before_utc=(now + timedelta(days=1)).isoformat()),
             ProofExpiredKeyError, "before activation"),
            ("authority_type not allowed",
             _lifecycle_key_store(keys[0], allowed_authority_types=frozenset({"HUMAN_AUDITED_MANUAL"})),
             ProofKeyError, "not authorized for authority_type"),
        ]
        for label, store, exc_type, match in cases:
            # The persisted signature is genuinely valid under every store: only key trust differs
            assert inspect_proof_signature_for_testing(proof, store) is True, label
            with pytest.raises(exc_type, match=match):
                harness.ledger.get_trusted_cleanup_proof(proof_id, key_store=store)
            with pytest.raises(exc_type, match=match):
                trusted_cleanup_proof_from_row(cleanup_proof_relational_row(proof), key_store=store)

        # Positive control: same public bytes, ACTIVE, window containing now, authority allowed
        control = _lifecycle_key_store(
            keys[0],
            not_before_utc=(now - timedelta(days=1)).isoformat(),
            not_after_utc=(now + timedelta(days=1)).isoformat(),
            allowed_authority_types=frozenset({"ISOLATED_SERVICE_UID"}),
        )
        persisted = harness.ledger.get_trusted_cleanup_proof(proof_id, key_store=control)
        assert persisted is not None and persisted.to_json() == proof.to_json()

        # Retrieval is read-only and consumes nothing, whether it fails or succeeds
        assert _db_snapshot(harness.db_path) == before
        assert _cleanup_row_counts(harness.ledger) == (1, 1)
        assert harness.ledger.get_case_record(m, cid).status == "CRASH_ABORTED"


def test_c5_2b_h1_proof_retrieval_enforces_validity_window_at_trusted_clock() -> None:
    """Attestation inside the key window is not enough: the trusted UTC clock must also be inside it."""
    key_pair = SyntheticKeyPair.generate("key-synthetic-ed25519-h1-clock")

    def _row(**ts: str) -> dict[str, Any]:
        proof, _, _ = create_synthetic_trusted_cleanup_proof(key_pair=key_pair, key_store=SyntheticKeyStore(), **ts)
        return cleanup_proof_relational_row(proof)

    # Signed in 2020 inside a 2020-only window, read now: expired at verification time
    old = {"admitted_at_utc": "2020-06-01T00:00:00+00:00", "verified_at_utc": "2020-06-01T00:00:05+00:00",
           "created_at_utc": "2020-06-01T00:00:05+00:00"}
    window_2020 = _lifecycle_key_store(key_pair, not_before_utc="2020-01-01T00:00:00+00:00",
                                       not_after_utc="2020-12-31T23:59:59+00:00")
    with pytest.raises(ProofExpiredKeyError, match="expired at verification time"):
        trusted_cleanup_proof_from_row(_row(**old), key_store=window_2020)
    open_window = _lifecycle_key_store(key_pair, not_before_utc="2020-01-01T00:00:00+00:00",
                                       not_after_utc="2099-12-31T23:59:59+00:00")
    assert trusted_cleanup_proof_from_row(_row(**old), key_store=open_window).payload.verified_at_utc == old["verified_at_utc"]

    # Attestation at/after not_before (within drift tolerance) but the trusted clock is before it
    now = datetime.now(timezone.utc)
    soon = (now + timedelta(seconds=40)).isoformat()
    not_yet_active = _lifecycle_key_store(key_pair, not_before_utc=(now + timedelta(seconds=30)).isoformat())
    with pytest.raises(ProofExpiredKeyError, match="not yet active at verification time"):
        trusted_cleanup_proof_from_row(_row(verified_at_utc=soon, created_at_utc=soon), key_store=not_yet_active)

    # Future attestations beyond the 60 s drift tolerance are rejected even for unrestricted keys
    later = (now + timedelta(hours=1)).isoformat()
    with pytest.raises(ProofValidationError, match="in the future"):
        trusted_cleanup_proof_from_row(_row(verified_at_utc=later, created_at_utc=later),
                                       key_store=_lifecycle_key_store(key_pair))

    # The read-path authorization offers no caller-controlled clock and no nonce tracker
    assert list(inspect.signature(authorize_persisted_proof_key).parameters) == ["proof", "key_store"]
    _assert_required_keyword_only(authorize_persisted_proof_key, "key_store")


def test_c5_2b_h2a_production_ledger_exposes_no_migration_path(tmp_path: Path) -> None:
    """H2-A: no cleanup_proofs migration is reachable through the production ledger module."""
    assert not hasattr(BenchmarkLedger, "migrate_empty_cleanup_proofs_table")
    for name in ("SYNTHETIC_DISPOSABLE_MIGRATION_ACKNOWLEDGEMENT", "MigrationAuthorizationError",
                 "CLEANUP_PROOFS_ADD_PAYLOAD_COLUMN_SQL", "MIGRATION_CREATED_CANONICAL_SCHEMA",
                 "MIGRATION_MIGRATED_EMPTY_C1_TABLE", "MIGRATION_ALREADY_CANONICAL", "tempfile"):
        assert not hasattr(benchmark_ledger_module, name), name
    source = inspect.getsource(benchmark_ledger_module)
    assert "ADD COLUMN proof_payload" not in source
    assert "gettempdir" not in source

    # Opening or re-initializing an empty legacy C1 database never migrates it implicitly
    db_file = tmp_path / "legacy_c1_no_implicit_migration.sqlite3"
    _create_raw_ledger_db(db_file)
    before = _db_snapshot(db_file)
    ledger = BenchmarkLedger(db_file)
    ledger.initialize_schema()
    assert _db_snapshot(db_file) == before
    with ledger._transaction(immediate=False) as cursor:
        assert classify_cleanup_proofs_schema(cursor) == CLEANUP_SCHEMA_LEGACY_C1


def test_c5_2b_h2a_migration_harness_owns_its_disposable_database() -> None:
    """The synthetic migration runs only on a database the harness itself created exclusively."""
    for args, kwargs in (((Path("/tmp/x.sqlite3"),), {}), ((), {"db_path": "x.sqlite3"}), ((), {"dir": "/tmp"})):
        with pytest.raises(ValueError, match="rejects all caller-provided paths"):
            DisposableMigrationHarness(*args, **kwargs)
    assert list(inspect.signature(DisposableMigrationHarness.migrate_empty_cleanup_proofs_table).parameters) == ["self"]

    with DisposableMigrationHarness() as first, DisposableMigrationHarness() as second:
        assert first.db_path != second.db_path and first.db_path.parent != second.db_path.parent
        for h in (first, second):
            st = os.lstat(h.db_path)
            assert stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and stat.S_IMODE(st.st_mode) == 0o600
            assert stat.S_IMODE(os.lstat(h.db_path.parent).st_mode) == 0o700
            assert h.ledger.db_path == h.db_path
        _create_raw_ledger_db(first.db_path)
        assert first.migrate_empty_cleanup_proofs_table() == MIGRATION_MIGRATED_EMPTY_C1_TABLE
        assert [c[0] for c in _cleanup_columns(first.db_path)] == _CANONICAL_COLUMN_ORDER
        assert second.migrate_empty_cleanup_proofs_table() == MIGRATION_CREATED_CANONICAL_SCHEMA
        temp_dirs = (first.db_path.parent, second.db_path.parent)

    assert not any(d.exists() for d in temp_dirs)
    with pytest.raises(RuntimeError, match="already been closed"):
        first.migrate_empty_cleanup_proofs_table()


def _h3_bound_proof_factory(
    harness: DisposableMockRecoveryHarness, manifest_id: str, n_cases: int, ino_base: int,
) -> tuple[list[str], Any, SyntheticKeyStore]:
    case_ids = _harness_case(harness, manifest_id, n_cases=n_cases)
    for i, cid in enumerate(case_ids):
        _claim_and_admit_case(harness.ledger, manifest_id, cid, cgroup_ino=ino_base + i,
                              cgroup_nonce=f"nonce-{manifest_id}-{i}")
    keys = _synthetic_keys()

    def bound(i: int, **kw: Any) -> TrustedCleanupProofV1:
        return _make_v1_proof(manifest_id, case_ids[i], keys=keys, cgroup_object_id=ino_base + i,
                              cgroup_nonce=f"nonce-{manifest_id}-{i}", **kw)[0]

    return case_ids, bound, keys[1]


def test_c5_2b_h3_nonce_whitespace_and_case_variants_are_durable_replays() -> None:
    with DisposableMockRecoveryHarness() as harness:
        m = "manifest-h3"
        case_ids, bound, key_store = _h3_bound_proof_factory(harness, m, 7, 5100)
        base = os.urandom(32).hex()

        # The first proof carries a whitespace-padded, upper-case nonce under a valid signature
        first_nonce = "  " + base.upper() + "\t"
        p0 = bound(0, proof_nonce=first_nonce)
        harness.recover_orphaned_case(m, case_ids[0], cleanup_proof=p0, key_store=key_store)

        # The persisted signed payload is stored verbatim; normalization never rewrites it
        with harness.ledger._transaction(immediate=False) as cursor:
            cursor.execute("SELECT proof_payload FROM cleanup_proofs WHERE proof_id = ?;", (p0.payload.proof_id,))
            stored = cursor.fetchone()[0]
        assert stored == p0.to_json()
        assert json.loads(stored)["proof_nonce"] == first_nonce.lower()
        persisted = harness.ledger.get_trusted_cleanup_proof(p0.payload.proof_id, key_store=key_store)
        assert persisted is not None and persisted.to_json() == p0.to_json()

        variants = [base, base.upper(), f" {base}", f"{base}\n", f"\t{base.upper()}  ",
                    f"\r\n{base[:32].upper()}{base[32:]} "]
        for i, variant in enumerate(variants[:6], start=1):
            replay = bound(i, proof_nonce=variant)
            assert replay.payload.proof_id != p0.payload.proof_id
            assert replay.proof_signature != p0.proof_signature
            before = _db_snapshot(harness.db_path)
            with pytest.raises(ConflictingLedgerError, match="nonce has already been consumed"):
                harness.recover_orphaned_case(m, case_ids[i], cleanup_proof=replay, key_store=key_store)
            assert _db_snapshot(harness.db_path) == before
            assert harness.ledger.get_case_record(m, case_ids[i]).status == "RUNNING"
        assert _cleanup_row_counts(harness.ledger) == (1, 1)

        # Replays through a fresh connection on the same file are equally rejected (durability)
        reopened = BenchmarkLedger(harness.db_path)
        with pytest.raises(ConflictingLedgerError, match="nonce has already been consumed"):
            with reopened._transaction(immediate=True) as cursor:
                _synthetic_recover_case_in_transaction(
                    cursor, manifest_id=m, case_id=case_ids[1], cleanup_proof=bound(1, proof_nonce=f" {base} "),
                    key_store=key_store, recovery_execution_id="rexec-h3-reopen", error_message="X",
                )

        # A genuinely different nonce is still accepted
        recovered = harness.recover_orphaned_case(
            m, case_ids[1], cleanup_proof=bound(1, proof_nonce=os.urandom(32).hex()), key_store=key_store,
        )
        assert recovered.status == "CRASH_ABORTED"
        assert _cleanup_row_counts(harness.ledger) == (2, 2)


def test_c5_2b_h3_corrupted_persisted_nonce_fails_closed() -> None:
    with DisposableMockRecoveryHarness() as harness:
        m = "manifest-h3-corrupt"
        case_ids, bound, key_store = _h3_bound_proof_factory(harness, m, 2, 5200)
        harness.recover_orphaned_case(m, case_ids[0], cleanup_proof=bound(0), key_store=key_store)
        with harness.ledger._transaction(immediate=True) as cursor:
            # Bypass the immutability trigger only to simulate same-UID corruption of the stored payload
            cursor.execute("DROP TRIGGER trg_cleanup_proofs_no_update;")
            cursor.execute("UPDATE cleanup_proofs SET proof_payload = json_remove(proof_payload, '$.proof_nonce');")
            cursor.execute(TRG_CLEANUP_PROOFS_NO_UPDATE)
        before = _db_snapshot(harness.db_path)
        with pytest.raises(LedgerIntegrityError, match="replay state cannot be established"):
            harness.recover_orphaned_case(m, case_ids[1], cleanup_proof=bound(1), key_store=key_store)
        assert _db_snapshot(harness.db_path) == before
        assert harness.ledger.get_case_record(m, case_ids[1]).status == "RUNNING"


def test_c5_2b_h3_concurrent_recoveries_with_equivalent_nonces_consume_once() -> None:
    with DisposableMockRecoveryHarness() as harness:
        m = "manifest-h3-race"
        n = 4
        case_ids, bound, key_store = _h3_bound_proof_factory(harness, m, n, 5300)
        base = os.urandom(32).hex()
        variants = [base, f" {base.upper()}", f"{base}\t", f"\n{base}  "]
        proofs = [bound(i, proof_nonce=variants[i]) for i in range(n)]

        results, errors = _race(n, lambda i: harness.recover_orphaned_case(
            m, case_ids[i], cleanup_proof=proofs[i], key_store=key_store,
        ))
        assert len(results) == 1 and len(errors) == n - 1
        assert all(isinstance(e, ConflictingLedgerError) and "nonce has already been consumed" in str(e)
                   for e in errors), errors
        assert _cleanup_row_counts(harness.ledger) == (1, 1)
        statuses = sorted(harness.ledger.get_case_record(m, c).status for c in case_ids)
        assert statuses == ["CRASH_ABORTED"] + ["RUNNING"] * (n - 1)


def test_c5_2b_final_hardening_keeps_production_recovery_blocked() -> None:
    with DisposableMockRecoveryHarness() as harness:
        m = "manifest-final-prod"
        case_ids = _harness_case(harness, m)
        _claim_and_admit_case(harness.ledger, m, case_ids[0])
        proof, key_store = _make_v1_proof(m, case_ids[0], proof_nonce=" " + os.urandom(32).hex().upper())
        for extra in ({}, {"key_store": key_store},
                      {"acknowledgement": "SYNTHETIC_C5_2_B_DISPOSABLE_DATABASE_ONLY"}):
            with pytest.raises(BlockedUnverifiedCleanupError, match="Fail-closed cleanup interlock"):
                harness.ledger.recover_orphaned_case(m, case_ids[0], cleanup_proof=proof, **extra)
            with pytest.raises(BlockedUnverifiedCleanupError, match="Fail-closed batch cleanup interlock"):
                harness.ledger.recover_all_orphaned_cases(m, cleanup_proofs=[proof], **extra)  # type: ignore[list-item]
        assert harness.ledger.get_case_record(m, case_ids[0]).status == "RUNNING"
        assert _cleanup_row_counts(harness.ledger) == (0, 0)

    # Synthetic harness helpers never leak into the production module
    source = inspect.getsource(benchmark_ledger_module)
    for name in ("_normalize_proof_nonce", "_synthetic_recover_case_in_transaction", "json_extract",
                 "DisposableMockRecoveryHarness", "DisposableMigrationHarness",
                 "_synthetic_migrate_empty_cleanup_proofs_table", "migrate_empty_cleanup_proofs_table"):
        assert name not in source
