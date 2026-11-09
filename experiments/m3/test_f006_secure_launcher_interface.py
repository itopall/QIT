"""Synthetic unit and negative regression tests for A1-F-006 Secure Launcher Adapter Interface.

Tests the interface and contract between SecureLaunchProtocol and CgroupV2LifecycleGuard:
- DEC-0034 decision record properties & threat model invariants
- Rejection of legacy subprocess.Popen escape in protected flow
- Comprehensive synthetic negative tests:
  * Backend selection (LegacyPopen vs MockPreExecPipe vs MockClone3)
  * Parent death detection (BLOCKED_PARENT_CRASH)
  * Pre-admission sync pipe EOF (BLOCKED_PRE_ADMISSION_EOF)
  * Pre-admission startup timeout (BLOCKED_STARTUP_TIMEOUT)
  * File descriptor leak detection (FDLeakDetectedError / BLOCKED_PRE_ADMISSION_ERROR)
  * PID reuse detection via starttime mismatch (BLOCKED_IDENTITY_MISMATCH)
  * Wrong cgroup readback (BLOCKED_WRONG_CGROUP)
  * Identity ABA / inode divergence (BLOCKED_IDENTITY_MISMATCH)
  * Barrier release failure (False return or exception -> BLOCKED_PRE_ADMISSION_ERROR)
  * NORM-08 zero retries on blocked states
  * Separation of trusted ledger receipts vs UNTRUSTED_SYNTHETIC_INPUT
  * Non-claim of real OS proof for clone3 candidate
  * End-to-end integration with CgroupV2LifecycleGuard.run_guarded_worker
"""

from __future__ import annotations

import os
from pathlib import Path
import pytest

from experiments.m3.cgroup_lifecycle_guard import (
    CgroupGuardConfig,
    CgroupV2LifecycleGuard,
    LifecycleStage,
)
from experiments.m3.secure_launch_protocol import (
    A1_F006_STATUS,
    AUDIT_PHASE_STATUS,
    CgroupIdentityMismatchError,
    DurableLedgerClassification,
    DurableLedgerCommitReceipt,
    EMPIRICAL_TESTS_STATUS,
    FindingStatus,
    LaunchMode,
    LaunchSecurityLabel,
    LegacyPopenLaunchBackend,
    MockClone3LauncherBackend,
    MockPreExecPipeLauncherBackend,
    MockSyntheticLedgerAdapter,
    ParentCrashDetectedError,
    PreAdmissionCrashError,
    PreAdmissionEOFError,
    PreAdmissionTimeoutError,
    RECOVERY_STATUS,
    SecureLaunchError,
    SecureLaunchProtocol,
    SecureLaunchState,
    SecureLaunchTransitionError,
    WrongCgroupError,
)
from experiments.m3.secure_launcher_adapter import (
    AdapterReuseError,
    BarrierReleaseFailedError,
    FDLeakDetectedError,
    IdentityABADetectedError,
    LegacyLaunchEscapeError,
    MockBackendEscalationError,
    PIDReuseDetectedError,
    SecureLaunchRequest,
    SecureLaunchResult,
    SecureLauncherAdapterError,
    SecureLauncherLifecycleAdapter,
    _MockCgroupIdentity,
    clear_consumed_receipt_registry,
)


@pytest.fixture(autouse=True)
def reset_receipt_registry():
    """Ensure consumed receipt registry is cleared before and after each test."""
    clear_consumed_receipt_registry()
    yield
    clear_consumed_receipt_registry()


@pytest.fixture
def mock_slice_env(tmp_path: Path):
    """Provide an isolated synthetic cgroup slice environment on tmp_path."""
    slice_dir = tmp_path / "qit_benchmark" / "case_synth_001"
    slice_dir.mkdir(parents=True, exist_ok=True)

    # Synthetic control files
    (slice_dir / "cgroup.procs").write_text("42000\n")
    (slice_dir / "memory.max").write_text("1073741824\n")
    (slice_dir / "memory.swap.max").write_text("0\n")
    (slice_dir / "pids.max").write_text("64\n")
    (slice_dir / "cgroup.events").write_text("populated 0\nfrozen 0\n")
    (slice_dir / "pids.events").write_text("max 0\n")

    return {
        "slice_dir": slice_dir,
        "case_id": "case_synth_001",
        "slice_name": "case_synth_001",
    }


# --- 1. Decision Record and Architectural Invariants ---


def test_dec_0034_decision_record_exists_and_verified():
    """Verify that DEC-0034 decision record exists, has PROPOSED/OPEN/BLOCKED status, and documents pre-admission host execution."""
    dec_path = Path("docs/m3/DEC_F006_SECURE_LAUNCHER_SELECTION.md")
    assert dec_path.is_file(), f"Missing decision record: {dec_path}"
    content = dec_path.read_text(encoding="utf-8")

    assert "DEC-0034" in content
    assert "PROPOSED / OPEN/BLOCKED" in content
    assert "PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL" in content
    assert "35 OS Testi NOT_RUN" in content
    assert "PRIMARY WORKABLE" in content
    assert "CANDIDATE ARCHITECTURE" in content
    assert "PROHIBITED" in content
    assert "VULNERABLE_NON_ATOMIC_POPEN" in content
    # Ensure pre-admission host execution is explicitly acknowledged
    assert "Launcher hostta başlar" in content or "host ortamında" in content
    assert "sıfır Python" in content or "ZERO Python" in content
    # Ensure silent fallback is explicitly prohibited
    assert "Sessiz Kaçış Yasağı" in content or "No Silent Fallback" in content


