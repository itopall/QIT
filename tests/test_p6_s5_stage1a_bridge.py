"""Processless end-to-end claim, harness and dual-channel observer tests."""
import os
import socket
import subprocess
from pathlib import Path

import pytest

from qit_solver.p6_s5_stage1a_contract import GlobalOperationLedger, OperationIdentity
from qit_solver.p6_s5_stage1a_coordinator import HarnessMockBridge, Stage1ACoordinator
from test_p6_s5_stage1a_harness import (
    SYNTH_UNIT, FakeDbusWireClient, FakeLinuxSyscallOps, FakeMonotonicClock,
    FakeStage1AHostOps, _build_harness, _make_approval, _make_proc_stat,
)


@pytest.fixture(autouse=True)
def no_real_process_bus_or_signal(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("NO_REAL_RUN")

    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(os, "kill", forbidden)
    monkeypatch.setattr(os, "killpg", forbidden)


def _run(tmp_path, *, host=None, syscall=None, wire=None, clock=None):
    clock = clock or FakeMonotonicClock()
    host = host or FakeStage1AHostOps()
    syscall = syscall or FakeLinuxSyscallOps(clock)
    wire = wire or FakeDbusWireClient(clock)
    harness, _, _, _ = _build_harness(tmp_path, host_ops=host, syscall_ops=syscall,
                                      dbus_wire_client=wire, clock=clock)
    root = tmp_path / "ledger"
    root.mkdir(mode=0o700)
    ledger = GlobalOperationLedger(root, os.getuid(), canonical_root=root)
    ledger.bootstrap_for_mock_test()
    identity = OperationIdentity(_make_approval().operation_id, SYNTH_UNIT, os.getuid())
    # Synthetic UID follows the test user's UID in the harness fixtures.
    if identity.uid != _make_approval().expected_uid:
        pytest.skip("synthetic fixture requires UID 1000")
    bridge = HarnessMockBridge(harness, Path(harness.config.evidence_dir))
    result = Stage1ACoordinator(backend=bridge, ledger=ledger, enabled=True).run_mock(identity)
    return result, host, syscall, wire, ledger


def test_integrated_success_and_single_lifecycle(tmp_path):
    result, host, syscall, wire, ledger = _run(tmp_path)
    assert result.status == "MOCK_DUAL_CHANNEL_VERIFIED"
    assert result.slot_release == "NO_SLOT_RELEASE"
    assert len(host.create_calls) == len(wire.stop_unit_calls) == 1
    assert syscall.fd_opened and syscall.fd_closed
    assert ledger.inspect()["operation_id"] == _make_approval().operation_id


def test_integrated_written_hash_detects_post_write_tamper(tmp_path):
    from qit_solver.p6_s5_stage1a_harness import Stage1AEvidenceWriter

    class TamperingWriter(Stage1AEvidenceWriter):
        def close(self):
            super().close()
            target = self.evidence_dir / "dbus_events.jsonl"
            if target.exists():
                target.write_text("tampered\n")

    clock = FakeMonotonicClock()
    harness, host, syscall, wire = _build_harness(tmp_path, clock=clock,
        evidence_writer=TamperingWriter(tmp_path / "stage1a_evid"))
    root = tmp_path / "ledger"
    root.mkdir(mode=0o700)
    ledger = GlobalOperationLedger(root, os.getuid(), canonical_root=root)
    ledger.bootstrap_for_mock_test()
    identity = OperationIdentity(_make_approval().operation_id, SYNTH_UNIT, os.getuid())
    if identity.uid != _make_approval().expected_uid:
        pytest.skip("synthetic fixture requires UID 1000")
    bridge = HarnessMockBridge(harness, tmp_path / "stage1a_evid")
    result = Stage1ACoordinator(backend=bridge, ledger=ledger, enabled=True).run_mock(identity)
    assert result.status == "UNKNOWN" and "evidence changed" in result.detail
    assert len(host.create_calls) == len(wire.stop_unit_calls) == 1


@pytest.mark.parametrize("fault", ["ready", "job", "gc", "reuse", "invocation", "timeout"])
def test_integrated_fail_closed(tmp_path, fault):
    clock = FakeMonotonicClock()
    host = FakeStage1AHostOps()
    syscall = FakeLinuxSyscallOps(clock)
    wire = FakeDbusWireClient(clock)
    if fault == "ready":
        wire._fail_ping = True
    elif fault == "job":
        wire._include_job_removed = False
    elif fault == "gc":
        syscall._post_cgroup_bytes = b""
    elif fault == "reuse":
        syscall._pre_proc_stat_text = _make_proc_stat(starttime=987655)
    elif fault == "invocation":
        wire._snapshot_post_invocation = bytes.fromhex("f" * 32)
        wire._use_terminal_snapshot_path = True
    else:
        original_call = wire.call_method

        def late_stop(**kwargs):
            if kwargs.get("member") == "StopUnit":
                clock.now += 7.0
            return original_call(**kwargs)

        wire.call_method = late_stop
    result, host, syscall, wire, _ = _run(tmp_path, host=host, syscall=syscall, wire=wire, clock=clock)
    assert result.status == "UNKNOWN" and result.unit_may_exist
    assert result.slot_release == "NO_SLOT_RELEASE"
    assert len(host.create_calls) == 1
    assert len(wire.stop_unit_calls) <= 1
