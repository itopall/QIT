"""Secure Process Launch Protocol and Abstraction for QIT M3/WP7 (A1-F-006).

This module defines the architectural evaluation, state machine, and abstraction
layer for secure, fail-closed process admission into Linux Cgroup v2 slices.

Architectural Evaluation Summary:
---------------------------------
1. clone3(CLONE_INTO_CGROUP) (Candidate Architecture / A2-A4 Target):
   - Mechanism: Invokes SYS_clone3 with struct clone_args specifying CLONE_INTO_CGROUP
     and leaf cgroup dirfd (cgroup_fd).
   - Kernel Requirement: Linux >= 5.7, cgroup v2 unified hierarchy.
   - Atomicity: Child process is born directly inside the target cgroup at the kernel level;
     zero machine instructions execute in the host cgroup.
   - Limitations: Standard Python library (os/subprocess) lacks clone3 bindings. Requires
     ctypes/C-extension. Does not by itself solve inherited file descriptor leaks (A1-F-008),
     ambient capabilities, or supervisor parent death races (still requires close_range,
     PDEATHSIG, and getppid verification).
   - Status: BİRİNCİL ADAY (PREPARED / CANDIDATE) - Real syscall deferred to authorized A2/A4.

2. Minimal External Launcher (qit-launcher) + Pre-Exec Pipe (Primary Workable):
   - Mechanism: Supervisor creates a synchronization pipe2(O_CLOEXEC) (read_fd, write_fd)
     and forks a minimal statically compiled C launcher binary (qit-launcher).
   - Portability: Works on standard POSIX / Linux >= 3.0 kernels without bleeding-edge syscalls.
   - Pre-exec Isolation & Threat Model:
     a. Launcher binary runs in host, but executes ZERO Python or solver workload code.
     b. Adım A (FD Isolation): Invokes close_range(3, ~0, 0) keeping only sync read_fd (A1-F-008).
     c. Adım B (Parent Death Race): Invokes prctl(PR_SET_PDEATHSIG, SIGKILL) and immediately
        verifies getppid() == expected_supervisor_pid. If supervisor died, launcher exits (_exit(1)).
     d. Adım C (Privilege Dropping): Invokes prctl(PR_SET_NO_NEW_PRIVS, 1) and drops UID/GID.
     e. Adım D (Barrier Wait): Blocks on read(read_fd, &token, 1).
     f. Adım E (Supervisor Admission): Supervisor moves launcher PID into cgroup.procs, verifies
        membership via readback, pins starttime, records T_admitted in ledger, then writes "G" to pipe.
     g. Adım F (Execution): Launcher receives "G", closes read_fd, and invokes execve("/usr/bin/python3", ...).
   - Fail-Closed Guarantees:
     If supervisor crashes prior to admission -> pipe closes (EOF) or PDEATHSIG fires ->
     launcher immediately exits with _exit(1). Solver code is NEVER executed.
   - Status: GÜVENLİ VE UYGULANABİLİR YEDEK (PRIMARY WORKABLE).

3. Python preexec_fn + Pipe:
   - Status: KESİNLİKLE YASAK (PROHIBITED).
   - POSIX async-signal-safety violations, glibc allocator mutex deadlocks, and Python GIL
     hazards in multithreaded environments make preexec_fn unacceptable for secure systems.

4. Existing Popen -> cgroup.procs Flow:
   - Status: VULNERABLE_NON_ATOMIC_POPEN / A1-F-006: OPEN / BLOCKED.
   - The legacy flow spawns Python before cgroup attachment, exposing a pre-admission window.
     It must NEVER be represented or labeled as secure or atomic.

Normative Standard Guarantees:
- NORM-01: Pre-Spawn Intent Persistence committed before launch request.
- NORM-02: Prohibition of indiscriminate signals; targeted pidfd signaling only.
- NORM-03: Reliable cgroup identity acquisition ((boot_id, mount_id, cgroup_ino, nonce)).
- NORM-04 & NORM-05: Pre-admission crash interlock -> BLOCKED_UNADMITTED_CRASH; recovery BLOCKED.
- NORM-06 & NORM-12: OS trust boundary prerequisite; recovery BLOCKED.
- NORM-07: Unverified cleanup fail-closed interlock.
- NORM-08: Monotonic state integrity and zero retries (max_retries = 0).
- DEC-0025: Unverified local input protected.
"""

from __future__ import annotations

import io
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping, Sequence


# --- Enums & Status Constants ---


class SecureLaunchState(str, Enum):
    """Monotonic states of the secure launch protocol and fail-closed interlocks."""

    # Forward Secure Path
    UNINITIALIZED = "UNINITIALIZED"
    INTENT_COMMITTED = "INTENT_COMMITTED"
    CGROUP_IDENTITY_PINNED = "CGROUP_IDENTITY_PINNED"
    LIMITS_VERIFIED = "LIMITS_VERIFIED"
    LAUNCH_REQUESTED = "LAUNCH_REQUESTED"
    ADMISSION_VERIFIED = "ADMISSION_VERIFIED"
    START_AUTHORIZED = "START_AUTHORIZED"

    # Fail-Closed Blocked States (NORM-04, NORM-05, NORM-08, NORM-12)
    BLOCKED_UNADMITTED_CRASH = "BLOCKED_UNADMITTED_CRASH"
    BLOCKED_PRE_ADMISSION_EOF = "BLOCKED_PRE_ADMISSION_EOF"
    BLOCKED_STARTUP_TIMEOUT = "BLOCKED_STARTUP_TIMEOUT"
    BLOCKED_WRONG_CGROUP = "BLOCKED_WRONG_CGROUP"
    BLOCKED_IDENTITY_MISMATCH = "BLOCKED_IDENTITY_MISMATCH"
    BLOCKED_PARENT_CRASH = "BLOCKED_PARENT_CRASH"
    BLOCKED_PRE_ADMISSION_ERROR = "BLOCKED_PRE_ADMISSION_ERROR"


class LaunchMode(str, Enum):
    """Mechanism mode for worker process launching."""

    LEGACY_POPEN = "LEGACY_POPEN"
    PRE_EXEC_PIPE_LAUNCHER = "PRE_EXEC_PIPE_LAUNCHER"
    CLONE3_CGROUP = "CLONE3_CGROUP"
    MOCK_SYNTHETIC = "MOCK_SYNTHETIC"


class LaunchSecurityLabel(str, Enum):
    """Security classification of the launch mechanism."""

    VULNERABLE_NON_ATOMIC_POPEN = "VULNERABLE_NON_ATOMIC_POPEN"
    CONTROLLED_PRE_EXEC_BARRIER = "CONTROLLED_PRE_EXEC_BARRIER"
    KERNEL_ATOMIC_CANDIDATE = "KERNEL_ATOMIC_CANDIDATE"
    SYNTHETIC_MOCK = "SYNTHETIC_MOCK"


