"""P6/S5/S4-b: Parent hard-kill (SIGKILL) sonrası alt süreç temizliği için inert gözetmen modülü (NO_REAL_RUN).

Bu modül, mevcut `qit_solver/http_execution.py` yolundaki `start_new_session=True` +
`finally: _stop(proc)` deseninin ana süreç `SIGKILL` ile sonlandırıldığında Python
`finally` bloğunu çalıştıramaması riskini ele almak için **varsayılan olarak pasif
(inert / feature-gated)** bir dış gözetmen (supervisor) sözleşmesi ve saf bellek
mock altyapısı sunar.

DEĞİŞTİRİLEMEZ GÜVENLİK SINIRLARI (Issue #227, Issue #226):
- NO_REAL_RUN / NO_REAL_SUBPROCESS / NO_OS_SIGNAL / NO_UVICORN_HTTP / NO_SYSTEMD /
  NO_CGROUP_WRITE: Gerçek alt süreç başlatılmaz, gerçek OS sinyali (`os.kill`,
  `os.killpg`) gönderilmez, ağ/HTTP, systemd veya cgroup yazımı yapılmaz.
- Varsayılan durum pasiftir (`enabled=False`) ve varsayılan backend eylemsizdir
  (`InertSupervisionBackend`).
- `PR_SET_PDEATHSIG` tek başına torun/süreç-grubu (PGID) temizlik garantisi değildir.
- Shell `timeout` + `pgrep` tek başına PGID kimlik doğrulamalı cleanup kanıtı değildir.
- Mevcut `RLIMIT_AS=512 MiB` sınırı değiştirilmez; `1152 MiB` kesinlikle engellidir.
- Kanonik problem SHA-256 (`db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1`)
  korunur; 108 koşuluk runner'a dokunulmaz (`108_RUN_NO_GO`, `ISSUE_219_PLAN_ONLY`).
- Saf mock/statik testler gerçek işletim sistemi hard-kill cleanup kanıtı DEĞİLDİR;
  gerçek hard-kill güvencesi açıkça `HARD_KILL_CLEANUP_UNVERIFIED / REAL_RUN_BLOCKED`
  olarak bildirilir.
"""
from __future__ import annotations

import abc
from dataclasses import dataclass, field, replace
import math
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

# =============================================================================
# Kanonik Sabitler ve Sınır Durumları
# =============================================================================

MIB = 1024 * 1024
DEFAULT_RLIMIT_AS_MIB = 512
BLOCKED_CANDIDATE_1152_MIB = 1152
CANONICAL_PROBLEM_SHA256 = (
    "db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1"
)

FEATURE_ENABLED_DEFAULT = False

# Dürüst kanıt sınırı sabitleri (mock testler gerçek OS hard-kill kanıtı değildir)
REAL_HARD_KILL_CLEANUP_STATUS = "HARD_KILL_CLEANUP_UNVERIFIED"
REAL_RUN_GATE_STATUS = "REAL_RUN_BLOCKED"
EVIDENCE_PROVENANCE_MOCK = "MOCK_ONLY_AGENT_REPORTED / CI_UNVERIFIED"

# Temizlik durum sabitleri
CLEANUP_VERIFIED_MOCK = "CLEANUP_VERIFIED_MOCK"
CLEANUP_UNVERIFIED = "CLEANUP_UNVERIFIED"
CLEANUP_FAILED = "CLEANUP_FAILED"

# Çalıştırma sonuç sabitleri
OUTCOME_COMPLETED_MOCK = "COMPLETED_MOCK"
OUTCOME_STOPPED_FAIL_CLOSED = "STOPPED_FAIL_CLOSED"
OUTCOME_INERT_BLOCKED = "INERT_BLOCKED"

# Ana süreç (parent) gözlem durumları
PARENT_ALIVE = "ALIVE"
PARENT_EXITED_CLEANLY = "EXITED_CLEANLY"
PARENT_CANCELLED = "CANCELLED"
PARENT_TERMINATED_SIGTERM = "TERMINATED_SIGTERM"
PARENT_KILLED_SIGKILL = "KILLED_SIGKILL"
PARENT_IDENTITY_LOST = "IDENTITY_LOST"
PARENT_PID_REUSED = "PID_REUSED"

# Sembolik sinyal adları (gerçek OS sinyali gönderilmez)
SIGNAL_SIGTERM = "SIGTERM"
SIGNAL_SIGKILL = "SIGKILL"

# Süreç grubu (PGID) yoklama durumları
GROUP_PROBE_OK = "OK"
GROUP_PROBE_UNKNOWN = "UNKNOWN"
GROUP_PROBE_IDENTITY_LOST = "IDENTITY_LOST"
GROUP_PROBE_ERROR = "PROBE_ERROR"

# Neden / STOP kodları
REASON_NONE = "NONE"
REASON_FEATURE_DISABLED = "FEATURE_DISABLED_INERT"
REASON_PARENT_CANCELLED = "PARENT_CANCELLED"
REASON_PARENT_SIGTERM = "PARENT_TERMINATED_SIGTERM"
REASON_PARENT_SIGKILL = "PARENT_KILLED_SIGKILL"
REASON_PARENT_IDENTITY_LOST = "PARENT_IDENTITY_LOST"
REASON_PARENT_PID_REUSED = "PARENT_PID_REUSED"
REASON_WALL_TIMEOUT = "WALL_CLOCK_TIMEOUT"
REASON_PID_REUSED = "PID_REUSED_ABORT"
REASON_PGID_IDENTITY_LOST = "PGID_IDENTITY_LOST"
REASON_RESIDUAL_DESCENDANTS = "RESIDUAL_DESCENDANTS_ALIVE"
REASON_ESCAPED_PGID = "ESCAPED_PGID_UNVERIFIED"
REASON_STOP_FAILED = "STOP_SIGNAL_FAILED"
REASON_CLEANUP_UNKNOWN = "CLEANUP_STATE_UNKNOWN"
REASON_CLEANUP_REENTRANT_RACE = "CLEANUP_REENTRANT_RACE_UNVERIFIED"
REASON_PGREP_NOT_PROOF = "PGREP_NOT_PGID_PROOF"
REASON_PGREP_FALSE_POSITIVE = "PGREP_FALSE_POSITIVE_NOT_PROOF"
REASON_PGREP_ERROR = "PGREP_ERROR_UNVERIFIED"
REASON_PDEATHSIG_NOT_GROUP_PROOF = "PDEATHSIG_NOT_GROUP_PROOF"
REASON_WORKER_FAILED = "WORKER_NONZERO_OR_INVALID"
REASON_DOUBLE_RUN_BLOCKED = "STOP_ACTIVE_SECOND_RUN_BLOCKED"
REASON_MAX_RUNS_EXCEEDED = "MAX_RUNS_LIMIT_EXCEEDED"
REASON_TOKEN_IDENTITY_MISMATCH = "TOKEN_IDENTITY_MISMATCH_ABORT"
REASON_STALE_CLEANUP_REUSE_BLOCKED = "STALE_CLEANUP_REUSE_BLOCKED"
REASON_STALE_CLEANUP_STATE_DRIFT = "STALE_CLEANUP_STATE_DRIFT_UNVERIFIED"
REASON_LEADER_MISSING_PGID_UNVERIFIED = "LEADER_MISSING_PGID_UNVERIFIED"
REASON_IDENTITY_PROBE_INCOMPLETE = "IDENTITY_PROBE_INCOMPLETE"
REASON_LEADER_ALIVE_GROUP_EMPTY = "LEADER_ALIVE_GROUP_EMPTY_CONFLICT"


# =============================================================================
# İstisnalar (Fail-Closed Exception Hierarchy)
# =============================================================================

class CleanupSupervisionError(Exception):
    """Alt süreç temizlik gözetmeni temel istisnası."""


class CleanupSupervisionBlockedError(CleanupSupervisionError):
    """NO_REAL_RUN veya pasif (inert) mod nedeniyle işlem engellendiğinde fırlatılır."""


class CleanupSupervisionConfigError(CleanupSupervisionError):
    """Geçersiz veya güvenlik sınırını ihlal eden gözetmen yapılandırması."""


class SupervisionStopActiveError(CleanupSupervisionError):
    """STOP aktifken veya temizlik doğrulanmamışken ikinci çalıştırma engellendiğinde fırlatılır."""


# =============================================================================
# Veri Sözleşmeleri (Immutable Dataclasses)
# =============================================================================

