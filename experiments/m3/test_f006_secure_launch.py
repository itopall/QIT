"""Synthetic unit tests for M3/WP7 A1-F-006 secure process launch protocol.

Verifies:
1. Architectural evaluation & security classifications for launch mechanisms:
   - Legacy Popen -> cgroup.procs is strictly labeled VULNERABLE_NON_ATOMIC_POPEN and F-006 OPEN/BLOCKED.
   - Legacy backend strictly rejects authorize_start() fail-closed.
   - Minimal external launcher (qit-launcher) + pre-exec pipe provides controlled barrier.
   - clone3(CLONE_INTO_CGROUP) is a candidate architecture; mock is_atomic=True is NOT OS proof.
2. Monotonic forward state transitions:
   UNINITIALIZED -> INTENT_COMMITTED -> CGROUP_IDENTITY_PINNED -> LIMITS_VERIFIED
   -> LAUNCH_REQUESTED -> ADMISSION_VERIFIED -> START_AUTHORIZED.
3. Strict fail-closed PID and starttime verification (PID reuse prevention):
   - Mismatched PID locks in BLOCKED_WRONG_CGROUP.
   - Missing, non-positive, or mismatched starttime locks in BLOCKED_IDENTITY_MISMATCH.
4. Strict full cgroup identity tuple verification (NORM-03):
   - observed_identity cannot be None.
   - Full (boot_id, mount_id, cgroup_ino, nonce) must match pinned identity.
   - Any missing field or mismatch locks in BLOCKED_IDENTITY_MISMATCH.
5. Pre-exec barrier release error containment & limits verification:
   - Barrier release returning False or raising exception locks in BLOCKED_PRE_ADMISSION_ERROR.
   - verify_limits(pids_max_verified=None) in protected flow locks in BLOCKED_PRE_ADMISSION_ERROR.
6. Durable ledger commit separation from state machine (NORM-01):
   - commit_intent() is strictly in-memory state transition, NOT durable persistence proof.
   - Fake or forged durable ledger proofs are rejected fail-closed.
   - Attempting to obtain START with unverified durable ledger under strict policy fails closed.
7. Preservation of canonical norms: NORM-01, NORM-02, NORM-03, NORM-04, NORM-05, NORM-07, NORM-08, NORM-12.
8. Audit phase status: A1 PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL, A2-A5 NOT_AUTHORIZED,
   35 OS tests NOT_RUN, NORM-06 & recovery BLOCKED, DEC-0025 untouched.
"""

from __future__ import annotations

from dataclasses import dataclass
import pytest

from experiments.m3.cgroup_lifecycle_guard import (
    A1_F006_AUDIT_STATUS,
    CgroupGuardConfig,
    CgroupV2LifecycleGuard,
    GuardedExecutionResult,
    IS_ATOMIC_ADMISSION,
    LEGACY_LAUNCH_SECURITY_LABEL,
)
from experiments.m3.secure_launch_protocol import (
    A1_F006_STATUS,
    A1_F007_STATUS,
    AUDIT_PHASE_STATUS,
    EMPIRICAL_TESTS_STATUS,
    RECOVERY_STATUS,
    CgroupIdentityMismatchError,
    DurableLedgerClassification,
    DurableLedgerCommitReceipt,
    FindingStatus,
    LaunchMode,
    LaunchProcessHandle,
    LaunchSecurityLabel,
    LegacyPopenLaunchBackend,
    MockClone3LauncherBackend,
    MockPreExecPipeLauncherBackend,
    MockSyntheticLedgerAdapter,
    ParentCrashDetectedError,
    PreAdmissionCrashError,
    PreAdmissionEOFError,
    PreAdmissionTimeoutError,
    SecureLaunchError,
    SecureLaunchProtocol,
    SecureLaunchState,
    SecureLaunchTransitionError,
    TrustedLedgerAdapter,
    WrongCgroupError,
)


@dataclass
class DummyCgroupIdentity:
    """Mock cgroup identity tuple for NORM-03 testing."""

    cgroup_ino: int = 12345
    cgroup_mount_id: int = 42
    cgroup_boot_id: str = "boot-uuid-001"
    cgroup_nonce: str = "nonce-abc-123"


# --- Group 1: Architectural Evaluation & Mode Properties ---


def test_architectural_mode_properties() -> None:
    """Verify security classifications and audit status across launch backends."""
    # 1. Legacy Popen backend
    legacy = LegacyPopenLaunchBackend()
    assert legacy.mode == LaunchMode.LEGACY_POPEN
    assert legacy.is_atomic is False
    assert legacy.security_label == LaunchSecurityLabel.VULNERABLE_NON_ATOMIC_POPEN
    assert legacy.f006_status == FindingStatus.OPEN_BLOCKED.value
    assert legacy.is_authorized_for_start is False
    assert legacy.has_os_proof is False
    assert legacy.is_synthetic_model is False

    # 2. Minimal external launcher + pre-exec pipe (Primary Workable)
    pipe_launcher = MockPreExecPipeLauncherBackend()
    assert pipe_launcher.mode == LaunchMode.PRE_EXEC_PIPE_LAUNCHER
    assert pipe_launcher.is_atomic is False  # Runs host launcher, but holds solver barrier
    assert pipe_launcher.security_label == LaunchSecurityLabel.CONTROLLED_PRE_EXEC_BARRIER
    assert pipe_launcher.f006_status == FindingStatus.OPEN_BLOCKED.value
    assert pipe_launcher.is_authorized_for_start is True
    assert pipe_launcher.has_os_proof is False
    assert pipe_launcher.is_synthetic_model is True

    # 3. clone3(CLONE_INTO_CGROUP) (Candidate Architecture)
    clone3_backend = MockClone3LauncherBackend()
    assert clone3_backend.mode == LaunchMode.CLONE3_CGROUP
    assert clone3_backend.is_atomic is True  # Modeled candidate semantics in synthetic mock
    assert clone3_backend.security_label == LaunchSecurityLabel.KERNEL_ATOMIC_CANDIDATE
    assert clone3_backend.f006_status == FindingStatus.OPEN_BLOCKED.value
    assert clone3_backend.has_os_proof is False  # Strictly: NOT empirical OS proof (35 OS tests NOT_RUN)
    assert clone3_backend.is_synthetic_model is True


def test_legacy_flow_labeling_in_guard() -> None:
    """Verify that CgroupV2LifecycleGuard and GuardedExecutionResult do NOT claim atomic admission."""
    guard = CgroupV2LifecycleGuard()
    assert guard.is_atomic_admission is False
    assert guard.f006_status == "OPEN/BLOCKED"
    assert guard.launch_security_label == "VULNERABLE_NON_ATOMIC_POPEN"

    assert IS_ATOMIC_ADMISSION is False
    assert A1_F006_AUDIT_STATUS == "OPEN/BLOCKED"
    assert LEGACY_LAUNCH_SECURITY_LABEL == "VULNERABLE_NON_ATOMIC_POPEN"

    # Verify GuardedExecutionResult defaults
    result = GuardedExecutionResult(
        slice_name="test_slice",
        exit_code=0,
        stdout_text="",
        stderr_text="",
        stage_reached=None,  # type: ignore[arg-type]
        success=True,
    )
    assert result.atomic_admission is False
    assert result.f006_status == "OPEN/BLOCKED"
    assert result.launch_security_label == "VULNERABLE_NON_ATOMIC_POPEN"


