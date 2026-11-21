"""P6/S5/S2-n: cgroup.events FD ve systemd D-Bus olaylarını birleştiren pasif gözlem modülü (NO_REAL_RUN).

Bu modül, Issue #219 Aşama 1A gerçek host gözleminde (#7023573111) ortaya çıkan
erken `systemd 249` transient unit unload / cgroup leaf GC yarışını
(`CGROUP_LEAF_GC_GONE`) ele almak için **varsayılan olarak pasif (inert / feature-gated)**
çift-kanallı fail-closed gözlem korelasyon sözleşmesini ve saf bellek durum
makinesini tanımlar.

DEĞİŞTİRİLEMEZ GÜVENLİK VE KANIT SINIRLARI (Issue #219 #7024117180):
- NO_REAL_RUN / NO_SYSTEMD_RUN / NO_DBUS / NO_CGROUP_OPEN / NO_OS_SIGNAL:
  Gerçek systemd servisi, D-Bus bağlantısı, cgroup FD açma/poll, alt süreç
  veya OS sinyali çalıştırılmaz. Varsayılan durum `enabled=False` ve varsayılan
  backend `InertDualChannelBackend`'dir.
- Açık FD silinmiş cgroup leaf dizinini yaşatmayabilir; `ENOENT`, `ENODEV`,
  `EOF` ve `POLLHUP` durumları asla `populated 0` yerine geçirilmez (fail-closed).
- `(st_dev, st_ino)` yalnızca FD tanımlayıcısıdır; tek başına güncel cgroup
  sahipliği kanıtı değildir.
- `CLOCK_MONOTONIC` olayların gözlemlendiği zamanı ölçer, çekirdek olayının
  kesin üretim zamanı değildir; `t_pop0 >= t_stop_call` tek başına nedensellik
  garantisi değildir.
- `JobRemoved` olayı `StopUnit` cevabından önce tampona düşebilir; korelatör
  önceden tamponlanmış olayları `stop_job_id` / `job_path` ile eşleştirir.
- `PropertiesChanged` içinde `InvocationID` veya terminal alanların her zaman
  bulunacağı varsayılmaz; `UnitRemoved` öncesinde kimlik ve terminal durum
  kanıtlanamazsa fail-closed STOP uygulanır.
- Mevcut üretim kodu (`qit_solver/http_execution.py`), `RLIMIT_AS=512 MiB`,
  `1152_BLOCKED`, `108_RUN_NO_GO` ve kanonik problem SHA-256 değiştirilmez.
- Saf mock test sonuçları `MOCK_ONLY_AGENT_REPORTED / CI_UNVERIFIED` etiketlidir;
  gerçek Linux / systemd OS kanıtı değildir.
"""
from __future__ import annotations

import abc
from dataclasses import dataclass
import math
import re
import time
from typing import Any, Dict, Optional, Sequence, Tuple

# =============================================================================
# Kanonik Sabitler ve Dürüst Kanıt Sınırları
# =============================================================================

DEFAULT_RLIMIT_AS_MIB = 512
BLOCKED_CANDIDATE_1152_MIB = 1152
CANONICAL_PROBLEM_SHA256 = (
    "db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1"
)
FEATURE_ENABLED_DEFAULT = False

REAL_OS_DUAL_CHANNEL_STATUS = "UNVERIFIED"
STAGE1A_REAL_HOST_STATUS = "STAGE1A_NOT_PASSED"
REAL_HARD_KILL_CLEANUP_STATUS = "HARD_KILL_CLEANUP_UNVERIFIED"
ENFORCEMENT_STATUS = "ENFORCEMENT_NOT_PROVEN"
EVIDENCE_PROVENANCE_MOCK = "MOCK_ONLY_AGENT_REPORTED / CI_UNVERIFIED"

OUTCOME_CLEANUP_VERIFIED_MOCK = "CLEANUP_VERIFIED_MOCK"
OUTCOME_STOPPED_FAIL_CLOSED = "STOPPED_FAIL_CLOSED"
OUTCOME_INERT_BLOCKED = "INERT_BLOCKED"

# Fail-closed STOP neden kodları
REASON_NONE = "NONE"
REASON_FEATURE_DISABLED = "FEATURE_DISABLED_INERT"
REASON_INVALID_CONTROL_GROUP_PATH = "INVALID_CONTROL_GROUP_PATH"
REASON_OBSERVER_NOT_READY = "ABORT_OBSERVER_NOT_READY"
REASON_PRE_STOP_NOT_POPULATED = "PRE_STOP_NOT_POPULATED"
REASON_FD_IDENTITY_MISMATCH = "FD_IDENTITY_MISMATCH_STOP"
REASON_PID_REUSED_ABORT = "PID_REUSED_ABORT"
REASON_IDENTITY_MISMATCH_ABORT = "IDENTITY_MISMATCH_ABORT"
REASON_IDENTITY_PROBE_INCOMPLETE = "IDENTITY_PROBE_INCOMPLETE"
REASON_STOP_CALL_FAILED = "STOP_UNIT_CALL_FAILED"
REASON_CLEANUP_INDETERMINATE_UNKNOWN = "CLEANUP_INDETERMINATE_UNKNOWN"
REASON_RESIDUAL_DESCENDANTS_ALIVE = "RESIDUAL_DESCENDANTS_ALIVE"
REASON_LEADER_ALIVE_GROUP_EMPTY = "LEADER_ALIVE_GROUP_EMPTY_CONFLICT"
REASON_STOP_JOB_UNVERIFIED = "STOP_JOB_UNVERIFIED"
REASON_TERMINAL_STATE_CONFLICT = "TERMINAL_STATE_CONFLICT"
REASON_EARLY_GC_UNVERIFIED = "EARLY_GC_UNVERIFIED"
REASON_OBSERVER_STREAM_INCOMPLETE = "OBSERVER_STREAM_INCOMPLETE"
REASON_EARLY_EXIT_OR_TIMELINE_CONFLICT = "EARLY_EXIT_OR_TIMELINE_CONFLICT"

# D-Bus olay türleri
EVENT_PROPERTIES_CHANGED = "PropertiesChanged"
EVENT_TERMINAL_SNAPSHOT = "TerminalSnapshot"
EVENT_JOB_REMOVED = "JobRemoved"
EVENT_UNIT_REMOVED = "UnitRemoved"
EVENT_STREAM_ERROR = "StreamError"

# Fail-closed FD okuma hata adları
FAIL_CLOSED_FD_ERRNOS = frozenset({"ENOENT", "ENODEV", "EOF", "POLLHUP", "EBADF", "EIO"})


# =============================================================================
# İstisnalar
# =============================================================================

class DualChannelObserverError(Exception):
    """Çift-kanallı gözlem modülü temel istisnası."""


class DualChannelObserverBlockedError(DualChannelObserverError):
    """Pasif (inert) mod veya NO_REAL_RUN sınırı nedeniyle işlem engellendiğinde fırlatılır."""


