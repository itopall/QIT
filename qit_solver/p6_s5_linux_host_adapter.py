"""P6/S5/S2-o: Çift-kanallı Linux gözlemci için ayrı ve varsayılan olarak kapalı opt-in host adaptörü (NO_REAL_RUN).

Bu modül, PR #229 ile `main` dalına alınan pasif `qit_solver/p6_s5_dual_channel_observer.py`
korelatörünün `DualChannelBackend` sözleşmesini uygulayan **ayrı, opt-in** Linux host
adaptörünü tanımlar.

DEĞİŞTİRİLEMEZ GÜVENLİK VE KANIT SINIRLARI (Issue #230):
- Varsayılan durum kesinlikle kapalıdır (`enabled=False`, `allow_real_os_calls=False`,
  `authorization=None`). Onaylı tekil operasyon konfigürasyonu (`SingleOperationAuthorization`
  ve `operator_approved=True`) olmadan gerçek FD, D-Bus, `/proc` veya systemd çağrısı yapılmaz.
- Kodda gerçek OS primitifleri sınıfının bulunması **çalıştırma izni değildir**.
- Üretim yürütücüsüne (`qit_solver/http_execution.py`, `ExecutionConfig`) bağlanmaz ve
  otomatik etkinleştirilmez.
- `systemd-run`, `systemctl --user stop`, `os.kill`, `os.killpg`, cgroup yazma veya
  `/bin/sleep` süreci başlatma bu adaptörde **yoktur ve yasaktır**.
- `cgroup.events` yalnızca salt-okunur (`O_RDONLY | O_CLOEXEC | O_NONBLOCK`) açılır;
  `ENODEV`, `ENOENT`, `EOF` ve `POLLHUP` **asla başarı (`populated 0`) değildir**.
- `(st_dev, st_ino)` yalnızca açık FD'nin çekirdek inode tanımlayıcısıdır; tek başına
  unit sahipliği kanıtı değildir.
- `/proc/<pid>/stat` ayrıştırması `comm` içindeki boşluk/parantez karakterlerini güvenli
  biçimde işler ve PID reuse, PGID, SID ile `starttime` kimliğini korur.
- Harici D-Bus kütüphanesi sistemde yoksa modül temiz biçimde içe aktarılır ve inert kalır;
  ekstra bağımlılık zorunlu kılınmaz.
- Gerçek Linux / `systemd 249` host davranışı `UNVERIFIED` durumundadır:
  `HOST_ADAPTER_PREPARED_NOT_EXECUTED / STAGE1A_NOT_PASSED / HARD_KILL_CLEANUP_UNVERIFIED /
  ENFORCEMENT_NOT_PROVEN / NO_REAL_RUN / 512_MIB_UNCHANGED / 1152_BLOCKED / 108_RUN_NO_GO`.
"""
from __future__ import annotations

import abc
from dataclasses import dataclass
import errno
import importlib.util
import math
import os
import re
import select
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from qit_solver.p6_s5_dual_channel_observer import (
    BLOCKED_CANDIDATE_1152_MIB,
    CANONICAL_PROBLEM_SHA256,
    DEFAULT_RLIMIT_AS_MIB,
    ENFORCEMENT_STATUS,
    EVENT_JOB_REMOVED,
    EVENT_PROPERTIES_CHANGED,
    EVENT_STREAM_ERROR,
    EVENT_TERMINAL_SNAPSHOT,
    EVENT_UNIT_REMOVED,
    EVIDENCE_PROVENANCE_MOCK,
    FEATURE_ENABLED_DEFAULT,
    REAL_HARD_KILL_CLEANUP_STATUS,
    REAL_OS_DUAL_CHANNEL_STATUS,
    REASON_FEATURE_DISABLED,
    STAGE1A_REAL_HOST_STATUS,
    CgroupEventRead,
    CgroupFdHandle,
    DbusBarrierStatus,
    DbusEvent,
    DualChannelBackend,
    DualChannelObserverBlockedError,
    DualChannelObserverConfigError,
    LeaderProcProbe,
    StopUnitResponse,
    UnitOwnershipLock,
    is_valid_user_cgroup_path,
    parse_cgroup_populated,
)

# =============================================================================
# Kanonik Sabitler ve Dürüst Durum İşaretçileri (Issue #230)
# =============================================================================

HOST_ADAPTER_STATUS = "HOST_ADAPTER_PREPARED_NOT_EXECUTED"
DBUS_TRANSPORT_STATUS = "TRANSPORT_NOT_IMPLEMENTED"
HOST_TEST_READINESS_STATUS = "HOST_TEST_BLOCKED"
ALLOW_REAL_OS_CALLS_DEFAULT = False

FULL_STATUS_BANNER = (
    "HOST_ADAPTER_PREPARED_NOT_EXECUTED / TRANSPORT_NOT_IMPLEMENTED / "
    "HOST_TEST_BLOCKED / STAGE1A_NOT_PASSED / "
    "HARD_KILL_CLEANUP_UNVERIFIED / ENFORCEMENT_NOT_PROVEN / "
    "NO_REAL_RUN / 512_MIB_UNCHANGED / 1152_BLOCKED / 108_RUN_NO_GO"
)

CGROUP_EVENTS_MAX_READ_BYTES = 4096
PROC_STAT_MAX_READ_BYTES = 4096
MAX_POLL_ITERATIONS_DEFAULT = 64
MAX_DBUS_PUMP_ITERATIONS_DEFAULT = 64
DEFAULT_POLL_SLICE_SECONDS = 0.05

POLLPRI_MASK = getattr(select, "POLLPRI", 0x0002)
POLLERR_MASK = getattr(select, "POLLERR", 0x0008)
POLLHUP_MASK = getattr(select, "POLLHUP", 0x0010)
POLLNVAL_MASK = getattr(select, "POLLNVAL", 0x0020)

_JOB_PATH_RE = re.compile(r"^/org/freedesktop/systemd1/job/([1-9][0-9]*)$")
_UNIT_NAME_RE = re.compile(r"^[A-Za-z0-9_.@:-]+\.service$")
_OPTIONAL_DBUS_LIBRARIES = ("jeepney", "dbus_next", "sdbus", "dbus")


# =============================================================================
# İstisnalar
# =============================================================================

class LinuxHostAdapterDependencyError(DualChannelObserverBlockedError):
    """İsteğe bağlı host D-Bus bağımlılığı eksik olduğunda fail-closed fırlatılır."""


# =============================================================================
# Saf Yardımcı Doğrulayıcılar ve Ayrıştırıcılar
# =============================================================================

def _is_finite_mono(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value) and value >= 0.0


def _validate_clean_root_path(name: str, path: str) -> None:
    if not isinstance(path, str) or not path.startswith("/"):
        raise DualChannelObserverConfigError(f"{name} mutlak bir yol olmalıdır: {path!r}")
    if "\x00" in path or ".." in path or "//" in path or (len(path) > 1 and path.endswith("/")):
        raise DualChannelObserverConfigError(f"{name} geçersiz yol bileşeni içeriyor: {path!r}")


def validate_strict_cgroup_control_group(control_group: str, uid: int) -> bool:
    """`ControlGroup` yolunun kullanıcı hiyerarşisinde ve normalize edilmiş olduğunu doğrular."""
    if not is_valid_user_cgroup_path(control_group, uid):
        return False
    if "\x00" in control_group or "//" in control_group or control_group.endswith("/"):
        return False
    if "/./" in control_group or control_group.endswith("/."):
        return False
    return True


def resolve_cgroup_events_path(cgroup_root: str, control_group: str, uid: int) -> str:
    """Kilitli `ControlGroup` için salt-okunur `cgroup.events` dosya yolunu üretir."""
    _validate_clean_root_path("cgroup_root", cgroup_root)
    if not validate_strict_cgroup_control_group(control_group, uid):
        raise DualChannelObserverConfigError(
            f"Geçersiz veya kullanıcı ağacı dışı ControlGroup yolu: {control_group!r} (uid={uid})"
        )
    return f"{cgroup_root}{control_group}/cgroup.events"


def errno_to_canonical_name(err_num: Optional[int]) -> str:
    """POSIX errno tamsayısını kanonik hata adına eşler."""
    if err_num is None or isinstance(err_num, bool) or not isinstance(err_num, int):
        return "EIO"
    return errno.errorcode.get(err_num, "EIO")


