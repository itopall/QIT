"""P6/S5/S2-p: Aşama 1A tek seferlik, varsayılan kapalı ve açık insan onaylı güvenli yürütücü (MOCK_ONLY / NO_REAL_RUN).

Bu modül, PR #229 (`qit_solver/p6_s5_dual_channel_observer.py`) ve PR #231
(`qit_solver/p6_s5_linux_host_adapter.py`, `qit_solver/p6_s5_systemd_dbus_transport.py`)
bileşenlerini **tekil, açık onay gerektiren Aşama 1A operasyon protokolünde** birleştiren
ayrı ve varsayılan olarak pasif (inert) yürütücüyü (harness) tanımlar.

DEĞİŞTİRİLEMEZ GÜVENLİK VE KANIT SINIRLARI (Issue #232 / #219):
- Bu modül canlı Aşama 1A deneme izni VERMEZ (`NO_REAL_RUN / LIVE_STAGE1A_NOT_AUTHORIZED`).
- Üretim yürütücüsüne (`qit_solver/http_execution.py`, `ExecutionConfig`) bağlanmaz ve
  otomatik etkinleştirilmez.
- Varsayılan durum kesinlikle kapalıdır (`enabled=False`, `approval=None`,
  `operator_approved=False`, `dbus_transport_approved=False`, `unit_creation_approved=False`,
  `allow_real_os_calls=False`, `allow_real_dbus_io=False`, `allow_real_unit_creation=False`).
- Tek hedef birim (`unit_count=1`), tek `operation_id`, tek `InvocationID`, `ControlGroup`,
  lider `PID/starttime/PGID/SID` kilidi ve değiştirilemez onaylı kaynak profili zorunludur:
  `Type=exec`, `MemoryMax=64M`, `MemorySwapMax=0`, `TasksMax=4`, `LimitAS=512M`,
  `RuntimeMaxSec=30s`, `TimeoutStopSec=5s`, `KillMode=control-group`, `/bin/sleep 20`.
- `max_retries=0` sabittir; aynı yürütücü iki kez çalıştırılamaz.
- Kesin yasaklar: `--collect`, `reset-failed`, `SIGKILL`, cgroup yazımı, solver çalıştırma,
  108 koşu.
- Belirsiz kimlik, preflight hatası veya limit kaymasında `ZERO_TOUCH / ABORT` uygulanır;
  yanlış hedefe mutasyon kesinlikle yapılmaz.
- Erken GC / `EOF` / `ENOENT` / `ENODEV` / `POLLHUP` / `POLLNVAL` / kanıt yazma veya kaynak
  kapatma hatalarında fail-closed `STOPPED_FAIL_CLOSED` ve `NO_SLOT_RELEASE` verilir.
- Sentetik kanıt çıktısı daima `MOCK_ONLY` olarak işaretlenir:
  `STAGE1A_NOT_PASSED / REAL_OS_UNVERIFIED / HARD_KILL_CLEANUP_UNVERIFIED /
  NO_STAGE_1B / NO_SOLVER / 512_MIB_UNCHANGED / 1152_BLOCKED /
  108_RUN_NO_GO / NEW_HUMAN_APPROVAL_REQUIRED`.
"""
from __future__ import annotations

import abc
from dataclasses import asdict, dataclass, field, replace
import json
import math
import os
import hashlib
from pathlib import Path
import re
import stat
import threading
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from qit_solver.p6_s5_dual_channel_observer import (
    BLOCKED_CANDIDATE_1152_MIB,
    CANONICAL_PROBLEM_SHA256,
    DEFAULT_RLIMIT_AS_MIB,
    ENFORCEMENT_STATUS,
    EVIDENCE_PROVENANCE_MOCK,
    FEATURE_ENABLED_DEFAULT,
    OUTCOME_CLEANUP_VERIFIED_MOCK,
    OUTCOME_STOPPED_FAIL_CLOSED,
    REAL_HARD_KILL_CLEANUP_STATUS,
    REAL_OS_DUAL_CHANNEL_STATUS,
    REASON_FEATURE_DISABLED,
    REASON_NONE,
    STAGE1A_REAL_HOST_STATUS,
    CgroupEventRead,
    CgroupFdHandle,
    DbusBarrierStatus,
    DbusEvent,
    DualChannelBackend,
    DualChannelCleanupObserver,
    DualChannelObservationReport,
    DualChannelObserverBlockedError,
    DualChannelObserverConfig,
    DualChannelObserverConfigError,
    LeaderProcProbe,
    StopUnitResponse,
    UnitOwnershipLock,
)
from qit_solver.p6_s5_linux_host_adapter import (
    ALLOW_REAL_OS_CALLS_DEFAULT,
    LinuxHostAdapterConfig,
    LinuxHostDualChannelAdapter,
    LinuxHostSyscallOps,
    SingleOperationAuthorization,
    parse_proc_stat,
    validate_strict_cgroup_control_group,
)
from qit_solver.p6_s5_systemd_dbus_transport import (
    ALLOW_REAL_DBUS_IO_DEFAULT,
    DbusSessionWireClient,
    DbusTransportApproval,
    OptInSystemdUserDbusTransport,
    SystemdUserDbusTransportConfig,
)

# =============================================================================
# Kanonik Sabitler ve Değiştirilemez Aşama 1A Profil Sınırları (Issue #232)
# =============================================================================

HARNESS_STATUS = "STAGE1A_HARNESS_PREPARED_MOCK_ONLY"
EVIDENCE_CLASS_MOCK_ONLY = "MOCK_ONLY"
ALLOW_REAL_UNIT_CREATION_DEFAULT = False

STAGE1A_IMMUTABLE_SERVICE_TYPE = "exec"
STAGE1A_IMMUTABLE_MEMORY_MAX_SPEC = "64M"
STAGE1A_IMMUTABLE_MEMORY_MAX_BYTES = 64 * 1024 * 1024
STAGE1A_IMMUTABLE_MEMORY_SWAP_MAX_SPEC = "0"
STAGE1A_IMMUTABLE_MEMORY_SWAP_MAX_BYTES = 0
STAGE1A_IMMUTABLE_TASKS_MAX = 4
STAGE1A_IMMUTABLE_LIMIT_AS_MIB = DEFAULT_RLIMIT_AS_MIB
STAGE1A_IMMUTABLE_LIMIT_AS_SPEC = "512M"
STAGE1A_IMMUTABLE_LIMIT_AS_BYTES = 512 * 1024 * 1024
STAGE1A_IMMUTABLE_RUNTIME_MAX_SPEC = "30s"
STAGE1A_IMMUTABLE_RUNTIME_MAX_SEC = 30
STAGE1A_IMMUTABLE_TIMEOUT_STOP_SPEC = "5s"
STAGE1A_IMMUTABLE_TIMEOUT_STOP_SEC = 5
STAGE1A_IMMUTABLE_CONFIRM_GRACE_SEC = 1.0
STAGE1A_IMMUTABLE_TOTAL_OBSERVATION_WINDOW_SEC = 6.0
STAGE1A_IMMUTABLE_KILL_MODE = "control-group"
STAGE1A_IMMUTABLE_COMMAND: Tuple[str, ...] = ("/bin/sleep", "20")
STAGE1A_IMMUTABLE_UNIT_COUNT = 1
STAGE1A_IMMUTABLE_MAX_RETRIES = 0

STAGE1A_STATUS_BANNER = (
    "STAGE1A_NOT_PASSED / REAL_OS_UNVERIFIED / HARD_KILL_CLEANUP_UNVERIFIED / "
    "NO_STAGE_1B / NO_SOLVER / 512_MIB_UNCHANGED / 1152_BLOCKED / "
    "108_RUN_NO_GO / NEW_HUMAN_APPROVAL_REQUIRED"
)

# Çıktı durum sabitleri
OUTCOME_STAGE1A_MOCK_PASS = "STAGE1A_MOCK_PASS"
OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED = OUTCOME_STOPPED_FAIL_CLOSED

SLOT_RELEASE_NO_RELEASE = "NO_SLOT_RELEASE"
SLOT_RELEASE_MOCK_ONLY_NO_PRODUCTION_SLOT = "MOCK_ONLY_NO_PRODUCTION_SLOT"

# Fail-closed neden kodları
REASON_SINGLE_SHOT_ALREADY_EXECUTED = "SINGLE_SHOT_ALREADY_EXECUTED"
REASON_PREFLIGHT_FAILED = "PREFLIGHT_FAILED_ZERO_TOUCH"
REASON_PREFLIGHT_SYSTEMD_NOT_RUNNING = "PREFLIGHT_SYSTEMD_NOT_RUNNING_ZERO_TOUCH"
REASON_PREFLIGHT_NOT_CGROUP2 = "PREFLIGHT_NOT_CGROUP2_ZERO_TOUCH"
REASON_PREFLIGHT_CONTROLLERS_MISSING = "PREFLIGHT_CONTROLLERS_MISSING_ZERO_TOUCH"
REASON_PREFLIGHT_UNIT_CONFLICT = "PREFLIGHT_UNIT_CONFLICT_ZERO_TOUCH"
REASON_PREFLIGHT_USER_BUS_UNAVAILABLE = "PREFLIGHT_USER_BUS_UNAVAILABLE_ZERO_TOUCH"
REASON_UNIT_CREATION_FAILED = "UNIT_CREATION_FAILED_ABORT"
REASON_FOREIGN_UNIT_ABORT = "FOREIGN_UNIT_ABORT"
REASON_AMBIGUOUS_UNIT_IDENTITY = "AMBIGUOUS_UNIT_IDENTITY_ABORT"
REASON_AMBIGUOUS_UNIT_STATE = "AMBIGUOUS_UNIT_STATE_ABORT"
REASON_PRE_LOCK_PROC_STAT_FAILED = "PRE_LOCK_PROC_STAT_FAILED_ABORT"
REASON_LIMIT_DRIFT_ABORT = "LIMIT_DRIFT_ABORT"
REASON_OBSERVATION_WINDOW_MISMATCH = "OBSERVATION_WINDOW_MISMATCH_ABORT"
REASON_EVIDENCE_WRITE_FAILED = "EVIDENCE_WRITE_FAILED_FAIL_CLOSED"
REASON_RESOURCE_CLOSE_FAILED = "RESOURCE_CLOSE_FAILED_FAIL_CLOSED"
REASON_OBSERVER_INTERNAL_ERROR = "OBSERVER_INTERNAL_ERROR_FAIL_CLOSED"

# Yasaklı bayrak / eylem denetim sabitleri
FORBIDDEN_ARGV_TOKENS = frozenset(
    {"--collect", "reset-failed", "SIGKILL", "-9", "--signal=KILL", "--signal=SIGKILL"}
)

