"""P6/S5/S2-o: Opt-in `systemd --user` D-Bus taşıyıcısı için saf mock ve statik testler.

Bu test paketi:
- `autouse=True` koruyucu fixture ile gerçek süreç, OS sinyali, `os.open`, `os.fstat`,
  `os.pread`, `os.close`, `select.poll`, D-Bus modül içe aktarmaları (`jeepney`, `dbus` vb.),
  ağ soketi ve HTTP çağrılarını anında engeller.
- `OptInSystemdUserDbusTransport` sınıfını yalnızca sahte `DbusSessionWireClient` üzerinden
  doğrular (`Subscribe`, `AddMatch`, `Ping` READY bariyeri, `StopUnit`, senkron `JobRemoved`,
  `PropertiesChanged`, `UnitRemoved`, FIFO olay sıralaması, tek deadline ve idempotent temizlik).
- Gerçek Linux / `systemd 249` D-Bus kanıtı DEĞİLDİR (`REAL_OS_UNVERIFIED`).
"""
from __future__ import annotations

import ast
import asyncio
import builtins
import errno
import importlib
import os
from pathlib import Path
import select
import socket
import subprocess
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union
import urllib.request

import pytest

from qit_solver.p6_s5_dual_channel_observer import (
    BLOCKED_CANDIDATE_1152_MIB,
    CANONICAL_PROBLEM_SHA256,
    DEFAULT_RLIMIT_AS_MIB,
    EVENT_JOB_REMOVED,
    EVENT_PROPERTIES_CHANGED,
    EVENT_STREAM_ERROR,
    EVENT_UNIT_REMOVED,
    EVIDENCE_PROVENANCE_MOCK,
    OUTCOME_CLEANUP_VERIFIED_MOCK,
    OUTCOME_STOPPED_FAIL_CLOSED,
    REAL_OS_DUAL_CHANNEL_STATUS,
    REASON_IDENTITY_MISMATCH_ABORT,
    REASON_OBSERVER_NOT_READY,
    REASON_OBSERVER_STREAM_INCOMPLETE,
    REASON_STOP_CALL_FAILED,
    REASON_TERMINAL_STATE_CONFLICT,
    STAGE1A_REAL_HOST_STATUS,
    DualChannelCleanupObserver,
    DualChannelObserverBlockedError,
    DualChannelObserverConfig,
    DualChannelObserverConfigError,
    UnitOwnershipLock,
)
from qit_solver.p6_s5_linux_host_adapter import (
    POLLPRI_MASK,
    FdStatIdentity,
    LinuxHostAdapterConfig,
    LinuxHostDualChannelAdapter,
    LinuxHostSyscallOps,
    RawDbusSignal,
    SingleOperationAuthorization,
)
from qit_solver.p6_s5_systemd_dbus_transport import (
    DBUS_DAEMON_BUS_NAME,
    DBUS_DAEMON_INTERFACE,
    DBUS_DAEMON_PATH,
    DBUS_PEER_INTERFACE,
    DBUS_PROPERTIES_INTERFACE,
    DBUS_TRANSPORT_IMPLEMENTATION_STATUS,
    MSG_TYPE_ERROR,
    MSG_TYPE_SIGNAL,
    REAL_DBUS_TRANSPORT_OS_STATUS,
    REASON_DBUS_DEPENDENCY_INCOMPATIBLE,
    REASON_DBUS_DEPENDENCY_MISSING,
    SYSTEMD_BUS_NAME,
    SYSTEMD_MANAGER_INTERFACE,
    SYSTEMD_MANAGER_PATH,
    SYSTEMD_SERVICE_INTERFACE,
    SYSTEMD_UNIT_INTERFACE,
    DbusSessionWireClient,
    DbusTransportApproval,
    DbusWireMessage,
    JeepneySessionWireClient,
    OptInSystemdUserDbusTransport,
    SystemdUserDbusTransportConfig,
    build_dbus_transport_boundary_summary,
    build_systemd_match_rules,
    decode_systemd_wire_signal,
    systemd_unit_object_path,
)

_FORBIDDEN_DBUS_MODULES = frozenset({
    "dbus",
    "dbus_next",
    "dbus_fast",
    "jeepney",
    "sdbus",
    "pydbus",
    "dasbus",
    "gi",
})


