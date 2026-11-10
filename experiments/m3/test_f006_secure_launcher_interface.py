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
    CgroupSecurityError,
    CgroupV2LifecycleGuard,
    ConfigValidationError,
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
    SecureLaunchRequiredError,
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


def test_guard_rejects_mock_adapter_before_any_side_effects(mock_slice_env):
    """Prove that live CgroupV2LifecycleGuard strictly rejects mock adapters BEFORE creating slices or calling pidfd_open."""
    backend = MockPreExecPipeLauncherBackend(mock_pid=42000)
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        allow_synthetic_mode=True,
    )

    cfg = CgroupGuardConfig(
        cgroup_root=mock_slice_env["slice_dir"].parent,
        expected_pids_max=64,
        enforce_pids_limit=True,
    )
    guard = CgroupV2LifecycleGuard(
        config=cfg,
        launcher_adapter=adapter,
        delegation_verifier=lambda p: True,
    )

    uncreated_slice = "slice_should_never_exist"
    slice_path = mock_slice_env["slice_dir"].parent / uncreated_slice

    # Must raise MockBackendEscalationError fail-closed
    with pytest.raises(MockBackendEscalationError, match="cannot be executed in live CgroupV2LifecycleGuard"):
        guard.run_guarded_worker(slice_name=uncreated_slice)

    # Invariant: No slice directory was created on disk; no pidfd was opened
    assert not slice_path.exists(), "Slice directory must not be created when mock adapter is rejected"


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

    # Unit level: _acquire_identity must fail-closed without synthetic fallback
    with pytest.raises(SecureLauncherAdapterError, match="cgroup identity acquirer required in protected mode"):
        adapter._acquire_identity(slice_dir)

    # Protocol level: handshake strictly rejects unverified launcher in protected mode
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id="case_prot_ident",
        slice_name="slice_prot_ident",
        slice_dir=slice_dir,
    )
    with pytest.raises(SecureLauncherAdapterError, match="cgroup identity acquirer required in protected mode"):
        adapter.execute_launch_handshake(req)


def test_negative_missing_starttime_rejected_in_protected_mode(tmp_path):
    """Prove that protected mode strictly rejects missing starttime and forbids fallback to handle.starttime."""
    slice_dir = tmp_path / "slice_prot_st"
    slice_dir.mkdir(parents=True, exist_ok=True)

    backend = MockPreExecPipeLauncherBackend(mock_pid=42000)
    handle = backend.request_launch(["python3", "-m", "worker"])
    assert handle.starttime is not None  # Backend declares mock starttime=987654

    # Case 1: starttime_getter returns None -> must NOT fallback to handle.starttime
    adapter_none_getter = SecureLauncherLifecycleAdapter(
        backend=backend,
        allow_synthetic_mode=False,
        starttime_getter=lambda pid: None,
    )
    with pytest.raises(PIDReuseDetectedError, match="starttime_getter returned None"):
        adapter_none_getter._resolve_starttime(handle)

    # Case 2: starttime_getter is None -> must NOT fallback to handle.starttime in protected mode
    adapter_no_getter = SecureLauncherLifecycleAdapter(
        backend=backend,
        allow_synthetic_mode=False,
        starttime_getter=None,
    )
    with pytest.raises(PIDReuseDetectedError, match="starttime verification from OS kernel required"):
        adapter_no_getter._resolve_starttime(handle)


def test_negative_fake_cgroup_membership_rejected_in_protected_mode(tmp_path):
    """Prove that protected mode strictly returns empty procs readback without [pid] synthetic fallback."""
    slice_dir = tmp_path / "slice_prot_mem"
    slice_dir.mkdir(parents=True, exist_ok=True)
    # cgroup.procs contains other pid
    (slice_dir / "cgroup.procs").write_text("99999\n", encoding="utf-8")

    adapter = SecureLauncherLifecycleAdapter(allow_synthetic_mode=False)
    procs = adapter._read_cgroup_procs(slice_dir, pid=42000)
    assert 42000 not in procs, "PID must not appear in procs when not present on disk"
    assert procs == [99999]

    # When file is completely missing in protected mode, returns [] without [pid] fallback
    missing_dir = tmp_path / "slice_missing_procs"
    missing_dir.mkdir(parents=True, exist_ok=True)
    procs_missing = adapter._read_cgroup_procs(missing_dir, pid=42000)
    assert procs_missing == [], "Missing cgroup.procs must return empty list in protected mode"