# --- Group 2: Happy Path Monotonic Transitions ---


def test_happy_path_pre_exec_pipe_launcher() -> None:
    """Verify complete successful progression of the secure launch protocol in synthetic mock mode."""
    mock_adapter = MockSyntheticLedgerAdapter()
    backend = MockPreExecPipeLauncherBackend(mock_pid=42001, mock_ppid=1001)
    proto = SecureLaunchProtocol(
        backend=backend,
        allow_synthetic_mode=True,
        ledger_adapter=mock_adapter,
    )

    # Initial state
    assert proto.state == SecureLaunchState.UNINITIALIZED
    assert proto.is_start_authorized is False
    assert proto.is_blocked is False

    # 1. Commit Intent (NORM-01) with verified synthetic mock receipt
    receipt = mock_adapter.create_mock_receipt(case_id="case_001", slice_name="qit_slice_001")
    proto.commit_intent(case_id="case_001", slice_name="qit_slice_001", durable_ledger_proof=receipt)
    assert proto.state == SecureLaunchState.INTENT_COMMITTED
    assert proto.is_start_authorized is False
    assert proto.is_durable_ledger_verified is True
    assert proto.durable_ledger_classification == DurableLedgerClassification.SYNTHETIC_MOCK_VERIFIED

    # 2. Pin Cgroup Identity (NORM-03)
    identity = DummyCgroupIdentity(cgroup_ino=99991)
    proto.pin_cgroup_identity(identity)
    assert proto.state == SecureLaunchState.CGROUP_IDENTITY_PINNED
    assert proto.is_start_authorized is False

    # 3. Verify Limits on Disk
    proto.verify_limits(
        memory_max_verified=True,
        swap_max_verified=True,
        pids_max_verified=True,
    )
    assert proto.state == SecureLaunchState.LIMITS_VERIFIED
    assert proto.is_start_authorized is False

    # 4. Request Launch (Holding pre-exec barrier)
    handle = proto.request_launch(cmd=["python3", "-m", "worker"], expected_ppid=1001)
    assert proto.state == SecureLaunchState.LAUNCH_REQUESTED
    assert handle.pid == 42001
    assert handle.barrier_held is True
    assert handle.barrier_released is False
    assert handle.solver_executed is False  # Solver has NOT run yet
    assert proto.is_start_authorized is False

    # 5. Verify Admission (PID attached to cgroup.procs readback)
    proto.verify_admission(
        pid=handle.pid,
        observed_cgroup_procs=[handle.pid],
        observed_identity=identity,
        starttime=handle.starttime,
    )
    assert proto.state == SecureLaunchState.ADMISSION_VERIFIED
    assert handle.barrier_held is True
    assert handle.barrier_released is False
    assert handle.solver_executed is False  # Solver STILL has NOT run
    assert proto.is_start_authorized is False

    # 6. Authorize START
    proto.authorize_start()
    assert proto.state == SecureLaunchState.START_AUTHORIZED
    assert proto.is_start_authorized is True
    assert handle.barrier_held is False
    assert handle.barrier_released is True
    assert handle.solver_executed is True  # Solver is now authorized to run

    # Verify audit trail completeness
    trail = proto.audit_trail
    assert len(trail) == 6
    expected_transitions = [
        (SecureLaunchState.UNINITIALIZED, SecureLaunchState.INTENT_COMMITTED),
        (SecureLaunchState.INTENT_COMMITTED, SecureLaunchState.CGROUP_IDENTITY_PINNED),
        (SecureLaunchState.CGROUP_IDENTITY_PINNED, SecureLaunchState.LIMITS_VERIFIED),
        (SecureLaunchState.LIMITS_VERIFIED, SecureLaunchState.LAUNCH_REQUESTED),
        (SecureLaunchState.LAUNCH_REQUESTED, SecureLaunchState.ADMISSION_VERIFIED),
        (SecureLaunchState.ADMISSION_VERIFIED, SecureLaunchState.START_AUTHORIZED),
    ]
    for record, (expected_from, expected_to) in zip(trail, expected_transitions):
        assert record.from_state == expected_from
        assert record.to_state == expected_to
        assert record.timestamp_utc is not None


# --- Group 3: Fail-Closed Pre-Admission Crash (NORM-04, NORM-05) ---


def test_fail_closed_pre_admission_crash_on_launch() -> None:
    """Pre-admission crash during spawn must transition to BLOCKED_UNADMITTED_CRASH and forbid START."""
    backend = MockPreExecPipeLauncherBackend(simulate_pre_admission_crash=True)
    proto = SecureLaunchProtocol(backend=backend)

    proto.commit_intent("case_crash", "slice_crash")
    proto.pin_cgroup_identity(DummyCgroupIdentity())
    proto.verify_limits(memory_max_verified=True, swap_max_verified=True, pids_max_verified=True)

    with pytest.raises(PreAdmissionCrashError, match="Worker crashed with SIGSEGV"):
        proto.request_launch(["python3", "-m", "worker"])

    assert proto.state == SecureLaunchState.BLOCKED_UNADMITTED_CRASH
    assert proto.is_blocked is True
    assert proto.is_start_authorized is False

    # Attempting to authorize START must fail closed
    with pytest.raises(SecureLaunchTransitionError, match="(locked in fail-closed state|must be ADMISSION_VERIFIED)"):
        proto.authorize_start()

    assert proto.is_start_authorized is False


def test_fail_closed_crash_before_admission_verification() -> None:
    """Child death before admission verification must lock in BLOCKED_UNADMITTED_CRASH."""
    backend = MockPreExecPipeLauncherBackend()
    proto = SecureLaunchProtocol(backend=backend)

    identity = DummyCgroupIdentity()
    proto.commit_intent("case_crash2", "slice_crash2")
    proto.pin_cgroup_identity(identity)
    proto.verify_limits(memory_max_verified=True, swap_max_verified=True, pids_max_verified=True)
    handle = proto.request_launch(["python3", "-m", "worker"])

    # Simulate process death prior to admission verification
    handle.is_alive = False
    handle.returncode = -9

    with pytest.raises(PreAdmissionCrashError, match="died prematurely before admission"):
        proto.verify_admission(
            handle.pid,
            observed_cgroup_procs=[handle.pid],
            observed_identity=identity,
            starttime=handle.starttime,
        )

    assert proto.state == SecureLaunchState.BLOCKED_UNADMITTED_CRASH
    assert proto.is_blocked is True
    assert proto.is_start_authorized is False

    with pytest.raises(SecureLaunchTransitionError):
        proto.authorize_start()