def test_backend_selection_and_properties():
    """Verify architectural properties and classification of all 3 launch backends."""
    # 1. Legacy Popen Backend
    legacy = LegacyPopenLaunchBackend()
    assert legacy.mode == LaunchMode.LEGACY_POPEN
    assert legacy.is_atomic is False
    assert legacy.security_label == LaunchSecurityLabel.VULNERABLE_NON_ATOMIC_POPEN
    assert legacy.f006_status == FindingStatus.OPEN_BLOCKED.value
    assert legacy.is_authorized_for_start is False
    assert legacy.has_os_proof is False
    assert legacy.is_synthetic_model is False

    # 2. Mock Pre-Exec Pipe Launcher Backend (Primary Workable Model)
    pipe_launcher = MockPreExecPipeLauncherBackend()
    assert pipe_launcher.mode == LaunchMode.PRE_EXEC_PIPE_LAUNCHER
    assert pipe_launcher.is_atomic is False  # Controlled barrier placement, launcher runs in host
    assert pipe_launcher.security_label == LaunchSecurityLabel.CONTROLLED_PRE_EXEC_BARRIER
    assert pipe_launcher.f006_status == FindingStatus.OPEN_BLOCKED.value
    assert pipe_launcher.is_authorized_for_start is True
    assert pipe_launcher.has_os_proof is False
    assert pipe_launcher.is_synthetic_model is True

    # 3. Mock Clone3 Launcher Backend (Candidate Architecture Model)
    clone3 = MockClone3LauncherBackend()
    assert clone3.mode == LaunchMode.CLONE3_CGROUP
    assert clone3.is_atomic is True  # Modeled candidate semantics only
    assert clone3.security_label == LaunchSecurityLabel.KERNEL_ATOMIC_CANDIDATE
    assert clone3.f006_status == FindingStatus.OPEN_BLOCKED.value
    assert clone3.is_authorized_for_start is True
    assert clone3.has_os_proof is False  # Zero real OS proof under A1
    assert clone3.is_synthetic_model is True


# --- 2. Legacy Escape Prevention Tests ---


def test_escape_prevention_legacy_popen_rejected_in_adapter(mock_slice_env):
    """Prove that LegacyPopenLaunchBackend cannot be used for protected launch in the adapter."""
    adapter = SecureLauncherLifecycleAdapter(
        backend=LegacyPopenLaunchBackend(),
        allow_legacy_escape=False,
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
        slice_dir=mock_slice_env["slice_dir"],
    )

    with pytest.raises(LegacyLaunchEscapeError, match="legacy subprocess.Popen cannot be used for protected execution"):
        adapter.execute_launch_handshake(req)

    assert adapter.protocol.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert adapter.protocol.is_start_authorized is False


def test_guard_require_secure_launch_without_adapter_fails_closed(mock_slice_env):
    """Prove that CgroupV2LifecycleGuard with require_secure_launch=True and no adapter fails closed."""
    cfg = CgroupGuardConfig(
        cgroup_root=mock_slice_env["slice_dir"].parent,
        expected_pids_max=64,
        enforce_pids_limit=True,
        require_secure_launch=True,
    )
    guard = CgroupV2LifecycleGuard(config=cfg, launcher_adapter=None)

    with pytest.raises(LegacyLaunchEscapeError, match="Protected execution requires a verified secure launcher adapter"):
        guard.run_guarded_worker(slice_name=mock_slice_env["slice_name"])


def test_guard_require_secure_launch_with_legacy_adapter_fails_closed(mock_slice_env):
    """Prove that CgroupV2LifecycleGuard with require_secure_launch=True and legacy adapter fails closed."""
    legacy_adapter = SecureLauncherLifecycleAdapter(
        backend=LegacyPopenLaunchBackend(),
        allow_legacy_escape=True,  # adapter allows, but backend is_authorized_for_start=False
    )
    cfg = CgroupGuardConfig(
        cgroup_root=mock_slice_env["slice_dir"].parent,
        expected_pids_max=64,
        enforce_pids_limit=True,
        require_secure_launch=True,
    )
    guard = CgroupV2LifecycleGuard(config=cfg, launcher_adapter=legacy_adapter)

    with pytest.raises(LegacyLaunchEscapeError, match="not authorized for protected START"):
        guard.run_guarded_worker(slice_name=mock_slice_env["slice_name"])


# --- 3. Happy Path Handshake Tests ---


