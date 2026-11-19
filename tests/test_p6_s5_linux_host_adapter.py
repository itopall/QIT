"""P6/S5/S2-o: Opt-in Linux host adaptörü için yalnız sahte D-Bus/FD/proc mock ve statik testler.

Bu test paketi:
- `autouse=True` koruyucu fixture ile gerçek alt süreç, OS sinyali, `os.open`, `os.fstat`,
  `os.pread`, `os.close`, `select.poll`, D-Bus modül içe aktarmaları, ağ soketi ve HTTP
  çağrılarını anında engeller.
- Yalnızca sahte bellek içi `LinuxHostSyscallOps` ve `SystemdDbusTransport` kullanarak
  `LinuxHostDualChannelAdapter` ile `DualChannelCleanupObserver` korelasyonunu sınar.
- Gerçek Linux / `systemd 249` OS kanıtı DEĞİLDİR (`REAL_OS_DUAL_CHANNEL_STATUS == "UNVERIFIED"`).
"""
from __future__ import annotations

import ast
import asyncio
import builtins
import errno
import os
from pathlib import Path
import select
import socket
import subprocess
from typing import Callable, Dict, List, Optional, Sequence, Tuple, Union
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
    OUTCOME_CLEANUP_VERIFIED_MOCK,
    OUTCOME_STOPPED_FAIL_CLOSED,
    REAL_HARD_KILL_CLEANUP_STATUS,
    REAL_OS_DUAL_CHANNEL_STATUS,
    REASON_CLEANUP_INDETERMINATE_UNKNOWN,
    REASON_EARLY_GC_UNVERIFIED,
    REASON_FD_IDENTITY_MISMATCH,
    REASON_IDENTITY_MISMATCH_ABORT,
    REASON_IDENTITY_PROBE_INCOMPLETE,
    REASON_LEADER_ALIVE_GROUP_EMPTY,
    REASON_OBSERVER_NOT_READY,
    REASON_OBSERVER_STREAM_INCOMPLETE,
    REASON_PID_REUSED_ABORT,
    REASON_PRE_STOP_NOT_POPULATED,
    REASON_RESIDUAL_DESCENDANTS_ALIVE,
    REASON_STOP_CALL_FAILED,
    REASON_STOP_JOB_UNVERIFIED,
    REASON_TERMINAL_STATE_CONFLICT,
    STAGE1A_REAL_HOST_STATUS,
    CgroupFdHandle,
    DualChannelCleanupObserver,
    DualChannelObserverBlockedError,
    DualChannelObserverConfig,
    DualChannelObserverConfigError,
    UnitOwnershipLock,
)
from qit_solver.p6_s5_linux_host_adapter import (
    DBUS_TRANSPORT_STATUS,
    FULL_STATUS_BANNER,
    HOST_ADAPTER_STATUS,
    HOST_TEST_READINESS_STATUS,
    POLLERR_MASK,
    POLLHUP_MASK,
    POLLNVAL_MASK,
    POLLPRI_MASK,
    FdStatIdentity,
    LinuxHostAdapterConfig,
    LinuxHostAdapterDependencyError,
    LinuxHostDualChannelAdapter,
    LinuxHostSyscallOps,
    RawDbusSignal,
    RawDbusStopReply,
    RealLinuxSyscallOps,
    SingleOperationAuthorization,
    SystemdDbusTransport,
    UnavailableSystemdDbusTransport,
    build_host_adapter_boundary_summary,
    parse_proc_stat,
    resolve_cgroup_events_path,
    validate_strict_cgroup_control_group,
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
def _block_real_os_and_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Gerçek süreç, sinyal, FD, poll, D-Bus veya ağ çağrısı yapılırsa testi anında düşür."""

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
        unit_name="qit-stage1-noop-20261120T020000Z-12345678.service",
        invocation_id="0812e5202dd74901bccea0fdc0159a80",
        control_group=(
            "/user.slice/user-1000.slice/user@1000.service/app.slice/"
            "qit-stage1-noop-20261120T020000Z-12345678.service"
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
        operation_id="stage1a-mock-op-001",
        operator_approved=operator_approved,
    )


def _observer_config() -> DualChannelObserverConfig:
    return DualChannelObserverConfig(
        enabled=True,
        stop_timeout_seconds=5.0,
        confirm_grace_seconds=1.0,
        rlimit_as_mib=DEFAULT_RLIMIT_AS_MIB,
        canonical_problem_sha256=CANONICAL_PROBLEM_SHA256,
    )


def _adapter_config(
    lock: Optional[UnitOwnershipLock] = None,
    *,
    enabled: bool = True,
    operator_approved: bool = True,
    allow_real_os_calls: bool = False,
) -> LinuxHostAdapterConfig:
    return LinuxHostAdapterConfig(
        enabled=enabled,
        allow_real_os_calls=allow_real_os_calls,
        authorization=_sample_auth(lock, operator_approved=operator_approved),
    )


def _format_proc_stat(
    *,
    pid: int = 8754,
    comm: str = "sleep (probe) 1",
    state: str = "S",
    ppid: int = 1,
    pgid: int = 8754,
    sid: int = 8754,
    starttime: int = 68364,
) -> str:
    # Fields 3..22: state(0), ppid(1), pgrp(2), session(3), 15 padding fields(4..18), starttime(19)
    padding = " ".join(["0"] * 15)
    return f"{pid} ({comm}) {state} {ppid} {pgid} {sid} {padding} {starttime} 1000 50\n"


class _FakeLinuxSyscallOps(LinuxHostSyscallOps):
    """Saf bellek içi sahte Linux FD / poll / /proc / monotonic primitifleri."""

    def __init__(
        self,
        *,
        open_fd: int = 42,
        open_error: Optional[OSError] = None,
        fstat_seq: Optional[Sequence[Union[FdStatIdentity, Exception]]] = None,
        pread_seq: Optional[Sequence[Union[bytes, Exception]]] = None,
        poll_seq: Optional[Sequence[Union[int, Exception]]] = None,
        proc_stat_seq: Optional[Sequence[Union[str, Exception]]] = None,
        mono_seq: Optional[Sequence[float]] = None,
        close_error: Optional[Exception] = None,
    ) -> None:
        self.open_fd = open_fd
        self.open_error = open_error
        self.fstat_seq = list(
            fstat_seq
            if fstat_seq is not None
            else [FdStatIdentity(st_dev=25, st_ino=9001)]
        )
        self.pread_seq = list(
            pread_seq
            if pread_seq is not None
            else [b"populated 1\nfrozen 0\n", b"populated 0\nfrozen 0\n"]
        )
        self.poll_seq = list(poll_seq if poll_seq is not None else [POLLPRI_MASK])
        self.proc_stat_seq = list(
            proc_stat_seq
            if proc_stat_seq is not None
            else [_format_proc_stat(), FileNotFoundError(errno.ENOENT, "No such process")]
        )
        self.mono_seq = list(mono_seq) if mono_seq is not None else []
        self._mono_cursor = 100.0
        self.close_error = close_error

        self.opened_paths: List[str] = []
        self.closed_fds: List[int] = []
        self.poll_calls: List[Tuple[int, int, int]] = []
        self.proc_paths: List[str] = []

    def _pop_or_last(self, seq: list):
        if len(seq) > 1:
            return seq.pop(0)
        return seq[0]

    def open_readonly(self, path: str) -> int:
        self.opened_paths.append(path)
        if self.open_error is not None:
            raise self.open_error
        return self.open_fd

    def fstat(self, fd: int) -> FdStatIdentity:
        item = self._pop_or_last(self.fstat_seq)
        if isinstance(item, Exception):
            raise item
        return item

    def pread(self, fd: int, size: int, offset: int) -> bytes:
        assert offset == 0
        item = self._pop_or_last(self.pread_seq)
        if isinstance(item, Exception):
            raise item
        return item[:size]

    def poll_fd(self, fd: int, event_mask: int, timeout_ms: int) -> int:
        self.poll_calls.append((fd, event_mask, timeout_ms))
        item = self._pop_or_last(self.poll_seq)
        if isinstance(item, Exception):
            raise item
        return item

    def close(self, fd: int) -> None:
        self.closed_fds.append(fd)
        if self.close_error is not None:
            raise self.close_error

    def read_proc_stat(self, path: str, max_bytes: int) -> str:
        self.proc_paths.append(path)
        item = self._pop_or_last(self.proc_stat_seq)
        if isinstance(item, Exception):
            raise item
        return item[:max_bytes]

    def monotonic(self) -> float:
        if self.mono_seq:
            return self.mono_seq.pop(0)
        val = self._mono_cursor
        self._mono_cursor = round(self._mono_cursor + 0.05, 6)
        return val


class _FakeSystemdDbusTransport(SystemdDbusTransport):
    """Saf bellek içi sahte `systemd --user` D-Bus taşımacısı."""

    def __init__(
        self,
        *,
        subscribe_error: Optional[Exception] = None,
        match_error: Optional[Exception] = None,
        listener_ready: bool = True,
        stop_reply: Optional[RawDbusStopReply] = None,
        stop_error: Optional[Exception] = None,
        sync_signals_during_stop: Sequence[RawDbusSignal] = (),
        pump_batches: Optional[Sequence[Union[Sequence[RawDbusSignal], Exception]]] = None,
        close_error: Optional[Exception] = None,
    ) -> None:
        self.subscribe_error = subscribe_error
        self.match_error = match_error
        self.listener_ready = listener_ready
        self.stop_reply = stop_reply or RawDbusStopReply(
            ok=True,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
        )
        self.stop_error = stop_error
        self.sync_signals_during_stop = list(sync_signals_during_stop)
        self.pump_batches = list(pump_batches) if pump_batches is not None else []
        self.close_error = close_error

        self._callback: Optional[Callable[[RawDbusSignal], None]] = None
        self.subscribed = False
        self.installed_matches: List[Tuple[str, str]] = []
        self.stop_calls: List[Tuple[str, str]] = []
        self.closed_count = 0

    def register_signal_callback(
        self, callback: Callable[[RawDbusSignal], None]
    ) -> None:
        self._callback = callback

    def subscribe(self) -> None:
        if self.subscribe_error is not None:
            raise self.subscribe_error
        self.subscribed = True

    def install_match_rules(self, unit_name: str, invocation_id: str) -> None:
        if self.match_error is not None:
            raise self.match_error
        self.installed_matches.append((unit_name, invocation_id))

    def is_listener_ready(self) -> bool:
        return self.listener_ready

    def stop_unit(self, unit_name: str, mode: str = "replace") -> RawDbusStopReply:
        self.stop_calls.append((unit_name, mode))
        if self._callback is not None:
            for sig in self.sync_signals_during_stop:
                self._callback(sig)
        if self.stop_error is not None:
            raise self.stop_error
        return self.stop_reply

    def pump_events(self, timeout_seconds: float) -> Sequence[RawDbusSignal]:
        if not self.pump_batches:
            return ()
        batch = self.pump_batches.pop(0)
        if isinstance(batch, Exception):
            raise batch
        return tuple(batch)

    def close(self) -> None:
        self.closed_count += 1
        if self.close_error is not None:
            raise self.close_error


def _happy_dbus_signals(lock: UnitOwnershipLock) -> Tuple[RawDbusSignal, ...]:
    inv_bytes = bytes.fromhex(lock.invocation_id)
    return (
        RawDbusSignal(
            signal_name=EVENT_PROPERTIES_CHANGED,
            unit_name=lock.unit_name,
            changed_properties={
                "InvocationID": list(inv_bytes),
                "ActiveState": "inactive",
                "SubState": "dead",
                "Result": "success",
            },
        ),
        RawDbusSignal(
            signal_name=EVENT_JOB_REMOVED,
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
        RawDbusSignal(
            signal_name=EVENT_UNIT_REMOVED,
            unit_name=lock.unit_name,
        ),
    )


# =============================================================================
# Testler (H01..H13)
# =============================================================================

def test_h01_default_inert_and_authorization_gates() -> None:
    """H01: Varsayılan olarak kapalı (inert), yetkisiz erişim ve 512/1152 sınır koruması."""
    lock = _sample_lock()

    # 1a. Varsayılan adaptör (enabled=False) tüm DualChannelBackend metodlarını engeller
    default_adapter = LinuxHostDualChannelAdapter()
    assert default_adapter.config.enabled is False
    assert default_adapter.config.allow_real_os_calls is False
    assert default_adapter.config.authorization is None

    dummy_handle = CgroupFdHandle(fd_id=1, st_dev=1, st_ino=1, control_group=lock.control_group)
    with pytest.raises(DualChannelObserverBlockedError, match="FEATURE_DISABLED_INERT"):
        default_adapter.open_cgroup_events_fd(lock.control_group)
    with pytest.raises(DualChannelObserverBlockedError, match="FEATURE_DISABLED_INERT"):
        default_adapter.read_cgroup_events_initial(dummy_handle)
    with pytest.raises(DualChannelObserverBlockedError, match="FEATURE_DISABLED_INERT"):
        default_adapter.prepare_dbus_observer(lock.unit_name, lock.invocation_id)
    with pytest.raises(DualChannelObserverBlockedError, match="FEATURE_DISABLED_INERT"):
        default_adapter.probe_leader_proc(lock.leader_pid)
    with pytest.raises(DualChannelObserverBlockedError, match="FEATURE_DISABLED_INERT"):
        default_adapter.call_stop_unit(lock.unit_name)
    with pytest.raises(DualChannelObserverBlockedError, match="FEATURE_DISABLED_INERT"):
        default_adapter.poll_and_read_cgroup_events(dummy_handle, timeout_seconds=1.0)
    with pytest.raises(DualChannelObserverBlockedError, match="FEATURE_DISABLED_INERT"):
        default_adapter.collect_dbus_events(lock.unit_name, timeout_seconds=1.0)
    with pytest.raises(DualChannelObserverBlockedError, match="FEATURE_DISABLED_INERT"):
        default_adapter.observe_post_stop_channels(dummy_handle, lock.unit_name, timeout_seconds=1.0)
    with pytest.raises(DualChannelObserverBlockedError, match="FEATURE_DISABLED_INERT"):
        default_adapter.close_observers(dummy_handle)

    # 1b. enabled=True ama authorization=None -> engellenir
    no_auth = LinuxHostDualChannelAdapter(LinuxHostAdapterConfig(enabled=True))
    with pytest.raises(DualChannelObserverBlockedError, match="MISSING_SINGLE_OPERATION_AUTHORIZATION"):
        no_auth.open_cgroup_events_fd(lock.control_group)

    # 1c. authorization var ama operator_approved=False -> engellenir
    unapproved = LinuxHostDualChannelAdapter(
        _adapter_config(lock, enabled=True, operator_approved=False),
        syscall_ops=_FakeLinuxSyscallOps(),
        dbus_transport=_FakeSystemdDbusTransport(),
    )
    with pytest.raises(DualChannelObserverBlockedError, match="OPERATOR_APPROVAL_REQUIRED"):
        unapproved.open_cgroup_events_fd(lock.control_group)

    # 1d. Gerçek OS primitifleri (syscall_ops=None) allow_real_os_calls=False iken engellenir
    real_blocked = LinuxHostDualChannelAdapter(
        _adapter_config(lock, enabled=True, operator_approved=True, allow_real_os_calls=False)
    )
    with pytest.raises(DualChannelObserverBlockedError, match="NO_REAL_RUN"):
        real_blocked.open_cgroup_events_fd(lock.control_group)

    # 1e. RealLinuxSyscallOps varsayılan olarak tüm çağrıları engeller
    real_ops = RealLinuxSyscallOps()
    with pytest.raises(DualChannelObserverBlockedError, match="NO_REAL_RUN"):
        real_ops.open_readonly("/sys/fs/cgroup/cgroup.events")
    with pytest.raises(DualChannelObserverBlockedError, match="NO_REAL_RUN"):
        real_ops.monotonic()

    # 1f. UnavailableSystemdDbusTransport gerçek D-Bus taşıyıcısı olmadan açık BLOCKED kalır (S2O-03)
    unavail = UnavailableSystemdDbusTransport()
    with pytest.raises(
        LinuxHostAdapterDependencyError,
        match="TRANSPORT_NOT_IMPLEMENTED / HOST_TEST_BLOCKED",
    ):
        unavail.subscribe()

    # 1g. 512 MiB / 1152_BLOCKED / kanonik SHA-256 / poll_slice_seconds koruması
    with pytest.raises(DualChannelObserverConfigError, match="1152_BLOCKED"):
        LinuxHostAdapterConfig(rlimit_as_mib=BLOCKED_CANDIDATE_1152_MIB)
    with pytest.raises(DualChannelObserverConfigError, match="512_MIB_UNCHANGED"):
        LinuxHostAdapterConfig(rlimit_as_mib=1024)
    with pytest.raises(DualChannelObserverConfigError, match="SHA-256"):
        LinuxHostAdapterConfig(canonical_problem_sha256="0" * 64)
    for bad_slice in (0.0, -0.1, 1.5, float("nan"), True):
        with pytest.raises(DualChannelObserverConfigError, match="poll_slice_seconds"):
            LinuxHostAdapterConfig(poll_slice_seconds=bad_slice)  # type: ignore[arg-type]


def test_h02_positive_dual_channel_end_to_end_via_observer() -> None:
    """H02: Pozitif senaryoda adaptör + gözlemci 3 kanalı korele eder ve kaynakları kapatır."""
    lock = _sample_lock()
    syscalls = _FakeLinuxSyscallOps()
    dbus = _FakeSystemdDbusTransport(pump_batches=[_happy_dbus_signals(lock)])
    adapter = LinuxHostDualChannelAdapter(
        _adapter_config(lock),
        syscall_ops=syscalls,
        dbus_transport=dbus,
    )

    report = DualChannelCleanupObserver(_observer_config(), backend=adapter).observe_controlled_stop(
        lock
    )

    assert report.outcome == OUTCOME_CLEANUP_VERIFIED_MOCK
    assert report.stop_required is False
    assert report.pre_stop_populated_one is True
    assert report.populated_zero_observed is True
    assert report.job_removed_done_observed is True
    assert report.terminal_state_verified is True
    assert report.invocation_id_verified is True
    assert report.leader_absent_verified is True
    assert report.unit_removed_observed is True
    assert report.configured_rlimit_as_mib == DEFAULT_RLIMIT_AS_MIB
    assert report.real_os_dual_channel_status == REAL_OS_DUAL_CHANNEL_STATUS
    assert report.stage1a_real_host_status == STAGE1A_REAL_HOST_STATUS
    assert report.real_hard_kill_cleanup_status == REAL_HARD_KILL_CLEANUP_STATUS

    # Kaynak ve protokol çağrı doğrulamaları
    assert syscalls.opened_paths == [f"/sys/fs/cgroup{lock.control_group}/cgroup.events"]
    assert syscalls.poll_calls[0][1] == (POLLPRI_MASK | POLLERR_MASK)
    assert syscalls.proc_paths == [f"/proc/{lock.leader_pid}/stat", f"/proc/{lock.leader_pid}/stat"]
    assert syscalls.closed_fds == [42]
    assert dbus.subscribed is True
    assert dbus.installed_matches == [(lock.unit_name, lock.invocation_id)]
    assert dbus.stop_calls == [(lock.unit_name, "replace")]
    assert dbus.closed_count == 1


def test_h03_synchronous_job_removed_callback_during_stop_unit() -> None:
    """H03: StopUnit cevabı dönmeden senkron callback ile gelen JobRemoved meşru tamponlanır."""
    lock = _sample_lock()
    syscalls = _FakeLinuxSyscallOps()
    sync_job_removed = RawDbusSignal(
        signal_name=EVENT_JOB_REMOVED,
        unit_name=lock.unit_name,
        job_id=77,
        job_path="/org/freedesktop/systemd1/job/77",
        job_result="done",
    )
    post_signals = (
        RawDbusSignal(
            signal_name=EVENT_PROPERTIES_CHANGED,
            unit_name=lock.unit_name,
            changed_properties={
                "InvocationID": lock.invocation_id,
                "ActiveState": "inactive",
                "SubState": "dead",
                "Result": "success",
            },
        ),
        RawDbusSignal(signal_name=EVENT_UNIT_REMOVED, unit_name=lock.unit_name),
    )
    dbus = _FakeSystemdDbusTransport(
        sync_signals_during_stop=(sync_job_removed,),
        pump_batches=[post_signals],
    )
    adapter = LinuxHostDualChannelAdapter(
        _adapter_config(lock),
        syscall_ops=syscalls,
        dbus_transport=dbus,
    )

    report = DualChannelCleanupObserver(_observer_config(), backend=adapter).observe_controlled_stop(
        lock
    )

    assert report.outcome == OUTCOME_CLEANUP_VERIFIED_MOCK
    assert report.buffered_job_removed_matched is True
    assert report.job_removed_done_observed is True
    assert report.stop_called_mono is not None
    assert report.stop_response_mono is not None
    assert report.job_removed_observed_mono is not None
    assert report.stop_called_mono <= report.job_removed_observed_mono < report.stop_response_mono
    assert syscalls.closed_fds == [42]
    assert dbus.closed_count == 1


@pytest.mark.parametrize(
    "case_name,poll_val,pread_post,expected_reason",
    [
        ("enodev", POLLPRI_MASK, OSError(errno.ENODEV, "No such device"), REASON_CLEANUP_INDETERMINATE_UNKNOWN),
        ("enoent", POLLPRI_MASK, OSError(errno.ENOENT, "No such file"), REASON_CLEANUP_INDETERMINATE_UNKNOWN),
        ("eof", POLLPRI_MASK, b"", REASON_CLEANUP_INDETERMINATE_UNKNOWN),
        ("pollhup", POLLHUP_MASK, b"populated 0\n", REASON_CLEANUP_INDETERMINATE_UNKNOWN),
        ("pollnval", POLLNVAL_MASK, b"populated 0\n", REASON_CLEANUP_INDETERMINATE_UNKNOWN),
    ],
)
def test_h04_early_gc_enodev_enoent_eof_pollhup_fail_closed(
    case_name: str,
    poll_val: int,
    pread_post: Union[bytes, Exception],
    expected_reason: str,
) -> None:
    """H04: Erken GC (ENODEV/ENOENT/EOF/POLLHUP/POLLNVAL) ASLA başarı değildir; fail-closed STOP."""
    lock = _sample_lock()
    syscalls = _FakeLinuxSyscallOps(
        pread_seq=[b"populated 1\nfrozen 0\n", pread_post],
        poll_seq=[poll_val],
    )
    dbus = _FakeSystemdDbusTransport(pump_batches=[_happy_dbus_signals(lock)])
    adapter = LinuxHostDualChannelAdapter(
        _adapter_config(lock),
        syscall_ops=syscalls,
        dbus_transport=dbus,
    )

    report = DualChannelCleanupObserver(_observer_config(), backend=adapter).observe_controlled_stop(
        lock
    )

    assert report.outcome == OUTCOME_STOPPED_FAIL_CLOSED, case_name
    assert report.stop_required is True
    assert report.populated_zero_observed is False
    assert report.reason == expected_reason
    assert syscalls.closed_fds == [42]
    assert dbus.closed_count == 1

    # Ek: UnitRemoved gelip JobRemoved yokken ENODEV -> REASON_EARLY_GC_UNVERIFIED
    if case_name == "enodev":
        syscalls2 = _FakeLinuxSyscallOps(
            pread_seq=[b"populated 1\nfrozen 0\n", OSError(errno.ENODEV, "gone")],
            poll_seq=[POLLERR_MASK],
        )
        dbus2 = _FakeSystemdDbusTransport(
            pump_batches=[(RawDbusSignal(signal_name=EVENT_UNIT_REMOVED, unit_name=lock.unit_name),)]
        )
        rep2 = DualChannelCleanupObserver(
            _observer_config(),
            backend=LinuxHostDualChannelAdapter(
                _adapter_config(lock), syscall_ops=syscalls2, dbus_transport=dbus2
            ),
        ).observe_controlled_stop(lock)
        assert rep2.outcome == OUTCOME_STOPPED_FAIL_CLOSED
        assert rep2.reason == REASON_EARLY_GC_UNVERIFIED

        # Stop öncesi open ENOENT -> fail-closed PRE_STOP_NOT_POPULATED, stop_called=False, close(-1) yok
        syscalls3 = _FakeLinuxSyscallOps(open_error=OSError(errno.ENOENT, "already gone"))
        dbus3 = _FakeSystemdDbusTransport()
        rep3 = DualChannelCleanupObserver(
            _observer_config(),
            backend=LinuxHostDualChannelAdapter(
                _adapter_config(lock), syscall_ops=syscalls3, dbus_transport=dbus3
            ),
        ).observe_controlled_stop(lock)
        assert rep3.outcome == OUTCOME_STOPPED_FAIL_CLOSED
        assert rep3.reason == REASON_PRE_STOP_NOT_POPULATED
        assert rep3.stop_called is False
        assert syscalls3.closed_fds == []


def test_h05_dbus_listener_disconnect_and_barrier_failure() -> None:
    """H05: D-Bus bariyer hatası ve stop sırasında listener kopması fail-closed STOP üretir."""
    lock = _sample_lock()

    # 5a. Subscribe başarısız -> ABORT_OBSERVER_NOT_READY, stop çağrılmaz
    syscalls1 = _FakeLinuxSyscallOps()
    dbus1 = _FakeSystemdDbusTransport(subscribe_error=RuntimeError("bus disconnected"))
    rep1 = DualChannelCleanupObserver(
        _observer_config(),
        backend=LinuxHostDualChannelAdapter(
            _adapter_config(lock), syscall_ops=syscalls1, dbus_transport=dbus1
        ),
    ).observe_controlled_stop(lock)
    assert rep1.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep1.reason == REASON_OBSERVER_NOT_READY
    assert rep1.stop_called is False
    assert dbus1.stop_calls == []
    assert syscalls1.closed_fds == [42]
    assert dbus1.closed_count == 1

    # 5b. Listener READY=False -> ABORT_OBSERVER_NOT_READY
    syscalls2 = _FakeLinuxSyscallOps()
    dbus2 = _FakeSystemdDbusTransport(listener_ready=False)
    rep2 = DualChannelCleanupObserver(
        _observer_config(),
        backend=LinuxHostDualChannelAdapter(
            _adapter_config(lock), syscall_ops=syscalls2, dbus_transport=dbus2
        ),
    ).observe_controlled_stop(lock)
    assert rep2.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep2.reason == REASON_OBSERVER_NOT_READY
    assert rep2.stop_called is False

    # 5c. Stop sonrası pump_events sırasında D-Bus kopması -> OBSERVER_STREAM_INCOMPLETE
    syscalls3 = _FakeLinuxSyscallOps()
    dbus3 = _FakeSystemdDbusTransport(pump_batches=[ConnectionResetError("dbus EOF")])
    rep3 = DualChannelCleanupObserver(
        _observer_config(),
        backend=LinuxHostDualChannelAdapter(
            _adapter_config(lock), syscall_ops=syscalls3, dbus_transport=dbus3
        ),
    ).observe_controlled_stop(lock)
    assert rep3.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep3.reason == REASON_OBSERVER_STREAM_INCOMPLETE
    assert syscalls3.closed_fds == [42]
    assert dbus3.closed_count == 1


def test_h06_missing_terminal_fields_and_spliced_properties_rejected() -> None:
    """H06: Eksik terminal alan ve iki ayrı PropertiesChanged olayından birleştirme reddedilir."""
    lock = _sample_lock()

    # 6a. Result alanı eksik
    missing_result_signals = (
        RawDbusSignal(
            signal_name=EVENT_PROPERTIES_CHANGED,
            unit_name=lock.unit_name,
            changed_properties={
                "InvocationID": lock.invocation_id,
                "ActiveState": "inactive",
                "SubState": "dead",
            },
        ),
        RawDbusSignal(
            signal_name=EVENT_JOB_REMOVED,
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
    )
    rep1 = DualChannelCleanupObserver(
        _observer_config(),
        backend=LinuxHostDualChannelAdapter(
            _adapter_config(lock),
            syscall_ops=_FakeLinuxSyscallOps(),
            dbus_transport=_FakeSystemdDbusTransport(pump_batches=[missing_result_signals]),
        ),
    ).observe_controlled_stop(lock)
    assert rep1.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep1.reason == REASON_TERMINAL_STATE_CONFLICT

    # 6b. İki parçalı PropertiesChanged (biri InvocationID+ActiveState, diğeri SubState+Result) -> RED
    spliced_signals = (
        RawDbusSignal(
            signal_name=EVENT_PROPERTIES_CHANGED,
            unit_name=lock.unit_name,
            changed_properties={
                "InvocationID": lock.invocation_id,
                "ActiveState": "inactive",
            },
        ),
        RawDbusSignal(
            signal_name=EVENT_PROPERTIES_CHANGED,
            unit_name=lock.unit_name,
            changed_properties={
                "SubState": "dead",
                "Result": "success",
            },
        ),
        RawDbusSignal(
            signal_name=EVENT_JOB_REMOVED,
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
    )
    rep2 = DualChannelCleanupObserver(
        _observer_config(),
        backend=LinuxHostDualChannelAdapter(
            _adapter_config(lock),
            syscall_ops=_FakeLinuxSyscallOps(),
            dbus_transport=_FakeSystemdDbusTransport(pump_batches=[spliced_signals]),
        ),
    ).observe_controlled_stop(lock)
    assert rep2.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep2.reason == REASON_TERMINAL_STATE_CONFLICT


def test_h07_proc_stat_pid_reuse_pgid_sid_and_malformed_stat() -> None:
    """H07: /proc/<pid>/stat PID reuse, PGID/SID uyuşmazlığı, P6S4B-03 ve bozuk stat koruması."""
    lock = _sample_lock()

    # 7a. Pre-stop PID reuse (farklı starttime) -> PID_REUSED_ABORT, NO_MUTATION
    dbus_reuse = _FakeSystemdDbusTransport()
    rep_reuse = DualChannelCleanupObserver(
        _observer_config(),
        backend=LinuxHostDualChannelAdapter(
            _adapter_config(lock),
            syscall_ops=_FakeLinuxSyscallOps(
                proc_stat_seq=[_format_proc_stat(starttime=lock.leader_start_time_ticks + 99)]
            ),
            dbus_transport=dbus_reuse,
        ),
    ).observe_controlled_stop(lock)
    assert rep_reuse.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_reuse.reason == REASON_PID_REUSED_ABORT
    assert rep_reuse.stop_called is False
    assert dbus_reuse.stop_calls == []

    # 7b. Pre-stop PGID/SID uyuşmazlığı -> IDENTITY_MISMATCH_ABORT, NO_MUTATION
    rep_pgid = DualChannelCleanupObserver(
        _observer_config(),
        backend=LinuxHostDualChannelAdapter(
            _adapter_config(lock),
            syscall_ops=_FakeLinuxSyscallOps(
                proc_stat_seq=[_format_proc_stat(pgid=lock.leader_pgid + 1)]
            ),
            dbus_transport=_FakeSystemdDbusTransport(),
        ),
    ).observe_controlled_stop(lock)
    assert rep_pgid.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_pgid.reason == REASON_IDENTITY_MISMATCH_ABORT
    assert rep_pgid.stop_called is False

    # 7c. Post-stop lider aynı starttime ile canlıyken populated 0 -> P6S4B-03 çelişkisi
    rep_alive = DualChannelCleanupObserver(
        _observer_config(),
        backend=LinuxHostDualChannelAdapter(
            _adapter_config(lock),
            syscall_ops=_FakeLinuxSyscallOps(
                proc_stat_seq=[_format_proc_stat(), _format_proc_stat()]
            ),
            dbus_transport=_FakeSystemdDbusTransport(pump_batches=[_happy_dbus_signals(lock)]),
        ),
    ).observe_controlled_stop(lock)
    assert rep_alive.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_alive.reason == REASON_LEADER_ALIVE_GROUP_EMPTY

    # 7d. Bozuk / kırpılmış / EACCES /proc/<pid>/stat -> IDENTITY_PROBE_INCOMPLETE
    rep_eacces = DualChannelCleanupObserver(
        _observer_config(),
        backend=LinuxHostDualChannelAdapter(
            _adapter_config(lock),
            syscall_ops=_FakeLinuxSyscallOps(
                proc_stat_seq=[PermissionError(errno.EACCES, "denied")]
            ),
            dbus_transport=_FakeSystemdDbusTransport(),
        ),
    ).observe_controlled_stop(lock)
    assert rep_eacces.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_eacces.reason == REASON_IDENTITY_PROBE_INCOMPLETE

    # Doğrudan parse_proc_stat sınır testleri
    assert parse_proc_stat("8754 (weird (comm) name) S 1 8754 8754 " + "0 " * 15 + "68364", 8754).exists is True
    assert parse_proc_stat("9999 (sleep) S 1 8754 8754 " + "0 " * 15 + "68364", 8754).probe_error is not None
    assert parse_proc_stat("8754 (sleep) S 1 8754", 8754).probe_error is not None
    assert parse_proc_stat("", 8754).probe_error is not None


def test_h08_foreign_unit_and_wrong_control_group_blocked() -> None:
    """H08: Yabancı unit, yanlış ControlGroup ve yabancı D-Bus sinyalleri fail-closed engellenir."""
    lock = _sample_lock()
    syscalls = _FakeLinuxSyscallOps()
    dbus = _FakeSystemdDbusTransport()
    adapter = LinuxHostDualChannelAdapter(
        _adapter_config(lock),
        syscall_ops=syscalls,
        dbus_transport=dbus,
    )

    # 8a. Yetkilendirilmemiş yabancı unit / invocation / control_group / pid -> anında blok
    with pytest.raises(DualChannelObserverBlockedError, match="FOREIGN_UNIT_BLOCKED"):
        adapter.prepare_dbus_observer("other-unit.service", lock.invocation_id)
    with pytest.raises(DualChannelObserverBlockedError, match="FOREIGN_INVOCATION_BLOCKED"):
        adapter.prepare_dbus_observer(lock.unit_name, "ffffffffffffffffffffffffffffffff")
    with pytest.raises(DualChannelObserverBlockedError, match="FOREIGN_CONTROL_GROUP_BLOCKED"):
        adapter.open_cgroup_events_fd(
            "/user.slice/user-1000.slice/user@1000.service/app.slice/other-unit.service"
        )
    with pytest.raises(DualChannelObserverBlockedError, match="FOREIGN_PID_BLOCKED"):
        adapter.probe_leader_proc(lock.leader_pid + 1)
    assert syscalls.opened_paths == []
    assert dbus.stop_calls == []

    # 8b. Geçersiz veya kullanıcı ağacı dışı ControlGroup yolları reddedilir
    bad_paths = (
        "/system.slice/foo.service",
        "/user.slice/user-0.slice/user@0.service/app.slice/foo.service",
        "/user.slice/user-1000.slice/user@1000.service/../system.slice/foo.service",
        "/user.slice/user-1000.slice/user@1000.service//app.slice/foo.service",
        "/user.slice/user-1000.slice/user@1000.service/app.slice/foo.service/",
        "/user.slice/user-1000.slice/user@1000.service/app.slice/foo.service\x00",
    )
    for bad in bad_paths:
        assert validate_strict_cgroup_control_group(bad, 1000) is False
        with pytest.raises(DualChannelObserverConfigError):
            resolve_cgroup_events_path("/sys/fs/cgroup", bad, 1000)

    # 8c. Yalnız yabancı birimden gelen D-Bus sinyalleri hedef birimi doğrulayamaz -> STOP
    foreign_signals = (
        RawDbusSignal(
            signal_name=EVENT_PROPERTIES_CHANGED,
            unit_name="foreign.service",
            changed_properties={
                "InvocationID": lock.invocation_id,
                "ActiveState": "inactive",
                "SubState": "dead",
                "Result": "success",
            },
        ),
        RawDbusSignal(
            signal_name=EVENT_JOB_REMOVED,
            unit_name="foreign.service",
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
    )
    rep_foreign = DualChannelCleanupObserver(
        _observer_config(),
        backend=LinuxHostDualChannelAdapter(
            _adapter_config(lock),
            syscall_ops=_FakeLinuxSyscallOps(),
            dbus_transport=_FakeSystemdDbusTransport(pump_batches=[foreign_signals]),
        ),
    ).observe_controlled_stop(lock)
    assert rep_foreign.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_foreign.reason == REASON_STOP_JOB_UNVERIFIED


def test_h09_fd_identity_mismatch_st_dev_st_ino_fail_closed() -> None:
    """H09: Açık FD'nin (st_dev, st_ino) kimliği değişirse fail-closed FD_IDENTITY_MISMATCH_STOP."""
    lock = _sample_lock()

    # Stop sonrası fstat farklı inode döndürüyor
    syscalls = _FakeLinuxSyscallOps(
        fstat_seq=[
            FdStatIdentity(st_dev=25, st_ino=9001),  # open
            FdStatIdentity(st_dev=25, st_ino=9001),  # initial read
            FdStatIdentity(st_dev=25, st_ino=9999),  # post-stop read -> MISMATCH
        ]
    )
    dbus = _FakeSystemdDbusTransport(pump_batches=[_happy_dbus_signals(lock)])
    report = DualChannelCleanupObserver(
        _observer_config(),
        backend=LinuxHostDualChannelAdapter(
            _adapter_config(lock), syscall_ops=syscalls, dbus_transport=dbus
        ),
    ).observe_controlled_stop(lock)

    assert report.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert report.reason == REASON_FD_IDENTITY_MISMATCH
    assert syscalls.closed_fds == [42]
    assert dbus.closed_count == 1


def test_h10_corrupt_timestamps_and_stop_job_path_validation() -> None:
    """H10: Bozuk/sonlu olmayan zaman damgaları ve geçersiz StopUnit job_path fail-closed reddedilir."""
    lock = _sample_lock()

    # 10a. D-Bus sinyalinde NaN zaman damgası -> OBSERVER_STREAM_INCOMPLETE
    bad_ts_signals = (
        RawDbusSignal(
            signal_name=EVENT_PROPERTIES_CHANGED,
            observed_mono=float("nan"),
            unit_name=lock.unit_name,
            changed_properties={
                "InvocationID": lock.invocation_id,
                "ActiveState": "inactive",
                "SubState": "dead",
                "Result": "success",
            },
        ),
    )
    rep_nan = DualChannelCleanupObserver(
        _observer_config(),
        backend=LinuxHostDualChannelAdapter(
            _adapter_config(lock),
            syscall_ops=_FakeLinuxSyscallOps(),
            dbus_transport=_FakeSystemdDbusTransport(pump_batches=[bad_ts_signals]),
        ),
    ).observe_controlled_stop(lock)
    assert rep_nan.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_nan.reason == REASON_OBSERVER_STREAM_INCOMPLETE

    # 10b. Bozuk job_path -> STOP_UNIT_CALL_FAILED
    rep_bad_path = DualChannelCleanupObserver(
        _observer_config(),
        backend=LinuxHostDualChannelAdapter(
            _adapter_config(lock),
            syscall_ops=_FakeLinuxSyscallOps(),
            dbus_transport=_FakeSystemdDbusTransport(
                stop_reply=RawDbusStopReply(ok=True, job_id=77, job_path="/invalid/path")
            ),
        ),
    ).observe_controlled_stop(lock)
    assert rep_bad_path.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_bad_path.reason == REASON_STOP_CALL_FAILED

    # 10c. job_id ile job_path uyuşmazlığı -> STOP_UNIT_CALL_FAILED
    rep_mismatch = DualChannelCleanupObserver(
        _observer_config(),
        backend=LinuxHostDualChannelAdapter(
            _adapter_config(lock),
            syscall_ops=_FakeLinuxSyscallOps(),
            dbus_transport=_FakeSystemdDbusTransport(
                stop_reply=RawDbusStopReply(
                    ok=True,
                    job_id=88,
                    job_path="/org/freedesktop/systemd1/job/77",
                )
            ),
        ),
    ).observe_controlled_stop(lock)
    assert rep_mismatch.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_mismatch.reason == REASON_STOP_CALL_FAILED


    # 10d. Bozuk CLOCK_MONOTONIC (NaN) -> OBSERVER_STREAM_INCOMPLETE
    rep_bad_clock = DualChannelCleanupObserver(
        _observer_config(),
        backend=LinuxHostDualChannelAdapter(
            _adapter_config(lock),
            syscall_ops=_FakeLinuxSyscallOps(mono_seq=[float("nan")]),
            dbus_transport=_FakeSystemdDbusTransport(),
        ),
    ).observe_controlled_stop(lock)
    assert rep_bad_clock.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_bad_clock.reason == REASON_OBSERVER_STREAM_INCOMPLETE


def test_h11_poll_timeout_and_residual_descendants_fail_closed() -> None:
    """H11: poll zaman aşımında populated 1 kalırsa RESIDUAL_DESCENDANTS_ALIVE; geçici 1->0 geçişi okunur."""
    lock = _sample_lock()

    # 11a. Timeout (poll_fd -> 0) ve hâlâ populated 1 -> RESIDUAL_DESCENDANTS_ALIVE
    syscalls_to = _FakeLinuxSyscallOps(
        pread_seq=[b"populated 1\nfrozen 0\n", b"populated 1\nfrozen 0\n"],
        poll_seq=[0],
    )
    rep_to = DualChannelCleanupObserver(
        _observer_config(),
        backend=LinuxHostDualChannelAdapter(
            _adapter_config(lock),
            syscall_ops=syscalls_to,
            dbus_transport=_FakeSystemdDbusTransport(pump_batches=[_happy_dbus_signals(lock)]),
        ),
    ).observe_controlled_stop(lock)
    assert rep_to.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_to.reason == REASON_RESIDUAL_DESCENDANTS_ALIVE

    # 11b. İlk POLLPRI'da hâlâ populated 1, ikinci POLLPRI'da populated 0 -> doğrulanır
    syscalls_retry = _FakeLinuxSyscallOps(
        pread_seq=[
            b"populated 1\nfrozen 0\n",  # initial
            b"populated 1\nfrozen 0\n",  # 1. poll wakeup (henüz boşalmadı)
            b"populated 0\nfrozen 0\n",  # 2. poll wakeup (boşaldı)
        ],
        poll_seq=[POLLPRI_MASK, POLLPRI_MASK],
    )
    rep_ok = DualChannelCleanupObserver(
        _observer_config(),
        backend=LinuxHostDualChannelAdapter(
            _adapter_config(lock),
            syscall_ops=syscalls_retry,
            dbus_transport=_FakeSystemdDbusTransport(pump_batches=[_happy_dbus_signals(lock)]),
        ),
    ).observe_controlled_stop(lock)
    assert rep_ok.outcome == OUTCOME_CLEANUP_VERIFIED_MOCK
    assert len(syscalls_retry.poll_calls) == 2


def test_h12_resource_cleanup_and_idempotent_close_even_on_errors() -> None:
    """H12: Kapatma hatası olsa dahi her iki kaynak kapatılır, çift close yapılmaz, fstat hatasında FD sızmaz."""
    lock = _sample_lock()

    # 12a. fd close hata verse bile dbus close yine de çağrılır ve çift close olmaz
    syscalls = _FakeLinuxSyscallOps(close_error=OSError(errno.EBADF, "already closed"))
    dbus = _FakeSystemdDbusTransport(close_error=RuntimeError("dbus close failed"))
    adapter = LinuxHostDualChannelAdapter(
        _adapter_config(lock), syscall_ops=syscalls, dbus_transport=dbus
    )
    rep = DualChannelCleanupObserver(_observer_config(), backend=adapter).observe_controlled_stop(
        lock
    )
    assert rep.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep.reason == REASON_STOP_JOB_UNVERIFIED
    assert syscalls.closed_fds == [42]
    assert dbus.closed_count == 1
    assert len(adapter.close_errors) == 2

    # İkinci kez close_observers çağrısı FD'yi tekrar kapatmaz
    adapter.close_observers(None)
    assert syscalls.closed_fds == [42]
    assert dbus.closed_count == 1

    # 12b. open_readonly sonrası fstat hata verirse açılan FD anında kapatılır (sızıntı yok)
    syscalls_fstat_err = _FakeLinuxSyscallOps(
        fstat_seq=[OSError(errno.EIO, "fstat failed")]
    )
    adapter2 = LinuxHostDualChannelAdapter(
        _adapter_config(lock),
        syscall_ops=syscalls_fstat_err,
        dbus_transport=_FakeSystemdDbusTransport(),
    )
    handle = adapter2.open_cgroup_events_fd(lock.control_group)
    assert handle.fd_id == -1
    assert syscalls_fstat_err.closed_fds == [42]


def test_h13_static_ast_guards_no_forbidden_primitives_and_honest_summary() -> None:
    """H13: Statik AST denetimi yasak çağrı/import olmadığını ve üretim yolunun dokunulmadığını doğrular."""
    repo_root = Path(__file__).resolve().parents[1]
    adapter_path = repo_root / "qit_solver" / "p6_s5_linux_host_adapter.py"
    http_exec_path = repo_root / "qit_solver" / "http_execution.py"

    tree = ast.parse(adapter_path.read_text(encoding="utf-8"))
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
        f"Yasak import tespit edildi: {imported_roots & forbidden_imports}"
    )
    assert used_names.isdisjoint(forbidden_calls_or_attrs), (
        f"Yasak OS yazma/sinyal sembolü tespit edildi: {used_names & forbidden_calls_or_attrs}"
    )

    # Üretim yürütücüsü yeni adaptörü veya pasif gözlemciyi içe aktarmaz
    http_exec_src = http_exec_path.read_text(encoding="utf-8")
    assert "p6_s5_linux_host_adapter" not in http_exec_src
    assert "p6_s5_dual_channel_observer" not in http_exec_src

    # Dürüst sınır özeti kontrolleri
    summary = build_host_adapter_boundary_summary()
    assert summary["adapter_status"] == HOST_ADAPTER_STATUS
    assert summary["full_status"] == FULL_STATUS_BANNER
    assert summary["feature_enabled_by_default"] is False
    assert summary["allow_real_os_calls_by_default"] is False
    assert summary["configured_rlimit_as_mib"] == DEFAULT_RLIMIT_AS_MIB
    assert summary["blocked_candidate_mib"] == BLOCKED_CANDIDATE_1152_MIB
    assert summary["canonical_problem_sha256"] == CANONICAL_PROBLEM_SHA256
    assert summary["real_os_dual_channel_status"] == REAL_OS_DUAL_CHANNEL_STATUS
    assert summary["stage1a_real_host_status"] == STAGE1A_REAL_HOST_STATUS
    assert summary["real_hard_kill_cleanup_status"] == REAL_HARD_KILL_CLEANUP_STATUS
    assert summary["dbus_transport_status"] == DBUS_TRANSPORT_STATUS == "TRANSPORT_NOT_IMPLEMENTED"
    assert summary["host_test_readiness_status"] == HOST_TEST_READINESS_STATUS == "HOST_TEST_BLOCKED"


