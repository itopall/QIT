"""P6/S5/S2-n: Çift-kanallı pasif gözlem modülü için ağsız ve süreçsiz saf bellek mock testleri.

Bu test paketi:
- `autouse=True` koruyucu fixture ile gerçek alt süreç, OS sinyali, `os.open`,
  `os.pread`, `select.poll`, D-Bus modül içe aktarmaları, ağ soketi ve HTTP
  çağrılarını anında engeller.
- Yalnızca saf bellek içi korelasyon durum makinesini ve fail-closed STOP kurallarını
  doğrular (`MOCK_ONLY_AGENT_REPORTED / CI_UNVERIFIED`).
- Gerçek Linux/systemd OS kanıtı DEĞİLDİR (`REAL_OS_DUAL_CHANNEL_STATUS == "UNVERIFIED"`).
"""
from __future__ import annotations

import ast
import asyncio
import builtins
import os
from pathlib import Path
import select
import socket
import subprocess
from typing import List, Optional, Tuple
import urllib.request

import pytest

from qit_solver.p6_s5_dual_channel_observer import (
    BLOCKED_CANDIDATE_1152_MIB,
    CANONICAL_PROBLEM_SHA256,
    DEFAULT_RLIMIT_AS_MIB,
    EVIDENCE_PROVENANCE_MOCK,
    EVENT_JOB_REMOVED,
    EVENT_PROPERTIES_CHANGED,
    EVENT_STREAM_ERROR,
    EVENT_TERMINAL_SNAPSHOT,
    EVENT_UNIT_REMOVED,
    OUTCOME_CLEANUP_VERIFIED_MOCK,
    OUTCOME_STOPPED_FAIL_CLOSED,
    REAL_HARD_KILL_CLEANUP_STATUS,
    REAL_OS_DUAL_CHANNEL_STATUS,
    REASON_CLEANUP_INDETERMINATE_UNKNOWN,
    REASON_EARLY_EXIT_OR_TIMELINE_CONFLICT,
    REASON_EARLY_GC_UNVERIFIED,
    REASON_FD_IDENTITY_MISMATCH,
    REASON_IDENTITY_MISMATCH_ABORT,
    REASON_LEADER_ALIVE_GROUP_EMPTY,
    REASON_OBSERVER_NOT_READY,
    REASON_OBSERVER_STREAM_INCOMPLETE,
    REASON_PID_REUSED_ABORT,
    REASON_RESIDUAL_DESCENDANTS_ALIVE,
    REASON_STOP_JOB_UNVERIFIED,
    REASON_TERMINAL_STATE_CONFLICT,
    STAGE1A_REAL_HOST_STATUS,
    CgroupEventRead,
    CgroupFdHandle,
    DbusBarrierStatus,
    DbusEvent,
    DualChannelBackend,
    DualChannelCleanupObserver,
    DualChannelObserverBlockedError,
    DualChannelObserverConfig,
    DualChannelObserverConfigError,
    InertDualChannelBackend,
    LeaderProcProbe,
    StopUnitResponse,
    UnitOwnershipLock,
    build_honest_boundary_summary,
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
    """Gerçek süreç, sinyal, os.open, poll, D-Bus veya ağ çağrısı yapılırsa testi anında düşür."""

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
    if hasattr(os, "pread"):
        monkeypatch.setattr(os, "pread", _forbid("os.pread"))
    monkeypatch.setattr(os, "kill", _forbid("os.kill"))
    monkeypatch.setattr(os, "killpg", _forbid("os.killpg"))
    if hasattr(select, "poll"):
        monkeypatch.setattr(select, "poll", _forbid("select.poll"))
    monkeypatch.setattr(socket.socket, "connect", _forbid("socket.socket.connect"))
    monkeypatch.setattr(socket, "create_connection", _forbid("socket.create_connection"))
    monkeypatch.setattr(urllib.request, "urlopen", _forbid("urllib.request.urlopen"))


def _sample_lock() -> UnitOwnershipLock:
    return UnitOwnershipLock(
        unit_name="qit-stage1-noop-20261119T220718Z-22876365.service",
        invocation_id="0812e5202dd74901bccea0fdc0159a80",
        control_group=(
            "/user.slice/user-1000.slice/user@1000.service/app.slice/"
            "qit-stage1-noop-20261119T220718Z-22876365.service"
        ),
        uid=1000,
        leader_pid=8754,
        leader_pgid=8754,
        leader_session_id=8754,
        leader_start_time_ticks=68364,
    )


class _FakeDualChannelBackend(DualChannelBackend):
    """Saf bellek içi deterministik çift-kanallı sahte backend."""

    def __init__(
        self,
        *,
        lock: UnitOwnershipLock,
        initial_read: Optional[CgroupEventRead] = None,
        barrier: Optional[DbusBarrierStatus] = None,
        pre_probe: Optional[LeaderProcProbe] = None,
        stop_resp: Optional[StopUnitResponse] = None,
        post_cg_read: Optional[CgroupEventRead] = None,
        dbus_events: Optional[Tuple[DbusEvent, ...]] = None,
        post_probe: Optional[LeaderProcProbe] = None,
    ) -> None:
        self.lock = lock
        self.handle = CgroupFdHandle(
            fd_id=42,
            st_dev=25,
            st_ino=9001,
            control_group=lock.control_group,
        )
        self.initial_read = initial_read or CgroupEventRead(
            fd_id=42,
            st_dev=25,
            st_ino=9001,
            observed_mono=100.0,
            raw_text="populated 1\nfrozen 0\n",
        )
        self.barrier = barrier or DbusBarrierStatus(
            subscribed=True,
            match_rules_installed=True,
            listener_ready=True,
            ready_mono=100.1,
        )
        self.pre_probe = pre_probe or LeaderProcProbe(
            pid=lock.leader_pid,
            exists=True,
            observed_start_time_ticks=lock.leader_start_time_ticks,
            observed_pgid=lock.leader_pgid,
            observed_session_id=lock.leader_session_id,
        )
        self.stop_resp = stop_resp or StopUnitResponse(
            ok=True,
            called_mono=100.2,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
        )
        self.post_cg_read = post_cg_read or CgroupEventRead(
            fd_id=42,
            st_dev=25,
            st_ino=9001,
            observed_mono=100.35,
            raw_text="populated 0\nfrozen 0\n",
            poll_revents=("POLLPRI",),
        )
        self.dbus_events = (
            dbus_events
            if dbus_events is not None
            else (
                DbusEvent(
                    kind=EVENT_PROPERTIES_CHANGED,
                    observed_mono=100.32,
                    unit_name=lock.unit_name,
                    invocation_id=lock.invocation_id,
                    active_state="inactive",
                    sub_state="dead",
                    result="success",
                ),
                DbusEvent(
                    kind=EVENT_JOB_REMOVED,
                    observed_mono=100.34,
                    unit_name=lock.unit_name,
                    job_id=77,
                    job_path="/org/freedesktop/systemd1/job/77",
                    job_result="done",
                ),
                DbusEvent(
                    kind=EVENT_UNIT_REMOVED,
                    observed_mono=100.36,
                    unit_name=lock.unit_name,
                ),
            )
        )
        self.post_probe = post_probe or LeaderProcProbe(
            pid=lock.leader_pid,
            exists=False,
        )
        self._probe_calls = 0
        self.stop_calls: List[str] = []
        self.closed_handles: List[Optional[CgroupFdHandle]] = []

    def open_cgroup_events_fd(self, control_group: str) -> CgroupFdHandle:
        return self.handle

    def read_cgroup_events_initial(self, handle: CgroupFdHandle) -> CgroupEventRead:
        return self.initial_read

    def prepare_dbus_observer(self, unit_name: str, invocation_id: str) -> DbusBarrierStatus:
        return self.barrier

    def probe_leader_proc(self, pid: int) -> LeaderProcProbe:
        self._probe_calls += 1
        return self.pre_probe if self._probe_calls == 1 else self.post_probe

    def call_stop_unit(self, unit_name: str) -> StopUnitResponse:
        self.stop_calls.append(unit_name)
        return self.stop_resp

    def poll_and_read_cgroup_events(
        self,
        handle: CgroupFdHandle,
        *,
        timeout_seconds: float,
    ) -> CgroupEventRead:
        return self.post_cg_read

    def collect_dbus_events(
        self,
        unit_name: str,
        *,
        timeout_seconds: float,
    ) -> Tuple[DbusEvent, ...]:
        return self.dbus_events

    def close_observers(self, handle: Optional[CgroupFdHandle]) -> None:
        self.closed_handles.append(handle)


def _enabled_config() -> DualChannelObserverConfig:
    return DualChannelObserverConfig(enabled=True)


@pytest.mark.parametrize("late_field", ["terminal", "response", "unit_removed"])
def test_262_late_evidence_cannot_create_mock_cleanup_pass(late_field: str) -> None:
    """The shared six-second window includes terminal evidence and StopUnit response."""
    lock = _sample_lock()
    backend = _FakeDualChannelBackend(lock=lock)
    if late_field == "terminal":
        backend.dbus_events = (
            DbusEvent(kind=EVENT_JOB_REMOVED, observed_mono=100.34,
                      unit_name=lock.unit_name, job_id=77,
                      job_path="/org/freedesktop/systemd1/job/77", job_result="done"),
            DbusEvent(kind=EVENT_PROPERTIES_CHANGED, observed_mono=106.201,
                      unit_name=lock.unit_name, invocation_id=lock.invocation_id,
                      active_state="inactive", sub_state="dead", result="success"),
        )
    elif late_field == "response":
        backend.stop_resp = StopUnitResponse(ok=True, called_mono=100.2,
            response_mono=106.201, job_id=77,
            job_path="/org/freedesktop/systemd1/job/77")
    else:
        backend.dbus_events = (*backend.dbus_events[:-1],
            DbusEvent(kind=EVENT_UNIT_REMOVED, observed_mono=106.201,
                      unit_name=lock.unit_name))
    report = DualChannelCleanupObserver(_enabled_config(), backend=backend).observe_controlled_stop(lock)
    assert report.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert report.reason == REASON_CLEANUP_INDETERMINATE_UNKNOWN


def test_262_exact_window_boundary_is_inclusive_for_all_channels() -> None:
    lock = _sample_lock()
    backend = _FakeDualChannelBackend(lock=lock)
    backend.post_cg_read = CgroupEventRead(42, 25, 9001, 106.2, raw_text="populated 0\n")
    backend.dbus_events = (
        DbusEvent(kind=EVENT_PROPERTIES_CHANGED, observed_mono=106.2,
                  unit_name=lock.unit_name, invocation_id=lock.invocation_id,
                  active_state="inactive", sub_state="dead", result="success"),
        DbusEvent(kind=EVENT_JOB_REMOVED, observed_mono=106.2,
                  unit_name=lock.unit_name, job_id=77,
                  job_path="/org/freedesktop/systemd1/job/77", job_result="done"),
    )
    backend.stop_resp = StopUnitResponse(ok=True, called_mono=100.2,
        response_mono=106.2, job_id=77, job_path="/org/freedesktop/systemd1/job/77")
    report = DualChannelCleanupObserver(_enabled_config(), backend=backend).observe_controlled_stop(lock)
    assert report.outcome == OUTCOME_CLEANUP_VERIFIED_MOCK


def test_t01_happy_path_dual_channel_and_buffered_job_removed() -> None:
    """T01: Normal ve StopUnit cevabı öncesi tamponlanan JobRemoved ile CLEANUP_VERIFIED_MOCK."""
    lock = _sample_lock()

    # 1a. Normal olay sırası
    backend_normal = _FakeDualChannelBackend(lock=lock)
    obs_normal = DualChannelCleanupObserver(_enabled_config(), backend=backend_normal)
    rep = obs_normal.observe_controlled_stop(lock)

    assert rep.outcome == OUTCOME_CLEANUP_VERIFIED_MOCK
    assert rep.stop_required is False
    assert rep.pre_stop_populated_one is True
    assert rep.populated_zero_observed is True
    assert rep.job_removed_done_observed is True
    assert rep.buffered_job_removed_matched is False
    assert rep.terminal_state_verified is True
    assert rep.invocation_id_verified is True
    assert rep.leader_absent_verified is True
    assert rep.unit_removed_observed is True
    assert rep.real_os_dual_channel_status == REAL_OS_DUAL_CHANNEL_STATUS
    assert rep.stage1a_real_host_status == STAGE1A_REAL_HOST_STATUS
    assert rep.real_hard_kill_cleanup_status == REAL_HARD_KILL_CLEANUP_STATUS
    assert rep.evidence_provenance == EVIDENCE_PROVENANCE_MOCK
    assert len(backend_normal.closed_handles) == 1

    # 1b. StopUnit çağrısı sonrası ama dönüş cevabı (response_mono) öncesi tamponlanan
    # meşru JobRemoved olayı kabul edilmeli (called_mono <= t < response_mono)
    buffered_stop_resp = StopUnitResponse(
        ok=True,
        called_mono=100.20,
        response_mono=100.25,
        job_id=77,
        job_path="/org/freedesktop/systemd1/job/77",
    )
    buffered_events = (
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.22,
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            active_state="inactive",
            sub_state="dead",
            result="success",
        ),
        DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=100.23,  # called_mono=100.20 sonrası, response_mono=100.25 öncesi tamponda
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
    )
    backend_buf = _FakeDualChannelBackend(
        lock=lock,
        stop_resp=buffered_stop_resp,
        dbus_events=buffered_events,
    )
    rep_buf = DualChannelCleanupObserver(_enabled_config(), backend=backend_buf).observe_controlled_stop(lock)
    assert rep_buf.outcome == OUTCOME_CLEANUP_VERIFIED_MOCK
    assert rep_buf.buffered_job_removed_matched is True
    assert rep_buf.stop_called_mono == 100.20
    assert rep_buf.stop_response_mono == 100.25