# --- Group 4: Fail-Closed Pre-Admission Pipe EOF ---


def test_fail_closed_pre_admission_pipe_eof() -> None:
    """Sync pipe EOF (supervisor died or closed pipe without token) locks in BLOCKED_PRE_ADMISSION_EOF."""
    backend = MockPreExecPipeLauncherBackend(simulate_pipe_eof=True)
    proto = SecureLaunchProtocol(backend=backend)

    proto.commit_intent("case_eof", "slice_eof")
    proto.pin_cgroup_identity(DummyCgroupIdentity())
    proto.verify_limits(memory_max_verified=True, swap_max_verified=True, pids_max_verified=True)

    with pytest.raises(PreAdmissionEOFError, match="Sync pipe received EOF"):
        proto.request_launch(["python3", "-m", "worker"])

    assert proto.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_EOF
    assert proto.is_blocked is True
    assert proto.is_start_authorized is False

    with pytest.raises(SecureLaunchTransitionError):
        proto.authorize_start()

    assert proto.is_start_authorized is False


# --- Group 5: Fail-Closed Pre-Admission Timeout ---


def test_fail_closed_pre_admission_startup_timeout() -> None:
    """Pre-admission startup timeout locks in BLOCKED_STARTUP_TIMEOUT."""
    backend = MockPreExecPipeLauncherBackend(simulate_startup_timeout=True)
    proto = SecureLaunchProtocol(backend=backend)

    proto.commit_intent("case_timeout", "slice_timeout")
    proto.pin_cgroup_identity(DummyCgroupIdentity())
    proto.verify_limits(memory_max_verified=True, swap_max_verified=True, pids_max_verified=True)

    with pytest.raises(PreAdmissionTimeoutError, match="exceeded startup timeout"):
        proto.request_launch(["python3", "-m", "worker"])

    assert proto.state == SecureLaunchState.BLOCKED_STARTUP_TIMEOUT
    assert proto.is_blocked is True
    assert proto.is_start_authorized is False

    with pytest.raises(SecureLaunchTransitionError):
        proto.authorize_start()


# --- Group 6: Fail-Closed Wrong Cgroup ---


def test_fail_closed_wrong_cgroup() -> None:
    """Child PID not found in cgroup.procs readback locks in BLOCKED_WRONG_CGROUP."""
    backend = MockPreExecPipeLauncherBackend(mock_pid=77777)
    proto = SecureLaunchProtocol(backend=backend)

    identity = DummyCgroupIdentity()
    proto.commit_intent("case_wrong_cg", "slice_wrong_cg")
    proto.pin_cgroup_identity(identity)
    proto.verify_limits(memory_max_verified=True, swap_max_verified=True, pids_max_verified=True)
    handle = proto.request_launch(["python3", "-m", "worker"])

    # cgroup.procs contains other PIDs, but not 77777
    with pytest.raises(WrongCgroupError, match="admission readback verification failed"):
        proto.verify_admission(
            handle.pid,
            observed_cgroup_procs=[100, 200, 300],
            observed_identity=identity,
            starttime=handle.starttime,
        )

    assert proto.state == SecureLaunchState.BLOCKED_WRONG_CGROUP
    assert proto.is_blocked is True
    assert proto.is_start_authorized is False
    assert handle.is_alive is False  # Aborted/killed

    with pytest.raises(SecureLaunchTransitionError):
        proto.authorize_start()


# --- Group 7: Fail-Closed Cgroup Identity Mismatch (NORM-03) ---


def test_fail_closed_cgroup_identity_mismatch() -> None:
    """Cgroup inode mismatch between pre-spawn and admission locks in BLOCKED_IDENTITY_MISMATCH."""
    backend = MockPreExecPipeLauncherBackend(mock_pid=88888)
    proto = SecureLaunchProtocol(backend=backend)

    pinned_identity = DummyCgroupIdentity(cgroup_ino=50001)
    recycled_identity = DummyCgroupIdentity(cgroup_ino=50002)  # Different inode (Path ABA)

    proto.commit_intent("case_aba", "slice_aba")
    proto.pin_cgroup_identity(pinned_identity)
    proto.verify_limits(memory_max_verified=True, swap_max_verified=True, pids_max_verified=True)
    handle = proto.request_launch(["python3", "-m", "worker"])

    with pytest.raises(CgroupIdentityMismatchError, match="tuple mismatch"):
        proto.verify_admission(
            handle.pid,
            observed_cgroup_procs=[handle.pid],
            observed_identity=recycled_identity,
            starttime=handle.starttime,
        )

    assert proto.state == SecureLaunchState.BLOCKED_IDENTITY_MISMATCH
    assert proto.is_blocked is True
    assert proto.is_start_authorized is False
    assert handle.is_alive is False

    with pytest.raises(SecureLaunchTransitionError):
        proto.authorize_start()


# --- Group 8: Fail-Closed Parent Crash Detection (PDEATHSIG / getppid) ---


def test_fail_closed_parent_crash_detected() -> None:
    """Supervisor parent death detected by launcher locks in BLOCKED_PARENT_CRASH."""
    backend = MockPreExecPipeLauncherBackend(simulate_parent_crash=True, mock_ppid=5000)
    proto = SecureLaunchProtocol(backend=backend)

    proto.commit_intent("case_parent_crash", "slice_parent_crash")
    proto.pin_cgroup_identity(DummyCgroupIdentity())
    proto.verify_limits(memory_max_verified=True, swap_max_verified=True, pids_max_verified=True)

    with pytest.raises(ParentCrashDetectedError, match="Launcher detected parent crash"):
        proto.request_launch(["python3", "-m", "worker"], expected_ppid=5000)

    assert proto.state == SecureLaunchState.BLOCKED_PARENT_CRASH
    assert proto.is_blocked is True
    assert proto.is_start_authorized is False

    with pytest.raises(SecureLaunchTransitionError):
        proto.authorize_start()


# --- Group 9: Out-of-Order Transitions & NORM-08 Zero Retries ---


def test_out_of_order_transition_rejections() -> None:
    """Attempting any protocol step out of sequence must raise SecureLaunchTransitionError."""
    proto = SecureLaunchProtocol()

    # Cannot authorize START from UNINITIALIZED
    with pytest.raises(SecureLaunchTransitionError, match="(locked in fail-closed state|must be ADMISSION_VERIFIED)"):
        proto.authorize_start()

    # Cannot request launch from UNINITIALIZED
    with pytest.raises(SecureLaunchTransitionError, match="requires LIMITS_VERIFIED"):
        proto.request_launch(["python3"])

    # Cannot verify limits from UNINITIALIZED
    with pytest.raises(SecureLaunchTransitionError, match="requires CGROUP_IDENTITY_PINNED"):
        proto.verify_limits(True, True, pids_max_verified=True)

    # Cannot pin identity from UNINITIALIZED
    with pytest.raises(SecureLaunchTransitionError, match="requires INTENT_COMMITTED"):
        proto.pin_cgroup_identity(DummyCgroupIdentity())

    # Cannot verify admission from UNINITIALIZED
    with pytest.raises(SecureLaunchTransitionError, match="requires LAUNCH_REQUESTED"):
        proto.verify_admission(1234, [1234], observed_identity=DummyCgroupIdentity(), starttime=100)