_UNIT_NAME_RE = re.compile(r"^[A-Za-z0-9_.@:-]+\.service$")
_REQUIRED_CONTROLLERS = ("memory", "pids")

# Kanıt dosya adları
EVIDENCE_PREFLIGHT_SUMMARY = "preflight_summary.txt"
EVIDENCE_PREFLIGHT_SYSTEMD = "preflight_systemd_state.txt"
EVIDENCE_PREFLIGHT_CGROUP = "preflight_cgroup.txt"
EVIDENCE_PREFLIGHT_COLLISION = "preflight_unit_collision.txt"
EVIDENCE_OWNERSHIP_LOCK = "ownership_lock.env"
EVIDENCE_PROC_STAT_PRE = "proc_stat_pre.txt"
EVIDENCE_PROC_STAT_POST = "proc_stat_post.txt"
EVIDENCE_CGROUP_INITIAL = "cgroup_events_initial.txt"
EVIDENCE_CGROUP_POST = "cgroup_events_post.txt"
EVIDENCE_DBUS_EVENTS = "dbus_events.jsonl"
EVIDENCE_OBSERVER_REPORT = "observer_report.json"
EVIDENCE_SYSTEMD_JOURNAL = "systemd_user_journal.log"


# =============================================================================
# İstisnalar
# =============================================================================

class Stage1AHarnessBlockedError(DualChannelObserverBlockedError):
    """Varsayılan inert mod, eksik insan onayı, çift çalıştırma veya NO_REAL_RUN engeli."""


class Stage1AHarnessConfigError(DualChannelObserverConfigError):
    """Değiştirilemez Aşama 1A profili veya güvenlik sınırları ihlal edildiğinde fırlatılır."""


# =============================================================================
# Yardımcı Doğrulayıcılar
# =============================================================================

def _validate_unit_name(unit_name: str) -> None:
    if not isinstance(unit_name, str) or not _UNIT_NAME_RE.match(unit_name):
        raise Stage1AHarnessConfigError(
            f"unit_name geçerli bir .service birim adı olmalıdır: {unit_name!r}"
        )


def _validate_clean_dir_path(name: str, raw_path: Any) -> Path:
    if isinstance(raw_path, Path):
        path_str = str(raw_path)
    elif isinstance(raw_path, str):
        path_str = raw_path
    else:
        raise Stage1AHarnessConfigError(f"{name} geçerli bir dizin yolu olmalıdır: {raw_path!r}")
    if not path_str.strip() or "\x00" in path_str:
        raise Stage1AHarnessConfigError(f"{name} boş veya NUL baytı içeremez: {path_str!r}")
    p = Path(path_str)
    if ".." in p.parts:
        raise Stage1AHarnessConfigError(f"{name} '..' yol bileşeni içeremez: {path_str!r}")
    return p


def _is_positive_int(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, int) and value > 0


def _is_non_negative_int(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, int) and value >= 0


# =============================================================================
# Değiştirilemez Veri Sözleşmeleri (Immutable Dataclasses)
# =============================================================================

@dataclass(frozen=True)
class Stage1AResourceProfile:
    """Onaylı ve değiştirilemez Aşama 1A kaynak ve komut profili (Issue #232).

    Bu profil yalnızca yapılandırma/komut modelini taşır; tek başına hiçbir süreç
    veya `systemd-run` çağrısı başlatmaz.
    """

    service_type: str = STAGE1A_IMMUTABLE_SERVICE_TYPE
    memory_max_spec: str = STAGE1A_IMMUTABLE_MEMORY_MAX_SPEC
    memory_max_bytes: int = STAGE1A_IMMUTABLE_MEMORY_MAX_BYTES
    memory_swap_max_spec: str = STAGE1A_IMMUTABLE_MEMORY_SWAP_MAX_SPEC
    memory_swap_max_bytes: int = STAGE1A_IMMUTABLE_MEMORY_SWAP_MAX_BYTES
    tasks_max: int = STAGE1A_IMMUTABLE_TASKS_MAX
    limit_as_mib: int = STAGE1A_IMMUTABLE_LIMIT_AS_MIB
    limit_as_spec: str = STAGE1A_IMMUTABLE_LIMIT_AS_SPEC
    limit_as_bytes: int = STAGE1A_IMMUTABLE_LIMIT_AS_BYTES
    runtime_max_spec: str = STAGE1A_IMMUTABLE_RUNTIME_MAX_SPEC
    runtime_max_sec: int = STAGE1A_IMMUTABLE_RUNTIME_MAX_SEC
    timeout_stop_spec: str = STAGE1A_IMMUTABLE_TIMEOUT_STOP_SPEC
    timeout_stop_sec: int = STAGE1A_IMMUTABLE_TIMEOUT_STOP_SEC
    confirm_grace_sec: float = STAGE1A_IMMUTABLE_CONFIRM_GRACE_SEC
    kill_mode: str = STAGE1A_IMMUTABLE_KILL_MODE
    command: Tuple[str, ...] = STAGE1A_IMMUTABLE_COMMAND
    unit_count: int = STAGE1A_IMMUTABLE_UNIT_COUNT
    max_retries: int = STAGE1A_IMMUTABLE_MAX_RETRIES
    allow_collect_flag: bool = False
    allow_reset_failed: bool = False
    allow_hard_kill_sigkill: bool = False
    allow_cgroup_write: bool = False
    allow_solver_execution: bool = False
    canonical_problem_sha256: str = CANONICAL_PROBLEM_SHA256

    def __post_init__(self) -> None:
        if self.service_type != STAGE1A_IMMUTABLE_SERVICE_TYPE:
            raise Stage1AHarnessConfigError(
                f"Type yalnızca {STAGE1A_IMMUTABLE_SERVICE_TYPE!r} olabilir: {self.service_type!r}"
            )
        if self.memory_max_spec != STAGE1A_IMMUTABLE_MEMORY_MAX_SPEC:
            raise Stage1AHarnessConfigError(
                f"MemoryMax yalnızca {STAGE1A_IMMUTABLE_MEMORY_MAX_SPEC!r} olabilir: "
                f"{self.memory_max_spec!r}"
            )
        if (
            isinstance(self.memory_max_bytes, bool)
            or self.memory_max_bytes != STAGE1A_IMMUTABLE_MEMORY_MAX_BYTES
        ):
            raise Stage1AHarnessConfigError(
                f"memory_max_bytes yalnızca {STAGE1A_IMMUTABLE_MEMORY_MAX_BYTES} olabilir: "
                f"{self.memory_max_bytes!r}"
            )
        if self.memory_swap_max_spec != STAGE1A_IMMUTABLE_MEMORY_SWAP_MAX_SPEC:
            raise Stage1AHarnessConfigError(
                f"MemorySwapMax yalnızca {STAGE1A_IMMUTABLE_MEMORY_SWAP_MAX_SPEC!r} olabilir: "
                f"{self.memory_swap_max_spec!r}"
            )
        if (
            isinstance(self.memory_swap_max_bytes, bool)
            or self.memory_swap_max_bytes != STAGE1A_IMMUTABLE_MEMORY_SWAP_MAX_BYTES
        ):
            raise Stage1AHarnessConfigError(
                f"memory_swap_max_bytes yalnızca 0 olabilir: {self.memory_swap_max_bytes!r}"
            )
        if isinstance(self.tasks_max, bool) or self.tasks_max != STAGE1A_IMMUTABLE_TASKS_MAX:
            raise Stage1AHarnessConfigError(
                f"TasksMax yalnızca {STAGE1A_IMMUTABLE_TASKS_MAX} olabilir: {self.tasks_max!r}"
            )
        if isinstance(self.limit_as_mib, bool) or not isinstance(self.limit_as_mib, int):
            raise Stage1AHarnessConfigError("limit_as_mib tamsayı olmalıdır.")
        if self.limit_as_mib == BLOCKED_CANDIDATE_1152_MIB:
            raise Stage1AHarnessConfigError(
                "1152_BLOCKED: 1152 MiB adayı kesin olarak engellidir; 512 MiB korunur."
            )
        if self.limit_as_mib != STAGE1A_IMMUTABLE_LIMIT_AS_MIB:
            raise Stage1AHarnessConfigError(
                f"512_MIB_UNCHANGED: limit_as_mib yalnızca {STAGE1A_IMMUTABLE_LIMIT_AS_MIB} "
                f"olabilir: {self.limit_as_mib!r}"
            )
        if self.limit_as_spec != STAGE1A_IMMUTABLE_LIMIT_AS_SPEC:
            raise Stage1AHarnessConfigError(
                f"LimitAS yalnızca {STAGE1A_IMMUTABLE_LIMIT_AS_SPEC!r} olabilir: "
                f"{self.limit_as_spec!r}"
            )
        if (
            isinstance(self.limit_as_bytes, bool)
            or self.limit_as_bytes != STAGE1A_IMMUTABLE_LIMIT_AS_BYTES
        ):
            raise Stage1AHarnessConfigError(
                f"limit_as_bytes yalnızca {STAGE1A_IMMUTABLE_LIMIT_AS_BYTES} olabilir: "
                f"{self.limit_as_bytes!r}"
            )
        if self.runtime_max_spec != STAGE1A_IMMUTABLE_RUNTIME_MAX_SPEC:
            raise Stage1AHarnessConfigError(
                f"RuntimeMaxSec yalnızca {STAGE1A_IMMUTABLE_RUNTIME_MAX_SPEC!r} olabilir: "
                f"{self.runtime_max_spec!r}"
            )
        if (
            isinstance(self.runtime_max_sec, bool)
            or self.runtime_max_sec != STAGE1A_IMMUTABLE_RUNTIME_MAX_SEC
        ):
            raise Stage1AHarnessConfigError(
                f"runtime_max_sec yalnızca {STAGE1A_IMMUTABLE_RUNTIME_MAX_SEC} olabilir: "
                f"{self.runtime_max_sec!r}"
            )
        if self.timeout_stop_spec != STAGE1A_IMMUTABLE_TIMEOUT_STOP_SPEC:
            raise Stage1AHarnessConfigError(
                f"TimeoutStopSec yalnızca {STAGE1A_IMMUTABLE_TIMEOUT_STOP_SPEC!r} olabilir: "
                f"{self.timeout_stop_spec!r}"
            )
        if (
            isinstance(self.timeout_stop_sec, bool)
            or self.timeout_stop_sec != STAGE1A_IMMUTABLE_TIMEOUT_STOP_SEC
        ):
            raise Stage1AHarnessConfigError(
                f"timeout_stop_sec yalnızca {STAGE1A_IMMUTABLE_TIMEOUT_STOP_SEC} olabilir: "
                f"{self.timeout_stop_sec!r}"
            )
        if (
            isinstance(self.confirm_grace_sec, bool)
            or not isinstance(self.confirm_grace_sec, (int, float))
            or not math.isfinite(self.confirm_grace_sec)
            or abs(float(self.confirm_grace_sec) - STAGE1A_IMMUTABLE_CONFIRM_GRACE_SEC) > 1e-9
        ):
            raise Stage1AHarnessConfigError(
                f"confirm_grace_sec yalnızca {STAGE1A_IMMUTABLE_CONFIRM_GRACE_SEC} olabilir: "
                f"{self.confirm_grace_sec!r}"
            )
        if self.kill_mode != STAGE1A_IMMUTABLE_KILL_MODE:
            raise Stage1AHarnessConfigError(
                f"KillMode yalnızca {STAGE1A_IMMUTABLE_KILL_MODE!r} olabilir: {self.kill_mode!r}"
            )
        if self.command != STAGE1A_IMMUTABLE_COMMAND:
            raise Stage1AHarnessConfigError(
                f"Komut yalnızca {STAGE1A_IMMUTABLE_COMMAND!r} olabilir: {self.command!r}"
            )
        if isinstance(self.unit_count, bool) or self.unit_count != STAGE1A_IMMUTABLE_UNIT_COUNT:
            raise Stage1AHarnessConfigError(
                f"unit_count yalnızca {STAGE1A_IMMUTABLE_UNIT_COUNT} olabilir: {self.unit_count!r}"
            )
        if isinstance(self.max_retries, bool) or self.max_retries != STAGE1A_IMMUTABLE_MAX_RETRIES:
            raise Stage1AHarnessConfigError(
                f"max_retries yalnızca 0 olabilir (retry yasak): {self.max_retries!r}"
            )
        for forbidden_flag in (
            "allow_collect_flag",
            "allow_reset_failed",
            "allow_hard_kill_sigkill",
            "allow_cgroup_write",
            "allow_solver_execution",
        ):
            if getattr(self, forbidden_flag) is not False:
                raise Stage1AHarnessConfigError(
                    f"YASAKLI_EYLEM: {forbidden_flag} kesinlikle False olmalıdır."
                )
        if self.canonical_problem_sha256 != CANONICAL_PROBLEM_SHA256:
            raise Stage1AHarnessConfigError(
                "Kanonik problem SHA-256 uyuşmuyor; dondurulmuş özet korunmalıdır."
            )

    @property
    def total_observation_window_seconds(self) -> float:
        return float(self.timeout_stop_sec) + float(self.confirm_grace_sec)

    def build_systemd_run_argv(self, unit_name: str) -> Tuple[str, ...]:
        """Onaylı Aşama 1A `systemd-run` komut modelini üretir (hiçbir süreç başlatmaz)."""
        _validate_unit_name(unit_name)
        argv = (
            "systemd-run",
            "--user",
            f"--unit={unit_name}",
            f"--service-type={self.service_type}",
            f"--property=MemoryMax={self.memory_max_spec}",
            f"--property=MemorySwapMax={self.memory_swap_max_spec}",
            f"--property=TasksMax={self.tasks_max}",
            f"--property=LimitAS={self.limit_as_spec}",
            f"--property=RuntimeMaxSec={self.runtime_max_spec}",
            f"--property=TimeoutStopSec={self.timeout_stop_spec}",
            f"--property=KillMode={self.kill_mode}",
            *self.command,
        )
        for token in argv:
            if token in FORBIDDEN_ARGV_TOKENS:
                raise Stage1AHarnessConfigError(
                    f"YASAKLI_KOMUT_BAYRAĞI tespit edildi: {token!r}"
                )
        return argv


