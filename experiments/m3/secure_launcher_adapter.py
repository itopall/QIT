"""Secure Launcher Adapter Contract and Lifecycle Integration for QIT M3/WP7 (A1-F-006).

This module defines the testable adapter interface and lifecycle contract connecting
`SecureLaunchProtocol` with `CgroupV2LifecycleGuard`. It binds the canonical 6-step
handshake sequence:

    Ledger commit (NORM-01)
      ↓
    Pinned cgroup dirfd / identity (NORM-03)
      ↓
    Limit verification on disk (NORM-03, F-007)
      ↓
    Launcher request (holding pre-exec synchronization barrier)
      ↓
    pidfd / starttime / admission verification (NORM-04)
      ↓
    Barrier GO (START authorized)

Guarantees & Invariants:
1. Escape Prohibition: Legacy subprocess.Popen -> cgroup.procs cannot be used for
   protected execution or to authorize START (LegacyLaunchEscapeError).
2. Data Source Boundary: Distinguishes untrusted caller-crafted mapping inputs from
   genuinely verified durable ledger receipts (NORM-01).
3. Candidate vs. Real Proof Boundary: Clone3 backend is explicitly marked as a synthetic
   candidate model; real OS kernel proof is strictly deferred to authorized milestones
   (A2-A5 NOT_AUTHORIZED, 35 OS tests NOT_RUN).
4. Zero Retries: Any pre-admission failure locks the protocol in a terminal BLOCKED_*
   state; no retries (NORM-08: max_retries = 0).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from experiments.m3.secure_launch_protocol import (
    CgroupIdentityMismatchError,
    DurableLedgerClassification,
    DurableLedgerCommitReceipt,
    FindingStatus,
    LaunchMechanismBackend,
    LaunchMode,
    LaunchProcessHandle,
    LaunchSecurityLabel,
    LegacyPopenLaunchBackend,
    MockClone3LauncherBackend,
    MockPreExecPipeLauncherBackend,
    MockSyntheticLedgerAdapter,
    PreAdmissionCrashError,
    PreAdmissionEOFError,
    PreAdmissionTimeoutError,
    SecureLaunchAuditRecord,
    SecureLaunchError,
    SecureLaunchProtocol,
    SecureLaunchState,
    SecureLaunchTransitionError,
    TrustedLedgerAdapter,
    WrongCgroupError,
)


# --- Adapter Specific Exceptions ---


class SecureLauncherAdapterError(SecureLaunchError):
    """Base exception for secure launcher adapter failures."""

    pass


class LegacyLaunchEscapeError(SecureLauncherAdapterError):
    """Raised when legacy Popen backend attempts to escape to protected execution or issue START."""

    pass


class SecureLaunchRequiredError(LegacyLaunchEscapeError):
    """Raised when protected execution is attempted without a verified secure launcher adapter (A1-F-006 fail-closed)."""

    pass


class MockBackendEscalationError(SecureLauncherAdapterError):
    """Raised when a mock/synthetic backend is escalated to protected execution without real OS proof."""

    pass


class AdapterReuseError(SecureLaunchTransitionError, SecureLauncherAdapterError):
    """Raised when an adapter, receipt, or handle is reused across multiple launches (NORM-08: zero reuse / max_retries=0)."""

    pass


class FDLeakDetectedError(SecureLauncherAdapterError):
    """Raised when unapproved inherited file descriptors are detected in child prior to admission (A1-F-008)."""

    pass


class PIDReuseDetectedError(SecureLauncherAdapterError):
    """Raised when process starttime or pidfd fails to match the launched process, indicating PID reuse."""

    pass


class IdentityABADetectedError(SecureLauncherAdapterError):
    """Raised when cgroup inode, mount_id, or boot_id diverges across admission verification (ABA)."""

    pass


class BarrierReleaseFailedError(SecureLauncherAdapterError):
    """Raised when the pre-exec synchronization barrier fails to release (False or exception)."""

    pass


# Global registry of consumed receipts to prevent receipt reuse across adapter instances (NORM-08)
_CONSUMED_RECEIPT_REGISTRY: set[str] = set()


def clear_consumed_receipt_registry() -> None:
    """Clear the consumed receipt registry (for testing purposes)."""
    _CONSUMED_RECEIPT_REGISTRY.clear()


# --- Request and Result Data Models ---


@dataclass(frozen=True)
class SecureLaunchRequest:
    """Request packet containing all parameters required for a secure process launch."""

    cmd: Sequence[str]
    case_id: str
    slice_name: str
    slice_dir: Path
    env: Mapping[str, str] | None = None
    expected_ppid: int | None = None
    slice_fd: int | None = None
    durable_ledger_proof: Any = None
    require_durable_ledger: bool = False
    pids_max: int | None = None
    require_pids_limit: bool = True
    expected_memory_max: int | None = None
    expected_swap_max: int | None = None


@dataclass(frozen=True)
class SecureLaunchResult:
    """Result of a completed and verified secure process launch."""

    handle: LaunchProcessHandle
    pid: int
    starttime: int
    cgroup_identity: Any
    protocol_state: SecureLaunchState
    security_label: LaunchSecurityLabel
    is_start_authorized: bool
    t_spawn_intent_utc: str | None = None
    t_admitted_utc: str | None = None
    audit_trail: Sequence[SecureLaunchAuditRecord] = field(default_factory=tuple)


# --- Adapter Interface Contract ---


class SecureLauncherAdapterContract(ABC):
    """Abstract interface for adapters connecting supervisors to the secure launch protocol."""

    @property
    @abstractmethod
    def protocol(self) -> SecureLaunchProtocol:
        """The underlying SecureLaunchProtocol state machine instance."""
        pass

    @property
    @abstractmethod
    def backend(self) -> LaunchMechanismBackend:
        """Configured launch mechanism backend."""
        pass

    @property
    @abstractmethod
    def is_authorized_for_start(self) -> bool:
        """Whether this adapter's backend is authorized to issue START."""
        pass

    @property
    @abstractmethod
    def security_label(self) -> LaunchSecurityLabel:
        """Security classification of this adapter."""
        pass

    @property
    @abstractmethod
    def allow_synthetic_mode(self) -> bool:
        """Whether explicitly marked synthetic mock mode is active."""
        pass

    @abstractmethod
    def execute_launch_handshake(self, request: SecureLaunchRequest) -> SecureLaunchResult:
        """Execute the complete canonical 6-step handshake sequence.
        
        Must fail-closed on any error or policy violation.
        """
        pass