class DualChannelObserverConfigError(DualChannelObserverError):
    """Geçersiz veya güvenlik sınırlarını ihlal eden yapılandırma."""


# =============================================================================
# Yardımcı Doğrulayıcılar
# =============================================================================

def _require_positive_finite(name: str, value: float, *, max_value: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DualChannelObserverConfigError(f"{name} sayısal olmalıdır: {value!r}")
    if not math.isfinite(value) or value <= 0 or value > max_value:
        raise DualChannelObserverConfigError(
            f"{name} (0, {max_value}] aralığında sonlu bir sayı olmalıdır: {value!r}"
        )


def _is_finite_mono(value: Any) -> bool:
    """`CLOCK_MONOTONIC` zaman damgasının bool olmayan, sonlu ve negatif olmayan sayı olduğunu doğrular."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value) and value >= 0.0


def parse_cgroup_populated(raw_text: Optional[str]) -> Optional[int]:
    """`cgroup.events` ham metninden yalnızca açık `populated 0` veya `populated 1` değerini okur.

    Eksik, boş veya belirsiz metinlerde `None` döner; asla varsayım yapmaz.
    """
    if not isinstance(raw_text, str) or not raw_text.strip():
        return None
    found: Optional[int] = None
    for line in raw_text.splitlines():
        parts = line.strip().split()
        if len(parts) == 2 and parts[0] == "populated":
            if parts[1] in ("0", "1"):
                val = int(parts[1])
                if found is not None and found != val:
                    return None
                found = val
            else:
                return None
    return found


def is_valid_user_cgroup_path(control_group: str, uid: int) -> bool:
    """`ControlGroup` yolunun ilgili kullanıcının systemd user hiyerarşisinde olduğunu doğrular."""
    if not isinstance(control_group, str) or isinstance(uid, bool) or not isinstance(uid, int) or uid < 0:
        return False
    pattern = rf"^/user\.slice/user-{uid}\.slice/user@{uid}\.service/.+$"
    return bool(re.match(pattern, control_group)) and ".." not in control_group


# =============================================================================
# Veri Sözleşmeleri (Immutable Dataclasses)
# =============================================================================

@dataclass(frozen=True)
class DualChannelObserverConfig:
    """Varsayılan olarak pasif (inert) çift-kanallı gözlem yapılandırması."""

    enabled: bool = FEATURE_ENABLED_DEFAULT
    stop_timeout_seconds: float = 5.0
    confirm_grace_seconds: float = 1.0
    rlimit_as_mib: int = DEFAULT_RLIMIT_AS_MIB
    canonical_problem_sha256: str = CANONICAL_PROBLEM_SHA256

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise DualChannelObserverConfigError("enabled bir bool olmalıdır.")
        _require_positive_finite("stop_timeout_seconds", self.stop_timeout_seconds, max_value=30.0)
        _require_positive_finite("confirm_grace_seconds", self.confirm_grace_seconds, max_value=10.0)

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


@dataclass(frozen=True)
class UnitOwnershipLock:
    """Stop öncesi kilitlenen tekil transient unit ve lider süreç sahiplik kaydı."""

    unit_name: str
    invocation_id: str
    control_group: str
    uid: int
    leader_pid: int
    leader_pgid: int
    leader_session_id: int
    leader_start_time_ticks: int

    def __post_init__(self) -> None:
        if not isinstance(self.unit_name, str) or not self.unit_name.strip():
            raise DualChannelObserverConfigError("unit_name boş olamaz.")
        if not isinstance(self.invocation_id, str) or not self.invocation_id.strip():
            raise DualChannelObserverConfigError("invocation_id boş olamaz.")
        if not isinstance(self.control_group, str) or not self.control_group.strip():
            raise DualChannelObserverConfigError("control_group boş olamaz.")
        for fname in ("leader_pid", "leader_pgid", "leader_session_id"):
            val = getattr(self, fname)
            if isinstance(val, bool) or not isinstance(val, int) or val <= 0:
                raise DualChannelObserverConfigError(f"{fname} pozitif tamsayı olmalıdır: {val!r}")
        if (
            isinstance(self.leader_start_time_ticks, bool)
            or not isinstance(self.leader_start_time_ticks, int)
            or self.leader_start_time_ticks < 0
        ):
            raise DualChannelObserverConfigError("leader_start_time_ticks negatif olamaz.")
        if isinstance(self.uid, bool) or not isinstance(self.uid, int) or self.uid < 0:
            raise DualChannelObserverConfigError("uid negatif olmayan tamsayı olmalıdır.")


@dataclass(frozen=True)
class CgroupFdHandle:
    """Stop öncesi açılan `cgroup.events` dosya tanımlayıcısı kaydı.

    Not: `(st_dev, st_ino)` yalnızca açık FD'nin çekirdek inode kimliğidir;
    tek başına güncel cgroup sahipliği kanıtı değildir.
    """

    fd_id: int
    st_dev: int
    st_ino: int
    control_group: str


@dataclass(frozen=True)
class CgroupEventRead:
    """`cgroup.events` FD'si üzerinden yapılan tekil okuma sonucu."""

    fd_id: int
    st_dev: int
    st_ino: int
    observed_mono: float
    raw_text: Optional[str] = None
    errno_name: Optional[str] = None
    poll_revents: Tuple[str, ...] = ()


@dataclass(frozen=True)
class DbusBarrierStatus:
    """Stop öncesi D-Bus abonelik, match kuralı ve dinleyici READY bariyeri durumu."""

    subscribed: bool
    match_rules_installed: bool
    listener_ready: bool
    ready_mono: Optional[float] = None
    error: Optional[str] = None

    def is_ready(self) -> bool:
        return (
            self.subscribed is True
            and self.match_rules_installed is True
            and self.listener_ready is True
            and self.error is None
            and _is_finite_mono(self.ready_mono)
        )


@dataclass(frozen=True)
class DbusEvent:
    """Zaman damgalı (gözlem `CLOCK_MONOTONIC`) D-Bus olay kaydı."""

    kind: str
    observed_mono: float
    unit_name: str = ""
    invocation_id: Optional[str] = None
    active_state: Optional[str] = None
    sub_state: Optional[str] = None
    result: Optional[str] = None
    job_id: Optional[int] = None
    job_path: Optional[str] = None
    job_result: Optional[str] = None
    error: Optional[str] = None
    snapshot_invocation_id_post: Optional[str] = None


@dataclass(frozen=True)
class StopUnitResponse:
    """`StopUnit(unit_name, "replace")` D-Bus çağrısının dönüş kaydı.

    - `called_mono`: `StopUnit` çağrısının başlatıldığı `CLOCK_MONOTONIC` zamanı.
    - `response_mono`: `StopUnit` dönüş cevabının alındığı `CLOCK_MONOTONIC` zamanı
      (`>= called_mono`). Verildiğinde `called_mono <= t < response_mono` aralığındaki
      `JobRemoved` olayları meşru tamponlanmış olay olarak kabul edilir; `called_mono`
      öncesi olaylar eski kabul edilip reddedilir.
    """

    ok: bool
    called_mono: float
    job_id: Optional[int] = None
    job_path: Optional[str] = None
    error: Optional[str] = None
    response_mono: Optional[float] = None


@dataclass(frozen=True)
class LeaderProcProbe:
    """`/proc/<pid>/stat` lider süreç kimlik yoklama sonucu."""

    pid: int
    exists: Optional[bool]
    observed_start_time_ticks: Optional[int] = None
    observed_pgid: Optional[int] = None
    observed_session_id: Optional[int] = None
    probe_error: Optional[str] = None


@dataclass(frozen=True)
class DualChannelObservationReport:
    """Çift-kanallı (cgroup.events FD + D-Bus + /proc) korelasyon raporu."""

    outcome: str
    stop_required: bool
    reason: str
    stop_called: bool
    pre_stop_populated_one: bool
    populated_zero_observed: bool
    job_removed_done_observed: bool
    buffered_job_removed_matched: bool
    terminal_state_verified: bool
    invocation_id_verified: bool
    leader_absent_verified: bool
    unit_removed_observed: bool
    populated_zero_observed_mono: Optional[float] = None
    stop_called_mono: Optional[float] = None
    stop_response_mono: Optional[float] = None
    job_removed_observed_mono: Optional[float] = None
    unit_removed_observed_mono: Optional[float] = None
    configured_rlimit_as_mib: int = DEFAULT_RLIMIT_AS_MIB
    real_os_dual_channel_status: str = REAL_OS_DUAL_CHANNEL_STATUS
    stage1a_real_host_status: str = STAGE1A_REAL_HOST_STATUS
    real_hard_kill_cleanup_status: str = REAL_HARD_KILL_CLEANUP_STATUS
    enforcement_status: str = ENFORCEMENT_STATUS
    evidence_provenance: str = EVIDENCE_PROVENANCE_MOCK


# =============================================================================
# Backend Soyutlaması ve Varsayılan Pasif (Inert) Backend
# =============================================================================

class DualChannelBackend(abc.ABC):
    """Çift-kanallı gözlem için soyut backend (gerçek OS erişimi bu modülde uygulanmaz)."""

    @abc.abstractmethod
    def open_cgroup_events_fd(self, control_group: str) -> CgroupFdHandle:
        """Stop öncesi `cgroup.events` FD'sini salt-okunur açar."""

    @abc.abstractmethod
    def read_cgroup_events_initial(self, handle: CgroupFdHandle) -> CgroupEventRead:
        """Stop öncesi başlangıç `populated 1` doğrulamasını okur."""

    @abc.abstractmethod
    def prepare_dbus_observer(self, unit_name: str, invocation_id: str) -> DbusBarrierStatus:
        """`Subscribe`, match kuralları ve listener `READY` bariyerini kurar."""

    @abc.abstractmethod
    def probe_leader_proc(self, pid: int) -> LeaderProcProbe:
        """Lider sürecin `/proc/<pid>/stat` kimliğini yoklar."""

    @abc.abstractmethod
    def call_stop_unit(self, unit_name: str) -> StopUnitResponse:
        """`StopUnit` çağrısını yapar ve dönen `job_id` / `job_path` bilgisini verir."""

    @abc.abstractmethod
    def poll_and_read_cgroup_events(
        self,
        handle: CgroupFdHandle,
        *,
        timeout_seconds: float,
    ) -> CgroupEventRead:
        """Stop sonrası açık FD üzerinde `poll(POLLPRI|POLLERR)` + `pread(0)` sonucunu verir."""

    @abc.abstractmethod
    def collect_dbus_events(
        self,
        unit_name: str,
        *,
        timeout_seconds: float,
    ) -> Tuple[DbusEvent, ...]:
        """`READY` bariyerinden itibaren tamponlanan ve stop sırasında gelen D-Bus olaylarını döndürür."""

    def observe_post_stop_channels(
        self,
        handle: CgroupFdHandle,
        unit_name: str,
        *,
        timeout_seconds: float,
    ) -> Tuple[CgroupEventRead, Tuple[DbusEvent, ...]]:
        """Tek birleşik duvar saati bütçesi (`timeout_seconds`) içinde cgroup ve D-Bus olaylarını toplar.

        S2O-04: Seri `window + window` (ör. 6s + 6s = 12s) beklemesini engellemek için
        tek toplam duvar saati deadline'ı uygular. Host adaptörü alt sınıfları bu metodu
        dönüşümlü / eşzamanlı tek-pencere gözlem döngüsüyle geçersiz kılar.
        """
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(timeout_seconds)
            or timeout_seconds <= 0
        ):
            raise DualChannelObserverConfigError(
                f"timeout_seconds pozitif sonlu sayı olmalıdır: {timeout_seconds!r}"
            )
        deadline = time.monotonic() + timeout_seconds
        post_cg_read = self.poll_and_read_cgroup_events(
            handle,
            timeout_seconds=timeout_seconds,
        )
        remaining = max(0.0, deadline - time.monotonic())
        dbus_events = self.collect_dbus_events(
            unit_name,
            timeout_seconds=remaining,
        )
        return post_cg_read, dbus_events

    @abc.abstractmethod
    def close_observers(self, handle: Optional[CgroupFdHandle]) -> None:
        """Açık gözlemci kaynaklarını serbest bırakır."""