def test_t02_leaf_deleted_enodev_enoent_eof_pollhup_fail_closed() -> None:
    """T02: GC yarışı — ENOENT, ENODEV, EOF veya POLLHUP asla populated 0 yerine geçmez."""
    lock = _sample_lock()
    for errno_name, revents in (
        ("ENODEV", ("POLLERR",)),
        ("ENOENT", ()),
        ("EOF", ()),
        (None, ("POLLHUP",)),
    ):
        backend = _FakeDualChannelBackend(
            lock=lock,
            post_cg_read=CgroupEventRead(
                fd_id=42,
                st_dev=25,
                st_ino=9001,
                observed_mono=100.35,
                raw_text=None,
                errno_name=errno_name,
                poll_revents=revents,
            ),
        )
        rep = DualChannelCleanupObserver(_enabled_config(), backend=backend).observe_controlled_stop(lock)
        assert rep.outcome == OUTCOME_STOPPED_FAIL_CLOSED
        assert rep.stop_required is True
        assert rep.populated_zero_observed is False
        assert rep.reason == REASON_CLEANUP_INDETERMINATE_UNKNOWN


def test_t03_leader_gone_but_populated_one_residual_descendants() -> None:
    """T03: /proc/<pid> yok ama cgroup.events hâlâ populated 1 -> torun süreç canlı (STOP)."""
    lock = _sample_lock()
    backend = _FakeDualChannelBackend(
        lock=lock,
        post_cg_read=CgroupEventRead(
            fd_id=42,
            st_dev=25,
            st_ino=9001,
            observed_mono=100.40,
            raw_text="populated 1\nfrozen 0\n",
            poll_revents=(),
        ),
        post_probe=LeaderProcProbe(pid=lock.leader_pid, exists=False),
    )
    rep = DualChannelCleanupObserver(_enabled_config(), backend=backend).observe_controlled_stop(lock)
    assert rep.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep.stop_required is True
    assert rep.populated_zero_observed is False
    assert rep.reason == REASON_RESIDUAL_DESCENDANTS_ALIVE


