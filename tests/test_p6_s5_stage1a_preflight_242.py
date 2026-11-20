"""Issue #242: fake-only host readiness and ledger path negatives."""
from dataclasses import replace
import json
import os
import stat

import pytest

from qit_solver.p6_s5_stage1a_contract import ContractBlocked, GlobalOperationLedger, OperationIdentity
import qit_solver.p6_s5_stage1a_contract as ledger_module
from qit_solver.p6_s5_stage1a_real_host_ops import (
    HostPreflightSnapshot, HumanOperationApproval, Stage1ARealHostOps,
    evaluate_host_preflight,
)


class FakeRunner:
    mock_only = True
    def run(self, argv):
        raise AssertionError("commands are forbidden")


class FakeProvider:
    mock_only = True
    def __init__(self, snapshot, error=None, close_error=None):
        self.snapshot, self.error, self.close_error = snapshot, error, close_error
        self.closed = False
    def read_snapshot(self, identity):
        if self.error:
            raise self.error
        return self.snapshot
    def close(self):
        self.closed = True
        if self.close_error:
            raise self.close_error


def fixture():
    identity = OperationIdentity("op242", "qit-stage1a-242.service", 1000)
    snapshot = HostPreflightSnapshot(identity, 1000, True, 1000, True, True,
                                    frozenset({"memory", "pids"}), frozenset({"memory", "pids"}),
                                    "not-found", (), True, True, True, True, True, True)
    approval = HumanOperationApproval("human242", identity.operation_id, identity.unit_name,
                                      identity.uid, 20, True)
    ops = Stage1ARealHostOps(runner=FakeRunner(), enabled=True, approval=approval,
                             uid_fn=lambda: 1000, monotonic_fn=lambda: 10)
    return identity, snapshot, ops


def test_good_fake_still_never_live_ready():
    identity, snapshot, ops = fixture()
    provider = FakeProvider(snapshot)
    result = ops.readonly_snapshot_preflight(identity, provider)
    assert (result.status, result.detail, result.evidence_class) == (
        "PREFLIGHT_PARTIAL_READONLY", "NOT_READY_FOR_LIVE", "REAL_OS_UNVERIFIED")
    assert provider.closed


@pytest.mark.parametrize("change", [
    {"manager_uid": 0}, {"manager_running": False}, {"bus_uid": 1001},
    {"bus_available": False}, {"cgroup_v2": False},
    {"root_controllers": frozenset({"memory"})},
    {"delegated_controllers": frozenset({"memory"})},
    {"target_load_state": "loaded"}, {"conflicting_units": ("qit-stage1a-other.service",)},
    {"ledger_trusted": False}, {"limits_match_profile": False},
    {"stop_observation_available": False}, {"dbus_observation_available": False},
    {"cgroup_observation_available": False}, {"metrics_available": False},
    {"read_error": "EOF"}, {"read_error": "ENOENT"}, {"read_error": "TIMEOUT"},
    {"identity": OperationIdentity("other", "qit-stage1a-242.service", 1000)},
])
def test_each_missing_fact_aborts(change):
    identity, snapshot, ops = fixture()
    provider = FakeProvider(replace(snapshot, **change))
    assert ops.readonly_snapshot_preflight(identity, provider).status == "ABORT"
    assert provider.closed


def test_root_and_provider_errors_abort():
    identity, snapshot, ops = fixture()
    assert evaluate_host_preflight(replace(snapshot, identity=OperationIdentity("op", "qit.service", 0)),
                                   OperationIdentity("op", "qit.service", 0)).status == "ABORT"
    for error, close_error in ((EOFError(), None), (TimeoutError(), None), (None, OSError())):
        provider = FakeProvider(snapshot, error, close_error)
        assert ops.readonly_snapshot_preflight(identity, provider).status == "ABORT"
        assert provider.closed


def test_ledger_ancestor_and_symlink_fail_closed(tmp_path):
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    root = private / "ledger"
    root.mkdir(mode=0o700)
    item = GlobalOperationLedger(root, os.getuid(), canonical_root=root)
    item.bootstrap_for_mock_test()
    private.chmod(0o777)
    with pytest.raises(ContractBlocked):
        item.inspect()
    private.chmod(0o700)
    link = private / "link"
    link.symlink_to(root, target_is_directory=True)
    with pytest.raises(OSError):
        GlobalOperationLedger(link, os.getuid(), canonical_root=link).inspect()
    (root / "stage1a-once.json").symlink_to(private / "missing")
    with pytest.raises(OSError):
        item.inspect()


@pytest.mark.parametrize("approval_change", [
    {"uid": 1001}, {"operation_id": "other"}, {"unit_name": "other.service"},
    {"expires_monotonic": 10}, {"expires_monotonic": 71},
    {"explicit_real_host_approval": False},
])
def test_mock_authorization_rejects_mismatch_before_provider(approval_change):
    identity, snapshot, ops = fixture()
    ops.approval = replace(ops.approval, **approval_change)
    provider = FakeProvider(snapshot)
    with pytest.raises(Exception, match="NO_MUTATION"):
        ops.readonly_snapshot_preflight(identity, provider)
    assert not provider.closed


def test_mock_uid_and_provider_close_fail_closed():
    identity, snapshot, ops = fixture()
    ops._uid_fn = lambda: 1001
    with pytest.raises(Exception, match="NO_MUTATION"):
        ops.readonly_snapshot_preflight(identity, FakeProvider(snapshot))
    _, _, ops = fixture()
    provider = FakeProvider(snapshot, close_error=OSError("fake close"))
    result = ops.readonly_snapshot_preflight(identity, provider)
    assert (result.status, result.detail) == ("ABORT", "PREFLIGHT_ERROR:CLOSE")
    assert provider.closed