def test_norm08_zero_retries_after_blocked() -> None:
    """Once locked in a BLOCKED_* state, NO further transitions are allowed (NORM-08: max_retries=0)."""
    backend = MockPreExecPipeLauncherBackend(simulate_pipe_eof=True)
    proto = SecureLaunchProtocol(backend=backend)

    proto.commit_intent("case_norm08", "slice_norm08")
    proto.pin_cgroup_identity(DummyCgroupIdentity())
    proto.verify_limits(True, True, pids_max_verified=True)

    with pytest.raises(PreAdmissionEOFError):
        proto.request_launch(["python3"])

    assert proto.is_blocked is True
    assert proto.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_EOF

    # Attempting to re-commit intent or restart must fail closed
    with pytest.raises(SecureLaunchTransitionError, match="locked in fail-closed state"):
        proto.commit_intent("retry_case", "retry_slice")

    with pytest.raises(SecureLaunchTransitionError, match="locked in fail-closed state"):
        proto.request_launch(["python3"])

    with pytest.raises(SecureLaunchTransitionError, match="(locked in fail-closed state|must be ADMISSION_VERIFIED)"):
        proto.authorize_start()


# --- Group 10: Limits Verification Failures (NORM-03 / F-007) ---


def test_limits_verification_failure() -> None:
    """Failed limits check must lock in BLOCKED_PRE_ADMISSION_ERROR and refuse launch."""
    proto = SecureLaunchProtocol()
    proto.commit_intent("case_limits", "slice_limits")
    proto.pin_cgroup_identity(DummyCgroupIdentity())

    # Memory limit verification failed
    with pytest.raises(SecureLaunchError, match="Required memory limits not verified"):
        proto.verify_limits(memory_max_verified=False, swap_max_verified=True, pids_max_verified=True)

    assert proto.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert proto.is_blocked is True

    # Attempting launch after failed limits must be rejected
    with pytest.raises(SecureLaunchTransitionError):
        proto.request_launch(["python3"])


def test_f007_pids_max_verification_failure() -> None:
    """Failed pids.max verification under F-007 must lock in BLOCKED_PRE_ADMISSION_ERROR."""
    proto = SecureLaunchProtocol()
    proto.commit_intent("case_pids", "slice_pids")
    proto.pin_cgroup_identity(DummyCgroupIdentity())

    # pids.max verification explicitly failed
    with pytest.raises(SecureLaunchError, match="Required pids.max limit not verified"):
        proto.verify_limits(memory_max_verified=True, swap_max_verified=True, pids_max_verified=False)

    assert proto.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert proto.is_blocked is True


# --- Group 11: Audit Norms & Canonical Isolation ---


def test_canonical_audit_status_constants() -> None:
    """Verify all canonical governance constants for M3/WP7 A1 phase."""
    assert A1_F006_STATUS == "OPEN/BLOCKED"
    assert A1_F007_STATUS == "REWORK"
    assert AUDIT_PHASE_STATUS == "PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL"
    assert EMPIRICAL_TESTS_STATUS == "35_OS_TESTS_NOT_RUN"
    assert RECOVERY_STATUS == "BLOCKED_NORM_12"


def test_mock_clone3_candidate_backend() -> None:
    """Verify candidate clone3 backend properties and simulated atomic barrier release in synthetic mode."""
    mock_adapter = MockSyntheticLedgerAdapter()
    backend = MockClone3LauncherBackend(mock_pid=66001, mock_ppid=1001)
    proto = SecureLaunchProtocol(
        backend=backend,
        allow_synthetic_mode=True,
        ledger_adapter=mock_adapter,
    )

    receipt = mock_adapter.create_mock_receipt("case_clone3", "slice_clone3")
    proto.commit_intent("case_clone3", "slice_clone3", durable_ledger_proof=receipt)
    identity = DummyCgroupIdentity(cgroup_ino=77771)
    proto.pin_cgroup_identity(identity)
    proto.verify_limits(True, True, pids_max_verified=True)

    handle = proto.request_launch(["python3", "-m", "worker"])
    assert handle.pid == 66001
    assert handle.barrier_held is True
    assert proto.state == SecureLaunchState.LAUNCH_REQUESTED

    proto.verify_admission(
        handle.pid,
        [handle.pid],
        observed_identity=identity,
        starttime=handle.starttime,
    )
    assert proto.state == SecureLaunchState.ADMISSION_VERIFIED

    proto.authorize_start()
    assert proto.state == SecureLaunchState.START_AUTHORIZED
    assert proto.is_start_authorized is True
    assert handle.barrier_released is True
    assert handle.solver_executed is True


def test_legacy_backend_vulnerable_window_exposure() -> None:
    """Verify that LegacyPopenLaunchBackend immediately exposes solver execution pre-admission."""
    backend = LegacyPopenLaunchBackend()
    proto = SecureLaunchProtocol(backend=backend)

    proto.commit_intent("case_legacy", "slice_legacy")
    identity = DummyCgroupIdentity()
    proto.pin_cgroup_identity(identity)
    proto.verify_limits(True, True, pids_max_verified=True)

    handle = proto.request_launch(["python3"])
    # Vulnerability: Legacy Popen starts executing solver code BEFORE cgroup attachment
    assert handle.solver_executed is True
    assert backend.is_atomic is False
    assert backend.security_label == LaunchSecurityLabel.VULNERABLE_NON_ATOMIC_POPEN
    assert backend.f006_status == "OPEN/BLOCKED"
    assert backend.is_authorized_for_start is False

    # Even with legacy backend, if admission fails, protocol blocks START
    with pytest.raises(WrongCgroupError):
        proto.verify_admission(
            handle.pid,
            observed_cgroup_procs=[],
            observed_identity=identity,
            starttime=handle.starttime,
        )

    assert proto.state == SecureLaunchState.BLOCKED_WRONG_CGROUP
    assert proto.is_start_authorized is False


def test_guard_factory_secure_launch_protocol_creation() -> None:
    """Verify CgroupV2LifecycleGuard factory method for secure launch protocol."""
    guard = CgroupV2LifecycleGuard()
    proto = guard.create_secure_launch_protocol()
    assert isinstance(proto, SecureLaunchProtocol)
    assert proto.state == SecureLaunchState.UNINITIALIZED
    assert proto.backend.mode == LaunchMode.LEGACY_POPEN

    pipe_backend = MockPreExecPipeLauncherBackend()
    proto_custom = guard.create_secure_launch_protocol(backend=pipe_backend)
    assert proto_custom.backend.mode == LaunchMode.PRE_EXEC_PIPE_LAUNCHER


