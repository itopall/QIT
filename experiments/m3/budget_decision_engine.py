"""QIT Milestone M3 / Track 4 — Pure Budget Decision Engine (WP7.1-04A).

Pure, deterministic, in-memory synthetic decision engine implementing the authoritative
decision matrix (M-01 to M-13) and precedence rules under:
- Binding Contract: QIT-M3-WP7-CONTRACT-01 v1.0.1 (docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md)
- Limited Clarification: Clarification Addendum v1 (docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0_1_CLARIFICATION_ADDENDUM_V1.md)
- Architectural Decisions: DEC-0022 (sources/decisions/DEC-0022-m3-wp7-budget-guard-architecture.md)

Strict Constraints & Boundaries:
- Zero Subprocess / Execution: Does NOT spawn workers, send OS signals, or execute solvers/oracles.
- Zero cgroup / OS Mutation: Does NOT read/write filesystem cgroup controllers.
- Pure In-Memory Arithmetic: Computes deterministic terminal state from injected synthetic evidence.
- Full Telemetry Segregation: Separates status, sub-status, termination_reason, and resource_violation.
- F-01 Option A Alignment: In ambiguous OOM/watchdog overlap without causal proof,
  assigns status=MEMORY_LIMIT_EXCEEDED, resource_violation=MEMORY_LIMIT_CGROUP_OOM_KILL,
  termination_reason=UNKNOWN_TERMINATION, and leaves terminal sub-status unassigned (None).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping


# --- Threshold Constants ---
STARTUP_TIMEOUT_LIMIT_S: float = 5.0
POLICY_TIMEOUT_LIMIT_S: float = 30.0
WATCHDOG_TIMEOUT_LIMIT_S: float = 32.0
MEMORY_CEILING_BYTES: int = 1073741824  # 1 GiB = 1024 MiB


# --- Canonical Enums (Contract Section 5.4, 5.5, 7.1) ---


class TerminalStatus(str, Enum):
    """Authoritative top-level status for SQLite case_records and benchmark runs."""

    COMPLETED = "COMPLETED"
    TIMEOUT = "TIMEOUT"
    MEMORY_LIMIT_EXCEEDED = "MEMORY_LIMIT_EXCEEDED"
    FAILED = "FAILED"
    CRASH_ABORTED = "CRASH_ABORTED"


class TerminationReason(str, Enum):
    """Physical mechanism of process cessation (Contract Section 5.4.1)."""

    EXIT_ZERO = "EXIT_ZERO"
    EXIT_NONZERO = "EXIT_NONZERO"
    SIGKILL_WATCHDOG = "SIGKILL_WATCHDOG"
    SIGKILL_STARTUP_TIMEOUT = "SIGKILL_STARTUP_TIMEOUT"
    SIGKILL_KERNEL_OOM = "SIGKILL_KERNEL_OOM"
    SIGKILL_SUPERVISOR_MEMORY = "SIGKILL_SUPERVISOR_MEMORY"
    WORKER_CRASH_SIGNAL = "WORKER_CRASH_SIGNAL"
    UNKNOWN_TERMINATION = "UNKNOWN_TERMINATION"


class ResourceViolation(str, Enum):
    """Independently verified evidence of constraint breach (Contract Section 5.4.2)."""

    NONE = "NONE"
    MEMORY_LIMIT_CGROUP_OOM_KILL = "MEMORY_LIMIT_CGROUP_OOM_KILL"
    MEMORY_LIMIT_RSS_PEAK = "MEMORY_LIMIT_RSS_PEAK"
    WALL_TIME_POLICY_EXCEEDED = "WALL_TIME_POLICY_EXCEEDED"
    WATCHDOG_TIMEOUT_EXCEEDED = "WATCHDOG_TIMEOUT_EXCEEDED"
    STARTUP_TIMEOUT_EXCEEDED = "STARTUP_TIMEOUT_EXCEEDED"


class SubStatus(str, Enum):
    """Sub-status / Failure code representing verified domain or failure reason."""

    SUCCESS = "SUCCESS"
    UNSAT = "UNSAT"
    TIMEOUT_POLICY_EXCEEDED = "TIMEOUT_POLICY_EXCEEDED"
    WATCHDOG_KILLED = "WATCHDOG_KILLED"
    KERNEL_OOM_KILLED = "KERNEL_OOM_KILLED"
    RSS_CEILING_EXCEEDED = "RSS_CEILING_EXCEEDED"
    UNKNOWN_TERMINATION = "UNKNOWN_TERMINATION"
    RESOURCE_GUARD_INIT_FAILED = "RESOURCE_GUARD_INIT_FAILED"
    RESOURCE_GUARD_INTEGRITY_ERROR = "RESOURCE_GUARD_INTEGRITY_ERROR"
    CLEANUP_FAILED = "CLEANUP_FAILED"
    WORKER_CRASHED = "WORKER_CRASHED"
    WORKER_ABNORMAL_EXIT = "WORKER_ABNORMAL_EXIT"
    ORACLE_VALIDATION_FAILED = "ORACLE_VALIDATION_FAILED"


# --- Synthetic Evidence Data Models ---


@dataclass(frozen=True)
class StartupEvidence:
    """Synthetic observations for worker spawn, cgroup admission, and START handshake."""

    t_spawn: float | None = None
    t_admitted: float | None = None
    t_start: float | None = None
    init_failed: bool = False
    init_error_message: str | None = None

    @property
    def startup_duration_s(self) -> float | None:
        """Completion measure is T_start - T_spawn (Addendum Section 2)."""
        if self.t_start is not None and self.t_spawn is not None:
            return self.t_start - self.t_spawn
        return None

    @property
    def is_timed_out(self) -> bool:
        """Startup timeout occurs strictly when T_start - T_spawn > 5.0 s."""
        duration = self.startup_duration_s
        if duration is not None:
            return duration > STARTUP_TIMEOUT_LIMIT_S
        return False


@dataclass(frozen=True)
class TimingEvidence:
    """Synthetic observations for problem setup, search, verification, and wall time."""

    c1_duration_ns: int | None = None
    c4_duration_ns: int | None = None
    c5_duration_ns: int | None = None
    proc_wall_s: float | None = None
    # Direct float overrides for convenience
    c4_s_override: float | None = None
    c5_s_override: float | None = None
    t_dynamic_s_override: float | None = None

    @property
    def c4_s(self) -> float | None:
        if self.c4_s_override is not None:
            return self.c4_s_override
        if self.c4_duration_ns is not None:
            return self.c4_duration_ns / 1_000_000_000.0
        return None

    @property
    def c5_s(self) -> float | None:
        if self.c5_s_override is not None:
            return self.c5_s_override
        if self.c5_duration_ns is not None:
            return self.c5_duration_ns / 1_000_000_000.0
        return None

    @property
    def t_dynamic_s(self) -> float | None:
        """Dynamic runtime invariant: T_dynamic = C4 + C5."""
        if self.t_dynamic_s_override is not None:
            return self.t_dynamic_s_override
        c4 = self.c4_s
        c5 = self.c5_s
        if c4 is not None and c5 is not None:
            return c4 + c5
        if c4 is not None:
            return c4
        return None

    @property
    def is_policy_timeout(self) -> bool:
        """Policy timeout occurs strictly when C4 > 30.0 s or T_dynamic > 30.0 s."""
        c4 = self.c4_s
        t_dyn = self.t_dynamic_s
        if c4 is not None and c4 > POLICY_TIMEOUT_LIMIT_S:
            return True
        if t_dyn is not None and t_dyn > POLICY_TIMEOUT_LIMIT_S:
            return True
        return False


@dataclass(frozen=True)
class WatchdogEvidence:
    """Synthetic observations regarding 32.0s watchdog deadline and kill action."""

    worker_alive_at_deadline: bool = False
    watchdog_triggered: bool = False
    watchdog_kill_completed: bool = False
    reap_confirmed_after_watchdog: bool = False
    # If the exit was independently verified to have occurred BEFORE watchdog trigger
    exit_occurred_prior_to_watchdog: bool = False


@dataclass(frozen=True)
class MemoryEvidence:
    """Synthetic observations for cgroup memory.events and supervisor RSS polling."""

    oom_kill_delta: int = 0
    oom_delta: int = 0
    rss_peak_bytes: int = 0
    active_rss_intervention: bool = False  # Supervisor killed at RSS >= 1 GiB before watchdog
    memory_events_valid: bool = True       # False if missing, unreadable, malformed, or missing counters
    integrity_error_message: str | None = None


@dataclass(frozen=True)
class ProcessExitEvidence:
    """Synthetic observations for worker exit code, signal, and reap state."""

    exit_code: int | None = None
    fatal_signal: int | None = None  # e.g., signal.SIGKILL (9), SIGSEGV (11)
    reaped: bool = True
    t_exit: float | None = None


@dataclass(frozen=True)
class OracleEvidence:
    """Synthetic domain oracle arbitration and certificate verification."""

    oracle_evaluated: bool = False
    oracle_validation_passed: bool = False
    is_feasible: int | None = None      # 1 = feasible, 0 = infeasible, None = invalid/untested
    certificate_valid: bool = False     # Complete solver certificate for exact UNSAT
    makespan: int | None = None
    oracle_error_message: str | None = None


@dataclass(frozen=True)
class CausalityEvidence:
    """Causal attribution between overlapping termination events (F-01)."""

    causality_established: bool = False
    proven_mechanism: str | None = None  # "KERNEL_OOM", "WATCHDOG", "SUPERVISOR_MEMORY", or None


@dataclass(frozen=True)
class InfrastructureEvidence:
    """Synthetic supervisor infrastructure and cleanup observations."""

    cleanup_failed: bool = False
    cleanup_error_message: str | None = None


@dataclass(frozen=True)
class BudgetDecisionInput:
    """Comprehensive input payload containing all synthetic evidence for a case."""

    case_id: str = "case_synthetic_01"
    manifest_id: str = "manifest_synthetic_01"
    startup: StartupEvidence = field(default_factory=StartupEvidence)
    timing: TimingEvidence = field(default_factory=TimingEvidence)
    watchdog: WatchdogEvidence = field(default_factory=WatchdogEvidence)
    memory: MemoryEvidence = field(default_factory=MemoryEvidence)
    exit_evidence: ProcessExitEvidence = field(default_factory=ProcessExitEvidence)
    oracle: OracleEvidence = field(default_factory=OracleEvidence)
    causality: CausalityEvidence = field(default_factory=CausalityEvidence)
    infrastructure: InfrastructureEvidence = field(default_factory=InfrastructureEvidence)


@dataclass(frozen=True)
class BudgetDecisionResult:
    """Authoritative, segregated terminal decision produced by BudgetDecisionEngine."""

    case_id: str
    manifest_id: str
    status: TerminalStatus
    sub_status: SubStatus | None
    termination_reason: TerminationReason
    resource_violation: ResourceViolation
    oom_delta: int
    oom_kill_delta: int
    rss_peak_bytes: int
    is_feasible: int | None = None
    makespan: int | None = None
    error_message: str | None = None

    def to_record_dict(self) -> dict[str, Any]:
        """Convert to ledger-compatible dictionary representation."""
        return {
            "case_id": self.case_id,
            "manifest_id": self.manifest_id,
            "status": self.status.value,
            "sub_status": self.sub_status.value if self.sub_status is not None else None,
            "termination_reason": self.termination_reason.value,
            "resource_violation": self.resource_violation.value,
            "oom_delta": self.oom_delta,
            "oom_kill_delta": self.oom_kill_delta,
            "rss_peak_bytes": self.rss_peak_bytes,
            "is_feasible": self.is_feasible,
            "makespan": self.makespan,
            "error_message": self.error_message,
        }


# --- Pure Budget Decision Engine Implementation ---


class PureBudgetDecisionEngine:
    """Deterministic, pure in-memory decision engine for WP7 budget guarding.

    Enforces the strict order of precedence (Contract Section 5.7):
    1. Precedence 1 (Infrastructure Fault):
       - RESOURCE_GUARD_INIT_FAILED (Startup timeout > 5.0s or init failure)
       - RESOURCE_GUARD_INTEGRITY_ERROR (Fail-closed memory.events unreadable/invalid)
       - CLEANUP_FAILED (Cgroup or process reap cleanup failure)
    2. Precedence 2 (Direct Physical Resource Breach):
       - MEMORY_LIMIT_EXCEEDED:
         * Kernel OOM-kill (oom_kill_delta > 0)
           -> If ambiguous overlap with watchdog and causality unproved:
              sub_status is None (F-01 Option A), termination_reason = UNKNOWN_TERMINATION
           -> If kernel OOM causality proved:
              sub_status = KERNEL_OOM_KILLED, termination_reason = SIGKILL_KERNEL_OOM
         * Supervisor active RSS ceiling (RSS >= 1 GiB with proactive kill before watchdog):
           sub_status = RSS_CEILING_EXCEEDED, termination_reason = SIGKILL_SUPERVISOR_MEMORY
    3. Precedence 3 (Time Truncation):
       - TIMEOUT:
         * Watchdog killed (proc_wall_s >= 32.0s with verified watchdog kill action)
           -> sub_status = WATCHDOG_KILLED, termination_reason = SIGKILL_WATCHDOG
         * Wall-time policy timeout (C4 > 30.0s or T_dynamic > 30.0s)
           -> sub_status = TIMEOUT_POLICY_EXCEEDED, resource_violation = WALL_TIME_POLICY_EXCEEDED
    4. Precedence 4 (Verified Feasibility):
       - COMPLETED (Oracle verified is_feasible == 1, T_dynamic <= 30.0s, exit code 0)
         -> sub_status = SUCCESS
    5. Precedence 5 (Certified Infeasibility):
       - COMPLETED (Exact refutation proof is_feasible == 0, certificate valid, exit code 0)
         -> sub_status = UNSAT
    6. Precedence 6 (Unclassified Failure):
       - FAILED (Oracle validation failure on exit 0 -> ORACLE_VALIDATION_FAILED)
       - FAILED (Worker crash signal -> WORKER_CRASHED or UNKNOWN_TERMINATION if allocation stall)
       - FAILED (Worker abnormal exit -> WORKER_ABNORMAL_EXIT or UNKNOWN_TERMINATION if stall)
       - FAILED (Unclassified cessation -> UNKNOWN_TERMINATION)
    """

    def decide(self, inp: BudgetDecisionInput) -> BudgetDecisionResult:
        """Evaluate synthetic evidence and produce an immutable terminal decision."""
        # ----------------------------------------------------------------------
        # Precedence 1: Infrastructure Faults
        # ----------------------------------------------------------------------

        # 1.1 Startup Handshake Failure / Timeout (M-10)
        # Rule: T_start - T_spawn <= 5.0s is valid. Strict > 5.0s is timeout.
        # If init failed within 5.0s, elapsed time violation is NOT asserted.
        if inp.startup.init_failed or inp.startup.is_timed_out:
            if inp.startup.is_timed_out:
                return BudgetDecisionResult(
                    case_id=inp.case_id,
                    manifest_id=inp.manifest_id,
                    status=TerminalStatus.FAILED,
                    sub_status=SubStatus.RESOURCE_GUARD_INIT_FAILED,
                    termination_reason=TerminationReason.SIGKILL_STARTUP_TIMEOUT,
                    resource_violation=ResourceViolation.STARTUP_TIMEOUT_EXCEEDED,
                    oom_delta=inp.memory.oom_delta,
                    oom_kill_delta=inp.memory.oom_kill_delta,
                    rss_peak_bytes=inp.memory.rss_peak_bytes,
                    error_message=inp.startup.init_error_message or "Startup handshake timed out (> 5.0 s)",
                )
            else:
                # Init failed within 5.0s (e.g. cgroup limit write error)
                return BudgetDecisionResult(
                    case_id=inp.case_id,
                    manifest_id=inp.manifest_id,
                    status=TerminalStatus.FAILED,
                    sub_status=SubStatus.RESOURCE_GUARD_INIT_FAILED,
                    termination_reason=self._resolve_observed_termination_reason(inp.exit_evidence),
                    resource_violation=ResourceViolation.NONE,
                    oom_delta=inp.memory.oom_delta,
                    oom_kill_delta=inp.memory.oom_kill_delta,
                    rss_peak_bytes=inp.memory.rss_peak_bytes,
                    error_message=inp.startup.init_error_message or "Startup initialization failed",
                )

        # 1.2 Memory Events Integrity Error (Fail-Closed, Contract Section 5.8)
        # Missing, unreadable, malformed, or incomplete memory.events data
        if not inp.memory.memory_events_valid:
            return BudgetDecisionResult(
                case_id=inp.case_id,
                manifest_id=inp.manifest_id,
                status=TerminalStatus.FAILED,
                sub_status=SubStatus.RESOURCE_GUARD_INTEGRITY_ERROR,
                termination_reason=self._resolve_observed_termination_reason(inp.exit_evidence),
                resource_violation=ResourceViolation.NONE,
                oom_delta=inp.memory.oom_delta,
                oom_kill_delta=inp.memory.oom_kill_delta,
                rss_peak_bytes=inp.memory.rss_peak_bytes,
                error_message=inp.memory.integrity_error_message or "memory.events read or parse integrity failure",
            )

        # A signal number and its reaped return code must describe the same exit.
        exit_code = inp.exit_evidence.exit_code
        fatal_signal = inp.exit_evidence.fatal_signal
        inconsistent_exit = (
            (fatal_signal is not None and (
                not isinstance(fatal_signal, int) or isinstance(fatal_signal, bool)
                or fatal_signal <= 0 or exit_code != -fatal_signal
            ))
            or (exit_code is not None and exit_code < 0 and fatal_signal != -exit_code)
        )
        inconsistent_rss = inp.memory.active_rss_intervention and (
            type(inp.memory.rss_peak_bytes) is not int
            or inp.memory.rss_peak_bytes < MEMORY_CEILING_BYTES
        )
        if inconsistent_exit or inconsistent_rss:
            return BudgetDecisionResult(
                case_id=inp.case_id,
                manifest_id=inp.manifest_id,
                status=TerminalStatus.FAILED,
                sub_status=SubStatus.RESOURCE_GUARD_INTEGRITY_ERROR,
                termination_reason=TerminationReason.UNKNOWN_TERMINATION,
                resource_violation=ResourceViolation.NONE,
                oom_delta=inp.memory.oom_delta,
                oom_kill_delta=inp.memory.oom_kill_delta,
                rss_peak_bytes=inp.memory.rss_peak_bytes,
                error_message=(
                    "Inconsistent or incomplete process exit evidence"
                    if inconsistent_exit else "Active RSS intervention lacks a verified 1 GiB measurement"
                ),
            )

        # Causality evidence integrity validation (Precedence 1)
        inconsistent_causality = False
        causality_error_msg = None
        if not isinstance(inp.causality, CausalityEvidence):
            inconsistent_causality = True
            causality_error_msg = "inp.causality must be a CausalityEvidence instance"
        elif inp.causality.causality_established:
            if inp.causality.proven_mechanism not in ("KERNEL_OOM", "SUPERVISOR_MEMORY", "WATCHDOG", "UNKNOWN"):
                inconsistent_causality = True
                causality_error_msg = f"Invalid proven_mechanism: {inp.causality.proven_mechanism}"
            elif inp.causality.proven_mechanism == "KERNEL_OOM" and (
                inp.memory.oom_kill_delta <= 0 or exit_code != -9 or fatal_signal != 9
            ):
                inconsistent_causality = True
                causality_error_msg = "Contradictory causality evidence: KERNEL_OOM claimed without verified oom_kill_delta > 0 and SIGKILL exit"
            elif inp.causality.proven_mechanism == "SUPERVISOR_MEMORY" and (
                type(inp.memory.rss_peak_bytes) is not int
                or inp.memory.rss_peak_bytes < MEMORY_CEILING_BYTES
                or exit_code != -9 or fatal_signal != 9
            ):
                inconsistent_causality = True
                causality_error_msg = "Contradictory causality evidence: SUPERVISOR_MEMORY claimed without verified 1 GiB RSS breach and SIGKILL exit"
            elif inp.causality.proven_mechanism == "WATCHDOG" and (
                not inp.watchdog.watchdog_triggered or exit_code != -9 or fatal_signal != 9
            ):
                inconsistent_causality = True
                causality_error_msg = "Contradictory causality evidence: WATCHDOG claimed without watchdog_triggered and SIGKILL exit"
        elif inp.causality.proven_mechanism is not None:
            inconsistent_causality = True
            causality_error_msg = "proven_mechanism must be None when causality_established is False"

        if inconsistent_causality:
            return BudgetDecisionResult(
                case_id=inp.case_id,
                manifest_id=inp.manifest_id,
                status=TerminalStatus.FAILED,
                sub_status=SubStatus.RESOURCE_GUARD_INTEGRITY_ERROR,
                termination_reason=TerminationReason.UNKNOWN_TERMINATION,
                resource_violation=ResourceViolation.NONE,
                oom_delta=inp.memory.oom_delta,
                oom_kill_delta=inp.memory.oom_kill_delta,
                rss_peak_bytes=inp.memory.rss_peak_bytes,
                error_message=causality_error_msg or "Inconsistent or unverified causality evidence",
            )

        # 1.3 Cleanup Failure
        if inp.infrastructure.cleanup_failed:
            return BudgetDecisionResult(
                case_id=inp.case_id,
                manifest_id=inp.manifest_id,
                status=TerminalStatus.FAILED,
                sub_status=SubStatus.CLEANUP_FAILED,
                termination_reason=self._resolve_observed_termination_reason(inp.exit_evidence),
                resource_violation=ResourceViolation.NONE,
                oom_delta=inp.memory.oom_delta,
                oom_kill_delta=inp.memory.oom_kill_delta,
                rss_peak_bytes=inp.memory.rss_peak_bytes,
                error_message=inp.infrastructure.cleanup_error_message or "Supervisor cgroup cleanup failure",
            )

        # ----------------------------------------------------------------------
        # Precedence 2: Direct Physical Resource Breach
        # ----------------------------------------------------------------------

        # 2.1 Direct Memory Breach via verified kernel OOM-kill (oom_kill_delta > 0)
        if inp.memory.oom_kill_delta > 0:
            has_watchdog_overlap = (
                inp.watchdog.watchdog_triggered
                or inp.watchdog.watchdog_kill_completed
                or inp.watchdog.worker_alive_at_deadline
            )
            is_sigkill = (
                inp.exit_evidence.exit_code == -9
                and inp.exit_evidence.fatal_signal == 9
            )
            proven_kernel = (
                inp.causality.causality_established
                and inp.causality.proven_mechanism == "KERNEL_OOM"
                and is_sigkill
            )

            # Scenario A3: Active RSS intervention + cgroup OOM
            if inp.memory.active_rss_intervention and not proven_kernel:
                return BudgetDecisionResult(
                    case_id=inp.case_id,
                    manifest_id=inp.manifest_id,
                    status=TerminalStatus.MEMORY_LIMIT_EXCEEDED,
                    sub_status=None,
                    termination_reason=TerminationReason.UNKNOWN_TERMINATION,
                    resource_violation=ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL,
                    oom_delta=inp.memory.oom_delta,
                    oom_kill_delta=inp.memory.oom_kill_delta,
                    rss_peak_bytes=inp.memory.rss_peak_bytes,
                    error_message="Active supervisor RSS intervention overlaps with cgroup OOM-kill",
                )

            # Scenario B1: Independently proven kernel OOM victim
            if proven_kernel:
                return BudgetDecisionResult(
                    case_id=inp.case_id,
                    manifest_id=inp.manifest_id,
                    status=TerminalStatus.MEMORY_LIMIT_EXCEEDED,
                    sub_status=SubStatus.KERNEL_OOM_KILLED,
                    termination_reason=TerminationReason.SIGKILL_KERNEL_OOM,
                    resource_violation=ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL,
                    oom_delta=inp.memory.oom_delta,
                    oom_kill_delta=inp.memory.oom_kill_delta,
                    rss_peak_bytes=inp.memory.rss_peak_bytes,
                    error_message="Linux kernel OOM-killer termination verified",
                )

            # Scenario B2: Kernel OOM and watchdog overlap (F-01 Option A)
            if has_watchdog_overlap:
                return BudgetDecisionResult(
                    case_id=inp.case_id,
                    manifest_id=inp.manifest_id,
                    status=TerminalStatus.MEMORY_LIMIT_EXCEEDED,
                    sub_status=None,
                    termination_reason=TerminationReason.UNKNOWN_TERMINATION,
                    resource_violation=ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL,
                    oom_delta=inp.memory.oom_delta,
                    oom_kill_delta=inp.memory.oom_kill_delta,
                    rss_peak_bytes=inp.memory.rss_peak_bytes,
                    error_message="Ambiguous OOM-kill and watchdog intervention without causal termination proof",
                )

            # Scenario B3: OOM counter + unproven SIGKILL
            if is_sigkill:
                return BudgetDecisionResult(
                    case_id=inp.case_id,
                    manifest_id=inp.manifest_id,
                    status=TerminalStatus.MEMORY_LIMIT_EXCEEDED,
                    sub_status=None,
                    termination_reason=TerminationReason.UNKNOWN_TERMINATION,
                    resource_violation=ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL,
                    oom_delta=inp.memory.oom_delta,
                    oom_kill_delta=inp.memory.oom_kill_delta,
                    rss_peak_bytes=inp.memory.rss_peak_bytes,
                    error_message="Cgroup OOM-kill observed without independent victim PID evidence",
                )

            # Scenario B5: OOM counter + worker exit 0
            if inp.exit_evidence.exit_code == 0:
                return BudgetDecisionResult(
                    case_id=inp.case_id,
                    manifest_id=inp.manifest_id,
                    status=TerminalStatus.MEMORY_LIMIT_EXCEEDED,
                    sub_status=None,
                    termination_reason=TerminationReason.EXIT_ZERO,
                    resource_violation=ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL,
                    oom_delta=inp.memory.oom_delta,
                    oom_kill_delta=inp.memory.oom_kill_delta,
                    rss_peak_bytes=inp.memory.rss_peak_bytes,
                    error_message="Cgroup OOM-kill observed while primary worker exited with returncode 0",
                )

            # Scenario B6a: OOM counter + worker nonzero exit
            if (
                inp.exit_evidence.exit_code is not None
                and inp.exit_evidence.exit_code > 0
                and inp.exit_evidence.fatal_signal is None
            ):
                return BudgetDecisionResult(
                    case_id=inp.case_id,
                    manifest_id=inp.manifest_id,
                    status=TerminalStatus.MEMORY_LIMIT_EXCEEDED,
                    sub_status=None,
                    termination_reason=TerminationReason.EXIT_NONZERO,
                    resource_violation=ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL,
                    oom_delta=inp.memory.oom_delta,
                    oom_kill_delta=inp.memory.oom_kill_delta,
                    rss_peak_bytes=inp.memory.rss_peak_bytes,
                    error_message=f"Cgroup OOM-kill observed while primary worker exited with non-zero code {inp.exit_evidence.exit_code}",
                )

            # Scenario B6b: OOM counter + worker fatal crash signal (other than SIGKILL)
            if (
                inp.exit_evidence.fatal_signal is not None
                and inp.exit_evidence.fatal_signal != 9
            ) or (
                inp.exit_evidence.exit_code is not None
                and inp.exit_evidence.exit_code < 0
                and inp.exit_evidence.exit_code != -9
            ):
                return BudgetDecisionResult(
                    case_id=inp.case_id,
                    manifest_id=inp.manifest_id,
                    status=TerminalStatus.MEMORY_LIMIT_EXCEEDED,
                    sub_status=None,
                    termination_reason=TerminationReason.WORKER_CRASH_SIGNAL,
                    resource_violation=ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL,
                    oom_delta=inp.memory.oom_delta,
                    oom_kill_delta=inp.memory.oom_kill_delta,
                    rss_peak_bytes=inp.memory.rss_peak_bytes,
                    error_message=f"Cgroup OOM-kill observed while primary worker terminated by crash signal {inp.exit_evidence.fatal_signal}",
                )

            # Fallback for unclassified cessation with OOM
            return BudgetDecisionResult(
                case_id=inp.case_id,
                manifest_id=inp.manifest_id,
                status=TerminalStatus.MEMORY_LIMIT_EXCEEDED,
                sub_status=None,
                termination_reason=TerminationReason.UNKNOWN_TERMINATION,
                resource_violation=ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL,
                oom_delta=inp.memory.oom_delta,
                oom_kill_delta=inp.memory.oom_kill_delta,
                rss_peak_bytes=inp.memory.rss_peak_bytes,
                error_message="Cgroup OOM-kill observed with unclassified cessation",
            )

        # 2.2 Direct Memory Breach via RSS ceiling (>= 1 GiB) / supervisor RSS intervention
        # Scenarios A1.a, A1.b, A2
        if inp.memory.active_rss_intervention or (
            inp.memory.rss_peak_bytes >= MEMORY_CEILING_BYTES
            and not inp.watchdog.watchdog_triggered
            and (
                inp.exit_evidence.exit_code in (0, 1)
                or (
                    inp.exit_evidence.exit_code is not None
                    and inp.exit_evidence.exit_code >= 0
                    and inp.exit_evidence.fatal_signal is None
                )
            )
        ):
            is_sigkill = (
                inp.exit_evidence.exit_code == -9
                and inp.exit_evidence.fatal_signal == 9
            )
            proven_supervisor_memory = (
                inp.causality.causality_established
                and inp.causality.proven_mechanism == "SUPERVISOR_MEMORY"
                and is_sigkill
            )

            # Scenario A1.a: Proven supervisor RSS termination
            if inp.memory.active_rss_intervention and proven_supervisor_memory:
                return BudgetDecisionResult(
                    case_id=inp.case_id,
                    manifest_id=inp.manifest_id,
                    status=TerminalStatus.MEMORY_LIMIT_EXCEEDED,
                    sub_status=SubStatus.RSS_CEILING_EXCEEDED,
                    termination_reason=TerminationReason.SIGKILL_SUPERVISOR_MEMORY,
                    resource_violation=ResourceViolation.MEMORY_LIMIT_RSS_PEAK,
                    oom_delta=inp.memory.oom_delta,
                    oom_kill_delta=inp.memory.oom_kill_delta,
                    rss_peak_bytes=inp.memory.rss_peak_bytes,
                    error_message="Supervisor active RSS ceiling (1 GiB) termination",
                )

            # Scenario A1.b: RSS intervention followed by unproven SIGKILL
            if inp.memory.active_rss_intervention and is_sigkill:
                return BudgetDecisionResult(
                    case_id=inp.case_id,
                    manifest_id=inp.manifest_id,
                    status=TerminalStatus.MEMORY_LIMIT_EXCEEDED,
                    sub_status=None,
                    termination_reason=TerminationReason.UNKNOWN_TERMINATION,
                    resource_violation=ResourceViolation.MEMORY_LIMIT_RSS_PEAK,
                    oom_delta=inp.memory.oom_delta,
                    oom_kill_delta=inp.memory.oom_kill_delta,
                    rss_peak_bytes=inp.memory.rss_peak_bytes,
                    error_message="Active supervisor RSS intervention followed by unproven SIGKILL",
                )

            # Scenario A2: RSS violation followed by natural worker exit (exit 0)
            if inp.exit_evidence.exit_code == 0:
                return BudgetDecisionResult(
                    case_id=inp.case_id,
                    manifest_id=inp.manifest_id,
                    status=TerminalStatus.MEMORY_LIMIT_EXCEEDED,
                    sub_status=None,
                    termination_reason=TerminationReason.EXIT_ZERO,
                    resource_violation=ResourceViolation.MEMORY_LIMIT_RSS_PEAK,
                    oom_delta=inp.memory.oom_delta,
                    oom_kill_delta=inp.memory.oom_kill_delta,
                    rss_peak_bytes=inp.memory.rss_peak_bytes,
                    is_feasible=inp.oracle.is_feasible,
                    makespan=inp.oracle.makespan,
                    error_message="Measured RSS ceiling breach followed by natural exit 0",
                )

            # Scenario A2: RSS violation followed by natural worker exit (exit > 0)
            if (
                inp.exit_evidence.exit_code is not None
                and inp.exit_evidence.exit_code > 0
                and inp.exit_evidence.fatal_signal is None
            ):
                return BudgetDecisionResult(
                    case_id=inp.case_id,
                    manifest_id=inp.manifest_id,
                    status=TerminalStatus.MEMORY_LIMIT_EXCEEDED,
                    sub_status=None,
                    termination_reason=TerminationReason.EXIT_NONZERO,
                    resource_violation=ResourceViolation.MEMORY_LIMIT_RSS_PEAK,
                    oom_delta=inp.memory.oom_delta,
                    oom_kill_delta=inp.memory.oom_kill_delta,
                    rss_peak_bytes=inp.memory.rss_peak_bytes,
                    error_message=f"Measured RSS ceiling breach followed by non-zero exit {inp.exit_evidence.exit_code}",
                )

            # If active_rss_intervention was triggered with an unclassified exit
            if inp.memory.active_rss_intervention:
                return BudgetDecisionResult(
                    case_id=inp.case_id,
                    manifest_id=inp.manifest_id,
                    status=TerminalStatus.MEMORY_LIMIT_EXCEEDED,
                    sub_status=None,
                    termination_reason=self._resolve_observed_termination_reason(inp.exit_evidence),
                    resource_violation=ResourceViolation.MEMORY_LIMIT_RSS_PEAK,
                    oom_delta=inp.memory.oom_delta,
                    oom_kill_delta=inp.memory.oom_kill_delta,
                    rss_peak_bytes=inp.memory.rss_peak_bytes,
                    error_message="Active supervisor RSS intervention with unclassified exit",
                )

        # ----------------------------------------------------------------------
        # Precedence 3: Time Truncation
        # ----------------------------------------------------------------------

        # 3.1 Supervisor Watchdog Expiry (M-04 / M-09)
        # Watchdog triggers strictly when worker was alive at T_start + 32.0s
        # and watchdog kill was initiated and completed.
        if (
            inp.watchdog.worker_alive_at_deadline
            and inp.watchdog.watchdog_kill_completed
            and not inp.watchdog.exit_occurred_prior_to_watchdog
        ):
            # Check if event ordering is provable (exit occurred as direct result of watchdog kill)
            is_watchdog_causality_proved = (
                inp.watchdog.reap_confirmed_after_watchdog
                and (not inp.causality.causality_established or inp.causality.proven_mechanism == "WATCHDOG")
            )
            term_reason = (
                TerminationReason.SIGKILL_WATCHDOG
                if is_watchdog_causality_proved
                else TerminationReason.UNKNOWN_TERMINATION
            )
            return BudgetDecisionResult(
                case_id=inp.case_id,
                manifest_id=inp.manifest_id,
                status=TerminalStatus.TIMEOUT,
                sub_status=SubStatus.WATCHDOG_KILLED,
                termination_reason=term_reason,
                resource_violation=ResourceViolation.WATCHDOG_TIMEOUT_EXCEEDED,
                oom_delta=inp.memory.oom_delta,
                oom_kill_delta=inp.memory.oom_kill_delta,
                rss_peak_bytes=inp.memory.rss_peak_bytes,
                error_message="Supervisor 32.0 s watchdog timer expired",
            )

        # 3.2 Wall-Time Policy Timeout (M-03)
        # Search duration exceeded 30.0 s policy limit (C4 > 30.0s or T_dynamic > 30.0s)
        # Clean exit or exit prior to watchdog.
        if inp.timing.is_policy_timeout:
            term_reason = (
                TerminationReason.EXIT_ZERO
                if inp.exit_evidence.exit_code == 0
                else self._resolve_observed_termination_reason(inp.exit_evidence)
            )
            return BudgetDecisionResult(
                case_id=inp.case_id,
                manifest_id=inp.manifest_id,
                status=TerminalStatus.TIMEOUT,
                sub_status=SubStatus.TIMEOUT_POLICY_EXCEEDED,
                termination_reason=term_reason,
                resource_violation=ResourceViolation.WALL_TIME_POLICY_EXCEEDED,
                oom_delta=inp.memory.oom_delta,
                oom_kill_delta=inp.memory.oom_kill_delta,
                rss_peak_bytes=inp.memory.rss_peak_bytes,
                is_feasible=inp.oracle.is_feasible,
                makespan=inp.oracle.makespan,
                error_message="Algorithmic search duration exceeded 30.0 s policy limit",
            )

        # ----------------------------------------------------------------------
        # Precedence 4: Verified Feasibility (M-01)
        # ----------------------------------------------------------------------
        # Feasible solve verified by independent domain oracle within limits.
        # Exit code 0 alone is strictly insufficient.
        if (
            inp.exit_evidence.exit_code == 0
            and inp.oracle.oracle_evaluated
            and inp.oracle.oracle_validation_passed
            and inp.oracle.is_feasible == 1
        ):
            return BudgetDecisionResult(
                case_id=inp.case_id,
                manifest_id=inp.manifest_id,
                status=TerminalStatus.COMPLETED,
                sub_status=SubStatus.SUCCESS,
                termination_reason=TerminationReason.EXIT_ZERO,
                resource_violation=ResourceViolation.NONE,
                oom_delta=inp.memory.oom_delta,
                oom_kill_delta=inp.memory.oom_kill_delta,
                rss_peak_bytes=inp.memory.rss_peak_bytes,
                is_feasible=1,
                makespan=inp.oracle.makespan,
                error_message=None,
            )

        # ----------------------------------------------------------------------
        # Precedence 5: Certified Infeasibility (M-02)
        # ----------------------------------------------------------------------
        # Infeasibility proved by complete solver with valid certificate within limits.
        # Exit code 0 alone is strictly insufficient.
        if (
            inp.exit_evidence.exit_code == 0
            and inp.oracle.oracle_evaluated
            and inp.oracle.oracle_validation_passed
            and inp.oracle.is_feasible == 0
            and inp.oracle.certificate_valid
        ):
            return BudgetDecisionResult(
                case_id=inp.case_id,
                manifest_id=inp.manifest_id,
                status=TerminalStatus.COMPLETED,
                sub_status=SubStatus.UNSAT,
                termination_reason=TerminationReason.EXIT_ZERO,
                resource_violation=ResourceViolation.NONE,
                oom_delta=inp.memory.oom_delta,
                oom_kill_delta=inp.memory.oom_kill_delta,
                rss_peak_bytes=inp.memory.rss_peak_bytes,
                is_feasible=0,
                makespan=None,
                error_message=None,
            )

        # ----------------------------------------------------------------------
        # Precedence 6: Unclassified Failure & Exit Non-Zero
        # ----------------------------------------------------------------------

        # 6.1 Exit code 0 but Oracle Validation Failed or Invalid Payload (M-13)
        if inp.exit_evidence.exit_code == 0:
            return BudgetDecisionResult(
                case_id=inp.case_id,
                manifest_id=inp.manifest_id,
                status=TerminalStatus.FAILED,
                sub_status=SubStatus.ORACLE_VALIDATION_FAILED,
                termination_reason=TerminationReason.EXIT_ZERO,
                resource_violation=ResourceViolation.NONE,
                oom_delta=inp.memory.oom_delta,
                oom_kill_delta=inp.memory.oom_kill_delta,
                rss_peak_bytes=inp.memory.rss_peak_bytes,
                is_feasible=inp.oracle.is_feasible,
                makespan=inp.oracle.makespan,
                error_message=inp.oracle.oracle_error_message or "Independent oracle refutation or invalid payload",
            )

        # 6.2 Worker Fatal Signal (M-08, M-11)
        if inp.exit_evidence.fatal_signal is not None:
            # If allocation stall occurred (oom_delta > 0) without direct breach proof (M-08):
            # sub_status is UNKNOWN_TERMINATION, resource_violation = NONE
            sub = (
                SubStatus.UNKNOWN_TERMINATION
                if inp.memory.oom_delta > 0
                else SubStatus.WORKER_CRASHED
            )
            return BudgetDecisionResult(
                case_id=inp.case_id,
                manifest_id=inp.manifest_id,
                status=TerminalStatus.FAILED,
                sub_status=sub,
                termination_reason=TerminationReason.WORKER_CRASH_SIGNAL,
                resource_violation=ResourceViolation.NONE,
                oom_delta=inp.memory.oom_delta,
                oom_kill_delta=inp.memory.oom_kill_delta,
                rss_peak_bytes=inp.memory.rss_peak_bytes,
                error_message=f"Worker terminated by fatal signal {inp.exit_evidence.fatal_signal}",
            )

        # 6.3 Worker Non-Zero Return Code (M-07, M-12)
        if inp.exit_evidence.exit_code is not None and inp.exit_evidence.exit_code != 0:
            # If allocation stall occurred (oom_delta > 0) without direct breach proof (M-07):
            # sub_status is UNKNOWN_TERMINATION, resource_violation = NONE
            sub = (
                SubStatus.UNKNOWN_TERMINATION
                if inp.memory.oom_delta > 0
                else SubStatus.WORKER_ABNORMAL_EXIT
            )
            return BudgetDecisionResult(
                case_id=inp.case_id,
                manifest_id=inp.manifest_id,
                status=TerminalStatus.FAILED,
                sub_status=sub,
                termination_reason=TerminationReason.EXIT_NONZERO,
                resource_violation=ResourceViolation.NONE,
                oom_delta=inp.memory.oom_delta,
                oom_kill_delta=inp.memory.oom_kill_delta,
                rss_peak_bytes=inp.memory.rss_peak_bytes,
                error_message=f"Worker exited with non-zero status code {inp.exit_evidence.exit_code}",
            )

        # 6.4 Fallback unclassified cessation
        return BudgetDecisionResult(
            case_id=inp.case_id,
            manifest_id=inp.manifest_id,
            status=TerminalStatus.FAILED,
            sub_status=SubStatus.UNKNOWN_TERMINATION,
            termination_reason=TerminationReason.UNKNOWN_TERMINATION,
            resource_violation=ResourceViolation.NONE,
            oom_delta=inp.memory.oom_delta,
            oom_kill_delta=inp.memory.oom_kill_delta,
            rss_peak_bytes=inp.memory.rss_peak_bytes,
            error_message="Unclassified worker cessation",
        )

    @staticmethod
    def _resolve_observed_termination_reason(exit_ev: ProcessExitEvidence) -> TerminationReason:
        """Derive observed physical termination reason from exit evidence."""
        if exit_ev.fatal_signal is not None:
            return TerminationReason.WORKER_CRASH_SIGNAL
        if exit_ev.exit_code == 0:
            return TerminationReason.EXIT_ZERO
        if exit_ev.exit_code is not None and exit_ev.exit_code != 0:
            return TerminationReason.EXIT_NONZERO
        return TerminationReason.UNKNOWN_TERMINATION


# Module-level convenience function
def evaluate_budget_decision(input_case: BudgetDecisionInput) -> BudgetDecisionResult:
    """Evaluate synthetic evidence through the pure budget decision engine."""
    engine = PureBudgetDecisionEngine()
    return engine.decide(input_case)
