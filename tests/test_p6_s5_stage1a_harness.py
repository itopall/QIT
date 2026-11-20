"""P6/S5/S2-p: Aşama 1A tek seferlik güvenli yürütücü için saf mock/statik testler (Issue #232).

TÜM TESTLER SÜREÇSİZ, AĞSIZ VE SAF MOCK'TUR (`MOCK_ONLY_AGENT_REPORTED / CI_UNVERIFIED`):
- Gerçek `systemd-run`, `systemctl`, D-Bus soket bağlantısı, `subprocess`, `os.kill`,
  cgroup açma/yazma veya solver **çalıştırılmaz**.
- Sentetik kanıt dosyaları yalnızca pytest'in izole geçici dizinine (`tmp_path`) yazılır.
"""
from __future__ import annotations

import ast
from collections import deque
from dataclasses import replace
import errno
import hashlib
import json
import os
import stat
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Sequence, Tuple

import pytest

from qit_solver.p6_s5_dual_channel_observer import (
    BLOCKED_CANDIDATE_1152_MIB,
    CANONICAL_PROBLEM_SHA256,
    DEFAULT_RLIMIT_AS_MIB,
    REASON_CLEANUP_INDETERMINATE_UNKNOWN,
    REASON_EARLY_GC_UNVERIFIED,
    REASON_IDENTITY_MISMATCH_ABORT,
    REASON_LEADER_ALIVE_GROUP_EMPTY,
    REASON_OBSERVER_NOT_READY,
    REASON_PID_REUSED_ABORT,
    REASON_PRE_STOP_NOT_POPULATED,
    REASON_STOP_JOB_UNVERIFIED,
)
from qit_solver.p6_s5_dual_channel_observer import UnitOwnershipLock
from qit_solver.p6_s5_stage1a_contract import (
    ContractBlocked, EvidenceManifest, OperationIdentity, REQUIRED_ARTIFACTS,
    validate_evidence_manifest,
)
from qit_solver.p6_s5_linux_host_adapter import (
    FdStatIdentity,
    LinuxHostSyscallOps,
    POLLHUP_MASK,
    POLLPRI_MASK,
)
from qit_solver.p6_s5_stage1a_harness import (
    EVIDENCE_CGROUP_INITIAL,
    EVIDENCE_CGROUP_POST,
    EVIDENCE_CLASS_MOCK_ONLY,
    EVIDENCE_DBUS_EVENTS,
    EVIDENCE_OBSERVER_REPORT,
    EVIDENCE_OWNERSHIP_LOCK,
    EVIDENCE_PREFLIGHT_CGROUP,
    EVIDENCE_PREFLIGHT_COLLISION,
    EVIDENCE_PREFLIGHT_SUMMARY,
    EVIDENCE_PREFLIGHT_SYSTEMD,
    EVIDENCE_PROC_STAT_POST,
    EVIDENCE_PROC_STAT_PRE,
    EVIDENCE_SYSTEMD_JOURNAL,
    FORBIDDEN_ARGV_TOKENS,
    OUTCOME_STAGE1A_MOCK_PASS,
    OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED,
    REASON_AMBIGUOUS_UNIT_STATE,
    REASON_EVIDENCE_WRITE_FAILED,
    REASON_FOREIGN_UNIT_ABORT,
    REASON_LIMIT_DRIFT_ABORT,
    REASON_PREFLIGHT_CONTROLLERS_MISSING,
    REASON_PREFLIGHT_FAILED,
    REASON_PREFLIGHT_NOT_CGROUP2,
    REASON_PREFLIGHT_SYSTEMD_NOT_RUNNING,
    REASON_PREFLIGHT_UNIT_CONFLICT,
    REASON_PREFLIGHT_USER_BUS_UNAVAILABLE,
    REASON_RESOURCE_CLOSE_FAILED,
    REASON_SINGLE_SHOT_ALREADY_EXECUTED,
    SLOT_RELEASE_MOCK_ONLY_NO_PRODUCTION_SLOT,
    SLOT_RELEASE_NO_RELEASE,
    STAGE1A_IMMUTABLE_LIMIT_AS_BYTES,
    STAGE1A_IMMUTABLE_MEMORY_MAX_BYTES,
    STAGE1A_IMMUTABLE_MEMORY_SWAP_MAX_BYTES,
    STAGE1A_IMMUTABLE_RUNTIME_MAX_SEC,
    STAGE1A_IMMUTABLE_TASKS_MAX,
    STAGE1A_IMMUTABLE_TIMEOUT_STOP_SEC,
    STAGE1A_IMMUTABLE_TOTAL_OBSERVATION_WINDOW_SEC,
    STAGE1A_STATUS_BANNER,
    InertStage1AHostOps,
    Stage1AEvidenceWriter,
    Stage1AHarnessBlockedError,
    Stage1AHarnessConfig,
    Stage1AHarnessConfigError,
    Stage1AHostOps,
    Stage1AHumanApproval,
    Stage1APreflightSnapshot,
    Stage1AResourceProfile,
    Stage1ASafeHarness,
    Stage1AUnitLaunchSnapshot,
    Stage1AUnitLimitSnapshot,
    build_stage1a_harness_boundary_summary,
)
from qit_solver.p6_s5_systemd_dbus_transport import (
    DBUS_PROPERTIES_INTERFACE,
    MSG_TYPE_SIGNAL,
    SYSTEMD_MANAGER_INTERFACE,
    SYSTEMD_MANAGER_PATH,
    SYSTEMD_SERVICE_INTERFACE,
    SYSTEMD_UNIT_INTERFACE,
    DbusSessionWireClient,
    DbusWireMessage,
    systemd_unit_object_path,
)

# =============================================================================
# Sentetik Deterministik Mock Backend Yardımcıları (Süreçsiz / Ağsız)
# =============================================================================

SYNTH_UID = os.getuid()
SYNTH_UNIT = "qit-stage1-noop-mock-20261120T000000Z.service"
SYNTH_INVOCATION_ID = "0123456789abcdef0123456789abcdef"
SYNTH_INVOCATION_BYTES = bytes.fromhex(SYNTH_INVOCATION_ID)
SYNTH_CGROUP = f"/user.slice/user-{SYNTH_UID}.slice/user@{SYNTH_UID}.service/app.slice/{SYNTH_UNIT}"
SYNTH_PID = 42424
SYNTH_PGID = 42424
SYNTH_SID = 42424
SYNTH_STARTTIME = 987654
SYNTH_JOB_ID = 777
SYNTH_JOB_PATH = f"/org/freedesktop/systemd1/job/{SYNTH_JOB_ID}"


def _make_proc_stat(
    pid: int = SYNTH_PID,
    comm: str = "sleep",
    pgid: int = SYNTH_PGID,
    sid: int = SYNTH_SID,
    starttime: int = SYNTH_STARTTIME,
) -> str:
    # proc(5): pid (comm) state ppid pgrp session tty_nr tpgid flags minflt cminflt majflt
    #          cmajflt utime stime cutime cstime priority nice num_threads itrealvalue starttime
    fields = [
        "S",       # 3 state
        "1",       # 4 ppid
        str(pgid), # 5 pgrp
        str(sid),  # 6 session
        "0",       # 7 tty_nr
        "-1",      # 8 tpgid
        "0",       # 9 flags
        "10",      # 10 minflt
        "0",       # 11 cminflt
        "0",       # 12 majflt
        "0",       # 13 cmajflt
        "1",       # 14 utime
        "1",       # 15 stime
        "0",       # 16 cutime
        "0",       # 17 cstime
        "20",      # 18 priority
        "0",       # 19 nice
        "1",       # 20 num_threads
        "0",       # 21 itrealvalue
        str(starttime),  # 22 starttime
    ]
    return f"{pid} ({comm}) " + " ".join(fields) + "\n"