def test_all_blocked_states_prevent_start_authorized() -> None:
    """Exhaustively verify that every BLOCKED_* state guarantees is_start_authorized is False."""
    blocked_states = [
        SecureLaunchState.BLOCKED_UNADMITTED_CRASH,
        SecureLaunchState.BLOCKED_PRE_ADMISSION_EOF,
        SecureLaunchState.BLOCKED_STARTUP_TIMEOUT,
        SecureLaunchState.BLOCKED_WRONG_CGROUP,
        SecureLaunchState.BLOCKED_IDENTITY_MISMATCH,
        SecureLaunchState.BLOCKED_PARENT_CRASH,
        SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
    ]

    for b_state in blocked_states:
        proto = SecureLaunchProtocol()
        proto._state = b_state  # Direct injection of blocked state
        assert proto.is_blocked is True
        assert proto.is_start_authorized is False
        with pytest.raises(SecureLaunchTransitionError, match="locked in fail-closed state"):
            proto.authorize_start()
        assert proto.is_start_authorized is False


# --- Group 12: REWORK Negative Regression Tests for Review Finding 1 ---


def test_legacy_backend_refuses_authorize_start_fail_closed() -> None:
    """REWORK #1: Legacy/non-atomic backend MUST fail closed on authorize_start() even if admitted."""
    backend = LegacyPopenLaunchBackend()
    proto = SecureLaunchProtocol(backend=backend)

    identity = DummyCgroupIdentity()
    proto.commit_intent("case_legacy_refuse", "slice_legacy_refuse")
    proto.pin_cgroup_identity(identity)
    proto.verify_limits(True, True, pids_max_verified=True)

    handle = proto.request_launch(["python3"])
    proto.verify_admission(
        handle.pid,
        [handle.pid],
        observed_identity=identity,
        starttime=handle.starttime,
    )
    assert proto.state == SecureLaunchState.ADMISSION_VERIFIED

    # Authorizing START with legacy backend MUST fail closed
    with pytest.raises(SecureLaunchError, match="legacy/non-atomic"):
        proto.authorize_start()

    assert proto.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert proto.is_blocked is True
    assert proto.is_start_authorized is False


def test_default_backend_is_legacy_and_refuses_start() -> None:
    """REWORK #1: SecureLaunchProtocol default backend (LegacyPopen) cannot authorize START."""
    proto = SecureLaunchProtocol()  # default backend is LegacyPopenLaunchBackend
    assert isinstance(proto.backend, LegacyPopenLaunchBackend)
    assert proto.backend.is_authorized_for_start is False

    identity = DummyCgroupIdentity()
    proto.commit_intent("case_def", "slice_def")
    proto.pin_cgroup_identity(identity)
    proto.verify_limits(True, True, pids_max_verified=True)
    handle = proto.request_launch(["python3"])
    proto.verify_admission(
        handle.pid,
        [handle.pid],
        observed_identity=identity,
        starttime=handle.starttime,
    )

    with pytest.raises(SecureLaunchError, match="legacy/non-atomic"):
        proto.authorize_start()

    assert proto.is_start_authorized is False
    assert proto.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR


def test_clone3_candidate_not_presented_as_real_os_proof() -> None:
    """REWORK #1: Mock clone3 is_atomic=True represents candidate model semantics only, NOT real OS proof."""
    clone3 = MockClone3LauncherBackend()
    assert clone3.has_os_proof is False
    assert clone3.is_synthetic_model is True
    assert clone3.f006_status == "OPEN/BLOCKED"
    assert "DOES NOT constitute\n    real OS kernel proof" in clone3.__doc__ or "DOES NOT constitute" in clone3.__doc__


# --- Group 13: REWORK Negative Regression Tests for Review Finding 2 ---


def test_verify_admission_pid_mismatch_fails_closed() -> None:
    """REWORK #2: verify_admission() rejects pid != handle.pid with WrongCgroupError and BLOCKED_WRONG_CGROUP."""
    backend = MockPreExecPipeLauncherBackend(mock_pid=42001)
    proto = SecureLaunchProtocol(backend=backend)

    identity = DummyCgroupIdentity()
    proto.commit_intent("case_pid_mismatch", "slice_pid_mismatch")
    proto.pin_cgroup_identity(identity)
    proto.verify_limits(True, True, pids_max_verified=True)
    handle = proto.request_launch(["python3"])

    # Wrong PID passed to verify_admission
    with pytest.raises(WrongCgroupError, match="PID mismatch"):
        proto.verify_admission(
            pid=99999,
            observed_cgroup_procs=[handle.pid, 99999],
            observed_identity=identity,
            starttime=handle.starttime,
        )

    assert proto.state == SecureLaunchState.BLOCKED_WRONG_CGROUP
    assert proto.is_blocked is True
    assert proto.is_start_authorized is False


def test_verify_admission_missing_or_invalid_starttime_fails_closed() -> None:
    """REWORK #2: verify_admission() requires valid positive starttime; None or <= 0 fails closed."""
    backend = MockPreExecPipeLauncherBackend(mock_pid=42001)

    for invalid_st in (None, 0, -10, False):
        proto = SecureLaunchProtocol(backend=backend)
        identity = DummyCgroupIdentity()
        proto.commit_intent("case_st", "slice_st")
        proto.pin_cgroup_identity(identity)
        proto.verify_limits(True, True, pids_max_verified=True)
        handle = proto.request_launch(["python3"])

        with pytest.raises(CgroupIdentityMismatchError, match="valid, positive starttime"):
            proto.verify_admission(
                pid=handle.pid,
                observed_cgroup_procs=[handle.pid],
                observed_identity=identity,
                starttime=invalid_st,  # type: ignore[arg-type]
            )

        assert proto.state == SecureLaunchState.BLOCKED_IDENTITY_MISMATCH
        assert proto.is_blocked is True
        assert proto.is_start_authorized is False


def test_verify_admission_wrong_starttime_pid_reuse_fails_closed() -> None:
    """REWORK #2: verify_admission() catches starttime mismatch (PID reuse detection) and locks BLOCKED_IDENTITY_MISMATCH."""
    backend = MockPreExecPipeLauncherBackend(mock_pid=42001)
    proto = SecureLaunchProtocol(backend=backend)

    identity = DummyCgroupIdentity()
    proto.commit_intent("case_reuse", "slice_reuse")
    proto.pin_cgroup_identity(identity)
    proto.verify_limits(True, True, pids_max_verified=True)
    handle = proto.request_launch(["python3"])
    assert handle.starttime == 987654

    # Simulated recycled PID with different creation starttime
    with pytest.raises(CgroupIdentityMismatchError, match="starttime mismatch.*PID reuse detected"):
        proto.verify_admission(
            pid=handle.pid,
            observed_cgroup_procs=[handle.pid],
            observed_identity=identity,
            starttime=987655,
        )

    assert proto.state == SecureLaunchState.BLOCKED_IDENTITY_MISMATCH
    assert proto.is_blocked is True
    assert proto.is_start_authorized is False


# --- Group 14: REWORK Negative Regression Tests for Review Finding 3 ---