def _require_positive_finite(name: str, value: float, *, max_value: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CleanupSupervisionConfigError(f"{name} sayısal olmalıdır: {value!r}")
    if not math.isfinite(value) or value <= 0 or value > max_value:
        raise CleanupSupervisionConfigError(
            f"{name} (0, {max_value}] aralığında sonlu bir sayı olmalıdır: {value!r}"
        )


@dataclass(frozen=True)
class CleanupSupervisionConfig:
    """Varsayılan olarak pasif (inert) gözetmen yapılandırması.

    `enabled=False` varsayılandır; özellik açıkça etkinleştirilmeden gözetmen
    çalıştırılamaz. `rlimit_as_mib` 512 MiB olarak dondurulmuştur (1152 MiB yasaktır).
    """

    enabled: bool = FEATURE_ENABLED_DEFAULT
    wall_timeout_seconds: float = 30.0
    sigterm_grace_seconds: float = 0.3
    sigkill_confirm_seconds: float = 1.0
    poll_interval_seconds: float = 0.05
    rlimit_as_mib: int = DEFAULT_RLIMIT_AS_MIB
    max_runs_per_session: int = 2
    canonical_problem_sha256: str = CANONICAL_PROBLEM_SHA256

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise CleanupSupervisionConfigError("enabled bir bool olmalıdır.")

        _require_positive_finite("wall_timeout_seconds", self.wall_timeout_seconds, max_value=120.0)
        _require_positive_finite("sigterm_grace_seconds", self.sigterm_grace_seconds, max_value=10.0)
        _require_positive_finite("sigkill_confirm_seconds", self.sigkill_confirm_seconds, max_value=10.0)
        _require_positive_finite("poll_interval_seconds", self.poll_interval_seconds, max_value=1.0)

        if isinstance(self.rlimit_as_mib, bool) or not isinstance(self.rlimit_as_mib, int):
            raise CleanupSupervisionConfigError("rlimit_as_mib tamsayı olmalıdır.")
        if self.rlimit_as_mib == BLOCKED_CANDIDATE_1152_MIB:
            raise CleanupSupervisionConfigError(
                "1152_BLOCKED: 1152 MiB adayı kesin olarak engellidir; 512 MiB korunur."
            )
        if self.rlimit_as_mib != DEFAULT_RLIMIT_AS_MIB:
            raise CleanupSupervisionConfigError(
                f"512_MIB_UNCHANGED: rlimit_as_mib yalnızca {DEFAULT_RLIMIT_AS_MIB} olabilir; "
                f"verilen: {self.rlimit_as_mib}"
            )

        if (
            isinstance(self.max_runs_per_session, bool)
            or not isinstance(self.max_runs_per_session, int)
            or not (1 <= self.max_runs_per_session <= 2)
        ):
            raise CleanupSupervisionConfigError(
                "max_runs_per_session 1 veya 2 olmalıdır (108_RUN_NO_GO)."
            )

        if self.canonical_problem_sha256 != CANONICAL_PROBLEM_SHA256:
            raise CleanupSupervisionConfigError(
                "Kanonik problem SHA-256 uyuşmuyor; beklenen dondurulmuş özet korunmalıdır."
            )


@dataclass(frozen=True)
class ProcessIdentity:
    """PID yeniden kullanımına (PID reuse) dayanıklı süreç kimlik kaydı.

    Yalnızca PID yeterli değildir; `start_time_ticks` (ör. Linux `/proc/<pid>/stat`
    22. alan) ve `pgid`/`session_id` birlikte tutularak yanlış sürece sinyal
    gönderilmesi engellenir.
    """

    pid: int
    pgid: int
    start_time_ticks: int
    session_id: int
    token_id: str
    cmdline_hint: str = ""

    def __post_init__(self) -> None:
        for field_name in ("pid", "pgid", "session_id"):
            val = getattr(self, field_name)
            if isinstance(val, bool) or not isinstance(val, int) or val <= 0:
                raise CleanupSupervisionConfigError(
                    f"{field_name} pozitif tamsayı olmalıdır: {val!r}"
                )
        if (
            isinstance(self.start_time_ticks, bool)
            or not isinstance(self.start_time_ticks, int)
            or self.start_time_ticks < 0
        ):
            raise CleanupSupervisionConfigError(
                f"start_time_ticks negatif olmayan tamsayı olmalıdır: {self.start_time_ticks!r}"
            )
        if not isinstance(self.token_id, str) or not self.token_id.strip():
            raise CleanupSupervisionConfigError("token_id boş olmayan bir dizge olmalıdır.")

    def identity_tuple(self) -> Tuple[int, int, int, int]:
        """Değişmez süreç kimlik dörtlüsü: (pid, pgid, start_time_ticks, session_id)."""
        return (self.pid, self.pgid, self.start_time_ticks, self.session_id)

    def cache_key(self) -> Tuple[str, int, int, int, int]:
        """Tam değişmez işçi kimlik anahtarı: (token_id, pid, pgid, start_time_ticks, session_id)."""
        return (
            self.token_id,
            self.pid,
            self.pgid,
            self.start_time_ticks,
            self.session_id,
        )


@dataclass(frozen=True)
class ProcessProbeSnapshot:
    """Tekil süreç kimlik yoklama sonucu."""

    pid: int
    exists: Optional[bool]
    observed_pgid: Optional[int] = None
    observed_start_time_ticks: Optional[int] = None
    observed_session_id: Optional[int] = None
    probe_error: Optional[str] = None


@dataclass(frozen=True)
class ProcessGroupProbeResult:
    """Süreç grubu (PGID) üyelik yoklama sonucu."""

    pgid: int
    status: str = GROUP_PROBE_OK
    alive_members: Tuple[ProcessProbeSnapshot, ...] = ()
    escaped_descendants_suspected: bool = False
    error_detail: Optional[str] = None


@dataclass(frozen=True)
class SignalDeliveryResult:
    """Süreç grubuna sembolik sinyal gönderim sonucu."""

    pgid: int
    signal_name: str
    delivered: bool
    already_gone: bool = False
    error: Optional[str] = None


@dataclass(frozen=True)
class PgrepObservation:
    """`pgrep` gözlemi; tek başına PGID cleanup kanıtı olarak kabul edilmez."""

    pattern: str
    exit_code: int
    matched_pids: Tuple[int, ...] = ()


@dataclass(frozen=True)
class PgrepAssessment:
    """`pgrep` gözleminin dürüst kanıt değerlendirmesi."""

    status: str
    is_valid_cleanup_proof: bool
    false_positive_pids: Tuple[int, ...] = ()
    reason: str = ""


@dataclass(frozen=True)
class CleanupReport:
    """Süreç grubu temizlik doğrulama raporu."""

    cleanup_status: str
    stop_required: bool
    reason: str
    signals_sent: Tuple[str, ...] = ()
    escalated_to_sigkill: bool = False
    pid_reused_detected: bool = False
    pgid_identity_lost: bool = False
    residual_member_pids: Tuple[int, ...] = ()
    duplicate_cleanup_calls: int = 0
    cleanup_elapsed_seconds: float = 0.0
    real_hard_kill_cleanup_status: str = REAL_HARD_KILL_CLEANUP_STATUS
    real_run_gate: str = REAL_RUN_GATE_STATUS
    evidence_provenance: str = EVIDENCE_PROVENANCE_MOCK


@dataclass(frozen=True)
class SupervisionRunReport:
    """Tekil gözetimli çalıştırma raporu (yalnız mock/sözleşme katmanı)."""

    run_index: int
    outcome: str
    promoted_to_success: bool
    can_start_next_run: bool
    stop_reason: str
    parent_state_observed: str
    parent_finally_executed: bool
    worker_result_valid: bool
    cleanup: CleanupReport
    elapsed_seconds: float
    configured_rlimit_as_mib: int = DEFAULT_RLIMIT_AS_MIB
    effective_rlimit_observation: str = "UNVERIFIED"
    real_hard_kill_cleanup_status: str = REAL_HARD_KILL_CLEANUP_STATUS
    real_run_gate: str = REAL_RUN_GATE_STATUS
    evidence_provenance: str = EVIDENCE_PROVENANCE_MOCK


# =============================================================================
# Deterministik Saat ve Backend Arayüzleri
# =============================================================================

class ClockProtocol(abc.ABC):
    """Deterministik zaman arayüzü (gerçek sleep kullanmaz)."""

    @abc.abstractmethod
    def now(self) -> float:
        """Geçerli monotonik zamanı (saniye) döndürür."""

    @abc.abstractmethod
    def advance(self, seconds: float) -> None:
        """Saati deterministik olarak ileri sarar."""


class FakeDeterministicClock(ClockProtocol):
    """Saf bellek, deterministik test saati."""

    def __init__(self, initial_seconds: float = 0.0) -> None:
        self._now = float(initial_seconds)
        self._callbacks: List[Callable[[float], None]] = []

    def add_tick_callback(self, callback: Callable[[float], None]) -> None:
        self._callbacks.append(callback)

    def now(self) -> float:
        return self._now

    def advance(self, seconds: float) -> None:
        if seconds < 0:
            raise ValueError("FakeDeterministicClock geri sarılamaz.")
        self._now = round(self._now + float(seconds), 9)
        for cb in list(self._callbacks):
            cb(self._now)


class SupervisionBackend(abc.ABC):
    """Gözetmen işletim sistemi soyutlama arayüzü."""

    @abc.abstractmethod
    def probe_parent(self, parent_identity: ProcessIdentity) -> str:
        """Ana sürecin (parent) mevcut durumunu döndürür."""

    @abc.abstractmethod
    def probe_process(self, identity: ProcessIdentity) -> ProcessProbeSnapshot:
        """Tekil sürecin kimliğini (`pid`, `pgid`, `start_time_ticks`) yoklar."""

    @abc.abstractmethod
    def probe_process_group(self, pgid: int) -> ProcessGroupProbeResult:
        """Verilen PGID içindeki tüm canlı üyeleri (lider + torunlar) yoklar."""

    @abc.abstractmethod
    def send_group_signal(self, pgid: int, signal_name: str) -> SignalDeliveryResult:
        """Doğrulanmış PGID'ye sinyal gönderir (SIGTERM veya SIGKILL)."""

    @abc.abstractmethod
    def is_worker_completed(self, worker_identity: ProcessIdentity) -> Tuple[bool, bool]:
        """`(tamamlandı_mı, geçerli_sonuç_var_mı)` ikilisini döndürür."""


class InertSupervisionBackend(SupervisionBackend):
    """Varsayılan eylemsiz (inert) backend.

    NO_REAL_RUN sınırı gereği her gerçek süreç/sinyal/yoklama çağrısını
    fail-closed biçimde engeller.
    """

    def _block(self, operation: str) -> None:
        raise CleanupSupervisionBlockedError(
            f"NO_REAL_RUN / INERT_DEFAULT: '{operation}' çağrısı engellendi. "
            "Gerçek alt süreç, OS sinyali veya canlı gözetim izinli değildir."
        )

    def probe_parent(self, parent_identity: ProcessIdentity) -> str:
        self._block("probe_parent")
        return PARENT_IDENTITY_LOST  # pragma: no cover

    def probe_process(self, identity: ProcessIdentity) -> ProcessProbeSnapshot:
        self._block("probe_process")
        return ProcessProbeSnapshot(pid=identity.pid, exists=None)  # pragma: no cover

    def probe_process_group(self, pgid: int) -> ProcessGroupProbeResult:
        self._block("probe_process_group")
        return ProcessGroupProbeResult(pgid=pgid, status=GROUP_PROBE_UNKNOWN)  # pragma: no cover

    def send_group_signal(self, pgid: int, signal_name: str) -> SignalDeliveryResult:
        self._block(f"send_group_signal({signal_name})")
        return SignalDeliveryResult(pgid=pgid, signal_name=signal_name, delivered=False)  # pragma: no cover

    def is_worker_completed(self, worker_identity: ProcessIdentity) -> Tuple[bool, bool]:
        self._block("is_worker_completed")
        return (False, False)  # pragma: no cover


# =============================================================================
# Saf Bellek Mock Backend (Testler İçin — Sıfır OS Çağrısı)
# =============================================================================

@dataclass
class FakeProcessRecord:
    """Mock süreç tablosundaki tekil süreç kaydı."""

    pid: int
    pgid: int
    start_time_ticks: int
    session_id: int
    alive: bool = True
    ignore_sigterm: bool = False
    survive_sigkill: bool = False
    exit_delay_after_sigterm: float = 0.0
    exit_delay_after_sigkill: float = 0.0
    scheduled_exit_at: Optional[float] = None


class MockSupervisionBackend(SupervisionBackend):
    """Tamamen bellek içi, deterministik mock gözetmen backend'i.

    Gerçek süreç açmaz, gerçek OS sinyali göndermez, ağa erişmez.
    """

    def __init__(self, clock: FakeDeterministicClock) -> None:
        self.clock = clock
        self.clock.add_tick_callback(self._on_clock_tick)

        self.parent_state: str = PARENT_ALIVE
        self.parent_events: Dict[float, str] = {}

        self.processes: Dict[int, FakeProcessRecord] = {}
        self.worker_complete_at: Optional[float] = None
        self.worker_result_valid: bool = True
        self.worker_exits_on_complete: bool = True
        self.worker_pid: Optional[int] = None

        self.signal_log: List[Tuple[float, int, str]] = []
        self.fail_signals: Dict[str, str] = {}
        self.process_probe_override: Optional[ProcessProbeSnapshot] = None
        self.group_probe_override: Optional[ProcessGroupProbeResult] = None
        self.group_probe_status_override: Optional[str] = None
        self.group_probe_error_detail: Optional[str] = None
        self.escaped_descendants_suspected: bool = False

        self.on_signal_hook: Optional[Callable[[int, str], None]] = None

    def register_process(self, record: FakeProcessRecord, *, is_worker: bool = False) -> None:
        self.processes[record.pid] = record
        if is_worker:
            self.worker_pid = record.pid

    def schedule_parent_state(self, at_seconds: float, state: str) -> None:
        self.parent_events[float(at_seconds)] = state

    def simulate_pid_reuse(
        self,
        pid: int,
        *,
        new_start_time_ticks: int,
        new_pgid: int,
        new_session_id: Optional[int] = None,
    ) -> None:
        self.processes[pid] = FakeProcessRecord(
            pid=pid,
            pgid=new_pgid,
            start_time_ticks=new_start_time_ticks,
            session_id=new_session_id if new_session_id is not None else new_pgid,
            alive=True,
        )

    def _on_clock_tick(self, now: float) -> None:
        for t in sorted(list(self.parent_events.keys())):
            if now >= t:
                self.parent_state = self.parent_events.pop(t)

        for rec in self.processes.values():
            if rec.alive and rec.scheduled_exit_at is not None and now >= rec.scheduled_exit_at:
                rec.alive = False

        if (
            self.worker_complete_at is not None
            and now >= self.worker_complete_at
            and self.worker_exits_on_complete
            and self.worker_pid is not None
            and self.worker_pid in self.processes
        ):
            self.processes[self.worker_pid].alive = False

    def probe_parent(self, parent_identity: ProcessIdentity) -> str:
        self._on_clock_tick(self.clock.now())
        return self.parent_state

    def probe_process(self, identity: ProcessIdentity) -> ProcessProbeSnapshot:
        self._on_clock_tick(self.clock.now())
        if self.process_probe_override is not None:
            return self.process_probe_override
        rec = self.processes.get(identity.pid)
        if rec is None or not rec.alive:
            return ProcessProbeSnapshot(pid=identity.pid, exists=False)
        return ProcessProbeSnapshot(
            pid=rec.pid,
            exists=True,
            observed_pgid=rec.pgid,
            observed_start_time_ticks=rec.start_time_ticks,
            observed_session_id=rec.session_id,
        )

    def probe_process_group(self, pgid: int) -> ProcessGroupProbeResult:
        self._on_clock_tick(self.clock.now())
        if self.group_probe_override is not None:
            return self.group_probe_override
        if self.group_probe_status_override is not None:
            return ProcessGroupProbeResult(
                pgid=pgid,
                status=self.group_probe_status_override,
                alive_members=(),
                escaped_descendants_suspected=self.escaped_descendants_suspected,
                error_detail=self.group_probe_error_detail,
            )
        members = tuple(
            ProcessProbeSnapshot(
                pid=rec.pid,
                exists=True,
                observed_pgid=rec.pgid,
                observed_start_time_ticks=rec.start_time_ticks,
                observed_session_id=rec.session_id,
            )
            for rec in self.processes.values()
            if rec.alive and rec.pgid == pgid
        )
        return ProcessGroupProbeResult(
            pgid=pgid,
            status=GROUP_PROBE_OK,
            alive_members=members,
            escaped_descendants_suspected=self.escaped_descendants_suspected,
        )

    def send_group_signal(self, pgid: int, signal_name: str) -> SignalDeliveryResult:
        now = self.clock.now()
        self.signal_log.append((now, pgid, signal_name))

        if signal_name in self.fail_signals:
            return SignalDeliveryResult(
                pgid=pgid,
                signal_name=signal_name,
                delivered=False,
                error=self.fail_signals[signal_name],
            )

        if self.on_signal_hook is not None:
            self.on_signal_hook(pgid, signal_name)

        group_members = [
            rec for rec in self.processes.values() if rec.alive and rec.pgid == pgid
        ]
        if not group_members:
            return SignalDeliveryResult(
                pgid=pgid,
                signal_name=signal_name,
                delivered=False,
                already_gone=True,
            )

        for rec in group_members:
            if signal_name == SIGNAL_SIGTERM:
                if rec.ignore_sigterm:
                    continue
                if rec.exit_delay_after_sigterm <= 0:
                    rec.alive = False
                else:
                    rec.scheduled_exit_at = round(now + rec.exit_delay_after_sigterm, 9)
            elif signal_name == SIGNAL_SIGKILL:
                if rec.survive_sigkill:
                    continue
                if rec.exit_delay_after_sigkill <= 0:
                    rec.alive = False
                else:
                    rec.scheduled_exit_at = round(now + rec.exit_delay_after_sigkill, 9)

        return SignalDeliveryResult(
            pgid=pgid,
            signal_name=signal_name,
            delivered=True,
        )

    def is_worker_completed(self, worker_identity: ProcessIdentity) -> Tuple[bool, bool]:
        self._on_clock_tick(self.clock.now())
        if self.worker_complete_at is not None and self.clock.now() >= self.worker_complete_at:
            return (True, self.worker_result_valid)
        return (False, False)


# =============================================================================
# Kanıt Sınırı Yardımcıları (pgrep, PR_SET_PDEATHSIG ve Dürüst Özet)
# =============================================================================

def evaluate_pgrep_observation(
    observation: PgrepObservation,
    worker: ProcessIdentity,
) -> PgrepAssessment:
    """`pgrep` gözlemini değerlendirir; hiçbir koşulda PGID cleanup kanıtı saymaz.

    - Farklı PID eşleşmeleri `PGREP_FALSE_POSITIVE_NOT_PROOF` olarak ayrılır.
    - `exit_code > 1` (araç/sorgu hatası) fail-closed `PGREP_ERROR_UNVERIFIED` döner.
    - `exit_code == 1` (eşleşme yok) dahi PGID temizliği ispatı değildir.
    """
    if observation.exit_code > 1 or observation.exit_code < 0:
        return PgrepAssessment(
            status=REASON_PGREP_ERROR,
            is_valid_cleanup_proof=False,
            false_positive_pids=(),
            reason=f"pgrep çıkış kodu {observation.exit_code}; temizlik doğrulanamadı.",
        )

    false_positives = tuple(
        pid for pid in observation.matched_pids if pid != worker.pid and pid != worker.pgid
    )
    if false_positives:
        return PgrepAssessment(
            status=REASON_PGREP_FALSE_POSITIVE,
            is_valid_cleanup_proof=False,
            false_positive_pids=false_positives,
            reason=(
                "pgrep hedef işçi kimliğiyle ilgisiz PID(ler) eşleştirdi; "
                "yanlış pozitif nedeniyle sinyal gönderilemez ve kanıt sayılamaz."
            ),
        )

    if observation.exit_code == 0 and observation.matched_pids:
        return PgrepAssessment(
            status=REASON_PGREP_NOT_PROOF,
            is_valid_cleanup_proof=False,
            false_positive_pids=(),
            reason=(
                "pgrep olası canlı süreç eşleşmesi bildirdi ancak PID/start_time/PGID "
                "kimlik doğrulaması sağlamaz."
            ),
        )

    return PgrepAssessment(
        status=REASON_PGREP_NOT_PROOF,
        is_valid_cleanup_proof=False,
        false_positive_pids=(),
        reason=(
            "pgrep eşleşme bulamadı ancak ayrılmış oturum (start_new_session=True) "
            "PGID temizliğinin tek başına kanıtı değildir."
        ),
    )


def evaluate_pdeathsig_claim(
    *,
    has_detached_session: bool = True,
    may_spawn_descendants: bool = True,
) -> Dict[str, Any]:
    """`PR_SET_PDEATHSIG` mekanizmasının neden tek başına yeterli kanıt olmadığını döndürür."""
    gaps: List[str] = [
        "PR_SET_PDEATHSIG yalnızca doğrudan alt sürece sinyal iletir; torun süreçleri (descendants) kapsamaz.",
        "Parent, child prctl(PR_SET_PDEATHSIG) çağrısından önce SIGKILL alırsa yarış penceresi oluşur.",
    ]
    if has_detached_session:
        gaps.append(
            "start_new_session=True ile ayrılmış oturum/PGID grubunun tamamını sonlandırma garantisi vermez."
        )
    if may_spawn_descendants:
        gaps.append(
            "Alt sürecin başlattığı torun süreçler yeni PGID/oturum açarsa PR_SET_PDEATHSIG etkisiz kalır."
        )
    return {
        "status": REASON_PDEATHSIG_NOT_GROUP_PROOF,
        "is_valid_cleanup_proof": False,
        "real_hard_kill_cleanup_status": REAL_HARD_KILL_CLEANUP_STATUS,
        "real_run_gate": REAL_RUN_GATE_STATUS,
        "gaps": tuple(gaps),
    }


def build_honest_boundary_summary() -> Dict[str, Any]:
    """Bu modülün neyi doğrulayıp neyi hâlâ UNVERIFIED bıraktığını açıkça özetler."""
    return {
        "feature_enabled_by_default": FEATURE_ENABLED_DEFAULT,
        "configured_rlimit_as_mib": DEFAULT_RLIMIT_AS_MIB,
        "blocked_candidate_mib": BLOCKED_CANDIDATE_1152_MIB,
        "canonical_problem_sha256": CANONICAL_PROBLEM_SHA256,
        "real_hard_kill_cleanup_status": REAL_HARD_KILL_CLEANUP_STATUS,
        "real_run_gate": REAL_RUN_GATE_STATUS,
        "evidence_provenance": EVIDENCE_PROVENANCE_MOCK,
        "unverified_in_real_os": (
            "Gerçek Linux çekirdeğinde parent SIGKILL sonrası dış gözetmenin canlı süreç grubunu temizlemesi",
            "Gerçek /proc/<pid>/stat start_time_ticks okuma ve PID reuse yarışı",
            "Gerçek RLIMIT_AS=512 MiB etkili bellek uygulaması ve OOM davranışı",
            "PGID dışına kaçan (setsid) torun süreçlerin cgroup.kill olmadan temizlenmesi",
            "Lider süreç kaybolduğunda sayısal PGID sahipliği için pidfd/cgroup.kill gibi daha güçlü yaşam döngüsü sahipliği (lifecycle ownership) kanıtı",
            "Önbelleklenmiş mock cleanup sonucunun gerçek işletim sisteminde zamanla değişen süreç grubu durumunu garanti etmemesi",
            "Gerçek solver (CP-SAT / Adaptive LNS) ve 108 koşuluk matris yürütmesi",
        ),
        "gates_kept_closed": (
            "NO_REAL_RUN",
            "NO_REAL_SUBPROCESS",
            "NO_OS_SIGNAL",
            "NO_UVICORN_HTTP",
            "NO_SYSTEMD",
            "NO_CGROUP_WRITE",
            "512_MIB_UNCHANGED",
            "1152_BLOCKED",
            "108_RUN_NO_GO",
            "ISSUE_219_PLAN_ONLY",
            "NO_MERGE",
        ),
    }


# =============================================================================
# Dış Gözetmen (External Cleanup Supervisor — Varsayılan Pasif / Inert)
# =============================================================================

class ExternalCleanupSupervisor:
    """Parent SIGKILL sonrası worker PGID temizliğini modelleyen pasif gözetmen.

    Özellik bayrağı (`config.enabled`) varsayılan olarak `False` ve backend
    varsayılan olarak `InertSupervisionBackend`'dir. Canlı üretim yoluna
    (`qit_solver/http_execution.py`) bağlanmaz.
    """

    def __init__(
        self,
        config: Optional[CleanupSupervisionConfig] = None,
        *,
        backend: Optional[SupervisionBackend] = None,
        clock: Optional[ClockProtocol] = None,
    ) -> None:
        self.config = config if config is not None else CleanupSupervisionConfig()
        self.backend = backend if backend is not None else InertSupervisionBackend()
        self.clock = clock if clock is not None else FakeDeterministicClock()

        self._token_bound_identity: Dict[str, Tuple[int, int, int, int]] = {}
        self._cleanup_in_progress: Set[Tuple[str, int, int, int, int]] = set()
        self._completed_cleanups: Dict[Tuple[str, int, int, int, int], CleanupReport] = {}
        self._duplicate_counts: Dict[Tuple[str, int, int, int, int], int] = {}

    def _ensure_enabled(self) -> None:
        if not self.config.enabled:
            raise CleanupSupervisionBlockedError(
                f"{REASON_FEATURE_DISABLED}: Gözetmen varsayılan olarak pasiftir "
                "(enabled=False). NO_REAL_RUN sınırı korunur."
            )

    def _verify_worker_identity_before_signal(
        self,
        worker: ProcessIdentity,
    ) -> Tuple[bool, bool, Optional[str], bool, bool]:
        """Sinyal göndermeden önce PID/start_time/PGID/session_id kimliğini doğrular.

        Dönüş: `(yoklama_gecerli_mi, lider_dogrulandi_mi, hata_nedeni, pid_reused, pgid_identity_lost)`
        - Lider yoksa (`exists=False`) `lider_dogrulandi_mi=False` döner; grupta canlı
          üye varsa sayısal PGID sahipliği kanıtlanamadığı için sinyal gönderilmez.
        """
        snap = self.backend.probe_process(worker)
        if snap.probe_error is not None or snap.exists is None:
            return (False, False, REASON_CLEANUP_UNKNOWN, False, False)
        if snap.exists is True:
            if snap.pid != worker.pid:
                return (False, False, REASON_PGID_IDENTITY_LOST, False, True)
            if (
                snap.observed_start_time_ticks is None
                or snap.observed_pgid is None
                or snap.observed_session_id is None
            ):
                return (False, False, REASON_IDENTITY_PROBE_INCOMPLETE, False, True)
            if snap.observed_start_time_ticks != worker.start_time_ticks:
                return (False, False, REASON_PID_REUSED, True, False)
            if snap.observed_pgid != worker.pgid or snap.observed_session_id != worker.session_id:
                return (False, False, REASON_PGID_IDENTITY_LOST, False, True)
            return (True, True, None, False, False)
        return (True, False, None, False, False)

    def _check_group_members_identity(
        self,
        worker: ProcessIdentity,
        group_probe: ProcessGroupProbeResult,
    ) -> Tuple[bool, Optional[str], bool, bool]:
        """PGID/session_id yoklama sonucunun güvenilirliğini ve PID yeniden kullanımını denetler."""
        if group_probe.status == GROUP_PROBE_IDENTITY_LOST:
            return (False, REASON_PGID_IDENTITY_LOST, False, True)
        if group_probe.status != GROUP_PROBE_OK:
            return (False, REASON_CLEANUP_UNKNOWN, False, False)
        if group_probe.pgid != worker.pgid:
            return (False, REASON_PGID_IDENTITY_LOST, False, True)

        for member in group_probe.alive_members:
            if member.probe_error is not None or member.exists is not True:
                return (False, REASON_CLEANUP_UNKNOWN, False, False)
            if (
                member.observed_start_time_ticks is None
                or member.observed_pgid is None
                or member.observed_session_id is None
            ):
                return (False, REASON_IDENTITY_PROBE_INCOMPLETE, False, True)
            if member.pid == worker.pid and member.observed_start_time_ticks != worker.start_time_ticks:
                return (False, REASON_PID_REUSED, True, False)
            if member.observed_pgid != worker.pgid:
                return (False, REASON_PGID_IDENTITY_LOST, False, True)
            if member.observed_session_id != worker.session_id:
                return (False, REASON_PGID_IDENTITY_LOST, False, True)

        return (True, None, False, False)

    def _check_leader_absent_for_empty_group(
        self,
        worker: ProcessIdentity,
    ) -> Tuple[bool, Optional[str], bool, bool]:
        """Boş PGID raporlandığında lider sürecin gerçekten yok olduğunu doğrular.

        Lider canlı görünürken (`exists=True`) süreç grubu boş raporlanıyorsa bu
        çelişki (snapshot yarışı, yoklama hatası veya kimlik değişimi) nedeniyle
        `CLEANUP_VERIFIED_MOCK` üretilmez; fail-closed `CLEANUP_UNVERIFIED / STOP`
        uygulanır.

        Dönüş: `(tutarli_ve_bos_mu, hata_nedeni, pid_reused, pgid_identity_lost)`
        """
        ok, leader_alive, err_reason, pid_reused, pgid_lost = (
            self._verify_worker_identity_before_signal(worker)
        )
        if not ok:
            return (False, err_reason or REASON_CLEANUP_UNKNOWN, pid_reused, pgid_lost)
        if leader_alive:
            return (False, REASON_LEADER_ALIVE_GROUP_EMPTY, False, True)
        return (True, None, False, False)

    def stop_and_cleanup(
        self,
        worker: ProcessIdentity,
        *,
        trigger_reason: str = REASON_NONE,
    ) -> CleanupReport:
        """Doğrulanmış worker PGID için SIGTERM -> grace -> SIGKILL temizliğini yürütür.

        - Önbellek anahtarı tam değişmez kimliğe (`token_id, pid, pgid, start_time_ticks, session_id`)
          bağlıdır; aynı token başka kimlikle kullanılırsa fail-closed STOP döner ve sinyal göndermez.
        - Çift STOP / çift cleanup yarışlarında sinyal tekrarlamaz; aynı kimlikte grup durumu
          sonradan değişmişse (drift) eski PASS'i körü körüne döndürmez.
        - Lider kayıpsa ve grupta canlı üye varsa sahiplik kanıtlanamadığı için sinyal göndermeden
          fail-closed durur.
        - Lider canlı görünürken süreç grubu boş raporlanıyorsa çelişkili gözlem nedeniyle
          `CLEANUP_VERIFIED_MOCK` üretmez; sinyal göndermeden fail-closed STOP döner.
        - PID reuse, PGID/session_id uyumsuzluğu veya eksik yoklamada sinyal göndermeden durur.
        - Temizlik belirsizse veya torun süreç kalırsa `CLEANUP_UNVERIFIED` / `CLEANUP_FAILED` döner.
        """
        self._ensure_enabled()
        token = worker.token_id
        identity_tuple = worker.identity_tuple()
        cache_key = worker.cache_key()

        # 0. Aynı token_id farklı PID/PGID/start_time_ticks/session_id ile yeniden kullanılamaz.
        bound_identity = self._token_bound_identity.get(token)
        if bound_identity is not None and bound_identity != identity_tuple:
            prior_pid, prior_pgid, prior_start_ticks, prior_session_id = bound_identity
            return CleanupReport(
                cleanup_status=CLEANUP_UNVERIFIED,
                stop_required=True,
                reason=REASON_TOKEN_IDENTITY_MISMATCH,
                signals_sent=(),
                pid_reused_detected=(
                    worker.pid == prior_pid and worker.start_time_ticks != prior_start_ticks
                ),
                pgid_identity_lost=(
                    worker.pgid != prior_pgid or worker.session_id != prior_session_id
                ),
                cleanup_elapsed_seconds=0.0,
            )

        # 1. Çift cleanup / tamamlanmış cleanup idempotensi (tam kimlik eşleşmesiyle)
        if cache_key in self._completed_cleanups:
            self._duplicate_counts[cache_key] = self._duplicate_counts.get(cache_key, 0) + 1
            prior = self._completed_cleanups[cache_key]
            dup_calls = self._duplicate_counts[cache_key]
            if prior.cleanup_status == CLEANUP_VERIFIED_MOCK:
                # Kimlik değişmese bile gözlemlenen grup durumu zamanla değişmiş olabilir;
                # sinyal göndermeden yeniden yokla ve sapma varsa fail-closed düşür.
                drift_probe = self.backend.probe_process_group(worker.pgid)
                ok_grp, grp_reason, grp_reused, grp_lost = self._check_group_members_identity(
                    worker, drift_probe
                )
                if not ok_grp:
                    drifted = CleanupReport(
                        cleanup_status=CLEANUP_UNVERIFIED,
                        stop_required=True,
                        reason=grp_reason or REASON_STALE_CLEANUP_STATE_DRIFT,
                        signals_sent=prior.signals_sent,
                        escalated_to_sigkill=prior.escalated_to_sigkill,
                        pid_reused_detected=grp_reused,
                        pgid_identity_lost=grp_lost,
                        duplicate_cleanup_calls=dup_calls,
                        cleanup_elapsed_seconds=prior.cleanup_elapsed_seconds,
                    )
                    self._completed_cleanups[cache_key] = drifted
                    return drifted
                if drift_probe.alive_members or drift_probe.escaped_descendants_suspected:
                    drifted = CleanupReport(
                        cleanup_status=CLEANUP_UNVERIFIED,
                        stop_required=True,
                        reason=(
                            REASON_ESCAPED_PGID
                            if drift_probe.escaped_descendants_suspected
                            else REASON_STALE_CLEANUP_STATE_DRIFT
                        ),
                        signals_sent=prior.signals_sent,
                        escalated_to_sigkill=prior.escalated_to_sigkill,
                        residual_member_pids=tuple(m.pid for m in drift_probe.alive_members),
                        duplicate_cleanup_calls=dup_calls,
                        cleanup_elapsed_seconds=prior.cleanup_elapsed_seconds,
                    )
                    self._completed_cleanups[cache_key] = drifted
                    return drifted
                ok_leader_absent, cons_reason, cons_reused, cons_lost = (
                    self._check_leader_absent_for_empty_group(worker)
                )
                if not ok_leader_absent:
                    drifted = CleanupReport(
                        cleanup_status=CLEANUP_UNVERIFIED,
                        stop_required=True,
                        reason=cons_reason or REASON_STALE_CLEANUP_STATE_DRIFT,
                        signals_sent=prior.signals_sent,
                        escalated_to_sigkill=prior.escalated_to_sigkill,
                        pid_reused_detected=cons_reused,
                        pgid_identity_lost=cons_lost,
                        duplicate_cleanup_calls=dup_calls,
                        cleanup_elapsed_seconds=prior.cleanup_elapsed_seconds,
                    )
                    self._completed_cleanups[cache_key] = drifted
                    return drifted
            updated = replace(prior, duplicate_cleanup_calls=dup_calls)
            self._completed_cleanups[cache_key] = updated
            return updated

        # 2. Eşzamanlı / yeniden girişli (re-entrant) çift cleanup yarışı koruması
        if cache_key in self._cleanup_in_progress:
            self._duplicate_counts[cache_key] = self._duplicate_counts.get(cache_key, 0) + 1
            return CleanupReport(
                cleanup_status=CLEANUP_UNVERIFIED,
                stop_required=True,
                reason=REASON_CLEANUP_REENTRANT_RACE,
                duplicate_cleanup_calls=self._duplicate_counts[cache_key],
                cleanup_elapsed_seconds=0.0,
            )

        self._token_bound_identity[token] = identity_tuple
        self._cleanup_in_progress.add(cache_key)
        t_start = self.clock.now()
        signals_sent: List[str] = []
        escalated = False

        try:
            # 3. Sinyal öncesi lider kimlik kontrolü (PID reuse / PGID / session_id koruması)
            ok, leader_verified, err_reason, pid_reused, pgid_lost = (
                self._verify_worker_identity_before_signal(worker)
            )
            if not ok:
                report = CleanupReport(
                    cleanup_status=CLEANUP_UNVERIFIED,
                    stop_required=True,
                    reason=err_reason or REASON_CLEANUP_UNKNOWN,
                    signals_sent=tuple(signals_sent),
                    pid_reused_detected=pid_reused,
                    pgid_identity_lost=pgid_lost,
                    cleanup_elapsed_seconds=round(self.clock.now() - t_start, 9),
                )
                return self._finalize_cleanup(cache_key, report)

            # 4. İlk PGID grup yoklaması
            group_probe = self.backend.probe_process_group(worker.pgid)
            ok_grp, grp_reason, grp_reused, grp_lost = self._check_group_members_identity(
                worker, group_probe
            )
            if not ok_grp:
                report = CleanupReport(
                    cleanup_status=CLEANUP_UNVERIFIED,
                    stop_required=True,
                    reason=grp_reason or REASON_CLEANUP_UNKNOWN,
                    signals_sent=tuple(signals_sent),
                    pid_reused_detected=grp_reused,
                    pgid_identity_lost=grp_lost,
                    cleanup_elapsed_seconds=round(self.clock.now() - t_start, 9),
                )
                return self._finalize_cleanup(cache_key, report)

            if not group_probe.alive_members:
                if group_probe.escaped_descendants_suspected:
                    report = CleanupReport(
                        cleanup_status=CLEANUP_UNVERIFIED,
                        stop_required=True,
                        reason=REASON_ESCAPED_PGID,
                        signals_sent=tuple(signals_sent),
                        cleanup_elapsed_seconds=round(self.clock.now() - t_start, 9),
                    )
                    return self._finalize_cleanup(cache_key, report)
                if leader_verified:
                    report = CleanupReport(
                        cleanup_status=CLEANUP_UNVERIFIED,
                        stop_required=True,
                        reason=REASON_LEADER_ALIVE_GROUP_EMPTY,
                        signals_sent=tuple(signals_sent),
                        pgid_identity_lost=True,
                        cleanup_elapsed_seconds=round(self.clock.now() - t_start, 9),
                    )
                    return self._finalize_cleanup(cache_key, report)
                report = CleanupReport(
                    cleanup_status=CLEANUP_VERIFIED_MOCK,
                    stop_required=False,
                    reason=trigger_reason,
                    signals_sent=tuple(signals_sent),
                    cleanup_elapsed_seconds=round(self.clock.now() - t_start, 9),
                )
                return self._finalize_cleanup(cache_key, report)

            # 4b. Lider süreç kaybolduysa sayısal PGID sahipliği kanıtlanamaz -> sinyal göndermeden STOP
            if not leader_verified:
                report = CleanupReport(
                    cleanup_status=CLEANUP_UNVERIFIED,
                    stop_required=True,
                    reason=REASON_LEADER_MISSING_PGID_UNVERIFIED,
                    signals_sent=tuple(signals_sent),
                    pgid_identity_lost=True,
                    residual_member_pids=tuple(m.pid for m in group_probe.alive_members),
                    cleanup_elapsed_seconds=round(self.clock.now() - t_start, 9),
                )
                return self._finalize_cleanup(cache_key, report)

            # 5. Faz 1: SIGTERM gönderimi ve grace penceresi
            term_res = self.backend.send_group_signal(worker.pgid, SIGNAL_SIGTERM)
            signals_sent.append(SIGNAL_SIGTERM)
            if not term_res.delivered and not term_res.already_gone:
                report = CleanupReport(
                    cleanup_status=CLEANUP_FAILED,
                    stop_required=True,
                    reason=REASON_STOP_FAILED,
                    signals_sent=tuple(signals_sent),
                    residual_member_pids=tuple(m.pid for m in group_probe.alive_members),
                    cleanup_elapsed_seconds=round(self.clock.now() - t_start, 9),
                )
                return self._finalize_cleanup(cache_key, report)

            grace_deadline = round(self.clock.now() + self.config.sigterm_grace_seconds, 9)
            while True:
                group_probe = self.backend.probe_process_group(worker.pgid)
                ok_grp, grp_reason, grp_reused, grp_lost = self._check_group_members_identity(
                    worker, group_probe
                )
                if not ok_grp:
                    report = CleanupReport(
                        cleanup_status=CLEANUP_UNVERIFIED,
                        stop_required=True,
                        reason=grp_reason or REASON_CLEANUP_UNKNOWN,
                        signals_sent=tuple(signals_sent),
                        pid_reused_detected=grp_reused,
                        pgid_identity_lost=grp_lost,
                        cleanup_elapsed_seconds=round(self.clock.now() - t_start, 9),
                    )
                    return self._finalize_cleanup(cache_key, report)

                if not group_probe.alive_members:
                    if group_probe.escaped_descendants_suspected:
                        report = CleanupReport(
                            cleanup_status=CLEANUP_UNVERIFIED,
                            stop_required=True,
                            reason=REASON_ESCAPED_PGID,
                            signals_sent=tuple(signals_sent),
                            cleanup_elapsed_seconds=round(self.clock.now() - t_start, 9),
                        )
                        return self._finalize_cleanup(cache_key, report)
                    ok_leader_absent, cons_reason, cons_reused, cons_lost = (
                        self._check_leader_absent_for_empty_group(worker)
                    )
                    if not ok_leader_absent:
                        report = CleanupReport(
                            cleanup_status=CLEANUP_UNVERIFIED,
                            stop_required=True,
                            reason=cons_reason or REASON_CLEANUP_UNKNOWN,
                            signals_sent=tuple(signals_sent),
                            pid_reused_detected=cons_reused,
                            pgid_identity_lost=cons_lost,
                            cleanup_elapsed_seconds=round(self.clock.now() - t_start, 9),
                        )
                        return self._finalize_cleanup(cache_key, report)
                    report = CleanupReport(
                        cleanup_status=CLEANUP_VERIFIED_MOCK,
                        stop_required=False,
                        reason=trigger_reason,
                        signals_sent=tuple(signals_sent),
                        cleanup_elapsed_seconds=round(self.clock.now() - t_start, 9),
                    )
                    return self._finalize_cleanup(cache_key, report)

                if self.clock.now() >= grace_deadline:
                    break
                step = min(
                    self.config.poll_interval_seconds,
                    max(0.0, round(grace_deadline - self.clock.now(), 9)),
                )
                if step <= 0:
                    break
                self.clock.advance(step)

            # 6. Faz 2: SIGKILL yükseltmesi öncesi yeniden kimlik doğrulaması
            (
                ok_pre_kill,
                leader_verified_pre_kill,
                pre_kill_reason,
                pre_kill_reused,
                pre_kill_lost,
            ) = self._verify_worker_identity_before_signal(worker)
            if not ok_pre_kill:
                report = CleanupReport(
                    cleanup_status=CLEANUP_UNVERIFIED,
                    stop_required=True,
                    reason=pre_kill_reason or REASON_CLEANUP_UNKNOWN,
                    signals_sent=tuple(signals_sent),
                    pid_reused_detected=pre_kill_reused,
                    pgid_identity_lost=pre_kill_lost,
                    cleanup_elapsed_seconds=round(self.clock.now() - t_start, 9),
                )
                return self._finalize_cleanup(cache_key, report)

            if not leader_verified_pre_kill:
                report = CleanupReport(
                    cleanup_status=CLEANUP_UNVERIFIED,
                    stop_required=True,
                    reason=REASON_LEADER_MISSING_PGID_UNVERIFIED,
                    signals_sent=tuple(signals_sent),
                    escalated_to_sigkill=False,
                    pgid_identity_lost=True,
                    residual_member_pids=tuple(m.pid for m in group_probe.alive_members),
                    cleanup_elapsed_seconds=round(self.clock.now() - t_start, 9),
                )
                return self._finalize_cleanup(cache_key, report)

            escalated = True
            kill_res = self.backend.send_group_signal(worker.pgid, SIGNAL_SIGKILL)
            signals_sent.append(SIGNAL_SIGKILL)
            if not kill_res.delivered and not kill_res.already_gone:
                report = CleanupReport(
                    cleanup_status=CLEANUP_FAILED,
                    stop_required=True,
                    reason=REASON_STOP_FAILED,
                    signals_sent=tuple(signals_sent),
                    escalated_to_sigkill=True,
                    residual_member_pids=tuple(m.pid for m in group_probe.alive_members),
                    cleanup_elapsed_seconds=round(self.clock.now() - t_start, 9),
                )
                return self._finalize_cleanup(cache_key, report)

            kill_deadline = round(self.clock.now() + self.config.sigkill_confirm_seconds, 9)
            while True:
                group_probe = self.backend.probe_process_group(worker.pgid)
                ok_grp, grp_reason, grp_reused, grp_lost = self._check_group_members_identity(
                    worker, group_probe
                )
                if not ok_grp:
                    report = CleanupReport(
                        cleanup_status=CLEANUP_UNVERIFIED,
                        stop_required=True,
                        reason=grp_reason or REASON_CLEANUP_UNKNOWN,
                        signals_sent=tuple(signals_sent),
                        escalated_to_sigkill=True,
                        pid_reused_detected=grp_reused,
                        pgid_identity_lost=grp_lost,
                        cleanup_elapsed_seconds=round(self.clock.now() - t_start, 9),
                    )
                    return self._finalize_cleanup(cache_key, report)

                if not group_probe.alive_members:
                    if group_probe.escaped_descendants_suspected:
                        report = CleanupReport(
                            cleanup_status=CLEANUP_UNVERIFIED,
                            stop_required=True,
                            reason=REASON_ESCAPED_PGID,
                            signals_sent=tuple(signals_sent),
                            escalated_to_sigkill=True,
                            cleanup_elapsed_seconds=round(self.clock.now() - t_start, 9),
                        )
                        return self._finalize_cleanup(cache_key, report)
                    ok_leader_absent, cons_reason, cons_reused, cons_lost = (
                        self._check_leader_absent_for_empty_group(worker)
                    )
                    if not ok_leader_absent:
                        report = CleanupReport(
                            cleanup_status=CLEANUP_UNVERIFIED,
                            stop_required=True,
                            reason=cons_reason or REASON_CLEANUP_UNKNOWN,
                            signals_sent=tuple(signals_sent),
                            escalated_to_sigkill=True,
                            pid_reused_detected=cons_reused,
                            pgid_identity_lost=cons_lost,
                            cleanup_elapsed_seconds=round(self.clock.now() - t_start, 9),
                        )
                        return self._finalize_cleanup(cache_key, report)
                    report = CleanupReport(
                        cleanup_status=CLEANUP_VERIFIED_MOCK,
                        stop_required=False,
                        reason=trigger_reason,
                        signals_sent=tuple(signals_sent),
                        escalated_to_sigkill=True,
                        cleanup_elapsed_seconds=round(self.clock.now() - t_start, 9),
                    )
                    return self._finalize_cleanup(cache_key, report)

                if self.clock.now() >= kill_deadline:
                    break
                step = min(
                    self.config.poll_interval_seconds,
                    max(0.0, round(kill_deadline - self.clock.now(), 9)),
                )
                if step <= 0:
                    break
                self.clock.advance(step)

            # SIGKILL sonrası hâlâ kalan üyeler var -> fail-closed CLEANUP_FAILED
            report = CleanupReport(
                cleanup_status=CLEANUP_FAILED,
                stop_required=True,
                reason=REASON_RESIDUAL_DESCENDANTS,
                signals_sent=tuple(signals_sent),
                escalated_to_sigkill=escalated,
                residual_member_pids=tuple(m.pid for m in group_probe.alive_members),
                cleanup_elapsed_seconds=round(self.clock.now() - t_start, 9),
            )
            return self._finalize_cleanup(cache_key, report)
        finally:
            self._cleanup_in_progress.discard(cache_key)

    def _finalize_cleanup(
        self,
        cache_key: Tuple[str, int, int, int, int],
        report: CleanupReport,
    ) -> CleanupReport:
        dup_count = self._duplicate_counts.get(cache_key, 0)
        final_report = replace(report, duplicate_cleanup_calls=dup_count)
        self._completed_cleanups[cache_key] = final_report
        return final_report

    def supervise_run(
        self,
        parent: ProcessIdentity,
        worker: ProcessIdentity,
        *,
        run_index: int = 1,
    ) -> SupervisionRunReport:
        """Tekil worker yaşam döngüsünü parent kaybı, timeout ve cleanup için gözetler.

        Anti-terfi (anti-promotion) kuralı:
        Temizlik `CLEANUP_VERIFIED_MOCK` değilse, worker geçerli sonuç üretmiş olsa
        dahi çalıştırma kesinlikle başarıya (`COMPLETED_MOCK`) terfi ettirilmez.
        Önceki bir çalıştırmanın cleanup önbelleği veya token'ı ikinci koşuya miras bırakılamaz.
        """
        self._ensure_enabled()
        token = worker.token_id
        identity_tuple = worker.identity_tuple()
        cache_key = worker.cache_key()

        bound_identity = self._token_bound_identity.get(token)
        if bound_identity is not None:
            if bound_identity != identity_tuple:
                prior_pid, prior_pgid, prior_start_ticks, prior_session_id = bound_identity
                cleanup = CleanupReport(
                    cleanup_status=CLEANUP_UNVERIFIED,
                    stop_required=True,
                    reason=REASON_TOKEN_IDENTITY_MISMATCH,
                    signals_sent=(),
                    pid_reused_detected=(
                        worker.pid == prior_pid and worker.start_time_ticks != prior_start_ticks
                    ),
                    pgid_identity_lost=(
                        worker.pgid != prior_pgid or worker.session_id != prior_session_id
                    ),
                    cleanup_elapsed_seconds=0.0,
                )
                return SupervisionRunReport(
                    run_index=run_index,
                    outcome=OUTCOME_STOPPED_FAIL_CLOSED,
                    promoted_to_success=False,
                    can_start_next_run=False,
                    stop_reason=REASON_TOKEN_IDENTITY_MISMATCH,
                    parent_state_observed=PARENT_ALIVE,
                    parent_finally_executed=False,
                    worker_result_valid=False,
                    cleanup=cleanup,
                    elapsed_seconds=0.0,
                    configured_rlimit_as_mib=self.config.rlimit_as_mib,
                )
            if cache_key in self._completed_cleanups or cache_key in self._cleanup_in_progress:
                cleanup = CleanupReport(
                    cleanup_status=CLEANUP_UNVERIFIED,
                    stop_required=True,
                    reason=REASON_STALE_CLEANUP_REUSE_BLOCKED,
                    signals_sent=(),
                    cleanup_elapsed_seconds=0.0,
                )
                return SupervisionRunReport(
                    run_index=run_index,
                    outcome=OUTCOME_STOPPED_FAIL_CLOSED,
                    promoted_to_success=False,
                    can_start_next_run=False,
                    stop_reason=REASON_STALE_CLEANUP_REUSE_BLOCKED,
                    parent_state_observed=PARENT_ALIVE,
                    parent_finally_executed=False,
                    worker_result_valid=False,
                    cleanup=cleanup,
                    elapsed_seconds=0.0,
                    configured_rlimit_as_mib=self.config.rlimit_as_mib,
                )

        t_start = self.clock.now()
        deadline = round(t_start + self.config.wall_timeout_seconds, 9)

        parent_loss_reason_map = {
            PARENT_CANCELLED: REASON_PARENT_CANCELLED,
            PARENT_TERMINATED_SIGTERM: REASON_PARENT_SIGTERM,
            PARENT_KILLED_SIGKILL: REASON_PARENT_SIGKILL,
            PARENT_IDENTITY_LOST: REASON_PARENT_IDENTITY_LOST,
            PARENT_PID_REUSED: REASON_PARENT_PID_REUSED,
            PARENT_EXITED_CLEANLY: REASON_PARENT_IDENTITY_LOST,
        }

        while True:
            parent_state = self.backend.probe_parent(parent)
            if parent_state != PARENT_ALIVE:
                parent_finally_ran = parent_state not in (
                    PARENT_KILLED_SIGKILL,
                    PARENT_IDENTITY_LOST,
                    PARENT_PID_REUSED,
                )
                trigger = parent_loss_reason_map.get(parent_state, REASON_PARENT_IDENTITY_LOST)
                cleanup = self.stop_and_cleanup(worker, trigger_reason=trigger)
                stop_reason = (
                    trigger
                    if cleanup.cleanup_status == CLEANUP_VERIFIED_MOCK
                    else f"{trigger}:{cleanup.reason}"
                )
                return SupervisionRunReport(
                    run_index=run_index,
                    outcome=OUTCOME_STOPPED_FAIL_CLOSED,
                    promoted_to_success=False,
                    can_start_next_run=False,
                    stop_reason=stop_reason,
                    parent_state_observed=parent_state,
                    parent_finally_executed=parent_finally_ran,
                    worker_result_valid=False,
                    cleanup=cleanup,
                    elapsed_seconds=round(self.clock.now() - t_start, 9),
                    configured_rlimit_as_mib=self.config.rlimit_as_mib,
                )

            completed, result_valid = self.backend.is_worker_completed(worker)
            if completed:
                # Worker bittiğinde bile ayrılmış PGID içinde kalan torun süreç kontrolü yapılır.
                cleanup = self.stop_and_cleanup(worker, trigger_reason=REASON_NONE)
                cleanup_ok = (
                    cleanup.cleanup_status == CLEANUP_VERIFIED_MOCK
                    and not cleanup.stop_required
                )
                if result_valid and cleanup_ok:
                    return SupervisionRunReport(
                        run_index=run_index,
                        outcome=OUTCOME_COMPLETED_MOCK,
                        promoted_to_success=True,
                        can_start_next_run=True,
                        stop_reason=REASON_NONE,
                        parent_state_observed=parent_state,
                        parent_finally_executed=True,
                        worker_result_valid=True,
                        cleanup=cleanup,
                        elapsed_seconds=round(self.clock.now() - t_start, 9),
                        configured_rlimit_as_mib=self.config.rlimit_as_mib,
                    )

                # Anti-terfi: cleanup doğrulanmadıysa veya sonuç geçersizse fail-closed STOP
                stop_reason = (
                    cleanup.reason if not cleanup_ok else REASON_WORKER_FAILED
                )
                return SupervisionRunReport(
                    run_index=run_index,
                    outcome=OUTCOME_STOPPED_FAIL_CLOSED,
                    promoted_to_success=False,
                    can_start_next_run=False,
                    stop_reason=stop_reason,
                    parent_state_observed=parent_state,
                    parent_finally_executed=True,
                    worker_result_valid=result_valid,
                    cleanup=cleanup,
                    elapsed_seconds=round(self.clock.now() - t_start, 9),
                    configured_rlimit_as_mib=self.config.rlimit_as_mib,
                )

            if self.clock.now() >= deadline:
                cleanup = self.stop_and_cleanup(worker, trigger_reason=REASON_WALL_TIMEOUT)
                stop_reason = (
                    REASON_WALL_TIMEOUT
                    if cleanup.cleanup_status == CLEANUP_VERIFIED_MOCK
                    else f"{REASON_WALL_TIMEOUT}:{cleanup.reason}"
                )
                return SupervisionRunReport(
                    run_index=run_index,
                    outcome=OUTCOME_STOPPED_FAIL_CLOSED,
                    promoted_to_success=False,
                    can_start_next_run=False,
                    stop_reason=stop_reason,
                    parent_state_observed=parent_state,
                    parent_finally_executed=True,
                    worker_result_valid=False,
                    cleanup=cleanup,
                    elapsed_seconds=round(self.clock.now() - t_start, 9),
                    configured_rlimit_as_mib=self.config.rlimit_as_mib,
                )

            step = min(
                self.config.poll_interval_seconds,
                max(0.0, round(deadline - self.clock.now(), 9)),
            )
            if step <= 0:
                self.clock.advance(self.config.poll_interval_seconds)
            else:
                self.clock.advance(step)


# =============================================================================
# Ardışık Çalıştırma ve Çift Çalıştırma Öncesi STOP Kapısı
# =============================================================================

class SupervisionSessionGate:
    """Ardışık (en fazla 2) çalıştırma için fail-closed STOP kapısı.

    İlk çalıştırmada hata, timeout, parent kaybı veya doğrulanmamış cleanup olursa
    `stop_active=True` işaretlenir ve ikinci çalıştırma başlatılmadan engellenir.
    """

    def __init__(self, supervisor: ExternalCleanupSupervisor) -> None:
        self.supervisor = supervisor
        self.stop_active: bool = False
        self.stop_reason: str = REASON_NONE
        self.history: List[SupervisionRunReport] = []

    def execute_supervised_run(
        self,
        parent: ProcessIdentity,
        worker: ProcessIdentity,
    ) -> SupervisionRunReport:
        if self.stop_active:
            raise SupervisionStopActiveError(
                f"{REASON_DOUBLE_RUN_BLOCKED}: Önceki çalıştırmada STOP etkinleşti "
                f"(neden: {self.stop_reason}); yeni çalıştırma engellendi."
            )
        if len(self.history) >= self.supervisor.config.max_runs_per_session:
            self.stop_active = True
            self.stop_reason = REASON_MAX_RUNS_EXCEEDED
            raise SupervisionStopActiveError(
                f"{REASON_MAX_RUNS_EXCEEDED}: Oturum başına azami "
                f"{self.supervisor.config.max_runs_per_session} çalıştırma sınırı doldu."
            )

        run_index = len(self.history) + 1
        report = self.supervisor.supervise_run(parent, worker, run_index=run_index)
        self.history.append(report)

        if not report.can_start_next_run or report.outcome != OUTCOME_COMPLETED_MOCK:
            self.stop_active = True
            self.stop_reason = report.stop_reason

        return report