def test_h14_unified_wall_clock_deadline_no_serial_double_budget() -> None:
    """H14 (S2O-04): Cgroup ve D-Bus tek 6.0s duvar saati bütçesini paylaşır; seri 6s+6s yapılmaz."""
    lock = _sample_lock()

    class _ClockAdvancingSyscalls(_FakeLinuxSyscallOps):
        def __init__(self, *, step_on_poll: float) -> None:
            super().__init__(
                pread_seq=[b"populated 1\nfrozen 0\n", b"populated 1\nfrozen 0\n"],
                poll_seq=[0],
            )
            self.step_on_poll = step_on_poll
            self.now = 100.0

        def monotonic(self) -> float:
            return self.now

        def poll_fd(self, fd: int, event_mask: int, timeout_ms: int) -> int:
            self.poll_calls.append((fd, event_mask, timeout_ms))
            # Her poll dilimi saati ileri taşır (ör. 1.5s) — tek 6.0s pencereyi doldurur
            self.now = round(self.now + self.step_on_poll, 6)
            return 0

    class _RecordingDbusTransport(_FakeSystemdDbusTransport):
        def __init__(self) -> None:
            super().__init__(pump_batches=[])
            self.pump_timeouts: List[float] = []

        def pump_events(self, timeout_seconds: float) -> Sequence[RawDbusSignal]:
            self.pump_timeouts.append(timeout_seconds)
            return ()

    syscalls = _ClockAdvancingSyscalls(step_on_poll=1.5)
    dbus = _RecordingDbusTransport()
    cfg = LinuxHostAdapterConfig(
        enabled=True,
        allow_real_os_calls=False,
        authorization=_sample_auth(lock),
        poll_slice_seconds=0.05,
    )
    adapter = LinuxHostDualChannelAdapter(cfg, syscall_ops=syscalls, dbus_transport=dbus)
    report = DualChannelCleanupObserver(_observer_config(), backend=adapter).observe_controlled_stop(
        lock
    )

    assert report.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert report.reason == REASON_RESIDUAL_DESCENDANTS_ALIVE

    # 1) Hiçbir poll_fd çağrısı 50ms dilimini (ve asla 6000ms tam pencereyi) aşmamalı
    assert len(syscalls.poll_calls) == 4  # 4 * 1.5s = 6.0s tek bütçe
    assert all(0 < timeout_ms <= 50 for _, _, timeout_ms in syscalls.poll_calls)

    # 2) Toplam duvar saati bütçesi tek pencere (6.0s) ile sınırlıdır (seri 12.0s yok)
    assert syscalls.now == pytest.approx(106.0)

    # 3) Bütçe tükendikten sonraki son D-Bus tahliyesi yeni 6.0s pencere açmaz (timeout == 0.0)
    assert len(dbus.pump_timeouts) >= 2
    assert dbus.pump_timeouts[0] == 0.0  # İlk poll öncesi anlık tahliye
    assert dbus.pump_timeouts[-1] == 0.0  # Bütçe dolduktan sonra yalnızca non-blocking tahliye
    assert sum(dbus.pump_timeouts) <= 0.05


