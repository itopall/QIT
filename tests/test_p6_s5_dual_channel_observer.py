"""P6/S5/S2-n: Çift-kanallı pasif gözlem modülü için 12 ağsız ve süreçsiz saf bellek mock testi.

Bu test paketi:
- `autouse=True` koruyucu fixture ile gerçek alt süreç, OS sinyali, `select.poll`,
  ağ soketi ve HTTP çağrılarını anında engeller.
- Yalnızca saf bellek içi korelasyon durum makinesini ve fail-closed STOP kurallarını
  doğrular (`MOCK_ONLY_AGENT_REPORTED / CI_UNVERIFIED`).
- Gerçek Linux/systemd OS kanıtı DEĞİLDİR (`REAL_OS_DUAL_CHANNEL_STATUS == "UNVERIFIED"`).
"""
from __future__ import annotations

import asyncio
import os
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


@pytest.fixture(autouse=True)
def _block_real_os_and_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Gerçek süreç, sinyal, poll veya ağ çağrısı yapılırsa testi anında düşür."""

    def _forbid(name: str):
        def _raiser(*args, **kwargs):
            raise AssertionError(f"NO_REAL_RUN ihlali: {name} mock testte çağrılamaz.")
        return _raiser

    monkeypatch.setattr(asyncio, "create_subprocess_exec", _forbid("asyncio.create_subprocess_exec"))
    monkeypatch.setattr(asyncio, "create_subprocess_shell", _forbid("asyncio.create_subprocess_shell"))
    monkeypatch.setattr(subprocess, "Popen", _forbid("subprocess.Popen"))
    monkeypatch.setattr(subprocess, "run", _forbid("subprocess.run"))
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

    # 1b. JobRemoved olayı StopUnit cevabından önce tampona düşmüş olsa bile eşleştirilmeli
    buffered_events = (
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.18,
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            active_state="inactive",
            sub_state="dead",
            result="success",
        ),
        DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=100.19,  # stop_resp.called_mono=100.2 öncesi tamponda
            unit_name=lock.unit_name,
            job_id=77,
            job_path="/org/freedesktop/systemd1/job/77",
            job_result="done",
        ),
    )
    backend_buf = _FakeDualChannelBackend(lock=lock, dbus_events=buffered_events)
    rep_buf = DualChannelCleanupObserver(_enabled_config(), backend=backend_buf).observe_controlled_stop(lock)
    assert rep_buf.outcome == OUTCOME_CLEANUP_VERIFIED_MOCK
    assert rep_buf.buffered_job_removed_matched is True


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
