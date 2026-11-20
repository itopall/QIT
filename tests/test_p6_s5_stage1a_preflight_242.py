"""Issue #242: fake-only host readiness and ledger path negatives."""
from dataclasses import replace
import os

import pytest

from qit_solver.p6_s5_stage1a_contract import ContractBlocked, GlobalOperationLedger, OperationIdentity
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