def _make_approval(**overrides: Any) -> Stage1AHumanApproval:
    params: Dict[str, Any] = {
        "operation_id": "op-stage1a-mock-001",
        "approval_id": "appr-dbus-mock-001",
        "target_unit_name": SYNTH_UNIT,
        "expected_uid": SYNTH_UID,
        "operator_approved": True,
        "dbus_transport_approved": True,
        "unit_creation_approved": True,
        "allow_real_os_calls": False,
        "allow_real_dbus_io": False,
        "allow_real_unit_creation": False,
    }
    params.update(overrides)
    return Stage1AHumanApproval(**params)


def _make_good_preflight(**overrides: Any) -> Stage1APreflightSnapshot:
    params: Dict[str, Any] = {
        "systemd_user_state": "running",
        "cgroup_fs_type": "cgroup2fs",
        "delegated_controllers": ("memory", "pids"),
        "target_unit_load_state": "not-found",
        "conflicting_units": (),
        "user_bus_socket_present": True,
        "preflight_error": None,
    }
    params.update(overrides)
    return Stage1APreflightSnapshot(**params)


def _make_good_launch(**overrides: Any) -> Stage1AUnitLaunchSnapshot:
    params: Dict[str, Any] = {
        "ok": True,
        "unit_name": SYNTH_UNIT,
        "invocation_id": SYNTH_INVOCATION_ID,
        "control_group": SYNTH_CGROUP,
        "main_pid": SYNTH_PID,
        "active_state": "active",
        "sub_state": "running",
        "error": None,
    }
    params.update(overrides)
    return Stage1AUnitLaunchSnapshot(**params)


def _make_good_limits(**overrides: Any) -> Stage1AUnitLimitSnapshot:
    params: Dict[str, Any] = {
        "service_type": "exec",
        "memory_max_bytes": STAGE1A_IMMUTABLE_MEMORY_MAX_BYTES,
        "memory_swap_max_bytes": STAGE1A_IMMUTABLE_MEMORY_SWAP_MAX_BYTES,
        "tasks_max": STAGE1A_IMMUTABLE_TASKS_MAX,
        "limit_as_bytes": STAGE1A_IMMUTABLE_LIMIT_AS_BYTES,
        "runtime_max_sec": STAGE1A_IMMUTABLE_RUNTIME_MAX_SEC,
        "timeout_stop_sec": STAGE1A_IMMUTABLE_TIMEOUT_STOP_SEC,
        "kill_mode": "control-group",
        "error": None,
    }
    params.update(overrides)
    return Stage1AUnitLimitSnapshot(**params)


class FakeMonotonicClock:
    def __init__(self, start: float = 100.0, step: float = 0.01) -> None:
        self.now = start
        self.step = step

    def __call__(self) -> float:
        val = self.now
        self.now += self.step
        return val


class FakeStage1AHostOps(Stage1AHostOps):
    mock_only = True
    def __init__(
        self,
        *,
        preflight: Optional[Stage1APreflightSnapshot] = None,
        launch: Optional[Stage1AUnitLaunchSnapshot] = None,
        limits: Optional[Stage1AUnitLimitSnapshot] = None,
        proc_stat_pre: Tuple[Optional[str], Optional[str]] = (_make_proc_stat(), None),
        proc_stat_post: Tuple[Optional[str], Optional[str]] = (None, "ENOENT"),
        journal_text: str = "MOCK_ONLY journal line: unit stopped cleanly\n",
        close_raises: Optional[Exception] = None,
    ) -> None:
        self._preflight = preflight if preflight is not None else _make_good_preflight()
        self._launch = launch if launch is not None else _make_good_launch()
        self._limits = limits if limits is not None else _make_good_limits()
        self._proc_stat_pre = proc_stat_pre
        self._proc_stat_post = proc_stat_post
        self._journal_text = journal_text
        self._close_raises = close_raises

        self.preflight_calls = 0
        self.create_calls: List[Tuple[Tuple[str, ...], str]] = []
        self.limit_calls = 0
        self.proc_stat_calls = 0
        self.journal_calls = 0
        self.close_calls = 0

    def run_readonly_preflight(self, unit_name: str, uid: int) -> Stage1APreflightSnapshot:
        self.preflight_calls += 1
        return self._preflight

    def create_transient_unit(
        self, argv: Tuple[str, ...], unit_name: str
    ) -> Stage1AUnitLaunchSnapshot:
        self.create_calls.append((argv, unit_name))
        return self._launch

    def read_unit_limits(
        self, unit_name: str, control_group: str, leader_pid: int
    ) -> Stage1AUnitLimitSnapshot:
        self.limit_calls += 1
        return self._limits

    def read_proc_stat_raw(self, pid: int) -> Tuple[Optional[str], Optional[str]]:
        self.proc_stat_calls += 1
        if self.proc_stat_calls == 1:
            return self._proc_stat_pre
        return self._proc_stat_post

    def read_unit_journal_readonly(self, unit_name: str) -> str:
        self.journal_calls += 1
        return self._journal_text

    def close(self) -> None:
        self.close_calls += 1
        if self._close_raises is not None:
            raise self._close_raises


class FakeLinuxSyscallOps(LinuxHostSyscallOps):
    mock_only = True
    def __init__(
        self,
        clock: FakeMonotonicClock,
        *,
        initial_cgroup_bytes: bytes = b"populated 1\nfrozen 0\n",
        post_cgroup_bytes: Optional[bytes] = b"populated 0\nfrozen 0\n",
        post_cgroup_errno: Optional[int] = None,
        post_poll_revents: int = POLLPRI_MASK,
        pre_proc_stat_text: str = _make_proc_stat(),
        post_proc_stat_text: Optional[str] = None,
        close_raises: Optional[OSError] = None,
        poll_time_jump: float = 0.0,
    ) -> None:
        self._clock = clock
        self._initial_cgroup_bytes = initial_cgroup_bytes
        self._post_cgroup_bytes = post_cgroup_bytes
        self._post_cgroup_errno = post_cgroup_errno
        self._post_poll_revents = post_poll_revents
        self._pre_proc_stat_text = pre_proc_stat_text
        self._post_proc_stat_text = post_proc_stat_text
        self._close_raises = close_raises
        self._poll_time_jump = poll_time_jump

        self.fd_opened = False
        self.fd_closed = False
        self.pread_count = 0
        self.proc_read_count = 0
        self.poll_calls: List[int] = []

    def open_readonly(self, path: str) -> int:
        self.fd_opened = True
        return 42

    def fstat(self, fd: int) -> FdStatIdentity:
        return FdStatIdentity(st_dev=27, st_ino=9001)

    def pread(self, fd: int, size: int, offset: int) -> bytes:
        self.pread_count += 1
        if self.pread_count == 1:
            return self._initial_cgroup_bytes
        if self._post_cgroup_errno is not None:
            raise OSError(self._post_cgroup_errno, "synthetic cgroup errno")
        return self._post_cgroup_bytes if self._post_cgroup_bytes is not None else b""

    def poll_fd(self, fd: int, event_mask: int, timeout_ms: int) -> int:
        self.poll_calls.append(timeout_ms)
        if self._poll_time_jump > 0.0:
            self._clock.now += self._poll_time_jump
        return self._post_poll_revents

    def close(self, fd: int) -> None:
        self.fd_closed = True
        if self._close_raises is not None:
            raise self._close_raises

    def read_proc_stat(self, path: str, max_bytes: int) -> str:
        self.proc_read_count += 1
        if self.proc_read_count == 1:
            return self._pre_proc_stat_text
        if self._post_proc_stat_text is None:
            raise FileNotFoundError(errno.ENOENT, "No such process", path)
        return self._post_proc_stat_text

    def monotonic(self) -> float:
        return self._clock()


