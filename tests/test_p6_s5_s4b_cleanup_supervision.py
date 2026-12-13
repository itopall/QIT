"""P6/S5/S4-b: Parent hard-kill sonrası alt süreç temizliği gözetmeni için ağsız/süreçsiz mock testleri.

DEĞİŞTİRİLEMEZ TEST SINIRLARI (Issue #227):
- NO_REAL_RUN / NO_REAL_SUBPROCESS / NO_OS_SIGNAL / NO_UVICORN_HTTP / NO_SYSTEMD /
  NO_CGROUP_WRITE / 512_MIB_UNCHANGED / 1152_BLOCKED / 108_RUN_NO_GO.
- Gerçek `asyncio.create_subprocess_exec`, `subprocess.Popen`, `subprocess.run`,
  `os.kill`, `os.killpg`, `socket.connect`, `urllib.request.urlopen` çağrıları
  autouse fixture ile fail-fast engellenir.
- Bu testlerin PASS olması YALNIZCA saf bellek mock sözleşmesini doğrular;
  gerçek Linux çekirdeğinde parent SIGKILL cleanup kanıtı DEĞİLDİR
  (`HARD_KILL_CLEANUP_UNVERIFIED / REAL_RUN_BLOCKED`).
"""
from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import urllib.request

import pytest

from qit_solver.http_execution import ExecutionConfig
from qit_solver.p6_s5_cleanup_supervision import (
    BLOCKED_CANDIDATE_1152_MIB,
    CANONICAL_PROBLEM_SHA256,
    CLEANUP_FAILED,
    CLEANUP_UNVERIFIED,
    CLEANUP_VERIFIED_MOCK,
    DEFAULT_RLIMIT_AS_MIB,
    EVIDENCE_PROVENANCE_MOCK,
    FEATURE_ENABLED_DEFAULT,
    GROUP_PROBE_ERROR,
    GROUP_PROBE_IDENTITY_LOST,
    GROUP_PROBE_OK,
    GROUP_PROBE_UNKNOWN,
    OUTCOME_COMPLETED_MOCK,
    OUTCOME_STOPPED_FAIL_CLOSED,
    PARENT_CANCELLED,
    PARENT_IDENTITY_LOST,
    PARENT_KILLED_SIGKILL,
    PARENT_PID_REUSED,
    PARENT_TERMINATED_SIGTERM,
    REAL_HARD_KILL_CLEANUP_STATUS,
    REAL_RUN_GATE_STATUS,
    REASON_CLEANUP_REENTRANT_RACE,
    REASON_CLEANUP_UNKNOWN,
    REASON_DOUBLE_RUN_BLOCKED,
    REASON_ESCAPED_PGID,
    REASON_FEATURE_DISABLED,
    REASON_IDENTITY_PROBE_INCOMPLETE,
    REASON_LEADER_ALIVE_GROUP_EMPTY,
    REASON_LEADER_MISSING_PGID_UNVERIFIED,
    REASON_MAX_RUNS_EXCEEDED,
    REASON_PARENT_CANCELLED,
    REASON_PARENT_SIGKILL,
    REASON_PARENT_SIGTERM,
    REASON_PDEATHSIG_NOT_GROUP_PROOF,
    REASON_PGID_IDENTITY_LOST,
    REASON_PGREP_ERROR,
    REASON_PGREP_FALSE_POSITIVE,
    REASON_PGREP_NOT_PROOF,
    REASON_PID_REUSED,
    REASON_RESIDUAL_DESCENDANTS,
    REASON_STALE_CLEANUP_REUSE_BLOCKED,
    REASON_STALE_CLEANUP_STATE_DRIFT,
    REASON_STOP_FAILED,
    REASON_TOKEN_IDENTITY_MISMATCH,
    REASON_WALL_TIMEOUT,
    SIGNAL_SIGKILL,
    SIGNAL_SIGTERM,
    CleanupSupervisionBlockedError,
    CleanupSupervisionConfig,
    CleanupSupervisionConfigError,
    ExternalCleanupSupervisor,
    FakeDeterministicClock,
    FakeProcessRecord,
    InertSupervisionBackend,
    MockSupervisionBackend,
    PgrepObservation,
    ProcessGroupProbeResult,
    ProcessIdentity,
    ProcessProbeSnapshot,
    SupervisionSessionGate,
    SupervisionStopActiveError,
    build_honest_boundary_summary,
    evaluate_pdeathsig_claim,
    evaluate_pgrep_observation,
)


# =============================================================================
# Fail-Fast Gerçek OS / Alt Süreç / Sinyal / Ağ Engelleyici Fixture
# =============================================================================