@dataclass(frozen=True)
class Stage1AHumanApproval:
    """Aşama 1A tekil operasyonu için ayrı ve açık insan onay kapıları."""

    operation_id: str
    approval_id: str
    target_unit_name: str
    expected_uid: int
    operator_approved: bool = False
    dbus_transport_approved: bool = False
    unit_creation_approved: bool = False
    allow_real_os_calls: bool = ALLOW_REAL_OS_CALLS_DEFAULT
    allow_real_dbus_io: bool = ALLOW_REAL_DBUS_IO_DEFAULT
    allow_real_unit_creation: bool = ALLOW_REAL_UNIT_CREATION_DEFAULT

    def __post_init__(self) -> None:
        if not isinstance(self.operation_id, str) or not self.operation_id.strip():
            raise Stage1AHarnessConfigError("operation_id boş olamaz.")
        if not isinstance(self.approval_id, str) or not self.approval_id.strip():
            raise Stage1AHarnessConfigError("approval_id boş olamaz.")
        _validate_unit_name(self.target_unit_name)
        if not _is_non_negative_int(self.expected_uid):
            raise Stage1AHarnessConfigError(
                f"expected_uid negatif olmayan tamsayı olmalıdır: {self.expected_uid!r}"
            )
        for flag_name in (
            "operator_approved",
            "dbus_transport_approved",
            "unit_creation_approved",
            "allow_real_os_calls",
            "allow_real_dbus_io",
            "allow_real_unit_creation",
        ):
            if not isinstance(getattr(self, flag_name), bool):
                raise Stage1AHarnessConfigError(f"{flag_name} bool olmalıdır.")


@dataclass(frozen=True)
class Stage1AHarnessConfig:
    """Varsayılan olarak pasif (`enabled=False`) Aşama 1A güvenli yürütücü yapılandırması."""

    enabled: bool = FEATURE_ENABLED_DEFAULT
    approval: Optional[Stage1AHumanApproval] = None
    profile: Stage1AResourceProfile = field(default_factory=Stage1AResourceProfile)
    evidence_dir: Optional[str] = None
    cgroup_root: str = "/sys/fs/cgroup"
    proc_root: str = "/proc"
    max_retries: int = STAGE1A_IMMUTABLE_MAX_RETRIES
    rlimit_as_mib: int = DEFAULT_RLIMIT_AS_MIB
    canonical_problem_sha256: str = CANONICAL_PROBLEM_SHA256
    evidence_class: str = EVIDENCE_CLASS_MOCK_ONLY

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise Stage1AHarnessConfigError("enabled bir bool olmalıdır.")
        if self.approval is not None and not isinstance(self.approval, Stage1AHumanApproval):
            raise Stage1AHarnessConfigError(
                "approval bir Stage1AHumanApproval örneği veya None olmalıdır."
            )
        if not isinstance(self.profile, Stage1AResourceProfile):
            raise Stage1AHarnessConfigError("profile bir Stage1AResourceProfile olmalıdır.")
        if self.evidence_dir is not None:
            _validate_clean_dir_path("evidence_dir", self.evidence_dir)
        if isinstance(self.max_retries, bool) or self.max_retries != STAGE1A_IMMUTABLE_MAX_RETRIES:
            raise Stage1AHarnessConfigError(
                f"max_retries yalnızca 0 olabilir (retry kesinlikle yasaktır): {self.max_retries!r}"
            )
        if isinstance(self.rlimit_as_mib, bool) or not isinstance(self.rlimit_as_mib, int):
            raise Stage1AHarnessConfigError("rlimit_as_mib tamsayı olmalıdır.")
        if self.rlimit_as_mib == BLOCKED_CANDIDATE_1152_MIB:
            raise Stage1AHarnessConfigError(
                "1152_BLOCKED: 1152 MiB adayı kesin olarak engellidir; 512 MiB korunur."
            )
        if self.rlimit_as_mib != DEFAULT_RLIMIT_AS_MIB:
            raise Stage1AHarnessConfigError(
                f"512_MIB_UNCHANGED: rlimit_as_mib yalnızca {DEFAULT_RLIMIT_AS_MIB} olabilir: "
                f"{self.rlimit_as_mib!r}"
            )
        if self.canonical_problem_sha256 != CANONICAL_PROBLEM_SHA256:
            raise Stage1AHarnessConfigError(
                "Kanonik problem SHA-256 uyuşmuyor; dondurulmuş özet korunmalıdır."
            )
        if self.evidence_class != EVIDENCE_CLASS_MOCK_ONLY:
            raise Stage1AHarnessConfigError(
                f"Bu sürümde evidence_class yalnızca {EVIDENCE_CLASS_MOCK_ONLY!r} olabilir: "
                f"{self.evidence_class!r}"
            )


@dataclass(frozen=True)
class Stage1APreflightSnapshot:
    """Salt-okunur preflight yoklama çıktısı."""

    systemd_user_state: Optional[str]
    cgroup_fs_type: Optional[str]
    delegated_controllers: Tuple[str, ...]
    target_unit_load_state: Optional[str]
    conflicting_units: Tuple[str, ...] = ()
    user_bus_socket_present: Optional[bool] = None
    preflight_error: Optional[str] = None


@dataclass(frozen=True)
class Stage1AUnitLaunchSnapshot:
    """Tekil transient birim oluşturma dönüş kaydı."""

    ok: bool
    unit_name: str
    invocation_id: Optional[str] = None
    control_group: Optional[str] = None
    main_pid: Optional[int] = None
    active_state: Optional[str] = None
    sub_state: Optional[str] = None
    error: Optional[str] = None


@dataclass(frozen=True)
class Stage1AUnitLimitSnapshot:
    """Birim oluşturulduktan sonra gözlenen kaynak limit kanıtı (kayma denetimi için)."""

    service_type: Optional[str]
    memory_max_bytes: Optional[int]
    memory_swap_max_bytes: Optional[int]
    tasks_max: Optional[int]
    limit_as_bytes: Optional[int]
    runtime_max_sec: Optional[int]
    timeout_stop_sec: Optional[int]
    kill_mode: Optional[str]
    error: Optional[str] = None


@dataclass(frozen=True)
class Stage1AHarnessReport:
    """Aşama 1A tek seferlik yürütücü nihai raporu (MOCK_ONLY / fail-closed)."""

    outcome: str
    stop_required: bool
    reason: str
    slot_release_status: str
    operation_id: str
    unit_name: str
    invocation_id: Optional[str]
    zero_touch_preserved: bool
    preflight_passed: bool
    unit_created: bool
    limits_verified: bool
    stop_called: bool
    observation_window_seconds: float
    observer_report: Optional[DualChannelObservationReport] = None
    planned_systemd_run_argv: Tuple[str, ...] = ()
    evidence_files: Tuple[str, ...] = ()
    limit_drift_details: Tuple[str, ...] = ()
    close_errors: Tuple[str, ...] = ()
    write_errors: Tuple[str, ...] = ()
    evidence_class: str = EVIDENCE_CLASS_MOCK_ONLY
    evidence_provenance: str = EVIDENCE_PROVENANCE_MOCK
    status_banner: str = STAGE1A_STATUS_BANNER
    real_os_dual_channel_status: str = REAL_OS_DUAL_CHANNEL_STATUS
    stage1a_real_host_status: str = STAGE1A_REAL_HOST_STATUS
    real_hard_kill_cleanup_status: str = REAL_HARD_KILL_CLEANUP_STATUS
    enforcement_status: str = ENFORCEMENT_STATUS
    configured_rlimit_as_mib: int = DEFAULT_RLIMIT_AS_MIB
    blocked_candidate_mib: int = BLOCKED_CANDIDATE_1152_MIB
    canonical_problem_sha256: str = CANONICAL_PROBLEM_SHA256

    def to_json_dict(self) -> Dict[str, Any]:
        payload = asdict(self)
        payload["planned_systemd_run_argv"] = list(self.planned_systemd_run_argv)
        payload["evidence_files"] = list(self.evidence_files)
        payload["limit_drift_details"] = list(self.limit_drift_details)
        payload["close_errors"] = list(self.close_errors)
        payload["write_errors"] = list(self.write_errors)
        return payload