def test_h15_fast_unit_removed_race_and_concurrent_callback_buffer() -> None:
    """H15 (S2O-04): Hızlı UnitRemoved yarışı dönüşümlü pompa ve eşzamanlı callback ile kaçırılmaz."""
    lock = _sample_lock()

    # 15a. Zaman yarışı mock'u: 1. cgroup poll'dan sonra 2. poll'dan önce D-Bus pompalanmazsa
    #      hızlı UnitRemoved sinyalleri düşürülür (seri poll->collect olsaydı kaybolurdu).
    race_state = {"poll_count": 0, "dropped": False, "delivered": False}

    class _RaceSyscalls(_FakeLinuxSyscallOps):
        def __init__(self) -> None:
            super().__init__(
                pread_seq=[
                    b"populated 1\nfrozen 0\n",  # initial
                    b"populated 1\nfrozen 0\n",  # 1. poll wakeup
                    b"populated 0\nfrozen 0\n",  # 2. poll wakeup
                ],
                poll_seq=[POLLPRI_MASK, POLLPRI_MASK],
            )

        def poll_fd(self, fd: int, event_mask: int, timeout_ms: int) -> int:
            race_state["poll_count"] += 1
            if race_state["poll_count"] >= 2 and not race_state["delivered"]:
                race_state["dropped"] = True
            return super().poll_fd(fd, event_mask, timeout_ms)

    class _RaceDbusTransport(_FakeSystemdDbusTransport):
        def pump_events(self, timeout_seconds: float) -> Sequence[RawDbusSignal]:
            # Sinyaller 1. cgroup poll'dan hemen sonra hazır; 2. poll'dan önce pompalanmalı
            if race_state["poll_count"] == 1 and not race_state["delivered"] and not race_state["dropped"]:
                race_state["delivered"] = True
                return _happy_dbus_signals(lock)
            return ()

    syscalls_race = _RaceSyscalls()
    dbus_race = _RaceDbusTransport()
    rep_race = DualChannelCleanupObserver(
        _observer_config(),
        backend=LinuxHostDualChannelAdapter(
            _adapter_config(lock),
            syscall_ops=syscalls_race,
            dbus_transport=dbus_race,
        ),
    ).observe_controlled_stop(lock)

    assert race_state["dropped"] is False
    assert race_state["delivered"] is True
    assert rep_race.outcome == OUTCOME_CLEANUP_VERIFIED_MOCK
    assert rep_race.unit_removed_observed is True
    assert rep_race.job_removed_done_observed is True
    assert rep_race.populated_zero_observed is True

    # 15b. Eşzamanlı callback tamponu: poll_fd yürütülürken bağımsız callback üzerinden
    #      gelen sinyaller self._lock ile güvenle tamponlanır ve korele edilir.
    dbus_cb = _FakeSystemdDbusTransport(pump_batches=[])

    class _ConcurrentCallbackSyscalls(_FakeLinuxSyscallOps):
        def poll_fd(self, fd: int, event_mask: int, timeout_ms: int) -> int:
            assert dbus_cb._callback is not None
            for sig in _happy_dbus_signals(lock):
                dbus_cb._callback(sig)
            return super().poll_fd(fd, event_mask, timeout_ms)

    rep_cb = DualChannelCleanupObserver(
        _observer_config(),
        backend=LinuxHostDualChannelAdapter(
            _adapter_config(lock),
            syscall_ops=_ConcurrentCallbackSyscalls(),
            dbus_transport=dbus_cb,
        ),
    ).observe_controlled_stop(lock)
    assert rep_cb.outcome == OUTCOME_CLEANUP_VERIFIED_MOCK
    assert rep_cb.unit_removed_observed is True
    assert rep_cb.job_removed_done_observed is True
    assert rep_cb.populated_zero_observed is True