def test_happy_path_synthetic_pre_exec_pipe_handshake(mock_slice_env):
    """Prove the complete 6-step handshake succeeds with MockPreExecPipeLauncherBackend and MockSyntheticLedgerAdapter."""
    ledger_adapter = MockSyntheticLedgerAdapter()
    receipt = ledger_adapter.create_mock_receipt(
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
    )
    backend = MockPreExecPipeLauncherBackend(mock_pid=42000)
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        ledger_adapter=ledger_adapter,
        allow_synthetic_mode=True,
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
        slice_dir=mock_slice_env["slice_dir"],
        durable_ledger_proof=receipt,
        require_durable_ledger=True,
        pids_max=64,
        require_pids_limit=True,
    )

    result = adapter.execute_launch_handshake(req)

    assert result.is_start_authorized is True
    assert result.protocol_state == SecureLaunchState.START_AUTHORIZED
    assert result.pid == 42000
    assert result.security_label == LaunchSecurityLabel.CONTROLLED_PRE_EXEC_BARRIER
    assert backend.last_handle is not None
    assert backend.last_handle.barrier_released is True
    assert backend.last_handle.solver_executed is True

    # Check audit trail has all monotonic steps
    states = [rec.to_state for rec in result.audit_trail]
    assert states == [
        SecureLaunchState.INTENT_COMMITTED,
        SecureLaunchState.CGROUP_IDENTITY_PINNED,
        SecureLaunchState.LIMITS_VERIFIED,
        SecureLaunchState.LAUNCH_REQUESTED,
        SecureLaunchState.ADMISSION_VERIFIED,
        SecureLaunchState.START_AUTHORIZED,
    ]


def test_happy_path_synthetic_clone3_handshake(mock_slice_env):
    """Prove the complete 6-step handshake succeeds with MockClone3LauncherBackend in synthetic candidate mode."""
    # Write matching PID to synthetic cgroup.procs
    (mock_slice_env["slice_dir"] / "cgroup.procs").write_text("55000\n")

    ledger_adapter = MockSyntheticLedgerAdapter()
    receipt = ledger_adapter.create_mock_receipt(
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
    )
    backend = MockClone3LauncherBackend(mock_pid=55000)
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        ledger_adapter=ledger_adapter,
        allow_synthetic_mode=True,
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
        slice_dir=mock_slice_env["slice_dir"],
        durable_ledger_proof=receipt,
        require_durable_ledger=True,
        pids_max=64,
        require_pids_limit=True,
    )

    result = adapter.execute_launch_handshake(req)

    assert result.is_start_authorized is True
    assert result.protocol_state == SecureLaunchState.START_AUTHORIZED
    assert result.pid == 55000
    assert result.security_label == LaunchSecurityLabel.KERNEL_ATOMIC_CANDIDATE
    assert backend.has_os_proof is False


# --- 4. Comprehensive Synthetic Negative Tests ---


def test_fail_closed_parent_death_detection(mock_slice_env):
    """Prove fail-closed behavior when launcher detects parent death (BLOCKED_PARENT_CRASH)."""
    ledger_adapter = MockSyntheticLedgerAdapter()
    receipt = ledger_adapter.create_mock_receipt(mock_slice_env["case_id"], mock_slice_env["slice_name"])
    backend = MockPreExecPipeLauncherBackend(simulate_parent_crash=True)
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        ledger_adapter=ledger_adapter,
        allow_synthetic_mode=True,
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
        slice_dir=mock_slice_env["slice_dir"],
        durable_ledger_proof=receipt,
        pids_max=64,
    )

    with pytest.raises(ParentCrashDetectedError, match="Launcher detected parent crash"):
        adapter.execute_launch_handshake(req)

    assert adapter.protocol.state == SecureLaunchState.BLOCKED_PARENT_CRASH
    assert adapter.protocol.is_start_authorized is False
    assert backend.last_handle is not None
    assert backend.last_handle.is_alive is False
    assert backend.last_handle.solver_executed is False


def test_fail_closed_sync_pipe_eof(mock_slice_env):
    """Prove fail-closed behavior when sync pipe encounters EOF before admission (BLOCKED_PRE_ADMISSION_EOF)."""
    ledger_adapter = MockSyntheticLedgerAdapter()
    receipt = ledger_adapter.create_mock_receipt(mock_slice_env["case_id"], mock_slice_env["slice_name"])
    backend = MockPreExecPipeLauncherBackend(simulate_pipe_eof=True)
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        ledger_adapter=ledger_adapter,
        allow_synthetic_mode=True,
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
        slice_dir=mock_slice_env["slice_dir"],
        durable_ledger_proof=receipt,
        pids_max=64,
    )

    with pytest.raises(PreAdmissionEOFError, match="Sync pipe received EOF"):
        adapter.execute_launch_handshake(req)

    assert adapter.protocol.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_EOF
    assert adapter.protocol.is_start_authorized is False
    assert backend.last_handle is not None
    assert backend.last_handle.is_alive is False


def test_fail_closed_startup_timeout(mock_slice_env):
    """Prove fail-closed behavior when pre-exec wait exceeds startup timeout (BLOCKED_STARTUP_TIMEOUT)."""
    ledger_adapter = MockSyntheticLedgerAdapter()
    receipt = ledger_adapter.create_mock_receipt(mock_slice_env["case_id"], mock_slice_env["slice_name"])
    backend = MockPreExecPipeLauncherBackend(simulate_startup_timeout=True)
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        ledger_adapter=ledger_adapter,
        allow_synthetic_mode=True,
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
        slice_dir=mock_slice_env["slice_dir"],
        durable_ledger_proof=receipt,
        pids_max=64,
    )

    with pytest.raises(PreAdmissionTimeoutError, match="exceeded startup timeout"):
        adapter.execute_launch_handshake(req)

    assert adapter.protocol.state == SecureLaunchState.BLOCKED_STARTUP_TIMEOUT
    assert adapter.protocol.is_start_authorized is False