# =============================================================================
# Enjekte Edilebilir Host Operasyonları & Kanıt Yazıcı Soyutlamaları
# =============================================================================

class Stage1AHostOps(abc.ABC):
    """Preflight, birim yaşam döngüsü ve salt-okunur kanıt okumaları için soyut arayüz.

    Bu issue'da yalnızca deterministik/sahte (mock) backend uygulanır; gerçek `systemd-run`,
    servis başlatma veya OS sinyali çalıştırılmaz.
    """

    @abc.abstractmethod
    def run_readonly_preflight(self, unit_name: str, uid: int) -> Stage1APreflightSnapshot:
        """Salt-okunur host preflight denetimini yapar (sıfır mutasyon)."""

    @abc.abstractmethod
    def create_transient_unit(
        self, argv: Tuple[str, ...], unit_name: str
    ) -> Stage1AUnitLaunchSnapshot:
        """Yalnızca açık onayla onaylı argv modeliyle tekil transient birim başlatır."""

    @abc.abstractmethod
    def read_unit_limits(
        self, unit_name: str, control_group: str, leader_pid: int
    ) -> Stage1AUnitLimitSnapshot:
        """Kilitli birim ve lider süreç için aktif kaynak limitlerini salt-okunur okur."""

    @abc.abstractmethod
    def read_proc_stat_raw(self, pid: int) -> Tuple[Optional[str], Optional[str]]:
        """`/proc/<pid>/stat` ham metnini salt-okunur okur: `(raw_text, error_or_status)`."""

    @abc.abstractmethod
    def read_unit_journal_readonly(self, unit_name: str) -> str:
        """Hedef birim için salt-okunur journal kaydını döndürür."""

    @abc.abstractmethod
    def close(self) -> None:
        """Host operasyon kaynaklarını idempotent biçimde serbest bırakır."""


class InertStage1AHostOps(Stage1AHostOps):
    """Varsayılan eylemsiz host operasyon sınıfı; her çağrıda NO_REAL_RUN engeli fırlatır."""

    def _block(self, op: str) -> Any:
        raise Stage1AHarnessBlockedError(
            f"NO_REAL_RUN / LIVE_STAGE1A_NOT_AUTHORIZED: InertStage1AHostOps.{op} engellendi. "
            "Bu modülde gerçek systemd-run veya canlı host çağrısı uygulanmaz."
        )

    def run_readonly_preflight(self, unit_name: str, uid: int) -> Stage1APreflightSnapshot:
        return self._block("run_readonly_preflight")

    def create_transient_unit(
        self, argv: Tuple[str, ...], unit_name: str
    ) -> Stage1AUnitLaunchSnapshot:
        return self._block("create_transient_unit")

    def read_unit_limits(
        self, unit_name: str, control_group: str, leader_pid: int
    ) -> Stage1AUnitLimitSnapshot:
        return self._block("read_unit_limits")

    def read_proc_stat_raw(self, pid: int) -> Tuple[Optional[str], Optional[str]]:
        return self._block("read_proc_stat_raw")

    def read_unit_journal_readonly(self, unit_name: str) -> str:
        return self._block("read_unit_journal_readonly")

    def close(self) -> None:
        self._block("close")


class Stage1AEvidenceWriter:
    """Kanıt dosyalarını izole dizine UTF-8 olarak yazan deterministik yazıcı."""

    def __init__(self, evidence_dir: Path) -> None:
        self.evidence_dir = _validate_clean_dir_path("evidence_dir", evidence_dir)
        self._written_files: List[str] = []
        self._written_sha256: Dict[str, str] = {}
        self._dir_fd: Optional[int] = None

    def close(self) -> None:
        """Kanıt dizini tanımlayıcısını en fazla bir kez kapatır."""
        fd, self._dir_fd = self._dir_fd, None
        if fd is not None:
            os.close(fd)

    @property
    def written_files(self) -> Tuple[str, ...]:
        return tuple(self._written_files)

    def ensure_dir(self) -> None:
        if self._dir_fd is not None:
            return
        parts = self.evidence_dir.absolute().parts[1:]
        fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
        try:
            for part in parts[:-1]:
                try:
                    next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                except FileNotFoundError:
                    os.mkdir(part, 0o700, dir_fd=fd)
                    next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                os.close(fd)
                fd = next_fd
            try:
                os.mkdir(parts[-1], 0o700, dir_fd=fd)
                created = True
            except FileExistsError:
                created = False
            self._dir_fd = os.open(parts[-1], os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            info = os.fstat(self._dir_fd)
            if info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise PermissionError("Kanıt dizini sahibi veya izinleri uygunsuz")
            if created:
                marker = os.open(".stage1a_evidence", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=self._dir_fd)
                os.close(marker)
            else:
                marker = os.open(".stage1a_evidence", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=self._dir_fd)
                try:
                    marker_info = os.fstat(marker)
                    if (not stat.S_ISREG(marker_info.st_mode) or
                            marker_info.st_uid != os.getuid() or marker_info.st_mode & 0o077):
                        raise PermissionError("Kanıt dizini işaretçisi uygunsuz")
                finally:
                    os.close(marker)
        except BaseException:
            self.close()
            raise
        finally:
            os.close(fd)

    def claim(self, operation_id: str, unit_name: str) -> None:
        self.ensure_dir()
        assert self._dir_fd is not None
        key = hashlib.sha256(json.dumps([operation_id, unit_name]).encode("utf-8")).hexdigest()
        name = f"operation_claim_{key}.lock"
        try:
            fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=self._dir_fd)
        except FileExistsError as exc:
            raise Stage1AHarnessBlockedError(REASON_SINGLE_SHOT_ALREADY_EXECUTED) from exc
        else:
            os.close(fd)

    def write_text(self, filename: str, content: str) -> Path:
        if not filename or "/" in filename or "\\" in filename or ".." in filename:
            raise Stage1AHarnessConfigError(f"Geçersiz kanıt dosya adı: {filename!r}")
        self.ensure_dir()
        assert self._dir_fd is not None
        fd = os.open(filename, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=self._dir_fd)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(content)
        except BaseException:
            raise
        target = self.evidence_dir / filename
        if filename not in self._written_files:
            self._written_files.append(filename)
        self._written_sha256[filename] = hashlib.sha256(content.encode("utf-8")).hexdigest()
        return target


# =============================================================================
# Gözlemci Kanal Kayıt Vekili (Mevcut Modüllere Dokunmadan Kanıt Yakalama)
# =============================================================================

class _RecordingDualChannelBackendProxy(DualChannelBackend):
    """`LinuxHostDualChannelAdapter` çağrılarını kanıt yazımı için kaydeden ince vekil."""

    def __init__(self, inner: DualChannelBackend) -> None:
        self._inner = inner
        self.initial_cgroup_read: Optional[CgroupEventRead] = None
        self.post_cgroup_read: Optional[CgroupEventRead] = None
        self.dbus_events: Tuple[DbusEvent, ...] = ()
        self.observed_timeout_seconds: Optional[float] = None
        self.stop_called: bool = False
        self.close_called: bool = False
        self.close_exception: Optional[str] = None

    def open_cgroup_events_fd(self, control_group: str) -> CgroupFdHandle:
        return self._inner.open_cgroup_events_fd(control_group)

    def read_cgroup_events_initial(self, handle: CgroupFdHandle) -> CgroupEventRead:
        res = self._inner.read_cgroup_events_initial(handle)
        self.initial_cgroup_read = res
        return res

    def prepare_dbus_observer(self, unit_name: str, invocation_id: str) -> DbusBarrierStatus:
        return self._inner.prepare_dbus_observer(unit_name, invocation_id)

    def probe_leader_proc(self, pid: int) -> LeaderProcProbe:
        return self._inner.probe_leader_proc(pid)

    def call_stop_unit(self, unit_name: str) -> StopUnitResponse:
        self.stop_called = True
        return self._inner.call_stop_unit(unit_name)

    def poll_and_read_cgroup_events(
        self,
        handle: CgroupFdHandle,
        *,
        timeout_seconds: float,
    ) -> CgroupEventRead:
        res = self._inner.poll_and_read_cgroup_events(handle, timeout_seconds=timeout_seconds)
        self.post_cgroup_read = res
        return res

    def collect_dbus_events(
        self,
        unit_name: str,
        *,
        timeout_seconds: float,
    ) -> Tuple[DbusEvent, ...]:
        events = self._inner.collect_dbus_events(unit_name, timeout_seconds=timeout_seconds)
        self.dbus_events = tuple(events)
        return self.dbus_events

    def observe_post_stop_channels(
        self,
        handle: CgroupFdHandle,
        unit_name: str,
        *,
        timeout_seconds: float,
    ) -> Tuple[CgroupEventRead, Tuple[DbusEvent, ...]]:
        self.observed_timeout_seconds = timeout_seconds
        post_cg, dbus_events = self._inner.observe_post_stop_channels(
            handle, unit_name, timeout_seconds=timeout_seconds
        )
        self.post_cgroup_read = post_cg
        self.dbus_events = tuple(dbus_events)
        return post_cg, self.dbus_events

    def close_observers(self, handle: Optional[CgroupFdHandle]) -> None:
        self.close_called = True
        try:
            self._inner.close_observers(handle)
        except Exception as exc:
            self.close_exception = f"close_observers:{type(exc).__name__}:{exc}"


# =============================================================================
# Limit Kayması ve Kanıt Biçimlendirme Yardımcıları
# =============================================================================

