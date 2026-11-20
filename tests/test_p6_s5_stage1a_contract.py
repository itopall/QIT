"""Processless, networkless contract tests; no live host operations."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import hashlib
import os

import pytest

from qit_solver.p6_s5_stage1a_contract import (
    CompletionSnapshot, ContractBlocked, GlobalOperationLedger, HostBarrierSnapshot,
    OperationIdentity, EvidenceManifest, REQUIRED_ARTIFACTS, validate_before_stop,
    validate_completion, validate_evidence_manifest,
)
from qit_solver.p6_s5_stage1a_harness import Stage1APreflightSnapshot, Stage1AUnitLimitSnapshot
from qit_solver.p6_s5_dual_channel_observer import UnitOwnershipLock


def ledger(tmp_path):
    root = tmp_path / "ledger"
    root.mkdir(mode=0o700)
    item = GlobalOperationLedger(root, os.getuid())
    item.bootstrap_for_mock_test()
    return item


def test_global_claim_race_and_evidence_dirs(tmp_path):
    item = ledger(tmp_path)
    identity = OperationIdentity("op1", "qit-stage1a.service", os.getuid())
    (tmp_path / "evidence-a").mkdir()
    (tmp_path / "evidence-b").mkdir()
    def claim(_):
        try:
            GlobalOperationLedger(item.root, os.getuid()).claim_once_for_mock_test(identity)
            return True
        except ContractBlocked:
            return False
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(claim, range(8))) == 1
    assert item.inspect()["operation_id"] == "op1"
    with pytest.raises(ContractBlocked):
        item.claim_once_for_mock_test(OperationIdentity("op2", "other.service", os.getuid()))


def test_missing_partial_and_unsafe_ledger_fail_closed(tmp_path):
    root = tmp_path / "ledger"
    root.mkdir(mode=0o700)
    item = GlobalOperationLedger(root, os.getuid())
    identity = OperationIdentity("op1", "qit-stage1a.service", os.getuid())
    with pytest.raises(ContractBlocked):
        item.claim_once_for_mock_test(identity)
    item.bootstrap_for_mock_test()
    with pytest.raises(ContractBlocked):
        item.inspect()
    (root / "stage1a-once.json").write_text('{"version":')
    with pytest.raises(ContractBlocked):
        item.inspect()
    with pytest.raises(ContractBlocked):
        item.claim_once_for_mock_test(identity)
    (root / "stage1a-once.json").chmod(0o644)
    with pytest.raises(ContractBlocked):
        item.inspect()


def valid_barrier():
    identity = OperationIdentity("op1", "qit-stage1a.service", os.getuid())
    lock = UnitOwnershipLock(identity.unit_name, "inv-1", "/user.slice/user-1000.slice/unit.service",
                             identity.uid, 101, 101, 101, 900)
    pre = Stage1APreflightSnapshot("running", "cgroup2", ("memory", "pids"), "not-found",
                                    (), True)
    limits = Stage1AUnitLimitSnapshot("exec", 64 * 1024**2, 0, 4, 512 * 1024**2,
                                      30, 5, "control-group")
    return HostBarrierSnapshot(identity, pre, limits, lock, 1, True, True, True, 1, True)


def test_pre_stop_barriers_and_drift():
    good = valid_barrier()
    validate_before_stop(good)
    bad = [replace(good, observed_unit_count=2), replace(good, initial_populated=0),
           replace(good, dbus_ready=False), replace(good, dbus_match_installed=False),
           replace(good, control_group_v2=False),
           replace(good, preflight=replace(good.preflight, conflicting_units=("other.service",))),
           replace(good, limits=replace(good.limits, limit_as_bytes=1152 * 1024**2)),
           replace(good, ownership=replace(good.ownership, leader_start_time_ticks=0))]
    for snapshot in bad:
        with pytest.raises(ContractBlocked):
            validate_before_stop(snapshot)


def test_completion_conjunction_and_early_gc():
    lock = valid_barrier().ownership
    good = CompletionSnapshot(6.0, True, True, True, "inv-1", "inv-1", True)
    validate_completion(good, lock)
    for bad in (replace(good, populated_zero=False), replace(good, job_removed_done=False),
                replace(good, terminal_inactive_dead_success=False),
                replace(good, invocation_id_after="other"), replace(good, leader_absent=False),
                replace(good, elapsed_seconds=6.01), replace(good, channel_error="ENOENT"),
                replace(good, channel_error="EOF")):
        with pytest.raises(ContractBlocked):
            validate_completion(bad, lock)


def test_evidence_provenance_and_integrity():
    lock = valid_barrier().ownership
    files = {name: name.encode() for name in REQUIRED_ARTIFACTS}
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    manifest = EvidenceManifest(valid_barrier().identity, lock.invocation_id, "MOCK_ONLY", hashes, True, True)
    validate_evidence_manifest(manifest, files, lock)
    for bad in (replace(manifest, evidence_class="REAL_HOST"),
                replace(manifest, write_complete=False), replace(manifest, close_complete=False),
                replace(manifest, invocation_id="foreign")):
        with pytest.raises(ContractBlocked):
            validate_evidence_manifest(bad, files, lock)
    tampered = dict(files)
    tampered["dbus_events.jsonl"] = b"tampered"
    with pytest.raises(ContractBlocked):
        validate_evidence_manifest(manifest, tampered, lock)
