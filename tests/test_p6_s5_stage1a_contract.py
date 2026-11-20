"""Processless, networkless contract tests; no live host operations."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import hashlib
import os

import pytest

from qit_solver.p6_s5_stage1a_contract import (
    CompletionSnapshot, ContractBlocked, GlobalOperationLedger, HostBarrierSnapshot,
    OperationIdentity, EvidenceManifest, REQUIRED_ARTIFACTS, validate_before_stop,
    validate_completion, validate_evidence_manifest, GLOBAL_ONE_TEST_PER_UID_FOREVER,
)
from qit_solver.p6_s5_stage1a_harness import Stage1APreflightSnapshot, Stage1AUnitLimitSnapshot
from qit_solver.p6_s5_dual_channel_observer import UnitOwnershipLock
from qit_solver.p6_s5_dual_channel_observer import DualChannelObserverConfigError


def ledger(tmp_path):
    root = tmp_path / "ledger"
    root.mkdir(mode=0o700)
    item = GlobalOperationLedger(root, os.getuid(), canonical_root=root)
    item.bootstrap_for_mock_test()
    return item


def test_global_claim_race_and_evidence_dirs(tmp_path):
    item = ledger(tmp_path)
    identity = OperationIdentity("op1", "qit-stage1a.service", os.getuid())
    (tmp_path / "evidence-a").mkdir()
    (tmp_path / "evidence-b").mkdir()
    def claim(_):
        try:
            GlobalOperationLedger(item.root, os.getuid(), canonical_root=item.root).claim_once_for_mock_test(identity)
            return True
        except ContractBlocked:
            return False
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(claim, range(8))) == 1
    assert item.inspect()["operation_id"] == "op1"
    for other in (identity, OperationIdentity("op2", identity.unit_name, os.getuid()),
                  OperationIdentity("op2", "other.service", os.getuid())):
        with pytest.raises(ContractBlocked, match=GLOBAL_ONE_TEST_PER_UID_FOREVER):
            item.claim_once_for_mock_test(other)


def test_missing_partial_and_unsafe_ledger_fail_closed(tmp_path):
    root = tmp_path / "ledger"
    root.mkdir(mode=0o700)
    item = GlobalOperationLedger(root, os.getuid(), canonical_root=root)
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


def test_canonical_ledger_root_configuration_boundary(tmp_path):
    first_root, second_root = tmp_path / "first", tmp_path / "second"
    first_root.mkdir(mode=0o700)
    second_root.mkdir(mode=0o700)
    identity = OperationIdentity("op1", "qit-stage1a.service", os.getuid())
    first = GlobalOperationLedger(first_root, os.getuid(), canonical_root=first_root)
    first.bootstrap_for_mock_test()
    first.claim_once_for_mock_test(identity)
    with pytest.raises(ContractBlocked, match="pinned canonical root"):
        GlobalOperationLedger(second_root, os.getuid(), canonical_root=first_root)
    # A different operator configuration can still create a second claim.
    # Thus uniqueness is conditional on an immutable, trusted root setting.
    second = GlobalOperationLedger(second_root, os.getuid(), canonical_root=second_root)
    second.bootstrap_for_mock_test()
    second.claim_once_for_mock_test(identity)
    assert first.inspect() == second.inspect()


def valid_barrier():
    identity = OperationIdentity("op1", "qit-stage1a.service", os.getuid())
    lock = UnitOwnershipLock(identity.unit_name, "inv-1", f"/user.slice/user-{identity.uid}.slice/user@{identity.uid}.service/app.slice/{identity.unit_name}",
                             identity.uid, 101, 101, 101, 900)
    pre = Stage1APreflightSnapshot("running", "cgroup2fs", ("memory", "pids"), "not-found",
                                    (), True)
    limits = Stage1AUnitLimitSnapshot("exec", 64 * 1024**2, 0, 4, 512 * 1024**2,
                                      30, 5, "control-group")
    return HostBarrierSnapshot(identity, pre, limits, lock, 1, True, True, True, 1, True, lock)


def test_pre_stop_barriers_and_drift():
    good = valid_barrier()
    validate_before_stop(good)
    bad = [replace(good, observed_unit_count=2), replace(good, initial_populated=0),
           replace(good, dbus_ready=False), replace(good, dbus_match_installed=False),
           replace(good, control_group_v2=False),
           replace(good, preflight=replace(good.preflight, conflicting_units=("other.service",))),
           replace(good, limits=replace(good.limits, limit_as_bytes=1152 * 1024**2)),
           replace(good, ownership=replace(good.ownership, leader_start_time_ticks=0))]
    bad.append(replace(good, pre_stop_ownership=replace(good.ownership, leader_start_time_ticks=901)))
    bad += [replace(good, preflight=replace(good.preflight, cgroup_fs_type=fs))
            for fs in ("cgroup2", "tmpfs", "", None)]
    bad += [replace(good, ownership=replace(good.ownership, control_group=path))
            for path in ("/user.slice/user-999999.slice/user@999999.service/app.slice/qit-stage1a.service",
                         f"/user.slice/user-{good.identity.uid}.slice/foreign.service/app.slice/qit-stage1a.service")]
    for snapshot in bad:
        with pytest.raises(ContractBlocked):
            validate_before_stop(snapshot)
    from qit_solver.p6_s5_linux_host_adapter import validate_strict_cgroup_control_group
    assert validate_strict_cgroup_control_group(good.ownership.control_group, good.identity.uid)
    for field in ("leader_pid", "leader_pgid", "leader_session_id"):
        with pytest.raises(DualChannelObserverConfigError):
            replace(good.ownership, **{field: 0})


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
    barrier = valid_barrier()
    lock = barrier.ownership
    files = {name: name.encode() for name in REQUIRED_ARTIFACTS}
    files["ownership_lock.env"] = ("\n".join((
        "EVIDENCE_CLASS=MOCK_ONLY", f"OPERATION_ID={barrier.identity.operation_id}",
        f"UNIT_NAME={lock.unit_name}", f"UID={lock.uid}", f"INVOCATION_ID={lock.invocation_id}",
        f"CONTROL_GROUP={lock.control_group}", f"LEADER_PID={lock.leader_pid}",
        f"LEADER_PGID={lock.leader_pgid}", f"LEADER_SID={lock.leader_session_id}",
        f"LEADER_STARTTIME_TICKS={lock.leader_start_time_ticks}")) + "\n").encode()
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    manifest = EvidenceManifest(barrier.identity, lock.invocation_id, "MOCK_ONLY", hashes, True, True)
    claim = {"version": 1, "operation_id": barrier.identity.operation_id,
             "unit_name": barrier.identity.unit_name, "uid": barrier.identity.uid,
             "state": "CLAIMED_NO_RETRY"}
    validate_evidence_manifest(manifest, files, lock, claim, barrier.identity)
    for bad in (replace(manifest, evidence_class="REAL_HOST"),
                replace(manifest, write_complete=False), replace(manifest, close_complete=False),
                replace(manifest, invocation_id="foreign")):
        with pytest.raises(ContractBlocked):
            validate_evidence_manifest(bad, files, lock, claim, barrier.identity)
    foreign = OperationIdentity("op-other", barrier.identity.unit_name, barrier.identity.uid)
    for bad_manifest, bad_claim, expected in (
        (replace(manifest, identity=foreign), claim, barrier.identity),
        (manifest, {**claim, "operation_id": "op-other"}, barrier.identity),
        (manifest, claim, foreign),
    ):
        with pytest.raises(ContractBlocked):
            validate_evidence_manifest(bad_manifest, files, lock, bad_claim, expected)
    wrong_files = dict(files)
    wrong_files["ownership_lock.env"] = files["ownership_lock.env"].replace(b"OPERATION_ID=op1", b"OPERATION_ID=op2")
    wrong_manifest = replace(manifest, artifacts_sha256={**hashes, "ownership_lock.env": hashlib.sha256(wrong_files["ownership_lock.env"]).hexdigest()})
    with pytest.raises(ContractBlocked):
        validate_evidence_manifest(wrong_manifest, wrong_files, lock, claim, barrier.identity)
    tampered = dict(files)
    tampered["dbus_events.jsonl"] = b"tampered"
    with pytest.raises(ContractBlocked):
        validate_evidence_manifest(manifest, tampered, lock, claim, barrier.identity)