def test_t04_populated_zero_but_leader_alive_conflict_p6s4b03() -> None:
    """T04: populated 0 okunurken aynı starttime ile lider hâlâ canlı -> P6S4B-03 çelişkisi (STOP)."""
    lock = _sample_lock()
    backend = _FakeDualChannelBackend(
        lock=lock,
        post_probe=LeaderProcProbe(
            pid=lock.leader_pid,
            exists=True,
            observed_start_time_ticks=lock.leader_start_time_ticks,
            observed_pgid=lock.leader_pgid,
            observed_session_id=lock.leader_session_id,
        ),
    )
    rep = DualChannelCleanupObserver(_enabled_config(), backend=backend).observe_controlled_stop(lock)
    assert rep.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep.stop_required is True
    assert rep.leader_absent_verified is False
    assert rep.reason == REASON_LEADER_ALIVE_GROUP_EMPTY


def test_t05_job_removed_timeout_or_failed_unverified() -> None:
    """T05: populated 0 okunsa bile JobRemoved result != done ise STOP_JOB_UNVERIFIED."""
    lock = _sample_lock()
    for bad_result in ("timeout", "failed", "canceled"):
        events = (
            DbusEvent(
                kind=EVENT_PROPERTIES_CHANGED,
                observed_mono=100.32,
                unit_name=lock.unit_name,
                invocation_id=lock.invocation_id,
                active_state="inactive",
                sub_state="dead",
                result="success",
            ),
            DbusEvent(
                kind=EVENT_JOB_REMOVED,
                observed_mono=100.34,
                unit_name=lock.unit_name,
                job_id=77,
                job_path="/org/freedesktop/systemd1/job/77",
                job_result=bad_result,
            ),
        )
        backend = _FakeDualChannelBackend(lock=lock, dbus_events=events)
        rep = DualChannelCleanupObserver(_enabled_config(), backend=backend).observe_controlled_stop(lock)
        assert rep.outcome == OUTCOME_STOPPED_FAIL_CLOSED
        assert rep.stop_required is True
        assert rep.job_removed_done_observed is False
        assert rep.reason == REASON_STOP_JOB_UNVERIFIED