class FindingStatus(str, Enum):
    """Formal audit status for security findings."""

    OPEN_BLOCKED = "OPEN/BLOCKED"
    REWORK = "REWORK"
    CLOSED = "CLOSED"


class DurableLedgerClassification(str, Enum):
    """Classification of pre-spawn intent persistence proofs (NORM-01).
    
    Distinguishes unverified caller input from genuinely verified durable receipts.
    """

    NONE = "NONE"
    UNTRUSTED_SYNTHETIC_INPUT = "UNTRUSTED_SYNTHETIC_INPUT"
    SYNTHETIC_MOCK_VERIFIED = "SYNTHETIC_MOCK_VERIFIED"
    DURABLE_LEDGER_VERIFIED = "DURABLE_LEDGER_VERIFIED"


# Audit constants
A1_F006_STATUS: str = FindingStatus.OPEN_BLOCKED.value
A1_F007_STATUS: str = FindingStatus.REWORK.value
AUDIT_PHASE_STATUS: str = "PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL"
EMPIRICAL_TESTS_STATUS: str = "35_OS_TESTS_NOT_RUN"
RECOVERY_STATUS: str = "BLOCKED_NORM_12"


# --- Exceptions ---


class SecureLaunchError(Exception):
    """Base exception for secure launch protocol failures."""

    pass


class SecureLaunchTransitionError(SecureLaunchError):
    """Raised when an invalid or out-of-order state transition is attempted."""

    pass


class PreAdmissionCrashError(SecureLaunchError):
    """Raised when the launched child terminates prior to verified cgroup admission (NORM-04, NORM-05)."""

    pass


class PreAdmissionEOFError(SecureLaunchError):
    """Raised when the pre-exec synchronization pipe receives EOF before admission authorization."""

    pass


class PreAdmissionTimeoutError(SecureLaunchError):
    """Raised when admission or handshake exceeds the configured startup ceiling."""

    pass


class WrongCgroupError(SecureLaunchError):
    """Raised when process membership cannot be confirmed in the target leaf cgroup.procs."""

    pass


class CgroupIdentityMismatchError(SecureLaunchError):
    """Raised when cgroup inode, mount_id, or boot_id does not match the pinned pre-spawn identity (NORM-03)."""

    pass


class ParentCrashDetectedError(SecureLaunchError):
    """Raised when parent death is detected by launcher prior to admission (getppid mismatch or pipe broken)."""

    pass


# --- Trusted Ledger Adapter & Proof Abstraction (NORM-01) ---


@dataclass(frozen=True)
class DurableLedgerCommitReceipt:
    """Receipt representing a verified pre-spawn intent commit bound to case_id and slice_name.

    Issued exclusively by a trusted ledger adapter. Must never be accepted from
    arbitrary caller-crafted mappings in production flows.
    """

    case_id: str
    slice_name: str
    ledger_fingerprint: str
    t_spawn_intent_utc: str
    adapter_id: str
    is_synthetic_mock: bool = False


class TrustedLedgerAdapter(ABC):
    """Abstract interface for verifying durable ledger intent commits (NORM-01).

    Production implementation will connect to SQLite/BenchmarkLedger under A2-A4.
    Real SQLite/OS access or live integration is strictly deferred to authorized milestones.
    """

    @property
    @abstractmethod
    def adapter_id(self) -> str:
        """Identifier of the ledger adapter."""
        pass

    @property
    @abstractmethod
    def is_synthetic(self) -> bool:
        """Whether this adapter operates in synthetic mock mode."""
        pass

    @abstractmethod
    def verify_intent_commit(
        self,
        case_id: str,
        slice_name: str,
        receipt: DurableLedgerCommitReceipt,
    ) -> tuple[bool, str | None]:
        """Verify that pre-spawn intent was genuinely committed in durable storage for case_id & slice_name.

        Returns (is_verified, failure_reason_if_any).
        """
        pass


class MockSyntheticLedgerAdapter(TrustedLedgerAdapter):
    """Explicitly marked synthetic mock ledger adapter for candidate testing.

    Mock success is strictly confined to explicitly marked synthetic mode
    (is_synthetic=True, is_synthetic_mock=True).
    """

    def __init__(
        self,
        should_verify: bool = True,
        adapter_id: str = "mock-synthetic-ledger",
        reject_reason: str | None = None,
    ) -> None:
        self._should_verify = should_verify
        self._adapter_id = adapter_id
        self._reject_reason = reject_reason

    @property
    def adapter_id(self) -> str:
        return self._adapter_id

    @property
    def is_synthetic(self) -> bool:
        return True

    def create_mock_receipt(self, case_id: str, slice_name: str) -> DurableLedgerCommitReceipt:
        """Issue an explicitly marked synthetic mock receipt bound to case_id and slice_name."""
        return DurableLedgerCommitReceipt(
            case_id=case_id.strip(),
            slice_name=slice_name.strip(),
            ledger_fingerprint=f"mock-fp-{case_id.strip()}-{slice_name.strip()}",
            t_spawn_intent_utc=datetime.now(timezone.utc).isoformat(),
            adapter_id=self._adapter_id,
            is_synthetic_mock=True,
        )

    def verify_intent_commit(
        self,
        case_id: str,
        slice_name: str,
        receipt: DurableLedgerCommitReceipt,
    ) -> tuple[bool, str | None]:
        if not self._should_verify:
            return False, self._reject_reason or "Simulated ledger verification failure"
        if not isinstance(receipt, DurableLedgerCommitReceipt):
            return False, f"Receipt must be DurableLedgerCommitReceipt, got {type(receipt).__name__}"
        if receipt.case_id != case_id:
            return False, f"Receipt case_id mismatch: expected {case_id!r}, got {receipt.case_id!r}"
        if receipt.slice_name != slice_name:
            return False, f"Receipt slice_name mismatch: expected {slice_name!r}, got {receipt.slice_name!r}"
        if not receipt.is_synthetic_mock:
            return False, "Mock adapter can only verify synthetic receipts"
        return True, None


# --- Process Handle & Backend Abstraction ---


