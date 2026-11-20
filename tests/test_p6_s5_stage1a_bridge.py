"""Processless end-to-end claim, harness and dual-channel observer tests."""
import os
import socket
import subprocess
from pathlib import Path

import pytest

from qit_solver.p6_s5_stage1a_contract import GlobalOperationLedger, OperationIdentity
from qit_solver.p6_s5_stage1a_coordinator import HarnessMockBridge, Stage1ACoordinator
from qit_solver.p6_s5_stage1a_harness import Stage1AEvidenceWriter
from test_p6_s5_stage1a_harness import (
    SYNTH_UNIT, SYNTH_INVOCATION_BYTES, FakeDbusWireClient, FakeLinuxSyscallOps, FakeMonotonicClock,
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


def _run(tmp_path, *, host=None, syscall=None, wire=None, clock=None, writer=None,
         bridge_type=HarnessMockBridge):
    clock = clock or FakeMonotonicClock()
    host = host or FakeStage1AHostOps()
    syscall = syscall or FakeLinuxSyscallOps(clock)
    wire = wire or FakeDbusWireClient(clock)
    harness, _, _, _ = _build_harness(tmp_path, host_ops=host, syscall_ops=syscall,
                                      dbus_wire_client=wire, clock=clock,
                                      evidence_writer=writer)
    root = tmp_path / "ledger"
    root.mkdir(mode=0o700)
    ledger = GlobalOperationLedger(root, os.getuid(), canonical_root=root)
    ledger.bootstrap_for_mock_test()
    identity = OperationIdentity(_make_approval().operation_id, SYNTH_UNIT, os.getuid())
    assert identity.uid == _make_approval().expected_uid
    bridge = bridge_type(harness, Path(harness.config.evidence_dir))
    result = Stage1ACoordinator(backend=bridge, ledger=ledger, enabled=True).run_mock(identity)
    return result, host, syscall, wire, ledger


def test_integrated_success_and_single_lifecycle(tmp_path):
    result, host, syscall, wire, ledger = _run(tmp_path)
    assert result.status == "MOCK_DUAL_CHANNEL_VERIFIED"
    assert result.slot_release == "NO_SLOT_RELEASE"
    assert len(host.create_calls) == len(wire.stop_unit_calls) == 1
    assert syscall.fd_opened and syscall.fd_closed
    assert ledger.inspect()["operation_id"] == _make_approval().operation_id


def test_integrated_bridge_close_failure_overrides_verified_result(tmp_path):
    class CloseFailBridge(HarnessMockBridge):
        def close(self):
            raise OSError("mock bridge close failure")

    result, host, _, wire, _ = _run(tmp_path, bridge_type=CloseFailBridge)
    assert result.status == "UNKNOWN" and "CLOSE_FAILED" in result.detail
    assert result.unit_may_exist and result.slot_release == "NO_SLOT_RELEASE"
    assert len(host.create_calls) == len(wire.stop_unit_calls) == 1


def test_integrated_written_hash_detects_post_write_tamper(tmp_path):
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
    assert identity.uid == _make_approval().expected_uid
    bridge = HarnessMockBridge(harness, tmp_path / "stage1a_evid")
    result = Stage1ACoordinator(backend=bridge, ledger=ledger, enabled=True).run_mock(identity)
    assert result.status == "UNKNOWN" and "evidence changed" in result.detail
    assert len(host.create_calls) == len(wire.stop_unit_calls) == 1


@pytest.mark.parametrize("fault", ["ready", "job", "gc", "reuse", "invocation", "timeout",
                                   "leader_alive", "invocation_pre", "invocation_post",
                                   "terminal_active", "terminal_sub", "terminal_result",
                                   "writer_write", "writer_close"])
def test_integrated_fail_closed(tmp_path, fault):
    clock = FakeMonotonicClock()
    host = FakeStage1AHostOps()
    syscall = FakeLinuxSyscallOps(clock)
    wire = FakeDbusWireClient(clock)
    writer = None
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
    elif fault == "leader_alive":
        syscall._post_proc_stat_text = _make_proc_stat()
    elif fault in ("invocation_pre", "invocation_post", "terminal_active", "terminal_sub", "terminal_result"):
        wire._use_terminal_snapshot_path = True
        original_call = wire.call_method

        def altered_snapshot(**kwargs):
            response = original_call(**kwargs)
            if kwargs.get("member") == "Get" and fault == "invocation_post":
                return (("ay", bytes.fromhex("f" * 32)),)
            if kwargs.get("member") == "GetAll" and response:
                props = dict(response[0])
                if kwargs.get("body") == ("org.freedesktop.systemd1.Unit",):
                    if fault == "invocation_pre":
                        props["InvocationID"] = ("ay", bytes.fromhex("f" * 32))
                    if fault == "terminal_active":
                        props["ActiveState"] = ("s", "active")
                    if fault == "terminal_sub":
                        props["SubState"] = ("s", "running")
                if fault == "terminal_result" and kwargs.get("body") == ("org.freedesktop.systemd1.Service",):
                    props["Result"] = ("s", "failed")
                return (props,)
            return response

        wire.call_method = altered_snapshot
    elif fault in ("writer_write", "writer_close"):
        class FaultWriter(Stage1AEvidenceWriter):
            def write_text(self, filename, content):
                if fault == "writer_write" and filename == "cgroup_events_post.txt":
                    raise OSError("mock evidence write failure")
                return super().write_text(filename, content)

            def close(self):
                super().close()
                if fault == "writer_close":
                    raise OSError("mock evidence close failure")

        writer = FaultWriter(tmp_path / "stage1a_evid")
    else:
        original_call = wire.call_method

        def late_stop(**kwargs):
            if kwargs.get("member") == "StopUnit":
                clock.now += 7.0
            return original_call(**kwargs)

        wire.call_method = late_stop
    result, host, syscall, wire, _ = _run(tmp_path, host=host, syscall=syscall,
                                          wire=wire, clock=clock, writer=writer)
    assert result.status == "UNKNOWN" and result.unit_may_exist
    assert result.slot_release == "NO_SLOT_RELEASE"
    assert len(host.create_calls) == 1
    assert len(wire.stop_unit_calls) <= 1