def test_negative_synthetic_mode_rejects_real_host_cgroup_path(tmp_path):
    """Prove that synthetic mode strictly rejects paths starting with /sys or /proc (mock isolation violation)."""
    backend = MockPreExecPipeLauncherBackend(mock_pid=42000)
    adapter = SecureLauncherLifecycleAdapter(
        backend=backend,
        allow_synthetic_mode=True,
    )
    req = SecureLaunchRequest(
        cmd=["python3", "-m", "worker"],
        case_id="case_sys_violation",
        slice_name="case_sys_violation",
        slice_dir=Path("/sys/fs/cgroup/qit_benchmark/case_synth_01"),
        expected_memory_max=1073741824,
        expected_swap_max=0,
        pids_max=64,
    )

    with pytest.raises(SecureLauncherAdapterError, match="Mock isolation violation"):
        adapter.execute_launch_handshake(req)


def test_negative_verify_limits_fails_closed_when_pids_max_budget_is_none(tmp_path):
    """Prove that _verify_limits_on_disk fails closed (pids_ok=False) when pids_max expected budget is None."""
    slice_dir = tmp_path / "slice_limits_none_budget"
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.procs").write_text("42000\n", encoding="utf-8")
    (slice_dir / "memory.max").write_text("1073741824\n", encoding="utf-8")
    (slice_dir / "memory.swap.max").write_text("0\n", encoding="utf-8")
    (slice_dir / "pids.max").write_text("64\n", encoding="utf-8")

    adapter = SecureLauncherLifecycleAdapter(allow_synthetic_mode=True)
    mem_ok, swap_ok, pids_ok = adapter._verify_limits_on_disk(
        slice_dir,
        pids_max=None,  # Missing expected budget!
        expected_mem=1073741824,
        expected_swap_max=0,
    )
    assert pids_ok is False, "Missing pids_max budget must fail closed without bool(val) loose bypass"
    assert mem_ok is True
    assert swap_ok is True


def test_is_authorized_for_start_is_strictly_false_in_protected_mode():
    """Prove that adapter.is_authorized_for_start is strictly False when allow_synthetic_mode=False under Phase A1."""
    backend = MockPreExecPipeLauncherBackend(mock_pid=42000)
    assert backend.is_authorized_for_start is True  # Mock model declares True

    adapter = SecureLauncherLifecycleAdapter(backend=backend, allow_synthetic_mode=False)
    # Invariant: Self-reported boolean cannot produce security claim in protected mode under A1
    assert adapter.is_authorized_for_start is False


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


# ==============================================================================
# 9. A1-Rework: NORM-02 Absolute Prohibition & Protected Fail-Closed Tests
# ==============================================================================


def test_norm02_allow_cgroup_kill_config_rejected_fail_closed(tmp_path: Path):
    """NORM-02: Configuring allow_cgroup_kill=True fails closed with ConfigValidationError."""
    fake_root = tmp_path / "sys_fs_cgroup" / "qit_test"
    fake_root.mkdir(parents=True, exist_ok=True)

    # 1. Protected/default configuration
    with pytest.raises(ConfigValidationError, match="allow_cgroup_kill=True is strictly prohibited under NORM-02"):
        CgroupGuardConfig(
            cgroup_root=fake_root,
            allow_cgroup_kill=True,
        )

    # 2. Unprotected configuration (all security guards set to False / None)
    with pytest.raises(ConfigValidationError, match="allow_cgroup_kill=True is strictly prohibited under NORM-02"):
        CgroupGuardConfig(
            cgroup_root=fake_root,
            enforce_cgroup2=False,
            require_secure_launch=False,
            require_spawn_intent=False,
            expected_pids_max=None,
            allow_cgroup_kill=True,
        )