def test_verify_admission_observed_identity_none_fails_closed() -> None:
    """REWORK #3: observed_identity=None is strictly rejected; locks in BLOCKED_IDENTITY_MISMATCH."""
    backend = MockPreExecPipeLauncherBackend()
    proto = SecureLaunchProtocol(backend=backend)

    identity = DummyCgroupIdentity()
    proto.commit_intent("case_id_none", "slice_id_none")
    proto.pin_cgroup_identity(identity)
    proto.verify_limits(True, True, pids_max_verified=True)
    handle = proto.request_launch(["python3"])

    with pytest.raises(CgroupIdentityMismatchError, match="(observed_identity cannot be None|requires observed cgroup identity)"):
        proto.verify_admission(
            handle.pid,
            observed_cgroup_procs=[handle.pid],
            observed_identity=None,
            starttime=handle.starttime,
        )

    assert proto.state == SecureLaunchState.BLOCKED_IDENTITY_MISMATCH
    assert proto.is_blocked is True
    assert proto.is_start_authorized is False


def test_verify_admission_full_identity_tuple_mismatches_fail_closed() -> None:
    """REWORK #3: Complete (boot_id, mount_id, cgroup_ino, nonce) tuple must match; each field tested."""
    backend = MockPreExecPipeLauncherBackend()

    # Test boot_id mismatch
    proto1 = SecureLaunchProtocol(backend=backend)
    proto1.commit_intent("c1", "s1")
    proto1.pin_cgroup_identity(DummyCgroupIdentity(cgroup_boot_id="boot-01"))
    proto1.verify_limits(True, True, pids_max_verified=True)
    h1 = proto1.request_launch(["python3"])
    with pytest.raises(CgroupIdentityMismatchError, match="tuple mismatch"):
        proto1.verify_admission(
            h1.pid,
            [h1.pid],
            observed_identity=DummyCgroupIdentity(cgroup_boot_id="boot-02"),
            starttime=h1.starttime,
        )
    assert proto1.state == SecureLaunchState.BLOCKED_IDENTITY_MISMATCH

    # Test mount_id mismatch
    proto2 = SecureLaunchProtocol(backend=backend)
    proto2.commit_intent("c2", "s2")
    proto2.pin_cgroup_identity(DummyCgroupIdentity(cgroup_mount_id=42))
    proto2.verify_limits(True, True, pids_max_verified=True)
    h2 = proto2.request_launch(["python3"])
    with pytest.raises(CgroupIdentityMismatchError, match="tuple mismatch"):
        proto2.verify_admission(
            h2.pid,
            [h2.pid],
            observed_identity=DummyCgroupIdentity(cgroup_mount_id=99),
            starttime=h2.starttime,
        )
    assert proto2.state == SecureLaunchState.BLOCKED_IDENTITY_MISMATCH

    # Test nonce mismatch
    proto3 = SecureLaunchProtocol(backend=backend)
    proto3.commit_intent("c3", "s3")
    proto3.pin_cgroup_identity(DummyCgroupIdentity(cgroup_nonce="nonce-A"))
    proto3.verify_limits(True, True, pids_max_verified=True)
    h3 = proto3.request_launch(["python3"])
    with pytest.raises(CgroupIdentityMismatchError, match="tuple mismatch"):
        proto3.verify_admission(
            h3.pid,
            [h3.pid],
            observed_identity=DummyCgroupIdentity(cgroup_nonce="nonce-B"),
            starttime=h3.starttime,
        )
    assert proto3.state == SecureLaunchState.BLOCKED_IDENTITY_MISMATCH


def test_pin_cgroup_identity_incomplete_tuple_fails_closed() -> None:
    """REWORK #3: Pre-spawn pinning rejects incomplete identity tuple."""
    proto = SecureLaunchProtocol()
    proto.commit_intent("c_inc", "s_inc")

    @dataclass
    class IncompleteIdentity:
        cgroup_ino: int = 100
        # Missing mount_id, boot_id, nonce

    with pytest.raises(CgroupIdentityMismatchError, match="Missing or invalid"):
        proto.pin_cgroup_identity(IncompleteIdentity())

    assert proto.state == SecureLaunchState.BLOCKED_IDENTITY_MISMATCH
    assert proto.is_blocked is True


# --- Group 15: REWORK Negative Regression Tests for Review Finding 4 ---


def test_authorize_start_barrier_release_returns_false_fails_closed() -> None:
    """REWORK #4: If backend.release_barrier() returns False, protocol locks in BLOCKED_PRE_ADMISSION_ERROR and denies START."""
    mock_adapter = MockSyntheticLedgerAdapter()
    backend = MockPreExecPipeLauncherBackend(simulate_barrier_failure=True)
    proto = SecureLaunchProtocol(
        backend=backend,
        allow_synthetic_mode=True,
        ledger_adapter=mock_adapter,
    )

    identity = DummyCgroupIdentity()
    receipt = mock_adapter.create_mock_receipt("case_bfail", "slice_bfail")
    proto.commit_intent("case_bfail", "slice_bfail", durable_ledger_proof=receipt)
    proto.pin_cgroup_identity(identity)
    proto.verify_limits(True, True, pids_max_verified=True)
    handle = proto.request_launch(["python3"])
    proto.verify_admission(
        handle.pid,
        [handle.pid],
        observed_identity=identity,
        starttime=handle.starttime,
    )
    assert proto.state == SecureLaunchState.ADMISSION_VERIFIED

    with pytest.raises(SecureLaunchError, match="(barrier could not be released|Pre-exec barrier release returned False)"):
        proto.authorize_start()

    assert proto.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert proto.is_blocked is True
    assert proto.is_start_authorized is False
    assert handle.is_alive is False  # Aborted/killed


def test_authorize_start_barrier_release_raises_exception_fails_closed() -> None:
    """REWORK #4: If backend.release_barrier() raises an exception, protocol locks in BLOCKED_PRE_ADMISSION_ERROR and denies START."""
    mock_adapter = MockSyntheticLedgerAdapter()
    backend = MockPreExecPipeLauncherBackend(simulate_barrier_exception=True)
    proto = SecureLaunchProtocol(
        backend=backend,
        allow_synthetic_mode=True,
        ledger_adapter=mock_adapter,
    )

    identity = DummyCgroupIdentity()
    receipt = mock_adapter.create_mock_receipt("case_bexc", "slice_bexc")
    proto.commit_intent("case_bexc", "slice_bexc", durable_ledger_proof=receipt)
    proto.pin_cgroup_identity(identity)
    proto.verify_limits(True, True, pids_max_verified=True)
    handle = proto.request_launch(["python3"])
    proto.verify_admission(
        handle.pid,
        [handle.pid],
        observed_identity=identity,
        starttime=handle.starttime,
    )
    assert proto.state == SecureLaunchState.ADMISSION_VERIFIED

    with pytest.raises(SecureLaunchError, match="barrier release failed"):
        proto.authorize_start()

    assert proto.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert proto.is_blocked is True
    assert proto.is_start_authorized is False
    assert handle.is_alive is False