def verify_unit_limits_against_profile(
    snapshot: Stage1AUnitLimitSnapshot,
    profile: Stage1AResourceProfile,
) -> Tuple[str, ...]:
    """Gözlenen birim limitlerini onaylı profille karşılaştırır; kayma listesini döndürür."""
    drifts: List[str] = []
    if snapshot.error is not None:
        drifts.append(f"limit_probe_error:{snapshot.error}")
    if snapshot.service_type != profile.service_type:
        drifts.append(
            f"Type_drift:expected={profile.service_type},observed={snapshot.service_type}"
        )
    if (
        isinstance(snapshot.memory_max_bytes, bool)
        or snapshot.memory_max_bytes != profile.memory_max_bytes
    ):
        drifts.append(
            f"MemoryMax_drift:expected={profile.memory_max_bytes},observed={snapshot.memory_max_bytes}"
        )
    if (
        isinstance(snapshot.memory_swap_max_bytes, bool)
        or snapshot.memory_swap_max_bytes != profile.memory_swap_max_bytes
    ):
        drifts.append(
            f"MemorySwapMax_drift:expected={profile.memory_swap_max_bytes},"
            f"observed={snapshot.memory_swap_max_bytes}"
        )
    if isinstance(snapshot.tasks_max, bool) or snapshot.tasks_max != profile.tasks_max:
        drifts.append(
            f"TasksMax_drift:expected={profile.tasks_max},observed={snapshot.tasks_max}"
        )
    if (
        isinstance(snapshot.limit_as_bytes, bool)
        or snapshot.limit_as_bytes != profile.limit_as_bytes
    ):
        if snapshot.limit_as_bytes == BLOCKED_CANDIDATE_1152_MIB * 1024 * 1024:
            drifts.append("LimitAS_drift:1152_BLOCKED_OBSERVED")
        else:
            drifts.append(
                f"LimitAS_drift:expected={profile.limit_as_bytes},observed={snapshot.limit_as_bytes}"
            )
    if (
        isinstance(snapshot.runtime_max_sec, bool)
        or snapshot.runtime_max_sec != profile.runtime_max_sec
    ):
        drifts.append(
            f"RuntimeMaxSec_drift:expected={profile.runtime_max_sec},"
            f"observed={snapshot.runtime_max_sec}"
        )
    if (
        isinstance(snapshot.timeout_stop_sec, bool)
        or snapshot.timeout_stop_sec != profile.timeout_stop_sec
    ):
        drifts.append(
            f"TimeoutStopSec_drift:expected={profile.timeout_stop_sec},"
            f"observed={snapshot.timeout_stop_sec}"
        )
    if snapshot.kill_mode != profile.kill_mode:
        drifts.append(
            f"KillMode_drift:expected={profile.kill_mode},observed={snapshot.kill_mode}"
        )
    return tuple(drifts)


def _format_cgroup_event_read(read: Optional[CgroupEventRead]) -> str:
    if read is None:
        return "EVIDENCE_CLASS=MOCK_ONLY\nSTATUS=NOT_READ\n"
    lines = [
        f"EVIDENCE_CLASS={EVIDENCE_CLASS_MOCK_ONLY}",
        f"FD_ID={read.fd_id}",
        f"ST_DEV={read.st_dev}",
        f"ST_INO={read.st_ino}",
        f"OBSERVED_MONO={read.observed_mono}",
        f"ERRNO_NAME={read.errno_name if read.errno_name is not None else 'NONE'}",
        f"POLL_REVENTS={','.join(read.poll_revents) if read.poll_revents else 'NONE'}",
        "--- RAW ---",
        read.raw_text if read.raw_text is not None else "",
    ]
    return "\n".join(lines) + "\n"


def _format_dbus_events_jsonl(events: Sequence[DbusEvent]) -> str:
    if not events:
        return ""
    lines: List[str] = []
    for ev in events:
        record = asdict(ev)
        record["evidence_class"] = EVIDENCE_CLASS_MOCK_ONLY
        lines.append(json.dumps(record, sort_keys=True))
    return "\n".join(lines) + "\n"


def _format_ownership_lock_env(
    *,
    operation_id: str,
    lock: UnitOwnershipLock,
    limits: Stage1AUnitLimitSnapshot,
    drifts: Tuple[str, ...],
) -> str:
    lines = [
        f"EVIDENCE_CLASS={EVIDENCE_CLASS_MOCK_ONLY}",
        f"OPERATION_ID={operation_id}",
        f"UNIT_NAME={lock.unit_name}",
        f"INVOCATION_ID={lock.invocation_id}",
        f"CONTROL_GROUP={lock.control_group}",
        f"UID={lock.uid}",
        f"LEADER_PID={lock.leader_pid}",
        f"LEADER_PGID={lock.leader_pgid}",
        f"LEADER_SID={lock.leader_session_id}",
        f"LEADER_STARTTIME_TICKS={lock.leader_start_time_ticks}",
        f"SERVICE_TYPE={limits.service_type}",
        f"MEMORY_MAX_BYTES={limits.memory_max_bytes}",
        f"MEMORY_SWAP_MAX_BYTES={limits.memory_swap_max_bytes}",
        f"TASKS_MAX={limits.tasks_max}",
        f"LIMIT_AS_BYTES={limits.limit_as_bytes}",
        f"RUNTIME_MAX_SEC={limits.runtime_max_sec}",
        f"TIMEOUT_STOP_SEC={limits.timeout_stop_sec}",
        f"KILL_MODE={limits.kill_mode}",
        f"LIMIT_DRIFT_COUNT={len(drifts)}",
    ]
    return "\n".join(lines) + "\n"


# =============================================================================
# Aşama 1A Tek Seferlik Güvenli Yürütücü (Stage1ASafeHarness)
# =============================================================================