@dataclass
class LaunchProcessHandle:
    """Handle to a launched worker process under the launch protocol."""

    pid: int
    expected_ppid: int
    starttime: int | None = None
    is_alive: bool = True
    returncode: int | None = None
    cgroup_path: str | None = None
    barrier_held: bool = True
    barrier_released: bool = False
    solver_executed: bool = False
    stdin: Any | None = field(default_factory=io.StringIO)
    stdout: Any | None = field(default_factory=io.StringIO)
    stderr: Any | None = field(default_factory=io.StringIO)
    on_terminate_callback: Any | None = None

    def poll(self) -> int | None:
        """Poll process status."""
        return self.returncode if not self.is_alive else None

    def wait(self, timeout: float | None = None) -> int:
        """Wait for process completion."""
        self.is_alive = False
        if self.returncode is None:
            self.returncode = 0
        if self.on_terminate_callback is not None:
            try:
                self.on_terminate_callback()
            except Exception:
                pass
        return self.returncode

    def terminate(self) -> None:
        """Terminate process simulation."""
        self.is_alive = False
        if self.returncode is None:
            self.returncode = -15  # SIGTERM
        if self.on_terminate_callback is not None:
            try:
                self.on_terminate_callback()
            except Exception:
                pass

    def kill(self) -> None:
        """Kill process simulation."""
        self.is_alive = False
        if self.returncode is None:
            self.returncode = -9  # SIGKILL
        if self.on_terminate_callback is not None:
            try:
                self.on_terminate_callback()
            except Exception:
                pass


class LaunchMechanismBackend(ABC):
    """Abstract interface for process launch mechanisms."""

    @property
    @abstractmethod
    def mode(self) -> LaunchMode:
        """Launch mechanism mode."""
        pass

    @property
    @abstractmethod
    def is_atomic(self) -> bool:
        """Whether the launch mechanism provides atomic cgroup placement from instruction 0."""
        pass

    @property
    @abstractmethod
    def security_label(self) -> LaunchSecurityLabel:
        """Security classification of the launch mechanism."""
        pass

    @property
    @abstractmethod
    def f006_status(self) -> str:
        """Audit finding status associated with this launch mechanism."""
        pass

    @property
    @abstractmethod
    def is_authorized_for_start(self) -> bool:
        """Whether this backend is authorized to release barrier and issue START.
        
        Only explicitly authorized secure synthetic backends (e.g. MockPreExecPipeLauncherBackend)
        are permitted to advance to START_AUTHORIZED. Legacy and non-atomic backends are strictly prohibited.
        """
        pass

    @property
    def has_os_proof(self) -> bool:
        """Whether this backend has verified empirical OS proof (under A1, 35 OS tests NOT_RUN)."""
        return False

    @property
    def is_synthetic_model(self) -> bool:
        """Whether this backend is an in-memory synthetic model."""
        return False

    @abstractmethod
    def request_launch(
        self,
        cmd: Sequence[str],
        env: Mapping[str, str] | None = None,
        expected_ppid: int | None = None,
        sync_pipe_held: bool = True,
    ) -> LaunchProcessHandle:
        """Initiate process launch holding pre-exec synchronization barrier."""
        pass

    @abstractmethod
    def release_barrier(self, handle: LaunchProcessHandle) -> bool:
        """Release the pre-exec barrier, authorizing solver execution."""
        pass

    @abstractmethod
    def abort_launch(self, handle: LaunchProcessHandle, reason: str) -> None:
        """Abort launch and fail-closed terminate the launched process."""
        pass


class LegacyPopenLaunchBackend(LaunchMechanismBackend):
    """Legacy subprocess.Popen backend.
    
    EXPLICIT AUDIT WARNING: This backend exhibits the non-atomic fork-to-exec window
    where Python executes host instructions before cgroup attachment.
    It is strictly classified as VULNERABLE_NON_ATOMIC_POPEN and F-006 remains OPEN/BLOCKED.
    """

    def __init__(self, process_factory: Any | None = None) -> None:
        self._process_factory = process_factory

    @property
    def mode(self) -> LaunchMode:
        return LaunchMode.LEGACY_POPEN

    @property
    def is_atomic(self) -> bool:
        return False

    @property
    def security_label(self) -> LaunchSecurityLabel:
        return LaunchSecurityLabel.VULNERABLE_NON_ATOMIC_POPEN

    @property
    def f006_status(self) -> str:
        return FindingStatus.OPEN_BLOCKED.value

    @property
    def is_authorized_for_start(self) -> bool:
        # Legacy Popen is strictly prohibited from authorizing START
        return False

    @property
    def has_os_proof(self) -> bool:
        return False

    @property
    def is_synthetic_model(self) -> bool:
        return False

    def request_launch(
        self,
        cmd: Sequence[str],
        env: Mapping[str, str] | None = None,
        expected_ppid: int | None = None,
        sync_pipe_held: bool = True,
    ) -> LaunchProcessHandle:
        # In legacy mode, process starts immediately without kernel cgroup placement
        pid = 99999
        ppid = expected_ppid or 1000
        handle = LaunchProcessHandle(
            pid=pid,
            expected_ppid=ppid,
            starttime=123456,
            is_alive=True,
            barrier_held=False,
            barrier_released=False,
            solver_executed=True,  # Vulnerable: Python code already executing
        )
        return handle

    def release_barrier(self, handle: LaunchProcessHandle) -> bool:
        handle.barrier_released = True
        return True

    def abort_launch(self, handle: LaunchProcessHandle, reason: str) -> None:
        handle.kill()