def test_t06_terminal_state_conflict_or_missing_before_unit_removed() -> None:
    """T06: Result != success veya UnitRemoved öncesi terminal/InvocationID kanıtı eksik -> STOP."""
    lock = _sample_lock()

    # 6a. Result="signal" -> TERMINAL_STATE_CONFLICT
    events_bad_res = (
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.32,
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            active_state="inactive",
            sub_state="dead",
            result="signal",
        ),
        DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=100.34,
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
    )
    rep_res = DualChannelCleanupObserver(
        _enabled_config(),
        backend=_FakeDualChannelBackend(lock=lock, dbus_events=events_bad_res),
    ).observe_controlled_stop(lock)
    assert rep_res.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_res.reason == REASON_TERMINAL_STATE_CONFLICT

    # 6b. PropertiesChanged içinde InvocationID hiç yok (varsayılamaz) -> IDENTITY_MISMATCH_ABORT
    events_no_inv = (
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.32,
            unit_name=lock.unit_name,
            invocation_id=None,
            active_state="inactive",
            sub_state="dead",
            result="success",
        ),
        DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=100.34,
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
    )
    rep_no_inv = DualChannelCleanupObserver(
        _enabled_config(),
        backend=_FakeDualChannelBackend(lock=lock, dbus_events=events_no_inv),
    ).observe_controlled_stop(lock)
    assert rep_no_inv.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_no_inv.invocation_id_verified is False
    assert rep_no_inv.reason == REASON_IDENTITY_MISMATCH_ABORT


def test_t07_invocation_id_mismatch_and_fd_identity_mismatch() -> None:
    """T07: Farklı InvocationID veya farklı (st_dev, st_ino) FD kimliği -> fail-closed STOP."""
    lock = _sample_lock()

    # 7a. InvocationID uyuşmazlığı
    events_wrong_inv = (
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.32,
            unit_name=lock.unit_name,
            invocation_id="ffffffffffffffffffffffffffffffff",
            active_state="inactive",
            sub_state="dead",
            result="success",
        ),
        DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=100.34,
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
    )
    rep_inv = DualChannelCleanupObserver(
        _enabled_config(),
        backend=_FakeDualChannelBackend(lock=lock, dbus_events=events_wrong_inv),
    ).observe_controlled_stop(lock)
    assert rep_inv.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_inv.reason == REASON_IDENTITY_MISMATCH_ABORT

    # 7b. FD (st_dev, st_ino) uyuşmazlığı
    rep_fd = DualChannelCleanupObserver(
        _enabled_config(),
        backend=_FakeDualChannelBackend(
            lock=lock,
            post_cg_read=CgroupEventRead(
                fd_id=42,
                st_dev=25,
                st_ino=9999,  # farklı inode
                observed_mono=100.35,
                raw_text="populated 0\nfrozen 0\n",
            ),
        ),
    ).observe_controlled_stop(lock)
    assert rep_fd.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_fd.reason == REASON_FD_IDENTITY_MISMATCH


def test_t08_early_unit_removed_without_job_or_populated_zero() -> None:
    """T08: Erken UnitRemoved geldi ama JobRemoved(done) eksik -> EARLY_GC_UNVERIFIED."""
    lock = _sample_lock()
    events_early_gc = (
        DbusEvent(
            kind=EVENT_UNIT_REMOVED,
            observed_mono=100.30,
            unit_name=lock.unit_name,
        ),
    )
    backend = _FakeDualChannelBackend(lock=lock, dbus_events=events_early_gc)
    rep = DualChannelCleanupObserver(_enabled_config(), backend=backend).observe_controlled_stop(lock)
    assert rep.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep.unit_removed_observed is True
    assert rep.job_removed_done_observed is False
    assert rep.reason == REASON_EARLY_GC_UNVERIFIED


def test_t09_dbus_stream_dropped_mid_stop() -> None:
    """T09: D-Bus olay akışı stop ortasında koptu -> OBSERVER_STREAM_INCOMPLETE."""
    lock = _sample_lock()
    events_err = (
        DbusEvent(
            kind=EVENT_STREAM_ERROR,
            observed_mono=100.28,
            error="dbus_connection_eof",
        ),
    )
    backend = _FakeDualChannelBackend(lock=lock, dbus_events=events_err)
    rep = DualChannelCleanupObserver(_enabled_config(), backend=backend).observe_controlled_stop(lock)
    assert rep.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep.stop_required is True
    assert rep.reason == REASON_OBSERVER_STREAM_INCOMPLETE


def test_t10_early_exit_before_stop_timeline_conflict() -> None:
    """T10: populated 0 gözlem zaman damgası StopUnit çağrısından önce -> zaman çizelgesi çelişkisi."""
    lock = _sample_lock()
    backend = _FakeDualChannelBackend(
        lock=lock,
        stop_resp=StopUnitResponse(
            ok=True,
            called_mono=100.50,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
        ),
        post_cg_read=CgroupEventRead(
            fd_id=42,
            st_dev=25,
            st_ino=9001,
            observed_mono=100.40,  # called_mono=100.50 öncesi
            raw_text="populated 0\nfrozen 0\n",
            poll_revents=("POLLPRI",),
        ),
    )
    rep = DualChannelCleanupObserver(_enabled_config(), backend=backend).observe_controlled_stop(lock)
    assert rep.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep.reason == REASON_EARLY_EXIT_OR_TIMELINE_CONFLICT


def test_t11_pre_stop_pid_reused_no_mutation_abort() -> None:
    """T11: Stop öncesi starttime değişmiş (PID reuse) -> StopUnit çağrılmadan NO_MUTATION STOP."""
    lock = _sample_lock()
    backend = _FakeDualChannelBackend(
        lock=lock,
        pre_probe=LeaderProcProbe(
            pid=lock.leader_pid,
            exists=True,
            observed_start_time_ticks=99999,  # farklı starttime
            observed_pgid=lock.leader_pgid,
            observed_session_id=lock.leader_session_id,
        ),
    )
    rep = DualChannelCleanupObserver(_enabled_config(), backend=backend).observe_controlled_stop(lock)
    assert rep.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep.stop_called is False
    assert backend.stop_calls == []
    assert rep.reason == REASON_PID_REUSED_ABORT