@pytest.fixture(autouse=True)
def block_real_os_and_network_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test sürecinde gerçek alt süreç, sinyal ve ağ çağrılarını fail-fast engeller."""

    def _forbidden(name: str):
        def _raiser(*_args, **_kwargs):
            raise RuntimeError(
                f"NO_REAL_RUN ihlali: '{name}' gerçek çağrısı mock testlerinde yasaktır."
            )

        return _raiser

    async def _forbidden_async(*_args, **_kwargs):
        raise RuntimeError(
            "NO_REAL_RUN ihlali: async subprocess çağrısı mock testlerinde yasaktır."
        )

    monkeypatch.setattr(asyncio, "create_subprocess_exec", _forbidden_async)
    monkeypatch.setattr(asyncio, "create_subprocess_shell", _forbidden_async)
    monkeypatch.setattr(subprocess, "Popen", _forbidden("subprocess.Popen"))
    monkeypatch.setattr(subprocess, "run", _forbidden("subprocess.run"))
    monkeypatch.setattr(os, "kill", _forbidden("os.kill"))
    monkeypatch.setattr(os, "killpg", _forbidden("os.killpg"))
    monkeypatch.setattr(socket.socket, "connect", _forbidden("socket.connect"))
    monkeypatch.setattr(socket, "create_connection", _forbidden("socket.create_connection"))
    monkeypatch.setattr(urllib.request, "urlopen", _forbidden("urllib.request.urlopen"))


def _make_parent(pid: int = 1000, start_ticks: int = 100) -> ProcessIdentity:
    return ProcessIdentity(
        pid=pid,
        pgid=pid,
        start_time_ticks=start_ticks,
        session_id=pid,
        token_id=f"parent-{pid}",
        cmdline_hint="python3 parent_runner",
    )


def _make_worker(
    pid: int = 2000,
    start_ticks: int = 500,
    token_id: str = "run-1",
) -> ProcessIdentity:
    return ProcessIdentity(
        pid=pid,
        pgid=pid,  # start_new_session=True -> pgid == pid
        start_time_ticks=start_ticks,
        session_id=pid,
        token_id=token_id,
        cmdline_hint="python3 -m qit_solver.http_worker",
    )


def _enabled_config(**overrides) -> CleanupSupervisionConfig:
    params = dict(
        enabled=True,
        wall_timeout_seconds=5.0,
        sigterm_grace_seconds=0.3,
        sigkill_confirm_seconds=0.5,
        poll_interval_seconds=0.05,
        rlimit_as_mib=DEFAULT_RLIMIT_AS_MIB,
        max_runs_per_session=2,
        canonical_problem_sha256=CANONICAL_PROBLEM_SHA256,
    )
    params.update(overrides)
    return CleanupSupervisionConfig(**params)


# =============================================================================
# 1. Fail-Fast Engel, Inert Varsayılan ve Sabit/Sınır Korumaları
# =============================================================================

def test_fail_fast_guard_blocks_real_subprocess_signal_and_network():
    """Autouse koruyucu gerçek subprocess, kill/killpg ve ağ çağrılarını anında reddeder."""
    with pytest.raises(RuntimeError, match="NO_REAL_RUN"):
        subprocess.Popen(["true"])
    with pytest.raises(RuntimeError, match="NO_REAL_RUN"):
        os.kill(999999, 0)
    with pytest.raises(RuntimeError, match="NO_REAL_RUN"):
        os.killpg(999999, 0)
    with pytest.raises(RuntimeError, match="NO_REAL_RUN"):
        urllib.request.urlopen("http://127.0.0.1:8000/health")
    with pytest.raises(RuntimeError, match="NO_REAL_RUN"):
        socket.create_connection(("127.0.0.1", 8000), timeout=0.1)
    with pytest.raises(RuntimeError, match="NO_REAL_RUN"):
        asyncio.run(asyncio.create_subprocess_exec("true"))


def test_default_config_is_inert_and_preserves_512_mib_and_canonical_sha():
    """Varsayılan yapılandırma pasiftir (enabled=False) ve 512 MiB / SHA sınırını korur."""
    cfg = CleanupSupervisionConfig()
    assert cfg.enabled is False
    assert FEATURE_ENABLED_DEFAULT is False
    assert cfg.rlimit_as_mib == 512
    assert cfg.canonical_problem_sha256 == CANONICAL_PROBLEM_SHA256

    # Mevcut üretim ExecutionConfig değişmemiştir.
    prod_cfg = ExecutionConfig()
    assert prod_cfg.memory_mb == 1024  # #448 sahip kararı (önceki 512)
    assert prod_cfg.timeout_seconds == 30.0
    assert prod_cfg.max_timeout_seconds == 40.0  # #412 sahip kararı (önceki 120)
    assert prod_cfg.max_active == 2


def test_config_rejects_1152_mib_non_512_108_runs_and_bad_sha():
    """1152 MiB, 512 dışı limit, 108 koşu ve değiştirilmiş SHA fail-closed reddedilir."""
    with pytest.raises(CleanupSupervisionConfigError, match="1152_BLOCKED"):
        CleanupSupervisionConfig(rlimit_as_mib=BLOCKED_CANDIDATE_1152_MIB)
    with pytest.raises(CleanupSupervisionConfigError, match="512_MIB_UNCHANGED"):
        CleanupSupervisionConfig(rlimit_as_mib=256)
    with pytest.raises(CleanupSupervisionConfigError, match="108_RUN_NO_GO"):
        CleanupSupervisionConfig(max_runs_per_session=108)
    with pytest.raises(CleanupSupervisionConfigError, match="SHA-256"):
        CleanupSupervisionConfig(canonical_problem_sha256="0" * 64)


def test_inert_supervisor_and_inert_backend_block_execution_by_default():
    """Özellik pasifken ve varsayılan InertSupervisionBackend ile tüm çağrılar engellenir."""
    parent = _make_parent()
    worker = _make_worker()

    supervisor_default = ExternalCleanupSupervisor()
    with pytest.raises(CleanupSupervisionBlockedError, match=REASON_FEATURE_DISABLED):
        supervisor_default.supervise_run(parent, worker)
    with pytest.raises(CleanupSupervisionBlockedError, match=REASON_FEATURE_DISABLED):
        supervisor_default.stop_and_cleanup(worker)

    # enabled=True olsa bile varsayılan backend InertSupervisionBackend olduğundan engeller.
    supervisor_inert_backend = ExternalCleanupSupervisor(_enabled_config())
    with pytest.raises(CleanupSupervisionBlockedError, match="NO_REAL_RUN"):
        supervisor_inert_backend.supervise_run(parent, worker)

    inert = InertSupervisionBackend()
    with pytest.raises(CleanupSupervisionBlockedError, match="NO_REAL_RUN"):
        inert.probe_parent(parent)
    with pytest.raises(CleanupSupervisionBlockedError, match="NO_REAL_RUN"):
        inert.probe_process(worker)
    with pytest.raises(CleanupSupervisionBlockedError, match="NO_REAL_RUN"):
        inert.probe_process_group(worker.pgid)
    with pytest.raises(CleanupSupervisionBlockedError, match="NO_REAL_RUN"):
        inert.send_group_signal(worker.pgid, SIGNAL_SIGTERM)
    with pytest.raises(CleanupSupervisionBlockedError, match="NO_REAL_RUN"):
        inert.is_worker_completed(worker)


# =============================================================================
# 2. Normal Tamamlanma
# =============================================================================

def test_normal_completion_verified_in_mock_but_real_hard_kill_remains_unverified():
    """Normal tamamlanmada worker temiz çıkar; yine de gerçek OS kanıtı UNVERIFIED kalır."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    parent = _make_parent()
    worker = _make_worker()

    backend.register_process(
        FakeProcessRecord(pid=worker.pid, pgid=worker.pgid, start_time_ticks=worker.start_time_ticks, session_id=worker.session_id),
        is_worker=True,
    )
    backend.worker_complete_at = 0.25
    backend.worker_result_valid = True

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    report = supervisor.supervise_run(parent, worker)

    assert report.outcome == OUTCOME_COMPLETED_MOCK
    assert report.promoted_to_success is True
    assert report.can_start_next_run is True
    assert report.parent_finally_executed is True
    assert report.cleanup.cleanup_status == CLEANUP_VERIFIED_MOCK
    assert report.cleanup.signals_sent == ()
    assert backend.signal_log == []
    # Dürüst sınır: mock PASS olsa bile gerçek OS hard-kill UNVERIFIED ve gerçek koşu BLOCKED!
    assert report.real_hard_kill_cleanup_status == REAL_HARD_KILL_CLEANUP_STATUS
    assert report.real_run_gate == REAL_RUN_GATE_STATUS
    assert report.effective_rlimit_observation == "UNVERIFIED"
    assert report.evidence_provenance == EVIDENCE_PROVENANCE_MOCK


# =============================================================================
# 3. Parent Cancellation / SIGTERM / SIGKILL Modellemesi
# =============================================================================