def decode_poll_revents(mask: int) -> Tuple[str, ...]:
    """`poll()` revents bit maskesini kanonik olay adları demetine çevirir."""
    if isinstance(mask, bool) or not isinstance(mask, int):
        return ("POLLERR",)
    events: List[str] = []
    if mask & POLLPRI_MASK:
        events.append("POLLPRI")
    if mask & POLLERR_MASK:
        events.append("POLLERR")
    if mask & POLLHUP_MASK:
        events.append("POLLHUP")
    if mask & POLLNVAL_MASK:
        events.append("POLLNVAL")
    return tuple(events)


def parse_systemd_job_path(job_path: Optional[str]) -> Optional[int]:
    """`/org/freedesktop/systemd1/job/<id>` yolundan pozitif job id çıkarır."""
    if not isinstance(job_path, str):
        return None
    match = _JOB_PATH_RE.match(job_path.strip())
    if match is None:
        return None
    return int(match.group(1))


def normalize_invocation_id(raw: Any) -> Optional[str]:
    """D-Bus `InvocationID` değerini (16 baytlık dizi veya hex string) normalize eder."""
    if isinstance(raw, str):
        stripped = raw.strip()
        return stripped if stripped else None
    if isinstance(raw, (bytes, bytearray)):
        if len(raw) == 16:
            return bytes(raw).hex()
        return None
    if isinstance(raw, (list, tuple)) and len(raw) == 16:
        if all(
            not isinstance(b, bool) and isinstance(b, int) and 0 <= b <= 255
            for b in raw
        ):
            return bytes(raw).hex()
    return None


def parse_proc_stat(raw_text: str, expected_pid: int) -> LeaderProcProbe:
    """`/proc/<pid>/stat` içeriğini `comm` içindeki boşluk/parantezlere dayanıklı ayrıştırır.

    Linux `proc(5)` alan indeksleri:
    - 1: pid
    - 2: (comm) — boşluk ve iç içe parantez içerebilir; ilk `(` ve son `)` arasında alınır
    - 3 (`fields[0]`): state
    - 4 (`fields[1]`): ppid
    - 5 (`fields[2]`): pgrp (PGID)
    - 6 (`fields[3]`): session (SID)
    - 22 (`fields[19]`): starttime (clock ticks)
    """
    if isinstance(expected_pid, bool) or not isinstance(expected_pid, int) or expected_pid <= 0:
        return LeaderProcProbe(
            pid=-1,
            exists=None,
            probe_error="INVALID_EXPECTED_PID",
        )
    if not isinstance(raw_text, str) or not raw_text.strip():
        return LeaderProcProbe(
            pid=expected_pid,
            exists=None,
            probe_error="EMPTY_PROC_STAT",
        )

    lparen = raw_text.find("(")
    rparen = raw_text.rfind(")")
    if lparen <= 0 or rparen <= lparen:
        return LeaderProcProbe(
            pid=expected_pid,
            exists=None,
            probe_error="MALFORMED_PROC_STAT_COMM",
        )

    pid_token = raw_text[:lparen].strip()
    try:
        parsed_pid = int(pid_token)
    except ValueError:
        return LeaderProcProbe(
            pid=expected_pid,
            exists=None,
            probe_error="MALFORMED_PROC_STAT_PID",
        )
    if parsed_pid != expected_pid:
        return LeaderProcProbe(
            pid=expected_pid,
            exists=None,
            probe_error=f"PROC_STAT_PID_MISMATCH:{parsed_pid}!={expected_pid}",
        )

    tail = raw_text[rparen + 1 :].split()
    if len(tail) < 20:
        return LeaderProcProbe(
            pid=expected_pid,
            exists=None,
            probe_error=f"TRUNCATED_PROC_STAT_FIELDS:{len(tail)}",
        )

    try:
        pgid = int(tail[2])
        session_id = int(tail[3])
        start_time_ticks = int(tail[19])
    except ValueError:
        return LeaderProcProbe(
            pid=expected_pid,
            exists=None,
            probe_error="NON_INTEGER_PROC_STAT_IDENTITY",
        )

    if pgid <= 0 or session_id <= 0 or start_time_ticks < 0:
        return LeaderProcProbe(
            pid=expected_pid,
            exists=None,
            probe_error="INVALID_PROC_STAT_IDENTITY_RANGE",
        )

    return LeaderProcProbe(
        pid=expected_pid,
        exists=True,
        observed_start_time_ticks=start_time_ticks,
        observed_pgid=pgid,
        observed_session_id=session_id,
    )


def check_optional_dbus_dependencies() -> Dict[str, bool]:
    """İsteğe bağlı D-Bus kütüphanelerinin varlığını içe aktarmadan (`find_spec`) denetler."""
    return {
        lib_name: importlib.util.find_spec(lib_name) is not None
        for lib_name in _OPTIONAL_DBUS_LIBRARIES
    }


# =============================================================================
# Veri Sözleşmeleri (Immutable Dataclasses)
# =============================================================================

@dataclass(frozen=True)
class SingleOperationAuthorization:
    """Tekil ve sınırlı bir gözlem operasyonu için açık operatör yetkilendirme kaydı."""

    operation_id: str
    expected_unit_name: str
    expected_invocation_id: str
    expected_control_group: str
    expected_uid: int
    expected_leader_pid: int
    operator_approved: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.operation_id, str) or not self.operation_id.strip():
            raise DualChannelObserverConfigError("operation_id boş olamaz.")
        if (
            not isinstance(self.expected_unit_name, str)
            or not _UNIT_NAME_RE.match(self.expected_unit_name)
        ):
            raise DualChannelObserverConfigError(
                f"expected_unit_name geçerli bir .service birim adı olmalıdır: "
                f"{self.expected_unit_name!r}"
            )
        if (
            not isinstance(self.expected_invocation_id, str)
            or not self.expected_invocation_id.strip()
        ):
            raise DualChannelObserverConfigError("expected_invocation_id boş olamaz.")
        if (
            isinstance(self.expected_uid, bool)
            or not isinstance(self.expected_uid, int)
            or self.expected_uid < 0
        ):
            raise DualChannelObserverConfigError("expected_uid negatif olmayan tamsayı olmalıdır.")
        if not validate_strict_cgroup_control_group(self.expected_control_group, self.expected_uid):
            raise DualChannelObserverConfigError(
                f"expected_control_group geçerli kullanıcı cgroup yolu olmalıdır: "
                f"{self.expected_control_group!r}"
            )
        if (
            isinstance(self.expected_leader_pid, bool)
            or not isinstance(self.expected_leader_pid, int)
            or self.expected_leader_pid <= 0
        ):
            raise DualChannelObserverConfigError("expected_leader_pid pozitif tamsayı olmalıdır.")
        if not isinstance(self.operator_approved, bool):
            raise DualChannelObserverConfigError("operator_approved bool olmalıdır.")

    @classmethod
    def from_ownership_lock(
        cls,
        lock: UnitOwnershipLock,
        *,
        operation_id: str,
        operator_approved: bool = False,
    ) -> "SingleOperationAuthorization":
        return cls(
            operation_id=operation_id,
            expected_unit_name=lock.unit_name,
            expected_invocation_id=lock.invocation_id,
            expected_control_group=lock.control_group,
            expected_uid=lock.uid,
            expected_leader_pid=lock.leader_pid,
            operator_approved=operator_approved,
        )


