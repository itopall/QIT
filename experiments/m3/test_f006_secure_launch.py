"""Synthetic unit tests for M3/WP7 A1-F-006 secure process launch protocol.

Verifies:
1. Architectural evaluation & security classifications for launch mechanisms:
   - Legacy Popen -> cgroup.procs is strictly labeled VULNERABLE_NON_ATOMIC_POPEN and F-006 OPEN/BLOCKED.
   - Minimal external launcher (qit-launcher) + pre-exec pipe provides controlled barrier.
   - clone3(CLONE_INTO_CGROUP) represents candidate architecture for future kernel integration.
2. Monotonic forward state transitions:
   UNINITIALIZED -> INTENT_COMMITTED -> CGROUP_IDENTITY_PINNED -> LIMITS_VERIFIED
   -> LAUNCH_REQUESTED -> ADMISSION_VERIFIED -> START_AUTHORIZED.
3. Fail-closed blocked transitions under anomalies:
   - Pre-admission child crash -> BLOCKED_UNADMITTED_CRASH (NORM-04, NORM-05).
   - Sync pipe EOF -> BLOCKED_PRE_ADMISSION_EOF.
   - Startup barrier timeout -> BLOCKED_STARTUP_TIMEOUT.
   - Cgroup membership readback failure -> BLOCKED_WRONG_CGROUP.
   - Cgroup inode / mount_id mismatch -> BLOCKED_IDENTITY_MISMATCH (NORM-03, ABA prevention).
   - Supervisor parent crash (PDEATHSIG / getppid mismatch) -> BLOCKED_PARENT_CRASH.
4. Strict guarantee: START is NEVER authorized under any blocked or failure state.
5. NORM-08 zero-retries invariant: once blocked, no transition back to valid states is possible.
6. Preservation of canonical norms: NORM-01, NORM-02, NORM-03, NORM-04, NORM-05, NORM-07, NORM-08, NORM-12.
7. Audit phase status: A1 PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL, A2-A5 NOT_AUTHORIZED,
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
    FindingStatus,
    LaunchMode,
    LaunchProcessHandle,
    LaunchSecurityLabel,
    LegacyPopenLaunchBackend,
    MockClone3LauncherBackend,
    MockPreExecPipeLauncherBackend,
    ParentCrashDetectedError,
    PreAdmissionCrashError,
    PreAdmissionEOFError,
    PreAdmissionTimeoutError,
    SecureLaunchError,
    SecureLaunchProtocol,
    SecureLaunchState,
    SecureLaunchTransitionError,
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

    # 2. Minimal external launcher + pre-exec pipe (Primary Workable)
    pipe_launcher = MockPreExecPipeLauncherBackend()
    assert pipe_launcher.mode == LaunchMode.PRE_EXEC_PIPE_LAUNCHER
    assert pipe_launcher.is_atomic is False  # Runs host launcher, but holds solver barrier
    assert pipe_launcher.security_label == LaunchSecurityLabel.CONTROLLED_PRE_EXEC_BARRIER
    assert pipe_launcher.f006_status == FindingStatus.OPEN_BLOCKED.value

    # 3. clone3(CLONE_INTO_CGROUP) (Candidate Architecture)
    clone3_backend = MockClone3LauncherBackend()
    assert clone3_backend.mode == LaunchMode.CLONE3_CGROUP
    assert clone3_backend.is_atomic is True  # True kernel atomic placement
    assert clone3_backend.security_label == LaunchSecurityLabel.KERNEL_ATOMIC_CANDIDATE
    assert clone3_backend.f006_status == FindingStatus.OPEN_BLOCKED.value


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
    """Verify complete successful progression of the secure launch protocol."""
    backend = MockPreExecPipeLauncherBackend(mock_pid=42001, mock_ppid=1001)
    proto = SecureLaunchProtocol(backend=backend)

    # Initial state
    assert proto.state == SecureLaunchState.UNINITIALIZED
    assert proto.is_start_authorized is False
    assert proto.is_blocked is False

    # 1. Commit Intent (NORM-01)
    proto.commit_intent(case_id="case_001", slice_name="qit_slice_001")
    assert proto.state == SecureLaunchState.INTENT_COMMITTED
    assert proto.is_start_authorized is False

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
        starttime=100200,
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
    proto.verify_limits(memory_max_verified=True, swap_max_verified=True)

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

    proto.commit_intent("case_crash2", "slice_crash2")
    proto.pin_cgroup_identity(DummyCgroupIdentity())
    proto.verify_limits(memory_max_verified=True, swap_max_verified=True)
    handle = proto.request_launch(["python3", "-m", "worker"])

    # Simulate process death prior to admission verification
    handle.is_alive = False
    handle.returncode = -9

    with pytest.raises(PreAdmissionCrashError, match="died prematurely before admission"):
        proto.verify_admission(handle.pid, observed_cgroup_procs=[handle.pid])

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
    proto.verify_limits(memory_max_verified=True, swap_max_verified=True)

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
    proto.verify_limits(memory_max_verified=True, swap_max_verified=True)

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

    proto.commit_intent("case_wrong_cg", "slice_wrong_cg")
    proto.pin_cgroup_identity(DummyCgroupIdentity())
    proto.verify_limits(memory_max_verified=True, swap_max_verified=True)
    handle = proto.request_launch(["python3", "-m", "worker"])

    # cgroup.procs contains other PIDs, but not 77777
    with pytest.raises(WrongCgroupError, match="admission readback verification failed"):
        proto.verify_admission(handle.pid, observed_cgroup_procs=[100, 200, 300])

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
    proto.verify_limits(memory_max_verified=True, swap_max_verified=True)
    handle = proto.request_launch(["python3", "-m", "worker"])

    with pytest.raises(CgroupIdentityMismatchError, match="inode mismatch"):
        proto.verify_admission(
            handle.pid,
            observed_cgroup_procs=[handle.pid],
            observed_identity=recycled_identity,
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
    proto.verify_limits(memory_max_verified=True, swap_max_verified=True)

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
        proto.verify_limits(True, True)

    # Cannot pin identity from UNINITIALIZED
    with pytest.raises(SecureLaunchTransitionError, match="requires INTENT_COMMITTED"):
        proto.pin_cgroup_identity(DummyCgroupIdentity())

    # Cannot verify admission from UNINITIALIZED
    with pytest.raises(SecureLaunchTransitionError, match="requires LAUNCH_REQUESTED"):
        proto.verify_admission(1234, [1234])


def test_norm08_zero_retries_after_blocked() -> None:
    """Once locked in a BLOCKED_* state, NO further transitions are allowed (NORM-08: max_retries=0)."""
    backend = MockPreExecPipeLauncherBackend(simulate_pipe_eof=True)
    proto = SecureLaunchProtocol(backend=backend)

    proto.commit_intent("case_norm08", "slice_norm08")
    proto.pin_cgroup_identity(DummyCgroupIdentity())
    proto.verify_limits(True, True)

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
        proto.verify_limits(memory_max_verified=False, swap_max_verified=True)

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
    """Verify candidate clone3 backend properties and simulated atomic barrier release."""
    backend = MockClone3LauncherBackend(mock_pid=66001, mock_ppid=1001)
    proto = SecureLaunchProtocol(backend=backend)

    proto.commit_intent("case_clone3", "slice_clone3")
    identity = DummyCgroupIdentity(cgroup_ino=77771)
    proto.pin_cgroup_identity(identity)
    proto.verify_limits(True, True, True)

    handle = proto.request_launch(["python3", "-m", "worker"])
    assert handle.pid == 66001
    assert handle.barrier_held is True
    assert proto.state == SecureLaunchState.LAUNCH_REQUESTED

    proto.verify_admission(handle.pid, [handle.pid], observed_identity=identity)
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
    proto.pin_cgroup_identity(DummyCgroupIdentity())
    proto.verify_limits(True, True)

    handle = proto.request_launch(["python3"])
    # Vulnerability: Legacy Popen starts executing solver code BEFORE cgroup attachment
    assert handle.solver_executed is True
    assert backend.is_atomic is False
    assert backend.security_label == LaunchSecurityLabel.VULNERABLE_NON_ATOMIC_POPEN
    assert backend.f006_status == "OPEN/BLOCKED"

    # Even with legacy backend, if admission fails, protocol blocks START
    with pytest.raises(WrongCgroupError):
        proto.verify_admission(handle.pid, observed_cgroup_procs=[])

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