# --- Concrete Implementation ---


class SecureLauncherLifecycleAdapter(SecureLauncherAdapterContract):
    """Production and synthetic lifecycle adapter connecting CgroupV2LifecycleGuard to SecureLaunchProtocol.

    Coordinates the 6-step handshake:
    1. commit_intent (NORM-01)
    2. pin_cgroup_identity (NORM-03)
    3. verify_limits (NORM-03, F-007)
    4. request_launch (holding pre-exec barrier)
    5. verify_admission (NORM-04)
    6. authorize_start / release barrier (GO)
    """

    def __init__(
        self,
        backend: LaunchMechanismBackend | None = None,
        *,
        ledger_adapter: TrustedLedgerAdapter | None = None,
        allow_synthetic_mode: bool = False,
        allow_legacy_escape: bool = False,
        identity_acquirer: Callable[[Path], Any] | None = None,
        limits_verifier: Callable[[Path, int | None], tuple[bool, bool, bool]] | None = None,
        procs_reader: Callable[[Path], Sequence[int | str]] | None = None,
        starttime_getter: Callable[[int], int | None] | None = None,
        # Synthetic Negative Simulation Knobs:
        simulate_wrong_cgroup: bool = False,
        simulate_fd_leak: bool = False,
        simulate_identity_aba: bool = False,
        simulate_pid_reuse: bool = False,
        simulate_barrier_failure: bool = False,
        simulate_barrier_exception: bool = False,
    ) -> None:
        self._backend: LaunchMechanismBackend = backend or LegacyPopenLaunchBackend()
        self._ledger_adapter: TrustedLedgerAdapter | None = ledger_adapter
        self._allow_synthetic_mode: bool = allow_synthetic_mode
        self._allow_legacy_escape: bool = allow_legacy_escape

        self._protocol: SecureLaunchProtocol = SecureLaunchProtocol(
            backend=self._backend,
            ledger_adapter=self._ledger_adapter,
            allow_synthetic_mode=self._allow_synthetic_mode,
        )

        self._identity_acquirer = identity_acquirer
        self._limits_verifier = limits_verifier
        self._procs_reader = procs_reader
        self._starttime_getter = starttime_getter

        # Negative test simulation knobs
        self.simulate_wrong_cgroup = simulate_wrong_cgroup
        self.simulate_fd_leak = simulate_fd_leak
        self.simulate_identity_aba = simulate_identity_aba
        self.simulate_pid_reuse = simulate_pid_reuse
        self.simulate_barrier_failure = simulate_barrier_failure
        self.simulate_barrier_exception = simulate_barrier_exception

        # Internal state
        self._pinned_identity: Any | None = None
        self._last_result: SecureLaunchResult | None = None
        self._has_executed: bool = False

    @property
    def protocol(self) -> SecureLaunchProtocol:
        return self._protocol

    @property
    def backend(self) -> LaunchMechanismBackend:
        return self._backend

    @property
    def is_authorized_for_start(self) -> bool:
        # In protected mode (not allow_synthetic_mode), no backend can claim authorization
        # solely on self-reported booleans without empirical OS proof. Under A1, all backends
        # lack OS proof (35 OS tests NOT_RUN; F-006 OPEN/BLOCKED).
        if not self._allow_synthetic_mode:
            return False
        return getattr(self._backend, "is_authorized_for_start", False)

    @property
    def security_label(self) -> LaunchSecurityLabel:
        return self._backend.security_label

    @property
    def allow_synthetic_mode(self) -> bool:
        return self._allow_synthetic_mode

    @property
    def last_result(self) -> SecureLaunchResult | None:
        return self._last_result

    def execute_launch_handshake(self, request: SecureLaunchRequest) -> SecureLaunchResult:
        """Execute the full canonical 6-step pre-admission handshake sequence."""
        # Check single-shot adapter reuse (NORM-08: zero reuse / max_retries=0)
        if self._has_executed:
            raise AdapterReuseError(
                "Adapter reuse prohibited: SecureLauncherLifecycleAdapter is a single-shot "
                "contract and cannot be reused across multiple launches (NORM-08: zero reuse / max_retries=0)"
            )
        self._has_executed = True

        # Check receipt reuse across launches
        if request.durable_ledger_proof is not None:
            receipt_id = getattr(request.durable_ledger_proof, "receipt_id", None) or str(request.durable_ledger_proof)
            if receipt_id in _CONSUMED_RECEIPT_REGISTRY:
                raise AdapterReuseError(
                    f"Receipt reuse prohibited: receipt '{receipt_id}' has already been consumed (NORM-08: max_retries=0)"
                )
            _CONSUMED_RECEIPT_REGISTRY.add(receipt_id)

        # Isolation check: synthetic mode must never target real OS / host cgroup or proc paths
        if self._allow_synthetic_mode:
            raw_path_str = str(request.slice_dir)
            if raw_path_str.startswith("/sys") or raw_path_str.startswith("/proc"):
                self._protocol._fail_closed(
                    SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                    f"Mock isolation violation: synthetic mode cannot target real host OS path '{raw_path_str}'",
                )
                raise SecureLauncherAdapterError(
                    f"Mock isolation violation: synthetic mode cannot target real host OS path '{raw_path_str}'"
                )

        # 0. Legacy Escape Check
        # allow_legacy_escape can NEVER provide a security bypass in protected mode (not allow_synthetic_mode)
        if self._backend.mode == LaunchMode.LEGACY_POPEN:
            if not self._allow_synthetic_mode or not self._allow_legacy_escape:
                self._protocol._fail_closed(
                    SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                    "Protected launch rejected: backend is LEGACY_POPEN (A1-F-006: OPEN/BLOCKED). "
                    "Legacy Popen escape to protected execution is strictly prohibited.",
                )
                raise LegacyLaunchEscapeError(
                    "Protected launch rejected: legacy subprocess.Popen cannot be used for "
                    "protected execution (A1-F-006: OPEN/BLOCKED)"
                )

        # Step 1: Commit Pre-Spawn Intent (NORM-01)
        proof = request.durable_ledger_proof
        if proof is None and self._allow_synthetic_mode and isinstance(self._ledger_adapter, MockSyntheticLedgerAdapter):
            proof = self._ledger_adapter.create_mock_receipt(request.case_id, request.slice_name)

        self._protocol.commit_intent(
            case_id=request.case_id,
            slice_name=request.slice_name,
            durable_ledger_proof=proof,
            require_durable_ledger=request.require_durable_ledger,
        )

        # Step 2: Pin Cgroup Identity (NORM-03)
        identity = self._acquire_identity(request.slice_dir, request.slice_fd)
        self._protocol.pin_cgroup_identity(identity)
        self._pinned_identity = identity

        # Step 3: Verify Limits on Disk (NORM-03 / F-007)
        # Default expected memory and swap to canonical QIT limit profile (1 GiB memory / 0 swap) if not specified
        expected_mem = (
            request.expected_memory_max
            if request.expected_memory_max is not None
            else 1073741824
        )
        expected_swap = (
            request.expected_swap_max
            if request.expected_swap_max is not None
            else 0
        )
        mem_ok, swap_ok, pids_ok = self._verify_limits_on_disk(
            request.slice_dir,
            request.pids_max,
            expected_mem,
            expected_swap,
        )
        self._protocol.verify_limits(
            memory_max_verified=mem_ok,
            swap_max_verified=swap_ok,
            pids_max_verified=pids_ok,
            require_pids_limit=request.require_pids_limit,
        )

        # Step 4: Request Process Launch (holding pre-exec barrier)
        handle = self._protocol.request_launch(
            cmd=request.cmd,
            env=request.env,
            expected_ppid=request.expected_ppid,
        )

        # Step 4b: Check for File Descriptor Leaks (A1-F-008)
        if self.simulate_fd_leak:
            self._protocol._fail_closed(
                SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
                "FD leak detected in child process: unapproved descriptors open (A1-F-008)",
            )
            raise FDLeakDetectedError(
                "Unapproved file descriptor leak detected prior to admission (A1-F-008)"
            )

        # Step 5: Verify Admission (NORM-04)
        # Note: In-memory simulation / kernel manages membership; no filesystem mutation during handshake.
        starttime = self._resolve_starttime(handle)
        if self.simulate_pid_reuse:
            # Simulate PID reuse by corrupting observed starttime
            observed_starttime = (starttime or 1000) + 999999
        else:
            observed_starttime = starttime

        observed_identity = self._resolve_observed_identity(request.slice_dir, request.slice_fd)
        observed_procs = self._read_cgroup_procs(request.slice_dir, handle.pid)

        self._protocol.verify_admission(
            pid=handle.pid,
            observed_cgroup_procs=observed_procs,
            observed_identity=observed_identity,
            starttime=observed_starttime,
        )

        # Step 6: Release Barrier & Authorize START (GO)
        if self.simulate_barrier_failure:
            if hasattr(self._backend, "simulate_barrier_failure"):
                setattr(self._backend, "simulate_barrier_failure", True)
        if self.simulate_barrier_exception:
            if hasattr(self._backend, "simulate_barrier_exception"):
                setattr(self._backend, "simulate_barrier_exception", True)

        try:
            self._protocol.authorize_start()
        except SecureLaunchError as exc:
            if "barrier release" in str(exc).lower():
                raise BarrierReleaseFailedError(str(exc)) from exc
            raise

        now_utc = datetime.now(timezone.utc).isoformat()
        result = SecureLaunchResult(
            handle=handle,
            pid=handle.pid,
            starttime=observed_starttime or 0,
            cgroup_identity=identity,
            protocol_state=self._protocol.state,
            security_label=self.security_label,
            is_start_authorized=self._protocol.is_start_authorized,
            t_spawn_intent_utc=now_utc,
            t_admitted_utc=now_utc,
            audit_trail=self._protocol.audit_trail,
        )
        self._last_result = result
        return result

    # --- Helper Methods ---

    def _acquire_identity(self, slice_dir: Path, slice_fd: int | None = None) -> Any:
        if self._identity_acquirer is not None:
            val = self._identity_acquirer(slice_dir)
            if val is None:
                raise SecureLauncherAdapterError("Identity acquirer returned None; fail-closed")
            return val

        if not self._allow_synthetic_mode:
            raise SecureLauncherAdapterError(
                "Fail-closed: cgroup identity acquirer required in protected mode; "
                "synthetic fallback prohibited (NORM-03)"
            )

        # Synthetic fallback identity tuple ONLY when explicitly enabled in mock test mode
        return _MockCgroupIdentity(
            cgroup_boot_id="boot-synth-001",
            cgroup_mount_id=42,
            cgroup_ino=12345,
            cgroup_nonce="nonce-synth-001",
        )

    def _resolve_observed_identity(self, slice_dir: Path, slice_fd: int | None = None) -> Any:
        if self.simulate_identity_aba:
            # Simulate inode divergence (ABA replacement)
            return _MockCgroupIdentity(
                cgroup_boot_id="boot-synth-001",
                cgroup_mount_id=42,
                cgroup_ino=99999,  # Divergent inode!
                cgroup_nonce="nonce-synth-001",
            )
        return self._acquire_identity(slice_dir, slice_fd)

    def _verify_limits_on_disk(
        self,
        slice_dir: Path,
        pids_max: int | None = None,
        expected_mem: int | None = None,
        expected_swap: int | None = None,
        *,
        expected_swap_max: int | None = None,
    ) -> tuple[bool, bool, bool]:
        eff_swap = expected_swap_max if expected_swap_max is not None else expected_swap
        if self._limits_verifier is not None:
            return self._limits_verifier(slice_dir, pids_max)

        def _verify_single_limit(filename: str, expected_val: int | None) -> bool:
            if expected_val is None:
                # Fail-closed: An explicit expected budget is mandatory; arbitrary positive number is not proof (Review 2 #3)
                return False
            path = slice_dir / filename
            if not path.is_file():
                return False
            try:
                text = path.read_text(encoding="utf-8").strip()
                if not text or text == "max":
                    return False
                return int(text) == expected_val
            except Exception:
                return False

        mem_ok = _verify_single_limit("memory.max", expected_mem)
        swap_ok = _verify_single_limit("memory.swap.max", eff_swap)
        pids_ok = _verify_single_limit("pids.max", pids_max)

        return mem_ok, swap_ok, pids_ok

    def _resolve_starttime(self, handle: LaunchProcessHandle) -> int | None:
        if self._starttime_getter is not None:
            st = self._starttime_getter(handle.pid)
            if st is not None:
                return st
            if not self._allow_synthetic_mode:
                raise PIDReuseDetectedError(
                    "Fail-closed: starttime_getter returned None; self-declared handle.starttime "
                    "cannot serve as verified OS starttime proof in protected mode (NORM-04)"
                )

        if not self._allow_synthetic_mode:
            raise PIDReuseDetectedError(
                "Fail-closed: starttime verification from OS kernel required in protected mode; "
                "self-declared handle.starttime fallback is strictly prohibited (NORM-04)"
            )

        # Synthetic mock mode ONLY: fallback to handle.starttime
        return handle.starttime

    def _read_cgroup_procs(self, slice_dir: Path, pid: int) -> Sequence[int | str]:
        if self.simulate_wrong_cgroup:
            return [999999]

        if self._procs_reader is not None:
            return self._procs_reader(slice_dir)

        procs_file = slice_dir / "cgroup.procs"
        if procs_file.is_file():
            try:
                lines = procs_file.read_text(encoding="utf-8").strip().splitlines()
                pids = [int(l.strip()) for l in lines if l.strip().isdigit()]
                if pids:
                    return pids
            except Exception:
                pass

        if not self._allow_synthetic_mode:
            # Protected mode: missing or unreadable cgroup.procs must return empty list (fail-closed)
            return []

        # Synthetic mock mode ONLY: default to containing launched pid if file doesn't exist
        return [pid]


@dataclass(frozen=True)
class _MockCgroupIdentity:
    cgroup_boot_id: str
    cgroup_mount_id: int
    cgroup_ino: int
    cgroup_nonce: str