@pytest.mark.parametrize(
    ("parent_event", "expected_reason", "expected_finally"),
    [
        (PARENT_CANCELLED, REASON_PARENT_CANCELLED, True),
        (PARENT_TERMINATED_SIGTERM, REASON_PARENT_SIGTERM, True),
        (PARENT_KILLED_SIGKILL, REASON_PARENT_SIGKILL, False),
    ],
)
def test_parent_loss_cancellation_sigterm_and_sigkill_cleanup(
    parent_event: str,
    expected_reason: str,
    expected_finally: bool,
):
    """Parent cancellation, SIGTERM ve SIGKILL durumlarında gözetmen worker PGID'yi temizler."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    parent = _make_parent()
    worker = _make_worker()

    backend.register_process(
        FakeProcessRecord(
            pid=worker.pid,
            pgid=worker.pgid,
            start_time_ticks=worker.start_time_ticks,
            session_id=worker.session_id,
            ignore_sigterm=(parent_event == PARENT_KILLED_SIGKILL),
        ),
        is_worker=True,
    )
    backend.schedule_parent_state(0.15, parent_event)

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    report = supervisor.supervise_run(parent, worker)

    assert report.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert report.promoted_to_success is False
    assert report.can_start_next_run is False
    assert report.parent_state_observed == parent_event
    assert report.parent_finally_executed is expected_finally
    assert report.stop_reason == expected_reason
    assert report.cleanup.cleanup_status == CLEANUP_VERIFIED_MOCK
    assert report.real_hard_kill_cleanup_status == REAL_HARD_KILL_CLEANUP_STATUS
    assert report.real_run_gate == REAL_RUN_GATE_STATUS

    if parent_event == PARENT_KILLED_SIGKILL:
        assert report.cleanup.escalated_to_sigkill is True
        assert report.cleanup.signals_sent == (SIGNAL_SIGTERM, SIGNAL_SIGKILL)
    else:
        assert report.cleanup.escalated_to_sigkill is False
        assert report.cleanup.signals_sent == (SIGNAL_SIGTERM,)


@pytest.mark.parametrize("parent_event", [PARENT_IDENTITY_LOST, PARENT_PID_REUSED])
def test_parent_identity_lost_or_reused_triggers_fail_closed_cleanup(parent_event: str):
    """Ana süreç kimliği kaybolursa veya PID'si yeniden kullanılırsa fail-closed cleanup yapılır."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    parent = _make_parent()
    worker = _make_worker()
    backend.register_process(
        FakeProcessRecord(pid=worker.pid, pgid=worker.pgid, start_time_ticks=worker.start_time_ticks, session_id=worker.session_id),
        is_worker=True,
    )
    backend.schedule_parent_state(0.1, parent_event)

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    report = supervisor.supervise_run(parent, worker)

    assert report.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert report.parent_finally_executed is False
    assert report.promoted_to_success is False
    assert report.can_start_next_run is False
    assert report.cleanup.signals_sent == (SIGNAL_SIGTERM,)


# =============================================================================
# 4. Descendant / PGID Kalıntısı ve Kaçan Torun Süreçler
# =============================================================================

def test_descendant_in_pgid_escalates_to_sigkill_and_clears_in_mock():
    """Doğrulanmış lider canlıyken PGID'deki torun süreç SIGTERM->SIGKILL ile temizlenir."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000)
    # Lider ve torun aynı doğrulanmış PGID=2000 / session_id=2000 içinde ve SIGTERM'i yok sayıyor.
    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True, ignore_sigterm=True),
        is_worker=True,
    )
    backend.register_process(
        FakeProcessRecord(pid=2001, pgid=2000, start_time_ticks=505, session_id=2000, alive=True, ignore_sigterm=True),
    )

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    cleanup = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)

    assert cleanup.cleanup_status == CLEANUP_VERIFIED_MOCK
    assert cleanup.escalated_to_sigkill is True
    assert cleanup.signals_sent == (SIGNAL_SIGTERM, SIGNAL_SIGKILL)
    assert cleanup.residual_member_pids == ()


def test_stubborn_descendant_surviving_sigkill_fails_closed():
    """SIGKILL sonrası hâlâ canlı kalan torun süreç (ör. D-state) CLEANUP_FAILED / STOP üretir."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    parent = _make_parent()
    worker = _make_worker(pid=2000)

    backend.register_process(
        FakeProcessRecord(
            pid=2000,
            pgid=2000,
            start_time_ticks=500,
            session_id=2000,
            alive=True,
            ignore_sigterm=True,
        ),
        is_worker=True,
    )
    backend.register_process(
        FakeProcessRecord(
            pid=2002,
            pgid=2000,
            start_time_ticks=510,
            session_id=2000,
            alive=True,
            ignore_sigterm=True,
            survive_sigkill=True,
        ),
    )
    backend.schedule_parent_state(0.1, PARENT_KILLED_SIGKILL)

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    report = supervisor.supervise_run(parent, worker)

    assert report.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert report.promoted_to_success is False
    assert report.can_start_next_run is False
    assert report.cleanup.cleanup_status == CLEANUP_FAILED
    assert report.cleanup.reason == REASON_RESIDUAL_DESCENDANTS
    assert report.cleanup.residual_member_pids == (2002,)
    assert report.cleanup.stop_required is True


def test_escaped_pgid_descendant_marks_cleanup_unverified_and_blocks_promotion():
    """PGID dışına kaçan (setsid) torun şüphesi CLEANUP_UNVERIFIED / STOP döner."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    parent = _make_parent()
    worker = _make_worker(pid=2000)
    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True),
        is_worker=True,
    )
    backend.worker_complete_at = 0.1
    backend.worker_result_valid = True
    backend.escaped_descendants_suspected = True

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    report = supervisor.supervise_run(parent, worker)

    assert report.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert report.promoted_to_success is False
    assert report.can_start_next_run is False
    assert report.cleanup.cleanup_status == CLEANUP_UNVERIFIED
    assert report.cleanup.reason == REASON_ESCAPED_PGID


# =============================================================================
# 5. Kimlik Kaybı ve PID Yeniden Kullanımı (PID Reuse)
# =============================================================================

def test_pid_reuse_before_signal_aborts_without_signaling_wrong_process():
    """Worker PID'si farklı start_time_ticks ile başka sürece geçtiyse sinyal GÖNDERİLMEZ."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000, start_ticks=500)

    # Aynı PID=2000 artık ilgisiz bir sürece (start_ticks=9999, pgid=8888) ait!
    backend.simulate_pid_reuse(2000, new_start_time_ticks=9999, new_pgid=8888)

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    cleanup = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)

    assert cleanup.cleanup_status == CLEANUP_UNVERIFIED
    assert cleanup.pid_reused_detected is True
    assert cleanup.reason == REASON_PID_REUSED
    assert cleanup.stop_required is True
    assert cleanup.signals_sent == ()
    assert backend.signal_log == []


def test_pid_reuse_during_grace_period_aborts_before_sigkill():
    """SIGTERM grace penceresinde PID yeniden kullanılırsa SIGKILL gönderilmeden durulur."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000, start_ticks=500)

    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True, ignore_sigterm=True),
        is_worker=True,
    )
    # Torun süreç PGID=2000'i canlı tutsun; SIGTERM sonrası lider PID=2000 başka sürece geçsin.
    backend.register_process(
        FakeProcessRecord(pid=2005, pgid=2000, start_time_ticks=501, session_id=2000, alive=True, ignore_sigterm=True),
    )

    def _reuse_after_sigterm(_pgid: int, sig: str) -> None:
        if sig == SIGNAL_SIGTERM:
            backend.simulate_pid_reuse(2000, new_start_time_ticks=7777, new_pgid=7777)

    backend.on_signal_hook = _reuse_after_sigterm

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    cleanup = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_WALL_TIMEOUT)

    assert cleanup.cleanup_status == CLEANUP_UNVERIFIED
    assert cleanup.pid_reused_detected is True
    assert cleanup.reason == REASON_PID_REUSED
    assert cleanup.signals_sent == (SIGNAL_SIGTERM,)
    assert cleanup.escalated_to_sigkill is False


def test_pgid_identity_loss_aborts_fail_closed():
    """PGID kimliği kaybolduğunda sinyal gönderilmez ve CLEANUP_UNVERIFIED döner."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000, start_ticks=500)
    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True),
        is_worker=True,
    )
    backend.group_probe_status_override = GROUP_PROBE_IDENTITY_LOST

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    cleanup = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)

    assert cleanup.cleanup_status == CLEANUP_UNVERIFIED
    assert cleanup.pgid_identity_lost is True
    assert cleanup.reason == REASON_PGID_IDENTITY_LOST
    assert cleanup.signals_sent == ()
    assert backend.signal_log == []