def test_t12_observer_not_ready_and_inert_default_and_limit_guards() -> None:
    """T12: D-Bus bariyeri eksikse StopUnit çağrılmaz; varsayılan pasif mod ve 512/1152 sınırları korunur."""
    lock = _sample_lock()

    # 12a. D-Bus Subscribe/match/READY bariyeri eksik -> StopUnit çağrılmaz
    backend_not_ready = _FakeDualChannelBackend(
        lock=lock,
        barrier=DbusBarrierStatus(
            subscribed=True,
            match_rules_installed=False,
            listener_ready=False,
            ready_mono=None,
        ),
    )
    rep = DualChannelCleanupObserver(_enabled_config(), backend=backend_not_ready).observe_controlled_stop(lock)
    assert rep.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep.stop_called is False
    assert backend_not_ready.stop_calls == []
    assert rep.reason == REASON_OBSERVER_NOT_READY

    # 12b. Varsayılan pasif (enabled=False) ve InertDualChannelBackend fail-closed engellemesi
    default_obs = DualChannelCleanupObserver()
    assert default_obs.config.enabled is False
    with pytest.raises(DualChannelObserverBlockedError):
        default_obs.observe_controlled_stop(lock)

    inert_only = DualChannelCleanupObserver(_enabled_config(), backend=InertDualChannelBackend())
    with pytest.raises(DualChannelObserverBlockedError):
        inert_only.observe_controlled_stop(lock)

    # 12c. 512 MiB sabit, 1152 MiB kesin engelli, kanonik SHA-256 korumalı
    assert DualChannelObserverConfig().rlimit_as_mib == DEFAULT_RLIMIT_AS_MIB
    with pytest.raises(DualChannelObserverConfigError, match="1152_BLOCKED"):
        DualChannelObserverConfig(rlimit_as_mib=BLOCKED_CANDIDATE_1152_MIB)
    with pytest.raises(DualChannelObserverConfigError, match="512_MIB_UNCHANGED"):
        DualChannelObserverConfig(rlimit_as_mib=256)
    with pytest.raises(DualChannelObserverConfigError):
        DualChannelObserverConfig(canonical_problem_sha256="0" * 64)

    summary = build_honest_boundary_summary()
    assert summary["feature_enabled_by_default"] is False
    assert summary["configured_rlimit_as_mib"] == DEFAULT_RLIMIT_AS_MIB
    assert summary["canonical_problem_sha256"] == CANONICAL_PROBLEM_SHA256
    assert summary["real_os_dual_channel_status"] == REAL_OS_DUAL_CHANNEL_STATUS
    assert summary["stage1a_real_host_status"] == STAGE1A_REAL_HOST_STATUS
    assert summary["real_hard_kill_cleanup_status"] == REAL_HARD_KILL_CLEANUP_STATUS


def test_t13_dc01_stale_pre_stop_dbus_events_rejected() -> None:
    """T13 (DC-01): StopUnit öncesi eski D-Bus olayları yeni stop başarısı sayılmaz."""
    lock = _sample_lock()

    # 13a. Stop öncesi eski terminal PropertiesChanged (t=99.0 < called_mono=100.2) +
    # yeni JobRemoved(done) -> yanlış PASS üretmemeli (STOP)
    stale_props_events = (
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=99.0,  # StopUnit öncesi eski snapshot
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            active_state="inactive",
            sub_state="dead",
            result="success",
        ),
        DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=100.34,
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
    )
    rep_stale_props = DualChannelCleanupObserver(
        _enabled_config(),
        backend=_FakeDualChannelBackend(lock=lock, dbus_events=stale_props_events),
    ).observe_controlled_stop(lock)
    assert rep_stale_props.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_stale_props.stop_required is True
    assert rep_stale_props.terminal_state_verified is False
    assert rep_stale_props.invocation_id_verified is False
    assert rep_stale_props.reason == REASON_IDENTITY_MISMATCH_ABORT

    # 13b. StopUnit çağrısından önce (t=100.19 < called_mono=100.20) kaydedilmiş JobRemoved(done)
    # meşru tampon değildir -> STOP_JOB_UNVERIFIED
    pre_stop_job_events = (
        DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=100.19,  # called_mono=100.20 öncesi
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.32,
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            active_state="inactive",
            sub_state="dead",
            result="success",
        ),
    )
    rep_pre_job = DualChannelCleanupObserver(
        _enabled_config(),
        backend=_FakeDualChannelBackend(lock=lock, dbus_events=pre_stop_job_events),
    ).observe_controlled_stop(lock)
    assert rep_pre_job.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_pre_job.stop_required is True
    assert rep_pre_job.job_removed_done_observed is False
    assert rep_pre_job.buffered_job_removed_matched is False
    assert rep_pre_job.reason == REASON_STOP_JOB_UNVERIFIED

    # 13c. Aynı job_id/job_path için hem çağrı öncesi hem çağrı sonrası JobRemoved -> çakışma (STOP)
    dup_stale_job_events = (
        DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=100.19,
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.32,
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            active_state="inactive",
            sub_state="dead",
            result="success",
        ),
        DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=100.34,
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
    )
    rep_dup = DualChannelCleanupObserver(
        _enabled_config(),
        backend=_FakeDualChannelBackend(lock=lock, dbus_events=dup_stale_job_events),
    ).observe_controlled_stop(lock)
    assert rep_dup.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_dup.reason == REASON_STOP_JOB_UNVERIFIED

    # 13d. Pozitif kontrol: Stop öncesi eski UnitRemoved (t=99.5) yeni stop-sonrası
    # geçerli olayları maskelemez ve yeni unit_removed_observed=True sayılmaz
    stale_unit_removed_with_valid_stop = (
        DbusEvent(
            kind=EVENT_UNIT_REMOVED,
            observed_mono=99.5,
            unit_name=lock.unit_name,
        ),
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.32,
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            active_state="inactive",
            sub_state="dead",
            result="success",
        ),
        DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=100.34,
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
    )
    rep_pos = DualChannelCleanupObserver(
        _enabled_config(),
        backend=_FakeDualChannelBackend(lock=lock, dbus_events=stale_unit_removed_with_valid_stop),
    ).observe_controlled_stop(lock)
    assert rep_pos.outcome == OUTCOME_CLEANUP_VERIFIED_MOCK
    assert rep_pos.unit_removed_observed is False