@dataclass(frozen=True)
class LinuxHostAdapterConfig:
    """Varsayılan olarak kapalı (`enabled=False`) opt-in Linux host adaptör yapılandırması."""

    enabled: bool = FEATURE_ENABLED_DEFAULT
    allow_real_os_calls: bool = ALLOW_REAL_OS_CALLS_DEFAULT
    authorization: Optional[SingleOperationAuthorization] = None
    cgroup_root: str = "/sys/fs/cgroup"
    proc_root: str = "/proc"
    rlimit_as_mib: int = DEFAULT_RLIMIT_AS_MIB
    canonical_problem_sha256: str = CANONICAL_PROBLEM_SHA256
    max_poll_iterations: int = MAX_POLL_ITERATIONS_DEFAULT
    max_dbus_pump_iterations: int = MAX_DBUS_PUMP_ITERATIONS_DEFAULT
    poll_slice_seconds: float = DEFAULT_POLL_SLICE_SECONDS

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise DualChannelObserverConfigError("enabled bir bool olmalıdır.")
        if not isinstance(self.allow_real_os_calls, bool):
            raise DualChannelObserverConfigError("allow_real_os_calls bir bool olmalıdır.")
        if self.authorization is not None and not isinstance(
            self.authorization, SingleOperationAuthorization
        ):
            raise DualChannelObserverConfigError(
                "authorization bir SingleOperationAuthorization örneği veya None olmalıdır."
            )
        _validate_clean_root_path("cgroup_root", self.cgroup_root)
        _validate_clean_root_path("proc_root", self.proc_root)

        if isinstance(self.rlimit_as_mib, bool) or not isinstance(self.rlimit_as_mib, int):
            raise DualChannelObserverConfigError("rlimit_as_mib tamsayı olmalıdır.")
        if self.rlimit_as_mib == BLOCKED_CANDIDATE_1152_MIB:
            raise DualChannelObserverConfigError(
                "1152_BLOCKED: 1152 MiB adayı kesin olarak engellidir; 512 MiB korunur."
            )
        if self.rlimit_as_mib != DEFAULT_RLIMIT_AS_MIB:
            raise DualChannelObserverConfigError(
                f"512_MIB_UNCHANGED: rlimit_as_mib yalnızca {DEFAULT_RLIMIT_AS_MIB} olabilir; "
                f"verilen: {self.rlimit_as_mib}"
            )
        if self.canonical_problem_sha256 != CANONICAL_PROBLEM_SHA256:
            raise DualChannelObserverConfigError(
                "Kanonik problem SHA-256 uyuşmuyor; dondurulmuş özet korunmalıdır."
            )
        for fname in ("max_poll_iterations", "max_dbus_pump_iterations"):
            val = getattr(self, fname)
            if isinstance(val, bool) or not isinstance(val, int) or val <= 0 or val > 1000:
                raise DualChannelObserverConfigError(
                    f"{fname} [1, 1000] aralığında tamsayı olmalıdır: {val!r}"
                )
        if (
            isinstance(self.poll_slice_seconds, bool)
            or not isinstance(self.poll_slice_seconds, (int, float))
            or not math.isfinite(self.poll_slice_seconds)
            or self.poll_slice_seconds <= 0.0
            or self.poll_slice_seconds > 1.0
        ):
            raise DualChannelObserverConfigError(
                f"poll_slice_seconds (0, 1.0] aralığında sonlu bir sayı olmalıdır: "
                f"{self.poll_slice_seconds!r}"
            )


@dataclass(frozen=True)
class FdStatIdentity:
    """Açık dosya tanımlayıcısının `fstat` kimliği (`st_dev`, `st_ino`)."""

    st_dev: int
    st_ino: int


@dataclass(frozen=True)
class RawDbusStopReply:
    """D-Bus `StopUnit(unit_name, mode)` çağrısının ham yanıtı."""

    ok: bool
    job_id: Optional[int] = None
    job_path: Optional[str] = None
    error: Optional[str] = None


@dataclass(frozen=True)
class RawDbusSignal:
    """D-Bus taşımacısından gelen ham sinyal kaydı."""

    signal_name: str
    observed_mono: Optional[float] = None
    unit_name: Optional[str] = None
    job_id: Optional[int] = None
    job_path: Optional[str] = None
    job_result: Optional[str] = None
    changed_properties: Optional[Dict[str, Any]] = None
    invalidated_properties: Tuple[str, ...] = ()
    error: Optional[str] = None


def normalize_dbus_signal(sig: RawDbusSignal, *, fallback_mono: float) -> Optional[DbusEvent]:
    """Ham D-Bus sinyalini kanonik `DbusEvent` kaydına dönüştürür; eksik alan uydurmaz."""
    obs_mono = sig.observed_mono if sig.observed_mono is not None else fallback_mono
    unit_name = sig.unit_name if isinstance(sig.unit_name, str) else ""

    if sig.signal_name == EVENT_STREAM_ERROR:
        return DbusEvent(
            kind=EVENT_STREAM_ERROR,
            observed_mono=obs_mono,
            unit_name=unit_name,
            error=sig.error or "DBUS_STREAM_ERROR",
        )

    if sig.signal_name == EVENT_JOB_REMOVED:
        job_id = (
            sig.job_id
            if not isinstance(sig.job_id, bool) and isinstance(sig.job_id, int)
            else None
        )
        job_path = sig.job_path if isinstance(sig.job_path, str) else None
        job_result = sig.job_result if isinstance(sig.job_result, str) else None
        return DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=obs_mono,
            unit_name=unit_name,
            job_id=job_id,
            job_path=job_path,
            job_result=job_result,
        )

    if sig.signal_name == EVENT_PROPERTIES_CHANGED:
        props = sig.changed_properties if isinstance(sig.changed_properties, dict) else {}
        inv_id = (
            normalize_invocation_id(props["InvocationID"])
            if "InvocationID" in props
            else None
        )
        active_state = (
            props["ActiveState"]
            if isinstance(props.get("ActiveState"), str)
            else None
        )
        sub_state = (
            props["SubState"]
            if isinstance(props.get("SubState"), str)
            else None
        )
        result = (
            props["Result"]
            if isinstance(props.get("Result"), str)
            else None
        )
        return DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=obs_mono,
            unit_name=unit_name,
            invocation_id=inv_id,
            active_state=active_state,
            sub_state=sub_state,
            result=result,
        )

    if sig.signal_name == EVENT_TERMINAL_SNAPSHOT:
        props = sig.changed_properties if isinstance(sig.changed_properties, dict) else {}
        inv_id = (
            normalize_invocation_id(props["InvocationID"])
            if "InvocationID" in props
            else None
        )
        inv_id_post = (
            normalize_invocation_id(props["InvocationIDPost"])
            if "InvocationIDPost" in props
            else None
        )
        active_state = (
            props["ActiveState"]
            if isinstance(props.get("ActiveState"), str)
            else None
        )
        sub_state = (
            props["SubState"]
            if isinstance(props.get("SubState"), str)
            else None
        )
        result = (
            props["Result"]
            if isinstance(props.get("Result"), str)
            else None
        )
        return DbusEvent(
            kind=EVENT_TERMINAL_SNAPSHOT,
            observed_mono=obs_mono,
            unit_name=unit_name,
            invocation_id=inv_id,
            active_state=active_state,
            sub_state=sub_state,
            result=result,
            snapshot_invocation_id_post=inv_id_post,
        )

    if sig.signal_name == EVENT_UNIT_REMOVED:
        return DbusEvent(
            kind=EVENT_UNIT_REMOVED,
            observed_mono=obs_mono,
            unit_name=unit_name,
        )

    return None


# =============================================================================
# Enjekte Edilebilir OS ve D-Bus Soyutlamaları
# =============================================================================

class LinuxHostSyscallOps(abc.ABC):
    """Salt-okunur FD, `poll`, `/proc/<pid>/stat` ve `CLOCK_MONOTONIC` soyutlaması."""

    @abc.abstractmethod
    def open_readonly(self, path: str) -> int:
        """Dosyayı salt-okunur (`O_RDONLY | O_CLOEXEC | O_NONBLOCK`) açar."""

    @abc.abstractmethod
    def fstat(self, fd: int) -> FdStatIdentity:
        """Açık FD için `(st_dev, st_ino)` döndürür."""

    @abc.abstractmethod
    def pread(self, fd: int, size: int, offset: int) -> bytes:
        """Dosya konumunu değiştirmeden belirli ofsetten okuma yapar."""

    @abc.abstractmethod
    def poll_fd(self, fd: int, event_mask: int, timeout_ms: int) -> int:
        """Tek FD üzerinde `poll(event_mask, timeout_ms)` revents maskesini döndürür."""

    @abc.abstractmethod
    def close(self, fd: int) -> None:
        """Açık FD'yi kapatır."""

    @abc.abstractmethod
    def read_proc_stat(self, path: str, max_bytes: int) -> str:
        """`/proc/<pid>/stat` dosyasını salt-okunur okur."""

    @abc.abstractmethod
    def monotonic(self) -> float:
        """`CLOCK_MONOTONIC` saniye zaman damgası döndürür."""