class FakeDbusWireClient(DbusSessionWireClient):
    mock_only = True
    """Deterministik D-Bus tel istemcisi; gerçek soket açmaz."""

    def __init__(
        self,
        clock: FakeMonotonicClock,
        *,
        fail_ping: bool = False,
        include_job_removed: bool = True,
        emit_unit_removed_early: bool = False,
        use_terminal_snapshot_path: bool = False,
        snapshot_post_invocation: Any = SYNTH_INVOCATION_BYTES,
        close_raises: Optional[Exception] = None,
    ) -> None:
        self._clock = clock
        self._fail_ping = fail_ping
        self._include_job_removed = include_job_removed
        self._emit_unit_removed_early = emit_unit_removed_early
        self._use_terminal_snapshot_path = use_terminal_snapshot_path
        self._snapshot_post_invocation = snapshot_post_invocation
        self._close_raises = close_raises

        self._handler: Any = None
        self._connected = False
        self._queue: Deque[DbusWireMessage] = deque()
        self.stop_unit_calls: List[Tuple[str, str]] = []
        self.close_calls = 0

    def register_interleaved_signal_handler(self, handler: Any) -> None:
        self._handler = handler

    def connect(self, *, timeout_seconds: float) -> None:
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
        if member == "Subscribe":
            return ()
        if member == "AddMatch":
            return ()
        if member == "Ping":
            if self._fail_ping:
                raise RuntimeError("SYNTHETIC_PING_FAILED")
            return ()
        if member == "StopUnit":
            unit_name, mode = body[0], body[1]
            self.stop_unit_calls.append((unit_name, mode))
            unit_path = systemd_unit_object_path(unit_name)
            now = self._clock()
            if self._include_job_removed:
                self._queue.append(
                    DbusWireMessage(
                        msg_type=MSG_TYPE_SIGNAL,
                        interface=SYSTEMD_MANAGER_INTERFACE,
                        member="JobRemoved",
                        path=SYSTEMD_MANAGER_PATH,
                        body=(SYNTH_JOB_ID, SYNTH_JOB_PATH, unit_name, "done"),
                        observed_mono=now + 0.05,
                    )
                )
            if self._emit_unit_removed_early:
                self._queue.append(
                    DbusWireMessage(
                        msg_type=MSG_TYPE_SIGNAL,
                        interface=SYSTEMD_MANAGER_INTERFACE,
                        member="UnitRemoved",
                        path=SYSTEMD_MANAGER_PATH,
                        body=(unit_name, unit_path),
                        observed_mono=now + 0.06,
                    )
                )
            elif self._use_terminal_snapshot_path:
                # Parçalı PropertiesChanged: GetAll + InvocationIDPost yolunu tetikler
                self._queue.append(
                    DbusWireMessage(
                        msg_type=MSG_TYPE_SIGNAL,
                        interface=DBUS_PROPERTIES_INTERFACE,
                        member="PropertiesChanged",
                        path=unit_path,
                        body=(
                            SYSTEMD_UNIT_INTERFACE,
                            {"ActiveState": ("s", "inactive")},
                            [],
                        ),
                        observed_mono=now + 0.07,
                    )
                )
            else:
                self._queue.append(
                    DbusWireMessage(
                        msg_type=MSG_TYPE_SIGNAL,
                        interface=DBUS_PROPERTIES_INTERFACE,
                        member="PropertiesChanged",
                        path=unit_path,
                        body=(
                            SYSTEMD_UNIT_INTERFACE,
                            {
                                "InvocationID": ("ay", SYNTH_INVOCATION_BYTES),
                                "ActiveState": ("s", "inactive"),
                                "SubState": ("s", "dead"),
                                "Result": ("s", "success"),
                            },
                            [],
                        ),
                        observed_mono=now + 0.07,
                    )
                )
            return (SYNTH_JOB_PATH,)
        if interface == DBUS_PROPERTIES_INTERFACE and member == "GetAll":
            if body == (SYSTEMD_UNIT_INTERFACE,):
                return (
                    {
                        "InvocationID": ("ay", SYNTH_INVOCATION_BYTES),
                        "ActiveState": ("s", "inactive"),
                        "SubState": ("s", "dead"),
                    },
                )
            if body == (SYSTEMD_SERVICE_INTERFACE,):
                return ({"Result": ("s", "success")},)
        if interface == DBUS_PROPERTIES_INTERFACE and member == "Get":
            if self._snapshot_post_invocation is None:
                return ()
            return (("ay", self._snapshot_post_invocation),)
        if member == "Unsubscribe":
            return ()
        return ()

    def recv_message(self, *, timeout_seconds: float) -> Optional[DbusWireMessage]:
        if self._queue:
            return self._queue.popleft()
        return None

    def is_connected(self) -> bool:
        return self._connected

    def close(self) -> None:
        self.close_calls += 1
        self._connected = False
        if self._close_raises is not None:
            raise self._close_raises


class FailingEvidenceWriter(Stage1AEvidenceWriter):
    def __init__(self, evidence_dir: Path, fail_on_filename: str) -> None:
        super().__init__(evidence_dir)
        self._fail_on_filename = fail_on_filename

    def write_text(self, filename: str, content: str) -> Path:
        if filename == self._fail_on_filename:
            raise OSError(errno.ENOSPC, f"synthetic write failure on {filename}")
        return super().write_text(filename, content)


def _build_harness(
    tmp_path: Path,
    *,
    approval: Optional[Stage1AHumanApproval] = None,
    host_ops: Optional[Stage1AHostOps] = None,
    syscall_ops: Optional[LinuxHostSyscallOps] = None,
    dbus_wire_client: Optional[DbusSessionWireClient] = None,
    evidence_writer: Optional[Stage1AEvidenceWriter] = None,
    clock: Optional[FakeMonotonicClock] = None,
    enabled: bool = True,
) -> Tuple[Stage1ASafeHarness, FakeStage1AHostOps, FakeLinuxSyscallOps, FakeDbusWireClient]:
    clk = clock if clock is not None else FakeMonotonicClock()
    h_ops = host_ops if host_ops is not None else FakeStage1AHostOps()
    s_ops = syscall_ops if syscall_ops is not None else FakeLinuxSyscallOps(clk)
    d_wire = dbus_wire_client if dbus_wire_client is not None else FakeDbusWireClient(clk)
    appr = approval if approval is not None else _make_approval()
    cfg = Stage1AHarnessConfig(
        enabled=enabled,
        approval=appr,
        evidence_dir=str(tmp_path / "stage1a_evid"),
    )
    harness = Stage1ASafeHarness(
        config=cfg,
        host_ops=h_ops,
        syscall_ops=s_ops,
        dbus_wire_client=d_wire,
        evidence_writer=evidence_writer,
        monotonic_fn=clk,
    )
    return harness, h_ops, s_ops, d_wire