# =============================================================================
# 6. Stop Başarısızlığı ve Timeout / Escalation
# =============================================================================

def test_stop_sigterm_failure_marks_cleanup_failed():
    """SIGTERM gönderimi başarısız olursa (ör. EPERM) CLEANUP_FAILED / STOP döner."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000)
    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True),
        is_worker=True,
    )
    backend.fail_signals[SIGNAL_SIGTERM] = "EPERM: operation not permitted"

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    cleanup = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_WALL_TIMEOUT)

    assert cleanup.cleanup_status == CLEANUP_FAILED
    assert cleanup.reason == REASON_STOP_FAILED
    assert cleanup.stop_required is True
    assert cleanup.signals_sent == (SIGNAL_SIGTERM,)


def test_stop_sigkill_failure_after_escalation_marks_cleanup_failed():
    """SIGTERM etkisiz kalıp SIGKILL gönderimi başarısız olursa CLEANUP_FAILED / STOP döner."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000)
    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True, ignore_sigterm=True),
        is_worker=True,
    )
    backend.fail_signals[SIGNAL_SIGKILL] = "EIO: simulated kill failure"

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    cleanup = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_WALL_TIMEOUT)

    assert cleanup.cleanup_status == CLEANUP_FAILED
    assert cleanup.reason == REASON_STOP_FAILED
    assert cleanup.escalated_to_sigkill is True
    assert cleanup.signals_sent == (SIGNAL_SIGTERM, SIGNAL_SIGKILL)


def test_wall_timeout_triggers_sigterm_then_sigkill_escalation_with_fake_clock():
    """Wall-clock timeout aşıldığında deterministik saat ile SIGTERM -> grace -> SIGKILL işler."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    parent = _make_parent()
    worker = _make_worker(pid=2000)
    backend.register_process(
        FakeProcessRecord(
            pid=2000,
            pgid=2000,
            start_time_ticks=500,
            session_id=2000,
            alive=True,
            ignore_sigterm=True,
            exit_delay_after_sigkill=0.1,
        ),
        is_worker=True,
    )

    cfg = _enabled_config(wall_timeout_seconds=1.0, sigterm_grace_seconds=0.3, sigkill_confirm_seconds=0.5)
    supervisor = ExternalCleanupSupervisor(cfg, backend=backend, clock=clock)
    report = supervisor.supervise_run(parent, worker)

    assert report.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert report.stop_reason == REASON_WALL_TIMEOUT
    assert report.promoted_to_success is False
    assert report.can_start_next_run is False
    assert report.cleanup.cleanup_status == CLEANUP_VERIFIED_MOCK
    assert report.cleanup.escalated_to_sigkill is True
    assert report.cleanup.signals_sent == (SIGNAL_SIGTERM, SIGNAL_SIGKILL)
    assert len(backend.signal_log) == 2
    t_term, pgid_term, sig_term = backend.signal_log[0]
    t_kill, pgid_kill, sig_kill = backend.signal_log[1]
    assert (pgid_term, sig_term) == (2000, SIGNAL_SIGTERM)
    assert (pgid_kill, sig_kill) == (2000, SIGNAL_SIGKILL)
    assert t_term == pytest.approx(1.0)
    assert t_kill == pytest.approx(1.3)


# =============================================================================
# 7. pgrep Yanlış Pozitif / Non-Proof ve PR_SET_PDEATHSIG Sınırı
# =============================================================================

def test_pgrep_false_positive_and_non_proof_never_accepted_as_cleanup_proof():
    """pgrep yanlış pozitif, boş çıkış veya hata durumlarının hiçbiri cleanup kanıtı değildir."""
    worker = _make_worker(pid=2000)

    # Yanlış pozitif: ilgisiz süreçler eşleşiyor
    fp = evaluate_pgrep_observation(
        PgrepObservation(pattern="[q]it_solver.http_worker", exit_code=0, matched_pids=(9001, 9002)),
        worker,
    )
    assert fp.status == REASON_PGREP_FALSE_POSITIVE
    assert fp.is_valid_cleanup_proof is False
    assert fp.false_positive_pids == (9001, 9002)

    # Eşleşme yok (exit_code=1) -> yine de PGID cleanup ispatı DEĞİLDİR!
    no_match = evaluate_pgrep_observation(
        PgrepObservation(pattern="[q]it_solver.http_worker", exit_code=1, matched_pids=()),
        worker,
    )
    assert no_match.status == REASON_PGREP_NOT_PROOF
    assert no_match.is_valid_cleanup_proof is False

    # pgrep araç hatası (exit_code=2) -> fail-closed
    err = evaluate_pgrep_observation(
        PgrepObservation(pattern="[q]it_solver.http_worker", exit_code=2, matched_pids=()),
        worker,
    )
    assert err.status == REASON_PGREP_ERROR
    assert err.is_valid_cleanup_proof is False


def test_pdeathsig_claim_is_rejected_as_group_cleanup_proof():
    """PR_SET_PDEATHSIG tek başına torun/PGID cleanup kanıtı sayılmaz."""
    res = evaluate_pdeathsig_claim(has_detached_session=True, may_spawn_descendants=True)
    assert res["status"] == REASON_PDEATHSIG_NOT_GROUP_PROOF
    assert res["is_valid_cleanup_proof"] is False
    assert res["real_hard_kill_cleanup_status"] == REAL_HARD_KILL_CLEANUP_STATUS
    assert res["real_run_gate"] == REAL_RUN_GATE_STATUS
    assert len(res["gaps"]) >= 3


# =============================================================================
# 8. Cleanup Bilinmiyor ve Anti-Terfi (Başarıya Terfi Ettirmeme)
# =============================================================================

@pytest.mark.parametrize(
    ("probe_override", "group_override"),
    [
        (ProcessProbeSnapshot(pid=2000, exists=None, probe_error="EACCES"), None),
        (None, GROUP_PROBE_UNKNOWN),
        (None, GROUP_PROBE_ERROR),
    ],
)
def test_cleanup_unknown_blocks_promotion_even_when_worker_result_is_valid(
    probe_override,
    group_override,
):
    """Worker geçerli sonuç döndürse bile cleanup bilinmiyorsa başarıya terfi ettirilmez."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    parent = _make_parent()
    worker = _make_worker(pid=2000)

    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True),
        is_worker=True,
    )
    backend.worker_complete_at = 0.1
    backend.worker_result_valid = True
    backend.process_probe_override = probe_override
    backend.group_probe_status_override = group_override

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    report = supervisor.supervise_run(parent, worker)

    assert report.worker_result_valid is True
    assert report.cleanup.cleanup_status == CLEANUP_UNVERIFIED
    assert report.cleanup.reason == REASON_CLEANUP_UNKNOWN
    assert report.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert report.promoted_to_success is False
    assert report.can_start_next_run is False


# =============================================================================
# 9. Çift Çalıştırmadan Önce STOP (SupervisionSessionGate)
# =============================================================================