class SystemdDbusTransport(abc.ABC):
    """`systemd --user` D-Bus gözlem ve kontrollü `StopUnit` taşımacısı."""

    @abc.abstractmethod
    def register_signal_callback(
        self, callback: Callable[[RawDbusSignal], None]
    ) -> None:
        """Senkron veya anlık D-Bus sinyalleri için tampon geri çağrısını kaydeder."""

    @abc.abstractmethod
    def subscribe(self) -> None:
        """`org.freedesktop.systemd1.Manager.Subscribe()` çağrısını yapar."""

    @abc.abstractmethod
    def install_match_rules(self, unit_name: str, invocation_id: str) -> None:
        """`JobRemoved`, `PropertiesChanged` ve `UnitRemoved` match kurallarını kurar."""

    @abc.abstractmethod
    def is_listener_ready(self) -> bool:
        """Dinleyici `READY` bariyerinin gerçekten kurulduğunu doğrular."""

    @abc.abstractmethod
    def stop_unit(self, unit_name: str, mode: str = "replace") -> RawDbusStopReply:
        """`StopUnit(unit_name, mode)` çağrısını yapar."""

    @abc.abstractmethod
    def pump_events(self, timeout_seconds: float) -> Sequence[RawDbusSignal]:
        """Verilen pencere boyunca gelen D-Bus sinyallerini pompalar."""

    def read_terminal_snapshot(
        self,
        unit_name: str,
        invocation_id: str,
        *,
        timeout_seconds: Optional[float] = None,
    ) -> Optional[RawDbusSignal]:
        """Opsiyonel (S2O-06): `UnitRemoved` öncesi kimlikli `GetAll` terminal snapshot okur.

        Desteklemeyen taşımacılar `None` döner; korelatör fail-closed kalır.
        """
        return None

    @abc.abstractmethod
    def close(self) -> None:
        """D-Bus bağlantısını ve dinleyiciyi kapatır."""


class RealLinuxSyscallOps(LinuxHostSyscallOps):
    """Gerçek Linux salt-okunur FD / `poll` / `/proc` primitifleri (varsayılan KAPALI).

    Not: Bu sınıfın kodda bulunması çalıştırma izni DEĞİLDİR. `allow_real_os_calls=True`
    olmadan hiçbir metodu çalışmaz ve fail-closed `DualChannelObserverBlockedError` fırlatır.
    `os.kill`, `os.killpg`, `subprocess` veya cgroup yazma işlemi içermez.
    """

    def __init__(self, *, allow_real_os_calls: bool = ALLOW_REAL_OS_CALLS_DEFAULT) -> None:
        if not isinstance(allow_real_os_calls, bool):
            raise DualChannelObserverConfigError("allow_real_os_calls bool olmalıdır.")
        self._allow_real_os_calls = allow_real_os_calls

    def _guard(self, op: str) -> None:
        if not self._allow_real_os_calls:
            raise DualChannelObserverBlockedError(
                f"{REASON_FEATURE_DISABLED}: RealLinuxSyscallOps.{op} engellendi "
                "(allow_real_os_calls=False / NO_REAL_RUN)."
            )

    def open_readonly(self, path: str) -> int:
        self._guard("open_readonly")
        flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
        flags |= getattr(os, "O_NOFOLLOW", 0)
        return os.open(path, flags)

    def fstat(self, fd: int) -> FdStatIdentity:
        self._guard("fstat")
        st = os.fstat(fd)
        return FdStatIdentity(st_dev=st.st_dev, st_ino=st.st_ino)

    def pread(self, fd: int, size: int, offset: int) -> bytes:
        self._guard("pread")
        return os.pread(fd, size, offset)

    def poll_fd(self, fd: int, event_mask: int, timeout_ms: int) -> int:
        self._guard("poll_fd")
        poller = select.poll()
        poller.register(fd, event_mask)
        ready = poller.poll(max(0, int(timeout_ms)))
        if not ready:
            return 0
        for ready_fd, revents in ready:
            if ready_fd == fd:
                return int(revents)
        return 0

    def close(self, fd: int) -> None:
        self._guard("close")
        os.close(fd)

    def read_proc_stat(self, path: str, max_bytes: int) -> str:
        self._guard("read_proc_stat")
        flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags)
        try:
            data = os.pread(fd, max_bytes, 0)
        finally:
            os.close(fd)
        return data.decode("utf-8", errors="strict")

    def monotonic(self) -> float:
        self._guard("monotonic")
        return time.monotonic()


class UnavailableSystemdDbusTransport(SystemdDbusTransport):
    """Gerçek D-Bus taşıyıcısı henüz uygulanmadığında fail-closed engelleme yapan inert taşımacı.

    S2O-03: Bu PR gerçek `systemd --user` D-Bus `Subscribe`/signal/`StopUnit` taşıyıcısını
    uygulamaz (`TRANSPORT_NOT_IMPLEMENTED / HOST_TEST_BLOCKED`).
    """

    def __init__(self, reason: str = DBUS_TRANSPORT_STATUS) -> None:
        self._reason = reason

    def _block(self, op: str) -> Any:
        raise LinuxHostAdapterDependencyError(
            f"{self._reason} / {HOST_TEST_READINESS_STATUS}: SystemdDbusTransport.{op} engellendi "
            "(NO_REAL_RUN / gerçek systemd --user D-Bus taşıyıcısı henüz uygulanmadı)."
        )

    def register_signal_callback(
        self, callback: Callable[[RawDbusSignal], None]
    ) -> None:
        self._block("register_signal_callback")

    def subscribe(self) -> None:
        self._block("subscribe")

    def install_match_rules(self, unit_name: str, invocation_id: str) -> None:
        self._block("install_match_rules")

    def is_listener_ready(self) -> bool:
        return self._block("is_listener_ready")

    def stop_unit(self, unit_name: str, mode: str = "replace") -> RawDbusStopReply:
        return self._block("stop_unit")

    def pump_events(self, timeout_seconds: float) -> Sequence[RawDbusSignal]:
        return self._block("pump_events")

    def read_terminal_snapshot(
        self,
        unit_name: str,
        invocation_id: str,
        *,
        timeout_seconds: Optional[float] = None,
    ) -> Optional[RawDbusSignal]:
        return self._block("read_terminal_snapshot")

    def close(self) -> None:
        self._block("close")


# =============================================================================
# Opt-In Linux Host Çift-Kanallı Gözlem Adaptörü
# =============================================================================