def test_verify_limits_pids_max_none_in_protected_flow_fails_closed() -> None:
    """REWORK #4: verify_limits(pids_max_verified=None) in protected flow MUST fail closed."""
    proto = SecureLaunchProtocol()
    proto.commit_intent("case_pids_none", "slice_pids_none")
    proto.pin_cgroup_identity(DummyCgroupIdentity())

    with pytest.raises(SecureLaunchError, match="Required pids.max limit not verified"):
        proto.verify_limits(memory_max_verified=True, swap_max_verified=True, pids_max_verified=None)

    assert proto.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert proto.is_blocked is True


def test_verify_limits_unprotected_flow_explicit_flag() -> None:
    """REWORK #4: verify_limits allows None only when require_pids_limit=False is explicitly specified."""
    proto = SecureLaunchProtocol()
    proto.commit_intent("case_pids_unprot", "slice_pids_unprot")
    proto.pin_cgroup_identity(DummyCgroupIdentity())

    # When require_pids_limit=False, pids_max_verified=None is permitted
    proto.verify_limits(
        memory_max_verified=True,
        swap_max_verified=True,
        pids_max_verified=None,
        require_pids_limit=False,
    )
    assert proto.state == SecureLaunchState.LIMITS_VERIFIED


# --- Group 16: REWORK Negative Regression Tests for Review Finding 5 & NORM-01 Proof Boundary ---


def test_commit_intent_empty_inputs_fail_closed() -> None:
    """REWORK #5: Empty case_id or slice_name fails closed."""
    proto = SecureLaunchProtocol()
    with pytest.raises(SecureLaunchError, match="case_id must be a non-empty string"):
        proto.commit_intent("", "slice_valid")
    assert proto.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR

    proto2 = SecureLaunchProtocol()
    with pytest.raises(SecureLaunchError, match="slice_name must be a non-empty string"):
        proto2.commit_intent("case_valid", "   ")
    assert proto2.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR


def test_commit_intent_fake_durable_ledger_proofs_fail_closed() -> None:
    """REWORK #5: Forged / fake durable ledger proofs are rejected fail-closed; prevents fake commit START."""
    proto1 = SecureLaunchProtocol()
    # Uncommitted proof (spawn_intent_committed = 0)
    fake_proof1 = {
        "case_id": "case_fake1",
        "spawn_intent_committed": 0,
        "t_spawn_intent_utc": "2026-11-09T12:00:00Z",
    }
    with pytest.raises(SecureLaunchError, match="spawn_intent_committed is not 1"):
        proto1.commit_intent("case_fake1", "slice_fake1", durable_ledger_proof=fake_proof1)
    assert proto1.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR

    # Mismatched case_id in proof
    proto2 = SecureLaunchProtocol()
    fake_proof2 = {
        "case_id": "other_case_id",
        "spawn_intent_committed": 1,
        "t_spawn_intent_utc": "2026-11-09T12:00:00Z",
    }
    with pytest.raises(SecureLaunchError, match="case_id mismatch"):
        proto2.commit_intent("case_fake2", "slice_fake2", durable_ledger_proof=fake_proof2)
    assert proto2.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR

    # Missing timestamp in proof
    proto3 = SecureLaunchProtocol()
    fake_proof3 = {
        "case_id": "case_fake3",
        "spawn_intent_committed": 1,
        "t_spawn_intent_utc": "",
    }
    with pytest.raises(SecureLaunchError, match="missing t_spawn_intent_utc"):
        proto3.commit_intent("case_fake3", "slice_fake3", durable_ledger_proof=fake_proof3)
    assert proto3.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR


def test_commit_intent_require_durable_ledger_missing_proof_fails_closed() -> None:
    """REWORK #5: When require_durable_ledger=True, failure to provide proof locks in BLOCKED_PRE_ADMISSION_ERROR."""
    proto = SecureLaunchProtocol()
    with pytest.raises(SecureLaunchError, match="Durable ledger commit proof is required"):
        proto.commit_intent("case_req", "slice_req", require_durable_ledger=True)

    assert proto.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert proto.is_blocked is True


def test_caller_mapping_is_labeled_untrusted_synthetic_input_and_never_verified() -> None:
    """Review 2: Caller-supplied mapping is strictly UNTRUSTED_SYNTHETIC_INPUT and does NOT verify durability."""
    proto = SecureLaunchProtocol()
    mapping_proof = {
        "case_id": "case_map",
        "spawn_intent_committed": 1,
        "t_spawn_intent_utc": "2026-11-09T12:00:00.000000+00:00",
    }
    proto.commit_intent("case_map", "slice_map", durable_ledger_proof=mapping_proof)
    assert proto.state == SecureLaunchState.INTENT_COMMITTED
    # MUST NOT claim genuine verification
    assert proto.is_durable_ledger_verified is False
    assert proto.durable_ledger_classification == DurableLedgerClassification.UNTRUSTED_SYNTHETIC_INPUT
    assert proto.durable_ledger_proof == mapping_proof


def test_untrusted_synthetic_mapping_cannot_authorize_start_fail_closed() -> None:
    """Review 2: Untrusted caller mapping cannot authorize START; fails closed with BLOCKED_PRE_ADMISSION_ERROR."""
    backend = MockPreExecPipeLauncherBackend()
    # Even in synthetic mode, untrusted mapping CANNOT authorize START
    proto = SecureLaunchProtocol(backend=backend, allow_synthetic_mode=True)
    mapping_proof = {
        "case_id": "case_map_start",
        "spawn_intent_committed": 1,
        "t_spawn_intent_utc": "2026-11-09T12:00:00.000000+00:00",
    }
    proto.commit_intent("case_map_start", "slice_map_start", durable_ledger_proof=mapping_proof)
    identity = DummyCgroupIdentity()
    proto.pin_cgroup_identity(identity)
    proto.verify_limits(True, True, pids_max_verified=True)
    handle = proto.request_launch(["python3"])
    proto.verify_admission(
        handle.pid,
        [handle.pid],
        observed_identity=identity,
        starttime=handle.starttime,
    )
    assert proto.state == SecureLaunchState.ADMISSION_VERIFIED

    with pytest.raises(SecureLaunchError, match="(untrusted synthetic mapping|UNTRUSTED_SYNTHETIC_INPUT)"):
        proto.authorize_start()

    assert proto.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert proto.is_blocked is True
    assert proto.is_start_authorized is False