def test_stop_before_second_run_blocks_second_worker():
    """İlk çalıştırmada STOP / CLEANUP_UNVERIFIED oluşursa ikinci çalıştırma başlatılmadan engellenir."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    parent = _make_parent()
    worker1 = _make_worker(pid=2000, token_id="run-1")
    worker2 = _make_worker(pid=3000, token_id="run-2")

    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True),
        is_worker=True,
    )
    backend.schedule_parent_state(0.1, PARENT_KILLED_SIGKILL)

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    gate = SupervisionSessionGate(supervisor)

    report1 = gate.execute_supervised_run(parent, worker1)
    assert report1.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert gate.stop_active is True

    with pytest.raises(SupervisionStopActiveError, match=REASON_DOUBLE_RUN_BLOCKED):
        gate.execute_supervised_run(parent, worker2)

    assert len(gate.history) == 1


def test_session_gate_allows_two_clean_mock_runs_and_blocks_third():
    """Temiz tamamlanan en fazla 2 mock çalıştırma sonrası 3. çalıştırma engellenir."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    parent = _make_parent()
    supervisor = ExternalCleanupSupervisor(_enabled_config(max_runs_per_session=2), backend=backend, clock=clock)
    gate = SupervisionSessionGate(supervisor)

    for idx, pid in enumerate((2000, 3000), start=1):
        worker = _make_worker(pid=pid, start_ticks=500 + idx, token_id=f"run-{idx}")
        backend.register_process(
            FakeProcessRecord(pid=pid, pgid=pid, start_time_ticks=500 + idx, session_id=pid, alive=True),
            is_worker=True,
        )
        backend.worker_complete_at = round(clock.now() + 0.1, 9)
        backend.worker_result_valid = True
        rep = gate.execute_supervised_run(parent, worker)
        assert rep.outcome == OUTCOME_COMPLETED_MOCK
        assert rep.run_index == idx

    worker3 = _make_worker(pid=4000, start_ticks=503, token_id="run-3")
    with pytest.raises(SupervisionStopActiveError, match=REASON_MAX_RUNS_EXCEEDED):
        gate.execute_supervised_run(parent, worker3)


# =============================================================================
# 10. Çift STOP / Çift Cleanup Yarışları
# =============================================================================

def test_double_cleanup_is_idempotent_and_sends_no_duplicate_signals():
    """Ardışık çift cleanup çağrısında ikinci çağrı sinyal tekrarlamaz ve önceki durumu korur."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000, token_id="dup-1")
    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True),
        is_worker=True,
    )

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    first = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)
    second = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)

    assert first.cleanup_status == CLEANUP_VERIFIED_MOCK
    assert first.duplicate_cleanup_calls == 0
    assert second.cleanup_status == CLEANUP_VERIFIED_MOCK
    assert second.duplicate_cleanup_calls == 1
    assert len(backend.signal_log) == 1  # İkinci çağrı ek sinyal göndermedi


def test_double_cleanup_preserves_fail_closed_status_after_failed_first_cleanup():
    """İlk cleanup başarısız olduysa ikinci cleanup bunu başarıya çevirmez ve sinyal tekrarlamaz."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000, token_id="dup-fail-1")
    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True),
        is_worker=True,
    )
    backend.fail_signals[SIGNAL_SIGTERM] = "EPERM: simulated failure"

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    first = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)
    second = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)

    assert first.cleanup_status == CLEANUP_FAILED
    assert second.cleanup_status == CLEANUP_FAILED
    assert second.stop_required is True
    assert second.duplicate_cleanup_calls == 1
    assert len(backend.signal_log) == 1


def test_reentrant_concurrent_cleanup_race_is_safe_and_non_duplicating():
    """Cleanup devam ederken yeniden girişli (re-entrant) ikinci cleanup sinyal tekrarlamaz."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000, token_id="race-1")
    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True),
        is_worker=True,
    )

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    inner_reports = []

    def _trigger_reentrant(_pgid: int, _sig: str) -> None:
        inner_reports.append(
            supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)
        )

    backend.on_signal_hook = _trigger_reentrant
    outer = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)

    assert len(inner_reports) == 1
    assert inner_reports[0].cleanup_status == CLEANUP_UNVERIFIED
    assert inner_reports[0].reason == REASON_CLEANUP_REENTRANT_RACE
    assert inner_reports[0].signals_sent == ()
    assert outer.cleanup_status == CLEANUP_VERIFIED_MOCK
    assert outer.duplicate_cleanup_calls == 1
    assert len(backend.signal_log) == 1


# =============================================================================
# 11. Dürüst Kanıt Sınırı Özeti
# =============================================================================

def test_honest_boundary_summary_reports_unverified_real_hard_kill_and_closed_gates():
    """Dürüst kanıt özeti gerçek hard-kill durumunu UNVERIFIED ve kapalı kapıları açık tutar."""
    summary = build_honest_boundary_summary()
    assert summary["feature_enabled_by_default"] is False
    assert summary["configured_rlimit_as_mib"] == 512
    assert summary["blocked_candidate_mib"] == 1152
    assert summary["canonical_problem_sha256"] == CANONICAL_PROBLEM_SHA256
    assert summary["real_hard_kill_cleanup_status"] == REAL_HARD_KILL_CLEANUP_STATUS
    assert summary["real_run_gate"] == REAL_RUN_GATE_STATUS
    assert "NO_REAL_RUN" in summary["gates_kept_closed"]
    assert "108_RUN_NO_GO" in summary["gates_kept_closed"]
    assert "512_MIB_UNCHANGED" in summary["gates_kept_closed"]
    assert "1152_BLOCKED" in summary["gates_kept_closed"]
    assert "NO_MERGE" in summary["gates_kept_closed"]
    assert any("lifecycle ownership" in item for item in summary["unverified_in_real_os"])
    assert any("Önbelleklenmiş mock cleanup" in item for item in summary["unverified_in_real_os"])


# =============================================================================
# 12. P6S4B-01: Eski Cleanup Sonucunun Yeni Süreç İçin Yeniden Kullanılmasını Engelleme
# =============================================================================

def test_p6s4b_01_same_token_different_pid_does_not_reuse_cleanup_cache():
    """Aynı token_id farklı PID ile kullanılırsa eski CLEANUP_VERIFIED_MOCK döndürülmez."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker1 = _make_worker(pid=2000, start_ticks=500, token_id="shared-token")
    worker2 = _make_worker(pid=2001, start_ticks=500, token_id="shared-token")

    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True),
        is_worker=True,
    )
    backend.register_process(
        FakeProcessRecord(pid=2001, pgid=2001, start_time_ticks=500, session_id=2001, alive=True),
    )

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    first = supervisor.stop_and_cleanup(worker1, trigger_reason=REASON_PARENT_SIGKILL)
    assert first.cleanup_status == CLEANUP_VERIFIED_MOCK
    assert len(backend.signal_log) == 1

    second = supervisor.stop_and_cleanup(worker2, trigger_reason=REASON_PARENT_SIGKILL)
    assert second.cleanup_status == CLEANUP_UNVERIFIED
    assert second.stop_required is True
    assert second.reason == REASON_TOKEN_IDENTITY_MISMATCH
    assert second.signals_sent == ()
    assert len(backend.signal_log) == 1  # Yeni sürece sinyal gönderilmedi
    assert backend.processes[2001].alive is True