class LinuxHostDualChannelAdapter(DualChannelBackend):
    """`DualChannelBackend` sözleşmesini uygulayan, varsayılan olarak kapalı Linux host adaptörü.

    Güvenlik kapıları (tümü zorunlu):
    1. `config.enabled is True`
    2. `config.authorization is not None` ve `config.authorization.operator_approved is True`
    3. Gerçek OS primitifleri kullanılacaksa ek olarak `config.allow_real_os_calls is True`
    4. Her çağrıda `unit_name`, `invocation_id`, `control_group` ve `pid` değerleri
       tekil operasyon yetkilendirmesiyle birebir eşleşmelidir.
    """

    def __init__(
        self,
        config: Optional[LinuxHostAdapterConfig] = None,
        *,
        syscall_ops: Optional[LinuxHostSyscallOps] = None,
        dbus_transport: Optional[SystemdDbusTransport] = None,
    ) -> None:
        self.config = config if config is not None else LinuxHostAdapterConfig()
        self._uses_real_os_ops = syscall_ops is None
        self._syscall_ops: LinuxHostSyscallOps = (
            syscall_ops
            if syscall_ops is not None
            else RealLinuxSyscallOps(allow_real_os_calls=self.config.allow_real_os_calls)
        )
        self._dbus_transport: SystemdDbusTransport = (
            dbus_transport
            if dbus_transport is not None
            else UnavailableSystemdDbusTransport()
        )
        self._lock = threading.Lock()
        self._active_handle: Optional[CgroupFdHandle] = None
        self._fd_open: bool = False
        self._open_errno_name: Optional[str] = None
        self._dbus_prepared: bool = False
        self._dbus_ready: bool = False
        self._dbus_event_buffer: List[DbusEvent] = []
        self._close_errors: List[str] = []

    @property
    def close_errors(self) -> Tuple[str, ...]:
        """Kaynak kapatma sırasında yakalanan hata kayıtları (denetim amaçlı)."""
        return tuple(self._close_errors)

    def _require_authorized(
        self,
        op: str,
        *,
        unit_name: Optional[str] = None,
        invocation_id: Optional[str] = None,
        control_group: Optional[str] = None,
        pid: Optional[int] = None,
    ) -> SingleOperationAuthorization:
        if not self.config.enabled:
            raise DualChannelObserverBlockedError(
                f"{REASON_FEATURE_DISABLED}: LinuxHostDualChannelAdapter.{op} engellendi "
                "(enabled=False)."
            )
        auth = self.config.authorization
        if auth is None:
            raise DualChannelObserverBlockedError(
                f"MISSING_SINGLE_OPERATION_AUTHORIZATION: {op} için tekil operasyon "
                "yetkilendirmesi zorunludur."
            )
        if not auth.operator_approved:
            raise DualChannelObserverBlockedError(
                f"OPERATOR_APPROVAL_REQUIRED: {op} için operator_approved=True zorunludur."
            )
        if self._uses_real_os_ops and not self.config.allow_real_os_calls:
            raise DualChannelObserverBlockedError(
                f"NO_REAL_RUN: {op} gerçek OS primitifleri için allow_real_os_calls=True "
                "gerektirir."
            )
        if unit_name is not None and unit_name != auth.expected_unit_name:
            raise DualChannelObserverBlockedError(
                f"FOREIGN_UNIT_BLOCKED: yetkili birim {auth.expected_unit_name!r}, "
                f"istenen {unit_name!r}."
            )
        if invocation_id is not None and invocation_id != auth.expected_invocation_id:
            raise DualChannelObserverBlockedError(
                f"FOREIGN_INVOCATION_BLOCKED: yetkili InvocationID uyuşmuyor ({op})."
            )
        if control_group is not None and control_group != auth.expected_control_group:
            raise DualChannelObserverBlockedError(
                f"FOREIGN_CONTROL_GROUP_BLOCKED: yetkili ControlGroup "
                f"{auth.expected_control_group!r}, istenen {control_group!r}."
            )
        if pid is not None and pid != auth.expected_leader_pid:
            raise DualChannelObserverBlockedError(
                f"FOREIGN_PID_BLOCKED: yetkili PID {auth.expected_leader_pid}, "
                f"istenen {pid}."
            )
        return auth

    def _on_dbus_signal(self, sig: RawDbusSignal) -> None:
        """Senkron veya anlık gelen D-Bus sinyalini zaman damgalayıp tamponlar."""
        fallback_mono = (
            sig.observed_mono
            if sig.observed_mono is not None
            else self._syscall_ops.monotonic()
        )
        event = normalize_dbus_signal(sig, fallback_mono=fallback_mono)
        if event is None:
            return
        with self._lock:
            self._dbus_event_buffer.append(event)

    # -------------------------------------------------------------------------
    # Kanal A: cgroup.events Salt-Okunur FD + poll(POLLPRI|POLLERR) + pread
    # -------------------------------------------------------------------------

    def open_cgroup_events_fd(self, control_group: str) -> CgroupFdHandle:
        """Stop öncesi `cgroup.events` dosyasını salt-okunur açar ve `(st_dev, st_ino)` kaydeder."""
        auth = self._require_authorized("open_cgroup_events_fd", control_group=control_group)
        events_path = resolve_cgroup_events_path(
            self.config.cgroup_root, control_group, auth.expected_uid
        )

        self._open_errno_name = None
        self._fd_open = False
        self._active_handle = None

        try:
            fd = self._syscall_ops.open_readonly(events_path)
        except OSError as exc:
            self._open_errno_name = errno_to_canonical_name(exc.errno)
            sentinel = CgroupFdHandle(
                fd_id=-1,
                st_dev=0,
                st_ino=0,
                control_group=control_group,
            )
            self._active_handle = sentinel
            return sentinel

        try:
            ident = self._syscall_ops.fstat(fd)
        except OSError as exc:
            self._open_errno_name = errno_to_canonical_name(exc.errno)
            try:
                self._syscall_ops.close(fd)
            except OSError as close_exc:
                self._close_errors.append(f"fstat_cleanup_close:{close_exc}")
            sentinel = CgroupFdHandle(
                fd_id=-1,
                st_dev=0,
                st_ino=0,
                control_group=control_group,
            )
            self._active_handle = sentinel
            return sentinel

        handle = CgroupFdHandle(
            fd_id=fd,
            st_dev=ident.st_dev,
            st_ino=ident.st_ino,
            control_group=control_group,
        )
        self._active_handle = handle
        self._fd_open = True
        return handle

    def _read_cgroup_fd_once(
        self,
        handle: CgroupFdHandle,
        *,
        poll_revents: Tuple[str, ...] = (),
    ) -> CgroupEventRead:
        """Açık `cgroup.events` FD'sinde `fstat` kimliği ve `pread(0)` okuması yapar."""
        if (
            self._active_handle is None
            or handle.fd_id != self._active_handle.fd_id
            or handle.control_group != self._active_handle.control_group
        ):
            return CgroupEventRead(
                fd_id=handle.fd_id,
                st_dev=-1,
                st_ino=-1,
                observed_mono=self._syscall_ops.monotonic(),
                errno_name="EBADF",
                poll_revents=poll_revents,
            )

        if not self._fd_open or handle.fd_id < 0 or self._open_errno_name is not None:
            return CgroupEventRead(
                fd_id=handle.fd_id,
                st_dev=handle.st_dev,
                st_ino=handle.st_ino,
                observed_mono=self._syscall_ops.monotonic(),
                errno_name=self._open_errno_name or "EBADF",
                poll_revents=poll_revents,
            )

        try:
            stat_now = self._syscall_ops.fstat(handle.fd_id)
        except OSError as exc:
            return CgroupEventRead(
                fd_id=handle.fd_id,
                st_dev=handle.st_dev,
                st_ino=handle.st_ino,
                observed_mono=self._syscall_ops.monotonic(),
                errno_name=errno_to_canonical_name(exc.errno),
                poll_revents=poll_revents,
            )

        if stat_now.st_dev != handle.st_dev or stat_now.st_ino != handle.st_ino:
            return CgroupEventRead(
                fd_id=handle.fd_id,
                st_dev=stat_now.st_dev,
                st_ino=stat_now.st_ino,
                observed_mono=self._syscall_ops.monotonic(),
                raw_text=None,
                errno_name=None,
                poll_revents=poll_revents,
            )

        try:
            raw_bytes = self._syscall_ops.pread(handle.fd_id, CGROUP_EVENTS_MAX_READ_BYTES, 0)
        except OSError as exc:
            return CgroupEventRead(
                fd_id=handle.fd_id,
                st_dev=stat_now.st_dev,
                st_ino=stat_now.st_ino,
                observed_mono=self._syscall_ops.monotonic(),
                errno_name=errno_to_canonical_name(exc.errno),
                poll_revents=poll_revents,
            )

        read_mono = self._syscall_ops.monotonic()
        if not raw_bytes:
            return CgroupEventRead(
                fd_id=handle.fd_id,
                st_dev=stat_now.st_dev,
                st_ino=stat_now.st_ino,
                observed_mono=read_mono,
                raw_text="",
                errno_name="EOF",
                poll_revents=poll_revents,
            )

        try:
            text = raw_bytes.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            return CgroupEventRead(
                fd_id=handle.fd_id,
                st_dev=stat_now.st_dev,
                st_ino=stat_now.st_ino,
                observed_mono=read_mono,
                errno_name="EIO",
                poll_revents=poll_revents,
            )

        return CgroupEventRead(
            fd_id=handle.fd_id,
            st_dev=stat_now.st_dev,
            st_ino=stat_now.st_ino,
            observed_mono=read_mono,
            raw_text=text,
            errno_name=None,
            poll_revents=poll_revents,
        )

    def read_cgroup_events_initial(self, handle: CgroupFdHandle) -> CgroupEventRead:
        """Stop öncesi başlangıç `populated 1` okumasını yapar."""
        self._require_authorized(
            "read_cgroup_events_initial", control_group=handle.control_group
        )
        return self._read_cgroup_fd_once(handle)

    def poll_and_read_cgroup_events(
        self,
        handle: CgroupFdHandle,
        *,
        timeout_seconds: float,
    ) -> CgroupEventRead:
        """Stop sonrası açık FD üzerinde `poll(POLLPRI|POLLERR)` + `pread(0)` çalıştırır.

        Yalnızca çekirdekten gerçek `populated 0` okunursa kabul edilir; `ENODEV`, `ENOENT`,
        `EOF`, `POLLHUP` ve `POLLNVAL` durumları fail-closed raporlanır.
        """
        self._require_authorized(
            "poll_and_read_cgroup_events", control_group=handle.control_group
        )
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(timeout_seconds)
            or timeout_seconds <= 0
        ):
            raise DualChannelObserverConfigError(
                f"timeout_seconds pozitif sonlu sayı olmalıdır: {timeout_seconds!r}"
            )

        start_mono = self._syscall_ops.monotonic()
        if not _is_finite_mono(start_mono):
            return CgroupEventRead(
                fd_id=handle.fd_id,
                st_dev=handle.st_dev,
                st_ino=handle.st_ino,
                observed_mono=start_mono,
                errno_name="EIO",
            )
        if (
            not self._fd_open
            or self._active_handle is None
            or handle.fd_id < 0
            or handle.fd_id != self._active_handle.fd_id
        ):
            return CgroupEventRead(
                fd_id=handle.fd_id,
                st_dev=handle.st_dev,
                st_ino=handle.st_ino,
                observed_mono=start_mono,
                errno_name=self._open_errno_name or "EBADF",
            )

        deadline = start_mono + timeout_seconds
        event_mask = POLLPRI_MASK | POLLERR_MASK
        last_read: Optional[CgroupEventRead] = None

        for _ in range(self.config.max_poll_iterations):
            now = self._syscall_ops.monotonic()
            if not _is_finite_mono(now):
                return CgroupEventRead(
                    fd_id=handle.fd_id,
                    st_dev=handle.st_dev,
                    st_ino=handle.st_ino,
                    observed_mono=now,
                    errno_name="EIO",
                )
            remaining = deadline - now
            timeout_ms = max(0, int(math.ceil(remaining * 1000.0)))

            try:
                raw_revents = self._syscall_ops.poll_fd(handle.fd_id, event_mask, timeout_ms)
            except OSError as exc:
                return CgroupEventRead(
                    fd_id=handle.fd_id,
                    st_dev=handle.st_dev,
                    st_ino=handle.st_ino,
                    observed_mono=self._syscall_ops.monotonic(),
                    errno_name=errno_to_canonical_name(exc.errno),
                )

            revents = decode_poll_revents(raw_revents)
            if "POLLHUP" in revents:
                return CgroupEventRead(
                    fd_id=handle.fd_id,
                    st_dev=handle.st_dev,
                    st_ino=handle.st_ino,
                    observed_mono=self._syscall_ops.monotonic(),
                    raw_text=None,
                    errno_name=None,
                    poll_revents=revents,
                )
            if "POLLNVAL" in revents:
                return CgroupEventRead(
                    fd_id=handle.fd_id,
                    st_dev=handle.st_dev,
                    st_ino=handle.st_ino,
                    observed_mono=self._syscall_ops.monotonic(),
                    raw_text=None,
                    errno_name="EBADF",
                    poll_revents=revents,
                )

            read_result = self._read_cgroup_fd_once(handle, poll_revents=revents)
            last_read = read_result

            # FD kimlik uyuşmazlığı veya errno -> derhal fail-closed dön
            if (
                read_result.st_dev != handle.st_dev
                or read_result.st_ino != handle.st_ino
                or read_result.errno_name is not None
            ):
                return read_result

            pop_val = parse_cgroup_populated(read_result.raw_text)
            if pop_val == 0 or pop_val is None:
                return read_result

            # poll zaman aşımına uğradıysa veya süre dolduysa döngüyü sonlandır
            if raw_revents == 0 or self._syscall_ops.monotonic() >= deadline:
                return read_result

        return last_read or self._read_cgroup_fd_once(handle)

    # -------------------------------------------------------------------------
    # Kanal B: systemd --user D-Bus Subscribe + Match + READY + StopUnit
    # -------------------------------------------------------------------------

    def prepare_dbus_observer(self, unit_name: str, invocation_id: str) -> DbusBarrierStatus:
        """`Subscribe`, match kuralları ve listener `READY` bariyerini kurar."""
        self._require_authorized(
            "prepare_dbus_observer",
            unit_name=unit_name,
            invocation_id=invocation_id,
        )
        with self._lock:
            self._dbus_event_buffer.clear()
        self._dbus_prepared = True
        self._dbus_ready = False

        subscribed = False
        match_installed = False
        try:
            self._dbus_transport.register_signal_callback(self._on_dbus_signal)
            self._dbus_transport.subscribe()
            subscribed = True
            self._dbus_transport.install_match_rules(unit_name, invocation_id)
            match_installed = True
            listener_ready = bool(self._dbus_transport.is_listener_ready())
        except Exception as exc:
            return DbusBarrierStatus(
                subscribed=subscribed,
                match_rules_installed=match_installed,
                listener_ready=False,
                ready_mono=None,
                error=f"{type(exc).__name__}:{exc}",
            )

        if not listener_ready:
            return DbusBarrierStatus(
                subscribed=subscribed,
                match_rules_installed=match_installed,
                listener_ready=False,
                ready_mono=None,
                error="LISTENER_NOT_READY",
            )

        ready_mono = self._syscall_ops.monotonic()
        if not _is_finite_mono(ready_mono):
            return DbusBarrierStatus(
                subscribed=subscribed,
                match_rules_installed=match_installed,
                listener_ready=False,
                ready_mono=None,
                error="INVALID_READY_MONO",
            )

        self._dbus_ready = True
        return DbusBarrierStatus(
            subscribed=True,
            match_rules_installed=True,
            listener_ready=True,
            ready_mono=ready_mono,
            error=None,
        )

    def call_stop_unit(self, unit_name: str) -> StopUnitResponse:
        """`StopUnit(unit_name, "replace")` çağrısını yapar ve `called_mono`/`response_mono` kaydeder."""
        self._require_authorized("call_stop_unit", unit_name=unit_name)
        called_mono = self._syscall_ops.monotonic()
        if not self._dbus_ready:
            return StopUnitResponse(
                ok=False,
                called_mono=called_mono,
                response_mono=called_mono,
                error="OBSERVER_NOT_READY",
            )

        try:
            reply = self._dbus_transport.stop_unit(unit_name, mode="replace")
        except Exception as exc:
            response_mono = self._syscall_ops.monotonic()
            return StopUnitResponse(
                ok=False,
                called_mono=called_mono,
                response_mono=response_mono,
                error=f"{type(exc).__name__}:{exc}",
            )

        response_mono = self._syscall_ops.monotonic()
        if not reply.ok:
            return StopUnitResponse(
                ok=False,
                called_mono=called_mono,
                response_mono=response_mono,
                job_id=reply.job_id,
                job_path=reply.job_path,
                error=reply.error or "STOP_UNIT_REJECTED",
            )

        parsed_job_id = parse_systemd_job_path(reply.job_path)
        if parsed_job_id is None:
            return StopUnitResponse(
                ok=False,
                called_mono=called_mono,
                response_mono=response_mono,
                job_id=reply.job_id,
                job_path=reply.job_path,
                error="INVALID_STOP_JOB_PATH",
            )

        if reply.job_id is not None:
            if isinstance(reply.job_id, bool) or not isinstance(reply.job_id, int):
                return StopUnitResponse(
                    ok=False,
                    called_mono=called_mono,
                    response_mono=response_mono,
                    job_path=reply.job_path,
                    error="INVALID_STOP_JOB_ID",
                )
            if reply.job_id != parsed_job_id:
                return StopUnitResponse(
                    ok=False,
                    called_mono=called_mono,
                    response_mono=response_mono,
                    job_id=reply.job_id,
                    job_path=reply.job_path,
                    error="STOP_JOB_ID_PATH_MISMATCH",
                )

        return StopUnitResponse(
            ok=True,
            called_mono=called_mono,
            response_mono=response_mono,
            job_id=parsed_job_id,
            job_path=reply.job_path.strip() if isinstance(reply.job_path, str) else None,
            error=None,
        )

    def _pump_dbus_once(self, unit_name: str, timeout_seconds: float) -> Tuple[int, bool]:
        """Tek seferlik D-Bus olay pompalaması yapar; hata durumunda `EVENT_STREAM_ERROR` kaydeder."""
        try:
            batch = self._dbus_transport.pump_events(max(0.0, timeout_seconds))
        except Exception as exc:
            with self._lock:
                self._dbus_event_buffer.append(
                    DbusEvent(
                        kind=EVENT_STREAM_ERROR,
                        observed_mono=self._syscall_ops.monotonic(),
                        unit_name=unit_name,
                        error=f"{type(exc).__name__}:{exc}",
                    )
                )
            return 0, True

        if not batch:
            return 0, False

        saw_stream_error = False
        for sig in batch:
            self._on_dbus_signal(sig)
            if sig.signal_name == EVENT_STREAM_ERROR:
                saw_stream_error = True
        return len(batch), saw_stream_error

    def _maybe_capture_terminal_snapshot(
        self,
        unit_name: str,
        *,
        remaining_seconds: float,
    ) -> None:
        """S2O-06: Parçalı `PropertiesChanged` durumunda `UnitRemoved` öncesi yetkili `GetAll` snapshot dener.

        Koşullar:
        - `UnitRemoved` henüz görülmemiş olmalıdır.
        - Tamamlanmış tekil `PropertiesChanged` veya `TerminalSnapshot` zaten tamponda yoksa çalışır.
        - Yalnızca en az bir stop-sonrası `JobRemoved` veya `PropertiesChanged` olayı görüldüyse ve
          kalan duvar saati bütçesi pozitifse tek seferlik çağrılır.
        - Hata/yokluk durumunda asla sahte snapshot uydurmaz (fail-closed).
        """
        auth = self.config.authorization
        if auth is None or remaining_seconds <= 0.0:
            return
        with self._lock:
            events = tuple(self._dbus_event_buffer)

        has_activity = False
        for ev in events:
            if ev.unit_name != unit_name:
                continue
            if ev.kind == EVENT_UNIT_REMOVED:
                return
            if ev.kind == EVENT_TERMINAL_SNAPSHOT:
                return
            if ev.kind == EVENT_PROPERTIES_CHANGED:
                has_activity = True
                if (
                    ev.invocation_id == auth.expected_invocation_id
                    and ev.active_state == "inactive"
                    and ev.sub_state == "dead"
                    and ev.result == "success"
                ):
                    return
            elif ev.kind == EVENT_JOB_REMOVED:
                has_activity = True

        if not has_activity:
            return

        try:
            snap = self._dbus_transport.read_terminal_snapshot(
                unit_name,
                auth.expected_invocation_id,
                timeout_seconds=remaining_seconds,
            )
        except Exception:
            return

        if snap is not None:
            self._on_dbus_signal(snap)

    def collect_dbus_events(
        self,
        unit_name: str,
        *,
        timeout_seconds: float,
    ) -> Tuple[DbusEvent, ...]:
        """Tamponlanan ve stop penceresinde gelen tüm D-Bus olaylarını toplar."""
        self._require_authorized("collect_dbus_events", unit_name=unit_name)
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(timeout_seconds)
            or timeout_seconds < 0.0
        ):
            raise DualChannelObserverConfigError(
                f"timeout_seconds negatif olmayan sonlu sayı olmalıdır: {timeout_seconds!r}"
            )

        start_mono = self._syscall_ops.monotonic()
        if not _is_finite_mono(start_mono):
            with self._lock:
                self._dbus_event_buffer.append(
                    DbusEvent(
                        kind=EVENT_STREAM_ERROR,
                        observed_mono=start_mono,
                        unit_name=unit_name,
                        error="INVALID_CLOCK_MONOTONIC",
                    )
                )
                return tuple(self._dbus_event_buffer)

        deadline = start_mono + timeout_seconds

        for _ in range(self.config.max_dbus_pump_iterations):
            now = self._syscall_ops.monotonic()
            if not _is_finite_mono(now):
                with self._lock:
                    self._dbus_event_buffer.append(
                        DbusEvent(
                            kind=EVENT_STREAM_ERROR,
                            observed_mono=now,
                            unit_name=unit_name,
                            error="INVALID_CLOCK_MONOTONIC",
                        )
                    )
                break

            remaining = max(0.0, deadline - now)
            count, saw_stream_error = self._pump_dbus_once(unit_name, remaining)
            if count == 0 or saw_stream_error or remaining <= 0.0 or self._syscall_ops.monotonic() >= deadline:
                break

        with self._lock:
            return tuple(self._dbus_event_buffer)

    def observe_post_stop_channels(
        self,
        handle: CgroupFdHandle,
        unit_name: str,
        *,
        timeout_seconds: float,
    ) -> Tuple[CgroupEventRead, Tuple[DbusEvent, ...]]:
        """Tek birleşik duvar saati bütçesi (`timeout_seconds`) içinde cgroup ve D-Bus olaylarını birlikte izler.

        S2O-04:
        - Seri `window + window` (ör. 6s + 6s = 12s) beklemesini engeller; tek toplam
          `CLOCK_MONOTONIC` deadline (`start_mono + timeout_seconds`) uygulanır.
        - `poll_fd` çağrıları `poll_slice_seconds` dilimleriyle sınırlanır ve öncesinde/arasında
          non-blocking D-Bus pompalaması (`pump_events(0.0)`) yapılır; ayrıca asenkron callback
          üzerinden gelen sinyaller iş parçacığı güvenli (`self._lock`) biçimde tamponlanır.
        """
        self._require_authorized(
            "observe_post_stop_channels",
            unit_name=unit_name,
            control_group=handle.control_group,
        )
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(timeout_seconds)
            or timeout_seconds <= 0.0
        ):
            raise DualChannelObserverConfigError(
                f"timeout_seconds pozitif sonlu sayı olmalıdır: {timeout_seconds!r}"
            )

        start_mono = self._syscall_ops.monotonic()
        if not _is_finite_mono(start_mono):
            with self._lock:
                self._dbus_event_buffer.append(
                    DbusEvent(
                        kind=EVENT_STREAM_ERROR,
                        observed_mono=start_mono,
                        unit_name=unit_name,
                        error="INVALID_CLOCK_MONOTONIC",
                    )
                )
                dbus_snap = tuple(self._dbus_event_buffer)
            return (
                CgroupEventRead(
                    fd_id=handle.fd_id,
                    st_dev=handle.st_dev,
                    st_ino=handle.st_ino,
                    observed_mono=start_mono,
                    errno_name="EIO",
                ),
                dbus_snap,
            )

        deadline = start_mono + timeout_seconds
        if (
            not self._fd_open
            or self._active_handle is None
            or handle.fd_id < 0
            or handle.fd_id != self._active_handle.fd_id
        ):
            self._pump_dbus_once(unit_name, 0.0)
            with self._lock:
                dbus_snap = tuple(self._dbus_event_buffer)
            return (
                CgroupEventRead(
                    fd_id=handle.fd_id,
                    st_dev=handle.st_dev,
                    st_ino=handle.st_ino,
                    observed_mono=start_mono,
                    errno_name=self._open_errno_name or "EBADF",
                ),
                dbus_snap,
            )

        event_mask = POLLPRI_MASK | POLLERR_MASK
        cgroup_done = False
        last_cg_read: Optional[CgroupEventRead] = None
        dbus_stream_failed = False
        poll_iters = 0
        dbus_iters = 0

        # 1. İlk cgroup poll öncesi tamponlanmış/anlık D-Bus sinyallerini hemen boşalt
        _, stream_err = self._pump_dbus_once(unit_name, 0.0)
        dbus_iters += 1
        if stream_err:
            dbus_stream_failed = True

        # 2. Tek duvar saati deadline'ı içinde kısa dilimli cgroup poll + dönüşümlü D-Bus pompası
        while not cgroup_done and poll_iters < self.config.max_poll_iterations:
            now = self._syscall_ops.monotonic()
            if not _is_finite_mono(now):
                with self._lock:
                    self._dbus_event_buffer.append(
                        DbusEvent(
                            kind=EVENT_STREAM_ERROR,
                            observed_mono=now,
                            unit_name=unit_name,
                            error="INVALID_CLOCK_MONOTONIC",
                        )
                    )
                    dbus_snap = tuple(self._dbus_event_buffer)
                return (
                    CgroupEventRead(
                        fd_id=handle.fd_id,
                        st_dev=handle.st_dev,
                        st_ino=handle.st_ino,
                        observed_mono=now,
                        errno_name="EIO",
                    ),
                    dbus_snap,
                )

            remaining = deadline - now
            if remaining <= 0.0:
                break

            slice_sec = min(remaining, self.config.poll_slice_seconds)
            timeout_ms = max(0, int(math.ceil(slice_sec * 1000.0)))

            try:
                raw_revents = self._syscall_ops.poll_fd(handle.fd_id, event_mask, timeout_ms)
            except OSError as exc:
                last_cg_read = CgroupEventRead(
                    fd_id=handle.fd_id,
                    st_dev=handle.st_dev,
                    st_ino=handle.st_ino,
                    observed_mono=self._syscall_ops.monotonic(),
                    errno_name=errno_to_canonical_name(exc.errno),
                )
                cgroup_done = True
                break
            poll_iters += 1

            revents = decode_poll_revents(raw_revents)
            if "POLLHUP" in revents:
                last_cg_read = CgroupEventRead(
                    fd_id=handle.fd_id,
                    st_dev=handle.st_dev,
                    st_ino=handle.st_ino,
                    observed_mono=self._syscall_ops.monotonic(),
                    raw_text=None,
                    errno_name=None,
                    poll_revents=revents,
                )
                cgroup_done = True
                break
            if "POLLNVAL" in revents:
                last_cg_read = CgroupEventRead(
                    fd_id=handle.fd_id,
                    st_dev=handle.st_dev,
                    st_ino=handle.st_ino,
                    observed_mono=self._syscall_ops.monotonic(),
                    raw_text=None,
                    errno_name="EBADF",
                    poll_revents=revents,
                )
                cgroup_done = True
                break

            if raw_revents != 0:
                read_result = self._read_cgroup_fd_once(handle, poll_revents=revents)
                last_cg_read = read_result
                if (
                    read_result.st_dev != handle.st_dev
                    or read_result.st_ino != handle.st_ino
                    or read_result.errno_name is not None
                ):
                    cgroup_done = True
                    break
                pop_val = parse_cgroup_populated(read_result.raw_text)
                if pop_val == 0 or pop_val is None:
                    cgroup_done = True
                    break

            if not dbus_stream_failed and dbus_iters < self.config.max_dbus_pump_iterations:
                _, stream_err = self._pump_dbus_once(unit_name, 0.0)
                dbus_iters += 1
                if stream_err:
                    dbus_stream_failed = True

        if last_cg_read is None:
            last_cg_read = self._read_cgroup_fd_once(handle)

        # 3. Kalan AYNI duvar saati bütçesi içinde D-Bus son tahliyesi (asla yeni 6s bütçe açılmaz)
        while not dbus_stream_failed and dbus_iters < self.config.max_dbus_pump_iterations:
            now = self._syscall_ops.monotonic()
            if not _is_finite_mono(now):
                with self._lock:
                    self._dbus_event_buffer.append(
                        DbusEvent(
                            kind=EVENT_STREAM_ERROR,
                            observed_mono=now,
                            unit_name=unit_name,
                            error="INVALID_CLOCK_MONOTONIC",
                        )
                    )
                break

            remaining = max(0.0, deadline - now)
            pump_slice = min(remaining, self.config.poll_slice_seconds) if remaining > 0.0 else 0.0
            count, stream_err = self._pump_dbus_once(unit_name, pump_slice)
            dbus_iters += 1
            if stream_err or count == 0 or remaining <= 0.0:
                break

        # 4. S2O-06: Parçalı PropertiesChanged varsa UnitRemoved öncesi kalan bütçede yetkili snapshot dene
        if not dbus_stream_failed:
            now_snap = self._syscall_ops.monotonic()
            if _is_finite_mono(now_snap):
                rem_snap = max(0.0, deadline - now_snap)
                if rem_snap > 0.0:
                    self._maybe_capture_terminal_snapshot(unit_name, remaining_seconds=rem_snap)

        with self._lock:
            dbus_snap = tuple(self._dbus_event_buffer)
        return last_cg_read, dbus_snap

    # -------------------------------------------------------------------------
    # Kanal C: /proc/<pid>/stat Süreç Kimliği Yoklaması
    # -------------------------------------------------------------------------

    def probe_leader_proc(self, pid: int) -> LeaderProcProbe:
        """`/proc/<pid>/stat` üzerinden PID, PGID, SID ve `starttime` kimliğini doğrular."""
        self._require_authorized("probe_leader_proc", pid=pid)
        stat_path = f"{self.config.proc_root}/{pid}/stat"
        try:
            raw_text = self._syscall_ops.read_proc_stat(stat_path, PROC_STAT_MAX_READ_BYTES)
        except (FileNotFoundError, ProcessLookupError):
            return LeaderProcProbe(pid=pid, exists=False)
        except OSError as exc:
            if exc.errno in (errno.ENOENT, errno.ESRCH):
                return LeaderProcProbe(pid=pid, exists=False)
            return LeaderProcProbe(
                pid=pid,
                exists=None,
                probe_error=f"PROC_STAT_OSERROR:{errno_to_canonical_name(exc.errno)}",
            )
        except UnicodeDecodeError:
            return LeaderProcProbe(
                pid=pid,
                exists=None,
                probe_error="PROC_STAT_DECODE_ERROR",
            )

        return parse_proc_stat(raw_text, expected_pid=pid)

    # -------------------------------------------------------------------------
    # Kaynak Temizliği (Idempotent)
    # -------------------------------------------------------------------------

    def close_observers(self, handle: Optional[CgroupFdHandle]) -> None:
        """Açık `cgroup.events` FD'sini ve D-Bus taşımacısını idempotent biçimde kapatır."""
        if not self._fd_open and not self._dbus_prepared:
            self._require_authorized("close_observers")

        if self._fd_open and self._active_handle is not None and self._active_handle.fd_id >= 0:
            fd_to_close = self._active_handle.fd_id
            self._fd_open = False
            try:
                self._syscall_ops.close(fd_to_close)
            except Exception as exc:
                self._close_errors.append(f"fd_close:{type(exc).__name__}:{exc}")

        self._active_handle = None
        self._open_errno_name = None

        if self._dbus_prepared:
            self._dbus_prepared = False
            self._dbus_ready = False
            try:
                self._dbus_transport.close()
            except Exception as exc:
                self._close_errors.append(f"dbus_close:{type(exc).__name__}:{exc}")