def test_t14_dc01_spliced_properties_changed_no_fake_terminal_snapshot() -> None:
    """T14 (DC-01): Farklı zamandaki kısmi PropertiesChanged olaylarından sahte terminal snapshot üretilmez."""
    lock = _sample_lock()

    # 14a. inactive/dead (t=100.26) ve result=success (t=100.32) ayrı olaylarda -> STOP
    spliced_fields_events = (
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.26,
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            active_state="inactive",
            sub_state="dead",
            result=None,
        ),
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.32,
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            active_state=None,
            sub_state=None,
            result="success",
        ),
        DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=100.34,
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
    )
    rep_spliced = DualChannelCleanupObserver(
        _enabled_config(),
        backend=_FakeDualChannelBackend(lock=lock, dbus_events=spliced_fields_events),
    ).observe_controlled_stop(lock)
    assert rep_spliced.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_spliced.terminal_state_verified is False
    assert rep_spliced.reason == REASON_TERMINAL_STATE_CONFLICT

    # 14b. InvocationID bir olayda (deactivating), terminal alanlar InvocationID=None olan
    # başka bir olayda -> aynı invocation terminal snapshot'ı kanıtlanmadı -> STOP
    spliced_inv_events = (
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.25,
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            active_state="deactivating",
            sub_state="stop-sigterm",
            result=None,
        ),
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.32,
            unit_name=lock.unit_name,
            invocation_id=None,
            active_state="inactive",
            sub_state="dead",
            result="success",
        ),
        DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=100.34,
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
    )
    rep_spliced_inv = DualChannelCleanupObserver(
        _enabled_config(),
        backend=_FakeDualChannelBackend(lock=lock, dbus_events=spliced_inv_events),
    ).observe_controlled_stop(lock)
    assert rep_spliced_inv.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_spliced_inv.terminal_state_verified is False
    assert rep_spliced_inv.reason == REASON_TERMINAL_STATE_CONFLICT

    # 14c. Geçerli terminal snapshot sonrası çelişen (result="signal") olay -> STOP
    contradicted_events = (
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.30,
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            active_state="inactive",
            sub_state="dead",
            result="success",
        ),
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.33,
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            result="signal",
        ),
        DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=100.34,
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
    )
    rep_contra = DualChannelCleanupObserver(
        _enabled_config(),
        backend=_FakeDualChannelBackend(lock=lock, dbus_events=contradicted_events),
    ).observe_controlled_stop(lock)
    assert rep_contra.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_contra.terminal_state_verified is False
    assert rep_contra.reason == REASON_TERMINAL_STATE_CONFLICT

    # 14d. Pozitif kontrol: deactivating -> tekil bütünlüklü terminal snapshot -> PASS
    valid_transition_events = (
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.25,
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            active_state="deactivating",
            sub_state="stop-sigterm",
            result=None,
        ),
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.32,
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            active_state="inactive",
            sub_state="dead",
            result="success",
        ),
        DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=100.34,
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
    )
    rep_valid = DualChannelCleanupObserver(
        _enabled_config(),
        backend=_FakeDualChannelBackend(lock=lock, dbus_events=valid_transition_events),
    ).observe_controlled_stop(lock)
    assert rep_valid.outcome == OUTCOME_CLEANUP_VERIFIED_MOCK
    assert rep_valid.terminal_state_verified is True


def test_t15_dc02_barrier_and_initial_read_timeline_ordering() -> None:
    """T15 (DC-02): READY bariyeri, başlangıç cgroup okuması ve StopUnit zaman sırası doğrulanır."""
    lock = _sample_lock()

    # 15a. READY bariyeri StopUnit çağrısından sonra (ready_mono > called_mono) -> STOP
    backend_late_barrier = _FakeDualChannelBackend(
        lock=lock,
        barrier=DbusBarrierStatus(
            subscribed=True,
            match_rules_installed=True,
            listener_ready=True,
            ready_mono=100.50,  # called_mono=100.20 sonrası
        ),
    )
    rep_late_barrier = DualChannelCleanupObserver(
        _enabled_config(), backend=backend_late_barrier
    ).observe_controlled_stop(lock)
    assert rep_late_barrier.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_late_barrier.stop_required is True
    assert rep_late_barrier.reason == REASON_OBSERVER_STREAM_INCOMPLETE

    # 15b. Başlangıç cgroup okuması READY bariyerinden sonra (non-monotonic) -> StopUnit çağrılmadan STOP
    backend_nonmono_init = _FakeDualChannelBackend(
        lock=lock,
        initial_read=CgroupEventRead(
            fd_id=42,
            st_dev=25,
            st_ino=9001,
            observed_mono=100.50,  # ready_mono=100.10 sonrası
            raw_text="populated 1\nfrozen 0\n",
        ),
    )
    rep_nonmono_init = DualChannelCleanupObserver(
        _enabled_config(), backend=backend_nonmono_init
    ).observe_controlled_stop(lock)
    assert rep_nonmono_init.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_nonmono_init.stop_called is False
    assert backend_nonmono_init.stop_calls == []
    assert rep_nonmono_init.reason == REASON_OBSERVER_STREAM_INCOMPLETE

    # 15c. Başlangıç cgroup okuması ve READY bariyeri StopUnit çağrısından sonra -> STOP
    backend_init_after_stop = _FakeDualChannelBackend(
        lock=lock,
        initial_read=CgroupEventRead(
            fd_id=42,
            st_dev=25,
            st_ino=9001,
            observed_mono=100.30,
            raw_text="populated 1\nfrozen 0\n",
        ),
        barrier=DbusBarrierStatus(
            subscribed=True,
            match_rules_installed=True,
            listener_ready=True,
            ready_mono=100.40,
        ),
        stop_resp=StopUnitResponse(
            ok=True,
            called_mono=100.20,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
        ),
    )
    rep_init_after = DualChannelCleanupObserver(
        _enabled_config(), backend=backend_init_after_stop
    ).observe_controlled_stop(lock)
    assert rep_init_after.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_init_after.reason == REASON_OBSERVER_STREAM_INCOMPLETE

    # 15d. Sonlu olmayan veya negatif ready_mono -> is_ready() False ve StopUnit çağrılmaz
    for bad_mono in (float("nan"), float("inf"), float("-inf"), -1.0, True):
        bad_barrier = DbusBarrierStatus(
            subscribed=True,
            match_rules_installed=True,
            listener_ready=True,
            ready_mono=bad_mono,  # type: ignore[arg-type]
        )
        assert bad_barrier.is_ready() is False
        backend_bad_ready = _FakeDualChannelBackend(lock=lock, barrier=bad_barrier)
        rep_bad_ready = DualChannelCleanupObserver(
            _enabled_config(), backend=backend_bad_ready
        ).observe_controlled_stop(lock)
        assert rep_bad_ready.outcome == OUTCOME_STOPPED_FAIL_CLOSED
        assert rep_bad_ready.stop_called is False
        assert backend_bad_ready.stop_calls == []
        assert rep_bad_ready.reason == REASON_OBSERVER_NOT_READY

    # 15e. Sonlu olmayan veya ters zaman damgaları (initial_read, response_mono, DbusEvent) -> STOP
    backend_bad_resp_mono = _FakeDualChannelBackend(
        lock=lock,
        stop_resp=StopUnitResponse(
            ok=True,
            called_mono=100.25,
            response_mono=100.20,  # response_mono < called_mono
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
        ),
    )
    rep_bad_resp = DualChannelCleanupObserver(
        _enabled_config(), backend=backend_bad_resp_mono
    ).observe_controlled_stop(lock)
    assert rep_bad_resp.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_bad_resp.reason == REASON_OBSERVER_STREAM_INCOMPLETE

    backend_nan_event = _FakeDualChannelBackend(
        lock=lock,
        dbus_events=(
            DbusEvent(
                kind=EVENT_PROPERTIES_CHANGED,
                observed_mono=float("nan"),
                unit_name=lock.unit_name,
                invocation_id=lock.invocation_id,
                active_state="inactive",
                sub_state="dead",
                result="success",
            ),
        ),
    )
    rep_nan_ev = DualChannelCleanupObserver(
        _enabled_config(), backend=backend_nan_event
    ).observe_controlled_stop(lock)
    assert rep_nan_ev.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_nan_ev.reason == REASON_OBSERVER_STREAM_INCOMPLETE