def ledger(tmp_path):
    root = tmp_path / "ledger"
    root.mkdir(mode=0o700)
    item = GlobalOperationLedger(root, os.getuid(), canonical_root=root)
    item.bootstrap_for_mock_test()
    return item


@pytest.mark.parametrize("name,content", [
    (".stage1a-ledger-v1", None), (".stage1a-ledger-v1", b"corrupt"),
    ("stage1a-once.json", b"{"),
    ("stage1a-once.json", b'{"version":1}'),
    ("stage1a-once.json", json.dumps({"version": 1, "operation_id": "old",
      "unit_name": "old.service", "uid": 1000, "state": "STALE"}).encode()),
])
def test_missing_corrupt_or_stale_ledger_blocks(tmp_path, name, content):
    item = ledger(tmp_path)
    target = item.root / name
    if content is None:
        target.unlink()
    else:
        target.write_bytes(content)
    with pytest.raises(ContractBlocked):
        item.inspect()


def test_missing_root_root_mode_file_mode_and_path_guards(tmp_path):
    root = tmp_path / "missing"
    item = GlobalOperationLedger(root, os.getuid(), canonical_root=root)
    with pytest.raises(FileNotFoundError):
        item.inspect()
    item = ledger(tmp_path)
    for mode in (0o755, 0o770):
        item.root.chmod(mode)
        with pytest.raises(ContractBlocked):
            item.inspect()
    item.root.chmod(0o700)
    (item.root / ".stage1a-ledger-v1").chmod(0o644)
    with pytest.raises(ContractBlocked):
        item.inspect()
    for bad in (tmp_path / ".." / "other", tmp_path / "wrong"):
        with pytest.raises(ContractBlocked):
            GlobalOperationLedger(item.root, os.getuid(), canonical_root=bad)


def test_home_symlink_and_writable_parents(tmp_path):
    private = tmp_path / "home"
    private.mkdir(mode=0o700)
    root = private / "ledger"
    root.mkdir(mode=0o700)
    link = tmp_path / "home-link"
    link.symlink_to(private, target_is_directory=True)
    with pytest.raises(OSError):
        GlobalOperationLedger(link / "ledger", os.getuid(), canonical_root=link / "ledger").inspect()
    item = GlobalOperationLedger(root, os.getuid(), canonical_root=root)
    item.bootstrap_for_mock_test()
    for mode in (0o770, 0o777):
        private.chmod(mode)
        with pytest.raises(ContractBlocked):
            item.inspect()
    private.chmod(0o700)


def test_wrong_owner_and_fd_failure_close_before_claim(tmp_path, monkeypatch):
    item = ledger(tmp_path)
    real_fstat, real_close = ledger_module.os.fstat, ledger_module.os.close
    closed = []
    def close(fd):
        closed.append(fd)
        return real_close(fd)
    monkeypatch.setattr(ledger_module.os, "close", close)
    def wrong_owner(fd):
        meta = real_fstat(fd)
        if os.path.samefile(f"/proc/self/fd/{fd}", item.root):
            values = list(meta)
            values[stat.ST_UID] = os.getuid() + 1
            return os.stat_result(values)
        return meta
    monkeypatch.setattr(ledger_module.os, "fstat", wrong_owner)
    with pytest.raises(ContractBlocked):
        item.claim_once_for_mock_test(OperationIdentity("op", "qit.service", os.getuid()))
    assert closed and not (item.root / "stage1a-once.json").exists()
    monkeypatch.setattr(ledger_module.os, "fstat", lambda fd: (_ for _ in ()).throw(OSError("fake fstat")))
    closed.clear()
    with pytest.raises(OSError, match="fake fstat"):
        item.inspect()
    assert closed


def test_sticky_root_owned_parent_allowed_in_mock(tmp_path, monkeypatch):
    item = ledger(tmp_path)
    real_fstat = ledger_module.os.fstat
    def sticky_parent(fd):
        meta = real_fstat(fd)
        if os.path.samefile(f"/proc/self/fd/{fd}", tmp_path):
            values = list(meta)
            values[stat.ST_UID] = 0
            values[stat.ST_MODE] = stat.S_IFDIR | 0o1777
            return os.stat_result(values)
        return meta
    monkeypatch.setattr(ledger_module.os, "fstat", sticky_parent)
    with pytest.raises(ContractBlocked, match="claim absent"):
        item.inspect()


def test_open_and_close_faults_do_not_create_claim(tmp_path, monkeypatch):
    item = ledger(tmp_path)
    identity = OperationIdentity("op", "qit.service", os.getuid())
    real_open, real_close = ledger_module.os.open, ledger_module.os.close
    def bad_open(path, *args, **kwargs):
        if path == item.root.name:
            raise OSError("fake open")
        return real_open(path, *args, **kwargs)
    monkeypatch.setattr(ledger_module.os, "open", bad_open)
    with pytest.raises(OSError, match="fake open"):
        item.claim_once_for_mock_test(identity)
    monkeypatch.setattr(ledger_module.os, "open", real_open)
    def bad_close(fd):
        real_close(fd)
        raise OSError("fake close")
    monkeypatch.setattr(ledger_module.os, "close", bad_close)
    with pytest.raises(OSError, match="fake close"):
        item.claim_once_for_mock_test(identity)
    assert not (item.root / "stage1a-once.json").exists()