class MockPreExecPipeLauncherBackend(LaunchMechanismBackend):
    """Synthetic model of the minimal external launcher (qit-launcher) with pre-exec pipe.
    
    Simulates:
    - Pre-exec synchronization pipe (read_fd, write_fd).
    - Launcher binary blocking on read() token before ANY solver/Python code executes.
    - PDEATHSIG parent death detection and getppid() validation.
    - Fail-closed termination on pipe EOF or supervisor crash.
    - Release of barrier upon supervisor admission verification.
    """

    def __init__(
        self,
        simulate_pre_admission_crash: bool = False,
        simulate_pipe_eof: bool = False,
        simulate_startup_timeout: bool = False,
        simulate_parent_crash: bool = False,
        simulate_wrong_cgroup: bool = False,
        simulate_barrier_failure: bool = False,
        simulate_barrier_exception: bool = False,
        mock_pid: int = 42000,
        mock_ppid: int = 1000,
    ) -> None:
        self.simulate_pre_admission_crash = simulate_pre_admission_crash
        self.simulate_pipe_eof = simulate_pipe_eof
        self.simulate_startup_timeout = simulate_startup_timeout
        self.simulate_parent_crash = simulate_parent_crash
        self.simulate_wrong_cgroup = simulate_wrong_cgroup
        self.simulate_barrier_failure = simulate_barrier_failure
        self.simulate_barrier_exception = simulate_barrier_exception
        self.mock_pid = mock_pid
        self.mock_ppid = mock_ppid
        self.last_handle: LaunchProcessHandle | None = None

    @property
    def mode(self) -> LaunchMode:
        return LaunchMode.PRE_EXEC_PIPE_LAUNCHER

    @property
    def is_atomic(self) -> bool:
        # Launcher runs before admission, but solver code does not; placement is controlled via barrier
        return False

    @property
    def security_label(self) -> LaunchSecurityLabel:
        return LaunchSecurityLabel.CONTROLLED_PRE_EXEC_BARRIER

    @property
    def f006_status(self) -> str:
        # Remains OPEN/BLOCKED until real binary implementation and independent audit
        return FindingStatus.OPEN_BLOCKED.value

    @property
    def is_authorized_for_start(self) -> bool:
        # MockPreExecPipeLauncherBackend is the authorized secure synthetic model
        return True

    @property
    def has_os_proof(self) -> bool:
        return False

    @property
    def is_synthetic_model(self) -> bool:
        return True

    def request_launch(
        self,
        cmd: Sequence[str],
        env: Mapping[str, str] | None = None,
        expected_ppid: int | None = None,
        sync_pipe_held: bool = True,
    ) -> LaunchProcessHandle:
        ppid = expected_ppid or self.mock_ppid

        handle = LaunchProcessHandle(
            pid=self.mock_pid,
            expected_ppid=ppid,
            starttime=987654,
            is_alive=True,
            barrier_held=True,
            barrier_released=False,
            solver_executed=False,  # Solver code NOT executed
        )
        self.last_handle = handle

        # Pre-admission failure simulations
        if self.simulate_parent_crash:
            # Launcher detects supervisor death via getppid() != expected_ppid
            handle.is_alive = False
            handle.returncode = 1
            raise ParentCrashDetectedError(
                f"Launcher detected parent crash: expected ppid {ppid}, observed mismatch or parent exit"
            )

        if self.simulate_pipe_eof:
            # Sync pipe closed without token -> EOF
            handle.is_alive = False
            handle.returncode = 1
            raise PreAdmissionEOFError("Sync pipe received EOF before admission token was written")

        if self.simulate_pre_admission_crash:
            # Process terminated or crashed before admission
            handle.is_alive = False
            handle.returncode = -11  # SIGSEGV
            raise PreAdmissionCrashError("Worker crashed with SIGSEGV prior to cgroup admission")

        if self.simulate_startup_timeout:
            raise PreAdmissionTimeoutError("Pre-exec barrier wait exceeded startup timeout ceiling")

        return handle

    def release_barrier(self, handle: LaunchProcessHandle) -> bool:
        if not handle.is_alive:
            raise PreAdmissionCrashError("Cannot release barrier to dead process")
        if self.simulate_barrier_exception:
            raise OSError("Simulated sync pipe write error during barrier release")
        if self.simulate_barrier_failure:
            return False
        if handle.barrier_released:
            return True

        handle.barrier_held = False
        handle.barrier_released = True
        handle.solver_executed = True  # Solver code is authorized to run now
        handle.is_alive = False
        handle.returncode = 0
        return True

    def abort_launch(self, handle: LaunchProcessHandle, reason: str) -> None:
        handle.kill()
        handle.barrier_held = False
        handle.solver_executed = False


class MockClone3LauncherBackend(LaunchMechanismBackend):
    """Candidate model of clone3(CLONE_INTO_CGROUP) kernel atomic placement.
    
    EXPLICIT AUDIT CLASSIFICATION:
    This class is purely a synthetic candidate simulation for architectural evaluation (A2-A4 target).
    The property is_atomic=True represents modeled candidate semantics only, and DOES NOT constitute
    real OS kernel proof or empirical evidence (35 OS tests NOT_RUN; A2-A5 NOT_AUTHORIZED).
    """

    def __init__(self, mock_pid: int = 55000, mock_ppid: int = 1000) -> None:
        self.mock_pid = mock_pid
        self.mock_ppid = mock_ppid

    @property
    def mode(self) -> LaunchMode:
        return LaunchMode.CLONE3_CGROUP

    @property
    def is_atomic(self) -> bool:
        # Candidate architecture model; simulated atomic placement in mock, NOT real OS proof
        return True

    @property
    def security_label(self) -> LaunchSecurityLabel:
        return LaunchSecurityLabel.KERNEL_ATOMIC_CANDIDATE

    @property
    def f006_status(self) -> str:
        return FindingStatus.OPEN_BLOCKED.value

    @property
    def is_authorized_for_start(self) -> bool:
        # Authorized solely for candidate synthetic testing
        return True

    @property
    def has_os_proof(self) -> bool:
        # Purely synthetic model; zero real kernel clone3 OS proof exists under A1
        return False

    @property
    def is_synthetic_model(self) -> bool:
        return True

    def request_launch(
        self,
        cmd: Sequence[str],
        env: Mapping[str, str] | None = None,
        expected_ppid: int | None = None,
        sync_pipe_held: bool = True,
    ) -> LaunchProcessHandle:
        handle = LaunchProcessHandle(
            pid=self.mock_pid,
            expected_ppid=expected_ppid or self.mock_ppid,
            starttime=555111,
            is_alive=True,
            barrier_held=sync_pipe_held,
            barrier_released=not sync_pipe_held,
            solver_executed=not sync_pipe_held,
        )
        return handle

    def release_barrier(self, handle: LaunchProcessHandle) -> bool:
        handle.barrier_held = False
        handle.barrier_released = True
        handle.solver_executed = True
        handle.is_alive = False
        handle.returncode = 0
        return True

    def abort_launch(self, handle: LaunchProcessHandle, reason: str) -> None:
        handle.kill()


# --- Secure Launch State Machine & Protocol ---


def _extract_cgroup_identity_tuple(identity: Any) -> tuple[str, int, int, str]:
    """Extract and validate the full (boot_id, mount_id, cgroup_ino, nonce) tuple (NORM-03).
    
    Raises CgroupIdentityMismatchError if identity is None or any component is missing/invalid.
    """
    if identity is None:
        raise CgroupIdentityMismatchError("cgroup_identity cannot be None (NORM-03)")

    boot_id = getattr(identity, "cgroup_boot_id", getattr(identity, "boot_id", None))
    mount_id = getattr(identity, "cgroup_mount_id", getattr(identity, "mount_id", None))
    cgroup_ino = getattr(identity, "cgroup_ino", getattr(identity, "ino", None))
    nonce = getattr(identity, "cgroup_nonce", getattr(identity, "nonce", None))

    if not isinstance(boot_id, str) or not boot_id.strip():
        raise CgroupIdentityMismatchError(f"Missing or invalid cgroup_boot_id: {boot_id!r}")
    if not isinstance(mount_id, int) or isinstance(mount_id, bool) or mount_id <= 0:
        raise CgroupIdentityMismatchError(f"Missing or invalid cgroup_mount_id: {mount_id!r}")
    if not isinstance(cgroup_ino, int) or isinstance(cgroup_ino, bool) or cgroup_ino <= 0:
        raise CgroupIdentityMismatchError(f"Missing or invalid cgroup_ino: {cgroup_ino!r}")
    if not isinstance(nonce, str) or not nonce.strip():
        raise CgroupIdentityMismatchError(f"Missing or invalid cgroup_nonce: {nonce!r}")

    return (boot_id.strip(), mount_id, cgroup_ino, nonce.strip())