class Stage1ASafeHarness:
    """Varsayılan kapalı, tek seferlik ve fail-closed Aşama 1A güvenli yürütücüsü.

    Operasyon sırası (Issue #232):
    1. Ayrı insan onay kapıları ve tek seferlik (`max_retries=0`) kilidi denetimi
    2. Salt-okunur preflight (`ZERO_TOUCH / ABORT` güvencesi)
    3. Tekil transient birim oluşturma (yalnız enjekte mock / ileride ayrı canlı onay)
    4. Sahiplik (`InvocationID`, `ControlGroup`, `/proc/<pid>/stat`) ve limit kilitleme
    5. `DualChannelCleanupObserver` + `LinuxHostDualChannelAdapter` +
       `OptInSystemdUserDbusTransport` ile tek birleşik 6.0 sn kontrollü stop gözlemi
    6. Kanıt dosyalarının izole dizine yazımı ve kaynak kapatma denetimi (fail-closed)
    """

    def __init__(
        self,
        config: Optional[Stage1AHarnessConfig] = None,
        *,
        host_ops: Optional[Stage1AHostOps] = None,
        syscall_ops: Optional[LinuxHostSyscallOps] = None,
        dbus_wire_client: Optional[DbusSessionWireClient] = None,
        evidence_writer: Optional[Stage1AEvidenceWriter] = None,
        monotonic_fn: Optional[Callable[[], float]] = None,
    ) -> None:
        self.config = config if config is not None else Stage1AHarnessConfig()
        self._uses_real_host_ops = host_ops is None
        self._host_ops: Stage1AHostOps = (
            host_ops if host_ops is not None else InertStage1AHostOps()
        )
        self._uses_real_os_ops = syscall_ops is None
        self._syscall_ops = syscall_ops
        self._uses_real_dbus_io = dbus_wire_client is None
        self._dbus_wire_client = dbus_wire_client
        self._evidence_writer = evidence_writer
        self._monotonic_fn = monotonic_fn
        self._exec_lock = threading.Lock()
        self._executed = False

    def _require_gates_open(self) -> Tuple[Stage1AHumanApproval, Stage1AEvidenceWriter]:
        if not self.config.enabled:
            raise Stage1AHarnessBlockedError(
                f"{REASON_FEATURE_DISABLED}: Stage1ASafeHarness varsayılan olarak "
                "kapalıdır (enabled=False / NO_REAL_RUN)."
            )
        approval = self.config.approval
        if approval is None:
            raise Stage1AHarnessBlockedError(
                "MISSING_HUMAN_APPROVAL: Aşama 1A yürütücüsü için açık Stage1AHumanApproval zorunludur."
            )
        if not approval.operator_approved:
            raise Stage1AHarnessBlockedError(
                "OPERATOR_APPROVAL_REQUIRED: operator_approved=True olmadan yürütme engellendi."
            )
        if not approval.dbus_transport_approved:
            raise Stage1AHarnessBlockedError(
                "DBUS_TRANSPORT_APPROVAL_REQUIRED: ayrı dbus_transport_approved=True zorunludur."
            )
        if not approval.unit_creation_approved:
            raise Stage1AHarnessBlockedError(
                "UNIT_CREATION_APPROVAL_REQUIRED: ayrı unit_creation_approved=True zorunludur."
            )
        if (approval.allow_real_unit_creation or approval.allow_real_os_calls
                or approval.allow_real_dbus_io or
                not all(getattr(component, "mock_only", False) is True for component in
                        (self._host_ops, self._syscall_ops, self._dbus_wire_client))):
            raise Stage1AHarnessBlockedError("NO_REAL_RUN: yalnız açıkça işaretli mock backend kabul edilir.")
        if self._uses_real_host_ops and not approval.allow_real_unit_creation:
            raise Stage1AHarnessBlockedError(
                "NO_REAL_RUN: gerçek birim oluşturma için ayrı allow_real_unit_creation=True "
                "gereklidir (ve bu modülde canlı systemd-run uygulanmaz)."
            )
        if self._uses_real_os_ops and not approval.allow_real_os_calls:
            raise Stage1AHarnessBlockedError(
                "NO_REAL_RUN: gerçek Linux OS çağrıları için allow_real_os_calls=True gereklidir."
            )
        if self._uses_real_dbus_io and not approval.allow_real_dbus_io:
            raise Stage1AHarnessBlockedError(
                "NO_REAL_DBUS_IO: gerçek D-Bus bağlantısı için allow_real_dbus_io=True gereklidir."
            )
        if self._evidence_writer is not None:
            writer = self._evidence_writer
        elif self.config.evidence_dir is not None:
            writer = Stage1AEvidenceWriter(Path(self.config.evidence_dir))
        else:
            raise Stage1AHarnessConfigError(
                "evidence_dir veya evidence_writer belirtilmelidir."
            )
        return approval, writer

    def _safe_write(
        self,
        writer: Stage1AEvidenceWriter,
        filename: str,
        content: str,
        write_errors: List[str],
    ) -> bool:
        try:
            writer.write_text(filename, content)
            return True
        except Exception as exc:
            write_errors.append(f"{filename}:{type(exc).__name__}:{exc}")
            return False

    def _finalize_report(
        self,
        *,
        writer: Stage1AEvidenceWriter,
        outcome: str,
        stop_required: bool,
        reason: str,
        slot_release_status: str,
        operation_id: str,
        unit_name: str,
        invocation_id: Optional[str],
        zero_touch_preserved: bool,
        preflight_passed: bool,
        unit_created: bool,
        limits_verified: bool,
        stop_called: bool,
        observation_window_seconds: float,
        planned_argv: Tuple[str, ...],
        observer_report: Optional[DualChannelObservationReport],
        limit_drift_details: Tuple[str, ...],
        close_errors: List[str],
        write_errors: List[str],
    ) -> Stage1AHarnessReport:
        # Kapatma veya kanıt yazma hatası varsa rapor ASLA PASS olamaz (fail-closed)
        final_outcome = outcome
        final_stop_required = stop_required
        final_reason = reason
        final_slot_status = slot_release_status

        if close_errors and final_outcome == OUTCOME_STAGE1A_MOCK_PASS:
            final_outcome = OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
            final_stop_required = True
            final_reason = REASON_RESOURCE_CLOSE_FAILED
            final_slot_status = SLOT_RELEASE_NO_RELEASE

        if write_errors and final_outcome == OUTCOME_STAGE1A_MOCK_PASS:
            final_outcome = OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED
            final_stop_required = True
            final_reason = REASON_EVIDENCE_WRITE_FAILED
            final_slot_status = SLOT_RELEASE_NO_RELEASE

        draft = Stage1AHarnessReport(
            outcome=final_outcome,
            stop_required=final_stop_required,
            reason=final_reason,
            slot_release_status=final_slot_status,
            operation_id=operation_id,
            unit_name=unit_name,
            invocation_id=invocation_id,
            zero_touch_preserved=zero_touch_preserved,
            preflight_passed=preflight_passed,
            unit_created=unit_created,
            limits_verified=limits_verified,
            stop_called=stop_called,
            observation_window_seconds=observation_window_seconds,
            observer_report=observer_report,
            planned_systemd_run_argv=planned_argv,
            evidence_files=writer.written_files,
            limit_drift_details=limit_drift_details,
            close_errors=tuple(close_errors),
            write_errors=tuple(write_errors),
        )

        # observer_report.json yazımı; bu yazım başarısız olursa fail-closed rapora düş
        report_json = json.dumps(draft.to_json_dict(), indent=2, sort_keys=True) + "\n"
        wrote_report = self._safe_write(
            writer, EVIDENCE_OBSERVER_REPORT, report_json, write_errors
        )
        try:
            writer.close()
        except Exception as exc:
            close_errors.append(f"evidence_writer_close:{type(exc).__name__}:{exc}")
            # Kapatma başarısızlığında diskte başarılı görünen rapor bırakma.
            if wrote_report:
                try:
                    writer.ensure_dir()
                    assert writer._dir_fd is not None
                    os.unlink(EVIDENCE_OBSERVER_REPORT, dir_fd=writer._dir_fd)
                    writer._written_files.remove(EVIDENCE_OBSERVER_REPORT)
                except Exception as cleanup_exc:
                    close_errors.append(f"evidence_report_cleanup:{type(cleanup_exc).__name__}:{cleanup_exc}")
                finally:
                    try:
                        writer.close()
                    except Exception as cleanup_exc:
                        close_errors.append(f"evidence_writer_reclose:{type(cleanup_exc).__name__}:{cleanup_exc}")
            return replace(draft, outcome=OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED,
                           stop_required=True, reason=REASON_RESOURCE_CLOSE_FAILED,
                           slot_release_status=SLOT_RELEASE_NO_RELEASE,
                           evidence_files=writer.written_files,
                           close_errors=tuple(close_errors), write_errors=tuple(write_errors))
        if not wrote_report:
            return Stage1AHarnessReport(
                outcome=OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED,
                stop_required=True,
                reason=REASON_EVIDENCE_WRITE_FAILED,
                slot_release_status=SLOT_RELEASE_NO_RELEASE,
                operation_id=operation_id,
                unit_name=unit_name,
                invocation_id=invocation_id,
                zero_touch_preserved=zero_touch_preserved,
                preflight_passed=preflight_passed,
                unit_created=unit_created,
                limits_verified=limits_verified,
                stop_called=stop_called,
                observation_window_seconds=observation_window_seconds,
                observer_report=observer_report,
                planned_systemd_run_argv=planned_argv,
                evidence_files=writer.written_files,
                limit_drift_details=limit_drift_details,
                close_errors=tuple(close_errors),
                write_errors=tuple(write_errors),
            )

        return Stage1AHarnessReport(
            outcome=final_outcome,
            stop_required=final_stop_required,
            reason=final_reason,
            slot_release_status=final_slot_status,
            operation_id=operation_id,
            unit_name=unit_name,
            invocation_id=invocation_id,
            zero_touch_preserved=zero_touch_preserved,
            preflight_passed=preflight_passed,
            unit_created=unit_created,
            limits_verified=limits_verified,
            stop_called=stop_called,
            observation_window_seconds=observation_window_seconds,
            observer_report=observer_report,
            planned_systemd_run_argv=planned_argv,
            evidence_files=writer.written_files,
            limit_drift_details=limit_drift_details,
            close_errors=tuple(close_errors),
            write_errors=tuple(write_errors),
        )

    def run_once(self) -> Stage1AHarnessReport:
        """Tek seferlik Aşama 1A güvenli yürütme protokolünü çalıştırır (retry yok)."""
        with self._exec_lock:
            if self._executed:
                raise Stage1AHarnessBlockedError(
                    f"{REASON_SINGLE_SHOT_ALREADY_EXECUTED}: max_retries=0; "
                    "Aşama 1A yürütücüsü iki kez çalıştırılamaz."
                )
            approval, writer = self._require_gates_open()
            self._executed = True
            try:
                writer.claim(approval.operation_id, approval.target_unit_name)
            except BaseException:
                writer.close()
                raise

        planned_argv = self.config.profile.build_systemd_run_argv(approval.target_unit_name)
        expected_window = self.config.profile.total_observation_window_seconds
        write_errors: List[str] = []
        close_errors: List[str] = []

        zero_touch_preserved = True
        preflight_passed = False
        unit_created = False
        limits_verified = False
        stop_called = False
        invocation_id: Optional[str] = None
        observer_report: Optional[DualChannelObservationReport] = None
        limit_drifts: Tuple[str, ...] = ()

        adapter: Optional[LinuxHostDualChannelAdapter] = None
        dbus_transport: Optional[OptInSystemdUserDbusTransport] = None
        proxy: Optional[_RecordingDualChannelBackendProxy] = None
        host_closed = False

        def _close_all() -> None:
            nonlocal host_closed
            if proxy is not None and not proxy.close_called:
                proxy.close_observers(None)
            if proxy is not None and proxy.close_exception is not None:
                if proxy.close_exception not in close_errors:
                    close_errors.append(proxy.close_exception)
            if adapter is not None:
                for err in adapter.close_errors:
                    entry = f"adapter:{err}"
                    if entry not in close_errors:
                        close_errors.append(entry)
            if dbus_transport is not None:
                for err in dbus_transport.close_errors:
                    entry = f"dbus_transport:{err}"
                    if entry not in close_errors:
                        close_errors.append(entry)
            if not host_closed:
                host_closed = True
                try:
                    self._host_ops.close()
                except Exception as exc:
                    close_errors.append(f"host_ops_close:{type(exc).__name__}:{exc}")

        try:
            # 1. Salt-okunur preflight (ZERO_TOUCH güvencesi)
            preflight = self._host_ops.run_readonly_preflight(
                approval.target_unit_name, approval.expected_uid
            )
            self._safe_write(
                writer,
                EVIDENCE_PREFLIGHT_SYSTEMD,
                (
                    f"EVIDENCE_CLASS={EVIDENCE_CLASS_MOCK_ONLY}\n"
                    f"SYSTEMD_USER_STATE={preflight.systemd_user_state}\n"
                    f"USER_BUS_SOCKET_PRESENT={preflight.user_bus_socket_present}\n"
                ),
                write_errors,
            )
            self._safe_write(
                writer,
                EVIDENCE_PREFLIGHT_CGROUP,
                (
                    f"EVIDENCE_CLASS={EVIDENCE_CLASS_MOCK_ONLY}\n"
                    f"CGROUP_FS_TYPE={preflight.cgroup_fs_type}\n"
                    f"DELEGATED_CONTROLLERS={' '.join(preflight.delegated_controllers)}\n"
                ),
                write_errors,
            )
            self._safe_write(
                writer,
                EVIDENCE_PREFLIGHT_COLLISION,
                (
                    f"EVIDENCE_CLASS={EVIDENCE_CLASS_MOCK_ONLY}\n"
                    f"TARGET_UNIT={approval.target_unit_name}\n"
                    f"TARGET_LOAD_STATE={preflight.target_unit_load_state}\n"
                    f"CONFLICTING_UNITS={','.join(preflight.conflicting_units) or 'NONE'}\n"
                ),
                write_errors,
            )

            preflight_fail_reason: Optional[str] = None
            if preflight.preflight_error is not None:
                preflight_fail_reason = REASON_PREFLIGHT_FAILED
            elif preflight.systemd_user_state != "running":
                preflight_fail_reason = REASON_PREFLIGHT_SYSTEMD_NOT_RUNNING
            elif preflight.cgroup_fs_type != "cgroup2fs":
                preflight_fail_reason = REASON_PREFLIGHT_NOT_CGROUP2
            elif not all(c in preflight.delegated_controllers for c in _REQUIRED_CONTROLLERS):
                preflight_fail_reason = REASON_PREFLIGHT_CONTROLLERS_MISSING
            elif (
                preflight.target_unit_load_state != "not-found"
                or len(preflight.conflicting_units) > 0
            ):
                preflight_fail_reason = REASON_PREFLIGHT_UNIT_CONFLICT
            elif preflight.user_bus_socket_present is not True:
                preflight_fail_reason = REASON_PREFLIGHT_USER_BUS_UNAVAILABLE

            self._safe_write(
                writer,
                EVIDENCE_PREFLIGHT_SUMMARY,
                (
                    f"EVIDENCE_CLASS={EVIDENCE_CLASS_MOCK_ONLY}\n"
                    f"OPERATION_ID={approval.operation_id}\n"
                    f"PREFLIGHT_RESULT={'PASS' if preflight_fail_reason is None else preflight_fail_reason}\n"
                    f"PREFLIGHT_ERROR={preflight.preflight_error or 'NONE'}\n"
                ),
                write_errors,
            )

            if write_errors:
                _close_all()
                return self._finalize_report(
                    writer=writer,
                    outcome=OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED,
                    stop_required=True,
                    reason=REASON_EVIDENCE_WRITE_FAILED,
                    slot_release_status=SLOT_RELEASE_NO_RELEASE,
                    operation_id=approval.operation_id,
                    unit_name=approval.target_unit_name,
                    invocation_id=None,
                    zero_touch_preserved=True,
                    preflight_passed=False,
                    unit_created=False,
                    limits_verified=False,
                    stop_called=False,
                    observation_window_seconds=expected_window,
                    planned_argv=planned_argv,
                    observer_report=None,
                    limit_drift_details=(),
                    close_errors=close_errors,
                    write_errors=write_errors,
                )

            if preflight_fail_reason is not None:
                _close_all()
                return self._finalize_report(
                    writer=writer,
                    outcome=OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED,
                    stop_required=True,
                    reason=preflight_fail_reason,
                    slot_release_status=SLOT_RELEASE_NO_RELEASE,
                    operation_id=approval.operation_id,
                    unit_name=approval.target_unit_name,
                    invocation_id=None,
                    zero_touch_preserved=True,
                    preflight_passed=False,
                    unit_created=False,
                    limits_verified=False,
                    stop_called=False,
                    observation_window_seconds=expected_window,
                    planned_argv=planned_argv,
                    observer_report=None,
                    limit_drift_details=(),
                    close_errors=close_errors,
                    write_errors=write_errors,
                )

            preflight_passed = True

            # 2. Tekil transient birim oluşturma (yalnız mock / gelecekte ayrı canlı onay)
            launch = self._host_ops.create_transient_unit(planned_argv, approval.target_unit_name)
            zero_touch_preserved = False

            if not launch.ok or launch.error is not None:
                _close_all()
                return self._finalize_report(
                    writer=writer,
                    outcome=OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED,
                    stop_required=True,
                    reason=REASON_UNIT_CREATION_FAILED,
                    slot_release_status=SLOT_RELEASE_NO_RELEASE,
                    operation_id=approval.operation_id,
                    unit_name=approval.target_unit_name,
                    invocation_id=launch.invocation_id,
                    zero_touch_preserved=False,
                    preflight_passed=True,
                    unit_created=False,
                    limits_verified=False,
                    stop_called=False,
                    observation_window_seconds=expected_window,
                    planned_argv=planned_argv,
                    observer_report=None,
                    limit_drift_details=(),
                    close_errors=close_errors,
                    write_errors=write_errors,
                )

            unit_created = True
            if launch.unit_name != approval.target_unit_name:
                _close_all()
                return self._finalize_report(
                    writer=writer,
                    outcome=OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED,
                    stop_required=True,
                    reason=REASON_FOREIGN_UNIT_ABORT,
                    slot_release_status=SLOT_RELEASE_NO_RELEASE,
                    operation_id=approval.operation_id,
                    unit_name=approval.target_unit_name,
                    invocation_id=launch.invocation_id,
                    zero_touch_preserved=False,
                    preflight_passed=True,
                    unit_created=True,
                    limits_verified=False,
                    stop_called=False,
                    observation_window_seconds=expected_window,
                    planned_argv=planned_argv,
                    observer_report=None,
                    limit_drift_details=(),
                    close_errors=close_errors,
                    write_errors=write_errors,
                )

            if (
                not isinstance(launch.invocation_id, str)
                or not launch.invocation_id.strip()
                or not isinstance(launch.control_group, str)
                or not validate_strict_cgroup_control_group(
                    launch.control_group, approval.expected_uid
                )
                or not _is_positive_int(launch.main_pid)
            ):
                _close_all()
                return self._finalize_report(
                    writer=writer,
                    outcome=OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED,
                    stop_required=True,
                    reason=REASON_AMBIGUOUS_UNIT_IDENTITY,
                    slot_release_status=SLOT_RELEASE_NO_RELEASE,
                    operation_id=approval.operation_id,
                    unit_name=approval.target_unit_name,
                    invocation_id=launch.invocation_id,
                    zero_touch_preserved=False,
                    preflight_passed=True,
                    unit_created=True,
                    limits_verified=False,
                    stop_called=False,
                    observation_window_seconds=expected_window,
                    planned_argv=planned_argv,
                    observer_report=None,
                    limit_drift_details=(),
                    close_errors=close_errors,
                    write_errors=write_errors,
                )

            invocation_id = launch.invocation_id
            assert launch.main_pid is not None
            assert launch.control_group is not None

            if launch.active_state != "active" or launch.sub_state != "running":
                _close_all()
                return self._finalize_report(
                    writer=writer,
                    outcome=OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED,
                    stop_required=True,
                    reason=REASON_AMBIGUOUS_UNIT_STATE,
                    slot_release_status=SLOT_RELEASE_NO_RELEASE,
                    operation_id=approval.operation_id,
                    unit_name=approval.target_unit_name,
                    invocation_id=invocation_id,
                    zero_touch_preserved=False,
                    preflight_passed=True,
                    unit_created=True,
                    limits_verified=False,
                    stop_called=False,
                    observation_window_seconds=expected_window,
                    planned_argv=planned_argv,
                    observer_report=None,
                    limit_drift_details=(),
                    close_errors=close_errors,
                    write_errors=write_errors,
                )

            # 3. Sahiplik ve limit kanıtını kilitleme (StopUnit öncesi)
            raw_proc_pre, proc_pre_err = self._host_ops.read_proc_stat_raw(launch.main_pid)
            self._safe_write(
                writer,
                EVIDENCE_PROC_STAT_PRE,
                (
                    raw_proc_pre
                    if raw_proc_pre is not None
                    else f"EVIDENCE_CLASS={EVIDENCE_CLASS_MOCK_ONLY}\nSTATUS={proc_pre_err or 'UNAVAILABLE'}\n"
                ),
                write_errors,
            )
            if proc_pre_err is not None or raw_proc_pre is None:
                _close_all()
                return self._finalize_report(
                    writer=writer,
                    outcome=OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED,
                    stop_required=True,
                    reason=REASON_PRE_LOCK_PROC_STAT_FAILED,
                    slot_release_status=SLOT_RELEASE_NO_RELEASE,
                    operation_id=approval.operation_id,
                    unit_name=approval.target_unit_name,
                    invocation_id=invocation_id,
                    zero_touch_preserved=False,
                    preflight_passed=True,
                    unit_created=True,
                    limits_verified=False,
                    stop_called=False,
                    observation_window_seconds=expected_window,
                    planned_argv=planned_argv,
                    observer_report=None,
                    limit_drift_details=(),
                    close_errors=close_errors,
                    write_errors=write_errors,
                )

            pre_probe = parse_proc_stat(raw_proc_pre, expected_pid=launch.main_pid)
            if (
                pre_probe.probe_error is not None
                or pre_probe.exists is not True
                or pre_probe.observed_pgid is None
                or pre_probe.observed_session_id is None
                or pre_probe.observed_start_time_ticks is None
            ):
                _close_all()
                return self._finalize_report(
                    writer=writer,
                    outcome=OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED,
                    stop_required=True,
                    reason=REASON_PRE_LOCK_PROC_STAT_FAILED,
                    slot_release_status=SLOT_RELEASE_NO_RELEASE,
                    operation_id=approval.operation_id,
                    unit_name=approval.target_unit_name,
                    invocation_id=invocation_id,
                    zero_touch_preserved=False,
                    preflight_passed=True,
                    unit_created=True,
                    limits_verified=False,
                    stop_called=False,
                    observation_window_seconds=expected_window,
                    planned_argv=planned_argv,
                    observer_report=None,
                    limit_drift_details=(),
                    close_errors=close_errors,
                    write_errors=write_errors,
                )

            lock = UnitOwnershipLock(
                unit_name=launch.unit_name,
                invocation_id=invocation_id,
                control_group=launch.control_group,
                uid=approval.expected_uid,
                leader_pid=launch.main_pid,
                leader_pgid=pre_probe.observed_pgid,
                leader_session_id=pre_probe.observed_session_id,
                leader_start_time_ticks=pre_probe.observed_start_time_ticks,
            )

            limits = self._host_ops.read_unit_limits(
                lock.unit_name, lock.control_group, lock.leader_pid
            )
            limit_drifts = verify_unit_limits_against_profile(limits, self.config.profile)
            self._safe_write(
                writer,
                EVIDENCE_OWNERSHIP_LOCK,
                _format_ownership_lock_env(
                    operation_id=approval.operation_id,
                    lock=lock,
                    limits=limits,
                    drifts=limit_drifts,
                ),
                write_errors,
            )

            if write_errors:
                _close_all()
                return self._finalize_report(
                    writer=writer,
                    outcome=OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED,
                    stop_required=True,
                    reason=REASON_EVIDENCE_WRITE_FAILED,
                    slot_release_status=SLOT_RELEASE_NO_RELEASE,
                    operation_id=approval.operation_id,
                    unit_name=lock.unit_name,
                    invocation_id=invocation_id,
                    zero_touch_preserved=False,
                    preflight_passed=True,
                    unit_created=True,
                    limits_verified=False,
                    stop_called=False,
                    observation_window_seconds=expected_window,
                    planned_argv=planned_argv,
                    observer_report=None,
                    limit_drift_details=limit_drifts,
                    close_errors=close_errors,
                    write_errors=write_errors,
                )

            if limit_drifts:
                _close_all()
                return self._finalize_report(
                    writer=writer,
                    outcome=OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED,
                    stop_required=True,
                    reason=REASON_LIMIT_DRIFT_ABORT,
                    slot_release_status=SLOT_RELEASE_NO_RELEASE,
                    operation_id=approval.operation_id,
                    unit_name=lock.unit_name,
                    invocation_id=invocation_id,
                    zero_touch_preserved=False,
                    preflight_passed=True,
                    unit_created=True,
                    limits_verified=False,
                    stop_called=False,
                    observation_window_seconds=expected_window,
                    planned_argv=planned_argv,
                    observer_report=None,
                    limit_drift_details=limit_drifts,
                    close_errors=close_errors,
                    write_errors=write_errors,
                )

            limits_verified = True

            # 4. DualChannelCleanupObserver + LinuxHostDualChannelAdapter + OptInSystemdUserDbusTransport
            auth = SingleOperationAuthorization.from_ownership_lock(
                lock,
                operation_id=approval.operation_id,
                operator_approved=approval.operator_approved,
            )
            dbus_approval = DbusTransportApproval.from_authorization(
                auth,
                approval_id=approval.approval_id,
                dbus_transport_approved=approval.dbus_transport_approved,
            )
            dbus_cfg = SystemdUserDbusTransportConfig(
                enabled=True,
                allow_real_dbus_io=approval.allow_real_dbus_io,
                authorization=auth,
                dbus_approval=dbus_approval,
                rlimit_as_mib=self.config.rlimit_as_mib,
                canonical_problem_sha256=self.config.canonical_problem_sha256,
            )
            dbus_transport = OptInSystemdUserDbusTransport(
                config=dbus_cfg,
                wire_client=self._dbus_wire_client,
                monotonic_fn=self._monotonic_fn,
            )
            adapter_cfg = LinuxHostAdapterConfig(
                enabled=True,
                allow_real_os_calls=approval.allow_real_os_calls,
                authorization=auth,
                cgroup_root=self.config.cgroup_root,
                proc_root=self.config.proc_root,
                rlimit_as_mib=self.config.rlimit_as_mib,
                canonical_problem_sha256=self.config.canonical_problem_sha256,
            )
            adapter = LinuxHostDualChannelAdapter(
                config=adapter_cfg,
                syscall_ops=self._syscall_ops,
                dbus_transport=dbus_transport,
            )
            proxy = _RecordingDualChannelBackendProxy(adapter)
            observer_cfg = DualChannelObserverConfig(
                enabled=True,
                stop_timeout_seconds=float(self.config.profile.timeout_stop_sec),
                confirm_grace_seconds=float(self.config.profile.confirm_grace_sec),
                rlimit_as_mib=self.config.rlimit_as_mib,
                canonical_problem_sha256=self.config.canonical_problem_sha256,
            )
            observer = DualChannelCleanupObserver(config=observer_cfg, backend=proxy)

            observer_report = observer.observe_controlled_stop(lock)
            stop_called = observer_report.stop_called or proxy.stop_called

            # 5. Post-stop salt-okunur kanıtlar (proc_stat_post, cgroup_events, dbus_events, journal)
            raw_proc_post, proc_post_err = self._host_ops.read_proc_stat_raw(lock.leader_pid)
            self._safe_write(
                writer,
                EVIDENCE_PROC_STAT_POST,
                (
                    raw_proc_post
                    if raw_proc_post is not None
                    else f"EVIDENCE_CLASS={EVIDENCE_CLASS_MOCK_ONLY}\nSTATUS={proc_post_err or 'ABSENT'}\n"
                ),
                write_errors,
            )
            self._safe_write(
                writer,
                EVIDENCE_CGROUP_INITIAL,
                _format_cgroup_event_read(proxy.initial_cgroup_read),
                write_errors,
            )
            self._safe_write(
                writer,
                EVIDENCE_CGROUP_POST,
                _format_cgroup_event_read(proxy.post_cgroup_read),
                write_errors,
            )
            self._safe_write(
                writer,
                EVIDENCE_DBUS_EVENTS,
                _format_dbus_events_jsonl(proxy.dbus_events),
                write_errors,
            )
            journal_text = self._host_ops.read_unit_journal_readonly(lock.unit_name)
            self._safe_write(
                writer,
                EVIDENCE_SYSTEMD_JOURNAL,
                journal_text if isinstance(journal_text, str) else "",
                write_errors,
            )

            _close_all()

            # 6. Tek birleşik 6.0 sn pencere + tüm 3 kanal + kapatma/yazma denetimi
            observed_window = (
                proxy.observed_timeout_seconds
                if proxy.observed_timeout_seconds is not None
                else expected_window
            )
            if (
                proxy.observed_timeout_seconds is not None
                and abs(proxy.observed_timeout_seconds - STAGE1A_IMMUTABLE_TOTAL_OBSERVATION_WINDOW_SEC)
                > 1e-9
            ):
                return self._finalize_report(
                    writer=writer,
                    outcome=OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED,
                    stop_required=True,
                    reason=REASON_OBSERVATION_WINDOW_MISMATCH,
                    slot_release_status=SLOT_RELEASE_NO_RELEASE,
                    operation_id=approval.operation_id,
                    unit_name=lock.unit_name,
                    invocation_id=invocation_id,
                    zero_touch_preserved=False,
                    preflight_passed=True,
                    unit_created=True,
                    limits_verified=True,
                    stop_called=stop_called,
                    observation_window_seconds=observed_window,
                    planned_argv=planned_argv,
                    observer_report=observer_report,
                    limit_drift_details=(),
                    close_errors=close_errors,
                    write_errors=write_errors,
                )

            all_channels_pass = (
                observer_report.outcome == OUTCOME_CLEANUP_VERIFIED_MOCK
                and observer_report.stop_required is False
                and observer_report.pre_stop_populated_one is True
                and observer_report.populated_zero_observed is True
                and observer_report.job_removed_done_observed is True
                and observer_report.terminal_state_verified is True
                and observer_report.invocation_id_verified is True
                and observer_report.leader_absent_verified is True
            )

            if all_channels_pass and not close_errors and not write_errors:
                return self._finalize_report(
                    writer=writer,
                    outcome=OUTCOME_STAGE1A_MOCK_PASS,
                    stop_required=False,
                    reason=REASON_NONE,
                    slot_release_status=SLOT_RELEASE_MOCK_ONLY_NO_PRODUCTION_SLOT,
                    operation_id=approval.operation_id,
                    unit_name=lock.unit_name,
                    invocation_id=invocation_id,
                    zero_touch_preserved=False,
                    preflight_passed=True,
                    unit_created=True,
                    limits_verified=True,
                    stop_called=stop_called,
                    observation_window_seconds=observed_window,
                    planned_argv=planned_argv,
                    observer_report=observer_report,
                    limit_drift_details=(),
                    close_errors=close_errors,
                    write_errors=write_errors,
                )

            fail_reason = (
                observer_report.reason
                if not all_channels_pass
                else (
                    REASON_RESOURCE_CLOSE_FAILED
                    if close_errors
                    else REASON_EVIDENCE_WRITE_FAILED
                )
            )
            return self._finalize_report(
                writer=writer,
                outcome=OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED,
                stop_required=True,
                reason=fail_reason,
                slot_release_status=SLOT_RELEASE_NO_RELEASE,
                operation_id=approval.operation_id,
                unit_name=lock.unit_name,
                invocation_id=invocation_id,
                zero_touch_preserved=False,
                preflight_passed=True,
                unit_created=True,
                limits_verified=True,
                stop_called=stop_called,
                observation_window_seconds=observed_window,
                planned_argv=planned_argv,
                observer_report=observer_report,
                limit_drift_details=(),
                close_errors=close_errors,
                write_errors=write_errors,
            )
        except Stage1AHarnessBlockedError:
            _close_all()
            raise
        except Exception as exc:
            close_errors.append(f"unhandled:{type(exc).__name__}:{exc}")
            _close_all()
            return self._finalize_report(
                writer=writer,
                outcome=OUTCOME_STAGE1A_STOPPED_FAIL_CLOSED,
                stop_required=True,
                reason=REASON_OBSERVER_INTERNAL_ERROR,
                slot_release_status=SLOT_RELEASE_NO_RELEASE,
                operation_id=approval.operation_id,
                unit_name=approval.target_unit_name,
                invocation_id=invocation_id,
                zero_touch_preserved=zero_touch_preserved,
                preflight_passed=preflight_passed,
                unit_created=unit_created,
                limits_verified=limits_verified,
                stop_called=stop_called,
                observation_window_seconds=expected_window,
                planned_argv=planned_argv,
                observer_report=observer_report,
                limit_drift_details=limit_drifts,
                close_errors=close_errors,
                write_errors=write_errors,
            )
        finally:
            _close_all()
            try:
                writer.close()
            except Exception as exc:
                close_errors.append(f"evidence_writer_finally_close:{type(exc).__name__}:{exc}")