class InertDualChannelBackend(DualChannelBackend):
    """Varsayılan eylemsiz backend; her çağrıda fail-closed engelleme fırlatır."""

    def _block(self, op: str) -> Any:
        raise DualChannelObserverBlockedError(
            f"{REASON_FEATURE_DISABLED}: InertDualChannelBackend '{op}' işlemini engelledi "
            "(NO_REAL_RUN / NO_SYSTEMD / NO_DBUS / NO_CGROUP_OPEN)."
        )

    def open_cgroup_events_fd(self, control_group: str) -> CgroupFdHandle:
        return self._block("open_cgroup_events_fd")

    def read_cgroup_events_initial(self, handle: CgroupFdHandle) -> CgroupEventRead:
        return self._block("read_cgroup_events_initial")

    def prepare_dbus_observer(self, unit_name: str, invocation_id: str) -> DbusBarrierStatus:
        return self._block("prepare_dbus_observer")

    def probe_leader_proc(self, pid: int) -> LeaderProcProbe:
        return self._block("probe_leader_proc")

    def call_stop_unit(self, unit_name: str) -> StopUnitResponse:
        return self._block("call_stop_unit")

    def poll_and_read_cgroup_events(
        self,
        handle: CgroupFdHandle,
        *,
        timeout_seconds: float,
    ) -> CgroupEventRead:
        return self._block("poll_and_read_cgroup_events")

    def collect_dbus_events(
        self,
        unit_name: str,
        *,
        timeout_seconds: float,
    ) -> Tuple[DbusEvent, ...]:
        return self._block("collect_dbus_events")

    def observe_post_stop_channels(
        self,
        handle: CgroupFdHandle,
        unit_name: str,
        *,
        timeout_seconds: float,
    ) -> Tuple[CgroupEventRead, Tuple[DbusEvent, ...]]:
        return self._block("observe_post_stop_channels")

    def close_observers(self, handle: Optional[CgroupFdHandle]) -> None:
        self._block("close_observers")