def build_host_adapter_boundary_summary() -> Dict[str, Any]:
    """Linux host adaptörünün kanıt sınırlarını ve kapalı kapılarını dürüstçe özetler."""
    return {
        "adapter_status": HOST_ADAPTER_STATUS,
        "dbus_transport_status": DBUS_TRANSPORT_STATUS,
        "host_test_readiness_status": HOST_TEST_READINESS_STATUS,
        "full_status": FULL_STATUS_BANNER,
        "feature_enabled_by_default": FEATURE_ENABLED_DEFAULT,
        "allow_real_os_calls_by_default": ALLOW_REAL_OS_CALLS_DEFAULT,
        "configured_rlimit_as_mib": DEFAULT_RLIMIT_AS_MIB,
        "blocked_candidate_mib": BLOCKED_CANDIDATE_1152_MIB,
        "canonical_problem_sha256": CANONICAL_PROBLEM_SHA256,
        "real_os_dual_channel_status": REAL_OS_DUAL_CHANNEL_STATUS,
        "stage1a_real_host_status": STAGE1A_REAL_HOST_STATUS,
        "real_hard_kill_cleanup_status": REAL_HARD_KILL_CLEANUP_STATUS,
        "enforcement_status": ENFORCEMENT_STATUS,
        "evidence_provenance": EVIDENCE_PROVENANCE_MOCK,
        "optional_dbus_dependencies": check_optional_dbus_dependencies(),
        "blockers": (
            "TRANSPORT_NOT_IMPLEMENTED: Gerçek systemd --user D-Bus Subscribe/signal/StopUnit "
            "taşıyıcısı bu PR'da uygulanmamıştır; bir sonraki gerçek Aşama 1A koşusu bu PR ile "
            "uçtan uca yürütülemez (HOST_TEST_BLOCKED).",
        ),
        "gates_kept_closed": (
            "TRANSPORT_NOT_IMPLEMENTED",
            "HOST_TEST_BLOCKED",
            "NO_REAL_RUN",
            "NO_SYSTEMD_RUN",
            "NO_OS_SIGNAL",
            "NO_STAGE_1B",
            "NO_REAL_SOLVER",
            "512_MIB_UNCHANGED",
            "1152_BLOCKED",
            "108_RUN_NO_GO",
            "NEW_HUMAN_APPROVAL_REQUIRED",
        ),
    }
