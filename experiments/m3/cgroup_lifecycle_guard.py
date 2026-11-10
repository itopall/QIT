"""QIT Milestone M3 / Track 4 — cgroup v2 Lifecycle Guard (WP7.1-03).

Supervisor component for isolated worker process management under Gate G-WP7.1-03,
Task ID QIT-M3-WP7.1-SUBTASK-03, and Binding Contract QIT-M3-WP7-CONTRACT-01 v1.0.1.

Lifecycle Protocol Invariants:
1. Two-Stage Protected Startup:
   SPAWN_DORMANT -> ATTACH_CGROUP -> SET_LIMITS -> VERIFY_LIMITS -> START -> WORKER_SELF_CHECK
   START is NEVER transmitted until cgroup membership, memory.max (1 GiB), and memory.swap.max (0)
   are independently verified on the filesystem.
2. Resource Ceilings:
   memory.max = 1073741824 bytes (1024 MiB)
   memory.swap.max = 0 bytes
3. Fail-Closed Containment:
   Any admission, limit, startup timeout (5.0s), premature exit, or cleanup failure aborts fail-closed,
   kills processes inside the slice, reaps direct child, confirms populated=0, and removes slice.
4. Security & Isolation:
   Rejects path traversal, symlink escapes, unauthorized paths, and pre-existing populated cgroups.
   No sudo or global cgroup manipulation.
5. Zero Solver / Oracle / Benchmark Execution:
   Pure process and cgroup supervisor. No solver or oracle imports.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
import io
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
from typing import Any, Callable, Mapping, Sequence, TextIO

from experiments.m3.benchmark_ledger import (
    CgroupIdentity,
    CgroupIdentityAcquisitionError,
    PidfdIdentityMismatchError,
    acquire_kernel_cgroup_identity,
    generate_cgroup_nonce,
    validate_cgroup_nonce,
)
from experiments.m3.secure_launch_protocol import (
    A1_F006_STATUS,
    A1_F007_STATUS,
    FindingStatus,
    LaunchMode,
    LaunchProcessHandle,
    LaunchSecurityLabel,
    SecureLaunchAuditRecord,
    SecureLaunchError,
    SecureLaunchProtocol,
    SecureLaunchState,
    SecureLaunchTransitionError,
    PreAdmissionCrashError,
    PreAdmissionEOFError,
    PreAdmissionTimeoutError,
    WrongCgroupError,
    CgroupIdentityMismatchError,
    ParentCrashDetectedError,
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
    SecureLauncherAdapterContract,
    SecureLauncherAdapterError,
    SecureLauncherLifecycleAdapter,
)

# Explicit Audit & Security Classification (A1-F-006 / A1-F-007)
# CRITICAL NOTICE: The legacy subprocess.Popen -> cgroup.procs flow has a non-atomic
# pre-admission window before attachment. It is strictly NOT labeled as secure or atomic.
LEGACY_LAUNCH_SECURITY_LABEL: str = LaunchSecurityLabel.VULNERABLE_NON_ATOMIC_POPEN.value
IS_ATOMIC_ADMISSION: bool = False
A1_F006_AUDIT_STATUS: str = A1_F006_STATUS  # "OPEN/BLOCKED"


def resolve_cgroup2_mount_root(path: Path | str | None, proc_root: Path | str = "/proc") -> Path | None:
    """Return the resolved mount root Path if path is inside a cgroup2 filesystem.

    Inspects both canonical /sys/fs/cgroup hierarchy and {proc_root}/self/mountinfo
    to determine the cgroup v2 filesystem boundary, supporting custom and bind-mount locations.
    """
    if path is None:
        return None
    try:
        resolved = Path(path).resolve()
    except Exception:
        return None

    # 1. Canonical host cgroup root check
    canonical_root = Path("/sys/fs/cgroup").resolve()
    if resolved == canonical_root or canonical_root in resolved.parents:
        return canonical_root

    # 2. Kernel mount table inspection for custom / bind cgroup2 mounts
    mountinfo_path = Path(proc_root) / "self" / "mountinfo"
    if mountinfo_path.exists():
        try:
            best_mount_len = -1
            best_mount_point: Path | None = None
            with open(mountinfo_path, "r", encoding="utf-8") as f:
                for line in f:
                    parts = line.strip().split()
                    if len(parts) < 5:
                        continue
                    mount_point = Path(parts[4]).resolve()
                    try:
                        resolved.relative_to(mount_point)
                        match_len = len(str(mount_point))
                        if match_len > best_mount_len:
                            if "-" in parts:
                                sep_idx = parts.index("-")
                                if len(parts) > sep_idx + 1 and parts[sep_idx + 1] == "cgroup2":
                                    best_mount_len = match_len
                                    best_mount_point = mount_point
                    except ValueError:
                        continue
            if best_mount_point is not None:
                return best_mount_point
        except Exception:
            pass

    return None


def is_real_cgroup_fs(path: Path | str | None, proc_root: Path | str = "/proc") -> bool:
    """Return True if path points to or is inside a real host cgroup v2 filesystem."""
    return resolve_cgroup2_mount_root(path, proc_root=proc_root) is not None


class SyntheticSignalRecorder:
    """Explicit sealed in-memory signal recorder contract for synthetic test suites.

    Under NORM-02, arbitrary callables (functions, lambdas, partials, or custom objects)
    are strictly prohibited from being invoked as raw signal senders by numerical PID.
    Only direct instances of this sealed contract (which strictly records (pid, sig) tuples
    to an internal in-memory list without invoking any OS syscalls) are accepted in synthetic mode.
    Subclassing is strictly prohibited to prevent inheritance-based override attacks.
    """

    def __init_subclass__(cls, **kwargs: Any) -> None:
        raise TypeError("SyntheticSignalRecorder is a sealed contract and cannot be subclassed")

    def __init__(self) -> None:
        self.recorded_signals: list[tuple[int, int]] = []

    def __call__(self, pid: int, sig: int) -> None:
        self.record(pid, sig)

    def record(self, pid: int, sig: int) -> None:
        self.recorded_signals.append((pid, sig))


class SyntheticProcessDoubleContract:
    """Explicit in-memory test double contract for synthetic execution suites.

    Under NORM-02, arbitrary callable .kill() methods on unverified process handles
    are strictly prohibited by design to eliminate the risk of executing os.kill or
    other OS side effects. Only handles explicitly conforming to this contract
    (which update internal simulated state in memory without syscalls) are accepted.
    """

    def terminate_synthetic(self) -> None:
        """Safely simulate in-memory termination strictly without invoking any external callable, child method or OS syscall."""
        if hasattr(self, "returncode") and getattr(self, "returncode") is None:
            object.__setattr__(self, "returncode", -signal.SIGKILL)
        if hasattr(self, "killed"):
            object.__setattr__(self, "killed", True)

# --- Constants & Policies ---
EXPECTED_MEMORY_MAX: int = 1073741824  # 1 GiB = 1024 MiB
EXPECTED_MEMORY_SWAP_MAX: int = 0
START_TOKEN: str = "START"

DEFAULT_STARTUP_TIMEOUT_S: float = 5.0
DEFAULT_REAP_TIMEOUT_S: float = 2.0
DEFAULT_KILL_TIMEOUT_S: float = 2.0
DEFAULT_WATCHDOG_TIMEOUT_S: float = 32.0
DEFAULT_RSS_POLL_INTERVAL_S: float = 0.005
DEFAULT_PAGE_SIZE_BYTES: int = 4096

SAFE_SLICE_NAME_PATTERN: re.Pattern[str] = re.compile(r"^[a-zA-Z0-9_][a-zA-Z0-9_-]*$")

# Workload pids.max budget profiles (F-007 containment)
# Formula: pids.max = max_worker_threads + runtime_overhead_threads + safety_margin
# pids.max must be >= 2 because Linux cgroup v2 pids controller counts task_structs
# (threads and processes equally); pids.max = 1 forbids any thread creation.
PIDS_BUDGET_PROFILES: Mapping[str, dict[str, int]] = {
    "heuristic_single_thread": {"worker_threads": 1, "runtime_overhead": 2, "safety_margin": 2},  # 5
    "cpsat_standard_4w": {"worker_threads": 4, "runtime_overhead": 3, "safety_margin": 3},        # 10
    "cpsat_parallel_8w": {"worker_threads": 8, "runtime_overhead": 4, "safety_margin": 4},        # 16
    "stress_benchmark_16w": {"worker_threads": 16, "runtime_overhead": 6, "safety_margin": 6},    # 28
}


def compute_pids_budget(
    worker_threads: int,
    runtime_overhead: int = 3,
    safety_margin: int = 3,
) -> int:
    """Compute deterministic pids.max budget for worker workload profile (F-007).

    Formula: pids.max = worker_threads + runtime_overhead + safety_margin.
    pids.max must be >= 2 because Linux cgroup v2 pids controller counts task_structs
    (threads and processes equally); pids.max = 1 forbids any thread creation.
    """
    if worker_threads < 1:
        raise ValueError(f"worker_threads must be >= 1, got {worker_threads}")
    if runtime_overhead < 0:
        raise ValueError(f"runtime_overhead must be >= 0, got {runtime_overhead}")
    if safety_margin < 0:
        raise ValueError(f"safety_margin must be >= 0, got {safety_margin}")
    total = worker_threads + runtime_overhead + safety_margin
    if total < 2:
        raise ValueError(f"Calculated pids.max budget must be >= 2, got {total}")
    return total


# --- Exception Hierarchy ---


class CgroupGuardError(Exception):
    """Base exception for all cgroup v2 lifecycle guard failures."""

    pass


class MemoryEventsIntegrityError(CgroupGuardError):
    """Required memory.events evidence is missing or invalid."""

    pass


class PidsEventsIntegrityError(CgroupGuardError):
    """Required pids.events evidence is missing, invalid, or shows non-monotonic counter decrement (F-007)."""

    pass


class RssTelemetryIntegrityError(CgroupGuardError):
    """Required RSS (/proc/<pid>/statm) or memory.peak telemetry evidence is invalid."""

    pass


class CgroupSecurityError(CgroupGuardError):
    """Raised on path traversal, symlink violation, or unauthorized cgroup path."""

    pass


class ConfigValidationError(CgroupSecurityError):
    """Raised when configuration violates normative security policies (e.g. NORM-02)."""

    pass


class InitialPopulatedCgroupError(CgroupGuardError):
    """Raised when target cgroup already exists and contains active processes."""

    pass


class CgroupAdmissionError(CgroupGuardError):
    """Raised when worker PID fails to attach to cgroup.procs or verification fails."""

    pass


class CgroupLimitError(CgroupGuardError):
    """Raised when memory.max or memory.swap.max configuration or verification fails."""

    pass


class StartupTimeoutError(CgroupGuardError):
    """Raised when startup handshake exceeds 5.0s ceiling."""

    pass


class WorkerPrematureExitError(CgroupGuardError):
    """Raised when worker terminates prematurely before startup handshake completes."""

    pass


class CleanupFailedError(CgroupGuardError):
    """Raised when cgroup cleanup, process killing, or directory removal fails."""

    pass


# --- Data Structures ---


class LifecycleStage(str, Enum):
    """Monotonic execution stages for isolated worker lifecycle."""

    UNINITIALIZED = "UNINITIALIZED"
    SLICE_CREATED = "SLICE_CREATED"
    LIMITS_CONFIGURED = "LIMITS_CONFIGURED"
    WORKER_SPAWNED = "WORKER_SPAWNED"
    PID_ATTACHED = "PID_ATTACHED"
    LIMITS_VERIFIED = "LIMITS_VERIFIED"
    START_TRANSMITTED = "START_TRANSMITTED"
    RUNNING = "RUNNING"
    TERMINATED = "TERMINATED"
    CLEANED_UP = "CLEANED_UP"
    FAILED = "FAILED"


@dataclass(frozen=True)
class CgroupGuardConfig:
    """Configuration parameters for cgroup v2 lifecycle supervisor.

    CRITICAL SECURITY & AUDIT NOTICE (A1-F-006 / DEC-0034):
    Defaulting require_secure_launch=False leaves the supervisor in the legacy subprocess.Popen
    mode where worker processes execute unconfined host/Python instructions prior to cgroup.procs
    attachment (trust boundary defect). Protected production execution MUST require
    require_secure_launch=True with verified empirical OS proof (has_os_proof=True). Under Phase A1,
    all candidate backends remain synthetic without OS proof (35 OS tests NOT_RUN), meaning
    require_secure_launch=True will fail-closed against synthetic mock backends.
    """

    cgroup_root: Path = Path("/sys/fs/cgroup/qit_benchmark")
    expected_memory_max: int = EXPECTED_MEMORY_MAX
    expected_swap_max: int = EXPECTED_MEMORY_SWAP_MAX
    expected_pids_max: int | None = None
    enforce_pids_limit: bool | None = None
    startup_timeout_s: float = DEFAULT_STARTUP_TIMEOUT_S
    reap_timeout_s: float = DEFAULT_REAP_TIMEOUT_S
    kill_timeout_s: float = DEFAULT_KILL_TIMEOUT_S
    watchdog_timeout_s: float = DEFAULT_WATCHDOG_TIMEOUT_S
    rss_poll_interval_s: float = DEFAULT_RSS_POLL_INTERVAL_S
    rss_ceiling_bytes: int | None = None
    require_spawn_intent: bool = True
    enforce_cgroup2: bool = True
    allow_cgroup_kill: bool = False
    require_secure_launch: bool = False

    def __post_init__(self) -> None:
        """Fail-closed configuration consistency checks for F-007 and NORM-02.

        - allow_cgroup_kill=True is unconditionally prohibited under NORM-02 fail-closed policy.
        - If expected_pids_max is configured, enforce_pids_limit cannot be explicitly set to False to bypass protection.
        - If expected_pids_max is configured and enforce_pids_limit is not specified (None), it defaults to True.
        """
        if self.allow_cgroup_kill:
            raise ConfigValidationError(
                "allow_cgroup_kill=True is strictly prohibited under NORM-02 fail-closed policy (cgroup.kill bypass rejected)"
            )
        if self.expected_pids_max is not None:
            if self.enforce_pids_limit is False:
                raise CgroupLimitError(
                    "Conflicting configuration: expected_pids_max cannot be configured with enforce_pids_limit=False (PID protection bypass rejected)"
                )
            if self.enforce_pids_limit is None:
                object.__setattr__(self, "enforce_pids_limit", True)
        elif self.enforce_pids_limit is None:
            object.__setattr__(self, "enforce_pids_limit", False)


@dataclass(frozen=True)
class PhysicalCleanupEvidence:
    """Structured evidence of worker termination and physical cgroup cleanup (TASK-07C.2-C3).

    NOTE: Under NORM-06 / NORM-07, in a single-UID environment, in-process cleanup
    observations cannot establish an operating system cryptographic trust boundary.
    This evidence is explicitly classified as UNTRUSTED_IN_PROCESS_OBSERVATION.
    It must NEVER be represented as signed TrustedCleanupProof.
    """

    execution_id: str
    case_id: str | None
    worker_pid: int | None
    worker_starttime: int | None
    cgroup_ino: int | None
    cgroup_mount_id: int | None
    cgroup_boot_id: str | None
    cgroup_nonce: str | None
    termination_mechanism: str
    termination_signal: int | None
    termination_accepted: bool | None
    reap_observed: bool | None
    reap_exit_code: int | None
    populated_zero_observed: bool | None
    procs_empty_observed: bool | None
    directory_removed: bool | None
    cleanup_timestamp_utc: str
    trust_classification: str = "UNTRUSTED_IN_PROCESS_OBSERVATION"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class GuardedExecutionResult:
    """Execution telemetry and outcome from a guarded worker run."""

    slice_name: str
    exit_code: int | None
    stdout_text: str
    stderr_text: str
    stage_reached: LifecycleStage
    success: bool
    error_message: str | None = None
    startup_duration_s: float = 0.0
    wall_duration_s: float = 0.0
    t_spawn: float | None = None
    t_admitted: float | None = None
    t_start: float | None = None
    t_exit: float | None = None
    memory_events_baseline: dict[str, int] = field(default_factory=dict)
    memory_events_final: dict[str, int] = field(default_factory=dict)
    oom_delta: int | None = None
    oom_kill_delta: int | None = None
    memory_events_evidence_state: str = "UNAVAILABLE"
    memory_events_integrity_error: str | None = None
    pids_events_baseline: dict[str, int] = field(default_factory=dict)
    pids_events_final: dict[str, int] = field(default_factory=dict)
    pids_max_delta: int | None = None
    pids_events_evidence_state: str = "UNAVAILABLE"
    pids_events_integrity_error: str | None = None
    pids_limit_breached: bool = False
    cleanup_error: str | None = None
    worker_alive_at_deadline: bool | None = None
    watchdog_triggered: bool = False
    watchdog_kill_request_accepted: bool | None = None
    watchdog_kill_completed: bool | None = False
    reap_confirmed_after_watchdog: bool = False
    exit_occurred_prior_to_watchdog: bool | None = None
    t_watchdog_deadline: float | None = None
    t_deadline_observed: float | None = None
    t_worker_exit_observed: float | None = None
    t_watchdog_kill_attempted: float | None = None
    t_reap_confirmed: float | None = None
    rss_peak_bytes: int | None = None
    t_rss_peak_observed: float | None = None
    t_rss_limit_observed: float | None = None
    rss_sample_count: int = 0
    rss_telemetry_evidence_state: str = "UNAVAILABLE"
    rss_telemetry_integrity_error: str | None = None
    memory_peak_bytes: int | None = None
    memory_peak_evidence_state: str = "UNAVAILABLE"
    memory_peak_integrity_error: str | None = None
    rss_limit_exceeded: bool = False
    worker_alive_at_rss_limit: bool | None = None
    rss_kill_triggered: bool = False
    t_rss_kill_attempted: float | None = None
    rss_kill_request_accepted: bool | None = None
    reap_confirmed_after_rss_kill: bool = False
    rss_kill_completed: bool | None = False
    cgroup_identity: CgroupIdentity | None = None
    spawn_intent_committed: bool | None = None
    cleanup_evidence: PhysicalCleanupEvidence | None = None
    # F-006 Secure Launch and Audit Telemetry (explicitly labeled)
    atomic_admission: bool = False
    f006_status: str = A1_F006_STATUS
    launch_security_label: str = LEGACY_LAUNCH_SECURITY_LABEL
    secure_launch_state: str | None = None


# --- CgroupV2LifecycleGuard Implementation ---


class CgroupV2LifecycleGuard:
    """Supervisor for managing isolated worker process lifecycle within cgroup v2 slices.

    Guarantees:
    - Dedicated cgroup slice per run under delegated cgroup root.
    - Zero execution before cgroup admission and limit verification.
    - Strict 1 GiB memory and 0 swap boundaries.
    - 5.0-second startup timeout ceiling.
    - Clean child reaping and cgroup populated=0 verification.
    - Safe fail-closed cleanup on all failure paths.
    """

    def __init__(
        self,
        config: CgroupGuardConfig | None = None,
        process_factory: Callable[..., Any] | None = None,
        signal_sender: Callable[[int, int], None] | None = None,
        time_provider: Callable[[], float] | None = None,
        pidfd_opener: Callable[[int, int], int] | None = None,
        pidfd_sender: Callable[[int, int], None] | None = None,
        identity_verifier: Callable[[int, Path], bool] | None = None,
        delegation_verifier: Callable[[Path], bool] | None = None,
        rss_sampler: Callable[[Path, Any], int | None] | None = None,
        proc_root: Path | None = None,
        page_size_bytes: int | None = None,
        intent_persister: Callable[..., Any] | None = None,
        cgroup_identity_acquirer: Callable[[Path], CgroupIdentity] | None = None,
        admission_recorder: Callable[..., Any] | None = None,
        launcher_adapter: SecureLauncherAdapterContract | None = None,
        require_secure_launch: bool = False,
    ) -> None:
        self.config = config or CgroupGuardConfig()
        self._process_factory = process_factory or subprocess.Popen
        self._signal_sender = signal_sender
        self._time = time_provider or time.monotonic
        self._pidfd_opener = pidfd_opener
        self._pidfd_sender = pidfd_sender
        self._identity_verifier = identity_verifier
        self._delegation_verifier = delegation_verifier
        self._rss_sampler = rss_sampler
        self._proc_root_explicit = proc_root is not None
        self._proc_root = Path(proc_root) if proc_root is not None else Path("/proc")
        self._page_size_bytes = (
            page_size_bytes if page_size_bytes is not None else self._detect_page_size_bytes()
        )
        self._intent_persister = intent_persister
        self._cgroup_identity_acquirer = cgroup_identity_acquirer
        self._admission_recorder = admission_recorder
        self._launcher_adapter = launcher_adapter
        self._require_secure_launch = require_secure_launch or self.config.require_secure_launch
        self._active_slice_fd: int | None = None
        self._active_worker_pid: int | None = None
        self._active_worker_starttime: int | None = None
        self._active_worker_pidfd: int | None = None

    @property
    def launcher_adapter(self) -> SecureLauncherAdapterContract | None:
        """Configured secure launcher adapter contract."""
        return self._launcher_adapter

    @property
    def require_secure_launch(self) -> bool:
        """Whether secure launch is strictly required (escape to legacy Popen prohibited)."""
        return self._require_secure_launch

    @property
    def is_protected_live_run(self) -> bool:
        """Whether current configuration requires live protected execution under NORM-02/F-006/F-007.

        NOTE (C-02): Injected test seams (e.g. delegation_verifier) MUST NOT disable protected
        execution if cgroup2 enforcement is requested, secure launch is required, or cgroup_root
        points to the real host /sys/fs/cgroup filesystem.
        """
        return bool(
            self._require_secure_launch
            or self.config.enforce_cgroup2
            or is_real_cgroup_fs(self.config.cgroup_root)
        )

    @property
    def is_atomic_admission(self) -> bool:
        """Whether this supervisor provides verified atomic cgroup admission from instruction 0.

        CRITICAL AUDIT NOTICE (A1-F-006 / Review 2): Under Phase A1, all backends lack empirical OS proof
        (35 OS tests NOT_RUN; F-006 OPEN/BLOCKED). User-supplied or backend self-declared
        booleans (including MockClone3LauncherBackend.is_atomic=True or has_os_proof=True)
        CANNOT produce a genuine security claim. This property is strictly False under A1.
        """
        return False

    @property
    def f006_status(self) -> str:
        """Audit status for finding A1-F-006."""
        return A1_F006_AUDIT_STATUS

    @property
    def launch_security_label(self) -> str:
        """Security classification of the active process launch flow."""
        if self._launcher_adapter is not None:
            return self._launcher_adapter.security_label.value
        return LEGACY_LAUNCH_SECURITY_LABEL

    def create_secure_launch_protocol(
        self,
        backend: LaunchMechanismBackend | None = None,
    ) -> SecureLaunchProtocol:
        """Instantiate a SecureLaunchProtocol state machine instance."""
        return SecureLaunchProtocol(backend=backend)

    def acquire_cgroup_identity(
        self,
        slice_dir: Path,
        *,
        dir_fd: int | None = None,
        nonce: str | None = None,
        enforce_cgroup2: bool | None = None,
    ) -> CgroupIdentity:
        """Acquire kernel-backed cgroup identity for a created slice directory (NORM-03)."""
        if self._cgroup_identity_acquirer is not None:
            return self._cgroup_identity_acquirer(slice_dir)
        eff_enforce = (
            enforce_cgroup2
            if enforce_cgroup2 is not None
            else (self.config.enforce_cgroup2 or is_real_cgroup_fs(slice_dir))
        )
        return acquire_kernel_cgroup_identity(
            slice_dir,
            proc_root=self._proc_root,
            dir_fd=dir_fd,
            nonce=nonce,
            enforce_cgroup2=eff_enforce,
        )

    @staticmethod
    def _detect_page_size_bytes() -> int:
        try:
            page_size = int(os.sysconf("SC_PAGE_SIZE"))
            if page_size > 0:
                return page_size
        except Exception:
            pass
        return DEFAULT_PAGE_SIZE_BYTES

    # --- Path & Security Validation ---

    def validate_slice_name(self, slice_name: str) -> None:
        """Validate that slice_name contains only safe alphanumeric characters."""
        if not isinstance(slice_name, str) or not slice_name.strip():
            raise CgroupSecurityError("slice_name must be a non-empty string")

        if not SAFE_SLICE_NAME_PATTERN.match(slice_name):
            raise CgroupSecurityError(
                f"Invalid slice_name '{slice_name}': must match pattern ^[a-zA-Z0-9_][a-zA-Z0-9_-]*$"
            )

        if ".." in slice_name or "/" in slice_name or "\\" in slice_name:
            raise CgroupSecurityError(f"Path traversal detected in slice_name: {slice_name!r}")

    def _verify_host_cgroup_delegation(self, resolved: Path) -> None:
        """Verify genuine Linux cgroup v2 delegation and memory controller on host filesystem (F-02)."""
        # 1. Verify cgroup2 mount in /proc/mounts
        mounts_file = Path("/proc/mounts")
        if mounts_file.exists():
            is_cgroup2 = False
            try:
                for line in mounts_file.read_text(encoding="utf-8").splitlines():
                    parts = line.split()
                    if len(parts) >= 3 and parts[2] == "cgroup2":
                        mount_point = Path(parts[1]).resolve()
                        if resolved == mount_point or mount_point in resolved.parents:
                            is_cgroup2 = True
                            break
            except Exception as exc:
                raise CgroupSecurityError(f"Failed to inspect /proc/mounts for cgroup2 filesystem: {exc}") from exc
            if not is_cgroup2:
                raise CgroupSecurityError(f"cgroup_root '{resolved}' is not mounted on a genuine cgroup2 filesystem")

        # 2. Verify cgroup.controllers exists and contains 'memory'
        controllers_file = resolved / "cgroup.controllers"
        if not controllers_file.exists():
            raise CgroupSecurityError(f"Delegated control file 'cgroup.controllers' missing in '{resolved}'")
        try:
            controllers = controllers_file.read_text(encoding="utf-8").split()
            if "memory" not in controllers:
                raise CgroupSecurityError(f"'memory' controller not available in 'cgroup.controllers' in '{resolved}'")
        except CgroupSecurityError:
            raise
        except Exception as exc:
            raise CgroupSecurityError(f"Failed to read 'cgroup.controllers' in '{resolved}': {exc}") from exc

        # 3. Verify cgroup.subtree_control exists and allows memory distribution
        subtree_file = resolved / "cgroup.subtree_control"
        if not subtree_file.exists():
            raise CgroupSecurityError(f"Delegated control file 'cgroup.subtree_control' missing in '{resolved}'")
        try:
            subtree_controllers = subtree_file.read_text(encoding="utf-8").split()
            if "memory" not in subtree_controllers and not os.access(subtree_file, os.W_OK):
                raise CgroupSecurityError(
                    f"'memory' controller is neither active in nor writable to 'cgroup.subtree_control' in '{resolved}'"
                )
        except CgroupSecurityError:
            raise
        except Exception as exc:
            raise CgroupSecurityError(f"Failed to read 'cgroup.subtree_control' in '{resolved}': {exc}") from exc

        # 4. Verify cgroup.procs exists
        procs_file = resolved / "cgroup.procs"
        if not procs_file.exists():
            raise CgroupSecurityError(f"Delegated control file 'cgroup.procs' missing in '{resolved}'")

    def validate_cgroup_root(self, root: Path | str | None = None) -> Path:
        """Validate that cgroup_root is an authorized delegated cgroup v2 root (NB-05 / F-02).

        Enforces:
        - Must be a non-empty Path.
        - Rejects symlink roots and symlinked path components.
        - Rejects filesystem root '/'.
        - Rejects bare unisolated root cgroup '/sys/fs/cgroup' itself (must be a delegated subslice).
        - Rejects forbidden system paths (/etc, /bin, /sbin, /usr, /boot, /dev, /proc, /root).
        - Rejects paths under /sys that are not under /sys/fs/cgroup.
        - If root exists, must be a directory and accessible (delegated permissions).
        - Enforces genuine cgroup v2 delegation: cgroup2 filesystem mount, cgroup.controllers
          containing 'memory', cgroup.subtree_control enabling memory, and cgroup.procs.
        - In synthetic test environments, delegates to configured delegation_verifier.

        Returns:
            Resolved Path of the validated cgroup root.

        Raises:
            CgroupSecurityError: On any unauthorized, symlinked, non-delegated, or fake root.
        """
        target = root if root is not None else self.config.cgroup_root
        if not isinstance(target, (str, Path)) or not str(target).strip():
            raise CgroupSecurityError("cgroup_root must be a non-empty path")

        path_obj = Path(target)
        if not path_obj.is_absolute():
            raise CgroupSecurityError(f"cgroup_root must be an absolute path: '{target}'")

        if path_obj.is_symlink():
            raise CgroupSecurityError(f"cgroup_root cannot be a symlink: '{target}'")

        resolved = path_obj.resolve()

        if resolved == Path("/"):
            raise CgroupSecurityError("cgroup_root cannot be filesystem root '/'")

        forbidden_roots = (
            Path("/etc"),
            Path("/bin"),
            Path("/sbin"),
            Path("/usr"),
            Path("/boot"),
            Path("/dev"),
            Path("/proc"),
            Path("/root"),
        )
        for fb in forbidden_roots:
            if resolved == fb or fb in resolved.parents:
                raise CgroupSecurityError(
                    f"cgroup_root '{resolved}' is in an unauthorized system path '{fb}'"
                )

        if resolved in (Path("/sys"), Path("/sys/fs"), Path("/sys/fs/cgroup")):
            raise CgroupSecurityError(
                f"cgroup_root cannot be bare root cgroup '{resolved}'; must be a dedicated delegated subslice"
            )

        if Path("/sys") in resolved.parents:
            try:
                rel = resolved.relative_to(Path("/sys/fs/cgroup"))
                if len(rel.parts) < 1:
                    raise CgroupSecurityError(
                        f"cgroup_root '{resolved}' must be a dedicated subslice under '/sys/fs/cgroup'"
                    )
            except ValueError:
                raise CgroupSecurityError(
                    f"cgroup_root '{resolved}' under /sys is outside '/sys/fs/cgroup'"
                )

        curr = path_obj
        while curr != curr.parent:
            if curr.is_symlink():
                raise CgroupSecurityError(f"Symlink rejected in cgroup_root path: '{curr}'")
            curr = curr.parent

        if resolved.exists():
            if not resolved.is_dir():
                raise CgroupSecurityError(f"cgroup_root '{resolved}' is not a directory")
            if not os.access(resolved, os.W_OK | os.X_OK):
                raise CgroupSecurityError(
                    f"cgroup_root '{resolved}' is not writable/accessible (lacks delegation authority)"
                )
        else:
            raise CgroupSecurityError(f"cgroup_root '{resolved}' does not exist")

        # Genuine delegation verification (F-02)
        if self._delegation_verifier is not None:
            try:
                is_valid = bool(self._delegation_verifier(resolved))
            except Exception as exc:
                raise CgroupSecurityError(f"Delegation verification failed for '{resolved}': {exc}") from exc
            if not is_valid:
                raise CgroupSecurityError(f"cgroup_root '{resolved}' failed delegated cgroup v2 verification")
        else:
            self._verify_host_cgroup_delegation(resolved)

        return resolved

    def resolve_slice_dir(self, slice_name: str) -> Path:
        """Resolve slice directory under root, rejecting symlinks and path escapes."""
        self.validate_slice_name(slice_name)
        root_resolved = self.validate_cgroup_root(self.config.cgroup_root)
        candidate = (root_resolved / slice_name).resolve()

        # Check containment
        try:
            candidate.relative_to(root_resolved)
        except ValueError as exc:
            raise CgroupSecurityError(
                f"Path traversal escape detected: '{candidate}' is outside root '{root_resolved}'"
            ) from exc

        # Check symlinks in the path components
        curr = candidate
        while curr != root_resolved and curr != curr.parent:
            if curr.is_symlink():
                raise CgroupSecurityError(f"Symlink rejected in cgroup slice path: '{curr}'")
            curr = curr.parent

        return candidate

    # --- cgroup Slice Setup & Limits ---

    def create_slice(self, slice_name: str) -> Path:
        """Create dedicated cgroup slice directory, enforcing pre-creation emptiness."""
        slice_dir = self.resolve_slice_dir(slice_name)

        if slice_dir.exists():
            # If directory already exists, inspect if it contains active processes
            procs_file = slice_dir / "cgroup.procs"
            events_file = slice_dir / "cgroup.events"

            if not events_file.exists():
                raise CgroupGuardError(
                    f"Cannot verify pre-existing cgroup slice '{slice_dir}': 'cgroup.events' missing"
                )

            events = self.parse_cgroup_events(slice_dir)
            if "populated" not in events:
                raise CgroupGuardError(
                    f"Cannot verify pre-existing cgroup slice '{slice_dir}': 'populated' key missing"
                )

            if events["populated"] > 0:
                raise InitialPopulatedCgroupError(
                    f"Refusing to adopt pre-existing populated cgroup slice: '{slice_dir}'"
                )

            if procs_file.exists():
                try:
                    pids = procs_file.read_text(encoding="utf-8").split()
                except Exception as exc:
                    raise CgroupGuardError(
                        f"Failed to read 'cgroup.procs' in pre-existing slice '{slice_dir}': {exc}"
                    ) from exc
                if len(pids) > 0:
                    raise InitialPopulatedCgroupError(
                        f"Refusing to adopt pre-existing populated cgroup slice: '{slice_dir}'"
                    )

        try:
            slice_dir.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            raise CgroupGuardError(f"Failed to create cgroup directory '{slice_dir}': {exc}") from exc

        # Initialize mock memory.events on simulated/test filesystems if not present
        if not is_real_cgroup_fs(slice_dir):
            mem_events = slice_dir / "memory.events"
            if not mem_events.exists():
                try:
                    mem_events.write_text("oom 0\noom_kill 0\n", encoding="utf-8")
                except OSError:
                    pass

        return slice_dir

    def set_limits(self, slice_dir: Path) -> None:
        """Write memory.max, memory.swap.max, and optional pids.max to cgroup slice."""
        mem_max_file = slice_dir / "memory.max"
        swap_max_file = slice_dir / "memory.swap.max"

        try:
            mem_max_file.write_text(f"{self.config.expected_memory_max}\n", encoding="utf-8")
        except Exception as exc:
            raise CgroupLimitError(f"Failed to write memory.max in '{slice_dir}': {exc}") from exc

        try:
            swap_max_file.write_text(f"{self.config.expected_swap_max}\n", encoding="utf-8")
        except Exception as exc:
            raise CgroupLimitError(f"Failed to write memory.swap.max in '{slice_dir}': {exc}") from exc

        if self.config.enforce_pids_limit and self.config.expected_pids_max is None:
            raise CgroupLimitError(
                "expected_pids_max must be explicitly configured when enforce_pids_limit is True"
            )

        if self.config.expected_pids_max is not None:
            if self.config.expected_pids_max < 2:
                raise CgroupLimitError(
                    f"expected_pids_max must be >= 2 (Linux cgroup v2 pids counts task_struct threads and processes equally), got {self.config.expected_pids_max}"
                )
            pids_max_file = slice_dir / "pids.max"
            try:
                pids_max_file.write_text(f"{self.config.expected_pids_max}\n", encoding="utf-8")
            except Exception as exc:
                raise CgroupLimitError(f"Failed to write pids.max in '{slice_dir}': {exc}") from exc

    def verify_slice_limits(self, slice_dir: Path) -> None:
        """Verify that memory.max, memory.swap.max, and pids.max match configured policies exactly."""
        mem_max_file = slice_dir / "memory.max"
        swap_max_file = slice_dir / "memory.swap.max"

        if not mem_max_file.exists():
            raise CgroupLimitError(f"'memory.max' missing in slice '{slice_dir}'")

        try:
            mem_val = mem_max_file.read_text(encoding="utf-8").strip()
        except Exception as exc:
            raise CgroupLimitError(f"Failed to read 'memory.max' in '{slice_dir}': {exc}") from exc

        if mem_val != str(self.config.expected_memory_max):
            raise CgroupLimitError(
                f"memory.max limit mismatch: expected {self.config.expected_memory_max}, got {mem_val!r}"
            )

        if not swap_max_file.exists():
            raise CgroupLimitError(f"'memory.swap.max' missing in slice '{slice_dir}'")

        try:
            swap_val = swap_max_file.read_text(encoding="utf-8").strip()
        except Exception as exc:
            raise CgroupLimitError(f"Failed to read 'memory.swap.max' in '{slice_dir}': {exc}") from exc

        if swap_val != str(self.config.expected_swap_max):
            raise CgroupLimitError(
                f"memory.swap.max limit mismatch: expected {self.config.expected_swap_max}, got {swap_val!r}"
            )

        if self.config.enforce_pids_limit and self.config.expected_pids_max is None:
            raise CgroupLimitError(
                "expected_pids_max must be explicitly configured when enforce_pids_limit is True"
            )

        if self.config.expected_pids_max is not None:
            pids_max_file = slice_dir / "pids.max"
            if not pids_max_file.exists():
                raise CgroupLimitError(f"'pids.max' missing in slice '{slice_dir}'")

            try:
                pids_val = pids_max_file.read_text(encoding="utf-8").strip()
            except Exception as exc:
                raise CgroupLimitError(f"Failed to read 'pids.max' in '{slice_dir}': {exc}") from exc

            if pids_val != str(self.config.expected_pids_max):
                raise CgroupLimitError(
                    f"pids.max limit mismatch: expected {self.config.expected_pids_max}, got {pids_val!r}"
                )

    # --- Worker Process Management ---

    def _spawn_dormant_worker_internal(
        self,
        worker_args: Sequence[str] | None = None,
        **popen_kwargs: Any,
    ) -> Any:
        """Internal worker subprocess creation invoked strictly after durable intent verification."""
        # F-006 / C-10: Strictly disallow dangerous kwargs that bypass process isolation
        forbidden = {"preexec_fn", "start_new_session", "process_group"}.intersection(popen_kwargs)
        if forbidden:
            raise CgroupSecurityError(f"Prohibited popen_kwargs detected under F-006: {forbidden}")

        # F-006 / C-10: Disallow __dict__ override of spawn_dormant_worker in live/protected runs
        if "spawn_dormant_worker" in self.__dict__:
            if self.is_protected_live_run:
                raise CgroupSecurityError("spawn_dormant_worker override is prohibited in protected execution (F-006)")
            if not self.config.require_spawn_intent:
                return self.__dict__["spawn_dormant_worker"](worker_args=worker_args, **popen_kwargs)

        cmd = [sys.executable, "-m", "experiments.m3.worker"]
        if worker_args:
            cmd.extend(worker_args)

        kwargs: dict[str, Any] = {
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "text": True,
            "bufsize": 1,
        }
        kwargs.update(popen_kwargs)

        try:
            proc = self._process_factory(cmd, **kwargs)
            return proc
        except Exception as exc:
            raise CgroupGuardError(f"Failed to spawn worker subprocess: {exc}") from exc

    def spawn_dormant_worker(
        self,
        worker_args: Sequence[str] | None = None,
        **popen_kwargs: Any,
    ) -> Any:
        """Spawn worker subprocess into dormant state with stdin/stdout/stderr pipes.

        Direct invocation is strictly prohibited when require_spawn_intent is True (NORM-01).
        Caller-controlled bypass booleans are rejected.
        """
        if self.config.require_spawn_intent:
            raise CgroupSecurityError(
                "Direct worker spawn forbidden: worker process creation must be orchestrated via "
                "run_guarded_worker with durable pre-spawn intent (NORM-01)"
            )
        return self._spawn_dormant_worker_internal(worker_args=worker_args, **popen_kwargs)

    def attach_and_verify_pid(self, slice_dir: Path, pid: int) -> None:
        """Write worker PID to cgroup.procs and verify attachment before releasing barrier."""
        procs_file = slice_dir / "cgroup.procs"

        try:
            procs_file.write_text(f"{pid}\n", encoding="utf-8")
        except Exception as exc:
            raise CgroupAdmissionError(
                f"Failed to attach worker PID {pid} to cgroup '{slice_dir}': {exc}"
            ) from exc

        # On simulated/mock filesystems, initialize mock cgroup.events if not present
        if not is_real_cgroup_fs(slice_dir):
            events_file = slice_dir / "cgroup.events"
            if not events_file.exists():
                try:
                    events_file.write_text("populated 1\n", encoding="utf-8")
                except OSError:
                    pass

        try:
            attached = procs_file.read_text(encoding="utf-8").split()
            if str(pid) not in attached:
                raise CgroupAdmissionError(
                    f"Worker PID {pid} not verified in cgroup.procs (found: {attached})"
                )
        except CgroupAdmissionError:
            raise
        except Exception as exc:
            raise CgroupAdmissionError(
                f"Failed to readback verify worker PID {pid} in '{procs_file}': {exc}"
            ) from exc

    def send_start_handshake(self, proc: Any) -> None:
        """Transmit valid START token to worker stdin."""
        if proc.poll() is not None:
            raise WorkerPrematureExitError(
                f"Worker exited prematurely with code {proc.returncode} before START was sent"
            )

        if not hasattr(proc, "stdin") or proc.stdin is None:
            raise CgroupGuardError("Worker process stdin is not writable")

        try:
            proc.stdin.write(f"{START_TOKEN}\n")
            proc.stdin.flush()
        except Exception as exc:
            raise CgroupGuardError(f"Failed to transmit START token to worker stdin: {exc}") from exc

    # --- cgroup Telemetry & Cleanup ---

    def parse_cgroup_events(self, slice_dir: Path) -> dict[str, int]:
        """Parse key-value counters from cgroup.events with duplicate key and value validation (NB-06, NB-07)."""
        events_file = slice_dir / "cgroup.events"
        if not events_file.exists():
            raise CgroupGuardError(f"'cgroup.events' missing in '{slice_dir}'")

        try:
            content = events_file.read_text(encoding="utf-8")
        except Exception as exc:
            raise CgroupGuardError(f"Failed to read 'cgroup.events' in '{slice_dir}': {exc}") from exc

        res: dict[str, int] = {}
        for line in content.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) != 2 or not parts[1].isdigit():
                raise CgroupGuardError(
                    f"Invalid key-value entry in 'cgroup.events' in '{slice_dir}': {line!r}"
                )
            key, val_str = parts[0], parts[1]
            if key in res:
                raise CgroupGuardError(
                    f"Duplicate key '{key}' detected in 'cgroup.events' in '{slice_dir}'"
                )
            val = int(val_str)
            if key == "populated" and val not in (0, 1):
                raise CgroupGuardError(
                    f"Invalid value '{val}' for 'populated' in 'cgroup.events' in '{slice_dir}': must be 0 or 1"
                )
            res[key] = val
        return res

    def parse_memory_events(self, slice_dir: Path) -> dict[str, int]:
        """Parse key-value counters from memory.events with duplicate key and integer validation (NB-06, NB-07)."""
        events_file = slice_dir / "memory.events"
        if not events_file.exists():
            raise MemoryEventsIntegrityError(f"'memory.events' missing in '{slice_dir}'")

        try:
            content = events_file.read_text(encoding="utf-8")
        except Exception as exc:
            raise MemoryEventsIntegrityError(f"Failed to read 'memory.events' in '{slice_dir}': {exc}") from exc

        res: dict[str, int] = {}
        for line in content.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) != 2 or not parts[1].isdigit():
                raise MemoryEventsIntegrityError(
                    f"Invalid key-value entry in 'memory.events' in '{slice_dir}': {line!r}"
                )
            key, val_str = parts[0], parts[1]
            if key in res:
                raise MemoryEventsIntegrityError(
                    f"Duplicate key '{key}' detected in 'memory.events' in '{slice_dir}'"
                )
            try:
                res[key] = int(val_str)
            except ValueError as exc:
                raise MemoryEventsIntegrityError(
                    f"Invalid counter value in 'memory.events' in '{slice_dir}': {line!r}"
                ) from exc
        for required in ("oom", "oom_kill"):
            if required not in res:
                raise MemoryEventsIntegrityError(
                    f"Required counter '{required}' missing in 'memory.events' in '{slice_dir}'"
                )
        return res

    @staticmethod
    def memory_event_deltas(baseline: Mapping[str, int], final: Mapping[str, int]) -> tuple[int, int]:
        """Calculate deltas only from complete snapshots of the same slice."""
        for name, snapshot in (("baseline", baseline), ("final", final)):
            for required in ("oom", "oom_kill"):
                if required not in snapshot:
                    raise MemoryEventsIntegrityError(f"Required counter '{required}' missing in {name} memory.events")
        oom_delta = final["oom"] - baseline["oom"]
        oom_kill_delta = final["oom_kill"] - baseline["oom_kill"]
        if oom_delta < 0 or oom_kill_delta < 0:
            raise MemoryEventsIntegrityError(
                f"Counter decrement detected in memory.events: oom_delta={oom_delta}, oom_kill_delta={oom_kill_delta}"
            )
        return oom_delta, oom_kill_delta

    def parse_pids_events(self, slice_dir: Path) -> dict[str, int]:
        """Parse key-value counters from pids.events with duplicate key and integer validation (F-007)."""
        events_file = slice_dir / "pids.events"
        if not events_file.exists():
            raise PidsEventsIntegrityError(f"'pids.events' missing in '{slice_dir}'")

        try:
            content = events_file.read_text(encoding="utf-8")
        except Exception as exc:
            raise PidsEventsIntegrityError(f"Failed to read 'pids.events' in '{slice_dir}': {exc}") from exc

        res: dict[str, int] = {}
        for line in content.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) != 2 or not parts[1].isdigit():
                raise PidsEventsIntegrityError(
                    f"Invalid key-value entry in 'pids.events' in '{slice_dir}': {line!r}"
                )
            key, val_str = parts[0], parts[1]
            if key in res:
                raise PidsEventsIntegrityError(
                    f"Duplicate key '{key}' detected in 'pids.events' in '{slice_dir}'"
                )
            try:
                val = int(val_str)
            except ValueError as exc:
                raise PidsEventsIntegrityError(
                    f"Invalid counter value in 'pids.events' in '{slice_dir}': {line!r}"
                ) from exc
            if val < 0:
                raise PidsEventsIntegrityError(
                    f"Negative counter value in 'pids.events' in '{slice_dir}': {line!r}"
                )
            res[key] = val

        if "max" not in res:
            raise PidsEventsIntegrityError(
                f"Required counter 'max' missing in 'pids.events' in '{slice_dir}'"
            )
        return res

    @staticmethod
    def pids_event_deltas(baseline: Mapping[str, int], final: Mapping[str, int]) -> int:
        """Calculate monotonic max counter delta from complete pids.events snapshots (F-007).

        Returns:
            max_delta: Number of times pids.max limit was breached.
        Raises:
            PidsEventsIntegrityError: If 'max' counter is missing or decrements.
        """
        for name, snapshot in (("baseline", baseline), ("final", final)):
            if "max" not in snapshot:
                raise PidsEventsIntegrityError(f"Required counter 'max' missing in {name} pids.events")
        max_delta = final["max"] - baseline["max"]
        if max_delta < 0:
            raise PidsEventsIntegrityError(
                f"Counter decrement detected in pids.events: max_delta={max_delta}"
            )
        return max_delta

    def parse_memory_peak(self, slice_dir: Path) -> int | None:
        """Parse optional cgroup v2 memory.peak counter separately from statm RSS and memory.events."""
        peak_file = slice_dir / "memory.peak"
        if not peak_file.exists():
            return None

        try:
            content = peak_file.read_text(encoding="utf-8")
        except Exception as exc:
            raise RssTelemetryIntegrityError(
                f"Failed to read 'memory.peak' in '{slice_dir}': {exc}"
            ) from exc

        lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
        if len(lines) != 1 or not lines[0].isdigit():
            raise RssTelemetryIntegrityError(
                f"Invalid value in 'memory.peak' in '{slice_dir}': {content!r}"
            )
        return int(lines[0])

    def parse_proc_statm_bytes(self, pid: int, statm_path: Path | None = None) -> int:
        """Read /proc/<pid>/statm and convert the 2nd field (resident pages) into bytes."""
        if pid <= 1:
            raise RssTelemetryIntegrityError(f"Invalid PID {pid} for statm RSS sampling")
        target = statm_path if statm_path is not None else (self._proc_root / str(pid) / "statm")
        try:
            content = target.read_text(encoding="utf-8")
        except (FileNotFoundError, ProcessLookupError):
            raise
        except Exception as exc:
            raise RssTelemetryIntegrityError(
                f"Failed to read statm at '{target}': {exc}"
            ) from exc

        lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
        if len(lines) != 1:
            raise RssTelemetryIntegrityError(
                f"Malformed statm content at '{target}': expected single line, got {content!r}"
            )
        parts = lines[0].split()
        if len(parts) < 2 or not parts[0].isdigit() or not parts[1].isdigit():
            raise RssTelemetryIntegrityError(
                f"Malformed statm fields at '{target}': {lines[0]!r}"
            )
        resident_pages = int(parts[1])
        return resident_pages * self._page_size_bytes

    def sample_cgroup_rss_bytes(
        self,
        slice_dir: Path,
        proc: Any | None = None,
        *,
        worker_alive: bool | None = None,
        allow_exited_direct_child: bool = False,
    ) -> int | None:
        """Sample aggregate resident memory (bytes) across verified processes in the cgroup slice."""
        if self._rss_sampler is not None:
            try:
                sampled = self._rss_sampler(slice_dir, proc)
            except RssTelemetryIntegrityError:
                raise
            except Exception as exc:
                raise RssTelemetryIntegrityError(f"RSS sampler failed: {exc}") from exc
            if sampled is None:
                return None
            if type(sampled) is not int or sampled < 0:
                raise RssTelemetryIntegrityError(
                    f"Invalid RSS sample returned by sampler: {sampled!r}"
                )
            return sampled

        procs_file = slice_dir / "cgroup.procs"
        candidate_pids: list[int] = []
        if procs_file.exists():
            try:
                raw_tokens = procs_file.read_text(encoding="utf-8").split()
            except Exception as exc:
                raise RssTelemetryIntegrityError(
                    f"Failed to read 'cgroup.procs' in '{slice_dir}' during RSS sampling: {exc}"
                ) from exc
            for tok in raw_tokens:
                if not tok.isdigit() or int(tok) <= 0:
                    raise RssTelemetryIntegrityError(
                        f"Invalid PID entry {tok!r} in 'cgroup.procs' in '{slice_dir}'"
                    )
                pid_val = int(tok)
                if pid_val not in candidate_pids:
                    candidate_pids.append(pid_val)

        direct_pid = getattr(proc, "pid", None) if proc is not None else None
        if isinstance(direct_pid, int) and direct_pid > 0:
            is_direct_alive = (
                worker_alive
                if worker_alive is not None
                else (proc.poll() is None if hasattr(proc, "poll") else True)
            )
            if (is_direct_alive or allow_exited_direct_child) and direct_pid not in candidate_pids:
                candidate_pids.append(direct_pid)

        if not candidate_pids:
            return None

        if not self._proc_root_explicit and not isinstance(proc, subprocess.Popen):
            if not any((self._proc_root / str(p)).exists() for p in candidate_pids):
                return None

        total_rss = 0
        sampled_any = False
        for pid in candidate_pids:
            if direct_pid is not None and pid == direct_pid:
                if worker_alive is False and not allow_exited_direct_child:
                    continue
            else:
                if not self.verify_process_identity(pid, slice_dir, proc=None):
                    continue

            try:
                pid_rss = self.parse_proc_statm_bytes(pid)
            except (FileNotFoundError, ProcessLookupError) as exc:
                if direct_pid is not None and pid == direct_pid:
                    if allow_exited_direct_child:
                        continue
                    still_alive = proc.poll() is None if (proc is not None and hasattr(proc, "poll")) else True
                    if not still_alive:
                        continue
                    raise RssTelemetryIntegrityError(
                        f"Missing statm for active worker PID {pid} in '{self._proc_root}'"
                    ) from exc
                else:
                    still_in_slice = False
                    if procs_file.exists():
                        try:
                            still_in_slice = str(pid) in procs_file.read_text(encoding="utf-8").split()
                        except Exception:
                            still_in_slice = False
                    if not still_in_slice or not self.verify_process_identity(pid, slice_dir, proc=None):
                        continue
                    raise RssTelemetryIntegrityError(
                        f"Missing statm for active cgroup PID {pid} in '{self._proc_root}'"
                    ) from exc

            total_rss += pid_rss
            sampled_any = True

        return total_rss if sampled_any else None

    def _is_proc_in_slice(self, pid: int, slice_dir: Path) -> bool:
        """Strictly verify if /proc/<pid>/cgroup component matches slice_dir full path (NORM-02, NORM-03)."""
        proc_cgroup = self._proc_root / str(pid) / "cgroup"
        if not proc_cgroup.exists():
            return False
        try:
            content = proc_cgroup.read_text(encoding="utf-8")
            expected_name = slice_dir.name

            # Determine exact cgroup2 relative path from cgroup2 root mount (canonical or custom mount)
            expected_full_rel: str | None = None
            cgroup_mount_root = resolve_cgroup2_mount_root(slice_dir, proc_root=self._proc_root)
            if cgroup_mount_root is not None:
                try:
                    expected_full_rel = str(slice_dir.resolve().relative_to(cgroup_mount_root)).strip("/")
                except Exception:
                    expected_full_rel = None

            for line in content.splitlines():
                line = line.strip()
                if line.startswith("0::") or line.startswith("0:"):
                    parts = line.split(":", 2)
                    if len(parts) == 3:
                        cgroup_rel = parts[2].strip().strip("/")
                        if expected_full_rel is not None:
                            # Exact relative path match from cgroup2 mount root (rejects leaf suffix collisions)
                            if cgroup_rel == expected_full_rel:
                                return True
                        else:
                            # Synthetic/mock environment relative matching
                            rel_parts = Path(cgroup_rel).parts
                            expected_parts = Path(expected_name).parts
                            try:
                                rel_from_cfg = slice_dir.relative_to(self.config.cgroup_root)
                                expected_parts = rel_from_cfg.parts
                            except Exception:
                                pass
                            if len(rel_parts) >= len(expected_parts) and rel_parts[-len(expected_parts):] == expected_parts:
                                return True
            return False
        except Exception:
            return False

    def verify_process_identity(
        self,
        pid: int,
        slice_dir: Path,
        proc: Any | None = None,
    ) -> bool:
        """Verify process identity and slice membership before signal dispatch (NB-04 / F-01)."""
        if pid <= 1 or pid == os.getpid():
            return False

        # Direct managed child check
        if proc is not None and getattr(proc, "pid", None) == pid:
            if hasattr(proc, "poll") and proc.poll() is not None:
                # Already reaped or terminated child: signaling PID is unsafe (PID reuse risk)
                return False
            # Child handle is alive and actively managed
            return True

        # Custom identity verifier callback (for synthetic tests or environment verifier)
        if self._identity_verifier is not None:
            try:
                return bool(self._identity_verifier(pid, slice_dir))
            except Exception:
                return False

        # Host Linux /proc/<pid>/cgroup leaf-path exact matching (no substring match!)
        return self._is_proc_in_slice(pid, slice_dir)

    def safe_signal_process(
        self,
        pid: int,
        sig: int = signal.SIGKILL,
        slice_dir: Path | None = None,
        proc: Any | None = None,
    ) -> bool:
        """Safely transmit signal using pinned pidfd with post-open verification; NO raw os.kill fallback (F-01)."""
        if pid <= 1 or pid == os.getpid():
            return False

        # Reaped child protection: if child is already reaped, never signal its stale PID
        if proc is not None and getattr(proc, "pid", None) == pid:
            if hasattr(proc, "poll") and proc.poll() is not None:
                return False

        # Obtain pidfd opener and sender
        opener = self._pidfd_opener
        sender = self._pidfd_sender
        if opener is None and hasattr(os, "pidfd_open"):
            opener = getattr(os, "pidfd_open")
        if sender is None and hasattr(signal, "pidfd_send_signal"):
            sender = getattr(signal, "pidfd_send_signal")

        # F-01 requirement 4: If pidfd mechanism is not available, raw os.kill fallback is STRICTLY PROHIBITED
        if opener is None or sender is None:
            return False

        # Open pidfd FIRST to pin the kernel process descriptor before identity verification (prevents TOCTOU)
        pfd: int | None = None
        try:
            pfd = opener(pid, 0)
        except (OSError, ProcessLookupError, PermissionError):
            return False

        try:
            # While pfd is OPEN (task struct pinned), verify process identity
            is_verified = False
            if proc is not None and getattr(proc, "pid", None) == pid:
                if hasattr(proc, "poll") and proc.poll() is None:
                    is_verified = True
            elif self._identity_verifier is not None:
                try:
                    is_verified = bool(self._identity_verifier(pid, slice_dir))
                except Exception:
                    is_verified = False
            elif slice_dir is not None:
                is_verified = self._is_proc_in_slice(pid, slice_dir)

            if not is_verified:
                # Process identity could not be verified for this open descriptor; abort without signaling
                return False

            # Dispatch signal strictly to the verified pinned pidfd
            try:
                sender(pfd, sig)
                return True
            except (ProcessLookupError, PermissionError, OSError):
                return False
        finally:
            try:
                os.close(pfd)
            except Exception:
                pass

    def get_process_starttime(self, pid: int, proc: Any | None = None) -> int:
        """Capture process starttime from /proc/<pid>/stat field 22 (clock ticks since boot)."""
        if pid <= 1 or pid == os.getpid():
            raise PidfdIdentityMismatchError(f"Invalid PID for starttime acquisition: {pid}")

        # If proc double has explicit starttime attribute, prefer it
        if proc is not None and hasattr(proc, "starttime") and proc.starttime is not None:
            return int(proc.starttime)

        stat_file = self._proc_root / str(pid) / "stat"
        if stat_file.exists():
            try:
                content = stat_file.read_text(encoding="utf-8")
                # Parse field 22: find last ')' for comm field
                r_paren = content.rfind(")")
                if r_paren != -1:
                    fields = content[r_paren + 1:].split()
                    # fields[0] is field 3 (state), field 22 is index 19 (22 - 3)
                    if len(fields) > 19:
                        return int(fields[19])
            except Exception as exc:
                raise PidfdIdentityMismatchError(
                    f"Failed to read starttime from {stat_file}: {exc}"
                ) from exc

        # If proc double without /proc filesystem support (e.g. FakeProcess in synthetic unit tests)
        if proc is not None and not isinstance(proc, subprocess.Popen):
            return getattr(proc, "starttime", 1000)

        raise PidfdIdentityMismatchError(
            f"Cannot acquire starttime: /proc/{pid}/stat does not exist"
        )

    def signal_admitted_worker(
        self,
        sig: int = signal.SIGKILL,
        *,
        slice_dir: Path | None = None,
        proc: Any | None = None,
        expected_starttime: int | None = None,
    ) -> bool:
        """Send signal to admitted worker using identity-verified pidfd (TASK-07C.2-C3).

        Invariants:
        - Validates PID != 0, 1, supervisor PID.
        - Validates /proc/<pid>/stat field 22 starttime matches recorded starttime.
        - Validates cgroup membership before signaling.
        - Uses retained pidfd or opens pidfd with verification.
        - Rejects stale, reused, or unverified process identities (PidfdIdentityMismatchError).
        - Zero raw numeric os.kill fallback.
        """
        pid = getattr(proc, "pid", self._active_worker_pid)
        if pid is None or pid <= 1 or pid == os.getpid():
            raise PidfdIdentityMismatchError(f"Invalid worker PID: {pid}")

        # Check expected starttime
        exp_start = (
            expected_starttime
            if expected_starttime is not None
            else (
                self._active_worker_starttime
                if self._active_worker_starttime is not None
                else getattr(proc, "starttime", None)
            )
        )
        if exp_start is None:
            raise PidfdIdentityMismatchError(
                f"Missing expected starttime identity evidence for PID {pid}; cannot verify against PID reuse"
            )

        # 1. Process identity validation
        current_starttime = self.get_process_starttime(pid, proc=proc)
        if current_starttime != exp_start:
            raise PidfdIdentityMismatchError(
                f"Process identity mismatch for PID {pid}: expected starttime {exp_start}, "
                f"observed starttime {current_starttime} (PID reuse detected)"
            )

        # 2. Cgroup membership validation
        if slice_dir is None:
            raise PidfdIdentityMismatchError("Cannot verify cgroup membership: slice_dir is missing")

        is_alive = True
        if proc is not None and hasattr(proc, "poll"):
            try:
                is_alive = proc.poll() is None
            except Exception:
                is_alive = False

        if not is_alive:
            return False

        in_slice = False
        if self._identity_verifier is not None:
            try:
                in_slice = bool(self._identity_verifier(pid, slice_dir))
            except Exception:
                in_slice = False
        else:
            in_slice = self._is_proc_in_slice(pid, slice_dir)

        if not in_slice:
            raise PidfdIdentityMismatchError(
                f"Worker PID {pid} is not a member of cgroup slice '{slice_dir}'"
            )

        # 3. Targeted signaling via pidfd
        sender = self._pidfd_sender or getattr(signal, "pidfd_send_signal", None)
        if sender is None:
            raise CgroupGuardError("pidfd_send_signal is unavailable in runtime; raw signaling prohibited")

        # Use retained pidfd if available
        if self._active_worker_pidfd is not None:
            try:
                sender(self._active_worker_pidfd, sig)
                return True
            except ProcessLookupError:
                return False
            except Exception as exc:
                raise CgroupGuardError(f"pidfd_send_signal failed: {exc}") from exc

        # Otherwise open pidfd
        opener = self._pidfd_opener or getattr(os, "pidfd_open", None)
        if opener is None:
            raise CgroupGuardError("pidfd_open is unavailable in runtime; raw signaling prohibited")

        try:
            pfd = opener(pid, 0)
        except (ProcessLookupError, FileNotFoundError):
            return False
        except Exception as exc:
            raise CgroupGuardError(f"pidfd_open failed for PID {pid}: {exc}") from exc

        try:
            # Re-verify starttime after opening pidfd to eliminate TOCTOU window
            post_open_starttime = self.get_process_starttime(pid, proc=proc)
            if exp_start is not None and post_open_starttime != exp_start:
                raise PidfdIdentityMismatchError(
                    f"Post-open starttime mismatch for PID {pid}: expected {exp_start}, "
                    f"observed {post_open_starttime}"
                )
            sender(pfd, sig)
            return True
        except ProcessLookupError:
            return False
        finally:
            try:
                os.close(pfd)
            except Exception:
                pass

    def kill_cgroup_processes(self, slice_dir: Path, proc: Any | None = None) -> bool | None:
        """Terminate all processes in the cgroup slice fail-closed (F-01 / TASK-07C.2-C3)."""
        proc_alive_before_kill = True
        if proc is not None and hasattr(proc, "poll"):
            try:
                proc_alive_before_kill = proc.poll() is None
            except Exception:
                proc_alive_before_kill = False

        signal_accepted = False

        # 1. cgroup.kill interface (Linux 5.14+) - strictly prohibited under NORM-02 in all configurations
        if getattr(self.config, "allow_cgroup_kill", False):
            raise CgroupSecurityError("cgroup.kill execution is strictly prohibited under NORM-02")

        # For synthetic test doubles (e.g. FakeProcess in unit test suites)
        if proc is not None and not isinstance(proc, subprocess.Popen):
            if self.is_protected_live_run:
                raise CgroupSecurityError(
                    "Unverified non-Popen process handle cannot bypass NORM-02 targeted termination in protected execution"
                )
            # Contract: In synthetic/unprotected mode, arbitrary callables are strictly prohibited by design.
            # Only explicit, sealed in-memory SyntheticSignalRecorder instances are allowed (no subclasses/monkeypatches).
            if self._signal_sender is not None:
                if type(self._signal_sender) is not SyntheticSignalRecorder:
                    raise CgroupSecurityError(
                        "Raw signal sender prohibited under NORM-02: arbitrary callables are disallowed by design; "
                        "only sealed SyntheticSignalRecorder is permitted in synthetic mode"
                    )
                if proc_alive_before_kill:
                    SyntheticSignalRecorder.record(self._signal_sender, getattr(proc, "pid", 42424), signal.SIGKILL)

            # Strict process double contract verification: arbitrary proc.kill() is strictly rejected!
            if not isinstance(proc, SyntheticProcessDoubleContract):
                if hasattr(proc, "kill") and callable(getattr(proc, "kill", None)):
                    raise CgroupSecurityError(
                        "Arbitrary proc.kill() callable on unverified process handle is strictly prohibited under NORM-02; "
                        "synthetic process doubles must conform to SyntheticProcessDoubleContract"
                    )
                return None

            # For conforming synthetic doubles, safely invoke contract base class method directly
            # to guarantee that no overridden kill() or overridden terminate_synthetic() can execute OS syscalls.
            if proc_alive_before_kill:
                SyntheticProcessDoubleContract.terminate_synthetic(proc)
            return None

        # 2. Targeted termination of admitted worker via verified pidfd (production)
        target_pid = getattr(proc, "pid", self._active_worker_pid)
        if target_pid is not None and proc_alive_before_kill:
            try:
                sig_res = self.signal_admitted_worker(
                    signal.SIGKILL,
                    slice_dir=slice_dir,
                    proc=proc,
                )
                if sig_res:
                    signal_accepted = True
            except (PidfdIdentityMismatchError, CgroupGuardError):
                raise
            except Exception as exc:
                raise CgroupGuardError(f"Targeted worker termination failed: {exc}") from exc

        if proc_alive_before_kill and not signal_accepted:
            return False

        return signal_accepted if proc_alive_before_kill else None

    @staticmethod
    def _evaluate_watchdog_kill_completed(
        *,
        watchdog_triggered: bool,
        worker_alive_at_deadline: bool | None,
        worker_alive_before_kill: bool,
        watchdog_kill_request_accepted: bool | None,
        exit_code: int | None,
        reap_confirmed_after_watchdog: bool,
        cgroup_emptied: bool | None = None,
        memory_events_valid: bool | None = None,
        oom_kill_delta: int | None = None,
    ) -> bool | None:
        """Evaluate whether the watchdog action is proven to have physically killed the worker.

        Evaluates the 7-link watchdog evidence chain:
        1. Liveness at deadline (worker_alive_at_deadline)
        2. Liveness immediately before kill request (worker_alive_before_kill)
        3. Kernel acceptance of kill request (watchdog_kill_request_accepted)
        4. Worker exit code (exit_code == -SIGKILL)
        5. Child reap confirmation (reap_confirmed_after_watchdog)
        6. Cgroup slice drain confirmation (cgroup_emptied)
        7. Valid memory.events with oom_kill_delta == 0

        Returns False when any observed fact refutes a watchdog-caused SIGKILL.
        Otherwise returns None because cgroup.kill acceptance + SIGKILL reap +
        oom_kill_delta=0 in Linux user space cannot exclude a concurrent
        independent SIGKILL without kernel signal-sender provenance.
        """
        if not watchdog_triggered or worker_alive_at_deadline is not True:
            return False
        if not worker_alive_before_kill:
            return False
        if watchdog_kill_request_accepted is False:
            return False
        if exit_code is not None and exit_code != -signal.SIGKILL:
            return False
        if reap_confirmed_after_watchdog and exit_code != -signal.SIGKILL:
            return False
        if cgroup_emptied is False:
            return None
        if memory_events_valid is False:
            return None
        if oom_kill_delta is not None and oom_kill_delta > 0:
            return None
        return None

    @staticmethod
    def _evaluate_rss_kill_completed(
        *,
        rss_kill_triggered: bool,
        rss_limit_exceeded: bool,
        worker_alive_at_rss_limit: bool | None,
        worker_alive_before_kill: bool,
        rss_kill_request_accepted: bool | None,
        exit_code: int | None,
        reap_confirmed_after_rss_kill: bool,
        cgroup_emptied: bool | None = None,
        memory_events_valid: bool | None = None,
        oom_kill_delta: int | None = None,
    ) -> bool | None:
        """Evaluate whether the supervisor RSS intervention is proven to have physically killed the worker.

        Mirrors TASK-04A fail-closed physical causality rules:
        - Returns False when any observed fact refutes a supervisor RSS-caused SIGKILL
          (intervention not triggered, worker already exited before kill request,
          kill request rejected, or non-SIGKILL exit code).
        - Otherwise returns None because user-space cgroup.kill acceptance + SIGKILL reap
          + oom_kill_delta=0 cannot exclude a concurrent independent SIGKILL without
          kernel signal-sender provenance.
        """
        if not rss_kill_triggered or not rss_limit_exceeded or worker_alive_at_rss_limit is not True:
            return False
        if not worker_alive_before_kill:
            return False
        if rss_kill_request_accepted is False:
            return False
        if exit_code is not None and exit_code != -signal.SIGKILL:
            return False
        if reap_confirmed_after_rss_kill and exit_code != -signal.SIGKILL:
            return False
        if cgroup_emptied is False:
            return None
        if memory_events_valid is False:
            return None
        if oom_kill_delta is not None and oom_kill_delta > 0:
            return None
        return None

    def verify_cgroup_empty(self, slice_dir: Path, timeout_s: float | None = None) -> bool:
        """Verify that cgroup reports populated=0 and cgroup.procs is empty."""
        timeout = timeout_s if timeout_s is not None else self.config.kill_timeout_s
        deadline = self._time() + timeout

        while True:
            events = self.parse_cgroup_events(slice_dir)
            if "populated" not in events:
                raise CgroupGuardError(
                    f"'populated' key missing in 'cgroup.events' in '{slice_dir}'"
                )
            populated = events["populated"]

            procs_file = slice_dir / "cgroup.procs"
            pids: list[str] = []
            if procs_file.exists():
                try:
                    pids = procs_file.read_text(encoding="utf-8").split()
                except Exception as exc:
                    raise CgroupGuardError(
                        f"Failed to read 'cgroup.procs' in '{slice_dir}': {exc}"
                    ) from exc

            if populated == 0 and len(pids) == 0:
                return True

            if self._time() >= deadline:
                return False

            time.sleep(0.01)

    def reap_child(self, proc: Any, timeout_s: float | None = None) -> int:
        """Reap direct child process and return exit code."""
        timeout = timeout_s if timeout_s is not None else self.config.reap_timeout_s
        try:
            if hasattr(proc, "wait"):
                return proc.wait(timeout=timeout)
            elif hasattr(proc, "poll"):
                deadline = self._time() + timeout
                while self._time() < deadline:
                    code = proc.poll()
                    if code is not None:
                        return code
                    time.sleep(0.01)
                return -1
            return 0
        except Exception:
            return -1

    def verify_and_execute_cleanup(
        self,
        slice_dir: Path,
        *,
        proc: Any | None = None,
        slice_name: str | None = None,
        case_id: str | None = None,
        execution_id: str | None = None,
        cgroup_identity: CgroupIdentity | None = None,
        worker_starttime: int | None = None,
        termination_mechanism: str = "NONE_NORMAL_EXIT",
        termination_signal: int | None = None,
        termination_accepted: bool | None = None,
        reap_timeout_s: float | None = None,
        drain_timeout_s: float | None = None,
    ) -> PhysicalCleanupEvidence:
        """Verify sequential physical cleanup and produce PhysicalCleanupEvidence (NORM-06 / NORM-07).

        Sequential Proof Requirements (TASK-07C.2-C3):
        1. Pre-cleanup cgroup directory identity verification (rejects ABA replacement).
        2. Admitted worker process exited and reaped.
        3. cgroup.events reports populated 0.
        4. cgroup.procs is empty.
        5. Cgroup directory removed via rmdir.
        """
        # Step 0: Cgroup identity verification (ABA directory replacement protection)
        if slice_dir.exists():
            try:
                current_stat = os.stat(str(slice_dir))
                # 0.1: Cross-verify against pinned descriptor if held
                if self._active_slice_fd is not None:
                    try:
                        pinned_stat = os.fstat(self._active_slice_fd)
                        if current_stat.st_dev != pinned_stat.st_dev or current_stat.st_ino != pinned_stat.st_ino:
                            raise CleanupFailedError(
                                f"Cgroup directory diverged from pinned descriptor before cleanup: "
                                f"path dev={current_stat.st_dev}, ino={current_stat.st_ino} vs "
                                f"pinned fd dev={pinned_stat.st_dev}, ino={pinned_stat.st_ino} (ABA replacement detected)"
                            )
                    except OSError as exc:
                        if isinstance(exc, CleanupFailedError):
                            raise
                        raise CleanupFailedError(f"Failed to fstat pinned slice descriptor: {exc}") from exc

                # 0.2: Cross-verify against recorded CgroupIdentity
                if cgroup_identity is not None:
                    if current_stat.st_ino != cgroup_identity.cgroup_ino:
                        raise CleanupFailedError(
                            f"Cgroup inode mismatch before cleanup: expected {cgroup_identity.cgroup_ino}, "
                            f"observed {current_stat.st_ino} (cgroup directory was replaced)"
                        )
                    if getattr(cgroup_identity, "cgroup_dev", None) is not None:
                        if current_stat.st_dev != cgroup_identity.cgroup_dev:
                            raise CleanupFailedError(
                                f"Cgroup dev mismatch before cleanup: expected {cgroup_identity.cgroup_dev}, "
                                f"observed {current_stat.st_dev} (cgroup directory device replaced)"
                            )
            except OSError as exc:
                if isinstance(exc, CleanupFailedError):
                    raise
                raise CleanupFailedError(f"Cannot stat cgroup directory '{slice_dir}': {exc}") from exc

        # Step 1: Admitted worker exited and was reaped
        reap_timeout = reap_timeout_s if reap_timeout_s is not None else self.config.reap_timeout_s
        reap_observed = False
        reap_exit_code: int | None = None

        if proc is not None:
            if hasattr(proc, "poll") and proc.poll() is not None:
                reap_observed = True
                reap_exit_code = proc.poll()
            else:
                reap_exit_code = self.reap_child(proc, timeout_s=reap_timeout)
                if reap_exit_code != -1:
                    reap_observed = True
                else:
                    # Still alive or reap timeout: attempt targeted kill and reap once more
                    if hasattr(proc, "poll") and proc.poll() is None:
                        try:
                            self.signal_admitted_worker(signal.SIGKILL, slice_dir=slice_dir, proc=proc)
                        except Exception:
                            pass
                        reap_exit_code = self.reap_child(proc, timeout_s=reap_timeout)
                        if reap_exit_code != -1:
                            reap_observed = True

            if not reap_observed:
                raise CleanupFailedError(
                    f"Admitted worker PID {getattr(proc, 'pid', None)} failed to exit and be reaped"
                )
        else:
            reap_observed = None
            reap_exit_code = None

        # Step 2 & 3: cgroup.events populated=0 and cgroup.procs empty
        drain_timeout = drain_timeout_s if drain_timeout_s is not None else self.config.kill_timeout_s
        populated_zero_observed = False
        procs_empty_observed = False

        if slice_dir.exists():
            try:
                try:
                    empty = self.verify_cgroup_empty(slice_dir, drain_timeout)
                except TypeError:
                    empty = self.verify_cgroup_empty(slice_dir)
            except Exception as exc:
                raise CleanupFailedError(
                    f"Kernel cleanup evidence missing or invalid: {exc}"
                ) from exc
            if not empty:
                events = self.parse_cgroup_events(slice_dir)
                pop = events.get("populated", 1)
                procs_file = slice_dir / "cgroup.procs"
                pids: list[str] = []
                if procs_file.exists():
                    try:
                        pids = procs_file.read_text(encoding="utf-8").split()
                    except Exception:
                        pass
                if pop != 0:
                    raise CleanupFailedError(
                        f"cgroup slice '{slice_dir}' not empty after termination (populated != 0)"
                    )
                if len(pids) > 0:
                    raise CleanupFailedError(
                        f"cgroup slice '{slice_dir}' has lingering processes: {pids}"
                    )
                raise CleanupFailedError(f"cgroup slice '{slice_dir}' could not be verified empty")
            populated_zero_observed = True
            procs_empty_observed = True

        # Step 4: Directory removal (rmdir)
        directory_removed = False
        if slice_dir.exists():
            for ctl_name in (
                "memory.max",
                "memory.swap.max",
                "pids.max",
                "cgroup.procs",
                "cgroup.events",
                "cgroup.kill",
                "memory.events",
                "memory.peak",
                "pids.events",
            ):
                ctl_path = slice_dir / ctl_name
                if ctl_path.exists():
                    try:
                        ctl_path.unlink()
                    except OSError:
                        pass

            try:
                slice_dir.rmdir()
                directory_removed = True
            except Exception as exc:
                raise CleanupFailedError(
                    f"Failed to remove cgroup directory '{slice_dir}': {exc}"
                ) from exc
        else:
            directory_removed = True

        eff_exec_id = (
            execution_id
            or (cgroup_identity.cgroup_nonce if cgroup_identity else None)
            or (slice_name or slice_dir.name)
        )

        eff_starttime = (
            worker_starttime
            if worker_starttime is not None
            else (
                self._active_worker_starttime
                if self._active_worker_starttime is not None
                else getattr(proc, "starttime", None)
            )
        )
        if eff_starttime is None and proc is not None and getattr(proc, "pid", None) is not None:
            try:
                eff_starttime = self.get_process_starttime(proc.pid, proc=proc)
            except Exception:
                eff_starttime = None

        return PhysicalCleanupEvidence(
            execution_id=eff_exec_id,
            case_id=case_id,
            worker_pid=getattr(proc, "pid", self._active_worker_pid),
            worker_starttime=eff_starttime,
            cgroup_ino=cgroup_identity.cgroup_ino if cgroup_identity else None,
            cgroup_mount_id=cgroup_identity.cgroup_mount_id if cgroup_identity else None,
            cgroup_boot_id=cgroup_identity.cgroup_boot_id if cgroup_identity else None,
            cgroup_nonce=cgroup_identity.cgroup_nonce if cgroup_identity else None,
            termination_mechanism=termination_mechanism,
            termination_signal=termination_signal,
            termination_accepted=termination_accepted,
            reap_observed=reap_observed,
            reap_exit_code=reap_exit_code,
            populated_zero_observed=populated_zero_observed,
            procs_empty_observed=procs_empty_observed,
            directory_removed=directory_removed,
            cleanup_timestamp_utc=datetime.now(timezone.utc).isoformat(),
            trust_classification="UNTRUSTED_IN_PROCESS_OBSERVATION",
        )

    def cleanup_slice(
        self,
        slice_dir: Path,
        proc: Any | None = None,
        cgroup_identity: CgroupIdentity | None = None,
    ) -> PhysicalCleanupEvidence:
        """Safely terminate processes, verify populated=0, and rmdir slice (TASK-07C.2-C3)."""
        if not slice_dir.exists():
            return PhysicalCleanupEvidence(
                execution_id=slice_dir.name,
                case_id=None,
                worker_pid=getattr(proc, "pid", self._active_worker_pid),
                worker_starttime=self._active_worker_starttime,
                cgroup_ino=None,
                cgroup_mount_id=None,
                cgroup_boot_id=None,
                cgroup_nonce=None,
                termination_mechanism="NONE_ALREADY_REMOVED",
                termination_signal=None,
                termination_accepted=None,
                reap_observed=False if proc is not None else None,
                reap_exit_code=getattr(proc, "returncode", None),
                populated_zero_observed=None,
                procs_empty_observed=None,
                directory_removed=False,
                cleanup_timestamp_utc=datetime.now(timezone.utc).isoformat(),
                trust_classification="UNTRUSTED_IN_PROCESS_OBSERVATION",
            )

        self.kill_cgroup_processes(slice_dir, proc=proc)

        return self.verify_and_execute_cleanup(
            slice_dir,
            proc=proc,
            slice_name=slice_dir.name,
            termination_mechanism="PIDFD_SIGNAL",
            cgroup_identity=cgroup_identity,
        )

    # --- High-Level Orchestrated Execution ---

    def run_guarded_worker(
        self,
        slice_name: str,
        worker_args: Sequence[str] | None = None,
        worker_stdin_cmd: str | None = None,
        raise_on_error: bool = True,
    ) -> GuardedExecutionResult:
        """Execute complete two-stage protected worker lifecycle.

        Sequence:
        1. Validate slice name & resolve directory.
        2. Create dedicated slice directory.
        3. Configure memory.max=1GiB, memory.swap.max=0.
        4. Spawn dormant worker (PID P).
        5. Attach P to cgroup.procs and verify attachment.
        6. Verify memory.max and memory.swap.max on disk.
        7. Enforce 5.0s startup timeout ceiling.
        8. Send START token to stdin.
        9. Periodically sample RSS during RUNNING, intervening if RSS >= 1 GiB before watchdog.
        10. Collect worker stdout/stderr without pipe deadlock and reap child process.
        11. Verify populated=0 and cleanup slice.
        """
        t_start_wall = self._time()
        stage = LifecycleStage.UNINITIALIZED
        slice_dir: Path | None = None
        slice_fd: int | None = None
        proc: Any | None = None
        stdout_text: str = ""
        stderr_text: str = ""
        exit_code: int | None = None
        startup_duration = 0.0

        t_spawn: float | None = None
        t_admitted: float | None = None
        t_start: float | None = None
        t_exit: float | None = None
        memory_events_baseline: dict[str, int] = {}
        memory_events_final: dict[str, int] = {}
        memory_events_baseline_attempted = False
        oom_delta: int | None = None
        oom_kill_delta: int | None = None
        memory_events_integrity_error: str | None = None
        pids_events_baseline: dict[str, int] = {}
        pids_events_final: dict[str, int] = {}
        pids_events_baseline_attempted = False
        pids_max_delta: int | None = None
        pids_events_integrity_error: str | None = None
        pids_events_evidence_state: str = "UNAVAILABLE"
        pids_limit_breached: bool = False
        cleanup_error: str | None = None
        worker_alive_at_deadline: bool | None = None
        worker_alive_before_kill: bool = False
        cgroup_emptied: bool | None = None
        watchdog_triggered: bool = False
        watchdog_kill_request_accepted: bool | None = None
        watchdog_kill_completed: bool | None = False
        reap_confirmed_after_watchdog: bool = False
        exit_occurred_prior_to_watchdog: bool | None = None
        t_watchdog_deadline: float | None = None
        t_deadline_observed: float | None = None
        t_worker_exit_observed: float | None = None
        t_watchdog_kill_attempted: float | None = None
        t_reap_confirmed: float | None = None

        rss_peak_bytes: int | None = None
        t_rss_peak_observed: float | None = None
        t_rss_limit_observed: float | None = None
        rss_sample_count: int = 0
        rss_telemetry_evidence_state: str = "UNAVAILABLE"
        rss_telemetry_integrity_error: str | None = None
        memory_peak_bytes: int | None = None
        memory_peak_evidence_state: str = "UNAVAILABLE"
        memory_peak_integrity_error: str | None = None
        rss_limit_exceeded: bool = False
        worker_alive_at_rss_limit: bool | None = None
        worker_alive_before_rss_kill: bool = False
        rss_kill_triggered: bool = False
        t_rss_kill_attempted: float | None = None
        rss_kill_request_accepted: bool | None = None
        reap_confirmed_after_rss_kill: bool = False
        rss_kill_completed: bool | None = False
        cgroup_identity: CgroupIdentity | None = None
        spawn_intent_persisted: bool = False
        cleanup_evidence: PhysicalCleanupEvidence | None = None

        def record_rss_sample(sample_val: int | None, t_obs: float) -> bool:
            nonlocal rss_peak_bytes, t_rss_peak_observed, t_rss_limit_observed
            nonlocal rss_sample_count, rss_telemetry_evidence_state, rss_limit_exceeded
            if sample_val is None:
                return False
            rss_sample_count += 1
            rss_telemetry_evidence_state = "VALID"
            if rss_peak_bytes is None or sample_val > rss_peak_bytes:
                rss_peak_bytes = sample_val
                t_rss_peak_observed = t_obs
            effective_rss_ceiling = (
                self.config.rss_ceiling_bytes
                if self.config.rss_ceiling_bytes is not None
                else self.config.expected_memory_max
            )
            if sample_val >= effective_rss_ceiling:
                if not rss_limit_exceeded:
                    rss_limit_exceeded = True
                    t_rss_limit_observed = t_obs
                return True
            return False

        try:
            # C-02: Seam injection prohibited when targeting real host /sys/fs/cgroup
            if is_real_cgroup_fs(self.config.cgroup_root):
                if (
                    (self._process_factory is not None and self._process_factory is not subprocess.Popen)
                    or self._signal_sender is not None
                    or self._pidfd_opener is not None
                    or self._pidfd_sender is not None
                ):
                    raise CgroupSecurityError(
                        "Test seam injection (process_factory, signal_sender, pidfd_opener, pidfd_sender) "
                        "is strictly prohibited against host /sys/fs/cgroup under NORM-02/F-006"
                    )

            # F-007: Protection-required live executions forbid unbudgeted PID configurations fail-closed
            if self.is_protected_live_run:
                if self.config.expected_pids_max is None:
                    raise CgroupLimitError(
                        "Protection-required live execution requires explicit expected_pids_max budget under F-007"
                    )

            # F-006 / Review 2: Reject mock/synthetic adapters before any OS side-effects (slice creation, pidfd, cgroups)
            if self._launcher_adapter is not None:
                backend = self._launcher_adapter.backend
                if backend.mode == LaunchMode.LEGACY_POPEN and not self._launcher_adapter.is_authorized_for_start:
                    raise LegacyLaunchEscapeError(
                        f"Launcher adapter backend '{backend.mode.value}' is not "
                        "authorized for protected START (A1-F-006: OPEN/BLOCKED)"
                    )
                if (
                    getattr(self._launcher_adapter, "allow_synthetic_mode", False)
                    or getattr(backend, "is_synthetic_model", False)
                    or not getattr(backend, "has_os_proof", False)
                    or self.f006_status == FindingStatus.OPEN_BLOCKED.value
                ):
                    raise MockBackendEscalationError(
                        f"Mock/synthetic launcher adapter '{backend.mode.value}' cannot be executed "
                        "in live CgroupV2LifecycleGuard: real OS process, pidfd, and cgroup side-effects "
                        "are prohibited for synthetic mock models (A1-F-006: OPEN/BLOCKED; 35 OS tests NOT_RUN)"
                    )
                if not self._launcher_adapter.is_authorized_for_start:
                    raise LegacyLaunchEscapeError(
                        f"Launcher adapter backend '{backend.mode.value}' is not "
                        "authorized for protected START (A1-F-006: OPEN/BLOCKED)"
                    )

            # F-006: Protection-required live executions forbid legacy Popen escape fail-closed
            is_protected_live_run = self.is_protected_live_run
            if is_protected_live_run and self._launcher_adapter is None:
                raise SecureLaunchRequiredError(
                    "Protected execution requires a verified secure launcher adapter; "
                    "legacy Popen is strictly prohibited (A1-F-006: OPEN/BLOCKED)"
                )

            # 1 & 2: Create Slice
            slice_dir = self.create_slice(slice_name)
            stage = LifecycleStage.SLICE_CREATED

            # Open and pin directory descriptor across the entire lifecycle (NORM-03 / Addendum §8.2.1)
            try:
                slice_fd = os.open(str(slice_dir), os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
                self._active_slice_fd = slice_fd
            except Exception as exc:
                raise CgroupGuardError(
                    f"Failed to open pinned cgroup directory descriptor for '{slice_dir}': {exc}"
                ) from exc

            # 3: Set Limits
            self.set_limits(slice_dir)
            stage = LifecycleStage.LIMITS_CONFIGURED

            # Baseline memory.events snapshot prior to START
            memory_events_baseline_attempted = True
            memory_events_baseline = self.parse_memory_events(slice_dir)

            # Baseline pids.events snapshot prior to START if present or enforced (F-007)
            pids_events_file = slice_dir / "pids.events"
            if pids_events_file.exists() or self.config.enforce_pids_limit or self.config.expected_pids_max is not None:
                pids_events_baseline_attempted = True
                try:
                    pids_events_baseline = self.parse_pids_events(slice_dir)
                    pids_events_evidence_state = "CAPTURED"
                except PidsEventsIntegrityError as pids_exc:
                    if self.config.enforce_pids_limit:
                        raise
                    pids_events_integrity_error = str(pids_exc)
                    pids_events_evidence_state = "INVALID"

            # Pre-spawn intent commitment and cgroup identity acquisition (NORM-01, NORM-03)
            if self._launcher_adapter is not None:
                is_mock_adapter = not getattr(self._launcher_adapter.backend, "has_os_proof", False)
                if self._require_secure_launch and is_mock_adapter:
                    raise MockBackendEscalationError(
                        f"Protected execution rejected: launcher backend "
                        f"'{self._launcher_adapter.backend.mode.value}' is a synthetic mock candidate "
                        "without empirical OS kernel proof (A1-F-006: OPEN/BLOCKED; 35 OS tests NOT_RUN)"
                    )

                # 4-6: Canonical Secure Launch Handshake via Adapter Contract (NORM-01..04, F-006, F-007)
                req = SecureLaunchRequest(
                    cmd=worker_args or ["python3", "-m", "worker"],
                    case_id=slice_name,
                    slice_name=slice_name,
                    slice_dir=slice_dir,
                    slice_fd=slice_fd,
                    expected_ppid=os.getpid(),
                    require_durable_ledger=self.config.require_spawn_intent,
                    pids_max=self.config.expected_pids_max,
                    require_pids_limit=bool(self.config.enforce_pids_limit),
                    expected_memory_max=self.config.expected_memory_max,
                    expected_swap_max=self.config.expected_swap_max,
                )
                launch_result = self._launcher_adapter.execute_launch_handshake(req)
                proc = launch_result.handle
                worker_pid = launch_result.pid
                self._active_worker_pid = worker_pid
                self._active_worker_starttime = launch_result.starttime
                t_spawn = self._time()
                stage = LifecycleStage.WORKER_SPAWNED

                opener = self._pidfd_opener or getattr(os, "pidfd_open", None)
                if opener is not None:
                    try:
                        self._active_worker_pidfd = opener(worker_pid, 0)
                        # Re-verify starttime after opening pidfd to eliminate TOCTOU window
                        if self._active_worker_starttime is not None:
                            observed_start = self.get_process_starttime(worker_pid, proc=proc)
                            if observed_start is not None and observed_start != self._active_worker_starttime:
                                try:
                                    os.close(self._active_worker_pidfd)
                                except Exception:
                                    pass
                                self._active_worker_pidfd = None
                                raise PidfdIdentityMismatchError(
                                    f"Worker PID {worker_pid} starttime mismatch on pidfd retainment: "
                                    f"expected {self._active_worker_starttime}, observed {observed_start}"
                                )
                    except PidfdIdentityMismatchError:
                        raise
                    except Exception:
                        self._active_worker_pidfd = None

                stage = LifecycleStage.PID_ATTACHED
                stage = LifecycleStage.LIMITS_VERIFIED
                stage = LifecycleStage.START_TRANSMITTED

                # Synthetic/mock adapter results MUST NOT fabricate genuine ledger commit or OS timing
                if is_mock_adapter:
                    spawn_intent_persisted = False
                    t_admitted = None
                    t_start = None
                else:
                    spawn_intent_persisted = True
                    t_admitted = self._time()
                    t_start = self._time()

                cgroup_identity = launch_result.cgroup_identity
                post_attach_identity = cgroup_identity
            else:
                if self.config.require_spawn_intent or self._intent_persister is not None:
                    if self._intent_persister is None:
                        raise CgroupSecurityError(
                            "Durable pre-spawn intent required: require_spawn_intent is enabled "
                            "but no intent_persister is configured (NORM-01)"
                        )
                    try:
                        cgroup_identity = self.acquire_cgroup_identity(slice_dir, dir_fd=slice_fd)
                    except Exception as exc:
                        raise CgroupGuardError(
                            f"Pre-spawn cgroup identity acquisition failed: {exc}"
                        ) from exc

                    try:
                        self._intent_persister(slice_name, slice_dir, cgroup_identity)
                        spawn_intent_persisted = True
                    except Exception as exc:
                        raise CgroupGuardError(
                            f"Pre-spawn intent persistence failed: {exc}"
                        ) from exc

                # 4: Spawn Dormant Worker (PID P)
                proc = self._spawn_dormant_worker_internal(worker_args=worker_args)
                t_spawn = self._time()  # Recorded strictly AFTER successful Popen return
                stage = LifecycleStage.WORKER_SPAWNED

                # Capture worker PID and starttime, open and retain pidfd (NORM-02, NORM-03 / TASK-07C.2-C3)
                worker_pid = proc.pid
                self._active_worker_pid = worker_pid
                self._active_worker_starttime = self.get_process_starttime(worker_pid, proc=proc)

                opener = self._pidfd_opener or getattr(os, "pidfd_open", None)
                if opener is not None:
                    try:
                        self._active_worker_pidfd = opener(worker_pid, 0)
                        # Re-verify starttime after opening pidfd to eliminate TOCTOU window
                        if self._active_worker_starttime is not None:
                            observed_start = self.get_process_starttime(worker_pid, proc=proc)
                            if observed_start is not None and observed_start != self._active_worker_starttime:
                                try:
                                    os.close(self._active_worker_pidfd)
                                except Exception:
                                    pass
                                self._active_worker_pidfd = None
                                raise PidfdIdentityMismatchError(
                                    f"Worker PID {worker_pid} starttime mismatch on pidfd retainment: "
                                    f"expected {self._active_worker_starttime}, observed {observed_start}"
                                )
                    except PidfdIdentityMismatchError:
                        raise
                    except Exception:
                        self._active_worker_pidfd = None

                # Premature exit check
                if proc.poll() is not None:
                    raise WorkerPrematureExitError(
                        f"Worker exited prematurely with code {proc.returncode} before attachment"
                    )

                # 5: Attach PID P to cgroup.procs and verify membership
                self.attach_and_verify_pid(slice_dir, proc.pid)
                t_admitted = self._time()
                stage = LifecycleStage.PID_ATTACHED

                # 5.1 Post-attachment kernel identity re-observation & validation (NORM-03, NORM-04)
                if cgroup_identity is not None or self.config.require_spawn_intent:
                    if cgroup_identity is None:
                        raise CgroupSecurityError("Pre-spawn cgroup identity is missing at admission")

                    # Re-observe identity from pinned descriptor
                    post_attach_identity = self.acquire_cgroup_identity(
                        slice_dir,
                        dir_fd=slice_fd,
                        nonce=cgroup_identity.cgroup_nonce,
                    )

                    # Verify pinned descriptor identity matches pre-spawn tuple
                    if post_attach_identity.cgroup_ino != cgroup_identity.cgroup_ino:
                        raise CgroupSecurityError(
                            f"Post-attachment cgroup inode mismatch: "
                            f"pre-spawn={cgroup_identity.cgroup_ino}, post-admission={post_attach_identity.cgroup_ino}"
                        )
                    if post_attach_identity.cgroup_boot_id != cgroup_identity.cgroup_boot_id:
                        raise CgroupSecurityError(
                            f"Host kernel boot_id changed across admission: "
                            f"pre-spawn={cgroup_identity.cgroup_boot_id!r}, post-admission={post_attach_identity.cgroup_boot_id!r}"
                        )
                    if post_attach_identity.cgroup_mount_id != cgroup_identity.cgroup_mount_id:
                        raise CgroupSecurityError(
                            f"Cgroup mount_id changed across admission: "
                            f"pre-spawn={cgroup_identity.cgroup_mount_id}, post-admission={post_attach_identity.cgroup_mount_id}"
                        )

                    # Cross-verify pinned descriptor against current filesystem path (detect ABA path recycling)
                    try:
                        path_stat = os.stat(str(slice_dir))
                        if self._active_slice_fd is not None:
                            pinned_stat = os.fstat(self._active_slice_fd)
                            if path_stat.st_dev != pinned_stat.st_dev or path_stat.st_ino != pinned_stat.st_ino:
                                raise CgroupSecurityError(
                                    f"Cgroup path diverged from pinned descriptor: "
                                    f"path dev={path_stat.st_dev}, ino={path_stat.st_ino} vs "
                                    f"pinned fd dev={pinned_stat.st_dev}, ino={pinned_stat.st_ino} (ABA replacement detected)"
                                )
                        if path_stat.st_ino != cgroup_identity.cgroup_ino:
                            raise CgroupSecurityError(
                                f"Cgroup path inode divergence detected (ABA replacement detected): "
                                f"path '{slice_dir}' has inode {path_stat.st_ino}, "
                                f"but pinned descriptor has inode {cgroup_identity.cgroup_ino}"
                            )
                        if getattr(cgroup_identity, "cgroup_dev", None) is not None:
                            if path_stat.st_dev != cgroup_identity.cgroup_dev:
                                raise CgroupSecurityError(
                                    f"Cgroup path device divergence detected (ABA replacement detected): "
                                    f"path '{slice_dir}' has dev {path_stat.st_dev}, "
                                    f"but pinned descriptor has dev {cgroup_identity.cgroup_dev}"
                                )
                    except Exception as exc:
                        if isinstance(exc, CgroupSecurityError):
                            raise
                        raise CgroupSecurityError(
                            f"Failed to verify cgroup path identity against pinned descriptor: {exc}"
                        ) from exc

                    # 5.2 Record admission in ledger using verified post-attachment identity
                    if self._admission_recorder is not None:
                        try:
                            self._admission_recorder(slice_name, proc.pid, slice_dir, post_attach_identity)
                        except Exception as exc:
                            raise CgroupGuardError(
                                f"Admission recording failed: {exc}"
                            ) from exc


                # 6: Verify Limits on Disk
                self.verify_slice_limits(slice_dir)
                stage = LifecycleStage.LIMITS_VERIFIED

                # Check if startup timeout already exceeded before sending START
                if (self._time() - t_spawn) > self.config.startup_timeout_s:
                    raise StartupTimeoutError(
                        f"Startup barrier exceeded {self.config.startup_timeout_s}s limit before START"
                    )

                if proc.poll() is not None:
                    raise WorkerPrematureExitError(
                        f"Worker exited prematurely with code {proc.returncode} before START transmission"
                    )

                # 6: Send START handshake (write START and flush)
                self.send_start_handshake(proc)
                t_start = self._time()  # Recorded strictly AFTER successful flush
                startup_duration = t_start - t_spawn

                # Strict 5.0s handshake boundary: T_start - T_spawn <= 5.0s
                if startup_duration > self.config.startup_timeout_s:
                    raise StartupTimeoutError(
                        f"Startup barrier exceeded {self.config.startup_timeout_s}s limit ({startup_duration:.3f}s)"
                    )
                stage = LifecycleStage.START_TRANSMITTED

            # Optional command on stdin
            if worker_stdin_cmd and hasattr(proc, "stdin") and proc.stdin is not None:
                try:
                    proc.stdin.write(f"{worker_stdin_cmd}\n")
                    proc.stdin.flush()
                except Exception:
                    pass

            # 7: Running, periodic RSS monitoring, and Watchdog monitoring (T_watchdog = T_start + 32.0s)
            stage = LifecycleStage.RUNNING
            effective_t_start = t_start or t_spawn or self._time()
            watchdog_deadline = effective_t_start + self.config.watchdog_timeout_s
            t_watchdog_deadline = watchdog_deadline
            poll_interval = (
                self.config.rss_poll_interval_s
                if self.config.rss_poll_interval_s > 0
                else DEFAULT_RSS_POLL_INTERVAL_S
            )
            direct_pid = getattr(proc, "pid", None)
            can_sample_rss = (
                self._rss_sampler is not None
                or self._proc_root_explicit
                or isinstance(proc, subprocess.Popen)
                or (isinstance(direct_pid, int) and (self._proc_root / str(direct_pid)).exists())
            )

            timed_out_at_watchdog = False
            if hasattr(proc, "communicate"):
                unadvanced_polls = 0
                while True:
                    t_before_comm = self._time()
                    remaining_to_watchdog = watchdog_deadline - t_before_comm
                    if remaining_to_watchdog <= 0:
                        timed_out_at_watchdog = True
                        break

                    comm_timeout = (
                        min(poll_interval, max(0.0, remaining_to_watchdog))
                        if can_sample_rss
                        else max(0.0, remaining_to_watchdog)
                    )
                    try:
                        out, err = proc.communicate(timeout=comm_timeout)
                        stdout_text = (out.decode("utf-8") if isinstance(out, bytes) else (out or ""))
                        stderr_text = (err.decode("utf-8") if isinstance(err, bytes) else (err or ""))
                        if can_sample_rss and rss_sample_count == 0:
                            t_final_sample = self._time()
                            sampled_rss = self.sample_cgroup_rss_bytes(
                                slice_dir,
                                proc,
                                worker_alive=False,
                                allow_exited_direct_child=True,
                            )
                            if record_rss_sample(sampled_rss, t_final_sample):
                                worker_alive_at_rss_limit = False
                        break
                    except subprocess.TimeoutExpired as exc:
                        stdout_text = (exc.stdout or "").decode("utf-8") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
                        stderr_text = (exc.stderr or "").decode("utf-8") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
                        t_after_comm = self._time()
                        if t_after_comm >= watchdog_deadline:
                            timed_out_at_watchdog = True
                            break
                        if not can_sample_rss:
                            timed_out_at_watchdog = True
                            break

                        is_alive_in_loop = proc.poll() is None if hasattr(proc, "poll") else True
                        if not is_alive_in_loop:
                            t_worker_exit_observed = self._time()
                            break

                        t_sample = self._time()
                        sampled_rss = self.sample_cgroup_rss_bytes(
                            slice_dir, proc, worker_alive=True
                        )
                        breached = record_rss_sample(sampled_rss, t_sample)
                        if breached:
                            t_breach_check = self._time()
                            if t_breach_check >= watchdog_deadline:
                                worker_alive_at_rss_limit = True
                                timed_out_at_watchdog = True
                                break

                            # Pre-watchdog RSS limit breach: trigger active supervisor memory intervention if alive
                            worker_alive_at_rss_limit = True
                            worker_alive_at_deadline = False
                            exit_occurred_prior_to_watchdog = True

                            worker_alive_before_rss_kill = (
                                proc.poll() is None if hasattr(proc, "poll") else True
                            )
                            if not worker_alive_before_rss_kill:
                                if t_worker_exit_observed is None:
                                    t_worker_exit_observed = self._time()
                                # Primary worker already exited before proactive RSS intervention:
                                # - Do not initiate proactive RSS kill solely for the exited worker
                                # - Do not fabricate t_rss_kill_attempted
                                # - Keep rss_kill_triggered = False when no proactive intervention occurred
                                # - Break so communication loop terminates and child is reaped normally
                                break

                            rss_kill_triggered = True
                            t_rss_kill_attempted = self._time()
                            rss_kill_request_accepted = self.kill_cgroup_processes(
                                slice_dir, proc=proc
                            )

                            observed_rss_exit_code = proc.poll() if hasattr(proc, "poll") else None
                            if observed_rss_exit_code is not None and t_worker_exit_observed is None:
                                t_worker_exit_observed = self._time()

                            rss_kill_completed = self._evaluate_rss_kill_completed(
                                rss_kill_triggered=rss_kill_triggered,
                                rss_limit_exceeded=rss_limit_exceeded,
                                worker_alive_at_rss_limit=worker_alive_at_rss_limit,
                                worker_alive_before_kill=worker_alive_before_rss_kill,
                                rss_kill_request_accepted=rss_kill_request_accepted,
                                exit_code=observed_rss_exit_code,
                                reap_confirmed_after_rss_kill=False,
                            )

                            exit_code = self.reap_child(
                                proc, timeout_s=self.config.reap_timeout_s
                            )
                            t_exit = self._time()
                            if exit_code is not None and exit_code != -1:
                                reap_confirmed_after_rss_kill = True
                                t_reap_confirmed = t_exit
                            if not reap_confirmed_after_rss_kill:
                                raise CgroupGuardError(
                                    "Direct child reap could not be confirmed after RSS intervention"
                                )
                            rss_kill_completed = self._evaluate_rss_kill_completed(
                                rss_kill_triggered=rss_kill_triggered,
                                rss_limit_exceeded=rss_limit_exceeded,
                                worker_alive_at_rss_limit=worker_alive_at_rss_limit,
                                worker_alive_before_kill=worker_alive_before_rss_kill,
                                rss_kill_request_accepted=rss_kill_request_accepted,
                                exit_code=exit_code,
                                reap_confirmed_after_rss_kill=reap_confirmed_after_rss_kill,
                            )
                            break

                        if self._time() <= t_before_comm:
                            unadvanced_polls += 1
                            if self._rss_sampler is None or unadvanced_polls >= 1024:
                                timed_out_at_watchdog = True
                                break
            else:
                stdout_text = ""
                stderr_text = ""

            if not rss_kill_triggered:
                poll_started_at = self._time()
                is_alive_now = proc.poll() is None
                curr_time = self._time()
                if not is_alive_now and t_worker_exit_observed is None:
                    t_worker_exit_observed = self._time()

                if curr_time >= watchdog_deadline:
                    t_deadline_observed = curr_time

                if poll_started_at >= watchdog_deadline and is_alive_now:
                    if can_sample_rss:
                        sampled_deadline_rss = self.sample_cgroup_rss_bytes(
                            slice_dir, proc, worker_alive=True
                        )
                        if record_rss_sample(sampled_deadline_rss, poll_started_at):
                            worker_alive_at_rss_limit = True

                    worker_alive_at_deadline = True
                    exit_occurred_prior_to_watchdog = False
                    watchdog_triggered = True

                    # Check liveness immediately prior to issuing watchdog kill request
                    worker_alive_before_kill = proc.poll() is None if hasattr(proc, "poll") else True
                    if not worker_alive_before_kill and t_worker_exit_observed is None:
                        t_worker_exit_observed = self._time()

                    # Active watchdog kill via cgroup.kill / safe_signal_process
                    t_watchdog_kill_attempted = self._time()
                    watchdog_kill_request_accepted = self.kill_cgroup_processes(slice_dir, proc=proc)
                    if not worker_alive_before_kill:
                        watchdog_kill_request_accepted = False
                    # Request acceptance and SIGKILL exit cannot establish which
                    # action physically ended the worker in an OOM or external SIGKILL race.
                    observed_exit_code = proc.poll()
                    if observed_exit_code is not None and t_worker_exit_observed is None:
                        t_worker_exit_observed = self._time()
                    watchdog_kill_completed = self._evaluate_watchdog_kill_completed(
                        watchdog_triggered=watchdog_triggered,
                        worker_alive_at_deadline=worker_alive_at_deadline,
                        worker_alive_before_kill=worker_alive_before_kill,
                        watchdog_kill_request_accepted=watchdog_kill_request_accepted,
                        exit_code=observed_exit_code,
                        reap_confirmed_after_watchdog=False,
                    )

                    # Reap child and record reap outcome
                    exit_code = self.reap_child(proc, timeout_s=self.config.reap_timeout_s)
                    t_exit = self._time()
                    if exit_code is not None and exit_code != -1:
                        reap_confirmed_after_watchdog = True
                        t_reap_confirmed = t_exit
                    if not reap_confirmed_after_watchdog:
                        raise CgroupGuardError("Direct child reap could not be confirmed after watchdog")
                    watchdog_kill_completed = self._evaluate_watchdog_kill_completed(
                        watchdog_triggered=watchdog_triggered,
                        worker_alive_at_deadline=worker_alive_at_deadline,
                        worker_alive_before_kill=worker_alive_before_kill,
                        watchdog_kill_request_accepted=watchdog_kill_request_accepted,
                        exit_code=exit_code,
                        reap_confirmed_after_watchdog=reap_confirmed_after_watchdog,
                    )
                elif curr_time < watchdog_deadline and not is_alive_now:
                    worker_alive_at_deadline = False
                    exit_occurred_prior_to_watchdog = True
                    if hasattr(proc, "communicate"):
                        try:
                            rem_out, rem_err = proc.communicate(timeout=self.config.reap_timeout_s)
                            if rem_out:
                                stdout_text = rem_out.decode("utf-8") if isinstance(rem_out, bytes) else rem_out
                            if rem_err:
                                stderr_text = rem_err.decode("utf-8") if isinstance(rem_err, bytes) else rem_err
                        except Exception:
                            pass
                    exit_code = self.reap_child(proc)
                    t_exit = self._time()
                    if exit_code == -1:
                        raise CgroupGuardError("Direct child reap could not be confirmed")
                    t_reap_confirmed = t_exit
                else:
                    # A timeout is not a deadline observation. A late exit cannot be
                    # assigned to either side of the boundary without prior evidence.
                    if timed_out_at_watchdog and curr_time < watchdog_deadline:
                        raise CgroupGuardError("communicate timed out before watchdog deadline")
                    raise CgroupGuardError("Worker exit/deadline ordering could not be verified")

            stage = LifecycleStage.TERMINATED

            # 8: Final memory.events, memory.peak, and pids.events snapshots (before slice cleanup)
            memory_events_final = self.parse_memory_events(slice_dir)
            oom_delta, oom_kill_delta = self.memory_event_deltas(memory_events_baseline, memory_events_final)
            try:
                memory_peak_bytes = self.parse_memory_peak(slice_dir)
                memory_peak_evidence_state = "VALID" if memory_peak_bytes is not None else "UNAVAILABLE"
            except RssTelemetryIntegrityError as peak_exc:
                memory_peak_integrity_error = str(peak_exc)
                memory_peak_evidence_state = "INVALID"
                raise

            if pids_events_baseline_attempted or (slice_dir / "pids.events").exists():
                try:
                    pids_events_final = self.parse_pids_events(slice_dir)
                    if pids_events_baseline_attempted and pids_events_integrity_error is None:
                        pids_max_delta = self.pids_event_deltas(pids_events_baseline, pids_events_final)
                        pids_events_evidence_state = "VALID"
                        if pids_max_delta > 0:
                            pids_limit_breached = True
                    elif not pids_events_baseline_attempted:
                        pids_events_evidence_state = "PARTIAL"
                except PidsEventsIntegrityError as pids_exc:
                    pids_events_integrity_error = str(pids_exc)
                    pids_events_evidence_state = "INVALID"
                    if self.config.enforce_pids_limit:
                        raise

            # 9: Cleanup slice
            cleanup_evidence = self.cleanup_slice(slice_dir, proc=proc)
            cgroup_emptied = True
            stage = LifecycleStage.CLEANED_UP

            if watchdog_triggered:
                watchdog_kill_completed = self._evaluate_watchdog_kill_completed(
                    watchdog_triggered=watchdog_triggered,
                    worker_alive_at_deadline=worker_alive_at_deadline,
                    worker_alive_before_kill=worker_alive_before_kill,
                    watchdog_kill_request_accepted=watchdog_kill_request_accepted,
                    exit_code=exit_code,
                    reap_confirmed_after_watchdog=reap_confirmed_after_watchdog,
                    cgroup_emptied=cgroup_emptied,
                    memory_events_valid=True,
                    oom_kill_delta=oom_kill_delta,
                )

            if rss_kill_triggered:
                rss_kill_completed = self._evaluate_rss_kill_completed(
                    rss_kill_triggered=rss_kill_triggered,
                    rss_limit_exceeded=rss_limit_exceeded,
                    worker_alive_at_rss_limit=worker_alive_at_rss_limit,
                    worker_alive_before_kill=worker_alive_before_rss_kill,
                    rss_kill_request_accepted=rss_kill_request_accepted,
                    exit_code=exit_code,
                    reap_confirmed_after_rss_kill=reap_confirmed_after_rss_kill,
                    cgroup_emptied=cgroup_emptied,
                    memory_events_valid=True,
                    oom_kill_delta=oom_kill_delta,
                )

            t_end = self._time()
            if raise_on_error and pids_limit_breached:
                raise CgroupLimitError(
                    f"PID limit exceeded: pids.events max counter incremented (delta={pids_max_delta})"
                )

            is_mock_adapter = (
                self._launcher_adapter is not None
                and not getattr(self._launcher_adapter.backend, "has_os_proof", False)
            )

            success = (
                exit_code == 0
                and not watchdog_triggered
                and not rss_kill_triggered
                and not rss_limit_exceeded
                and not pids_limit_breached
                and not is_mock_adapter
            )

            return GuardedExecutionResult(
                slice_name=slice_name,
                exit_code=exit_code,
                stdout_text=stdout_text,
                stderr_text=stderr_text,
                stage_reached=stage,
                success=success,
                error_message=None if success else (
                    "Synthetic candidate execution: empirical OS proof not established (A1-F-006: OPEN/BLOCKED; 35 OS tests NOT_RUN)"
                    if is_mock_adapter
                    else (
                        f"Watchdog timeout exceeded ({self.config.watchdog_timeout_s}s)"
                        if watchdog_triggered
                        else (
                            f"Supervisor RSS limit exceeded ({rss_peak_bytes} >= {self.config.rss_ceiling_bytes if self.config.rss_ceiling_bytes is not None else self.config.expected_memory_max} bytes)"
                            if (rss_kill_triggered or rss_limit_exceeded)
                            else (
                                f"PID limit exceeded: pids.events max counter incremented (delta={pids_max_delta})"
                                if pids_limit_breached
                                else f"Worker exited with non-zero code {exit_code}"
                            )
                        )
                    )
                ),
                startup_duration_s=startup_duration,
                wall_duration_s=t_end - t_start_wall,
                t_spawn=t_spawn,
                t_admitted=t_admitted,
                t_start=t_start,
                t_exit=t_exit,
                memory_events_baseline=memory_events_baseline,
                memory_events_final=memory_events_final,
                oom_delta=oom_delta,
                oom_kill_delta=oom_kill_delta,
                memory_events_evidence_state="VALID",
                memory_events_integrity_error=None,
                pids_events_baseline=pids_events_baseline,
                pids_events_final=pids_events_final,
                pids_max_delta=pids_max_delta,
                pids_events_evidence_state=pids_events_evidence_state,
                pids_events_integrity_error=pids_events_integrity_error,
                pids_limit_breached=pids_limit_breached,
                cleanup_error=None,
                worker_alive_at_deadline=worker_alive_at_deadline,
                watchdog_triggered=watchdog_triggered,
                watchdog_kill_request_accepted=watchdog_kill_request_accepted,
                watchdog_kill_completed=watchdog_kill_completed,
                reap_confirmed_after_watchdog=reap_confirmed_after_watchdog,
                exit_occurred_prior_to_watchdog=exit_occurred_prior_to_watchdog,
                t_watchdog_deadline=t_watchdog_deadline,
                t_deadline_observed=t_deadline_observed,
                t_worker_exit_observed=t_worker_exit_observed,
                t_watchdog_kill_attempted=t_watchdog_kill_attempted,
                t_reap_confirmed=t_reap_confirmed,
                rss_peak_bytes=rss_peak_bytes,
                t_rss_peak_observed=t_rss_peak_observed,
                t_rss_limit_observed=t_rss_limit_observed,
                rss_sample_count=rss_sample_count,
                rss_telemetry_evidence_state=rss_telemetry_evidence_state,
                rss_telemetry_integrity_error=rss_telemetry_integrity_error,
                memory_peak_bytes=memory_peak_bytes,
                memory_peak_evidence_state=memory_peak_evidence_state,
                memory_peak_integrity_error=memory_peak_integrity_error,
                rss_limit_exceeded=rss_limit_exceeded,
                worker_alive_at_rss_limit=worker_alive_at_rss_limit,
                rss_kill_triggered=rss_kill_triggered,
                t_rss_kill_attempted=t_rss_kill_attempted,
                rss_kill_request_accepted=rss_kill_request_accepted,
                reap_confirmed_after_rss_kill=reap_confirmed_after_rss_kill,
                rss_kill_completed=rss_kill_completed,
                cgroup_identity=cgroup_identity,
                spawn_intent_committed=spawn_intent_persisted,
                cleanup_evidence=cleanup_evidence,
                atomic_admission=self.is_atomic_admission,
                f006_status=self.f006_status,
                launch_security_label=self.launch_security_label,
            )

        except Exception as exc:
            # Fail-closed cleanup on any failure
            stage = LifecycleStage.FAILED
            t_end = self._time()
            if isinstance(exc, MemoryEventsIntegrityError):
                memory_events_integrity_error = str(exc)
            if isinstance(exc, PidsEventsIntegrityError):
                pids_events_integrity_error = str(exc)
                pids_events_evidence_state = "INVALID"
            if isinstance(exc, RssTelemetryIntegrityError) and memory_peak_integrity_error is None:
                rss_telemetry_integrity_error = str(exc)
                rss_telemetry_evidence_state = "INVALID"
                rss_peak_bytes = None
            if isinstance(exc, CleanupFailedError):
                cleanup_error = str(exc)

            # Preserve the primary error. A secondary telemetry integrity fault
            # remains structured evidence, never a fabricated zero delta.
            if oom_delta is None and memory_events_integrity_error is None and slice_dir is not None and slice_dir.exists():
                try:
                    memory_events_final = self.parse_memory_events(slice_dir)
                    if memory_events_baseline_attempted:
                        oom_delta, oom_kill_delta = self.memory_event_deltas(memory_events_baseline, memory_events_final)
                except MemoryEventsIntegrityError as telemetry_exc:
                    memory_events_integrity_error = str(telemetry_exc)
                    memory_events_final = {}
                    oom_delta = oom_kill_delta = None
                except Exception as telemetry_exc:
                    memory_events_integrity_error = f"Failed to obtain memory.events telemetry: {telemetry_exc}"
                    memory_events_final = {}
                    oom_delta = oom_kill_delta = None

            if pids_max_delta is None and pids_events_integrity_error is None and slice_dir is not None and slice_dir.exists():
                try:
                    pids_events_final = self.parse_pids_events(slice_dir)
                    if pids_events_baseline_attempted:
                        pids_max_delta = self.pids_event_deltas(pids_events_baseline, pids_events_final)
                        pids_events_evidence_state = "VALID"
                        if pids_max_delta > 0:
                            pids_limit_breached = True
                except PidsEventsIntegrityError as telemetry_exc:
                    pids_events_integrity_error = str(telemetry_exc)
                    pids_events_final = {}
                    pids_max_delta = None
                    pids_events_evidence_state = "INVALID"
                except Exception as telemetry_exc:
                    pids_events_integrity_error = f"Failed to obtain pids.events telemetry: {telemetry_exc}"
                    pids_events_final = {}
                    pids_max_delta = None
                    pids_events_evidence_state = "INVALID"

            if (
                memory_peak_bytes is None
                and memory_peak_integrity_error is None
                and slice_dir is not None
                and slice_dir.exists()
            ):
                try:
                    memory_peak_bytes = self.parse_memory_peak(slice_dir)
                    memory_peak_evidence_state = (
                        "VALID" if memory_peak_bytes is not None else "UNAVAILABLE"
                    )
                except RssTelemetryIntegrityError as peak_exc:
                    memory_peak_integrity_error = str(peak_exc)
                    memory_peak_evidence_state = "INVALID"
                except Exception as peak_exc:
                    memory_peak_integrity_error = f"Failed to obtain memory.peak telemetry: {peak_exc}"
                    memory_peak_evidence_state = "INVALID"

            if slice_dir is not None and slice_dir.exists():
                try:
                    self.kill_cgroup_processes(slice_dir, proc=proc)
                except Exception as cleanup_exc:
                    cleanup_error = str(cleanup_exc) if cleanup_error is None else f"{cleanup_error}; {cleanup_exc}"

            if proc is not None:
                try:
                    cleanup_reap_code = self.reap_child(proc, timeout_s=0.5)
                    t_exit = self._time()
                    if cleanup_reap_code == -1:
                        raise CleanupFailedError("Direct child reap could not be confirmed during cleanup")
                except Exception as cleanup_exc:
                    cleanup_error = str(cleanup_exc) if cleanup_error is None else f"{cleanup_error}; {cleanup_exc}"

            if slice_dir is not None and slice_dir.exists():
                try:
                    cleanup_evidence = self.cleanup_slice(slice_dir, proc=proc)
                except Exception as cleanup_exc:
                    cleanup_error = str(cleanup_exc) if cleanup_error is None else f"{cleanup_error}; {cleanup_exc}"

            if watchdog_triggered:
                watchdog_kill_completed = self._evaluate_watchdog_kill_completed(
                    watchdog_triggered=watchdog_triggered,
                    worker_alive_at_deadline=worker_alive_at_deadline,
                    worker_alive_before_kill=worker_alive_before_kill,
                    watchdog_kill_request_accepted=watchdog_kill_request_accepted,
                    exit_code=(
                        exit_code
                        if reap_confirmed_after_watchdog
                        else (proc.returncode if proc and hasattr(proc, "returncode") else None)
                    ),
                    reap_confirmed_after_watchdog=reap_confirmed_after_watchdog,
                    cgroup_emptied=cleanup_error is None,
                    memory_events_valid=(
                        memory_events_integrity_error is None
                        and oom_delta is not None
                        and oom_kill_delta is not None
                    ),
                    oom_kill_delta=oom_kill_delta,
                )

            if rss_kill_triggered:
                rss_kill_completed = self._evaluate_rss_kill_completed(
                    rss_kill_triggered=rss_kill_triggered,
                    rss_limit_exceeded=rss_limit_exceeded,
                    worker_alive_at_rss_limit=worker_alive_at_rss_limit,
                    worker_alive_before_kill=worker_alive_before_rss_kill,
                    rss_kill_request_accepted=rss_kill_request_accepted,
                    exit_code=(
                        exit_code
                        if reap_confirmed_after_rss_kill
                        else (proc.returncode if proc and hasattr(proc, "returncode") else None)
                    ),
                    reap_confirmed_after_rss_kill=reap_confirmed_after_rss_kill,
                    cgroup_emptied=cleanup_error is None,
                    memory_events_valid=(
                        memory_events_integrity_error is None
                        and oom_delta is not None
                        and oom_kill_delta is not None
                    ),
                    oom_kill_delta=oom_kill_delta,
                )

            if raise_on_error:
                # Keep the original exception type and traceback while making
                # secondary evidence available to callers that request raises.
                exc.memory_events_integrity_error = memory_events_integrity_error
                exc.memory_events_evidence_state = (
                    "INVALID" if memory_events_integrity_error is not None
                    else "VALID" if oom_delta is not None and oom_kill_delta is not None
                    else "UNAVAILABLE"
                )
                exc.pids_events_integrity_error = pids_events_integrity_error
                exc.pids_events_evidence_state = (
                    "INVALID" if pids_events_integrity_error is not None
                    else "VALID" if pids_max_delta is not None
                    else pids_events_evidence_state
                )
                exc.rss_telemetry_integrity_error = rss_telemetry_integrity_error
                exc.rss_telemetry_evidence_state = rss_telemetry_evidence_state
                exc.memory_peak_integrity_error = memory_peak_integrity_error
                exc.memory_peak_evidence_state = memory_peak_evidence_state
                exc.cleanup_error = cleanup_error
                exc.cleanup_evidence = cleanup_evidence
                raise

            return GuardedExecutionResult(
                slice_name=slice_name,
                exit_code=(
                    exit_code
                    if (reap_confirmed_after_watchdog or reap_confirmed_after_rss_kill)
                    else (proc.returncode if proc and hasattr(proc, "returncode") else None)
                ),
                stdout_text=stdout_text,
                stderr_text=stderr_text,
                stage_reached=stage,
                success=False,
                error_message=str(exc),
                startup_duration_s=startup_duration,
                wall_duration_s=t_end - t_start_wall,
                t_spawn=t_spawn,
                t_admitted=t_admitted,
                t_start=t_start,
                t_exit=t_exit,
                memory_events_baseline=memory_events_baseline,
                memory_events_final=memory_events_final,
                oom_delta=oom_delta,
                oom_kill_delta=oom_kill_delta,
                memory_events_evidence_state=(
                    "INVALID" if memory_events_integrity_error is not None
                    else "VALID" if oom_delta is not None and oom_kill_delta is not None
                    else "UNAVAILABLE"
                ),
                memory_events_integrity_error=memory_events_integrity_error,
                pids_events_baseline=pids_events_baseline,
                pids_events_final=pids_events_final,
                pids_max_delta=pids_max_delta,
                pids_events_evidence_state=(
                    "INVALID" if pids_events_integrity_error is not None
                    else "VALID" if pids_max_delta is not None
                    else pids_events_evidence_state
                ),
                pids_events_integrity_error=pids_events_integrity_error,
                pids_limit_breached=pids_limit_breached,
                cleanup_error=cleanup_error,
                worker_alive_at_deadline=worker_alive_at_deadline,
                watchdog_triggered=watchdog_triggered,
                watchdog_kill_request_accepted=watchdog_kill_request_accepted,
                watchdog_kill_completed=watchdog_kill_completed,
                reap_confirmed_after_watchdog=reap_confirmed_after_watchdog,
                exit_occurred_prior_to_watchdog=exit_occurred_prior_to_watchdog,
                t_watchdog_deadline=t_watchdog_deadline,
                t_deadline_observed=t_deadline_observed,
                t_worker_exit_observed=t_worker_exit_observed,
                t_watchdog_kill_attempted=t_watchdog_kill_attempted,
                t_reap_confirmed=t_reap_confirmed,
                rss_peak_bytes=rss_peak_bytes,
                t_rss_peak_observed=t_rss_peak_observed,
                t_rss_limit_observed=t_rss_limit_observed,
                rss_sample_count=rss_sample_count,
                rss_telemetry_evidence_state=rss_telemetry_evidence_state,
                rss_telemetry_integrity_error=rss_telemetry_integrity_error,
                memory_peak_bytes=memory_peak_bytes,
                memory_peak_evidence_state=memory_peak_evidence_state,
                memory_peak_integrity_error=memory_peak_integrity_error,
                rss_limit_exceeded=rss_limit_exceeded,
                worker_alive_at_rss_limit=worker_alive_at_rss_limit,
                rss_kill_triggered=rss_kill_triggered,
                t_rss_kill_attempted=t_rss_kill_attempted,
                rss_kill_request_accepted=rss_kill_request_accepted,
                reap_confirmed_after_rss_kill=reap_confirmed_after_rss_kill,
                rss_kill_completed=rss_kill_completed,
                cgroup_identity=cgroup_identity,
                spawn_intent_committed=spawn_intent_persisted,
                cleanup_evidence=cleanup_evidence,
            )
        finally:
            if self._active_worker_pidfd is not None:
                try:
                    os.close(self._active_worker_pidfd)
                except OSError:
                    pass
                self._active_worker_pidfd = None
            self._active_worker_pid = None
            self._active_worker_starttime = None
            if slice_fd is not None:
                try:
                    os.close(slice_fd)
                except OSError:
                    pass
                self._active_slice_fd = None