def build_honest_boundary_summary() -> Dict[str, Any]:
    """Bu modülün kanıt sınırlarını ve kapalı kalan kapıları dürüstçe özetler."""
    return {
        "feature_enabled_by_default": FEATURE_ENABLED_DEFAULT,
        "configured_rlimit_as_mib": DEFAULT_RLIMIT_AS_MIB,
        "blocked_candidate_mib": BLOCKED_CANDIDATE_1152_MIB,
        "canonical_problem_sha256": CANONICAL_PROBLEM_SHA256,
        "real_os_dual_channel_status": REAL_OS_DUAL_CHANNEL_STATUS,
        "stage1a_real_host_status": STAGE1A_REAL_HOST_STATUS,
        "real_hard_kill_cleanup_status": REAL_HARD_KILL_CLEANUP_STATUS,
        "enforcement_status": ENFORCEMENT_STATUS,
        "evidence_provenance": EVIDENCE_PROVENANCE_MOCK,
        "unverified_in_real_os": (
            "Açık cgroup.events FD üzerinde poll(POLLPRI|POLLERR)+pread davranışının "
            "systemd 249 leaf rmdir öncesinde populated 0 yakalaması",
            "systemd --user D-Bus Subscribe/JobRemoved/PropertiesChanged/UnitRemoved "
            "zamanlama ve tamponlama davranışı",
            "Gerçek parent SIGKILL altında ayrılmış oturumdaki torun süreç temizliği (Aşama 1B)",
            "Gerçek bellek OOM enforcement davranışı",
        ),
        "gates_kept_closed": (
            "NO_REAL_RUN",
            "NO_SYSTEMD_RUN",
            "NO_DBUS",
            "NO_CGROUP_OPEN",
            "NO_OS_SIGNAL",
            "NO_STAGE_1B",
            "NO_REAL_SOLVER",
            "512_MIB_UNCHANGED",
            "1152_BLOCKED",
            "108_RUN_NO_GO",
            "NEW_HUMAN_APPROVAL_REQUIRED",
        ),
    }


# =============================================================================
# Çift-Kanallı Fail-Closed Gözlem Korelatörü
# =============================================================================