@dataclass
class SecureLaunchAuditRecord:
    """Audit trail record for a single transition in the secure launch protocol."""

    from_state: SecureLaunchState
    to_state: SecureLaunchState
    timestamp_utc: str
    details: str | None = None


class SecureLaunchProtocol:
    """Manages the lifecycle state transitions and fail-closed verification for process launch.
    
    Guarantees that:
    1. START is NEVER authorized unless state successfully reaches ADMISSION_VERIFIED.
    2. Any failure (crash, EOF, timeout, wrong cgroup, identity mismatch, parent death)
       transitions immediately to a terminal BLOCKED_* state.
    3. Once in a BLOCKED_* state, the protocol is locked; no retries (NORM-08: max_retries = 0)
       and no START authorization can ever occur.
    4. START authorization strictly refuses legacy/non-atomic backends (LegacyPopenLaunchBackend)
       and requires an explicitly authorized secure synthetic backend.
    5. Durable ledger intent persistence is strictly distinguished from in-memory state transitions;
       fake or forged commit proofs are detected and fail-closed.
    """

    def __init__(
        self,
        backend: LaunchMechanismBackend | None = None,
        *,
        ledger_adapter: TrustedLedgerAdapter | None = None,
        allow_synthetic_mode: bool = False,
    ) -> None:
        self._state: SecureLaunchState = SecureLaunchState.UNINITIALIZED
        self._backend: LaunchMechanismBackend = backend or LegacyPopenLaunchBackend()
        self._ledger_adapter: TrustedLedgerAdapter | None = ledger_adapter
        self._allow_synthetic_mode: bool = allow_synthetic_mode
        self._handle: LaunchProcessHandle | None = None
        self._pinned_identity: Any | None = None
        self._pinned_tuple: tuple[str, int, int, str] | None = None
        self._admitted_pid: int | None = None
        self._durable_ledger_verified: bool = False
        self._durable_ledger_classification: DurableLedgerClassification = DurableLedgerClassification.NONE
        self._durable_ledger_proof: Any = None
        self._require_durable_ledger: bool = False
        self._intent_case_id: str | None = None
        self._intent_slice_name: str | None = None
        self._audit_trail: list[SecureLaunchAuditRecord] = []
        self._error_message: str | None = None

    @property
    def state(self) -> SecureLaunchState:
        """Current protocol state."""
        return self._state

    @property
    def backend(self) -> LaunchMechanismBackend:
        """Configured launch backend."""
        return self._backend

    @property
    def is_start_authorized(self) -> bool:
        """Whether the START token has been authorized."""
        return self._state == SecureLaunchState.START_AUTHORIZED

    @property
    def is_blocked(self) -> bool:
        """Whether the protocol is in a fail-closed blocked state."""
        return self._state.value.startswith("BLOCKED_")

    @property
    def is_durable_ledger_verified(self) -> bool:
        """Whether durable ledger intent has been verified by a trusted adapter (NORM-01)."""
        return self._durable_ledger_verified

    @property
    def durable_ledger_classification(self) -> DurableLedgerClassification:
        """Classification of pre-spawn intent persistence proof."""
        return self._durable_ledger_classification

    @property
    def durable_ledger_proof(self) -> Any:
        """Verified durable ledger proof or unverified synthetic input if provided, or None."""
        return self._durable_ledger_proof

    @property
    def allow_synthetic_mode(self) -> bool:
        """Whether explicitly marked synthetic mock mode is permitted."""
        return self._allow_synthetic_mode

    @property
    def ledger_adapter(self) -> TrustedLedgerAdapter | None:
        """Configured trusted ledger adapter."""
        return self._ledger_adapter

    @property
    def audit_trail(self) -> Sequence[SecureLaunchAuditRecord]:
        """Sequence of state transitions recorded."""
        return tuple(self._audit_trail)

    @property
    def error_message(self) -> str | None:
        """Error message if a blocked state was reached."""
        return self._error_message

    def _check_not_blocked(self, action: str) -> None:
        """Enforce NORM-08 zero retries invariant: no actions permitted once locked in BLOCKED_*."""
        if self.is_blocked:
            raise SecureLaunchTransitionError(
                f"Protocol is locked in fail-closed state '{self._state.value}'; "
                f"action '{action}' rejected (NORM-08: max_retries=0)"
            )

    def _transition(self, next_state: SecureLaunchState, details: str | None = None) -> None:
        """Execute a state transition with monotonic validation and fail-closed checks."""
        # NORM-08: Zero retries. If already blocked, no transitions are permitted.
        if self.is_blocked:
            raise SecureLaunchTransitionError(
                f"Protocol is locked in fail-closed state '{self._state.value}'; "
                f"transition to '{next_state.value}' rejected (NORM-08: max_retries=0)"
            )

        now_utc = datetime.now(timezone.utc).isoformat()
        record = SecureLaunchAuditRecord(
            from_state=self._state,
            to_state=next_state,
            timestamp_utc=now_utc,
            details=details,
        )
        self._audit_trail.append(record)
        self._state = next_state

    # --- Protocol Steps ---

    def commit_intent(
        self,
        case_id: str,
        slice_name: str,
        *,
        durable_ledger_proof: Any = None,
        require_durable_ledger: bool = False,
    ) -> None:
        """Step 1: Signal pre-spawn intent in the supervisor state machine (NORM-01).

        EXPLICIT AUDIT BOUNDARY & TRUST DISTINCTION:
        This method executes an IN-MEMORY protocol state machine transition to INTENT_COMMITTED.
        It DOES NOT by itself constitute durable SQLite/filesystem ledger commit proof.

        Untrusted Synthetic Input Classification:
        Any caller-crafted Mapping/dict is strictly classified as UNTRUSTED_SYNTHETIC_INPUT.
        It does NOT verify durable ledger persistence (_durable_ledger_verified remains False).
        Anyone can craft mapping fields like case_id, spawn_intent_committed=1, and t_spawn_intent_utc.
        Therefore, untrusted caller mappings CANNOT authorize START under any circumstances.

        Trusted Ledger Adapter Requirement:
        START authorization strictly requires verified proof issued and verified by a
        TrustedLedgerAdapter bound to (case_id, slice_name).

        Synthetic Mock Mode:
        Mock verification success is strictly confined to explicitly marked synthetic mode
        (allow_synthetic_mode=True and MockSyntheticLedgerAdapter). In protected flow
        (allow_synthetic_mode=False), mock receipts and unverified inputs are rejected fail-closed.
        """
        self._check_not_blocked("commit_intent")
        if self._state != SecureLaunchState.UNINITIALIZED:
            raise SecureLaunchTransitionError(
                f"commit_intent requires UNINITIALIZED state, current is '{self._state.value}'"
            )

        if not isinstance(case_id, str) or not case_id.strip():
            self._fail_closed(
                SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                f"Invalid or empty case_id: {case_id!r}",
            )
            raise SecureLaunchError("case_id must be a non-empty string")

        if not isinstance(slice_name, str) or not slice_name.strip():
            self._fail_closed(
                SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                f"Invalid or empty slice_name: {slice_name!r}",
            )
            raise SecureLaunchError("slice_name must be a non-empty string")

        case_id_clean = case_id.strip()
        slice_name_clean = slice_name.strip()
        self._intent_case_id = case_id_clean
        self._intent_slice_name = slice_name_clean
        self._require_durable_ledger = require_durable_ledger

        # Handle durable ledger proof
        if isinstance(durable_ledger_proof, DurableLedgerCommitReceipt):
            if self._ledger_adapter is None:
                self._fail_closed(
                    SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                    "Cannot verify DurableLedgerCommitReceipt: no trusted ledger adapter configured",
                )
                raise SecureLaunchError("No trusted ledger adapter configured to verify receipt")

            ok, reason = self._ledger_adapter.verify_intent_commit(
                case_id_clean, slice_name_clean, durable_ledger_proof
            )
            if not ok:
                self._fail_closed(
                    SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                    f"Trusted ledger adapter verification rejected: {reason}",
                )
                raise SecureLaunchError(f"Trusted ledger adapter rejected intent commit: {reason}")

            if durable_ledger_proof.is_synthetic_mock:
                if not self._allow_synthetic_mode:
                    self._fail_closed(
                        SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                        "Synthetic mock ledger receipt rejected in protected production flow (allow_synthetic_mode=False)",
                    )
                    raise SecureLaunchError("Synthetic mock ledger receipt rejected in protected production flow")
                self._durable_ledger_classification = DurableLedgerClassification.SYNTHETIC_MOCK_VERIFIED
                self._durable_ledger_verified = True
                self._durable_ledger_proof = durable_ledger_proof
            else:
                self._durable_ledger_classification = DurableLedgerClassification.DURABLE_LEDGER_VERIFIED
                self._durable_ledger_verified = True
                self._durable_ledger_proof = durable_ledger_proof

        elif isinstance(durable_ledger_proof, Mapping):
            # Caller provided a raw mapping / dict
            proof_case = str(durable_ledger_proof.get("case_id", "")).strip()
            if proof_case != case_id_clean:
                self._fail_closed(
                    SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                    f"Durable ledger proof case_id mismatch: expected {case_id_clean!r}, got {proof_case!r}",
                )
                raise SecureLaunchError(
                    f"Fake durable ledger proof: case_id mismatch ({case_id_clean!r} != {proof_case!r})"
                )

            committed_val = durable_ledger_proof.get("spawn_intent_committed")
            if committed_val not in (1, True):
                self._fail_closed(
                    SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                    f"Durable ledger proof uncommitted: spawn_intent_committed={committed_val!r}",
                )
                raise SecureLaunchError(
                    f"Fake durable ledger proof: spawn_intent_committed is not 1 (got {committed_val!r})"
                )

            t_intent = durable_ledger_proof.get("t_spawn_intent_utc")
            if not isinstance(t_intent, str) or not t_intent.strip():
                self._fail_closed(
                    SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                    f"Durable ledger proof missing valid t_spawn_intent_utc: {t_intent!r}",
                )
                raise SecureLaunchError("Fake durable ledger proof: missing t_spawn_intent_utc")

            # Crucial NORM-01 trust boundary:
            # Caller-crafted mapping is strictly classified as UNTRUSTED_SYNTHETIC_INPUT.
            # It DOES NOT verify durable ledger persistence (_durable_ledger_verified remains False).
            self._durable_ledger_classification = DurableLedgerClassification.UNTRUSTED_SYNTHETIC_INPUT
            self._durable_ledger_verified = False
            self._durable_ledger_proof = dict(durable_ledger_proof)

        elif durable_ledger_proof is not None:
            self._fail_closed(
                SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                f"Forged durable ledger proof: proof must be a DurableLedgerCommitReceipt or Mapping, got {type(durable_ledger_proof).__name__}",
            )
            raise SecureLaunchError("Fake durable ledger proof: must be a DurableLedgerCommitReceipt or Mapping")

        elif require_durable_ledger:
            self._fail_closed(
                SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                "Durable ledger commit proof is required by policy but was not provided",
            )
            raise SecureLaunchError("Durable ledger commit proof is required (require_durable_ledger=True)")
        else:
            self._durable_ledger_classification = DurableLedgerClassification.NONE
            self._durable_ledger_verified = False
            self._durable_ledger_proof = None

        self._transition(
            SecureLaunchState.INTENT_COMMITTED,
            details=f"case_id={case_id_clean}, slice_name={slice_name_clean}, classification={self._durable_ledger_classification.value}",
        )

    def pin_cgroup_identity(self, cgroup_identity: Any) -> None:
        """Step 2: Pin cgroup dirfd and identity tuple (boot_id, mount_id, cgroup_ino, nonce) (NORM-03)."""
        self._check_not_blocked("pin_cgroup_identity")
        if self._state != SecureLaunchState.INTENT_COMMITTED:
            raise SecureLaunchTransitionError(
                f"pin_cgroup_identity requires INTENT_COMMITTED state, current is '{self._state.value}'"
            )
        if cgroup_identity is None:
            self._fail_closed(
                SecureLaunchState.BLOCKED_IDENTITY_MISMATCH,
                "cgroup_identity is None",
            )
            raise CgroupIdentityMismatchError("Pre-spawn cgroup identity cannot be None")

        try:
            pinned_tuple = _extract_cgroup_identity_tuple(cgroup_identity)
        except CgroupIdentityMismatchError as exc:
            self._fail_closed(SecureLaunchState.BLOCKED_IDENTITY_MISMATCH, str(exc))
            raise

        self._pinned_identity = cgroup_identity
        self._pinned_tuple = pinned_tuple
        self._transition(
            SecureLaunchState.CGROUP_IDENTITY_PINNED,
            details=f"ino={pinned_tuple[2]}, mount_id={pinned_tuple[1]}, boot_id={pinned_tuple[0]}",
        )

    def verify_limits(
        self,
        memory_max_verified: bool,
        swap_max_verified: bool,
        pids_max_verified: bool | None = None,
        *,
        require_pids_limit: bool = True,
    ) -> None:
        """Step 3: Verify configured cgroup limits on disk prior to launch (NORM-03 / F-007).
        
        Under protected flow (require_pids_limit=True, default), pids_max_verified MUST be True.
        pids_max_verified=None or False in protected flow triggers fail-closed BLOCKED_PRE_ADMISSION_ERROR.
        """
        self._check_not_blocked("verify_limits")
        if self._state != SecureLaunchState.CGROUP_IDENTITY_PINNED:
            raise SecureLaunchTransitionError(
                f"verify_limits requires CGROUP_IDENTITY_PINNED state, current is '{self._state.value}'"
            )

        if not memory_max_verified or not swap_max_verified:
            self._fail_closed(
                SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                "memory.max or memory.swap.max verification failed",
            )
            raise SecureLaunchError("Required memory limits not verified prior to launch")

        if require_pids_limit:
            if pids_max_verified is not True:
                self._fail_closed(
                    SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                    f"pids.max verification required under F-007 in protected flow (got {pids_max_verified!r})",
                )
                raise SecureLaunchError(
                    f"Required pids.max limit not verified prior to launch (F-007, got {pids_max_verified!r})"
                )
        else:
            if pids_max_verified is False:
                self._fail_closed(
                    SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                    "pids.max verification failed under F-007",
                )
                raise SecureLaunchError("Required pids.max limit not verified prior to launch (F-007)")

        self._transition(SecureLaunchState.LIMITS_VERIFIED, details="Limits verified on disk")

    def request_launch(
        self,
        cmd: Sequence[str],
        env: Mapping[str, str] | None = None,
        expected_ppid: int | None = None,
    ) -> LaunchProcessHandle:
        """Step 4: Request process launch holding pre-exec synchronization barrier."""
        self._check_not_blocked("request_launch")
        if self._state != SecureLaunchState.LIMITS_VERIFIED:
            raise SecureLaunchTransitionError(
                f"request_launch requires LIMITS_VERIFIED state, current is '{self._state.value}'"
            )

        try:
            handle = self._backend.request_launch(
                cmd=cmd,
                env=env,
                expected_ppid=expected_ppid,
                sync_pipe_held=True,
            )
            self._handle = handle
            self._transition(
                SecureLaunchState.LAUNCH_REQUESTED,
                details=f"pid={handle.pid}, mode={self._backend.mode.value}",
            )
            return handle
        except ParentCrashDetectedError as exc:
            self._fail_closed(SecureLaunchState.BLOCKED_PARENT_CRASH, str(exc))
            raise
        except PreAdmissionEOFError as exc:
            self._fail_closed(SecureLaunchState.BLOCKED_PRE_ADMISSION_EOF, str(exc))
            raise
        except PreAdmissionCrashError as exc:
            self._fail_closed(SecureLaunchState.BLOCKED_UNADMITTED_CRASH, str(exc))
            raise
        except PreAdmissionTimeoutError as exc:
            self._fail_closed(SecureLaunchState.BLOCKED_STARTUP_TIMEOUT, str(exc))
            raise
        except Exception as exc:
            self._fail_closed(SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR, str(exc))
            raise

    def verify_admission(
        self,
        pid: int,
        observed_cgroup_procs: Sequence[int | str],
        observed_identity: Any | None = None,
        starttime: int | None = None,
    ) -> None:
        """Step 5: Verify kernel admission of PID into cgroup.procs before releasing barrier (NORM-04).
        
        Strict Fail-Closed Invariants:
        1. Process handle must exist and be alive.
        2. pid must strictly match self._handle.pid.
        3. starttime is mandatory, must be positive, and must strictly match self._handle.starttime
           to prevent PID reuse.
        4. observed_identity is mandatory and full tuple (boot_id, mount_id, cgroup_ino, nonce)
           must strictly match pinned identity (NORM-03).
        5. pid must appear in observed_cgroup_procs.
        """
        self._check_not_blocked("verify_admission")
        if self._state != SecureLaunchState.LAUNCH_REQUESTED:
            raise SecureLaunchTransitionError(
                f"verify_admission requires LAUNCH_REQUESTED state, current is '{self._state.value}'"
            )

        # 1. Process handle and liveness check
        if self._handle is None:
            self._fail_closed(
                SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                "Process handle missing during admission verification",
            )
            raise SecureLaunchError("Process handle missing during admission verification")

        if not self._handle.is_alive:
            self._fail_closed(
                SecureLaunchState.BLOCKED_UNADMITTED_CRASH,
                f"Worker PID {pid} died before admission verification (returncode={self._handle.returncode})",
            )
            raise PreAdmissionCrashError(
                f"Worker PID {pid} died prematurely before admission (NORM-04, NORM-05)"
            )

        # 2. Strict PID matching (PID reuse / handle mismatch prevention)
        if pid != self._handle.pid:
            self._fail_closed(
                SecureLaunchState.BLOCKED_WRONG_CGROUP,
                f"PID mismatch: handle PID {self._handle.pid} != admission PID {pid} (PID spoofing/reuse prevention)",
            )
            raise WrongCgroupError(
                f"PID mismatch: handle PID {self._handle.pid} != admission PID {pid}"
            )

        # 3. Strict starttime verification (PID reuse prevention)
        if starttime is None or not isinstance(starttime, int) or isinstance(starttime, bool) or starttime <= 0:
            self._fail_closed(
                SecureLaunchState.BLOCKED_IDENTITY_MISMATCH,
                f"Missing or invalid starttime in verify_admission: {starttime!r} (PID reuse prevention)",
            )
            raise CgroupIdentityMismatchError("Admission verification requires a valid, positive starttime")

        if self._handle.starttime is not None and starttime != self._handle.starttime:
            self._fail_closed(
                SecureLaunchState.BLOCKED_IDENTITY_MISMATCH,
                f"starttime mismatch (PID reuse detected): expected {self._handle.starttime}, observed {starttime}",
            )
            raise CgroupIdentityMismatchError(
                f"Process starttime mismatch: expected {self._handle.starttime}, observed {starttime} (PID reuse detected)"
            )

        # 4. Mandatory observed cgroup identity and full tuple matching (NORM-03)
        if observed_identity is None:
            self._fail_closed(
                SecureLaunchState.BLOCKED_IDENTITY_MISMATCH,
                "observed_identity cannot be None during admission verification (NORM-03)",
            )
            raise CgroupIdentityMismatchError("Admission verification requires observed cgroup identity (NORM-03)")

        if self._pinned_tuple is None:
            self._fail_closed(
                SecureLaunchState.BLOCKED_IDENTITY_MISMATCH,
                "Protocol lacks pinned cgroup identity tuple",
            )
            raise CgroupIdentityMismatchError("Protocol lacks pinned cgroup identity tuple")

        try:
            observed_tuple = _extract_cgroup_identity_tuple(observed_identity)
        except CgroupIdentityMismatchError as exc:
            self._fail_closed(SecureLaunchState.BLOCKED_IDENTITY_MISMATCH, str(exc))
            raise

        if observed_tuple != self._pinned_tuple:
            self._fail_closed(
                SecureLaunchState.BLOCKED_IDENTITY_MISMATCH,
                f"Cgroup identity tuple mismatch (NORM-03): pinned {self._pinned_tuple} vs observed {observed_tuple}",
            )
            raise CgroupIdentityMismatchError(
                f"Cgroup identity tuple mismatch (NORM-03): pinned {self._pinned_tuple} != observed {observed_tuple}"
            )

        # 5. Verify PID presence in cgroup.procs readback
        procs_str = [str(p).strip() for p in observed_cgroup_procs]
        if str(pid) not in procs_str:
            self._fail_closed(
                SecureLaunchState.BLOCKED_WRONG_CGROUP,
                f"PID {pid} not found in cgroup.procs: {procs_str}",
            )
            raise WrongCgroupError(f"PID {pid} admission readback verification failed")

        self._admitted_pid = pid
        self._transition(
            SecureLaunchState.ADMISSION_VERIFIED,
            details=f"admitted_pid={pid}, starttime={starttime}, identity_tuple={observed_tuple}",
        )

    def authorize_start(self) -> None:
        """Step 6: Authorize transmission of START / release of pre-exec barrier.

        Strict Fail-Closed Rules:
        1. START is authorized IF AND ONLY IF current state is ADMISSION_VERIFIED.
        2. Legacy/non-atomic backend (LegacyPopenLaunchBackend) is STRICTLY PROHIBITED
           from issuing START.
        3. Raw mapping inputs labeled UNTRUSTED_SYNTHETIC_INPUT CANNOT authorize START
           (forged truthy values and caller-supplied mappings fail closed).
        4. In protected flow (allow_synthetic_mode=False, default), require_durable_ledger=False
           CANNOT bypass durable verification: verified durable ledger receipt from trusted adapter is strictly required.
        5. In synthetic mode (allow_synthetic_mode=True), mock success is strictly confined
           to verified receipts from a trusted mock adapter.
        6. If release_barrier() raises an exception or returns False, the protocol
           locks in BLOCKED_PRE_ADMISSION_ERROR and START is NEVER authorized.
        """
        self._check_not_blocked("authorize_start")
        if self._state != SecureLaunchState.ADMISSION_VERIFIED:
            raise SecureLaunchTransitionError(
                f"Cannot authorize START: current state is '{self._state.value}', "
                f"must be ADMISSION_VERIFIED"
            )

        # 1. Enforce rejection of legacy/non-atomic backends
        if not getattr(self._backend, "is_authorized_for_start", False) or self._backend.mode == LaunchMode.LEGACY_POPEN:
            self._fail_closed(
                SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                f"Backend '{self._backend.mode.value}' is legacy/non-atomic and strictly prohibited from issuing START (A1-F-006: OPEN/BLOCKED)",
            )
            raise SecureLaunchError(
                f"START authorization rejected: backend '{self._backend.mode.value}' is legacy/non-atomic; "
                "START requires an explicitly authorized secure synthetic backend"
            )

        # 2. Reject UNTRUSTED_SYNTHETIC_INPUT mapping
        if self._durable_ledger_classification == DurableLedgerClassification.UNTRUSTED_SYNTHETIC_INPUT:
            self._fail_closed(
                SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                "START rejected: durable_ledger_proof is UNTRUSTED_SYNTHETIC_INPUT; "
                "untrusted caller-supplied mapping cannot verify durable ledger persistence (NORM-01)",
            )
            raise SecureLaunchError(
                "START authorization rejected: untrusted synthetic mapping cannot verify durable ledger persistence"
            )

        # 3. Protection-required flow enforcement (cannot be bypassed by require_durable_ledger=False or missing proof)
        if not self._allow_synthetic_mode:
            # Protected production flow: strictly requires verified non-synthetic durable ledger proof
            if (
                not self._durable_ledger_verified
                or self._durable_ledger_classification != DurableLedgerClassification.DURABLE_LEDGER_VERIFIED
            ):
                self._fail_closed(
                    SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                    "START rejected: protected flow strictly requires verified durable ledger proof from trusted adapter; "
                    "require_durable_ledger=False bypass attempt or unverified input rejected (NORM-01)",
                )
                raise SecureLaunchError(
                    "START authorization rejected: protected flow strictly requires verified durable ledger proof from trusted adapter"
                )
        else:
            # Synthetic mode: mock success is permitted ONLY when verified by trusted mock adapter
            if (
                not self._durable_ledger_verified
                or self._durable_ledger_classification not in (
                    DurableLedgerClassification.SYNTHETIC_MOCK_VERIFIED,
                    DurableLedgerClassification.DURABLE_LEDGER_VERIFIED,
                )
            ):
                self._fail_closed(
                    SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                    "START rejected in synthetic mode: durable ledger receipt was not verified by trusted mock adapter",
                )
                raise SecureLaunchError(
                    "START authorization rejected: synthetic mode requires verified receipt from trusted mock adapter"
                )

        if self._handle is not None and not self._handle.is_alive:
            self._fail_closed(
                SecureLaunchState.BLOCKED_UNADMITTED_CRASH,
                "Process died between admission verification and start authorization",
            )
            raise PreAdmissionCrashError("Process died before START token could be delivered")

        # Release barrier in backend with fail-closed exception & False check
        if self._handle is not None:
            try:
                barrier_ok = self._backend.release_barrier(self._handle)
            except Exception as exc:
                self._fail_closed(
                    SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                    f"Pre-exec barrier release raised exception: {exc}",
                )
                raise SecureLaunchError(f"Pre-exec barrier release failed with exception: {exc}") from exc

            if not barrier_ok:
                self._fail_closed(
                    SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                    "Pre-exec barrier release returned False; barrier could not be released",
                )
                raise SecureLaunchError("Pre-exec barrier release returned False; START aborted")

        self._transition(SecureLaunchState.START_AUTHORIZED, details="START authorized and transmitted")

    # --- Fail-Closed Handlers ---

    def _fail_closed(self, blocked_state: SecureLaunchState, error_msg: str) -> None:
        """Lock protocol in a fail-closed blocked state and abort process."""
        self._error_message = error_msg
        if self._handle is not None and self._handle.is_alive:
            try:
                self._backend.abort_launch(self._handle, reason=error_msg)
            except Exception:
                pass

        try:
            self._transition(blocked_state, details=error_msg)
        except SecureLaunchTransitionError:
            # Already blocked
            pass