def test_fail_closed_fd_leak_detection(mock_slice_env):
    """Prove fail-closed behavior when child process detects inherited unapproved FDs (A1-F-008)."""
    ledger_adapter = MockSyntheticLedgerAdapter()
    receipt = ledger_adapter.create_mock_receipt(mock_slice_env["case_id"], mock_slice_env["slice_name"])
    backend = MockPreExecPipeLauncherBackend()
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        ledger_adapter=ledger_adapter,
        allow_synthetic_mode=True,
        simulate_fd_leak=True,
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
        slice_dir=mock_slice_env["slice_dir"],
        durable_ledger_proof=receipt,
        pids_max=64,
    )

    with pytest.raises(FDLeakDetectedError, match="Unapproved file descriptor leak detected"):
        adapter.execute_launch_handshake(req)

    assert adapter.protocol.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert adapter.protocol.is_start_authorized is False
    assert backend.last_handle is not None
    assert backend.last_handle.is_alive is False  # killed fail closed


def test_fail_closed_pid_reuse_starttime_mismatch(mock_slice_env):
    """Prove fail-closed behavior when starttime mismatch detects PID reuse (BLOCKED_IDENTITY_MISMATCH)."""
    ledger_adapter = MockSyntheticLedgerAdapter()
    receipt = ledger_adapter.create_mock_receipt(mock_slice_env["case_id"], mock_slice_env["slice_name"])
    backend = MockPreExecPipeLauncherBackend()
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        ledger_adapter=ledger_adapter,
        allow_synthetic_mode=True,
        simulate_pid_reuse=True,
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
        slice_dir=mock_slice_env["slice_dir"],
        durable_ledger_proof=receipt,
        pids_max=64,
    )

    with pytest.raises(CgroupIdentityMismatchError, match="PID reuse detected"):
        adapter.execute_launch_handshake(req)

    assert adapter.protocol.state == SecureLaunchState.BLOCKED_IDENTITY_MISMATCH
    assert adapter.protocol.is_start_authorized is False
    assert backend.last_handle is not None
    assert backend.last_handle.is_alive is False


def test_fail_closed_wrong_cgroup_readback(mock_slice_env):
    """Prove fail-closed behavior when PID is not found in cgroup.procs readback (BLOCKED_WRONG_CGROUP)."""
    # Write a different PID in cgroup.procs
    (mock_slice_env["slice_dir"] / "cgroup.procs").write_text("99999\n")

    ledger_adapter = MockSyntheticLedgerAdapter()
    receipt = ledger_adapter.create_mock_receipt(mock_slice_env["case_id"], mock_slice_env["slice_name"])
    backend = MockPreExecPipeLauncherBackend(mock_pid=42000)
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        ledger_adapter=ledger_adapter,
        allow_synthetic_mode=True,
        simulate_wrong_cgroup=True,
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
        slice_dir=mock_slice_env["slice_dir"],
        durable_ledger_proof=receipt,
        pids_max=64,
    )

    with pytest.raises(WrongCgroupError, match="admission readback verification failed"):
        adapter.execute_launch_handshake(req)

    assert adapter.protocol.state == SecureLaunchState.BLOCKED_WRONG_CGROUP
    assert adapter.protocol.is_start_authorized is False
    assert backend.last_handle is not None
    assert backend.last_handle.is_alive is False


def test_fail_closed_identity_aba_inode_divergence(mock_slice_env):
    """Prove fail-closed behavior when cgroup inode diverges across admission (BLOCKED_IDENTITY_MISMATCH)."""
    ledger_adapter = MockSyntheticLedgerAdapter()
    receipt = ledger_adapter.create_mock_receipt(mock_slice_env["case_id"], mock_slice_env["slice_name"])
    backend = MockPreExecPipeLauncherBackend()
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        ledger_adapter=ledger_adapter,
        allow_synthetic_mode=True,
        simulate_identity_aba=True,
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
        slice_dir=mock_slice_env["slice_dir"],
        durable_ledger_proof=receipt,
        pids_max=64,
    )

    with pytest.raises(CgroupIdentityMismatchError, match="Cgroup identity tuple mismatch"):
        adapter.execute_launch_handshake(req)

    assert adapter.protocol.state == SecureLaunchState.BLOCKED_IDENTITY_MISMATCH
    assert adapter.protocol.is_start_authorized is False
    assert backend.last_handle is not None
    assert backend.last_handle.is_alive is False


def test_fail_closed_barrier_release_returns_false(mock_slice_env):
    """Prove fail-closed behavior when barrier release returns False (BarrierReleaseFailedError)."""
    ledger_adapter = MockSyntheticLedgerAdapter()
    receipt = ledger_adapter.create_mock_receipt(mock_slice_env["case_id"], mock_slice_env["slice_name"])
    backend = MockPreExecPipeLauncherBackend()
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        ledger_adapter=ledger_adapter,
        allow_synthetic_mode=True,
        simulate_barrier_failure=True,
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
        slice_dir=mock_slice_env["slice_dir"],
        durable_ledger_proof=receipt,
        pids_max=64,
    )

    with pytest.raises(BarrierReleaseFailedError, match="barrier release"):
        adapter.execute_launch_handshake(req)

    assert adapter.protocol.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert adapter.protocol.is_start_authorized is False