def test_t16_static_no_real_os_open_or_dbus_and_fixture_guards() -> None:
    """T16: Gözlem modülünde gerçek os.open/D-Bus çağrısı yoktur ve test fixture'ı bunları engeller."""
    # 16a. Statik AST denetimi: modül gerçek OS/FD/D-Bus kütüphanesi içe aktarmaz veya çağırmaz
    mod_path = (
        Path(__file__).resolve().parents[1] / "qit_solver" / "p6_s5_dual_channel_observer.py"
    )
    tree = ast.parse(mod_path.read_text(encoding="utf-8"))
    forbidden_imports = {
        "os",
        "subprocess",
        "select",
        "socket",
        "signal",
        "asyncio",
        "ctypes",
        *_FORBIDDEN_DBUS_MODULES,
    }
    imported_roots = set()
    called_names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_roots.add(alias.name.split(".", 1)[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_roots.add(node.module.split(".", 1)[0])
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                called_names.add(node.func.id)
            elif isinstance(node.func, ast.Attribute):
                called_names.add(node.func.attr)

    assert imported_roots.isdisjoint(forbidden_imports), (
        f"Yasak OS/D-Bus import tespit edildi: {imported_roots & forbidden_imports}"
    )
    assert "open" not in called_names
    assert "pread" not in called_names
    assert "kill" not in called_names
    assert "killpg" not in called_names
    assert "poll" not in called_names

    # 16b. Fixture aktif koruması: os.open ve D-Bus import doğrudan engellenir
    with pytest.raises(AssertionError, match="os.open"):
        os.open("/dev/null", os.O_RDONLY)
    with pytest.raises(AssertionError, match="D-Bus"):
        __import__("dbus")


def test_t17_s2o06_authenticated_terminal_snapshot_and_fragmented_properties() -> None:
    """T17 (S2O-06): Parçalı PropertiesChanged + UnitRemoved öncesi kimlikli TerminalSnapshot ve negatif yarışlar."""
    lock = _sample_lock()

    # 17a. Pozitif: Unit ve Service arayüzlerinden parçalı PropertiesChanged (InvocationID/Result ayrık)
    # + UnitRemoved öncesi kimliği (pre+post InvocationID) doğrulanmış TerminalSnapshot -> PASS
    fragmented_plus_snapshot = (
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.25,
            unit_name=lock.unit_name,
            invocation_id=None,
            active_state="inactive",
            sub_state="dead",
            result=None,
        ),
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.27,
            unit_name=lock.unit_name,
            invocation_id=None,
            active_state=None,
            sub_state=None,
            result="success",
        ),
        DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=100.29,
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
        DbusEvent(
            kind=EVENT_TERMINAL_SNAPSHOT,
            observed_mono=100.31,
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            active_state="inactive",
            sub_state="dead",
            result="success",
            snapshot_invocation_id_post=lock.invocation_id,
        ),
        DbusEvent(
            kind=EVENT_UNIT_REMOVED,
            observed_mono=100.35,
            unit_name=lock.unit_name,
        ),
    )
    rep_ok = DualChannelCleanupObserver(
        _enabled_config(),
        backend=_FakeDualChannelBackend(lock=lock, dbus_events=fragmented_plus_snapshot),
    ).observe_controlled_stop(lock)
    assert rep_ok.outcome == OUTCOME_CLEANUP_VERIFIED_MOCK
    assert rep_ok.terminal_state_verified is True
    assert rep_ok.invocation_id_verified is True
    assert rep_ok.unit_removed_observed is True

    # 17b. Negatif (S2O-07 / TOCTOU): İkinci InvocationID (snapshot_invocation_id_post) eksik (None),
    # boş, bozuk hex veya uyuşmayan ise diğer iki kanal PASS olsa bile STOP / IDENTITY_MISMATCH_ABORT!
    for bad_post_inv in (
        None,
        "",
        "   ",
        "not-valid-hex",
        "zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz",
        "ffffffffffffffffffffffffffffffff",
    ):
        toctou_events = (
            DbusEvent(
                kind=EVENT_JOB_REMOVED,
                observed_mono=100.29,
                unit_name=lock.unit_name,
                job_id=77,
                job_path="/org/freedesktop/systemd1/job/77",
                job_result="done",
            ),
            DbusEvent(
                kind=EVENT_TERMINAL_SNAPSHOT,
                observed_mono=100.31,
                unit_name=lock.unit_name,
                invocation_id=lock.invocation_id,
                active_state="inactive",
                sub_state="dead",
                result="success",
                snapshot_invocation_id_post=bad_post_inv,
            ),
        )
        rep_toctou = DualChannelCleanupObserver(
            _enabled_config(),
            backend=_FakeDualChannelBackend(lock=lock, dbus_events=toctou_events),
        ).observe_controlled_stop(lock)
        assert rep_toctou.outcome == OUTCOME_STOPPED_FAIL_CLOSED
        assert rep_toctou.reason == REASON_IDENTITY_MISMATCH_ABORT
        assert rep_toctou.populated_zero_observed is True
        assert rep_toctou.job_removed_done_observed is True
        assert rep_toctou.terminal_state_verified is False
        assert rep_toctou.invocation_id_verified is False

    # 17c. Negatif (S2O-07): Başlangıç InvocationID eksik, boş, bozuk veya yabancı ise
    # (ikinci InvocationID eşleşse bile) -> IDENTITY_MISMATCH_ABORT
    for bad_inv in ("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", None, "", "not-valid-hex"):
        bad_inv_events = (
            DbusEvent(
                kind=EVENT_JOB_REMOVED,
                observed_mono=100.29,
                unit_name=lock.unit_name,
                job_id=77,
                job_path="/org/freedesktop/systemd1/job/77",
                job_result="done",
            ),
            DbusEvent(
                kind=EVENT_TERMINAL_SNAPSHOT,
                observed_mono=100.31,
                unit_name=lock.unit_name,
                invocation_id=bad_inv,
                active_state="inactive",
                sub_state="dead",
                result="success",
                snapshot_invocation_id_post=lock.invocation_id,
            ),
        )
        rep_bad_inv = DualChannelCleanupObserver(
            _enabled_config(),
            backend=_FakeDualChannelBackend(lock=lock, dbus_events=bad_inv_events),
        ).observe_controlled_stop(lock)
        assert rep_bad_inv.outcome == OUTCOME_STOPPED_FAIL_CLOSED
        assert rep_bad_inv.reason == REASON_IDENTITY_MISMATCH_ABORT
        assert rep_bad_inv.populated_zero_observed is True
        assert rep_bad_inv.terminal_state_verified is False
        assert rep_bad_inv.invocation_id_verified is False

    # 17d. Negatif: UnitRemoved anında (t==100.35) veya sonrasında (t==100.36) alınan TerminalSnapshot reddedilir
    for late_mono in (100.35, 100.36):
        late_snap_events = (
            DbusEvent(
                kind=EVENT_JOB_REMOVED,
                observed_mono=100.29,
                unit_name=lock.unit_name,
                job_id=77,
                job_path="/org/freedesktop/systemd1/job/77",
                job_result="done",
            ),
            DbusEvent(
                kind=EVENT_UNIT_REMOVED,
                observed_mono=100.35,
                unit_name=lock.unit_name,
            ),
            DbusEvent(
                kind=EVENT_TERMINAL_SNAPSHOT,
                observed_mono=late_mono,
                unit_name=lock.unit_name,
                invocation_id=lock.invocation_id,
                active_state="inactive",
                sub_state="dead",
                result="success",
                snapshot_invocation_id_post=lock.invocation_id,
            ),
        )
        rep_late = DualChannelCleanupObserver(
            _enabled_config(),
            backend=_FakeDualChannelBackend(lock=lock, dbus_events=late_snap_events),
        ).observe_controlled_stop(lock)
        assert rep_late.outcome == OUTCOME_STOPPED_FAIL_CLOSED
        assert rep_late.terminal_state_verified is False

    # 17e. Negatif: StopUnit öncesi eski TerminalSnapshot reddedilir
    pre_stop_snap = (
        DbusEvent(
            kind=EVENT_TERMINAL_SNAPSHOT,
            observed_mono=100.15,  # stop_called_mono=100.20 öncesi
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            active_state="inactive",
            sub_state="dead",
            result="success",
            snapshot_invocation_id_post=lock.invocation_id,
        ),
        DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=100.29,
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
    )
    rep_pre = DualChannelCleanupObserver(
        _enabled_config(),
        backend=_FakeDualChannelBackend(lock=lock, dbus_events=pre_stop_snap),
    ).observe_controlled_stop(lock)
    assert rep_pre.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_pre.terminal_state_verified is False

    # 17f. Negatif: Eksik TerminalSnapshot (result=None) ayrı PropertiesChanged (result=success) ile birleştirilmez
    incomplete_snap_events = (
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.27,
            unit_name=lock.unit_name,
            invocation_id=None,
            result="success",
        ),
        DbusEvent(
            kind=EVENT_TERMINAL_SNAPSHOT,
            observed_mono=100.31,
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            active_state="inactive",
            sub_state="dead",
            result=None,
            snapshot_invocation_id_post=lock.invocation_id,
        ),
        DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=100.33,
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
    )
    rep_inc = DualChannelCleanupObserver(
        _enabled_config(),
        backend=_FakeDualChannelBackend(lock=lock, dbus_events=incomplete_snap_events),
    ).observe_controlled_stop(lock)
    assert rep_inc.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_inc.reason == REASON_TERMINAL_STATE_CONFLICT
    assert rep_inc.terminal_state_verified is False

    # 17g. Negatif: Geçerli TerminalSnapshot sonrasında gelen çelişen PropertiesChanged (result="signal") -> STOP
    contradicted_snap_events = (
        DbusEvent(
            kind=EVENT_TERMINAL_SNAPSHOT,
            observed_mono=100.30,
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            active_state="inactive",
            sub_state="dead",
            result="success",
            snapshot_invocation_id_post=lock.invocation_id,
        ),
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.32,
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            result="signal",
        ),
        DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=100.34,
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
    )
    rep_contra = DualChannelCleanupObserver(
        _enabled_config(),
        backend=_FakeDualChannelBackend(lock=lock, dbus_events=contradicted_snap_events),
    ).observe_controlled_stop(lock)
    assert rep_contra.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_contra.reason == REASON_TERMINAL_STATE_CONFLICT
    assert rep_contra.terminal_state_verified is False