def test_forged_truthy_mapping_cannot_authorize_start_fail_closed() -> None:
    """Review 2: Forged truthy values (e.g. spawn_intent_committed=True) in mapping cannot authorize START."""
    backend = MockPreExecPipeLauncherBackend()
    proto = SecureLaunchProtocol(backend=backend, allow_synthetic_mode=True)
    forged_proof = {
        "case_id": "case_forged",
        "spawn_intent_committed": True,
        "t_spawn_intent_utc": "2026-11-09T12:00:00Z",
    }
    proto.commit_intent("case_forged", "slice_forged", durable_ledger_proof=forged_proof)
    assert proto.durable_ledger_classification == DurableLedgerClassification.UNTRUSTED_SYNTHETIC_INPUT
    assert proto.is_durable_ledger_verified is False

    identity = DummyCgroupIdentity()
    proto.pin_cgroup_identity(identity)
    proto.verify_limits(True, True, pids_max_verified=True)
    handle = proto.request_launch(["python3"])
    proto.verify_admission(
        handle.pid,
        [handle.pid],
        observed_identity=identity,
        starttime=handle.starttime,
    )

    with pytest.raises(SecureLaunchError, match="(untrusted synthetic mapping|UNTRUSTED_SYNTHETIC_INPUT)"):
        proto.authorize_start()

    assert proto.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert proto.is_start_authorized is False


def test_require_durable_ledger_false_cannot_bypass_protection_for_start() -> None:
    """Review 2: require_durable_ledger=False cannot bypass durable ledger requirement for START in protected flow."""
    backend = MockPreExecPipeLauncherBackend()
    # Protected production flow (allow_synthetic_mode=False, default)
    proto = SecureLaunchProtocol(backend=backend)
    proto.commit_intent("case_bypass", "slice_bypass", require_durable_ledger=False)
    assert proto.state == SecureLaunchState.INTENT_COMMITTED
    assert proto.is_durable_ledger_verified is False
    assert proto.durable_ledger_classification == DurableLedgerClassification.NONE

    identity = DummyCgroupIdentity()
    proto.pin_cgroup_identity(identity)
    proto.verify_limits(True, True, pids_max_verified=True)
    handle = proto.request_launch(["python3"])
    proto.verify_admission(
        handle.pid,
        [handle.pid],
        observed_identity=identity,
        starttime=handle.starttime,
    )
    assert proto.state == SecureLaunchState.ADMISSION_VERIFIED

    # Authorizing START in protected flow without verified durable ledger MUST fail closed
    with pytest.raises(SecureLaunchError, match="protected flow strictly requires verified durable ledger proof"):
        proto.authorize_start()

    assert proto.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert proto.is_blocked is True
    assert proto.is_start_authorized is False


def test_default_parameters_cannot_reach_start_in_protected_flow() -> None:
    """Review 2: SecureLaunchProtocol with default parameters cannot reach START_AUTHORIZED."""
    proto = SecureLaunchProtocol(backend=MockPreExecPipeLauncherBackend())
    # Calling commit_intent without proof and with require_durable_ledger=False
    proto.commit_intent("case_defaults", "slice_defaults", require_durable_ledger=False)
    identity = DummyCgroupIdentity()
    proto.pin_cgroup_identity(identity)
    proto.verify_limits(True, True, pids_max_verified=True)
    handle = proto.request_launch(["python3"])
    proto.verify_admission(
        handle.pid,
        [handle.pid],
        observed_identity=identity,
        starttime=handle.starttime,
    )

    with pytest.raises(SecureLaunchError, match="protected flow strictly requires verified durable ledger proof"):
        proto.authorize_start()

    assert proto.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert proto.is_start_authorized is False


def test_synthetic_mock_receipt_rejected_in_protected_flow() -> None:
    """Review 2: In protected flow (allow_synthetic_mode=False), synthetic mock receipt is rejected fail-closed."""
    mock_adapter = MockSyntheticLedgerAdapter()
    proto = SecureLaunchProtocol(
        backend=MockPreExecPipeLauncherBackend(),
        allow_synthetic_mode=False,
        ledger_adapter=mock_adapter,
    )
    receipt = mock_adapter.create_mock_receipt("case_prot", "slice_prot")

    with pytest.raises(SecureLaunchError, match="Synthetic mock ledger receipt rejected in protected production flow"):
        proto.commit_intent("case_prot", "slice_prot", durable_ledger_proof=receipt)

    assert proto.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert proto.is_blocked is True


def test_mock_success_strictly_confined_to_explicit_synthetic_mode() -> None:
    """Review 2: Mock success is strictly confined to explicitly marked synthetic mode with trusted mock adapter."""
    mock_adapter = MockSyntheticLedgerAdapter()
    backend = MockPreExecPipeLauncherBackend()
    proto = SecureLaunchProtocol(
        backend=backend,
        allow_synthetic_mode=True,
        ledger_adapter=mock_adapter,
    )

    receipt = mock_adapter.create_mock_receipt("case_syn_ok", "slice_syn_ok")
    proto.commit_intent("case_syn_ok", "slice_syn_ok", durable_ledger_proof=receipt)
    assert proto.state == SecureLaunchState.INTENT_COMMITTED
    assert proto.is_durable_ledger_verified is True
    assert proto.durable_ledger_classification == DurableLedgerClassification.SYNTHETIC_MOCK_VERIFIED

    identity = DummyCgroupIdentity()
    proto.pin_cgroup_identity(identity)
    proto.verify_limits(True, True, pids_max_verified=True)
    handle = proto.request_launch(["python3"])
    proto.verify_admission(
        handle.pid,
        [handle.pid],
        observed_identity=identity,
        starttime=handle.starttime,
    )
    proto.authorize_start()
    assert proto.state == SecureLaunchState.START_AUTHORIZED
    assert proto.is_start_authorized is True


def test_mock_adapter_rejection_fails_closed() -> None:
    """Review 2: If trusted mock adapter rejects verification, protocol locks in BLOCKED_PRE_ADMISSION_ERROR."""
    mock_adapter = MockSyntheticLedgerAdapter(should_verify=False, reject_reason="Simulated ledger lock timeout")
    proto = SecureLaunchProtocol(
        backend=MockPreExecPipeLauncherBackend(),
        allow_synthetic_mode=True,
        ledger_adapter=mock_adapter,
    )
    receipt = mock_adapter.create_mock_receipt("case_rej", "slice_rej")

    with pytest.raises(SecureLaunchError, match="Simulated ledger lock timeout"):
        proto.commit_intent("case_rej", "slice_rej", durable_ledger_proof=receipt)

    assert proto.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert proto.is_blocked is True


def test_mock_adapter_case_or_slice_mismatch_fails_closed() -> None:
    """Review 2: If receipt case_id or slice_name does not match intent, protocol locks in BLOCKED_PRE_ADMISSION_ERROR."""
    mock_adapter = MockSyntheticLedgerAdapter()
    proto = SecureLaunchProtocol(
        backend=MockPreExecPipeLauncherBackend(),
        allow_synthetic_mode=True,
        ledger_adapter=mock_adapter,
    )
    receipt_mismatch = mock_adapter.create_mock_receipt("case_mismatch", "other_slice")

    with pytest.raises(SecureLaunchError, match="Receipt slice_name mismatch"):
        proto.commit_intent("case_mismatch", "expected_slice", durable_ledger_proof=receipt_mismatch)

    assert proto.state == SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR
    assert proto.is_blocked is True