@pytest.fixture(autouse=True)
def _block_real_os_dbus_and_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Gerçek süreç, sinyal, FD, poll, D-Bus kütüphanesi veya ağ çağrısı yapılırsa testi düşür."""

    def _forbid(name: str):
        def _raiser(*args, **kwargs):
            raise AssertionError(f"NO_REAL_RUN ihlali: {name} mock testte çağrılamaz.")
        return _raiser

    real_import = builtins.__import__

    def _guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
        top = name.split(".", 1)[0]
        if top in _FORBIDDEN_DBUS_MODULES:
            raise AssertionError(
                f"NO_REAL_RUN ihlali: D-Bus modülü '{name}' mock testte içe aktarılamaz."
            )
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", _guarded_import)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", _forbid("asyncio.create_subprocess_exec"))
    monkeypatch.setattr(asyncio, "create_subprocess_shell", _forbid("asyncio.create_subprocess_shell"))
    monkeypatch.setattr(subprocess, "Popen", _forbid("subprocess.Popen"))
    monkeypatch.setattr(subprocess, "run", _forbid("subprocess.run"))
    monkeypatch.setattr(os, "open", _forbid("os.open"))
    monkeypatch.setattr(os, "fstat", _forbid("os.fstat"))
    if hasattr(os, "pread"):
        monkeypatch.setattr(os, "pread", _forbid("os.pread"))
    monkeypatch.setattr(os, "close", _forbid("os.close"))
    monkeypatch.setattr(os, "kill", _forbid("os.kill"))
    monkeypatch.setattr(os, "killpg", _forbid("os.killpg"))
    if hasattr(select, "poll"):
        monkeypatch.setattr(select, "poll", _forbid("select.poll"))
    monkeypatch.setattr(socket.socket, "connect", _forbid("socket.socket.connect"))
    monkeypatch.setattr(socket, "create_connection", _forbid("socket.create_connection"))
    monkeypatch.setattr(urllib.request, "urlopen", _forbid("urllib.request.urlopen"))


def _sample_lock() -> UnitOwnershipLock:
    return UnitOwnershipLock(
        unit_name="qit-stage1-noop-20261120T023500Z-11223344.service",
        invocation_id="0812e5202dd74901bccea0fdc0159a80",
        control_group=(
            "/user.slice/user-1000.slice/user@1000.service/app.slice/"
            "qit-stage1-noop-20261120T023500Z-11223344.service"
        ),
        uid=1000,
        leader_pid=8754,
        leader_pgid=8754,
        leader_session_id=8754,
        leader_start_time_ticks=68364,
    )


def _sample_auth(
    lock: Optional[UnitOwnershipLock] = None,
    *,
    operator_approved: bool = True,
) -> SingleOperationAuthorization:
    lk = lock or _sample_lock()
    return SingleOperationAuthorization.from_ownership_lock(
        lk,
        operation_id="stage1a-dbus-mock-001",
        operator_approved=operator_approved,
    )


def _sample_approval(
    auth: Optional[SingleOperationAuthorization] = None,
    *,
    dbus_transport_approved: bool = True,
) -> DbusTransportApproval:
    au = auth or _sample_auth()
    return DbusTransportApproval.from_authorization(
        au,
        approval_id="dbus-approval-mock-001",
        dbus_transport_approved=dbus_transport_approved,
    )


def _transport_config(
    lock: Optional[UnitOwnershipLock] = None,
    *,
    enabled: bool = True,
    allow_real_dbus_io: bool = False,
    operator_approved: bool = True,
    dbus_transport_approved: bool = True,
) -> SystemdUserDbusTransportConfig:
    auth = _sample_auth(lock, operator_approved=operator_approved)
    approval = _sample_approval(auth, dbus_transport_approved=dbus_transport_approved)
    return SystemdUserDbusTransportConfig(
        enabled=enabled,
        allow_real_dbus_io=allow_real_dbus_io,
        authorization=auth,
        dbus_approval=approval,
    )


class _FakeDbusWireClient(DbusSessionWireClient):
    """Saf bellek içi sahte `systemd --user` D-Bus tel istemcisi."""

    def __init__(
        self,
        *,
        connect_error: Optional[Exception] = None,
        fail_member: Optional[str] = None,
        fail_error: Optional[Exception] = None,
        stop_reply_body: Tuple[Any, ...] = ("/org/freedesktop/systemd1/job/77",),
        interleaved_during_stop: Sequence[DbusWireMessage] = (),
        recv_queue: Sequence[Union[DbusWireMessage, Exception, None]] = (),
        close_error: Optional[Exception] = None,
        get_all_replies: Optional[Dict[str, Union[Tuple[Any, ...], Exception]]] = None,
        get_prop_reply: Optional[Union[Tuple[Any, ...], Exception]] = None,
        interleaved_during_get_all: Sequence[DbusWireMessage] = (),
    ) -> None:
        self.connect_error = connect_error
        self.fail_member = fail_member
        self.fail_error = fail_error or RuntimeError("mock dbus call failed")
        self.stop_reply_body = stop_reply_body
        self.interleaved_during_stop = list(interleaved_during_stop)
        self.recv_queue = list(recv_queue)
        self.close_error = close_error
        self.get_all_replies = dict(get_all_replies) if get_all_replies is not None else {}
        self.get_prop_reply = get_prop_reply
        self.interleaved_during_get_all = list(interleaved_during_get_all)

        self._handler: Optional[Callable[[DbusWireMessage], None]] = None
        self._connected = False
        self.connect_calls = 0
        self.method_calls: List[Tuple[str, str, str, str, str, Tuple[Any, ...]]] = []
        self.recv_timeouts: List[float] = []
        self.close_calls = 0

    def register_interleaved_signal_handler(
        self, handler: Callable[[DbusWireMessage], None]
    ) -> None:
        self._handler = handler

    def connect(self, *, timeout_seconds: float) -> None:
        self.connect_calls += 1
        if self.connect_error is not None:
            raise self.connect_error
        self._connected = True

    def call_method(
        self,
        *,
        destination: str,
        path: str,
        interface: str,
        member: str,
        signature: str = "",
        body: Tuple[Any, ...] = (),
        timeout_seconds: float = 5.0,
    ) -> Tuple[Any, ...]:
        self.method_calls.append((destination, path, interface, member, signature, body))
        if self.fail_member == member:
            raise self.fail_error
        if member == "StopUnit":
            if self._handler is not None:
                for msg in self.interleaved_during_stop:
                    self._handler(msg)
            return self.stop_reply_body
        if member == "GetAll" and body:
            if self._handler is not None and self.interleaved_during_get_all:
                pending = list(self.interleaved_during_get_all)
                self.interleaved_during_get_all.clear()
                for msg in pending:
                    self._handler(msg)
            iface_key = str(body[0])
            if iface_key in self.get_all_replies:
                reply = self.get_all_replies[iface_key]
                if isinstance(reply, Exception):
                    raise reply
                return reply
            return ()
        if member == "Get":
            if isinstance(self.get_prop_reply, Exception):
                raise self.get_prop_reply
            if self.get_prop_reply is not None:
                return self.get_prop_reply
            return ()
        return ()

    def recv_message(self, *, timeout_seconds: float) -> Optional[DbusWireMessage]:
        self.recv_timeouts.append(timeout_seconds)
        if not self.recv_queue:
            return None
        item = self.recv_queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def is_connected(self) -> bool:
        return self._connected

    def close(self) -> None:
        self.close_calls += 1
        self._connected = False
        if self.close_error is not None:
            raise self.close_error


class _MinimalFakeSyscalls(LinuxHostSyscallOps):
    """Yalnız entegrasyon mock testi için bellek içi cgroup/proc sahte primitifleri."""

    def __init__(self, lock: UnitOwnershipLock) -> None:
        self._lock = lock
        self._mono = 100.0
        self._preads = [b"populated 1\nfrozen 0\n", b"populated 0\nfrozen 0\n"]
        self._procs = [
            f"{lock.leader_pid} (sleep) S 1 {lock.leader_pgid} {lock.leader_session_id} "
            + "0 " * 15
            + f"{lock.leader_start_time_ticks} 1000 50\n",
            FileNotFoundError(errno.ENOENT, "No such process"),
        ]
        self.closed_fds: List[int] = []

    def open_readonly(self, path: str) -> int:
        return 42

    def fstat(self, fd: int) -> FdStatIdentity:
        return FdStatIdentity(st_dev=25, st_ino=9001)

    def pread(self, fd: int, size: int, offset: int) -> bytes:
        return self._preads.pop(0) if len(self._preads) > 1 else self._preads[0]

    def poll_fd(self, fd: int, event_mask: int, timeout_ms: int) -> int:
        return POLLPRI_MASK

    def close(self, fd: int) -> None:
        self.closed_fds.append(fd)

    def read_proc_stat(self, path: str, max_bytes: int) -> str:
        item = self._procs.pop(0) if len(self._procs) > 1 else self._procs[0]
        if isinstance(item, Exception):
            raise item
        return item

    def monotonic(self) -> float:
        val = self._mono
        self._mono = round(self._mono + 0.02, 6)
        return val


def _wire_props_changed(
    lock: UnitOwnershipLock,
    *,
    observed_mono: Optional[float] = None,
    active_state: Optional[str] = "inactive",
    sub_state: Optional[str] = "dead",
    result: Optional[str] = "success",
    include_invocation: bool = True,
) -> DbusWireMessage:
    props: dict = {}
    if include_invocation:
        props["InvocationID"] = ("ay", bytes.fromhex(lock.invocation_id))
    if active_state is not None:
        props["ActiveState"] = ("s", active_state)
    if sub_state is not None:
        props["SubState"] = ("s", sub_state)
    if result is not None:
        props["Result"] = ("s", result)
    return DbusWireMessage(
        msg_type=MSG_TYPE_SIGNAL,
        interface=DBUS_PROPERTIES_INTERFACE,
        member=EVENT_PROPERTIES_CHANGED,
        path=systemd_unit_object_path(lock.unit_name),
        body=(SYSTEMD_UNIT_INTERFACE, props, []),
        observed_mono=observed_mono,
    )


def _wire_job_removed(
    lock: UnitOwnershipLock,
    *,
    job_id: int = 77,
    job_result: str = "done",
    observed_mono: Optional[float] = None,
) -> DbusWireMessage:
    return DbusWireMessage(
        msg_type=MSG_TYPE_SIGNAL,
        interface=SYSTEMD_MANAGER_INTERFACE,
        member=EVENT_JOB_REMOVED,
        path=SYSTEMD_MANAGER_PATH,
        body=(job_id, f"/org/freedesktop/systemd1/job/{job_id}", lock.unit_name, job_result),
        observed_mono=observed_mono,
    )


def _wire_unit_removed(
    lock: UnitOwnershipLock,
    *,
    observed_mono: Optional[float] = None,
) -> DbusWireMessage:
    return DbusWireMessage(
        msg_type=MSG_TYPE_SIGNAL,
        interface=SYSTEMD_MANAGER_INTERFACE,
        member=EVENT_UNIT_REMOVED,
        path=SYSTEMD_MANAGER_PATH,
        body=(lock.unit_name, systemd_unit_object_path(lock.unit_name)),
        observed_mono=observed_mono,
    )


# =============================================================================
# Testler (D01..D06)
# =============================================================================

def test_d01_default_inert_and_separate_approval_gates() -> None:
    """D01: Taşıyıcı varsayılan olarak kapalıdır ve ayrı DbusTransportApproval kapılarını zorunlu tutar."""
    lock = _sample_lock()

    # 1a. Varsayılan yapılandırma tüm metotları engeller
    default_t = OptInSystemdUserDbusTransport()
    assert default_t.config.enabled is False
    assert default_t.config.allow_real_dbus_io is False
    assert default_t.config.authorization is None
    assert default_t.config.dbus_approval is None
    with pytest.raises(DualChannelObserverBlockedError, match="FEATURE_DISABLED_INERT"):
        default_t.subscribe()
    with pytest.raises(DualChannelObserverBlockedError, match="FEATURE_DISABLED_INERT"):
        default_t.stop_unit(lock.unit_name)
    with pytest.raises(DualChannelObserverBlockedError, match="FEATURE_DISABLED_INERT"):
        default_t.close()

    # 1b. authorization eksik veya operator_approved=False -> engellenir
    t_no_auth = OptInSystemdUserDbusTransport(
        SystemdUserDbusTransportConfig(enabled=True),
        wire_client=_FakeDbusWireClient(),
    )
    with pytest.raises(DualChannelObserverBlockedError, match="MISSING_SINGLE_OPERATION_AUTHORIZATION"):
        t_no_auth.subscribe()

    t_unapproved_op = OptInSystemdUserDbusTransport(
        _transport_config(lock, operator_approved=False, dbus_transport_approved=True),
        wire_client=_FakeDbusWireClient(),
    )
    with pytest.raises(DualChannelObserverBlockedError, match="OPERATOR_APPROVAL_REQUIRED"):
        t_unapproved_op.subscribe()

    # 1c. Ayrı DbusTransportApproval eksik veya dbus_transport_approved=False -> engellenir
    t_no_dbus_approval = OptInSystemdUserDbusTransport(
        SystemdUserDbusTransportConfig(enabled=True, authorization=_sample_auth(lock)),
        wire_client=_FakeDbusWireClient(),
    )
    with pytest.raises(DualChannelObserverBlockedError, match="MISSING_DBUS_TRANSPORT_APPROVAL"):
        t_no_dbus_approval.subscribe()

    t_unapproved_dbus = OptInSystemdUserDbusTransport(
        _transport_config(lock, operator_approved=True, dbus_transport_approved=False),
        wire_client=_FakeDbusWireClient(),
    )
    with pytest.raises(DualChannelObserverBlockedError, match="DBUS_TRANSPORT_APPROVAL_REQUIRED"):
        t_unapproved_dbus.subscribe()

    # 1d. authorization ile dbus_approval kimlik uyuşmazlığı -> engellenir
    auth = _sample_auth(lock)
    mismatched_approval = DbusTransportApproval(
        approval_id="mismatch-001",
        expected_unit_name="other-unit.service",
        expected_invocation_id=lock.invocation_id,
        expected_uid=lock.uid,
        dbus_transport_approved=True,
    )
    t_mismatch = OptInSystemdUserDbusTransport(
        SystemdUserDbusTransportConfig(
            enabled=True,
            authorization=auth,
            dbus_approval=mismatched_approval,
        ),
        wire_client=_FakeDbusWireClient(),
    )
    with pytest.raises(DualChannelObserverBlockedError, match="APPROVAL_AUTHORIZATION_MISMATCH"):
        t_mismatch.subscribe()

    # 1e. Gerçek wire client (wire_client=None) allow_real_dbus_io=False iken engellenir
    t_real_blocked = OptInSystemdUserDbusTransport(
        _transport_config(lock, enabled=True, allow_real_dbus_io=False)
    )
    with pytest.raises(DualChannelObserverBlockedError, match="NO_REAL_DBUS_IO"):
        t_real_blocked.subscribe()

    real_wire = JeepneySessionWireClient()
    with pytest.raises(DualChannelObserverBlockedError, match="NO_REAL_DBUS_IO"):
        real_wire.connect(timeout_seconds=1.0)

    # 1f. Yabancı unit / invocation ve 512/1152/SHA-256 korumaları
    t_ok = OptInSystemdUserDbusTransport(
        _transport_config(lock),
        wire_client=_FakeDbusWireClient(),
    )
    with pytest.raises(DualChannelObserverBlockedError, match="FOREIGN_UNIT_BLOCKED"):
        t_ok.install_match_rules("foreign.service", lock.invocation_id)
    with pytest.raises(DualChannelObserverBlockedError, match="FOREIGN_INVOCATION_BLOCKED"):
        t_ok.install_match_rules(lock.unit_name, "ffffffffffffffffffffffffffffffff")
    with pytest.raises(DualChannelObserverBlockedError, match="FOREIGN_UNIT_BLOCKED"):
        t_ok.stop_unit("foreign.service")

    with pytest.raises(DualChannelObserverConfigError, match="1152_BLOCKED"):
        SystemdUserDbusTransportConfig(rlimit_as_mib=BLOCKED_CANDIDATE_1152_MIB)
    with pytest.raises(DualChannelObserverConfigError, match="512_MIB_UNCHANGED"):
        SystemdUserDbusTransportConfig(rlimit_as_mib=1024)
    with pytest.raises(DualChannelObserverConfigError, match="SHA-256"):
        SystemdUserDbusTransportConfig(canonical_problem_sha256="0" * 64)


def test_d02_subscribe_match_ready_barrier_and_stop_unit_validation() -> None:
    """D02: Subscribe -> 3x AddMatch -> Ping READY bariyeri -> StopUnit protokol sırası ve hata koruması."""
    lock = _sample_lock()
    wire = _FakeDbusWireClient()
    transport = OptInSystemdUserDbusTransport(_transport_config(lock), wire_client=wire)

    # READY öncesi is_listener_ready=False ve StopUnit reddedilir
    assert transport.is_listener_ready() is False
    pre_stop = transport.stop_unit(lock.unit_name)
    assert pre_stop.ok is False
    assert pre_stop.error == "OBSERVER_NOT_READY"

    received: List[RawDbusSignal] = []
    transport.register_signal_callback(received.append)
    transport.subscribe()
    assert transport.is_listener_ready() is False  # Match + Ping henüz yapılmadı

    transport.install_match_rules(lock.unit_name, lock.invocation_id)
    assert transport.is_listener_ready() is True

    # Desteklenmeyen mode -> fail-closed
    bad_mode = transport.stop_unit(lock.unit_name, mode="fail")
    assert bad_mode.ok is False
    assert "UNSUPPORTED_STOP_MODE" in (bad_mode.error or "")

    # Geçerli StopUnit -> job_id & job_path doğrulanır
    reply = transport.stop_unit(lock.unit_name, mode="replace")
    assert reply.ok is True
    assert reply.job_id == 77
    assert reply.job_path == "/org/freedesktop/systemd1/job/77"

    # Tam D-Bus çağrı sırası doğrulaması
    expected_rules = build_systemd_match_rules(lock.unit_name)
    assert wire.connect_calls == 1
    assert wire.method_calls == [
        (SYSTEMD_BUS_NAME, SYSTEMD_MANAGER_PATH, SYSTEMD_MANAGER_INTERFACE, "Subscribe", "", ()),
        (DBUS_DAEMON_BUS_NAME, DBUS_DAEMON_PATH, DBUS_DAEMON_INTERFACE, "AddMatch", "s", (expected_rules[0],)),
        (DBUS_DAEMON_BUS_NAME, DBUS_DAEMON_PATH, DBUS_DAEMON_INTERFACE, "AddMatch", "s", (expected_rules[1],)),
        (DBUS_DAEMON_BUS_NAME, DBUS_DAEMON_PATH, DBUS_DAEMON_INTERFACE, "AddMatch", "s", (expected_rules[2],)),
        (SYSTEMD_BUS_NAME, SYSTEMD_MANAGER_PATH, DBUS_PEER_INTERFACE, "Ping", "", ()),
        (SYSTEMD_BUS_NAME, SYSTEMD_MANAGER_PATH, SYSTEMD_MANAGER_INTERFACE, "StopUnit", "ss", (lock.unit_name, "replace")),
    ]

    # Bozuk job_path cevabı -> fail-closed
    wire_bad = _FakeDbusWireClient(stop_reply_body=("/invalid/job/path",))
    t_bad = OptInSystemdUserDbusTransport(_transport_config(lock), wire_client=wire_bad)
    t_bad.register_signal_callback(lambda _: None)
    t_bad.subscribe()
    t_bad.install_match_rules(lock.unit_name, lock.invocation_id)
    bad_reply = t_bad.stop_unit(lock.unit_name)
    assert bad_reply.ok is False
    assert bad_reply.error == "INVALID_STOP_JOB_PATH"


def test_d03_end_to_end_with_adapter_and_observer_sync_job_removed_and_ordering() -> None:
    """D03: Senkron JobRemoved + PropertiesChanged (variant) + UnitRemoved tam uçtan uca mock korelasyonu."""
    lock = _sample_lock()
    syscalls = _MinimalFakeSyscalls(lock)

    # StopUnit sırasında araya giren senkron JobRemoved + ardından PropertiesChanged ve UnitRemoved
    wire = _FakeDbusWireClient(
        interleaved_during_stop=(_wire_job_removed(lock),),
        recv_queue=(
            _wire_props_changed(lock),
            _wire_unit_removed(lock),
        ),
    )
    transport = OptInSystemdUserDbusTransport(
        _transport_config(lock),
        wire_client=wire,
        monotonic_fn=syscalls.monotonic,
    )
    adapter = LinuxHostDualChannelAdapter(
        LinuxHostAdapterConfig(
            enabled=True,
            allow_real_os_calls=False,
            authorization=_sample_auth(lock),
        ),
        syscall_ops=syscalls,
        dbus_transport=transport,
    )
    observer = DualChannelCleanupObserver(
        DualChannelObserverConfig(enabled=True, stop_timeout_seconds=5.0, confirm_grace_seconds=1.0),
        backend=adapter,
    )

    report = observer.observe_controlled_stop(lock)

    assert report.outcome == OUTCOME_CLEANUP_VERIFIED_MOCK
    assert report.stop_required is False
    assert report.pre_stop_populated_one is True
    assert report.populated_zero_observed is True
    assert report.job_removed_done_observed is True
    assert report.buffered_job_removed_matched is True
    assert report.terminal_state_verified is True
    assert report.invocation_id_verified is True
    assert report.leader_absent_verified is True
    assert report.unit_removed_observed is True
    assert report.stop_called_mono is not None
    assert report.stop_response_mono is not None
    assert report.job_removed_observed_mono is not None
    assert report.stop_called_mono <= report.job_removed_observed_mono < report.stop_response_mono
    assert syscalls.closed_fds == [42]
    assert wire.close_calls == 1
    assert any(call[3] == "Unsubscribe" for call in wire.method_calls)


def test_d04_fifo_event_ordering_malformed_stream_and_missing_terminal_fields() -> None:
    """D04: FIFO olay sıralaması korunur; bozuk mesaj/kopma StreamError ve eksik terminal alan reddedilir."""
    lock = _sample_lock()

    # 4a. pump_events(0.0) kuyruktaki tüm sinyalleri FIFO sırasında boşaltır
    wire_fifo = _FakeDbusWireClient(
        recv_queue=(
            _wire_props_changed(lock, observed_mono=200.1),
            _wire_job_removed(lock, observed_mono=200.2),
            _wire_unit_removed(lock, observed_mono=200.3),
        )
    )
    t_fifo = OptInSystemdUserDbusTransport(_transport_config(lock), wire_client=wire_fifo)
    t_fifo.register_signal_callback(lambda _: None)
    t_fifo.subscribe()
    t_fifo.install_match_rules(lock.unit_name, lock.invocation_id)
    batch = t_fifo.pump_events(0.0)
    assert [s.signal_name for s in batch] == [
        EVENT_PROPERTIES_CHANGED,
        EVENT_JOB_REMOVED,
        EVENT_UNIT_REMOVED,
    ]
    assert [s.observed_mono for s in batch] == [200.1, 200.2, 200.3]

    # 4b. Bozuk JobRemoved gövdesi veya bağlantı kopması -> EVENT_STREAM_ERROR -> OBSERVER_STREAM_INCOMPLETE
    syscalls_err = _MinimalFakeSyscalls(lock)
    wire_err = _FakeDbusWireClient(
        recv_queue=(ConnectionResetError("session bus EOF"),),
    )
    rep_err = DualChannelCleanupObserver(
        DualChannelObserverConfig(enabled=True),
        backend=LinuxHostDualChannelAdapter(
            LinuxHostAdapterConfig(enabled=True, authorization=_sample_auth(lock)),
            syscall_ops=syscalls_err,
            dbus_transport=OptInSystemdUserDbusTransport(
                _transport_config(lock),
                wire_client=wire_err,
                monotonic_fn=syscalls_err.monotonic,
            ),
        ),
    ).observe_controlled_stop(lock)
    assert rep_err.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_err.reason == REASON_OBSERVER_STREAM_INCOMPLETE

    # 4c. Eksik Result alanı uydurulmaz -> REASON_TERMINAL_STATE_CONFLICT
    syscalls_partial = _MinimalFakeSyscalls(lock)
    wire_partial = _FakeDbusWireClient(
        recv_queue=(
            _wire_props_changed(lock, result=None),
            _wire_job_removed(lock),
        ),
    )
    rep_partial = DualChannelCleanupObserver(
        DualChannelObserverConfig(enabled=True),
        backend=LinuxHostDualChannelAdapter(
            LinuxHostAdapterConfig(enabled=True, authorization=_sample_auth(lock)),
            syscall_ops=syscalls_partial,
            dbus_transport=OptInSystemdUserDbusTransport(
                _transport_config(lock),
                wire_client=wire_partial,
                monotonic_fn=syscalls_partial.monotonic,
            ),
        ),
    ).observe_controlled_stop(lock)
    assert rep_partial.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_partial.reason == REASON_TERMINAL_STATE_CONFLICT

    # 4d. Doğrudan decode_systemd_wire_signal sınırları (bozuk gövde, yabancı path, MSG_TYPE_ERROR)
    unit_path = systemd_unit_object_path(lock.unit_name)
    bad_job = decode_systemd_wire_signal(
        DbusWireMessage(
            msg_type=MSG_TYPE_SIGNAL,
            interface=SYSTEMD_MANAGER_INTERFACE,
            member=EVENT_JOB_REMOVED,
            path=SYSTEMD_MANAGER_PATH,
            body=(77,),  # eksik alan
        ),
        expected_unit_name=lock.unit_name,
        expected_unit_path=unit_path,
        fallback_mono=10.0,
    )
    assert bad_job is not None and bad_job.signal_name == EVENT_STREAM_ERROR

    err_sig = decode_systemd_wire_signal(
        DbusWireMessage(msg_type=MSG_TYPE_ERROR, error_name="org.freedesktop.DBus.Error.Disconnected"),
        expected_unit_name=lock.unit_name,
        expected_unit_path=unit_path,
        fallback_mono=10.0,
    )
    assert err_sig is not None and err_sig.signal_name == EVENT_STREAM_ERROR

    wrong_path_props = decode_systemd_wire_signal(
        DbusWireMessage(
            msg_type=MSG_TYPE_SIGNAL,
            interface=DBUS_PROPERTIES_INTERFACE,
            member=EVENT_PROPERTIES_CHANGED,
            path="/org/freedesktop/systemd1/unit/other_2eservice",
            body=(SYSTEMD_SERVICE_INTERFACE, {"ActiveState": ("s", "inactive")}, []),
        ),
        expected_unit_name=lock.unit_name,
        expected_unit_path=unit_path,
        fallback_mono=10.0,
    )
    assert wrong_path_props is None


def test_d05_lifecycle_idempotent_cleanup_and_error_resilience() -> None:
    """D05: Unsubscribe hata verse bile wire_client.close() çalışır; çift close yapılmaz; kapalıyken çağrılar reddedilir."""
    lock = _sample_lock()
    wire = _FakeDbusWireClient(
        fail_member="Unsubscribe",
        fail_error=RuntimeError("unsubscribe failed"),
        close_error=OSError(errno.EBADF, "socket closed"),
    )
    transport = OptInSystemdUserDbusTransport(_transport_config(lock), wire_client=wire)
    transport.register_signal_callback(lambda _: None)
    transport.subscribe()
    transport.install_match_rules(lock.unit_name, lock.invocation_id)
    assert transport.is_listener_ready() is True

    # İlk close: hem Unsubscribe hem wire_client.close denenir ve hatalar close_errors'a yazılır
    transport.close()
    assert wire.close_calls == 1
    assert len(transport.close_errors) == 2
    assert transport.is_listener_ready() is False

    # İkinci close: tamamen idempotent (ne Unsubscribe ne close tekrar çağrılır)
    unsub_count = sum(1 for c in wire.method_calls if c[3] == "Unsubscribe")
    transport.close()
    assert wire.close_calls == 1
    assert sum(1 for c in wire.method_calls if c[3] == "Unsubscribe") == unsub_count

    # Kapandıktan sonra yeni işlemler engellenir
    with pytest.raises(DualChannelObserverBlockedError, match="DBUS_TRANSPORT_CLOSED"):
        transport.subscribe()
    stop_after = transport.stop_unit(lock.unit_name)
    assert stop_after.ok is False
    assert stop_after.error == "DBUS_TRANSPORT_CLOSED"

    # Subscribe veya Ping hatasında observer ABORT_OBSERVER_NOT_READY üretir ve bağlantıyı kapatır
    syscalls_fail = _MinimalFakeSyscalls(lock)
    wire_ping_fail = _FakeDbusWireClient(fail_member="Ping")
    rep_fail = DualChannelCleanupObserver(
        DualChannelObserverConfig(enabled=True),
        backend=LinuxHostDualChannelAdapter(
            LinuxHostAdapterConfig(enabled=True, authorization=_sample_auth(lock)),
            syscall_ops=syscalls_fail,
            dbus_transport=OptInSystemdUserDbusTransport(
                _transport_config(lock),
                wire_client=wire_ping_fail,
                monotonic_fn=syscalls_fail.monotonic,
            ),
        ),
    ).observe_controlled_stop(lock)
    assert rep_fail.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_fail.reason == REASON_OBSERVER_NOT_READY
    assert rep_fail.stop_called is False
    assert wire_ping_fail.close_calls == 1


def test_d06_static_ast_guards_isolation_and_honest_boundary_summary() -> None:
    """D06: AST denetimi yasak statik import/çağrı olmadığını, üretim izolasyonunu ve dürüst özeti doğrular."""
    repo_root = Path(__file__).resolve().parents[1]
    transport_path = repo_root / "qit_solver" / "p6_s5_systemd_dbus_transport.py"
    http_exec_path = repo_root / "qit_solver" / "http_execution.py"
    observer_path = repo_root / "qit_solver" / "p6_s5_dual_channel_observer.py"

    tree = ast.parse(transport_path.read_text(encoding="utf-8"))
    forbidden_imports = {
        "subprocess",
        "asyncio",
        "signal",
        "socket",
        "ctypes",
        *_FORBIDDEN_DBUS_MODULES,
    }
    forbidden_calls_or_attrs = {
        "kill",
        "killpg",
        "Popen",
        "O_WRONLY",
        "O_RDWR",
        "O_CREAT",
        "O_TRUNC",
    }

    imported_roots = set()
    used_names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_roots.add(alias.name.split(".", 1)[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_roots.add(node.module.split(".", 1)[0])
        elif isinstance(node, ast.Attribute):
            used_names.add(node.attr)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            used_names.add(node.func.id)

    assert imported_roots.isdisjoint(forbidden_imports), (
        f"Yasak statik import tespit edildi: {imported_roots & forbidden_imports}"
    )
    assert used_names.isdisjoint(forbidden_calls_or_attrs), (
        f"Yasak OS yazma/sinyal sembolü tespit edildi: {used_names & forbidden_calls_or_attrs}"
    )

    # Üretim yürütücüsü ve pasif gözlemci yeni D-Bus taşıyıcısını içe aktarmaz
    assert "p6_s5_systemd_dbus_transport" not in http_exec_path.read_text(encoding="utf-8")
    assert "p6_s5_systemd_dbus_transport" not in observer_path.read_text(encoding="utf-8")

    # Dürüst sınır özeti kontrolleri
    summary = build_dbus_transport_boundary_summary()
    assert summary["transport_status"] == DBUS_TRANSPORT_IMPLEMENTATION_STATUS
    assert summary["real_os_dbus_status"] == REAL_DBUS_TRANSPORT_OS_STATUS == "REAL_OS_UNVERIFIED"
    assert summary["feature_enabled_by_default"] is False
    assert summary["allow_real_dbus_io_by_default"] is False
    assert summary["separate_approval_required"] is True
    assert summary["configured_rlimit_as_mib"] == DEFAULT_RLIMIT_AS_MIB
    assert summary["blocked_candidate_mib"] == BLOCKED_CANDIDATE_1152_MIB
    assert summary["canonical_problem_sha256"] == CANONICAL_PROBLEM_SHA256
    assert summary["real_os_dual_channel_status"] == REAL_OS_DUAL_CHANNEL_STATUS
    assert summary["stage1a_real_host_status"] == STAGE1A_REAL_HOST_STATUS
    assert summary["evidence_provenance"] == EVIDENCE_PROVENANCE_MOCK


def test_d07_s2o05_missing_and_incompatible_jeepney_dependency_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """D07 (S2O-05): Eksik veya uyumsuz opsiyonel jeepney bağımlılığı fail-closed engellenir."""
    lock = _sample_lock()

    # 7a. Opsiyonel jeepney kurulu değilse (ModuleNotFoundError) -> DualChannelObserverBlockedError
    def _missing_import(name: str, package: Optional[str] = None) -> Any:
        if name.startswith("jeepney"):
            raise ModuleNotFoundError("No module named 'jeepney'")
        raise AssertionError(f"Beklenmeyen import: {name}")

    monkeypatch.setattr(importlib, "import_module", _missing_import)
    client_missing = JeepneySessionWireClient(allow_real_dbus_io=True)
    with pytest.raises(DualChannelObserverBlockedError, match=REASON_DBUS_DEPENDENCY_MISSING):
        client_missing.connect(timeout_seconds=1.0)
    assert client_missing.is_connected() is False

    # Uçtan uca observer akışında eksik bağımlılık ABORT_OBSERVER_NOT_READY ile fail-closed durur
    syscalls = _MinimalFakeSyscalls(lock)
    rep_missing = DualChannelCleanupObserver(
        DualChannelObserverConfig(enabled=True),
        backend=LinuxHostDualChannelAdapter(
            LinuxHostAdapterConfig(enabled=True, authorization=_sample_auth(lock)),
            syscall_ops=syscalls,
            dbus_transport=OptInSystemdUserDbusTransport(
                _transport_config(lock, allow_real_dbus_io=True),
                wire_client=None,
                monotonic_fn=syscalls.monotonic,
            ),
        ),
    ).observe_controlled_stop(lock)
    assert rep_missing.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_missing.reason == REASON_OBSERVER_NOT_READY
    assert rep_missing.stop_called is False

    # 7b. Uyumsuz jeepney API şekli (ör. eksik HeaderFields/open_dbus_connection) -> fail-closed
    def _incompatible_import(name: str, package: Optional[str] = None) -> Any:
        if name == "jeepney.io.blocking":
            return SimpleNamespace()  # open_dbus_connection yok
        if name == "jeepney.low_level":
            return SimpleNamespace()
        if name == "jeepney.wrappers":
            return SimpleNamespace()
        raise AssertionError(f"Beklenmeyen import: {name}")

    monkeypatch.setattr(importlib, "import_module", _incompatible_import)
    client_incompat = JeepneySessionWireClient(allow_real_dbus_io=True)
    with pytest.raises(DualChannelObserverBlockedError, match=REASON_DBUS_DEPENDENCY_INCOMPATIBLE):
        client_incompat.connect(timeout_seconds=1.0)
    assert client_incompat.is_connected() is False


def test_d08_s2o06_transport_getall_terminal_snapshot_and_negative_races() -> None:
    """D08 (S2O-06): Parçalı Unit/Service PropertiesChanged durumunda GetAll terminal snapshot ve negatif yarışlar."""
    lock = _sample_lock()
    unit_path = systemd_unit_object_path(lock.unit_name)
    inv_bytes = bytes.fromhex(lock.invocation_id)

    # Gerçek systemd davranışını yansıtan parçalı PropertiesChanged sinyalleri:
    # Unit arayüzünde ActiveState/SubState (InvocationID ve Result yok),
    # Service arayüzünde yalnızca Result=success (InvocationID yok)
    unit_partial_msg = DbusWireMessage(
        msg_type=MSG_TYPE_SIGNAL,
        interface=DBUS_PROPERTIES_INTERFACE,
        member=EVENT_PROPERTIES_CHANGED,
        path=unit_path,
        body=(
            SYSTEMD_UNIT_INTERFACE,
            {
                "ActiveState": ("s", "inactive"),
                "SubState": ("s", "dead"),
            },
            [],
        ),
    )
    service_partial_msg = DbusWireMessage(
        msg_type=MSG_TYPE_SIGNAL,
        interface=DBUS_PROPERTIES_INTERFACE,
        member=EVENT_PROPERTIES_CHANGED,
        path=unit_path,
        body=(
            SYSTEMD_SERVICE_INTERFACE,
            {
                "Result": ("s", "success"),
            },
            [],
        ),
    )

    # 8a. Pozitif: Parçalı PropertiesChanged + JobRemoved(done) + UnitRemoved öncesi yetkili GetAll/Get snapshot
    syscalls_ok = _MinimalFakeSyscalls(lock)
    wire_ok = _FakeDbusWireClient(
        interleaved_during_stop=(_wire_job_removed(lock),),
        recv_queue=(unit_partial_msg, service_partial_msg),
        get_all_replies={
            SYSTEMD_UNIT_INTERFACE: (
                {
                    "InvocationID": ("ay", inv_bytes),
                    "ActiveState": ("s", "inactive"),
                    "SubState": ("s", "dead"),
                },
            ),
            SYSTEMD_SERVICE_INTERFACE: (
                {
                    "Result": ("s", "success"),
                },
            ),
        },
        get_prop_reply=(("ay", inv_bytes),),
    )
    rep_ok = DualChannelCleanupObserver(
        DualChannelObserverConfig(enabled=True),
        backend=LinuxHostDualChannelAdapter(
            LinuxHostAdapterConfig(enabled=True, authorization=_sample_auth(lock)),
            syscall_ops=syscalls_ok,
            dbus_transport=OptInSystemdUserDbusTransport(
                _transport_config(lock),
                wire_client=wire_ok,
                monotonic_fn=syscalls_ok.monotonic,
            ),
        ),
    ).observe_controlled_stop(lock)
    assert rep_ok.outcome == OUTCOME_CLEANUP_VERIFIED_MOCK
    assert rep_ok.terminal_state_verified is True
    assert rep_ok.invocation_id_verified is True
    assert [c[3] for c in wire_ok.method_calls if c[3] in ("GetAll", "Get")] == [
        "GetAll",
        "GetAll",
        "Get",
    ]

    # 8b. Negatif (S2O-07 / TOCTOU): Get(Unit, InvocationID) eksik, boş, bozuk bayt/hex veya
    # uyuşmayan dönerse diğer iki kanal PASS olsa bile fail-closed STOP!
    for bad_get_reply, expected_reason in (
        ((), None),  # eksik yanıt -> snapshot None -> fail-closed
        ((("ay", b""),), REASON_IDENTITY_MISMATCH_ABORT),  # boş bayt -> normalize None -> STOP
        ((("s", ""),), REASON_IDENTITY_MISMATCH_ABORT),  # boş string -> normalize None -> STOP
        ((("ay", b"\x01\x02\x03"),), REASON_IDENTITY_MISMATCH_ABORT),  # geçersiz bayt uzunluğu -> STOP
        ((("ay", [1, 2, 3]),), REASON_IDENTITY_MISMATCH_ABORT),  # geçersiz liste -> STOP
        ((("s", "not-valid-hex!!"),), REASON_IDENTITY_MISMATCH_ABORT),  # bozuk hex -> STOP
        (
            (("ay", bytes.fromhex("ffffffffffffffffffffffffffffffff")),),
            REASON_IDENTITY_MISMATCH_ABORT,
        ),  # uyuşmayan InvocationID -> STOP
    ):
        syscalls_toctou = _MinimalFakeSyscalls(lock)
        wire_toctou = _FakeDbusWireClient(
            interleaved_during_stop=(_wire_job_removed(lock),),
            recv_queue=(unit_partial_msg, service_partial_msg),
            get_all_replies={
                SYSTEMD_UNIT_INTERFACE: (
                    {
                        "InvocationID": ("ay", inv_bytes),
                        "ActiveState": ("s", "inactive"),
                        "SubState": ("s", "dead"),
                    },
                ),
                SYSTEMD_SERVICE_INTERFACE: ({"Result": ("s", "success")},),
            },
            get_prop_reply=bad_get_reply,
        )
        rep_toctou = DualChannelCleanupObserver(
            DualChannelObserverConfig(enabled=True),
            backend=LinuxHostDualChannelAdapter(
                LinuxHostAdapterConfig(enabled=True, authorization=_sample_auth(lock)),
                syscall_ops=syscalls_toctou,
                dbus_transport=OptInSystemdUserDbusTransport(
                    _transport_config(lock),
                    wire_client=wire_toctou,
                    monotonic_fn=syscalls_toctou.monotonic,
                ),
            ),
        ).observe_controlled_stop(lock)
        assert rep_toctou.outcome == OUTCOME_STOPPED_FAIL_CLOSED
        assert rep_toctou.populated_zero_observed is True
        assert rep_toctou.job_removed_done_observed is True
        assert rep_toctou.terminal_state_verified is False
        assert rep_toctou.invocation_id_verified is False
        if expected_reason is not None:
            assert rep_toctou.reason == expected_reason

    # 8c. Negatif: GetAll sırasında araya UnitRemoved girerse snapshot iptal edilir -> fail-closed
    syscalls_race = _MinimalFakeSyscalls(lock)
    wire_race = _FakeDbusWireClient(
        interleaved_during_stop=(_wire_job_removed(lock),),
        recv_queue=(unit_partial_msg, service_partial_msg),
        get_all_replies={
            SYSTEMD_UNIT_INTERFACE: (
                {
                    "InvocationID": ("ay", inv_bytes),
                    "ActiveState": ("s", "inactive"),
                    "SubState": ("s", "dead"),
                },
            ),
            SYSTEMD_SERVICE_INTERFACE: ({"Result": ("s", "success")},),
        },
        get_prop_reply=(("ay", inv_bytes),),
        interleaved_during_get_all=(_wire_unit_removed(lock),),
    )
    rep_race = DualChannelCleanupObserver(
        DualChannelObserverConfig(enabled=True),
        backend=LinuxHostDualChannelAdapter(
            LinuxHostAdapterConfig(enabled=True, authorization=_sample_auth(lock)),
            syscall_ops=syscalls_race,
            dbus_transport=OptInSystemdUserDbusTransport(
                _transport_config(lock),
                wire_client=wire_race,
                monotonic_fn=syscalls_race.monotonic,
            ),
        ),
    ).observe_controlled_stop(lock)
    assert rep_race.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_race.terminal_state_verified is False

    # 8d. Negatif: Erken GC nedeniyle GetAll NoSuchUnit hatası verirse sahte PASS üretilmez
    syscalls_gc = _MinimalFakeSyscalls(lock)
    wire_gc = _FakeDbusWireClient(
        interleaved_during_stop=(_wire_job_removed(lock),),
        recv_queue=(unit_partial_msg, service_partial_msg),
        get_all_replies={
            SYSTEMD_UNIT_INTERFACE: RuntimeError("org.freedesktop.systemd1.NoSuchUnit:unloaded"),
        },
    )
    rep_gc = DualChannelCleanupObserver(
        DualChannelObserverConfig(enabled=True),
        backend=LinuxHostDualChannelAdapter(
            LinuxHostAdapterConfig(enabled=True, authorization=_sample_auth(lock)),
            syscall_ops=syscalls_gc,
            dbus_transport=OptInSystemdUserDbusTransport(
                _transport_config(lock),
                wire_client=wire_gc,
                monotonic_fn=syscalls_gc.monotonic,
            ),
        ),
    ).observe_controlled_stop(lock)
    assert rep_gc.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_gc.terminal_state_verified is False