# =============================================================================
# 1. Yetkisiz Varsayılan (Inert) ve Ayrı Onay Kapıları
# =============================================================================

def test_default_harness_is_inert_and_blocks_without_touching_anything() -> None:
    harness = Stage1ASafeHarness()
    assert harness.config.enabled is False
    assert harness.config.approval is None
    with pytest.raises(Stage1AHarnessBlockedError, match="FEATURE_DISABLED_INERT"):
        harness.run_once()


@pytest.mark.parametrize(
    "approval_override,expected_pattern",
    [
        ({"operator_approved": False}, "OPERATOR_APPROVAL_REQUIRED"),
        ({"dbus_transport_approved": False}, "DBUS_TRANSPORT_APPROVAL_REQUIRED"),
        ({"unit_creation_approved": False}, "UNIT_CREATION_APPROVAL_REQUIRED"),
    ],
)
def test_separate_approval_gates_block_independently(
    tmp_path: Path,
    approval_override: Dict[str, Any],
    expected_pattern: str,
) -> None:
    harness, h_ops, s_ops, d_wire = _build_harness(
        tmp_path, approval=_make_approval(**approval_override)
    )
    with pytest.raises(Stage1AHarnessBlockedError, match=expected_pattern):
        harness.run_once()
    assert h_ops.preflight_calls == 0
    assert h_ops.create_calls == []
    assert s_ops.fd_opened is False
    assert d_wire.stop_unit_calls == []


def test_real_backend_gates_block_when_mocks_not_injected(tmp_path: Path) -> None:
    # host_ops=None -> allow_real_unit_creation=False engeller
    cfg = Stage1AHarnessConfig(
        enabled=True,
        approval=_make_approval(allow_real_unit_creation=False),
        evidence_dir=str(tmp_path / "evid"),
    )
    with pytest.raises(Stage1AHarnessBlockedError, match="NO_REAL_RUN"):
        Stage1ASafeHarness(config=cfg).run_once()

    # allow_real_unit_creation=True verilse bile InertStage1AHostOps NO_REAL_RUN ile engeller
    cfg_all = Stage1AHarnessConfig(
        enabled=True,
        approval=_make_approval(
            allow_real_unit_creation=True,
            allow_real_os_calls=True,
            allow_real_dbus_io=True,
        ),
        evidence_dir=str(tmp_path / "evid2"),
    )
    with pytest.raises(Stage1AHarnessBlockedError, match="NO_REAL_RUN"):
        Stage1ASafeHarness(config=cfg_all).run_once()

    # InertStage1AHostOps her metodu doğrudan NO_REAL_RUN ile engeller
    inert = InertStage1AHostOps()
    with pytest.raises(Stage1AHarnessBlockedError, match="NO_REAL_RUN"):
        inert.create_transient_unit(("/bin/sleep", "20"), SYNTH_UNIT)


# =============================================================================
# 2. Sentetik Mutlu Yol (MOCK_ONLY) + Tüm Kanıt Dosyaları Doğrulaması
# =============================================================================