def test_norm02_kill_cgroup_processes_rejects_cgroup_kill(tmp_path: Path):
    """NORM-02: kill_cgroup_processes raises CgroupSecurityError if allow_cgroup_kill is attempted."""
    slice_dir = tmp_path / "slice_norm02"
    slice_dir.mkdir(parents=True, exist_ok=True)
    cgroup_kill_file = slice_dir / "cgroup.kill"
    cgroup_kill_file.write_text("0\n", encoding="utf-8")

    # Case 1: Protected config mutation bypass
    cfg_protected = CgroupGuardConfig(cgroup_root=tmp_path)
    object.__setattr__(cfg_protected, "allow_cgroup_kill", True)
    guard_prot = CgroupV2LifecycleGuard(config=cfg_protected)

    with pytest.raises(CgroupSecurityError, match="cgroup.kill execution is strictly prohibited under NORM-02"):
        guard_prot.kill_cgroup_processes(slice_dir)

    assert cgroup_kill_file.read_text(encoding="utf-8") == "0\n"

    # Case 2: Unprotected config mutation bypass
    cfg_unprotected = CgroupGuardConfig(
        cgroup_root=tmp_path,
        enforce_cgroup2=False,
        require_secure_launch=False,
        require_spawn_intent=False,
        expected_pids_max=None,
    )
    object.__setattr__(cfg_unprotected, "allow_cgroup_kill", True)
    guard_unprot = CgroupV2LifecycleGuard(config=cfg_unprotected)

    with pytest.raises(CgroupSecurityError, match="cgroup.kill execution is strictly prohibited under NORM-02"):
        guard_unprot.kill_cgroup_processes(slice_dir)

    assert cgroup_kill_file.read_text(encoding="utf-8") == "0\n"

    # Case 3: Normal execution without mutation - cgroup.kill exists but is NEVER written
    cfg_normal = CgroupGuardConfig(
        cgroup_root=tmp_path,
        enforce_cgroup2=False,
        require_secure_launch=False,
        require_spawn_intent=False,
    )
    guard_normal = CgroupV2LifecycleGuard(config=cfg_normal)
    guard_normal.kill_cgroup_processes(slice_dir)
    assert cgroup_kill_file.read_text(encoding="utf-8") == "0\n"


def test_norm02_prohibits_os_killpg_in_lifecycle_guard():
    """NORM-02: os.killpg is strictly forbidden in cgroup_lifecycle_guard module."""
    import inspect
    import experiments.m3.cgroup_lifecycle_guard as guard_mod

    source = inspect.getsource(guard_mod)
    assert "os.killpg" not in source, "NORM-02 violation: os.killpg found in cgroup_lifecycle_guard"


def test_guard_run_guarded_worker_live_cgroup_requires_secure_launcher_adapter(tmp_path: Path):
    """A1-F-006: run_guarded_worker in live protected execution without adapter fails closed with SecureLaunchRequiredError."""
    fake_root = tmp_path / "sys_fs_cgroup" / "qit_live"
    fake_root.mkdir(parents=True, exist_ok=True)
    cfg = CgroupGuardConfig(
        cgroup_root=fake_root,
        enforce_cgroup2=True,
        expected_pids_max=64,
        enforce_pids_limit=True,
    )
    # No delegation_verifier -> live protected execution mode
    guard = CgroupV2LifecycleGuard(config=cfg, launcher_adapter=None)

    with pytest.raises(SecureLaunchRequiredError, match="Protected execution requires a verified secure launcher adapter"):
        guard.run_guarded_worker("slice_live_no_adapter")


def test_execute_guarded_case_requires_secure_launcher_adapter(tmp_path: Path):
    """A1-F-006: execute_guarded_case with protected configuration and no adapter fails closed with GuardedCaseRunnerError."""
    from experiments.m3.guarded_case_runner import execute_guarded_case, GuardedCaseRunnerError
    from experiments.m3.budget_decision_engine import OracleEvidence

    fake_root = tmp_path / "sys_fs_cgroup" / "qit_live_case"
    fake_root.mkdir(parents=True, exist_ok=True)
    cfg = CgroupGuardConfig(
        cgroup_root=fake_root,
        enforce_cgroup2=True,
        require_spawn_intent=True,
        expected_pids_max=64,
        enforce_pids_limit=True,
    )
    guard = CgroupV2LifecycleGuard(config=cfg, launcher_adapter=None)
    guard._intent_persister = lambda *args: None

    oracle = OracleEvidence(oracle_validation_passed=True, is_feasible=True, makespan=10)

    with pytest.raises(GuardedCaseRunnerError, match="Protection-required execution requires a verified secure launcher adapter"):
        execute_guarded_case(
            case_id="case_protected_no_adapter",
            manifest_id="manifest_01",
            oracle=oracle,
            guard=guard,
            rss_peak_bytes=100_000,
        )


def test_guard_backward_compatibility_for_synthetic_unit_tests(mock_slice_env):
    """Verify backward compatibility: unit test configs with mock verifiers do not fail-closed on adapter absence."""
    cfg = CgroupGuardConfig(
        cgroup_root=mock_slice_env["slice_dir"].parent,
        enforce_cgroup2=False,
        expected_pids_max=64,
    )
    guard = CgroupV2LifecycleGuard(
        config=cfg,
        delegation_verifier=lambda p: True,
        launcher_adapter=None,
    )
    # Neither live execution nor require_secure_launch -> no adapter exception on pre-launch checks
    assert guard.require_secure_launch is False
    assert guard.launcher_adapter is None