def test_p6s4b_01_same_token_same_pid_different_start_ticks_fails_closed():
    """Aynı token_id ve aynı PID farklı start_time_ticks ile gelirse fail-closed STOP döner."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker1 = _make_worker(pid=2000, start_ticks=500, token_id="shared-pid-token")
    worker2 = _make_worker(pid=2000, start_ticks=999, token_id="shared-pid-token")

    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True),
        is_worker=True,
    )

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    first = supervisor.stop_and_cleanup(worker1, trigger_reason=REASON_PARENT_SIGKILL)
    assert first.cleanup_status == CLEANUP_VERIFIED_MOCK
    assert len(backend.signal_log) == 1

    # PID 2000 farklı başlangıç zamanıyla yeni süreç olarak ortaya çıkıyor.
    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=999, session_id=2000, alive=True),
        is_worker=True,
    )
    second = supervisor.stop_and_cleanup(worker2, trigger_reason=REASON_PARENT_SIGKILL)
    assert second.cleanup_status == CLEANUP_UNVERIFIED
    assert second.stop_required is True
    assert second.pid_reused_detected is True
    assert second.reason == REASON_TOKEN_IDENTITY_MISMATCH
    assert second.signals_sent == ()
    assert len(backend.signal_log) == 1
    assert backend.processes[2000].alive is True


@pytest.mark.parametrize(
    ("pgid2", "session2"),
    [
        (2999, 2000),  # Farklı PGID
        (2000, 2999),  # Farklı session_id
    ],
)
def test_p6s4b_01_same_token_different_pgid_or_session_id_fails_closed(pgid2: int, session2: int):
    """Aynı token_id farklı PGID veya session_id ile çağrılırsa eski sonuç kullanılmaz."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker1 = _make_worker(pid=2000, start_ticks=500, token_id="shared-pgid-token")
    worker2 = ProcessIdentity(
        pid=2000,
        pgid=pgid2,
        start_time_ticks=500,
        session_id=session2,
        token_id="shared-pgid-token",
        cmdline_hint="python3 -m qit_solver.http_worker",
    )

    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True),
        is_worker=True,
    )

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    first = supervisor.stop_and_cleanup(worker1, trigger_reason=REASON_PARENT_SIGKILL)
    assert first.cleanup_status == CLEANUP_VERIFIED_MOCK

    second = supervisor.stop_and_cleanup(worker2, trigger_reason=REASON_PARENT_SIGKILL)
    assert second.cleanup_status == CLEANUP_UNVERIFIED
    assert second.stop_required is True
    assert second.pgid_identity_lost is True
    assert second.reason == REASON_TOKEN_IDENTITY_MISMATCH
    assert second.signals_sent == ()
    assert len(backend.signal_log) == 1


@pytest.mark.parametrize(
    ("second_worker_factory", "expected_reason"),
    [
        (lambda: _make_worker(pid=3000, start_ticks=600, token_id="run-1"), REASON_TOKEN_IDENTITY_MISMATCH),
        (lambda: _make_worker(pid=2000, start_ticks=999, token_id="run-1"), REASON_TOKEN_IDENTITY_MISMATCH),
        (lambda: _make_worker(pid=2000, start_ticks=500, token_id="run-1"), REASON_STALE_CLEANUP_REUSE_BLOCKED),
    ],
)
def test_p6s4b_01_session_gate_second_run_never_inherits_prior_cleanup_pass(
    second_worker_factory,
    expected_reason: str,
):
    """SupervisionSessionGate ikinci koşuda asla eski cleanup PASS sonucunu miras almaz."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    parent = _make_parent()
    supervisor = ExternalCleanupSupervisor(_enabled_config(max_runs_per_session=2), backend=backend, clock=clock)
    gate = SupervisionSessionGate(supervisor)

    worker1 = _make_worker(pid=2000, start_ticks=500, token_id="run-1")
    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True),
        is_worker=True,
    )
    backend.worker_complete_at = 0.1
    backend.worker_result_valid = True

    rep1 = gate.execute_supervised_run(parent, worker1)
    assert rep1.outcome == OUTCOME_COMPLETED_MOCK
    assert rep1.promoted_to_success is True
    assert rep1.can_start_next_run is True

    # İkinci koşu aynı token_id veya aynı kimlikle gelirse eski PASS miras alınamaz!
    worker2 = second_worker_factory()
    backend.register_process(
        FakeProcessRecord(
            pid=worker2.pid,
            pgid=worker2.pgid,
            start_time_ticks=worker2.start_time_ticks,
            session_id=worker2.session_id,
            alive=True,
        ),
        is_worker=True,
    )
    backend.worker_complete_at = round(clock.now() + 0.1, 9)
    backend.worker_result_valid = True

    rep2 = gate.execute_supervised_run(parent, worker2)
    assert rep2.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep2.promoted_to_success is False
    assert rep2.can_start_next_run is False
    assert rep2.stop_reason == expected_reason
    assert rep2.cleanup.cleanup_status == CLEANUP_UNVERIFIED
    assert rep2.cleanup.stop_required is True
    assert rep2.cleanup.signals_sent == ()
    assert gate.stop_active is True
    assert backend.signal_log == []


@pytest.mark.parametrize(
    ("drift_mode", "expected_reason"),
    [
        ("new_member", REASON_STALE_CLEANUP_STATE_DRIFT),
        ("probe_unknown", REASON_CLEANUP_UNKNOWN),
        ("escaped", REASON_ESCAPED_PGID),
    ],
)
def test_p6s4b_01_same_identity_group_state_drift_invalidates_cached_pass(
    drift_mode: str,
    expected_reason: str,
):
    """Aynı kimlikle tekrar cleanup çağrısında grup durumu değiştiyse eski PASS döndürülmez."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000, start_ticks=500, token_id="drift-1")
    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True),
        is_worker=True,
    )

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    first = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)
    assert first.cleanup_status == CLEANUP_VERIFIED_MOCK
    assert len(backend.signal_log) == 1

    # Zamanla gözlemlenen grup durumu değişiyor (drift).
    if drift_mode == "new_member":
        backend.register_process(
            FakeProcessRecord(pid=2050, pgid=2000, start_time_ticks=700, session_id=2000, alive=True),
        )
    elif drift_mode == "probe_unknown":
        backend.group_probe_status_override = GROUP_PROBE_UNKNOWN
    elif drift_mode == "escaped":
        backend.escaped_descendants_suspected = True

    second = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)
    assert second.cleanup_status == CLEANUP_UNVERIFIED
    assert second.stop_required is True
    assert second.reason == expected_reason
    assert second.duplicate_cleanup_calls == 1
    assert len(backend.signal_log) == 1  # Ek sinyal gönderilmedi


# =============================================================================
# 13. P6S4B-02: Lider Kaybı, PGID/Session Doğrulama ve Eksik Kimlik Yoklaması
# =============================================================================