def test_fail_closed_barrier_release_raises_exception(mock_slice_env):
    """Prove fail-closed behavior when barrier release raises an exception (BarrierReleaseFailedError)."""
    ledger_adapter = MockSyntheticLedgerAdapter()
    receipt = ledger_adapter.create_mock_receipt(mock_slice_env["case_id"], mock_slice_env["slice_name"])
    backend = MockPreExecPipeLauncherBackend()
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        ledger_adapter=ledger_adapter,
        allow_synthetic_mode=True,
        simulate_barrier_exception=True,
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
        slice_dir=mock_slice_env["slice_dir"],
        durable_ledger_proof=receipt,
        pids_max=64,
    )

    with pytest.raises(BarrierReleaseFailedError, match="barrier release"):
        adapter.execute_launch_handshake(req)

    assert adapter.protocol.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert adapter.protocol.is_start_authorized is False


# --- 5. Ledger Trust Boundary & Receipt Classification Tests ---


def test_protected_flow_strictly_rejects_synthetic_mock_receipt(mock_slice_env):
    """Prove that under allow_synthetic_mode=False, a synthetic mock receipt fails closed."""
    ledger_adapter = MockSyntheticLedgerAdapter()
    receipt = ledger_adapter.create_mock_receipt(mock_slice_env["case_id"], mock_slice_env["slice_name"])
    backend = MockPreExecPipeLauncherBackend()
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        ledger_adapter=ledger_adapter,
        allow_synthetic_mode=False,  # Protected production flow!
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
        slice_dir=mock_slice_env["slice_dir"],
        durable_ledger_proof=receipt,
    )

    with pytest.raises(SecureLaunchError, match="Synthetic mock ledger receipt rejected in protected production flow"):
        adapter.execute_launch_handshake(req)

    assert adapter.protocol.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert adapter.protocol.is_start_authorized is False


def test_protected_flow_strictly_rejects_untrusted_caller_mapping(mock_slice_env):
    """Prove that caller-supplied dict is classified as UNTRUSTED_SYNTHETIC_INPUT and fails closed on START."""
    backend = MockPreExecPipeLauncherBackend()
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        allow_synthetic_mode=True,
    )
    forged_mapping = {
        "case_id": mock_slice_env["case_id"],
        "spawn_intent_committed": 1,
        "t_spawn_intent_utc": "2026-11-09T12:00:00Z",
    }
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
        slice_dir=mock_slice_env["slice_dir"],
        durable_ledger_proof=forged_mapping,
        pids_max=64,
    )

    with pytest.raises(SecureLaunchError, match="untrusted synthetic mapping cannot verify durable ledger persistence"):
        adapter.execute_launch_handshake(req)

    assert adapter.protocol.durable_ledger_classification == DurableLedgerClassification.UNTRUSTED_SYNTHETIC_INPUT
    assert adapter.protocol.is_durable_ledger_verified is False
    assert adapter.protocol.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert adapter.protocol.is_start_authorized is False


# --- 6. NORM-08 Zero Retries & Out-Of-Order Protection ---


def test_norm08_zero_retries_after_adapter_blocked(mock_slice_env):
    """Prove that once adapter locks in a BLOCKED_* state, all subsequent calls are rejected with zero retries."""
    ledger_adapter = MockSyntheticLedgerAdapter()
    receipt = ledger_adapter.create_mock_receipt(mock_slice_env["case_id"], mock_slice_env["slice_name"])
    backend = MockPreExecPipeLauncherBackend(simulate_parent_crash=True)
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        ledger_adapter=ledger_adapter,
        allow_synthetic_mode=True,
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
        slice_dir=mock_slice_env["slice_dir"],
        durable_ledger_proof=receipt,
        pids_max=64,
    )

    with pytest.raises(ParentCrashDetectedError):
        adapter.execute_launch_handshake(req)

    assert adapter.protocol.state == SecureLaunchState.BLOCKED_PARENT_CRASH

    # Second attempt must immediately be rejected by NORM-08 zero retries
    with pytest.raises(SecureLaunchTransitionError, match="max_retries=0"):
        adapter.execute_launch_handshake(req)


def test_out_of_order_handshake_steps_rejected():
    """Prove that attempting protocol steps out of order raises SecureLaunchTransitionError."""
    protocol = SecureLaunchProtocol(backend=MockPreExecPipeLauncherBackend())

    # Cannot pin identity before commit_intent
    with pytest.raises(SecureLaunchTransitionError, match="pin_cgroup_identity requires INTENT_COMMITTED"):
        protocol.pin_cgroup_identity(_MockCgroupIdentity("boot", 1, 2, "nonce"))

    # Cannot verify limits before identity pinned
    protocol.commit_intent("case_1", "slice_1")
    with pytest.raises(SecureLaunchTransitionError, match="verify_limits requires CGROUP_IDENTITY_PINNED"):
        protocol.verify_limits(True, True, True)


# --- 7. End-to-End Guard Integration & Synthetic Escalation Boundary ---