def test_synthetic_mock_pass_writes_all_evidence_files_and_marks_mock_only(tmp_path: Path) -> None:
    harness, h_ops, s_ops, d_wire = _build_harness(tmp_path)
    report = harness.run_once()

    assert report.outcome == OUTCOME_STAGE1A_MOCK_PASS
    assert report.stop_required is False
    assert report.slot_release_status == SLOT_RELEASE_MOCK_ONLY_NO_PRODUCTION_SLOT
    assert report.preflight_passed is True
    assert report.unit_created is True
    assert report.limits_verified is True
    assert report.stop_called is True
    assert report.observation_window_seconds == STAGE1A_IMMUTABLE_TOTAL_OBSERVATION_WINDOW_SEC
    assert report.evidence_class == EVIDENCE_CLASS_MOCK_ONLY
    assert report.status_banner == STAGE1A_STATUS_BANNER
    assert report.configured_rlimit_as_mib == DEFAULT_RLIMIT_AS_MIB
    assert report.blocked_candidate_mib == BLOCKED_CANDIDATE_1152_MIB
    assert report.canonical_problem_sha256 == CANONICAL_PROBLEM_SHA256
    assert report.close_errors == ()
    assert report.write_errors == ()
    assert report.observer_report is not None
    assert report.observer_report.populated_zero_observed is True
    assert report.observer_report.job_removed_done_observed is True
    assert report.observer_report.terminal_state_verified is True
    assert report.observer_report.invocation_id_verified is True
    assert report.observer_report.leader_absent_verified is True

    # Komut modeli kontrolü (yasaklı bayrak yok)
    argv = report.planned_systemd_run_argv
    assert argv[0] == "systemd-run"
    assert "--service-type=exec" in argv
    assert "--property=MemoryMax=64M" in argv
    assert "--property=MemorySwapMax=0" in argv
    assert "--property=TasksMax=4" in argv
    assert "--property=LimitAS=512M" in argv
    assert "--property=RuntimeMaxSec=30s" in argv
    assert "--property=TimeoutStopSec=5s" in argv
    assert "--property=KillMode=control-group" in argv
    assert argv[-2:] == ("/bin/sleep", "20")
    assert not any(tok in FORBIDDEN_ARGV_TOKENS for tok in argv)

    # Tüm zorunlu kanıt dosyalarının izole tmp_path'te oluştuğunu doğrula
    evid_dir = tmp_path / "stage1a_evid"
    expected_files = {
        EVIDENCE_PREFLIGHT_SUMMARY,
        EVIDENCE_PREFLIGHT_SYSTEMD,
        EVIDENCE_PREFLIGHT_CGROUP,
        EVIDENCE_PREFLIGHT_COLLISION,
        EVIDENCE_OWNERSHIP_LOCK,
        EVIDENCE_PROC_STAT_PRE,
        EVIDENCE_PROC_STAT_POST,
        EVIDENCE_CGROUP_INITIAL,
        EVIDENCE_CGROUP_POST,
        EVIDENCE_DBUS_EVENTS,
        EVIDENCE_OBSERVER_REPORT,
        EVIDENCE_SYSTEMD_JOURNAL,
    }
    for fname in expected_files:
        fpath = evid_dir / fname
        assert fpath.is_file(), f"Eksik kanıt dosyası: {fname}"

    parsed_report = json.loads((evid_dir / EVIDENCE_OBSERVER_REPORT).read_text(encoding="utf-8"))
    assert parsed_report["evidence_class"] == "MOCK_ONLY"
    assert parsed_report["stage1a_real_host_status"] == "STAGE1A_NOT_PASSED"
    assert parsed_report["real_os_dual_channel_status"] == "UNVERIFIED"
    assert "STAGE1A_NOT_PASSED" in parsed_report["status_banner"]
    assert "108_RUN_NO_GO" in parsed_report["status_banner"]

    dbus_lines = [
        json.loads(line)
        for line in (evid_dir / EVIDENCE_DBUS_EVENTS).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(dbus_lines) >= 2
    assert all(rec["evidence_class"] == "MOCK_ONLY" for rec in dbus_lines)

    # Kaynaklar temiz kapandı
    assert s_ops.fd_closed is True
    assert d_wire.close_calls == 1
    assert h_ops.close_calls == 1


def test_contract_consumes_harness_written_mock_artifacts(tmp_path: Path) -> None:
    harness, _, _, _ = _build_harness(tmp_path)
    report = harness.run_once()
    assert report.outcome == OUTCOME_STAGE1A_MOCK_PASS
    assert report.close_errors == report.write_errors == ()
    evidence_dir = tmp_path / "stage1a_evid"
    artifacts = {name: (evidence_dir / name).read_bytes() for name in report.evidence_files}
    assert REQUIRED_ARTIFACTS <= artifacts.keys()
    fields = dict(line.split("=", 1) for line in artifacts[EVIDENCE_OWNERSHIP_LOCK].decode().splitlines())
    identity = OperationIdentity(report.operation_id, report.unit_name, int(fields["UID"]))
    lock = UnitOwnershipLock(fields["UNIT_NAME"], fields["INVOCATION_ID"], fields["CONTROL_GROUP"],
                             int(fields["UID"]), int(fields["LEADER_PID"]), int(fields["LEADER_PGID"]),
                             int(fields["LEADER_SID"]), int(fields["LEADER_STARTTIME_TICKS"]))
    claim = {"version": 1, "operation_id": identity.operation_id, "unit_name": identity.unit_name,
             "uid": identity.uid, "state": "CLAIMED_NO_RETRY"}

    def manifest_for(files: Dict[str, bytes], **overrides: Any) -> EvidenceManifest:
        values = dict(identity=identity, invocation_id=lock.invocation_id, evidence_class="MOCK_ONLY",
                      artifacts_sha256={name: hashlib.sha256(data).hexdigest() for name, data in files.items()},
                      write_complete=True, close_complete=True)
        values.update(overrides)
        return EvidenceManifest(**values)

    manifest = manifest_for(artifacts)
    validate_evidence_manifest(manifest, artifacts, lock, claim, identity)
    for key, value in (("OPERATION_ID", "other-op"), ("UNIT_NAME", "other.service"),
                       ("UID", "999999"), ("INVOCATION_ID", "other-invocation"),
                       ("OPERATION_ID", "")):
        changed = dict(artifacts)
        changed[EVIDENCE_OWNERSHIP_LOCK] = artifacts[EVIDENCE_OWNERSHIP_LOCK].replace(
            f"{key}={fields[key]}\n".encode(), f"{key}={value}\n".encode())
        with pytest.raises(ContractBlocked):
            validate_evidence_manifest(manifest_for(changed), changed, lock, claim, identity)
    duplicate = dict(artifacts)
    duplicate[EVIDENCE_OWNERSHIP_LOCK] += f"OPERATION_ID={identity.operation_id}\n".encode()
    with pytest.raises(ContractBlocked):
        validate_evidence_manifest(manifest_for(duplicate), duplicate, lock, claim, identity)
    missing = dict(artifacts)
    del missing[EVIDENCE_DBUS_EVENTS]
    with pytest.raises(ContractBlocked):
        validate_evidence_manifest(manifest_for(missing), missing, lock, claim, identity)
    corrupt_hashes = dict(manifest.artifacts_sha256)
    corrupt_hashes[EVIDENCE_DBUS_EVENTS] = "0" * 64
    with pytest.raises(ContractBlocked):
        validate_evidence_manifest(replace(manifest, artifacts_sha256=corrupt_hashes),
                                   artifacts, lock, claim, identity)
    with pytest.raises(ContractBlocked):
        validate_evidence_manifest(replace(manifest, close_complete=False), artifacts, lock, claim, identity)

    class CloseErrorWriter(Stage1AEvidenceWriter):
        def close(self) -> None:
            super().close()
            raise OSError(errno.EIO, "mock close failure")

    failed_root = tmp_path / "failed-close"
    failed_writer = CloseErrorWriter(failed_root / "stage1a_evid")
    failed_harness, _, _, _ = _build_harness(failed_root, evidence_writer=failed_writer)
    failed_report = failed_harness.run_once()
    assert failed_report.outcome == OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
    assert failed_report.close_errors
    assert not (failed_root / "stage1a_evid" / EVIDENCE_OBSERVER_REPORT).exists()


# =============================================================================
# 3. İki Kez Yürütme / Retry Yasağı
# =============================================================================

def test_single_shot_forbids_double_execution_and_retry(tmp_path: Path) -> None:
    harness, h_ops, _, _ = _build_harness(tmp_path)
    first = harness.run_once()
    assert first.outcome == OUTCOME_STAGE1A_MOCK_PASS

    with pytest.raises(Stage1AHarnessBlockedError, match=REASON_SINGLE_SHOT_ALREADY_EXECUTED):
        harness.run_once()
    assert len(h_ops.create_calls) == 1

    with pytest.raises(Stage1AHarnessConfigError, match="max_retries"):
        Stage1AHarnessConfig(max_retries=1)
    with pytest.raises(Stage1AHarnessConfigError, match="max_retries"):
        Stage1AResourceProfile(max_retries=1)
    with pytest.raises(Stage1AHarnessConfigError, match="unit_count"):
        Stage1AResourceProfile(unit_count=2)


def test_claim_survives_new_instance_and_failed_first_run(tmp_path: Path) -> None:
    first, _, _, _ = _build_harness(tmp_path, host_ops=FakeStage1AHostOps(
        preflight=_make_good_preflight(preflight_error="synthetic failure")))
    assert first.run_once().outcome == OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
    second, host, _, _ = _build_harness(tmp_path)
    with pytest.raises(Stage1AHarnessBlockedError, match=REASON_SINGLE_SHOT_ALREADY_EXECUTED):
        second.run_once()
    assert host.create_calls == []


def test_evidence_writer_rejects_symlinks_and_overwrite(tmp_path: Path) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_text("untouched")
    (tmp_path / "linked").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(OSError):
        Stage1AEvidenceWriter(tmp_path / "linked" / "evidence").ensure_dir()
    writer = Stage1AEvidenceWriter(tmp_path / "safe")
    writer.write_text("positive.txt", "mock")
    assert stat.S_IMODE((tmp_path / "safe").stat().st_mode) == 0o700
    assert stat.S_IMODE((tmp_path / "safe" / "positive.txt").stat().st_mode) == 0o600
    with pytest.raises(FileExistsError):
        writer.write_text("positive.txt", "overwrite")
    (tmp_path / "safe" / "linked.txt").symlink_to(outside)
    with pytest.raises(FileExistsError):
        writer.write_text("linked.txt", "overwrite")
    assert outside.read_text() == "untouched"
    with pytest.raises(OSError):
        Stage1AEvidenceWriter(tmp_path / "safe" / "positive.txt").ensure_dir()
    permissive = tmp_path / "permissive"
    permissive.mkdir(mode=0o755)
    with pytest.raises(PermissionError):
        Stage1AEvidenceWriter(permissive).ensure_dir()


def test_claim_conflict_and_bad_claim_permissions(tmp_path: Path) -> None:
    path = tmp_path / "claims"
    first = Stage1AEvidenceWriter(path)
    first.claim("op", SYNTH_UNIT)
    with pytest.raises(Stage1AHarnessBlockedError, match=REASON_SINGLE_SHOT_ALREADY_EXECUTED):
        Stage1AEvidenceWriter(path).claim("op", SYNTH_UNIT)
    assert len(list(path.glob("operation_claim_*.lock"))) == 1
    marker = path / ".stage1a_evidence"
    marker.chmod(0o666)
    with pytest.raises(PermissionError):
        Stage1AEvidenceWriter(path).claim("other", SYNTH_UNIT)


def test_writer_close_idempotent_and_marker_failure_does_not_leak_fd(tmp_path: Path) -> None:
    count = lambda: len(os.listdir("/proc/self/fd"))
    before = count()
    writer = Stage1AEvidenceWriter(tmp_path / "evidence")
    writer.ensure_dir()
    assert count() == before + 1
    writer.close()
    writer.close()
    assert count() == before
    marker = tmp_path / "evidence" / ".stage1a_evidence"
    marker.chmod(0o666)
    with pytest.raises(PermissionError):
        Stage1AEvidenceWriter(tmp_path / "evidence").ensure_dir()
    assert count() == before


def test_harness_closes_writer_on_success_early_stop_and_claim_conflict(tmp_path: Path) -> None:
    count = lambda: len(os.listdir("/proc/self/fd"))
    before = count()
    success, _, _, _ = _build_harness(tmp_path / "success")
    assert success.run_once().outcome == OUTCOME_STAGE1A_MOCK_PASS
    assert count() == before
    stopped, _, _, _ = _build_harness(tmp_path / "stopped", host_ops=FakeStage1AHostOps(
        preflight=_make_good_preflight(preflight_error="mock stop")))
    assert stopped.run_once().outcome == OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
    assert count() == before
    conflict, _, _, _ = _build_harness(tmp_path / "success")
    with pytest.raises(Stage1AHarnessBlockedError, match=REASON_SINGLE_SHOT_ALREADY_EXECUTED):
        conflict.run_once()
    assert count() == before


def test_writer_close_error_never_returns_pass_or_pass_json(tmp_path: Path) -> None:
    class CloseErrorWriter(Stage1AEvidenceWriter):
        def close(self) -> None:
            super().close()
            raise OSError(errno.EIO, "mock close failure")

    count = lambda: len(os.listdir("/proc/self/fd"))
    before = count()
    writer = CloseErrorWriter(tmp_path / "evidence")
    harness, _, _, _ = _build_harness(tmp_path, evidence_writer=writer)
    report = harness.run_once()
    assert report.outcome == OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
    assert report.reason == REASON_RESOURCE_CLOSE_FAILED
    assert report.slot_release_status == SLOT_RELEASE_NO_RELEASE
    assert not (tmp_path / "evidence" / EVIDENCE_OBSERVER_REPORT).exists()
    assert count() == before


def test_unmarked_backend_and_real_flags_are_rejected_before_touch(tmp_path: Path) -> None:
    class UnmarkedHost(FakeStage1AHostOps):
        mock_only = False
    host = UnmarkedHost()
    harness, _, _, _ = _build_harness(tmp_path, host_ops=host)
    with pytest.raises(Stage1AHarnessBlockedError, match="NO_REAL_RUN"):
        harness.run_once()
    assert host.create_calls == []
    harness, host, _, _ = _build_harness(tmp_path, approval=_make_approval(allow_real_os_calls=True))
    with pytest.raises(Stage1AHarnessBlockedError, match="NO_REAL_RUN"):
        harness.run_once()
    assert host.create_calls == []


# =============================================================================
# 4. ZERO_TOUCH Preflight Hataları ve Çakışan Birim
# =============================================================================

@pytest.mark.parametrize(
    "preflight_kwargs,expected_reason",
    [
        ({"preflight_error": "MOCK_PREFLIGHT_IO_ERR"}, REASON_PREFLIGHT_FAILED),
        ({"systemd_user_state": "degraded"}, REASON_PREFLIGHT_SYSTEMD_NOT_RUNNING),
        ({"cgroup_fs_type": "tmpfs"}, REASON_PREFLIGHT_NOT_CGROUP2),
        ({"delegated_controllers": ("memory",)}, REASON_PREFLIGHT_CONTROLLERS_MISSING),
        ({"target_unit_load_state": "loaded"}, REASON_PREFLIGHT_UNIT_CONFLICT),
        (
            {"conflicting_units": ("qit-stage1-noop-stale.service",)},
            REASON_PREFLIGHT_UNIT_CONFLICT,
        ),
        ({"user_bus_socket_present": False}, REASON_PREFLIGHT_USER_BUS_UNAVAILABLE),
    ],
)
def test_preflight_failures_enforce_zero_touch(
    tmp_path: Path,
    preflight_kwargs: Dict[str, Any],
    expected_reason: str,
) -> None:
    h_ops = FakeStage1AHostOps(preflight=_make_good_preflight(**preflight_kwargs))
    harness, _, s_ops, d_wire = _build_harness(tmp_path, host_ops=h_ops)
    report = harness.run_once()

    assert report.outcome == OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
    assert report.stop_required is True
    assert report.reason == expected_reason
    assert report.slot_release_status == SLOT_RELEASE_NO_RELEASE
    assert report.zero_touch_preserved is True
    assert report.preflight_passed is False
    assert report.unit_created is False
    assert report.stop_called is False
    assert h_ops.create_calls == []
    assert s_ops.fd_opened is False
    assert d_wire.stop_unit_calls == []
    assert h_ops.close_calls == 1


def test_foreign_unit_and_ambiguous_state_abort_without_stop_unit(tmp_path: Path) -> None:
    h_foreign = FakeStage1AHostOps(launch=_make_good_launch(unit_name="foreign-other.service"))
    harness_f, _, _, d_wire_f = _build_harness(tmp_path / "f", host_ops=h_foreign)
    rep_f = harness_f.run_once()
    assert rep_f.outcome == OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
    assert rep_f.reason == REASON_FOREIGN_UNIT_ABORT
    assert rep_f.stop_called is False
    assert d_wire_f.stop_unit_calls == []

    h_amb = FakeStage1AHostOps(launch=_make_good_launch(active_state="activating", sub_state="start"))
    harness_a, _, _, d_wire_a = _build_harness(tmp_path / "a", host_ops=h_amb)
    rep_a = harness_a.run_once()
    assert rep_a.outcome == OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
    assert rep_a.reason == REASON_AMBIGUOUS_UNIT_STATE
    assert rep_a.stop_called is False
    assert d_wire_a.stop_unit_calls == []


# =============================================================================
# 5. Limit Kayması (64M / 512M / 1152M ve Diğer Limitler)
# =============================================================================

@pytest.mark.parametrize(
    "limit_override,expected_drift_substr",
    [
        ({"memory_max_bytes": 128 * 1024 * 1024}, "MemoryMax_drift"),
        ({"memory_swap_max_bytes": 1024}, "MemorySwapMax_drift"),
        ({"tasks_max": 8}, "TasksMax_drift"),
        ({"limit_as_bytes": 256 * 1024 * 1024}, "LimitAS_drift"),
        ({"limit_as_bytes": 1152 * 1024 * 1024}, "1152_BLOCKED_OBSERVED"),
        ({"runtime_max_sec": 60}, "RuntimeMaxSec_drift"),
        ({"timeout_stop_sec": 10}, "TimeoutStopSec_drift"),
        ({"kill_mode": "process"}, "KillMode_drift"),
        ({"service_type": "simple"}, "Type_drift"),
    ],
)
def test_runtime_limit_drift_aborts_before_stop_unit(
    tmp_path: Path,
    limit_override: Dict[str, Any],
    expected_drift_substr: str,
) -> None:
    h_ops = FakeStage1AHostOps(limits=_make_good_limits(**limit_override))
    harness, _, s_ops, d_wire = _build_harness(tmp_path, host_ops=h_ops)
    report = harness.run_once()

    assert report.outcome == OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
    assert report.stop_required is True
    assert report.reason == REASON_LIMIT_DRIFT_ABORT
    assert report.slot_release_status == SLOT_RELEASE_NO_RELEASE
    assert report.limits_verified is False
    assert report.stop_called is False
    assert any(expected_drift_substr in d for d in report.limit_drift_details)
    assert s_ops.fd_opened is False
    assert d_wire.stop_unit_calls == []


def test_immutable_profile_rejects_limit_and_forbidden_flag_drift() -> None:
    with pytest.raises(Stage1AHarnessConfigError, match="1152_BLOCKED"):
        Stage1AResourceProfile(limit_as_mib=1152)
    with pytest.raises(Stage1AHarnessConfigError, match="512_MIB_UNCHANGED"):
        Stage1AResourceProfile(limit_as_mib=256)
    with pytest.raises(Stage1AHarnessConfigError, match="MemoryMax"):
        Stage1AResourceProfile(memory_max_spec="128M")
    with pytest.raises(Stage1AHarnessConfigError, match="YASAKLI_EYLEM"):
        Stage1AResourceProfile(allow_collect_flag=True)
    with pytest.raises(Stage1AHarnessConfigError, match="YASAKLI_EYLEM"):
        Stage1AResourceProfile(allow_reset_failed=True)
    with pytest.raises(Stage1AHarnessConfigError, match="YASAKLI_EYLEM"):
        Stage1AResourceProfile(allow_hard_kill_sigkill=True)
    with pytest.raises(Stage1AHarnessConfigError, match="YASAKLI_EYLEM"):
        Stage1AResourceProfile(allow_cgroup_write=True)
    with pytest.raises(Stage1AHarnessConfigError, match="YASAKLI_EYLEM"):
        Stage1AResourceProfile(allow_solver_execution=True)


# =============================================================================
# 6. Gözlemci Fail-Closed Senaryoları (populated!=1, PID reuse, READY, GC, JobRemoved, Dual ID, Çelişki)
# =============================================================================

def test_initial_populated_not_one_stops_before_stop_unit(tmp_path: Path) -> None:
    clk = FakeMonotonicClock()
    s_ops = FakeLinuxSyscallOps(clk, initial_cgroup_bytes=b"populated 0\nfrozen 0\n")
    harness, _, _, d_wire = _build_harness(tmp_path, clock=clk, syscall_ops=s_ops)
    report = harness.run_once()

    assert report.outcome == OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
    assert report.reason == REASON_PRE_STOP_NOT_POPULATED
    assert report.slot_release_status == SLOT_RELEASE_NO_RELEASE
    assert report.stop_called is False
    assert d_wire.stop_unit_calls == []
    assert s_ops.fd_closed is True


def test_pid_reuse_pre_stop_aborts_without_stop_unit(tmp_path: Path) -> None:
    clk = FakeMonotonicClock()
    reused_stat = _make_proc_stat(starttime=SYNTH_STARTTIME + 555)
    s_ops = FakeLinuxSyscallOps(clk, pre_proc_stat_text=reused_stat)
    harness, _, _, d_wire = _build_harness(tmp_path, clock=clk, syscall_ops=s_ops)
    report = harness.run_once()

    assert report.outcome == OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
    assert report.reason == REASON_PID_REUSED_ABORT
    assert report.slot_release_status == SLOT_RELEASE_NO_RELEASE
    assert report.stop_called is False
    assert d_wire.stop_unit_calls == []
    assert s_ops.fd_closed is True


def test_missing_dbus_ready_barrier_aborts_without_stop_unit(tmp_path: Path) -> None:
    clk = FakeMonotonicClock()
    d_wire = FakeDbusWireClient(clk, fail_ping=True)
    harness, _, s_ops, _ = _build_harness(tmp_path, clock=clk, dbus_wire_client=d_wire)
    report = harness.run_once()

    assert report.outcome == OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
    assert report.reason == REASON_OBSERVER_NOT_READY
    assert report.slot_release_status == SLOT_RELEASE_NO_RELEASE
    assert report.stop_called is False
    assert d_wire.stop_unit_calls == []
    assert s_ops.fd_closed is True


@pytest.mark.parametrize(
    "syscall_kwargs,dbus_kwargs,expected_reasons",
    [
        ({"post_cgroup_errno": errno.ENOENT}, {}, {REASON_CLEANUP_INDETERMINATE_UNKNOWN}),
        ({"post_cgroup_errno": errno.ENODEV}, {}, {REASON_CLEANUP_INDETERMINATE_UNKNOWN}),
        ({"post_cgroup_bytes": b""}, {}, {REASON_CLEANUP_INDETERMINATE_UNKNOWN}),
        ({"post_poll_revents": POLLHUP_MASK}, {}, {REASON_CLEANUP_INDETERMINATE_UNKNOWN}),
        (
            {"post_cgroup_errno": errno.ENOENT},
            {"include_job_removed": False, "emit_unit_removed_early": True},
            {REASON_EARLY_GC_UNVERIFIED},
        ),
    ],
)
def test_early_gc_and_fd_errors_fail_closed_with_no_slot_release(
    tmp_path: Path,
    syscall_kwargs: Dict[str, Any],
    dbus_kwargs: Dict[str, Any],
    expected_reasons: set[str],
) -> None:
    clk = FakeMonotonicClock()
    s_ops = FakeLinuxSyscallOps(clk, **syscall_kwargs)
    d_wire = FakeDbusWireClient(clk, **dbus_kwargs)
    harness, _, _, _ = _build_harness(tmp_path, clock=clk, syscall_ops=s_ops, dbus_wire_client=d_wire)
    report = harness.run_once()

    assert report.outcome == OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
    assert report.stop_required is True
    assert report.reason in expected_reasons
    assert report.slot_release_status == SLOT_RELEASE_NO_RELEASE
    assert s_ops.fd_closed is True


def test_missing_job_removed_fails_closed(tmp_path: Path) -> None:
    clk = FakeMonotonicClock()
    d_wire = FakeDbusWireClient(clk, include_job_removed=False)
    harness, _, _, _ = _build_harness(tmp_path, clock=clk, dbus_wire_client=d_wire)
    report = harness.run_once()

    assert report.outcome == OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
    assert report.reason == REASON_STOP_JOB_UNVERIFIED
    assert report.slot_release_status == SLOT_RELEASE_NO_RELEASE


@pytest.mark.parametrize(
    "bad_post_invocation",
    [
        None,
        bytes.fromhex("ffffffffffffffffffffffffffffffff"),
    ],
)
def test_second_invocation_id_missing_or_mismatched_fails_closed(
    tmp_path: Path,
    bad_post_invocation: Any,
) -> None:
    clk = FakeMonotonicClock()
    d_wire = FakeDbusWireClient(
        clk,
        use_terminal_snapshot_path=True,
        snapshot_post_invocation=bad_post_invocation,
    )
    harness, _, _, _ = _build_harness(tmp_path, clock=clk, dbus_wire_client=d_wire)
    report = harness.run_once()

    assert report.outcome == OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
    assert report.stop_required is True
    assert report.reason in (REASON_IDENTITY_MISMATCH_ABORT, "TERMINAL_STATE_CONFLICT")
    assert report.slot_release_status == SLOT_RELEASE_NO_RELEASE


def test_dual_invocation_id_snapshot_pass_when_both_match(tmp_path: Path) -> None:
    clk = FakeMonotonicClock()
    d_wire = FakeDbusWireClient(
        clk,
        use_terminal_snapshot_path=True,
        snapshot_post_invocation=SYNTH_INVOCATION_BYTES,
    )
    harness, _, _, _ = _build_harness(tmp_path, clock=clk, dbus_wire_client=d_wire)
    report = harness.run_once()

    assert report.outcome == OUTCOME_STAGE1A_MOCK_PASS
    assert report.observer_report is not None
    assert report.observer_report.invocation_id_verified is True
    assert report.observer_report.terminal_state_verified is True


def test_cgroup_empty_but_leader_alive_conflict_fails_closed(tmp_path: Path) -> None:
    clk = FakeMonotonicClock()
    # Stop sonrası cgroup populated 0 okunuyor ama lider aynı starttime ile hâlâ canlı!
    s_ops = FakeLinuxSyscallOps(clk, post_proc_stat_text=_make_proc_stat())
    harness, _, _, _ = _build_harness(tmp_path, clock=clk, syscall_ops=s_ops)
    report = harness.run_once()

    assert report.outcome == OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
    assert report.reason == REASON_LEADER_ALIVE_GROUP_EMPTY
    assert report.slot_release_status == SLOT_RELEASE_NO_RELEASE


def test_single_six_second_observation_budget_enforced(tmp_path: Path) -> None:
    clk = FakeMonotonicClock()
    # Poll hiç olay dönmeden zamanı 6.5 sn ileri sıçratır -> tek 6.0 sn pencere dolar ve fail-closed biter
    s_ops = FakeLinuxSyscallOps(
        clk,
        post_poll_revents=0,
        post_cgroup_bytes=b"populated 1\nfrozen 0\n",
        poll_time_jump=6.5,
    )
    harness, _, _, _ = _build_harness(tmp_path, clock=clk, syscall_ops=s_ops)
    report = harness.run_once()

    assert report.observation_window_seconds == STAGE1A_IMMUTABLE_TOTAL_OBSERVATION_WINDOW_SEC
    assert len(s_ops.poll_calls) == 1
    assert report.outcome == OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
    assert report.slot_release_status == SLOT_RELEASE_NO_RELEASE


# =============================================================================
# 7. Kanıt Dosyası Yazma Hatası ve Kaynak Kapatma Hataları (Asla Sahte PASS Yok)
# =============================================================================

@pytest.mark.parametrize(
    "fail_filename",
    [
        EVIDENCE_PREFLIGHT_SUMMARY,
        EVIDENCE_OWNERSHIP_LOCK,
        EVIDENCE_CGROUP_POST,
        EVIDENCE_OBSERVER_REPORT,
    ],
)
def test_evidence_write_error_is_fail_closed_never_fake_pass(
    tmp_path: Path,
    fail_filename: str,
) -> None:
    writer = FailingEvidenceWriter(tmp_path / "evid_fail", fail_on_filename=fail_filename)
    harness, h_ops, s_ops, d_wire = _build_harness(tmp_path, evidence_writer=writer)
    report = harness.run_once()

    assert report.outcome == OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
    assert report.stop_required is True
    assert report.reason == REASON_EVIDENCE_WRITE_FAILED
    assert report.slot_release_status == SLOT_RELEASE_NO_RELEASE
    assert any(fail_filename in err for err in report.write_errors)
    assert h_ops.close_calls == 1
    if s_ops.fd_opened:
        assert s_ops.fd_closed is True


@pytest.mark.parametrize("close_target", ["fd", "dbus", "host_ops"])
def test_resource_close_error_is_fail_closed_never_fake_pass(
    tmp_path: Path,
    close_target: str,
) -> None:
    clk = FakeMonotonicClock()
    h_ops = FakeStage1AHostOps(
        close_raises=RuntimeError("host_close_err") if close_target == "host_ops" else None
    )
    s_ops = FakeLinuxSyscallOps(
        clk,
        close_raises=OSError(errno.EIO, "fd_close_err") if close_target == "fd" else None,
    )
    d_wire = FakeDbusWireClient(
        clk,
        close_raises=RuntimeError("dbus_close_err") if close_target == "dbus" else None,
    )
    harness, _, _, _ = _build_harness(
        tmp_path, clock=clk, host_ops=h_ops, syscall_ops=s_ops, dbus_wire_client=d_wire
    )
    report = harness.run_once()

    assert report.outcome == OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
    assert report.stop_required is True
    assert report.reason == REASON_RESOURCE_CLOSE_FAILED
    assert report.slot_release_status == SLOT_RELEASE_NO_RELEASE
    assert len(report.close_errors) >= 1


# =============================================================================
# 8. Statik / AST Güvenlik Sınırı ve Dürüst Özet Doğrulaması
# =============================================================================

def test_static_ast_forbids_real_subprocess_signals_and_production_coupling() -> None:
    module_path = Path(__file__).resolve().parents[1] / "qit_solver" / "p6_s5_stage1a_harness.py"
    source = module_path.read_text(encoding="utf-8")
    tree = ast.parse(source)

    forbidden_imports = {
        "subprocess",
        "signal",
        "socket",
        "qit_solver.http_execution",
        "qit_solver.solver",
        "qit_solver.scheduling",
    }
    imported_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_names.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_names.add(node.module)

    assert imported_names.isdisjoint(forbidden_imports), (
        f"Yasaklı import tespit edildi: {imported_names & forbidden_imports}"
    )

    forbidden_calls = {"kill", "killpg", "system", "popen", "Popen", "run", "execv", "execve"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            assert node.func.attr not in forbidden_calls, (
                f"Yasaklı çağrı tespit edildi: .{node.func.attr}()"
            )

    summary = build_stage1a_harness_boundary_summary()
    assert summary["evidence_class"] == "MOCK_ONLY"
    assert summary["feature_enabled_by_default"] is False
    assert summary["configured_rlimit_as_mib"] == 512
    assert summary["blocked_candidate_mib"] == 1152
    assert summary["canonical_problem_sha256"] == CANONICAL_PROBLEM_SHA256
    assert summary["stage1a_real_host_status"] == "STAGE1A_NOT_PASSED"
    assert "108_RUN_NO_GO" in summary["gates_kept_closed"]
    assert "NEW_HUMAN_APPROVAL_REQUIRED" in summary["gates_kept_closed"]