def test_h16_s2o_01_02_03_operator_report_and_blocker_contracts() -> None:
    """H16 (S2O-01/02/03): Operatör raporu 1A sınırlarını korur, reset-failed/|| true içermez ve blokeri beyan eder."""
    repo_root = Path(__file__).resolve().parents[1]
    report_path = repo_root / "docs" / "reports" / "P6_S5_S2O_LINUX_HOST_ADAPTER_NO_REAL_RUN.md"
    text = report_path.read_text(encoding="utf-8")

    # S2O-01: Tüm zorunlu Aşama 1A güvenlik sınırları ve Type=exec gerekçesi mevcut olmalı
    for required_token in (
        "--service-type=exec",
        "--property=MemoryMax=64M",
        "--property=MemorySwapMax=0",
        "--property=TasksMax=4",
        "--property=LimitAS=512M",
        "--property=RuntimeMaxSec=30s",
        "--property=TimeoutStopSec=5s",
        "--property=KillMode=control-group",
        "/bin/sleep 20",
        "ZERO_TOUCH/ABORT",
    ):
        assert required_token in text, f"S2O-01 eksik güvenlik sınırı/kuralı: {required_token}"

    # S2O-01 & S2O-02: Bash kod bloklarında '|| true' veya çalıştırılabilir 'reset-failed' kesinlikle olmamalı
    in_bash = False
    bash_lines: List[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```bash"):
            in_bash = True
            continue
        if in_bash and stripped.startswith("```"):
            in_bash = False
            continue
        if in_bash:
            bash_lines.append(line)

    bash_content = "\n".join(
        line for line in bash_lines if not line.strip().startswith("#")
    )
    assert "|| true" not in bash_content, "S2O-01 ihlali: bash bloğunda '|| true' hata gizleyemez"
    assert "reset-failed" not in bash_content, (
        "S2O-02 ihlali: bash bloğunda yasaklı 'reset-failed' komutu bulunamaz"
    )
    assert "NO_MUTATION / OPERATOR_ALERT" in text

    # S2O-03: Gerçek D-Bus taşıyıcısı eksikliği açık BLOCKED olarak raporlanmalı
    assert "TRANSPORT_NOT_IMPLEMENTED" in text
    assert "HOST_TEST_BLOCKED" in text
    assert "TRANSPORT_NOT_IMPLEMENTED" in FULL_STATUS_BANNER
    assert "HOST_TEST_BLOCKED" in FULL_STATUS_BANNER