def test_guard_integration_rejects_mock_backend_escalation_in_protected_mode(mock_slice_env):
    """Prove that require_secure_launch=True rejects mock backends fail-closed (mock-to-production escalation prevention)."""
    ledger_adapter = MockSyntheticLedgerAdapter()
    receipt = ledger_adapter.create_mock_receipt(mock_slice_env["case_id"], mock_slice_env["slice_name"])
    backend = MockPreExecPipeLauncherBackend(mock_pid=42000)
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        ledger_adapter=ledger_adapter,
        allow_synthetic_mode=True,
    )

    cfg = CgroupGuardConfig(
        cgroup_root=mock_slice_env["slice_dir"].parent,
        expected_pids_max=64,
        enforce_pids_limit=True,
        require_secure_launch=True,
    )
    guard = CgroupV2LifecycleGuard(
        config=cfg,
        launcher_adapter=adapter,
        delegation_verifier=lambda p: True,
    )

    assert guard.require_secure_launch is True
    assert guard.launch_security_label == LaunchSecurityLabel.CONTROLLED_PRE_EXEC_BARRIER.value
    assert guard.is_atomic_admission is False

    fresh_slice = "case_guard_fresh_01"
    fresh_dir = mock_slice_env["slice_dir"].parent / fresh_slice
    fresh_dir.mkdir(parents=True, exist_ok=True)
    (fresh_dir / "cgroup.procs").write_text("42000\n", encoding="utf-8")
    (fresh_dir / "cgroup.events").write_text("populated 0\nfrozen 0\n", encoding="utf-8")
    (fresh_dir / "pids.events").write_text("max 0\n", encoding="utf-8")
    (fresh_dir / "memory.events").write_text("oom 0\noom_kill 0\n", encoding="utf-8")
    (fresh_dir / "memory.max").write_text("1073741824\n", encoding="utf-8")
    (fresh_dir / "memory.swap.max").write_text("0\n", encoding="utf-8")
    (fresh_dir / "pids.max").write_text("64\n", encoding="utf-8")

    with pytest.raises(MockBackendEscalationError, match="synthetic mock candidate without empirical OS kernel proof"):
        guard.run_guarded_worker(slice_name=fresh_slice)


def test_guard_integration_synthetic_run_does_not_claim_os_success(mock_slice_env):
    """Prove that synthetic/mock adapter execution never yields guard SUCCESS or genuine OS proof."""
    ledger_adapter = MockSyntheticLedgerAdapter()
    receipt = ledger_adapter.create_mock_receipt(mock_slice_env["case_id"], mock_slice_env["slice_name"])
    backend = MockPreExecPipeLauncherBackend(mock_pid=42000)
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        ledger_adapter=ledger_adapter,
        allow_synthetic_mode=True,
    )

    cfg = CgroupGuardConfig(
        cgroup_root=mock_slice_env["slice_dir"].parent,
        expected_pids_max=64,
        enforce_pids_limit=True,
        require_secure_launch=False,  # Permitted in unit test without protected escalation
    )
    guard = CgroupV2LifecycleGuard(
        config=cfg,
        launcher_adapter=adapter,
        delegation_verifier=lambda p: True,
    )

    fresh_slice = "case_guard_synth_02"
    fresh_dir = mock_slice_env["slice_dir"].parent / fresh_slice
    fresh_dir.mkdir(parents=True, exist_ok=True)
    (fresh_dir / "cgroup.procs").write_text("", encoding="utf-8")
    (fresh_dir / "cgroup.events").write_text("populated 0\nfrozen 0\n", encoding="utf-8")
    (fresh_dir / "pids.events").write_text("max 0\n", encoding="utf-8")
    (fresh_dir / "memory.events").write_text("oom 0\noom_kill 0\n", encoding="utf-8")
    (fresh_dir / "memory.max").write_text("1073741824\n", encoding="utf-8")
    (fresh_dir / "memory.swap.max").write_text("0\n", encoding="utf-8")
    (fresh_dir / "pids.max").write_text("64\n", encoding="utf-8")

    evidence = guard.run_guarded_worker(slice_name=fresh_slice)

    # Mock/synthetic execution must NEVER claim guard SUCCESS or genuine ledger persistence
    assert evidence.success is False
    assert evidence.spawn_intent_committed is False
    assert evidence.t_admitted is None
    assert evidence.t_start is None
    assert evidence.atomic_admission is False
    assert "Synthetic candidate execution: empirical OS proof not established" in (evidence.error_message or "")
    assert backend.last_handle is not None
    assert backend.last_handle.pid == 42000
    assert backend.last_handle.solver_executed is True


# --- 8. Comprehensive Fail-Closed Negative Regression Tests (REWORK Points 1-5) ---


def test_negative_missing_limit_files_fail_closed(tmp_path):
    """Prove that missing limit files (memory.max, memory.swap.max, pids.max) fail closed without synthetic pass."""
    slice_dir = tmp_path / "slice_missing_limits"
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.procs").write_text("42000\n", encoding="utf-8")
    # Omit memory.max, memory.swap.max, pids.max entirely!

    backend = MockPreExecPipeLauncherBackend(mock_pid=42000)
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        allow_synthetic_mode=True,
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id="case_missing_limits",
        slice_name="slice_missing_limits",
        slice_dir=slice_dir,
        expected_memory_max=1073741824,
        expected_swap_max=0,
        pids_max=64,
        require_pids_limit=True,
    )

    with pytest.raises(SecureLaunchError, match="Required memory limits not verified prior to launch"):
        adapter.execute_launch_handshake(req)

    assert adapter.protocol.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR


def test_negative_wrong_limit_values_fail_closed(tmp_path):
    """Prove that limit files with incorrect values fail closed without bool(val) loose bypass."""
    slice_dir = tmp_path / "slice_wrong_limits"
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.procs").write_text("42000\n", encoding="utf-8")
    (slice_dir / "memory.max").write_text("536870912\n", encoding="utf-8")  # Wrong: 512MB instead of 1GB
    (slice_dir / "memory.swap.max").write_text("0\n", encoding="utf-8")
    (slice_dir / "pids.max").write_text("64\n", encoding="utf-8")

    backend = MockPreExecPipeLauncherBackend(mock_pid=42000)
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        allow_synthetic_mode=True,
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id="case_wrong_limits",
        slice_name="slice_wrong_limits",
        slice_dir=slice_dir,
        expected_memory_max=1073741824,
        expected_swap_max=0,
        pids_max=64,
    )

    with pytest.raises(SecureLaunchError, match="Required memory limits not verified prior to launch"):
        adapter.execute_launch_handshake(req)

    assert adapter.protocol.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR


def test_negative_mock_identity_rejected_in_protected_mode(tmp_path):
    """Prove that protected mode (allow_synthetic_mode=False) strictly rejects synthetic mock identity fallback."""
    slice_dir = tmp_path / "slice_prot_ident"
    slice_dir.mkdir(parents=True, exist_ok=True)

    backend = MockPreExecPipeLauncherBackend(mock_pid=42000)
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        allow_synthetic_mode=False,  # Protected mode
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id="case_prot_ident",
        slice_name="slice_prot_ident",
        slice_dir=slice_dir,
    )

    with pytest.raises(SecureLauncherAdapterError, match="cgroup identity acquirer required in protected mode"):
        adapter.execute_launch_handshake(req)


def test_negative_missing_starttime_rejected_in_protected_mode(tmp_path):
    """Prove that protected mode strictly rejects missing starttime without hardcoded 987654 fallback."""
    slice_dir = tmp_path / "slice_prot_st"
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.procs").write_text("42000\n", encoding="utf-8")
    (slice_dir / "memory.max").write_text("1073741824\n", encoding="utf-8")
    (slice_dir / "memory.swap.max").write_text("0\n", encoding="utf-8")
    (slice_dir / "pids.max").write_text("64\n", encoding="utf-8")

    # Backend that produces a handle with starttime = None
    backend = MockPreExecPipeLauncherBackend(mock_pid=42000)
    orig_request_launch = backend.request_launch
    def _launch_no_st(*args, **kwargs):
        h = orig_request_launch(*args, **kwargs)
        object.__setattr__(h, "starttime", None)
        return h
    backend.request_launch = _launch_no_st

    identity = _MockCgroupIdentity("boot-1", 1, 2, "nonce-1")
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        allow_synthetic_mode=False,
        identity_acquirer=lambda p: identity,
        starttime_getter=lambda pid: None,  # No OS starttime available
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id="case_prot_st",
        slice_name="slice_prot_st",
        slice_dir=slice_dir,
        expected_memory_max=1073741824,
        expected_swap_max=0,
        pids_max=64,
    )

    with pytest.raises(PIDReuseDetectedError, match="process starttime could not be verified"):
        adapter.execute_launch_handshake(req)


def test_negative_fake_cgroup_membership_rejected_in_protected_mode(tmp_path):
    """Prove that protected mode strictly rejects missing/unverified cgroup membership without [pid] fallback."""
    slice_dir = tmp_path / "slice_prot_mem"
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "memory.max").write_text("1073741824\n", encoding="utf-8")
    (slice_dir / "memory.swap.max").write_text("0\n", encoding="utf-8")
    (slice_dir / "pids.max").write_text("64\n", encoding="utf-8")
    # cgroup.procs is missing or contains other pid!
    (slice_dir / "cgroup.procs").write_text("99999\n", encoding="utf-8")

    identity = _MockCgroupIdentity("boot-1", 1, 2, "nonce-1")
    backend = MockPreExecPipeLauncherBackend(mock_pid=42000)
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        allow_synthetic_mode=False,
        identity_acquirer=lambda p: identity,
        starttime_getter=lambda pid: 987654,
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id="case_prot_mem",
        slice_name="slice_prot_mem",
        slice_dir=slice_dir,
        expected_memory_max=1073741824,
        expected_swap_max=0,
        pids_max=64,
    )

    with pytest.raises(WrongCgroupError, match="admission readback verification failed"):
        adapter.execute_launch_handshake(req)


