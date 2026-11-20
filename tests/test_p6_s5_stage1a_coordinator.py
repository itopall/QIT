"""Processless and networkless coordinator tests."""
from dataclasses import replace
import os

import pytest

from qit_solver.p6_s5_stage1a_contract import CompletionSnapshot, GlobalOperationLedger
from qit_solver.p6_s5_stage1a_coordinator import Stage1ACoordinator
from qit_solver.p6_s5_stage1a_real_host_ops import Stage1ARealHostOps
from test_p6_s5_stage1a_contract import valid_barrier


class FakeBackend:
    mock_only = True

    def __init__(self, barrier, *, fail=None):
        self.snapshot = barrier
        self.fail = fail
        self.calls = []

    def _step(self, name):
        self.calls.append(name)
        if self.fail == name:
            raise OSError(name)

    def preflight(self, identity):
        self._step("preflight")
        return True

    def launch_once(self, identity):
        self._step("launch")

    def barrier(self, identity):
        self._step("barrier")
        return self.snapshot

    def stop_once(self, snapshot):
        self._step("stop")

    def completion(self, snapshot):
        self._step("completion")
        return CompletionSnapshot(5.0, True, True, True, "inv-1", "inv-1", True)

    def close(self):
        self._step("close")


def ledger(tmp_path):
    root = tmp_path / "ledger"
    root.mkdir(mode=0o700)
    item = GlobalOperationLedger(root, os.getuid(), canonical_root=root)
    item.bootstrap_for_mock_test()
    return item


def test_fixed_root_is_independent_of_evidence(tmp_path, monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr("qit_solver.p6_s5_stage1a_real_host_ops.pwd.getpwuid",
                        lambda uid: SimpleNamespace(pw_dir=str(tmp_path)))
    item = Stage1ARealHostOps.fixed_ledger(os.getuid())
    assert item.root == tmp_path / ".local/state/qit/stage1a-once"
    assert not item.root.exists()


def test_success_and_cross_instance_single_claim(tmp_path):
    barrier = valid_barrier()
    item = ledger(tmp_path)
    first = FakeBackend(barrier)
    result = Stage1ACoordinator(backend=first, ledger=item, enabled=True).run_mock(barrier.identity)
    assert result.status == "MOCK_CLEANUP_VERIFIED"
    assert result.slot_release == "MOCK_SLOT_RELEASE"
    assert first.calls == ["preflight", "launch", "barrier", "stop", "completion", "close"]
    second = FakeBackend(barrier)
    result = Stage1ACoordinator(backend=second, ledger=item, enabled=True).run_mock(barrier.identity)
    assert result.status == "ABORT" and second.calls == ["preflight", "close"]


def test_inert_and_preflight_failure_do_not_claim(tmp_path):
    barrier = valid_barrier()
    item = ledger(tmp_path)
    fake = FakeBackend(barrier)
    assert Stage1ACoordinator(backend=fake, ledger=item).run_mock(barrier.identity).detail == "NO_MUTATION"
    assert fake.calls == []
    fake.mock_only = False
    assert Stage1ACoordinator(backend=fake, ledger=item, enabled=True).run_mock(barrier.identity).detail == "NO_MUTATION"
    assert fake.calls == []
    failed = FakeBackend(barrier, fail="preflight")
    assert Stage1ACoordinator(backend=failed, ledger=item, enabled=True).run_mock(barrier.identity).status == "ABORT"
    assert item.root.joinpath("stage1a-once.json").exists() is False


@pytest.mark.parametrize("fail", ["launch", "barrier", "stop", "completion", "close"])
def test_failure_after_claim_requires_operator(tmp_path, fail):
    barrier = valid_barrier()
    backend = FakeBackend(barrier, fail=fail)
    result = Stage1ACoordinator(backend=backend, ledger=ledger(tmp_path), enabled=True).run_mock(barrier.identity)
    assert result.status == "UNKNOWN" and result.unit_may_exist
    assert result.slot_release == "NO_SLOT_RELEASE"


@pytest.mark.parametrize("change", [
    lambda b: replace(b, dbus_ready=False),
    lambda b: replace(b, initial_populated=0),
    lambda b: replace(b, pre_stop_ownership=replace(b.ownership, leader_start_time_ticks=901)),
    lambda b: replace(b, identity=replace(b.identity, operation_id="other")),
    lambda b: replace(b, ownership=replace(b.ownership, invocation_id="other")),
])
def test_barrier_drift_never_stops(tmp_path, change):
    barrier = valid_barrier()
    backend = FakeBackend(change(barrier))
    result = Stage1ACoordinator(backend=backend, ledger=ledger(tmp_path), enabled=True).run_mock(barrier.identity)
    assert result.status == "UNKNOWN" and "stop" not in backend.calls


@pytest.mark.parametrize("completion", [
    CompletionSnapshot(5, False, True, True, "inv-1", "inv-1", True, "ENOENT"),
    CompletionSnapshot(5, True, False, True, "inv-1", "inv-1", True),
    CompletionSnapshot(6.1, True, True, True, "inv-1", "inv-1", True),
    CompletionSnapshot(5, True, True, True, "inv-1", "other", True),
])
def test_completion_fail_closed(tmp_path, completion):
    barrier = valid_barrier()
    backend = FakeBackend(barrier)
    backend.completion = lambda snapshot: completion
    result = Stage1ACoordinator(backend=backend, ledger=ledger(tmp_path), enabled=True).run_mock(barrier.identity)
    assert result.status == "UNKNOWN" and result.slot_release == "NO_SLOT_RELEASE"
