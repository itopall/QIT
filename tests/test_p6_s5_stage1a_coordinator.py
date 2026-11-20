"""Processless and networkless coordinator tests."""
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from threading import Barrier

import pytest

from qit_solver.p6_s5_stage1a_contract import (
    CompletionSnapshot, EvidenceManifest, GlobalOperationLedger, REQUIRED_ARTIFACTS,
)
from qit_solver.p6_s5_stage1a_coordinator import Stage1ACoordinator
from qit_solver.p6_s5_stage1a_harness import Stage1AEvidenceWriter
from qit_solver.p6_s5_stage1a_real_host_ops import Stage1ARealHostOps
from test_p6_s5_stage1a_contract import valid_barrier


class FakeBackend:
    mock_only = True

    def __init__(self, barrier, *, fail=None, evidence_dir=None, writer_factory=Stage1AEvidenceWriter):
        self.snapshot = barrier
        self.fail = fail
        self.calls = []
        self.evidence_dir = evidence_dir
        self.writer_factory = writer_factory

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

    def evidence(self, snapshot):
        self._step("evidence")
        if self.evidence_dir is None:
            raise OSError("EVIDENCE_ABSENT")
        lock = snapshot.ownership
        writer = self.writer_factory(self.evidence_dir)
        artifacts = {name: name.encode() for name in REQUIRED_ARTIFACTS}
        artifacts["ownership_lock.env"] = ("\n".join((
            "EVIDENCE_CLASS=MOCK_ONLY", f"OPERATION_ID={snapshot.identity.operation_id}",
            f"UNIT_NAME={lock.unit_name}", f"UID={lock.uid}",
            f"INVOCATION_ID={lock.invocation_id}", f"CONTROL_GROUP={lock.control_group}",
            f"LEADER_PID={lock.leader_pid}", f"LEADER_PGID={lock.leader_pgid}",
            f"LEADER_SID={lock.leader_session_id}",
            f"LEADER_STARTTIME_TICKS={lock.leader_start_time_ticks}")) + "\n").encode()
        try:
            for name, data in artifacts.items():
                writer.write_text(name, data.decode())
        finally:
            writer.close()
        files = {name: (self.evidence_dir / name).read_bytes() for name in artifacts}
        manifest = EvidenceManifest(snapshot.identity, lock.invocation_id, "MOCK_ONLY",
                                    {name: hashlib.sha256(data).hexdigest() for name, data in files.items()},
                                    True, True)
        return manifest, files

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
    first = FakeBackend(barrier, evidence_dir=tmp_path / "evidence-a")
    result = Stage1ACoordinator(backend=first, ledger=item, enabled=True).run_mock(barrier.identity)
    assert result.status == "MOCK_CONTRACT_VERIFIED"
    assert result.detail == "CONTRACT_ONLY_NOT_INTEGRATED"
    assert result.slot_release == "NO_SLOT_RELEASE"
    assert first.calls == ["preflight", "launch", "barrier", "stop", "completion", "evidence", "close"]
    second = FakeBackend(barrier, evidence_dir=tmp_path / "evidence-b")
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


@pytest.mark.parametrize("fail", ["launch", "barrier", "stop", "completion", "evidence", "close"])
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


@pytest.mark.parametrize("mutation", ["missing", "hash", "operation", "uid", "invocation", "write", "close"])
def test_evidence_failure_never_releases(tmp_path, mutation):
    barrier = valid_barrier()
    backend = FakeBackend(barrier, evidence_dir=tmp_path / "evidence")
    original = backend.evidence

    def altered(snapshot):
        manifest, files = original(snapshot)
        files = dict(files)
        if mutation == "missing":
            files.pop("dbus_events.jsonl")
        elif mutation == "hash":
            files["dbus_events.jsonl"] = b"tampered"
        elif mutation == "operation":
            manifest = replace(manifest, identity=replace(manifest.identity, operation_id="other"))
        elif mutation == "uid":
            manifest = replace(manifest, identity=replace(manifest.identity, uid=manifest.identity.uid + 1))
        elif mutation == "invocation":
            manifest = replace(manifest, invocation_id="other")
        elif mutation == "write":
            manifest = replace(manifest, write_complete=False)
        else:
            manifest = replace(manifest, close_complete=False)
        return manifest, files

    backend.evidence = altered
    result = Stage1ACoordinator(backend=backend, ledger=ledger(tmp_path), enabled=True).run_mock(barrier.identity)
    assert result.status == "UNKNOWN" and result.slot_release == "NO_SLOT_RELEASE"


def test_evidence_dir_change_and_retry_do_not_bypass_claim(tmp_path):
    barrier = valid_barrier()
    item = ledger(tmp_path)
    first = Stage1ACoordinator(backend=FakeBackend(barrier, evidence_dir=tmp_path / "first"),
                               ledger=item, enabled=True)
    assert first.run_mock(barrier.identity).status == "MOCK_CONTRACT_VERIFIED"
    assert first.run_mock(barrier.identity).status == "ABORT"
    second = Stage1ACoordinator(backend=FakeBackend(barrier, evidence_dir=tmp_path / "second"),
                                ledger=item, enabled=True)
    assert second.run_mock(barrier.identity).status == "ABORT"
    assert not (tmp_path / "second").exists()


@pytest.mark.parametrize("fault", ["write", "read", "close"])
def test_writer_fault_closes_fd_and_blocks_contract(tmp_path, monkeypatch, fault):
    barrier = valid_barrier()
    captured = []

    class FailingEvidenceWriter(Stage1AEvidenceWriter):
        def write_text(self, filename, content):
            result = super().write_text(filename, content)
            if fault == "write":
                raise OSError("injected write failure")
            return result

        def close(self):
            if self._dir_fd is not None:
                captured.append(self._dir_fd)
            super().close()
            if fault == "close":
                raise OSError("injected close failure")

    if fault == "read":
        from pathlib import Path
        original_read = Path.read_bytes

        def failing_read(path):
            if path.name == "dbus_events.jsonl":
                raise OSError("injected read failure")
            return original_read(path)

        monkeypatch.setattr(Path, "read_bytes", failing_read)
    backend = FakeBackend(barrier, evidence_dir=tmp_path / "fault-evidence",
                          writer_factory=FailingEvidenceWriter)
    result = Stage1ACoordinator(backend=backend, ledger=ledger(tmp_path), enabled=True).run_mock(barrier.identity)
    assert result.status == "UNKNOWN" and result.slot_release == "NO_SLOT_RELEASE"
    assert captured and backend.calls[-1] == "close"
    for fd in captured:
        with pytest.raises(OSError):
            os.fstat(fd)


def test_concurrent_coordinators_only_one_launches(tmp_path):
    identity = valid_barrier().identity
    item = ledger(tmp_path)
    ready = Barrier(2)

    class RacingBackend(FakeBackend):
        def preflight(self, identity):
            result = super().preflight(identity)
            ready.wait(timeout=5)
            return result

    backends = [RacingBackend(valid_barrier(), evidence_dir=tmp_path / f"evidence-{n}")
                for n in range(2)]
    coordinators = [Stage1ACoordinator(backend=backend, ledger=item, enabled=True)
                    for backend in backends]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda coordinator: coordinator.run_mock(identity), coordinators))
    assert sorted(result.status for result in results) == ["ABORT", "MOCK_CONTRACT_VERIFIED"]
    assert sum("launch" in backend.calls for backend in backends) == 1
    assert sum("stop" in backend.calls for backend in backends) == 1
