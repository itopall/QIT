"""Issue #260: Mock-only Stage 1A ledger hardening, historical barrier, dual-channel GC, and evidence tests.

All tests run strictly inside isolated tmp_path directories. No real HOME,
canonical Ubuntu ledger path, systemd service, D-Bus socket, cgroup, or solver
process is ever touched.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import socket
import stat
import subprocess
from threading import Barrier

import pytest

import qit_solver.p6_s5_stage1a_contract as contract_mod
from qit_solver.p6_s5_stage1a_contract import (
    CANONICAL_HISTORICAL_ATTEMPT_2026_11_19,
    CLEANUP_INDETERMINATE_UNKNOWN,
    ContractBlocked,
    EvidenceManifest,
    GLOBAL_HOST_CLAIM_NOT_ENFORCED,
    GLOBAL_ONE_TEST_PER_UID_FOREVER,
    GlobalOperationLedger,
    HISTORICAL_ATTEMPT_CONSUMED,
    HISTORICAL_ATTEMPT_UNKNOWN,
    HistoricalAttemptRecord,
    LEDGER_FILE,
    MOCK_LEDGER_INVALID,
    MOCK_LEDGER_VALID,
    MOCK_ONLY,
    NO_LIVE_GO,
    NO_RETRY,
    OperationIdentity,
    REQUIRED_ARTIFACTS,
    STAGE1A_NOT_PASSED,
    evaluate_mock_ledger_with_historical_barrier,
    validate_evidence_manifest,
)
from qit_solver.p6_s5_dual_channel_observer import (
    CgroupEventRead,
    CgroupFdHandle,
    DbusBarrierStatus,
    DbusEvent,
    DualChannelBackend,
    DualChannelCleanupObserver,
    DualChannelObserverConfig,
    EVENT_JOB_REMOVED,
    EVENT_PROPERTIES_CHANGED,
    EVENT_TERMINAL_SNAPSHOT,
    EVENT_UNIT_REMOVED,
    LeaderProcProbe,
    OUTCOME_CLEANUP_VERIFIED_MOCK,
    OUTCOME_STOPPED_FAIL_CLOSED,
    REASON_CLEANUP_INDETERMINATE_UNKNOWN,
    StopUnitResponse,
    UnitOwnershipLock,
)


@pytest.fixture(autouse=True)
def forbid_real_os_side_effects(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("NO_REAL_RUN: real subprocess/socket/signal forbidden in mock tests")

    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(os, "kill", forbidden)
    monkeypatch.setattr(os, "killpg", forbidden)


def _make_mock_ledger(tmp_path: Path, *, bootstrap: bool = True) -> GlobalOperationLedger:
    local_dir = tmp_path / ".local"
    local_dir.mkdir(mode=0o755)
    local_dir.chmod(0o755)
    state_dir = local_dir / "state"
    state_dir.mkdir(mode=0o755)
    state_dir.chmod(0o755)
    qit_dir = state_dir / "qit"
    qit_dir.mkdir(mode=0o700)
    qit_dir.chmod(0o700)
    root = qit_dir / "stage1a-once"
    root.mkdir(mode=0o700)
    root.chmod(0o700)
    item = GlobalOperationLedger(root, os.getuid(), canonical_root=root)
    if bootstrap:
        item.bootstrap_for_mock_test()
    return item


# =============================================================================
# 1. Ledger Path, Marker, and Claim Security (Sections 5 & 6)
# =============================================================================

def test_healthy_mock_ledger_hierarchy_matches_operator_mode_and_claim(tmp_path: Path) -> None:
    item = _make_mock_ledger(tmp_path, bootstrap=True)
    identity = OperationIdentity("op-260-ok", "qit-stage1a-260.service", os.getuid())
    item.claim_once_for_mock_test(identity)
    record = item.inspect()
    assert record == {
        "version": 1,
        "operation_id": "op-260-ok",
        "unit_name": "qit-stage1a-260.service",
        "uid": os.getuid(),
        "state": "CLAIMED_NO_RETRY",
    }


def test_ledger_rejects_root_slash_relative_and_dotdot_paths(tmp_path: Path) -> None:
    uid = os.getuid()
    for bad_root in (Path("/"), Path("relative/stage1a-once"), tmp_path / "a" / ".." / "b"):
        with pytest.raises(ContractBlocked, match="pinned canonical root"):
            GlobalOperationLedger(bad_root, uid, canonical_root=bad_root)
    with pytest.raises(ContractBlocked, match="UID"):
        GlobalOperationLedger(tmp_path / "ledger", uid + 1, canonical_root=tmp_path / "ledger")
    with pytest.raises(ContractBlocked, match="UID"):
        GlobalOperationLedger(tmp_path / "ledger", True, canonical_root=tmp_path / "ledger")  # type: ignore[arg-type]


def test_marker_missing_corrupt_oversized_symlink_fifo_and_dir_rejected(tmp_path: Path) -> None:
    item = _make_mock_ledger(tmp_path, bootstrap=False)
    identity = OperationIdentity("op-260-m", "qit-stage1a-260.service", os.getuid())

    # Eksik marker
    with pytest.raises(ContractBlocked, match="marker absent"):
        item.claim_once_for_mock_test(identity)
    with pytest.raises(ContractBlocked, match="marker absent"):
        item.inspect()

    marker = item.root / ".stage1a-ledger-v1"

    # Bozuk içerik (eksik newline, yanlış sürüm, boş)
    for bad_bytes in (b"stage1a-ledger-v1", b"stage1a-ledger-v2\n", b""):
        marker.write_bytes(bad_bytes)
        marker.chmod(0o600)
        with pytest.raises(ContractBlocked, match="marker invalid"):
            item.inspect()

    # Boyut sınırı aşımı (> 4096 bayt)
    marker.write_bytes(b"stage1a-ledger-v1\n" + b"x" * 4096)
    marker.chmod(0o600)
    with pytest.raises(ContractBlocked, match="size invalid"):
        item.inspect()

    # Hatalı dosya türü: FIFO (O_NONBLOCK sayesinde bloklanmadan reddedilmeli)
    marker.unlink()
    os.mkfifo(marker, 0o600)
    with pytest.raises(ContractBlocked, match="type or size invalid"):
        item.inspect()

    # Hatalı dosya türü: dizin
    marker.unlink()
    marker.mkdir(mode=0o700)
    with pytest.raises(ContractBlocked, match="type or size invalid"):
        item.inspect()

    # Sembolik bağlantı
    marker.rmdir()
    target = tmp_path / "real_marker"
    target.write_bytes(b"stage1a-ledger-v1\n")
    target.chmod(0o600)
    marker.symlink_to(target)
    with pytest.raises(OSError):
        item.inspect()


def test_marker_and_claim_partial_write_fail_closed(tmp_path: Path, monkeypatch) -> None:
    item = _make_mock_ledger(tmp_path, bootstrap=False)
    real_write = contract_mod.os.write

    # Kısmi marker yazımı
    monkeypatch.setattr(contract_mod.os, "write", lambda fd, data: real_write(fd, data[:5]))
    with pytest.raises(ContractBlocked, match="partial marker write"):
        item.bootstrap_for_mock_test()
    (item.root / ".stage1a-ledger-v1").unlink()
    monkeypatch.setattr(contract_mod.os, "write", real_write)

    # Sağlıklı bootstrap, ardından kısmi claim yazımı
    item.bootstrap_for_mock_test()
    monkeypatch.setattr(contract_mod.os, "write", lambda fd, data: real_write(fd, data[:10]))
    identity = OperationIdentity("op-260-pw", "qit-stage1a-260.service", os.getuid())
    with pytest.raises(ContractBlocked, match="partial ledger write"):
        item.claim_once_for_mock_test(identity)
    monkeypatch.setattr(contract_mod.os, "write", real_write)

    # Kısmi yazılmış claim dosyası inspect ve tekrar claim'i engellemeli
    with pytest.raises(ContractBlocked, match="corrupt or partial"):
        item.inspect()
    with pytest.raises(ContractBlocked, match=GLOBAL_ONE_TEST_PER_UID_FOREVER):
        item.claim_once_for_mock_test(identity)


def test_claim_schema_boolean_version_uid_operation_id_fifo_and_size_guards(tmp_path: Path) -> None:
    item = _make_mock_ledger(tmp_path, bootstrap=True)
    claim_path = item.root / LEDGER_FILE
    uid = os.getuid()

    # Eksik claim -> canlı kullanım için ret
    with pytest.raises(ContractBlocked, match="claim absent"):
        item.inspect()

    # Bozuk JSON / geçersiz şema / boolean version (True == 1 tuzağı!) / yanlış UID / yanlış operation_id / yanlış unit
    bad_payloads = [
        b"{",
        b"[]",
        b"\xff\xfe",
        json.dumps({"version": True, "operation_id": "op1", "unit_name": "qit.service", "uid": uid, "state": "CLAIMED_NO_RETRY"}).encode(),
        json.dumps({"version": 2, "operation_id": "op1", "unit_name": "qit.service", "uid": uid, "state": "CLAIMED_NO_RETRY"}).encode(),
        json.dumps({"version": 1, "operation_id": "op1", "unit_name": "qit.service", "uid": uid + 1, "state": "CLAIMED_NO_RETRY"}).encode(),
        json.dumps({"version": 1, "operation_id": "bad/op", "unit_name": "qit.service", "uid": uid, "state": "CLAIMED_NO_RETRY"}).encode(),
        json.dumps({"version": 1, "operation_id": "op1", "unit_name": "not-a-service", "uid": uid, "state": "CLAIMED_NO_RETRY"}).encode(),
        json.dumps({"version": 1, "operation_id": "op1", "unit_name": "qit.service", "uid": uid, "state": "RETRY_OK"}).encode(),
        json.dumps({"version": 1, "operation_id": "op1", "unit_name": "qit.service", "uid": uid, "state": "CLAIMED_NO_RETRY", "extra": 1}).encode(),
    ]
    for payload in bad_payloads:
        claim_path.write_bytes(payload)
        claim_path.chmod(0o600)
        with pytest.raises(ContractBlocked):
            item.inspect()

    # Boyut aşımı (> 4096 bayt)
    claim_path.write_bytes(b" " * 4097)
    claim_path.chmod(0o600)
    with pytest.raises(ContractBlocked, match="size invalid"):
        item.inspect()

    # FIFO claim dosyası takılmadan reddedilmeli
    claim_path.unlink()
    os.mkfifo(claim_path, 0o600)
    with pytest.raises(ContractBlocked, match="type or size invalid"):
        item.inspect()
    claim_path.unlink()

    # OperationIdentity doğrudan geçersiz operation_id / unit_name / uid reddi
    for bad_op, bad_unit, bad_uid in (
        ("", "qit.service", uid),
        ("../op", "qit.service", uid),
        ("op1", "qit.socket", uid),
        ("op1", "qit.service", -1),
        ("op1", "qit.service", True),
    ):
        with pytest.raises(ContractBlocked):
            OperationIdentity(bad_op, bad_unit, bad_uid)  # type: ignore[arg-type]

    # Yanlış UID ile claim_once_for_mock_test
    with pytest.raises(ContractBlocked, match="UID mismatch"):
        item.claim_once_for_mock_test(OperationIdentity("op1", "qit.service", uid + 1))


def test_group_writable_ancestor_wrong_owner_and_non_overwrite_repeat_claim(tmp_path: Path, monkeypatch) -> None:
    item = _make_mock_ledger(tmp_path, bootstrap=True)
    state_dir = tmp_path / ".local" / "state"
    identity = OperationIdentity("op-260-orig", "qit-stage1a-260.service", os.getuid())
    item.claim_once_for_mock_test(identity)
    original_bytes = (item.root / LEDGER_FILE).read_bytes()

    # Grup yazılabilir ata dizin (0775)
    state_dir.chmod(0o775)
    with pytest.raises(ContractBlocked, match="ancestor owner or mode invalid"):
        item.inspect()
    state_dir.chmod(0o755)

    # Tekrarlanan claim mevcut dosyanın üzerine yazamaz
    with pytest.raises(ContractBlocked, match=GLOBAL_ONE_TEST_PER_UID_FOREVER):
        item.claim_once_for_mock_test(OperationIdentity("op-260-retry", "qit-stage1a-260.service", os.getuid()))
    assert (item.root / LEDGER_FILE).read_bytes() == original_bytes

    # Yanlış marker sahipliği (fstat monkeypatch)
    real_fstat = contract_mod.os.fstat
    marker_path = item.root / ".stage1a-ledger-v1"

    def wrong_marker_owner(fd: int):
        meta = real_fstat(fd)
        if os.path.samefile(f"/proc/self/fd/{fd}", marker_path):
            vals = list(meta)
            vals[stat.ST_UID] = os.getuid() + 1
            return os.stat_result(vals)
        return meta

    monkeypatch.setattr(contract_mod.os, "fstat", wrong_marker_owner)
    with pytest.raises(ContractBlocked, match="owner, mode, type or size invalid"):
        item.inspect()


def test_concurrent_two_mock_claims_exactly_one_wins(tmp_path: Path) -> None:
    item = _make_mock_ledger(tmp_path, bootstrap=True)
    barrier = Barrier(2)
    identities = [
        OperationIdentity("op-race-1", "qit-stage1a-r1.service", os.getuid()),
        OperationIdentity("op-race-2", "qit-stage1a-r2.service", os.getuid()),
    ]

    def worker(ident: OperationIdentity) -> str:
        barrier.wait(timeout=5)
        try:
            GlobalOperationLedger(item.root, os.getuid(), canonical_root=item.root).claim_once_for_mock_test(ident)
            return "CLAIMED"
        except ContractBlocked as exc:
            assert GLOBAL_ONE_TEST_PER_UID_FOREVER in str(exc)
            return "NO_RETRY"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(worker, identities))
    assert sorted(outcomes) == ["CLAIMED", "NO_RETRY"]
    assert item.inspect()["operation_id"] in {"op-race-1", "op-race-2"}


# =============================================================================
# 2. Historical Attempt Safety Barrier (Section 7)
# =============================================================================

def test_historical_attempt_barrier_never_elevates_mock_to_live_go() -> None:
    # Sağlıklı mock + tüketilmiş 19 Kasım 2026 tarihsel denemesi
    verdict = evaluate_mock_ledger_with_historical_barrier(
        True,
        CANONICAL_HISTORICAL_ATTEMPT_2026_11_19,
        directory_setup_reported=True,
        marker_present=False,
        claim_present=False,
    )
    assert verdict.mock_ledger_status == MOCK_LEDGER_VALID
    assert verdict.historical_attempt_status == HISTORICAL_ATTEMPT_CONSUMED
    assert verdict.host_claim_status == GLOBAL_HOST_CLAIM_NOT_ENFORCED
    assert verdict.stage1a_status == STAGE1A_NOT_PASSED
    assert verdict.cleanup_status == CLEANUP_INDETERMINATE_UNKNOWN
    assert verdict.live_go is False
    assert verdict.retry_allowed is False
    assert NO_LIVE_GO in verdict.verdict_tokens
    assert NO_RETRY in verdict.verdict_tokens
    assert "LIVE_READY" not in verdict.verdict_tokens
    assert "STAGE1A_PASS" not in verdict.verdict_tokens

    # Geçmiş deneme kaydı yok sayılsa (None) veya attempt_consumed=False verilse bile LIVE_GO yasak!
    for omitted in (
        None,
        HistoricalAttemptRecord("2026-11-19", "/bin/sleep 20", CLEANUP_INDETERMINATE_UNKNOWN,
                                STAGE1A_NOT_PASSED, False, False, "Issue #219"),
    ):
        v = evaluate_mock_ledger_with_historical_barrier(
            True,
            omitted,
            directory_setup_reported=True,
            marker_present=True,
            claim_present=True,
        )
        assert v.historical_attempt_status == HISTORICAL_ATTEMPT_UNKNOWN
        assert v.live_go is False
        assert v.retry_allowed is False
        assert v.stage1a_status == STAGE1A_NOT_PASSED
        assert v.host_claim_status == GLOBAL_HOST_CLAIM_NOT_ENFORCED

    # Geçersiz mock ledger
    invalid_v = evaluate_mock_ledger_with_historical_barrier(False, CANONICAL_HISTORICAL_ATTEMPT_2026_11_19)
    assert invalid_v.mock_ledger_status == MOCK_LEDGER_INVALID
    assert invalid_v.live_go is False
    assert invalid_v.retry_allowed is False

    # Tip güvenliği
    with pytest.raises(ContractBlocked):
        evaluate_mock_ledger_with_historical_barrier(1, CANONICAL_HISTORICAL_ATTEMPT_2026_11_19)  # type: ignore[arg-type]
    with pytest.raises(ContractBlocked):
        evaluate_mock_ledger_with_historical_barrier(True, "not-a-record")  # type: ignore[arg-type]


# =============================================================================
# 3. Dual-Channel Cleanup Observer: Early Cgroup GC & Timeout (Section 8)
# =============================================================================

class _SyntheticObserverBackend(DualChannelBackend):
    def __init__(
        self,
        lock: UnitOwnershipLock,
        *,
        post_cg: CgroupEventRead,
        dbus_events: tuple[DbusEvent, ...],
        post_probe: LeaderProcProbe | None = None,
        stop_resp: StopUnitResponse | None = None,
    ):
        self.lock = lock
        self.handle = CgroupFdHandle(fd_id=11, st_dev=22, st_ino=33, control_group=lock.control_group)
        self.post_cg = post_cg
        self.dbus_events = dbus_events
        self.post_probe = post_probe or LeaderProcProbe(pid=lock.leader_pid, exists=False)
        self.stop_resp = stop_resp or StopUnitResponse(
            ok=True, called_mono=100.20, response_mono=100.25,
            job_id=77, job_path="/org/freedesktop/systemd1/job/77",
        )
        self._probe_calls = 0
        self.closed = False

    def open_cgroup_events_fd(self, control_group: str) -> CgroupFdHandle:
        return self.handle

    def read_cgroup_events_initial(self, handle: CgroupFdHandle) -> CgroupEventRead:
        return CgroupEventRead(handle.fd_id, handle.st_dev, handle.st_ino, 100.05, raw_text="populated 1\nfrozen 0\n")

    def prepare_dbus_observer(self, unit_name: str, invocation_id: str) -> DbusBarrierStatus:
        return DbusBarrierStatus(True, True, True, ready_mono=100.10)

    def probe_leader_proc(self, pid: int) -> LeaderProcProbe:
        self._probe_calls += 1
        if self._probe_calls == 1:
            return LeaderProcProbe(
                pid=pid, exists=True,
                observed_start_time_ticks=self.lock.leader_start_time_ticks,
                observed_pgid=self.lock.leader_pgid,
                observed_session_id=self.lock.leader_session_id,
            )
        return self.post_probe

    def call_stop_unit(self, unit_name: str) -> StopUnitResponse:
        return self.stop_resp

    def poll_and_read_cgroup_events(self, handle: CgroupFdHandle, *, timeout_seconds: float) -> CgroupEventRead:
        return self.post_cg

    def collect_dbus_events(self, unit_name: str, *, timeout_seconds: float) -> tuple[DbusEvent, ...]:
        return self.dbus_events

    def close_observers(self, handle: CgroupFdHandle | None) -> None:
        self.closed = True


def _sample_lock() -> UnitOwnershipLock:
    return UnitOwnershipLock(
        unit_name="qit-stage1a-260.service",
        invocation_id="a1b2c3d4e5f60718293a4b5c6d7e8f90",
        control_group="/user.slice/user-1000.slice/user@1000.service/app.slice/qit-stage1a-260.service",
        uid=1000,
        leader_pid=4242,
        leader_pgid=4242,
        leader_session_id=4242,
        leader_start_time_ticks=999111,
    )


def _good_dbus_events(lock: UnitOwnershipLock, *, job_mono: float = 100.30) -> tuple[DbusEvent, ...]:
    return (
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED,
            observed_mono=100.28,
            unit_name=lock.unit_name,
            invocation_id=lock.invocation_id,
            active_state="inactive",
            sub_state="dead",
            result="success",
        ),
        DbusEvent(
            kind=EVENT_JOB_REMOVED,
            observed_mono=job_mono,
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
    )


def test_dual_channel_early_gc_missing_dbus_invocation_job_and_timeout_fail_closed() -> None:
    lock = _sample_lock()
    cfg = DualChannelObserverConfig(enabled=True, stop_timeout_seconds=5.0, confirm_grace_seconds=1.0)
    good_cg = CgroupEventRead(11, 22, 33, 100.32, raw_text="populated 0\nfrozen 0\n")

    # 1. Erken cgroup leaf GC (19 Kasım 2026 gerçek deneme problemi: stop OK, PID yok ama leaf silinmiş)
    for err_name, revents in (("ENOENT", ()), ("ENODEV", ()), ("EOF", ()), (None, ("POLLHUP",))):
        backend = _SyntheticObserverBackend(
            lock,
            post_cg=CgroupEventRead(11, 22, 33, 100.32, raw_text=None, errno_name=err_name, poll_revents=revents),
            dbus_events=_good_dbus_events(lock),
        )
        rep = DualChannelCleanupObserver(cfg, backend=backend).observe_controlled_stop(lock)
        assert rep.outcome == OUTCOME_STOPPED_FAIL_CLOSED
        assert rep.populated_zero_observed is False
        assert backend.closed

    # 2. D-Bus olayı hiç gelmedi
    backend_no_dbus = _SyntheticObserverBackend(lock, post_cg=good_cg, dbus_events=())
    rep_no_dbus = DualChannelCleanupObserver(cfg, backend=backend_no_dbus).observe_controlled_stop(lock)
    assert rep_no_dbus.outcome == OUTCOME_STOPPED_FAIL_CLOSED

    # 3. InvocationID kayboldu (PropertiesChanged veya TerminalSnapshot içinde eksik)
    missing_inv_events = (
        DbusEvent(
            kind=EVENT_PROPERTIES_CHANGED, observed_mono=100.28, unit_name=lock.unit_name,
            invocation_id=None, active_state="inactive", sub_state="dead", result="success",
        ),
        DbusEvent(
            kind=EVENT_TERMINAL_SNAPSHOT, observed_mono=100.29, unit_name=lock.unit_name,
            invocation_id=lock.invocation_id, snapshot_invocation_id_post=None,
            active_state="inactive", sub_state="dead", result="success",
        ),
        DbusEvent(
            kind=EVENT_JOB_REMOVED, observed_mono=100.30, unit_name=lock.unit_name,
            job_id=77, job_path="/org/freedesktop/systemd1/job/77", job_result="done",
        ),
    )
    rep_inv = DualChannelCleanupObserver(
        cfg, backend=_SyntheticObserverBackend(lock, post_cg=good_cg, dbus_events=missing_inv_events)
    ).observe_controlled_stop(lock)
    assert rep_inv.outcome == OUTCOME_STOPPED_FAIL_CLOSED

    # 4. JobRemoved sonucu belirsiz/başarısız
    for bad_job_result in (None, "", "canceled", "timeout", "failed"):
        bad_job_events = (
            _good_dbus_events(lock)[0],
            DbusEvent(
                kind=EVENT_JOB_REMOVED, observed_mono=100.30, unit_name=lock.unit_name,
                job_id=77, job_path="/org/freedesktop/systemd1/job/77", job_result=bad_job_result,
            ),
        )
        rep_job = DualChannelCleanupObserver(
            cfg, backend=_SyntheticObserverBackend(lock, post_cg=good_cg, dbus_events=bad_job_events)
        ).observe_controlled_stop(lock)
        assert rep_job.outcome == OUTCOME_STOPPED_FAIL_CLOSED

    # 5. Lider PID yok ama cgroup temizliği doğrulanamadı (boş/bozuk cgroup.events)
    rep_empty_cg = DualChannelCleanupObserver(
        cfg,
        backend=_SyntheticObserverBackend(
            lock,
            post_cg=CgroupEventRead(11, 22, 33, 100.32, raw_text=""),
            dbus_events=_good_dbus_events(lock),
        ),
    ).observe_controlled_stop(lock)
    assert rep_empty_cg.outcome == OUTCOME_STOPPED_FAIL_CLOSED

    # 6. Gözlem penceresi (5.0 + 1.0 = 6.0s) aşıldı: cgroup veya JobRemoved geç geldi
    late_cg = CgroupEventRead(11, 22, 33, 106.25, raw_text="populated 0\nfrozen 0\n")  # 106.25 - 100.20 = 6.05 > 6.0
    rep_late_cg = DualChannelCleanupObserver(
        cfg, backend=_SyntheticObserverBackend(lock, post_cg=late_cg, dbus_events=_good_dbus_events(lock))
    ).observe_controlled_stop(lock)
    assert rep_late_cg.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_late_cg.reason == REASON_CLEANUP_INDETERMINATE_UNKNOWN

    rep_late_job = DualChannelCleanupObserver(
        cfg, backend=_SyntheticObserverBackend(lock, post_cg=good_cg, dbus_events=_good_dbus_events(lock, job_mono=106.25))
    ).observe_controlled_stop(lock)
    assert rep_late_job.outcome == OUTCOME_STOPPED_FAIL_CLOSED
    assert rep_late_job.reason == REASON_CLEANUP_INDETERMINATE_UNKNOWN

    # Kontrol: Pencere içinde sağlıklı mock tüm kanallar doğrulandığında yalnız MOCK outcome döner
    rep_ok = DualChannelCleanupObserver(
        cfg, backend=_SyntheticObserverBackend(lock, post_cg=good_cg, dbus_events=_good_dbus_events(lock))
    ).observe_controlled_stop(lock)
    assert rep_ok.outcome == OUTCOME_CLEANUP_VERIFIED_MOCK


# =============================================================================
# 4. Evidence Manifest Integrity (Section 9)
# =============================================================================

def test_evidence_manifest_rejects_empty_traversal_bool_claim_missing_and_real_host() -> None:
    lock = _sample_lock()
    identity = OperationIdentity("op-260-ev", lock.unit_name, lock.uid)
    files = {name: f"content:{name}\n".encode() for name in REQUIRED_ARTIFACTS}
    files["ownership_lock.env"] = ("\n".join((
        f"EVIDENCE_CLASS={MOCK_ONLY}",
        f"OPERATION_ID={identity.operation_id}",
        f"UNIT_NAME={lock.unit_name}",
        f"UID={lock.uid}",
        f"INVOCATION_ID={lock.invocation_id}",
        f"CONTROL_GROUP={lock.control_group}",
        f"LEADER_PID={lock.leader_pid}",
        f"LEADER_PGID={lock.leader_pgid}",
        f"LEADER_SID={lock.leader_session_id}",
        f"LEADER_STARTTIME_TICKS={lock.leader_start_time_ticks}",
    )) + "\n").encode()
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    manifest = EvidenceManifest(identity, lock.invocation_id, MOCK_ONLY, hashes, True, True)
    claim = {
        "version": 1,
        "operation_id": identity.operation_id,
        "unit_name": identity.unit_name,
        "uid": identity.uid,
        "state": "CLAIMED_NO_RETRY",
    }

    # Sağlıklı mock manifest
    validate_evidence_manifest(manifest, files, lock, claim, identity)

    # Her zorunlu artefakt eksik olduğunda reddedilmeli
    for req in REQUIRED_ARTIFACTS:
        trimmed_files = {k: v for k, v in files.items() if k != req}
        trimmed_hashes = {k: v for k, v in hashes.items() if k != req}
        with pytest.raises(ContractBlocked):
            validate_evidence_manifest(replace(manifest, artifacts_sha256=trimmed_hashes),
                                       trimmed_files, lock, claim, identity)

    # Kısmi / 0-bayt boş artefakt reddedilmeli
    empty_files = {**files, "preflight_summary.txt": b""}
    empty_hashes = {**hashes, "preflight_summary.txt": hashlib.sha256(b"").hexdigest()}
    with pytest.raises(ContractBlocked):
        validate_evidence_manifest(replace(manifest, artifacts_sha256=empty_hashes),
                                   empty_files, lock, claim, identity)

    # Path traversal artefakt adı ("..") reddedilmeli
    trav_files = {**files, "..": b"x"}
    trav_hashes = {**hashes, "..": hashlib.sha256(b"x").hexdigest()}
    with pytest.raises(ContractBlocked):
        validate_evidence_manifest(replace(manifest, artifacts_sha256=trav_hashes),
                                   trav_files, lock, claim, identity)

    # Claim içinde boolean version (True == 1) reddedilmeli
    with pytest.raises(ContractBlocked):
        validate_evidence_manifest(manifest, files, lock, {**claim, "version": True}, identity)

    # Mock kanıt asla REAL_HOST / STAGE1A_PASS olarak kabul edilemez
    for forbidden_class in ("REAL_HOST", "STAGE1A_PASS", "LIVE_READY"):
        with pytest.raises(ContractBlocked):
            validate_evidence_manifest(replace(manifest, evidence_class=forbidden_class),
                                       files, lock, claim, identity)
    real_env = files["ownership_lock.env"].replace(b"EVIDENCE_CLASS=MOCK_ONLY", b"EVIDENCE_CLASS=REAL_HOST")
    real_env_files = {**files, "ownership_lock.env": real_env}
    real_env_hashes = {**hashes, "ownership_lock.env": hashlib.sha256(real_env).hexdigest()}
    with pytest.raises(ContractBlocked):
        validate_evidence_manifest(replace(manifest, artifacts_sha256=real_env_hashes),
                                   real_env_files, lock, claim, identity)