def build_stage1a_harness_boundary_summary() -> Dict[str, Any]:
    """Aşama 1A güvenli yürütücüsünün kanıt sınırlarını ve kilitli kapılarını dürüstçe özetler."""
    return {
        "harness_status": HARNESS_STATUS,
        "evidence_class": EVIDENCE_CLASS_MOCK_ONLY,
        "evidence_provenance": EVIDENCE_PROVENANCE_MOCK,
        "status_banner": STAGE1A_STATUS_BANNER,
        "feature_enabled_by_default": FEATURE_ENABLED_DEFAULT,
        "allow_real_os_calls_by_default": ALLOW_REAL_OS_CALLS_DEFAULT,
        "allow_real_dbus_io_by_default": ALLOW_REAL_DBUS_IO_DEFAULT,
        "allow_real_unit_creation_by_default": ALLOW_REAL_UNIT_CREATION_DEFAULT,
        "immutable_profile": {
            "service_type": STAGE1A_IMMUTABLE_SERVICE_TYPE,
            "memory_max": STAGE1A_IMMUTABLE_MEMORY_MAX_SPEC,
            "memory_swap_max": STAGE1A_IMMUTABLE_MEMORY_SWAP_MAX_SPEC,
            "tasks_max": STAGE1A_IMMUTABLE_TASKS_MAX,
            "limit_as": STAGE1A_IMMUTABLE_LIMIT_AS_SPEC,
            "runtime_max_sec": STAGE1A_IMMUTABLE_RUNTIME_MAX_SPEC,
            "timeout_stop_sec": STAGE1A_IMMUTABLE_TIMEOUT_STOP_SPEC,
            "confirm_grace_sec": STAGE1A_IMMUTABLE_CONFIRM_GRACE_SEC,
            "total_observation_window_sec": STAGE1A_IMMUTABLE_TOTAL_OBSERVATION_WINDOW_SEC,
            "kill_mode": STAGE1A_IMMUTABLE_KILL_MODE,
            "command": list(STAGE1A_IMMUTABLE_COMMAND),
            "unit_count": STAGE1A_IMMUTABLE_UNIT_COUNT,
            "max_retries": STAGE1A_IMMUTABLE_MAX_RETRIES,
        },
        "configured_rlimit_as_mib": DEFAULT_RLIMIT_AS_MIB,
        "blocked_candidate_mib": BLOCKED_CANDIDATE_1152_MIB,
        "canonical_problem_sha256": CANONICAL_PROBLEM_SHA256,
        "real_os_dual_channel_status": REAL_OS_DUAL_CHANNEL_STATUS,
        "stage1a_real_host_status": STAGE1A_REAL_HOST_STATUS,
        "real_hard_kill_cleanup_status": REAL_HARD_KILL_CLEANUP_STATUS,
        "enforcement_status": ENFORCEMENT_STATUS,
        "gates_kept_closed": (
            "STAGE1A_NOT_PASSED",
            "REAL_OS_UNVERIFIED",
            "HARD_KILL_CLEANUP_UNVERIFIED",
            "NO_REAL_RUN",
            "NO_STAGE_1B",
            "NO_SOLVER",
            "512_MIB_UNCHANGED",
            "1152_BLOCKED",
            "108_RUN_NO_GO",
            "NEW_HUMAN_APPROVAL_REQUIRED",
        ),
    }