def test_p6s4b_02_missing_leader_with_unrelated_group_reusing_pgid_sends_no_signal():
    """Lider kayıpken aynı sayısal PGID'yi kullanan başka gruba sinyal GÖNDERİLMEZ."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000, start_ticks=500, token_id="missing-leader-reused-pgid")

    # Lider (pid=2000) artık yok; başka bir oturum/grup (session_id=4001) aynı PGID=2000'i kullanıyor.
    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=False),
        is_worker=True,
    )
    backend.register_process(
        FakeProcessRecord(pid=4001, pgid=2000, start_time_ticks=8888, session_id=4001, alive=True),
    )

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    cleanup = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)

    assert cleanup.cleanup_status == CLEANUP_UNVERIFIED
    assert cleanup.stop_required is True
    assert cleanup.pgid_identity_lost is True
    assert cleanup.reason == REASON_PGID_IDENTITY_LOST
    assert cleanup.signals_sent == ()
    assert backend.signal_log == []
    assert backend.processes[4001].alive is True


def test_p6s4b_02_missing_leader_with_same_session_pgid_member_sends_no_signal():
    """Lider kayıpken aynı PGID/session içinde üye kalsa bile sahiplik kanıtsızdır -> sinyal YOK."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000, start_ticks=500, token_id="missing-leader-same-session")

    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=False),
        is_worker=True,
    )
    backend.register_process(
        FakeProcessRecord(pid=2001, pgid=2000, start_time_ticks=505, session_id=2000, alive=True),
    )

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    cleanup = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)

    assert cleanup.cleanup_status == CLEANUP_UNVERIFIED
    assert cleanup.stop_required is True
    assert cleanup.pgid_identity_lost is True
    assert cleanup.reason == REASON_LEADER_MISSING_PGID_UNVERIFIED
    assert cleanup.residual_member_pids == (2001,)
    assert cleanup.signals_sent == ()
    assert backend.signal_log == []
    assert backend.processes[2001].alive is True


def test_p6s4b_02_group_probe_wrong_pgid_aborts_without_signal():
    """probe_process_group yanlış PGID döndürürse sinyal göndermeden fail-closed STOP döner."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000, start_ticks=500, token_id="wrong-group-pgid")
    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True),
        is_worker=True,
    )
    backend.group_probe_override = ProcessGroupProbeResult(
        pgid=9999,
        status=GROUP_PROBE_OK,
        alive_members=(
            ProcessProbeSnapshot(
                pid=2000,
                exists=True,
                observed_pgid=2000,
                observed_start_time_ticks=500,
                observed_session_id=2000,
            ),
        ),
    )

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    cleanup = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)

    assert cleanup.cleanup_status == CLEANUP_UNVERIFIED
    assert cleanup.stop_required is True
    assert cleanup.pgid_identity_lost is True
    assert cleanup.reason == REASON_PGID_IDENTITY_LOST
    assert cleanup.signals_sent == ()
    assert backend.signal_log == []


@pytest.mark.parametrize("target", ["leader", "member"])
def test_p6s4b_02_wrong_session_id_aborts_without_signal(target: str):
    """Lider veya grup üyesi farklı session_id bildirirse sinyal göndermeden fail-closed durur."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000, start_ticks=500, token_id=f"wrong-sid-{target}")

    if target == "leader":
        backend.register_process(
            FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=7777, alive=True),
            is_worker=True,
        )
    else:
        backend.register_process(
            FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True),
            is_worker=True,
        )
        backend.register_process(
            FakeProcessRecord(pid=2001, pgid=2000, start_time_ticks=505, session_id=7777, alive=True),
        )

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    cleanup = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)

    assert cleanup.cleanup_status == CLEANUP_UNVERIFIED
    assert cleanup.stop_required is True
    assert cleanup.pgid_identity_lost is True
    assert cleanup.reason == REASON_PGID_IDENTITY_LOST
    assert cleanup.signals_sent == ()
    assert backend.signal_log == []


@pytest.mark.parametrize(
    ("probe_target", "snapshot"),
    [
        (
            "leader",
            ProcessProbeSnapshot(
                pid=2000,
                exists=True,
                observed_pgid=None,
                observed_start_time_ticks=500,
                observed_session_id=2000,
            ),
        ),
        (
            "leader",
            ProcessProbeSnapshot(
                pid=2000,
                exists=True,
                observed_pgid=2000,
                observed_start_time_ticks=None,
                observed_session_id=2000,
            ),
        ),
        (
            "leader",
            ProcessProbeSnapshot(
                pid=2000,
                exists=True,
                observed_pgid=2000,
                observed_start_time_ticks=500,
                observed_session_id=None,
            ),
        ),
        (
            "member",
            ProcessProbeSnapshot(
                pid=2001,
                exists=True,
                observed_pgid=None,
                observed_start_time_ticks=505,
                observed_session_id=2000,
            ),
        ),
        (
            "member",
            ProcessProbeSnapshot(
                pid=2001,
                exists=True,
                observed_pgid=2000,
                observed_start_time_ticks=None,
                observed_session_id=2000,
            ),
        ),
        (
            "member",
            ProcessProbeSnapshot(
                pid=2001,
                exists=True,
                observed_pgid=2000,
                observed_start_time_ticks=505,
                observed_session_id=None,
            ),
        ),
    ],
)
def test_p6s4b_02_partial_or_incomplete_identity_probe_aborts_without_signal(
    probe_target: str,
    snapshot: ProcessProbeSnapshot,
):
    """Kısmi/eksik kimlik yoklamasında sinyal gönderilmeden fail-closed STOP uygulanır."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000, start_ticks=500, token_id=f"partial-{probe_target}")
    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True),
        is_worker=True,
    )

    if probe_target == "leader":
        backend.process_probe_override = snapshot
    else:
        backend.group_probe_override = ProcessGroupProbeResult(
            pgid=2000,
            status=GROUP_PROBE_OK,
            alive_members=(
                ProcessProbeSnapshot(
                    pid=2000,
                    exists=True,
                    observed_pgid=2000,
                    observed_start_time_ticks=500,
                    observed_session_id=2000,
                ),
                snapshot,
            ),
        )

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    cleanup = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)

    assert cleanup.cleanup_status == CLEANUP_UNVERIFIED
    assert cleanup.stop_required is True
    assert cleanup.reason == REASON_IDENTITY_PROBE_INCOMPLETE
    assert cleanup.signals_sent == ()
    assert backend.signal_log == []


@pytest.mark.parametrize(
    ("mutation_mode", "expected_reason"),
    [
        ("leader_disappears", REASON_LEADER_MISSING_PGID_UNVERIFIED),
        ("session_mutates", REASON_PGID_IDENTITY_LOST),
        ("pgid_mutates", REASON_PGID_IDENTITY_LOST),
    ],
)
def test_p6s4b_02_identity_loss_before_sigkill_aborts_without_sigkill(
    mutation_mode: str,
    expected_reason: str,
):
    """SIGTERM grace sırasında lider kaybolursa veya PGID/session bozulursa SIGKILL GÖNDERİLMEZ."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000, start_ticks=500, token_id=f"pre-sigkill-{mutation_mode}")

    # Lider SIGTERM ile çıkacak veya grace sırasında kimliği bozulacak; 2005 grupta canlı kalıyor.
    backend.register_process(
        FakeProcessRecord(
            pid=2000,
            pgid=2000,
            start_time_ticks=500,
            session_id=2000,
            alive=True,
            ignore_sigterm=(mutation_mode != "leader_disappears"),
        ),
        is_worker=True,
    )
    backend.register_process(
        FakeProcessRecord(
            pid=2005,
            pgid=2000,
            start_time_ticks=505,
            session_id=2000,
            alive=True,
            ignore_sigterm=True,
        ),
    )

    def _mutate_after_sigterm(_pgid: int, sig: str) -> None:
        if sig != SIGNAL_SIGTERM:
            return
        if mutation_mode == "session_mutates":
            backend.processes[2000].session_id = 8888
        elif mutation_mode == "pgid_mutates":
            backend.processes[2000].pgid = 8888

    if mutation_mode != "leader_disappears":
        backend.on_signal_hook = _mutate_after_sigterm

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    cleanup = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_WALL_TIMEOUT)

    assert cleanup.cleanup_status == CLEANUP_UNVERIFIED
    assert cleanup.stop_required is True
    assert cleanup.pgid_identity_lost is True
    assert cleanup.reason == expected_reason
    assert cleanup.signals_sent == (SIGNAL_SIGTERM,)
    assert cleanup.escalated_to_sigkill is False
    assert len(backend.signal_log) == 1
    assert backend.signal_log[0][2] == SIGNAL_SIGTERM