def test_negative_no_filesystem_mutation_during_handshake(tmp_path):
    """Prove that execute_launch_handshake does NOT write to cgroup.procs or cgroup.events on disk."""
    slice_dir = tmp_path / "slice_no_mutate"
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.procs").write_text("42000\n", encoding="utf-8")
    (slice_dir / "cgroup.events").write_text("populated 1\nfrozen 0\n", encoding="utf-8")
    (slice_dir / "memory.max").write_text("1073741824\n", encoding="utf-8")
    (slice_dir / "memory.swap.max").write_text("0\n", encoding="utf-8")
    (slice_dir / "pids.max").write_text("64\n", encoding="utf-8")

    ledger_adapter = MockSyntheticLedgerAdapter()
    receipt = ledger_adapter.create_mock_receipt("case_no_mutate", "slice_no_mutate")
    backend = MockPreExecPipeLauncherBackend(mock_pid=42000)
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        ledger_adapter=ledger_adapter,
        allow_synthetic_mode=True,
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id="case_no_mutate",
        slice_name="slice_no_mutate",
        slice_dir=slice_dir,
        durable_ledger_proof=receipt,
        expected_memory_max=1073741824,
        expected_swap_max=0,
        pids_max=64,
    )

    result = adapter.execute_launch_handshake(req)
    assert result.is_start_authorized is True

    # Assert that cgroup.events was NOT modified to populated 0
    events_text = (slice_dir / "cgroup.events").read_text(encoding="utf-8")
    assert events_text == "populated 1\nfrozen 0\n"

    # Assert that cgroup.procs was NOT mutated
    procs_text = (slice_dir / "cgroup.procs").read_text(encoding="utf-8")
    assert procs_text == "42000\n"


def test_negative_legacy_escape_rejected_in_protected_mode(mock_slice_env):
    """Prove that allow_legacy_escape=True cannot bypass protection when allow_synthetic_mode=False."""
    backend = LegacyPopenLaunchBackend()
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        allow_synthetic_mode=False,  # Protected mode
        allow_legacy_escape=True,    # Must NOT permit bypass in protected mode!
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
        slice_dir=mock_slice_env["slice_dir"],
    )

    with pytest.raises(LegacyLaunchEscapeError, match="legacy subprocess.Popen cannot be used for protected execution"):
        adapter.execute_launch_handshake(req)


def test_negative_repeated_handshake_rejected_adapter_reuse(mock_slice_env):
    """Prove that reusing the same adapter instance for multiple handshakes is strictly rejected with AdapterReuseError."""
    ledger_adapter = MockSyntheticLedgerAdapter()
    receipt = ledger_adapter.create_mock_receipt(mock_slice_env["case_id"], mock_slice_env["slice_name"])
    backend = MockPreExecPipeLauncherBackend(mock_pid=42000)
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        ledger_adapter=ledger_adapter,
        allow_synthetic_mode=True,
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
        slice_dir=mock_slice_env["slice_dir"],
        durable_ledger_proof=receipt,
        expected_memory_max=1073741824,
        expected_swap_max=0,
        pids_max=64,
    )

    result = adapter.execute_launch_handshake(req)
    assert result.is_start_authorized is True

    # Second execution must raise AdapterReuseError
    with pytest.raises(AdapterReuseError, match="Adapter reuse prohibited"):
        adapter.execute_launch_handshake(req)


def test_negative_receipt_reuse_rejected(mock_slice_env):
    """Prove that reusing the same durable ledger receipt across adapter instances is strictly rejected."""
    ledger_adapter = MockSyntheticLedgerAdapter()
    receipt = ledger_adapter.create_mock_receipt(mock_slice_env["case_id"], mock_slice_env["slice_name"])

    backend1 = MockPreExecPipeLauncherBackend(mock_pid=42000)
    adapter1 = SecureLauncherLifecycleAdapter(backend=backend1, ledger_adapter=ledger_adapter, allow_synthetic_mode=True)
    req1 = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
        slice_dir=mock_slice_env["slice_dir"],
        durable_ledger_proof=receipt,
        expected_memory_max=1073741824,
        expected_swap_max=0,
        pids_max=64,
    )
    adapter1.execute_launch_handshake(req1)

    # Second instance attempting to reuse the same receipt
    backend2 = MockPreExecPipeLauncherBackend(mock_pid=42001)
    adapter2 = SecureLauncherLifecycleAdapter(backend=backend2, ledger_adapter=ledger_adapter, allow_synthetic_mode=True)
    req2 = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id=mock_slice_env["case_id"],
        slice_name=mock_slice_env["slice_name"],
        slice_dir=mock_slice_env["slice_dir"],
        durable_ledger_proof=receipt,
        expected_memory_max=1073741824,
        expected_swap_max=0,
        pids_max=64,
    )
    with pytest.raises(AdapterReuseError, match="Receipt reuse prohibited"):
        adapter2.execute_launch_handshake(req2)


def test_clone3_candidate_is_atomic_false_without_os_proof(mock_slice_env):
    """Prove that guard.is_atomic_admission evaluates strictly to False for MockClone3LauncherBackend without OS proof."""
    backend = MockClone3LauncherBackend()
    assert backend.is_atomic is True
    assert backend.has_os_proof is False

    adapter = SecureLauncherLifecycleAdapter(backend=backend, allow_synthetic_mode=True)
    guard = CgroupV2LifecycleGuard(launcher_adapter=adapter)

    # Invariant: clone3 candidate cannot claim atomic admission without empirical OS proof (A1-F-006: OPEN/BLOCKED)
    assert guard.is_atomic_admission is False
    assert guard.launch_security_label == LaunchSecurityLabel.KERNEL_ATOMIC_CANDIDATE.value