class DualChannelCleanupObserver:
    """`cgroup.events` FD + `systemd --user` D-Bus + `/proc` korelasyon durum makinesi.

    Varsayılan yapılandırma `enabled=False` ve backend `InertDualChannelBackend`'dir.
    Tüm çelişki, eksik kanıt, erken GC (`ENOENT`/`ENODEV`/`EOF`/`POLLHUP`),
    kimlik uyuşmazlığı ve bariyer hatalarında fail-closed `STOPPED_FAIL_CLOSED` döner.
    """

    def __init__(
        self,
        config: Optional[DualChannelObserverConfig] = None,
        *,
        backend: Optional[DualChannelBackend] = None,
    ) -> None:
        self.config = config if config is not None else DualChannelObserverConfig()
        self.backend = backend if backend is not None else InertDualChannelBackend()

    def _ensure_enabled(self) -> None:
        if not self.config.enabled:
            raise DualChannelObserverBlockedError(
                f"{REASON_FEATURE_DISABLED}: DualChannelCleanupObserver varsayılan olarak "
                "pasiftir (enabled=False). NO_REAL_RUN sınırı korunur."
            )

    def _fail(
        self,
        reason: str,
        *,
        stop_called: bool = False,
        pre_stop_populated_one: bool = False,
        populated_zero_observed: bool = False,
        job_removed_done_observed: bool = False,
        buffered_job_removed_matched: bool = False,
        terminal_state_verified: bool = False,
        invocation_id_verified: bool = False,
        leader_absent_verified: bool = False,
        unit_removed_observed: bool = False,
        populated_zero_observed_mono: Optional[float] = None,
        stop_called_mono: Optional[float] = None,
        stop_response_mono: Optional[float] = None,
        job_removed_observed_mono: Optional[float] = None,
        unit_removed_observed_mono: Optional[float] = None,
    ) -> DualChannelObservationReport:
        return DualChannelObservationReport(
            outcome=OUTCOME_STOPPED_FAIL_CLOSED,
            stop_required=True,
            reason=reason,
            stop_called=stop_called,
            pre_stop_populated_one=pre_stop_populated_one,
            populated_zero_observed=populated_zero_observed,
            job_removed_done_observed=job_removed_done_observed,
            buffered_job_removed_matched=buffered_job_removed_matched,
            terminal_state_verified=terminal_state_verified,
            invocation_id_verified=invocation_id_verified,
            leader_absent_verified=leader_absent_verified,
            unit_removed_observed=unit_removed_observed,
            populated_zero_observed_mono=populated_zero_observed_mono,
            stop_called_mono=stop_called_mono,
            stop_response_mono=stop_response_mono,
            job_removed_observed_mono=job_removed_observed_mono,
            unit_removed_observed_mono=unit_removed_observed_mono,
            configured_rlimit_as_mib=self.config.rlimit_as_mib,
        )

    def observe_controlled_stop(
        self,
        lock: UnitOwnershipLock,
    ) -> DualChannelObservationReport:
        """Stop öncesi bariyerleri kurar, kontrollü stop'u tetikler ve 3 kanalı korele eder."""
        self._ensure_enabled()

        if not is_valid_user_cgroup_path(lock.control_group, lock.uid):
            return self._fail(REASON_INVALID_CONTROL_GROUP_PATH)

        fd_handle: Optional[CgroupFdHandle] = None
        try:
            # 1. Kanal A: Stop öncesi cgroup.events FD açma ve başlangıç populated=1 doğrulaması
            fd_handle = self.backend.open_cgroup_events_fd(lock.control_group)
            if fd_handle.control_group != lock.control_group:
                return self._fail(REASON_FD_IDENTITY_MISMATCH)

            initial_read = self.backend.read_cgroup_events_initial(fd_handle)
            if (
                initial_read.fd_id != fd_handle.fd_id
                or initial_read.st_dev != fd_handle.st_dev
                or initial_read.st_ino != fd_handle.st_ino
            ):
                return self._fail(REASON_FD_IDENTITY_MISMATCH)
            if not _is_finite_mono(initial_read.observed_mono):
                return self._fail(REASON_OBSERVER_STREAM_INCOMPLETE)
            if initial_read.errno_name is not None:
                return self._fail(REASON_PRE_STOP_NOT_POPULATED)
            if parse_cgroup_populated(initial_read.raw_text) != 1:
                return self._fail(REASON_PRE_STOP_NOT_POPULATED)

            # 2. Kanal B: Stop öncesi D-Bus Subscribe + match + READY bariyeri
            barrier = self.backend.prepare_dbus_observer(lock.unit_name, lock.invocation_id)
            if not barrier.is_ready():
                return self._fail(
                    REASON_OBSERVER_NOT_READY,
                    pre_stop_populated_one=True,
                )
            assert barrier.ready_mono is not None
            if initial_read.observed_mono > barrier.ready_mono:
                return self._fail(
                    REASON_OBSERVER_STREAM_INCOMPLETE,
                    pre_stop_populated_one=True,
                )

            # 3. Kanal C (Pre-stop): Lider süreç kimlik / PID reuse re-check (NO_MUTATION)
            pre_probe = self.backend.probe_leader_proc(lock.leader_pid)
            if pre_probe.probe_error is not None or pre_probe.exists is None:
                return self._fail(
                    REASON_IDENTITY_PROBE_INCOMPLETE,
                    pre_stop_populated_one=True,
                )
            if pre_probe.exists is not True:
                return self._fail(
                    REASON_IDENTITY_MISMATCH_ABORT,
                    pre_stop_populated_one=True,
                )
            if (
                pre_probe.observed_start_time_ticks is None
                or pre_probe.observed_pgid is None
                or pre_probe.observed_session_id is None
            ):
                return self._fail(
                    REASON_IDENTITY_PROBE_INCOMPLETE,
                    pre_stop_populated_one=True,
                )
            if pre_probe.observed_start_time_ticks != lock.leader_start_time_ticks:
                return self._fail(
                    REASON_PID_REUSED_ABORT,
                    pre_stop_populated_one=True,
                )
            if (
                pre_probe.observed_pgid != lock.leader_pgid
                or pre_probe.observed_session_id != lock.leader_session_id
            ):
                return self._fail(
                    REASON_IDENTITY_MISMATCH_ABORT,
                    pre_stop_populated_one=True,
                )

            # 4. Kontrollü StopUnit çağrısı
            stop_resp = self.backend.call_stop_unit(lock.unit_name)
            stop_called_mono_safe = (
                stop_resp.called_mono if _is_finite_mono(stop_resp.called_mono) else None
            )
            stop_response_mono_safe = (
                stop_resp.response_mono
                if stop_resp.response_mono is not None and _is_finite_mono(stop_resp.response_mono)
                else None
            )
            if (
                not stop_resp.ok
                or stop_resp.job_id is None
                or not isinstance(stop_resp.job_path, str)
                or not stop_resp.job_path.strip()
            ):
                return self._fail(
                    REASON_STOP_CALL_FAILED,
                    stop_called=True,
                    pre_stop_populated_one=True,
                    stop_called_mono=stop_called_mono_safe,
                    stop_response_mono=stop_response_mono_safe,
                )

            # DC-02: Sonlu ve monotonik zaman sırası doğrulaması
            # initial_read.observed_mono <= barrier.ready_mono <= stop_resp.called_mono <= response_mono
            if (
                stop_called_mono_safe is None
                or (
                    stop_resp.response_mono is not None
                    and (
                        stop_response_mono_safe is None
                        or stop_response_mono_safe < stop_called_mono_safe
                    )
                )
                or initial_read.observed_mono > stop_called_mono_safe
                or barrier.ready_mono > stop_called_mono_safe
            ):
                return self._fail(
                    REASON_OBSERVER_STREAM_INCOMPLETE,
                    stop_called=True,
                    pre_stop_populated_one=True,
                    stop_called_mono=stop_called_mono_safe,
                    stop_response_mono=stop_response_mono_safe,
                )

            window = self.config.stop_timeout_seconds + self.config.confirm_grace_seconds

            # 5. Kanal A & Kanal B olaylarını tek birleşik zaman bütçesinde topla (S2O-04)
            post_cg_read, dbus_events = self.backend.observe_post_stop_channels(
                fd_handle,
                lock.unit_name,
                timeout_seconds=window,
            )

            # 6. Kanal B D-Bus olaylarını korele et (meşru tamponlanmış JobRemoved dahil)
            dbus_eval = self._evaluate_dbus_events(
                lock=lock,
                barrier=barrier,
                stop_resp=stop_resp,
                events=dbus_events,
            )

            # Every piece of accepted stop evidence must fit the same observation
            # window. A timely JobRemoved cannot launder a late terminal snapshot.
            deadline_mono = stop_resp.called_mono + window
            if (
                (stop_resp.response_mono is not None and stop_resp.response_mono > deadline_mono)
                or any(
                    ev.unit_name == lock.unit_name and ev.observed_mono > deadline_mono
                    for ev in dbus_events
                )
            ):
                return self._fail(
                    REASON_CLEANUP_INDETERMINATE_UNKNOWN,
                    stop_called=True,
                    pre_stop_populated_one=True,
                    stop_called_mono=stop_resp.called_mono,
                    stop_response_mono=stop_resp.response_mono,
                )

            # 7. Kanal A FD kimliği, zaman damgası ve populated 0 doğrulaması
            if (
                post_cg_read.fd_id != fd_handle.fd_id
                or post_cg_read.st_dev != fd_handle.st_dev
                or post_cg_read.st_ino != fd_handle.st_ino
            ):
                return self._fail(
                    REASON_FD_IDENTITY_MISMATCH,
                    stop_called=True,
                    pre_stop_populated_one=True,
                    job_removed_done_observed=dbus_eval["job_done"],
                    buffered_job_removed_matched=dbus_eval["buffered_job_matched"],
                    terminal_state_verified=dbus_eval["terminal_ok"],
                    invocation_id_verified=dbus_eval["invocation_ok"],
                    unit_removed_observed=dbus_eval["unit_removed"],
                    stop_called_mono=stop_resp.called_mono,
                    stop_response_mono=stop_resp.response_mono,
                    job_removed_observed_mono=dbus_eval["job_mono"],
                    unit_removed_observed_mono=dbus_eval["unit_removed_mono"],
                )

            if not _is_finite_mono(post_cg_read.observed_mono):
                return self._fail(
                    REASON_OBSERVER_STREAM_INCOMPLETE,
                    stop_called=True,
                    pre_stop_populated_one=True,
                    job_removed_done_observed=dbus_eval["job_done"],
                    buffered_job_removed_matched=dbus_eval["buffered_job_matched"],
                    terminal_state_verified=dbus_eval["terminal_ok"],
                    invocation_id_verified=dbus_eval["invocation_ok"],
                    unit_removed_observed=dbus_eval["unit_removed"],
                    stop_called_mono=stop_resp.called_mono,
                    stop_response_mono=stop_resp.response_mono,
                    job_removed_observed_mono=dbus_eval["job_mono"],
                    unit_removed_observed_mono=dbus_eval["unit_removed_mono"],
                )

            # D-Bus akış kopması / kimlik uyuşmazlığı öncelikli fail-closed kontrolü
            if dbus_eval["fatal_reason"] in (
                REASON_OBSERVER_STREAM_INCOMPLETE,
                REASON_IDENTITY_MISMATCH_ABORT,
            ):
                return self._fail(
                    dbus_eval["fatal_reason"],
                    stop_called=True,
                    pre_stop_populated_one=True,
                    populated_zero_observed=(
                        post_cg_read.errno_name is None
                        and "POLLHUP" not in post_cg_read.poll_revents
                        and parse_cgroup_populated(post_cg_read.raw_text) == 0
                    ),
                    job_removed_done_observed=dbus_eval["job_done"],
                    buffered_job_removed_matched=dbus_eval["buffered_job_matched"],
                    terminal_state_verified=dbus_eval["terminal_ok"],
                    invocation_id_verified=dbus_eval["invocation_ok"],
                    unit_removed_observed=dbus_eval["unit_removed"],
                    stop_called_mono=stop_resp.called_mono,
                    stop_response_mono=stop_resp.response_mono,
                    job_removed_observed_mono=dbus_eval["job_mono"],
                    unit_removed_observed_mono=dbus_eval["unit_removed_mono"],
                )

            # Kanal A fail-closed errno / POLLHUP / eksik populated 0 kontrolü
            fd_has_error = (
                post_cg_read.errno_name is not None
                or any(ev in FAIL_CLOSED_FD_ERRNOS for ev in post_cg_read.poll_revents)
            )
            pop_val = None if fd_has_error else parse_cgroup_populated(post_cg_read.raw_text)

            if pop_val == 1:
                return self._fail(
                    REASON_RESIDUAL_DESCENDANTS_ALIVE,
                    stop_called=True,
                    pre_stop_populated_one=True,
                    populated_zero_observed=False,
                    job_removed_done_observed=dbus_eval["job_done"],
                    buffered_job_removed_matched=dbus_eval["buffered_job_matched"],
                    terminal_state_verified=dbus_eval["terminal_ok"],
                    invocation_id_verified=dbus_eval["invocation_ok"],
                    unit_removed_observed=dbus_eval["unit_removed"],
                    stop_called_mono=stop_resp.called_mono,
                    stop_response_mono=stop_resp.response_mono,
                    job_removed_observed_mono=dbus_eval["job_mono"],
                    unit_removed_observed_mono=dbus_eval["unit_removed_mono"],
                )

            if pop_val != 0:
                # ENOENT / ENODEV / EOF / POLLHUP / boş okuma: silinen leaf ASLA PASS değildir
                reason = (
                    REASON_EARLY_GC_UNVERIFIED
                    if (dbus_eval["unit_removed"] and not dbus_eval["job_done"])
                    else REASON_CLEANUP_INDETERMINATE_UNKNOWN
                )
                return self._fail(
                    reason,
                    stop_called=True,
                    pre_stop_populated_one=True,
                    populated_zero_observed=False,
                    job_removed_done_observed=dbus_eval["job_done"],
                    buffered_job_removed_matched=dbus_eval["buffered_job_matched"],
                    terminal_state_verified=dbus_eval["terminal_ok"],
                    invocation_id_verified=dbus_eval["invocation_ok"],
                    unit_removed_observed=dbus_eval["unit_removed"],
                    stop_called_mono=stop_resp.called_mono,
                    stop_response_mono=stop_resp.response_mono,
                    job_removed_observed_mono=dbus_eval["job_mono"],
                    unit_removed_observed_mono=dbus_eval["unit_removed_mono"],
                )

            # Gözlem zaman çizelgesi tutarlılık kontrolü (stop çağrısından önce erken çıkış)
            if post_cg_read.observed_mono < stop_resp.called_mono:
                return self._fail(
                    REASON_EARLY_EXIT_OR_TIMELINE_CONFLICT,
                    stop_called=True,
                    pre_stop_populated_one=True,
                    populated_zero_observed=True,
                    job_removed_done_observed=dbus_eval["job_done"],
                    buffered_job_removed_matched=dbus_eval["buffered_job_matched"],
                    terminal_state_verified=dbus_eval["terminal_ok"],
                    invocation_id_verified=dbus_eval["invocation_ok"],
                    unit_removed_observed=dbus_eval["unit_removed"],
                    populated_zero_observed_mono=post_cg_read.observed_mono,
                    stop_called_mono=stop_resp.called_mono,
                    stop_response_mono=stop_resp.response_mono,
                    job_removed_observed_mono=dbus_eval["job_mono"],
                    unit_removed_observed_mono=dbus_eval["unit_removed_mono"],
                )

            # Gözlem penceresi üst sınırı (stop_timeout_seconds + confirm_grace_seconds) aşımı
            if (
                post_cg_read.observed_mono > stop_resp.called_mono + window
                or (
                    dbus_eval["job_mono"] is not None
                    and dbus_eval["job_mono"] > stop_resp.called_mono + window
                )
            ):
                return self._fail(
                    REASON_CLEANUP_INDETERMINATE_UNKNOWN,
                    stop_called=True,
                    pre_stop_populated_one=True,
                    populated_zero_observed=True,
                    job_removed_done_observed=dbus_eval["job_done"],
                    buffered_job_removed_matched=dbus_eval["buffered_job_matched"],
                    terminal_state_verified=dbus_eval["terminal_ok"],
                    invocation_id_verified=dbus_eval["invocation_ok"],
                    unit_removed_observed=dbus_eval["unit_removed"],
                    populated_zero_observed_mono=post_cg_read.observed_mono,
                    stop_called_mono=stop_resp.called_mono,
                    stop_response_mono=stop_resp.response_mono,
                    job_removed_observed_mono=dbus_eval["job_mono"],
                    unit_removed_observed_mono=dbus_eval["unit_removed_mono"],
                )

            # 8. Kanal B sonuç doğrulaması (JobRemoved(done) + terminal durum + InvocationID)
            if dbus_eval["fatal_reason"] is not None:
                return self._fail(
                    dbus_eval["fatal_reason"],
                    stop_called=True,
                    pre_stop_populated_one=True,
                    populated_zero_observed=True,
                    job_removed_done_observed=dbus_eval["job_done"],
                    buffered_job_removed_matched=dbus_eval["buffered_job_matched"],
                    terminal_state_verified=dbus_eval["terminal_ok"],
                    invocation_id_verified=dbus_eval["invocation_ok"],
                    unit_removed_observed=dbus_eval["unit_removed"],
                    populated_zero_observed_mono=post_cg_read.observed_mono,
                    stop_called_mono=stop_resp.called_mono,
                    stop_response_mono=stop_resp.response_mono,
                    job_removed_observed_mono=dbus_eval["job_mono"],
                    unit_removed_observed_mono=dbus_eval["unit_removed_mono"],
                )

            # 9. Kanal C (Post-stop): Lider süreç yokluğu ve P6S4B-03 çelişki kontrolü
            post_probe = self.backend.probe_leader_proc(lock.leader_pid)
            if post_probe.probe_error is not None or post_probe.exists is None:
                return self._fail(
                    REASON_IDENTITY_PROBE_INCOMPLETE,
                    stop_called=True,
                    pre_stop_populated_one=True,
                    populated_zero_observed=True,
                    job_removed_done_observed=dbus_eval["job_done"],
                    buffered_job_removed_matched=dbus_eval["buffered_job_matched"],
                    terminal_state_verified=dbus_eval["terminal_ok"],
                    invocation_id_verified=dbus_eval["invocation_ok"],
                    leader_absent_verified=False,
                    unit_removed_observed=dbus_eval["unit_removed"],
                    populated_zero_observed_mono=post_cg_read.observed_mono,
                    stop_called_mono=stop_resp.called_mono,
                    stop_response_mono=stop_resp.response_mono,
                    job_removed_observed_mono=dbus_eval["job_mono"],
                    unit_removed_observed_mono=dbus_eval["unit_removed_mono"],
                )

            if post_probe.exists is True:
                if post_probe.observed_start_time_ticks is None:
                    return self._fail(
                        REASON_IDENTITY_PROBE_INCOMPLETE,
                        stop_called=True,
                        pre_stop_populated_one=True,
                        populated_zero_observed=True,
                        job_removed_done_observed=dbus_eval["job_done"],
                        buffered_job_removed_matched=dbus_eval["buffered_job_matched"],
                        terminal_state_verified=dbus_eval["terminal_ok"],
                        invocation_id_verified=dbus_eval["invocation_ok"],
                        leader_absent_verified=False,
                        unit_removed_observed=dbus_eval["unit_removed"],
                        populated_zero_observed_mono=post_cg_read.observed_mono,
                        stop_called_mono=stop_resp.called_mono,
                        stop_response_mono=stop_resp.response_mono,
                        job_removed_observed_mono=dbus_eval["job_mono"],
                        unit_removed_observed_mono=dbus_eval["unit_removed_mono"],
                    )
                if post_probe.observed_start_time_ticks == lock.leader_start_time_ticks:
                    # P6S4B-03: populated 0 okunurken aynı starttime ile lider hâlâ canlı -> ÇELİŞKİ!
                    return self._fail(
                        REASON_LEADER_ALIVE_GROUP_EMPTY,
                        stop_called=True,
                        pre_stop_populated_one=True,
                        populated_zero_observed=True,
                        job_removed_done_observed=dbus_eval["job_done"],
                        buffered_job_removed_matched=dbus_eval["buffered_job_matched"],
                        terminal_state_verified=dbus_eval["terminal_ok"],
                        invocation_id_verified=dbus_eval["invocation_ok"],
                        leader_absent_verified=False,
                        unit_removed_observed=dbus_eval["unit_removed"],
                        populated_zero_observed_mono=post_cg_read.observed_mono,
                        stop_called_mono=stop_resp.called_mono,
                        stop_response_mono=stop_resp.response_mono,
                        job_removed_observed_mono=dbus_eval["job_mono"],
                        unit_removed_observed_mono=dbus_eval["unit_removed_mono"],
                    )

            # 10. Tüm 3 kanal çelişkisiz doğrulandı -> CLEANUP_VERIFIED_MOCK
            return DualChannelObservationReport(
                outcome=OUTCOME_CLEANUP_VERIFIED_MOCK,
                stop_required=False,
                reason=REASON_NONE,
                stop_called=True,
                pre_stop_populated_one=True,
                populated_zero_observed=True,
                job_removed_done_observed=True,
                buffered_job_removed_matched=dbus_eval["buffered_job_matched"],
                terminal_state_verified=True,
                invocation_id_verified=True,
                leader_absent_verified=True,
                unit_removed_observed=dbus_eval["unit_removed"],
                populated_zero_observed_mono=post_cg_read.observed_mono,
                stop_called_mono=stop_resp.called_mono,
                stop_response_mono=stop_resp.response_mono,
                job_removed_observed_mono=dbus_eval["job_mono"],
                unit_removed_observed_mono=dbus_eval["unit_removed_mono"],
                configured_rlimit_as_mib=self.config.rlimit_as_mib,
            )
        finally:
            if fd_handle is not None:
                self.backend.close_observers(fd_handle)

    def _evaluate_dbus_events(
        self,
        *,
        lock: UnitOwnershipLock,
        barrier: DbusBarrierStatus,
        stop_resp: StopUnitResponse,
        events: Sequence[DbusEvent],
    ) -> Dict[str, Any]:
        """D-Bus olaylarını (`JobRemoved`, `PropertiesChanged`, `UnitRemoved`) fail-closed değerlendirir.

        DC-01 zaman ve kimlik sınırları:
        - Tüm olay zaman damgaları sonlu ve negatif olmayan `CLOCK_MONOTONIC` olmalıdır.
        - `StopUnit` çağrısından (`stop_resp.called_mono`) veya `READY` bariyerinden önce
          kaydedilmiş eski `JobRemoved`, `PropertiesChanged` ve `UnitRemoved` olayları yeni
          `StopUnit` başarısı sayılamaz.
        - Yalnızca `stop_resp.called_mono <= t < stop_resp.response_mono` aralığında kaydedilen
          `JobRemoved` olayları meşru tamponlanmış olay (`buffered_job_matched=True`) sayılır.
        - Terminal kanıtı (`inactive`/`dead`/`success` + eşleşen `InvocationID`) ya tekil bir
          stop-sonrası `PropertiesChanged` olayında birlikte doğrulanmalı ya da `UnitRemoved`
          öncesinde kimliği (`InvocationID` ve iki-arayüzlü `GetAll` durumunda `snapshot_invocation_id_post`)
          doğrulanmış tekil bir `TerminalSnapshot` ile kanıtlanmalıdır. Farklı zamandaki kısmi
          `PropertiesChanged` veya eksik `TerminalSnapshot` olayları birleştirilerek sahte terminal
          snapshot üretilmez (DC-01 / S2O-06).
        """
        if not barrier.is_ready() or not _is_finite_mono(stop_resp.called_mono):
            return {
                "fatal_reason": REASON_OBSERVER_STREAM_INCOMPLETE,
                "job_done": False,
                "buffered_job_matched": False,
                "terminal_ok": False,
                "invocation_ok": False,
                "unit_removed": False,
                "job_mono": None,
                "unit_removed_mono": None,
            }
        assert barrier.ready_mono is not None
        stop_start_mono = max(barrier.ready_mono, stop_resp.called_mono)
        if stop_resp.response_mono is not None:
            if (
                not _is_finite_mono(stop_resp.response_mono)
                or stop_resp.response_mono < stop_resp.called_mono
            ):
                return {
                    "fatal_reason": REASON_OBSERVER_STREAM_INCOMPLETE,
                    "job_done": False,
                    "buffered_job_matched": False,
                    "terminal_ok": False,
                    "invocation_ok": False,
                    "unit_removed": False,
                    "job_mono": None,
                    "unit_removed_mono": None,
                }
            effective_response_mono = stop_resp.response_mono
        else:
            effective_response_mono = stop_resp.called_mono

        unit_removed_mono: Optional[float] = None
        for ev in events:
            if ev.kind == EVENT_STREAM_ERROR or not _is_finite_mono(ev.observed_mono):
                return {
                    "fatal_reason": REASON_OBSERVER_STREAM_INCOMPLETE,
                    "job_done": False,
                    "buffered_job_matched": False,
                    "terminal_ok": False,
                    "invocation_ok": False,
                    "unit_removed": False,
                    "job_mono": None,
                    "unit_removed_mono": None,
                }
            if (
                ev.kind == EVENT_UNIT_REMOVED
                and ev.unit_name == lock.unit_name
                and ev.observed_mono >= stop_start_mono
            ):
                if unit_removed_mono is None or ev.observed_mono < unit_removed_mono:
                    unit_removed_mono = ev.observed_mono

        ordered_events = [
            ev for _, ev in sorted(enumerate(events), key=lambda pair: (pair[1].observed_mono, pair[0]))
        ]

        matched_job: Optional[DbusEvent] = None
        buffered_job_matched = False
        stale_matching_job_seen = False
        duplicate_job_conflict = False
        terminal_ok = False
        invocation_verified = False

        for ev in ordered_events:
            if ev.unit_name and ev.unit_name != lock.unit_name:
                continue

            if ev.kind == EVENT_JOB_REMOVED:
                if (
                    ev.unit_name == lock.unit_name
                    and ev.job_id == stop_resp.job_id
                    and ev.job_path == stop_resp.job_path
                ):
                    if ev.observed_mono < stop_start_mono:
                        # StopUnit çağrısından önce gerçekleşmiş JobRemoved yeni stop başarısı sayılmaz
                        stale_matching_job_seen = True
                        continue
                    if matched_job is not None:
                        duplicate_job_conflict = True
                        continue
                    matched_job = ev
                    if (
                        stop_resp.response_mono is not None
                        and ev.observed_mono < effective_response_mono
                    ):
                        buffered_job_matched = True

            elif ev.kind == EVENT_PROPERTIES_CHANGED and ev.unit_name == lock.unit_name:
                # StopUnit öncesi eski olaylar yeni stop terminal kanıtı sayılmaz
                if ev.observed_mono < stop_start_mono:
                    continue
                # UnitRemoved sonrası gelen özellik olayları terminal sahiplik kanıtı sayılmaz
                if unit_removed_mono is not None and ev.observed_mono > unit_removed_mono:
                    continue
                if ev.invocation_id is not None:
                    if ev.invocation_id != lock.invocation_id:
                        return {
                            "fatal_reason": REASON_IDENTITY_MISMATCH_ABORT,
                            "job_done": (
                                matched_job is not None
                                and matched_job.job_result == "done"
                                and not stale_matching_job_seen
                                and not duplicate_job_conflict
                            ),
                            "buffered_job_matched": buffered_job_matched,
                            "terminal_ok": False,
                            "invocation_ok": False,
                            "unit_removed": unit_removed_mono is not None,
                            "job_mono": matched_job.observed_mono if matched_job else None,
                            "unit_removed_mono": unit_removed_mono,
                        }
                    invocation_verified = True

                # Tekil, tutarlı ve aynı InvocationID'ye bağlı stop-sonrası terminal snapshot zorunluluğu
                is_complete_terminal = (
                    ev.invocation_id == lock.invocation_id
                    and ev.active_state == "inactive"
                    and ev.sub_state == "dead"
                    and ev.result == "success"
                )
                if is_complete_terminal:
                    terminal_ok = True
                elif (
                    (ev.active_state is not None and ev.active_state != "inactive")
                    or (ev.sub_state is not None and ev.sub_state != "dead")
                    or (ev.result is not None and ev.result != "success")
                ):
                    terminal_ok = False

            elif ev.kind == EVENT_TERMINAL_SNAPSHOT and ev.unit_name == lock.unit_name:
                # S2O-06 / S2O-07: StopUnit öncesi veya UnitRemoved anı/sonrası snapshot kabul edilmez
                if ev.observed_mono < stop_start_mono:
                    continue
                if unit_removed_mono is not None and ev.observed_mono >= unit_removed_mono:
                    continue
                # S2O-07: Hem başlangıç (invocation_id) hem ikinci (snapshot_invocation_id_post)
                # InvocationID kanıtı zorunludur; None, boş, bozuk veya uyuşmayan her değer STOP'tur.
                if (
                    ev.invocation_id != lock.invocation_id
                    or ev.snapshot_invocation_id_post != lock.invocation_id
                ):
                    return {
                        "fatal_reason": REASON_IDENTITY_MISMATCH_ABORT,
                        "job_done": (
                            matched_job is not None
                            and matched_job.job_result == "done"
                            and not stale_matching_job_seen
                            and not duplicate_job_conflict
                        ),
                        "buffered_job_matched": buffered_job_matched,
                        "terminal_ok": False,
                        "invocation_ok": False,
                        "unit_removed": unit_removed_mono is not None,
                        "job_mono": matched_job.observed_mono if matched_job else None,
                        "unit_removed_mono": unit_removed_mono,
                    }
                invocation_verified = True

                # Yetkili GetAll/snapshot: tekil olayda çift kimlik kilidi + tüm terminal alanlar zorunludur
                is_complete_snapshot = (
                    ev.invocation_id == lock.invocation_id
                    and ev.snapshot_invocation_id_post == lock.invocation_id
                    and ev.active_state == "inactive"
                    and ev.sub_state == "dead"
                    and ev.result == "success"
                )
                if is_complete_snapshot:
                    terminal_ok = True
                elif (
                    (ev.active_state is not None and ev.active_state != "inactive")
                    or (ev.sub_state is not None and ev.sub_state != "dead")
                    or (ev.result is not None and ev.result != "success")
                ):
                    terminal_ok = False

        job_done = (
            matched_job is not None
            and matched_job.job_result == "done"
            and not stale_matching_job_seen
            and not duplicate_job_conflict
        )

        fatal_reason: Optional[str] = None
        if stale_matching_job_seen or duplicate_job_conflict:
            fatal_reason = REASON_STOP_JOB_UNVERIFIED
        elif matched_job is None:
            fatal_reason = (
                REASON_EARLY_GC_UNVERIFIED
                if unit_removed_mono is not None
                else REASON_STOP_JOB_UNVERIFIED
            )
        elif not job_done:
            fatal_reason = REASON_STOP_JOB_UNVERIFIED
        elif not invocation_verified:
            fatal_reason = REASON_IDENTITY_MISMATCH_ABORT
        elif not terminal_ok:
            fatal_reason = REASON_TERMINAL_STATE_CONFLICT

        return {
            "fatal_reason": fatal_reason,
            "job_done": job_done,
            "buffered_job_matched": buffered_job_matched,
            "terminal_ok": terminal_ok,
            "invocation_ok": invocation_verified,
            "unit_removed": unit_removed_mono is not None,
            "job_mono": matched_job.observed_mono if matched_job else None,
            "unit_removed_mono": unit_removed_mono,
        }