# =============================================================================
# 14. P6S4B-03: Canlı Lider + Boş Süreç Grubu Çelişkisi (Fail-Closed STOP)
# =============================================================================

def test_p6s4b_03_leader_alive_with_empty_group_fails_closed_without_signal():
    """Lider canlı görünürken PGID boş raporlanırsa CLEANUP_VERIFIED_MOCK üretilmez; sinyal YOK."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000, start_ticks=500, token_id="p6s4b03-alive-empty")

    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True),
        is_worker=True,
    )
    backend.group_probe_override = ProcessGroupProbeResult(
        pgid=2000,
        status=GROUP_PROBE_OK,
        alive_members=(),
        escaped_descendants_suspected=False,
    )

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    cleanup = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)

    assert cleanup.cleanup_status == CLEANUP_UNVERIFIED
    assert cleanup.stop_required is True
    assert cleanup.pgid_identity_lost is True
    assert cleanup.reason == REASON_LEADER_ALIVE_GROUP_EMPTY
    assert cleanup.signals_sent == ()
    assert backend.signal_log == []
    assert backend.processes[2000].alive is True


def test_p6s4b_03_leader_alive_empty_group_blocks_promotion_and_second_run():
    """Worker sonucu geçerli olsa bile canlı lider + boş PGID çelişkisinde terfi ve 2. koşu engellenir."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    parent = _make_parent()
    worker1 = _make_worker(pid=2000, start_ticks=500, token_id="p6s4b03-gate-1")
    worker2 = _make_worker(pid=3000, start_ticks=600, token_id="p6s4b03-gate-2")

    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True),
        is_worker=True,
    )
    backend.worker_complete_at = 0.1
    backend.worker_result_valid = True
    backend.worker_exits_on_complete = False
    backend.group_probe_override = ProcessGroupProbeResult(
        pgid=2000,
        status=GROUP_PROBE_OK,
        alive_members=(),
    )

    supervisor = ExternalCleanupSupervisor(_enabled_config(max_runs_per_session=2), backend=backend, clock=clock)
    gate = SupervisionSessionGate(supervisor)

    rep1 = gate.execute_supervised_run(parent, worker1)
    assert rep1.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep1.promoted_to_success is False
    assert rep1.can_start_next_run is False
    assert rep1.worker_result_valid is True
    assert rep1.stop_reason == REASON_LEADER_ALIVE_GROUP_EMPTY
    assert rep1.cleanup.cleanup_status == CLEANUP_UNVERIFIED
    assert rep1.cleanup.stop_required is True
    assert rep1.cleanup.signals_sent == ()
    assert backend.signal_log == []
    assert gate.stop_active is True

    with pytest.raises(SupervisionStopActiveError, match=REASON_DOUBLE_RUN_BLOCKED):
        gate.execute_supervised_run(parent, worker2)


def test_p6s4b_03_leader_absent_with_empty_group_remains_verified_mock():
    """Sınır kontrolü: lider gerçekten yok (exists=False) + boş PGID tutarlıdır -> CLEANUP_VERIFIED_MOCK."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000, start_ticks=500, token_id="p6s4b03-absent-empty")

    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=False),
        is_worker=True,
    )

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    cleanup = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)

    assert cleanup.cleanup_status == CLEANUP_VERIFIED_MOCK
    assert cleanup.stop_required is False
    assert cleanup.pgid_identity_lost is False
    assert cleanup.signals_sent == ()
    assert backend.signal_log == []


@pytest.mark.parametrize("stage", ["after_sigterm", "after_sigkill"])
def test_p6s4b_03_post_signal_leader_alive_empty_group_conflict_fails_closed(stage: str):
    """SIGTERM veya SIGKILL sonrası lider canlı görünürken PGID boş dönerse CLEANUP_VERIFIED_MOCK üretilmez."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000, start_ticks=500, token_id=f"p6s4b03-{stage}")

    backend.register_process(
        FakeProcessRecord(
            pid=2000,
            pgid=2000,
            start_time_ticks=500,
            session_id=2000,
            alive=True,
            ignore_sigterm=True,
            survive_sigkill=True,
        ),
        is_worker=True,
    )

    def _inject_empty_group(_pgid: int, sig: str) -> None:
        if (stage == "after_sigterm" and sig == SIGNAL_SIGTERM) or (
            stage == "after_sigkill" and sig == SIGNAL_SIGKILL
        ):
            backend.group_probe_override = ProcessGroupProbeResult(
                pgid=2000,
                status=GROUP_PROBE_OK,
                alive_members=(),
            )

    backend.on_signal_hook = _inject_empty_group

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    cleanup = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_WALL_TIMEOUT)

    assert cleanup.cleanup_status == CLEANUP_UNVERIFIED
    assert cleanup.stop_required is True
    assert cleanup.pgid_identity_lost is True
    assert cleanup.reason == REASON_LEADER_ALIVE_GROUP_EMPTY
    if stage == "after_sigterm":
        assert cleanup.signals_sent == (SIGNAL_SIGTERM,)
        assert cleanup.escalated_to_sigkill is False
        assert len(backend.signal_log) == 1
    else:
        assert cleanup.signals_sent == (SIGNAL_SIGTERM, SIGNAL_SIGKILL)
        assert cleanup.escalated_to_sigkill is True
        assert len(backend.signal_log) == 2


def test_p6s4b_03_cached_pass_invalidated_if_leader_alive_with_empty_group():
    """Önbellekteki PASS, tekrar çağrıda lider canlı + boş PGID çelişkisi çıkarsa fail-closed düşürülür."""
    clock = FakeDeterministicClock()
    backend = MockSupervisionBackend(clock)
    worker = _make_worker(pid=2000, start_ticks=500, token_id="p6s4b03-cached-conflict")
    backend.register_process(
        FakeProcessRecord(pid=2000, pgid=2000, start_time_ticks=500, session_id=2000, alive=True),
        is_worker=True,
    )

    supervisor = ExternalCleanupSupervisor(_enabled_config(), backend=backend, clock=clock)
    first = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)
    assert first.cleanup_status == CLEANUP_VERIFIED_MOCK
    assert len(backend.signal_log) == 1

    # Grup hâlâ boş görünürken lider yoklaması çelişkili biçimde exists=True döndürüyor.
    backend.process_probe_override = ProcessProbeSnapshot(
        pid=2000,
        exists=True,
        observed_pgid=2000,
        observed_start_time_ticks=500,
        observed_session_id=2000,
    )

    second = supervisor.stop_and_cleanup(worker, trigger_reason=REASON_PARENT_SIGKILL)
    assert second.cleanup_status == CLEANUP_UNVERIFIED
    assert second.stop_required is True
    assert second.pgid_identity_lost is True
    assert second.reason == REASON_LEADER_ALIVE_GROUP_EMPTY
    assert second.duplicate_cleanup_calls == 1
    assert len(backend.signal_log) == 1
