"""QIT Milestone M3 / Track 4 — Classical Solver Adapters (WP3).

Defines the adapter architecture, data models, pure status mapping, and
mock-only boundaries for CP-SAT and DFS solvers under Track 4:
`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`.

Strict Constraints & Boundaries:
- Mock-only execution boundary: Real solver execution (CP-SAT / DFS) is NOT_IMPLEMENTED
  and NOT_AUTHORIZED in this scope.
- Zero solver / oracle imports: Does NOT import OR-Tools, Qiskit, Aer, or real oracle modules.
- Fail-closed authorization: Execution permission is DENIED by default.
  Rejects IsolatedTestProtocolGuard in production adapter paths.
- Feasibility vs Optimality invariant: In CP-SAT/DFS feasibility-only comparisons,
  is_optimal_makespan_proof is ALWAYS False.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
import time
from typing import Any, Callable

from experiments.m3.benchmark_harness import (
    ExecutionDeniedError,
    ProtocolGuard,
    SolverInput,
)


class SolverStatus(str, Enum):
    """Execution status outcomes for classical solver adapters."""
    CANDIDATE_FOUND = "CANDIDATE_FOUND"
    SUCCESS = "SUCCESS"
    INFEASIBLE = "INFEASIBLE"
    TIMEOUT = "TIMEOUT"
    UNKNOWN = "UNKNOWN"
    ORACLE_FAILED = "ORACLE_FAILED"
    ERROR = "ERROR"
    DENIED = "DENIED"


@dataclass(frozen=True)
class CandidateScheduleItem:
    """Individual scheduled job operation placement."""
    job_id: str
    machine_id: str
    start_time: int
    completion_time: int

    def __post_init__(self) -> None:
        if not isinstance(self.job_id, str) or not self.job_id.strip():
            raise ValueError("job_id must be a non-empty string")
        if not isinstance(self.machine_id, str) or not self.machine_id.strip():
            raise ValueError("machine_id must be a non-empty string")
        if not isinstance(self.start_time, int) or self.start_time < 0:
            raise ValueError("start_time must be a non-negative integer")
        if not isinstance(self.completion_time, int) or self.completion_time <= self.start_time:
            raise ValueError("completion_time must be an integer strictly greater than start_time")


@dataclass(frozen=True)
class CandidateSchedule:
    """Unvalidated candidate schedule emitted by solver before oracle arbitration."""
    fixture_id: str
    algorithm: str
    items: tuple[CandidateScheduleItem, ...]
    raw_status: str
    reported_makespan: int | None
    c4_duration_ns: int
    c4_duration_s: float

    def __post_init__(self) -> None:
        if not self.fixture_id or not isinstance(self.fixture_id, str):
            raise ValueError("fixture_id must be a non-empty string")
        if not self.algorithm or not isinstance(self.algorithm, str):
            raise ValueError("algorithm must be a non-empty string")
        if not isinstance(self.items, tuple):
            raise TypeError("items must be a tuple of CandidateScheduleItem instances")
        if self.c4_duration_ns < 0:
            raise ValueError("c4_duration_ns cannot be negative")
        if self.c4_duration_s < 0.0:
            raise ValueError("c4_duration_s cannot be negative")
        expected_s = self.c4_duration_ns / 1_000_000_000.0
        if abs(self.c4_duration_s - expected_s) > 1e-9:
            raise ValueError(
                f"c4_duration_s ({self.c4_duration_s}) inconsistent with c4_duration_ns ({self.c4_duration_ns})"
            )


@dataclass(frozen=True)
class ValidatedResult:
    """Canonical benchmark result arbitration following independent oracle check."""
    fixture_id: str
    algorithm: str
    status: SolverStatus
    is_feasible: bool
    is_first_feasible: bool
    is_optimal_makespan_proof: bool
    schedule: CandidateSchedule | None
    makespan: int | None
    oracle_errors: tuple[str, ...]
    c4_duration_ns: int
    c5_duration_ns: int
    c4_duration_s: float
    c5_duration_s: float
    total_dynamic_wall_s: float
    solver_metadata: dict[str, Any]

    def __post_init__(self) -> None:
        # Feasibility vs Optimality invariant:
        # In classical feasibility satisfaction baselines, makespan optimality is NEVER proved.
        if self.is_optimal_makespan_proof:
            raise ValueError(
                "is_optimal_makespan_proof must strictly be False for feasibility-only benchmark comparisons"
            )

        # Oracle arbitration invariant: SUCCESS requires feasibility and valid candidate schedule
        if self.status == SolverStatus.SUCCESS:
            if not self.is_feasible:
                raise ValueError("status SUCCESS requires is_feasible=True")
            if not self.is_first_feasible:
                raise ValueError("status SUCCESS requires is_first_feasible=True")
            if self.schedule is None:
                raise ValueError("status SUCCESS requires a non-None schedule")
            if self.makespan is None or self.makespan <= 0:
                raise ValueError("status SUCCESS requires a positive makespan")
            if len(self.oracle_errors) != 0:
                raise ValueError("status SUCCESS cannot have oracle errors")

        # Infeasible / Timeout invariants
        if self.status in (SolverStatus.INFEASIBLE, SolverStatus.TIMEOUT, SolverStatus.ORACLE_FAILED, SolverStatus.ERROR):
            if self.is_feasible:
                raise ValueError(f"status {self.status} cannot have is_feasible=True")

        # Timing consistency checks
        if self.c4_duration_ns < 0 or self.c5_duration_ns < 0:
            raise ValueError("Timing durations cannot be negative")
        if self.c4_duration_s < 0.0 or self.c5_duration_s < 0.0 or self.total_dynamic_wall_s < 0.0:
            raise ValueError("Timing seconds cannot be negative")

        expected_c4_s = self.c4_duration_ns / 1_000_000_000.0
        expected_c5_s = self.c5_duration_ns / 1_000_000_000.0
        if abs(self.c4_duration_s - expected_c4_s) > 1e-9:
            raise ValueError(f"c4_duration_s inconsistent with c4_duration_ns")
        if abs(self.c5_duration_s - expected_c5_s) > 1e-9:
            raise ValueError(f"c5_duration_s inconsistent with c5_duration_ns")

        expected_total = self.c4_duration_s + self.c5_duration_s
        if abs(self.total_dynamic_wall_s - expected_total) > 1e-9:
            raise ValueError(
                f"total_dynamic_wall_s ({self.total_dynamic_wall_s}) must equal c4 + c5 ({expected_total})"
            )


# --- Pure Status Mapping Functions ---


def map_cpsat_status(raw_status: str, has_candidate: bool, timed_out: bool) -> SolverStatus:
    """Map raw CP-SAT solver status to canonical SolverStatus.

    Pure function requiring zero OR-Tools imports.
    Enforces strict fail-closed rejection of contradictory status and telemetry flags.
    """
    if not isinstance(raw_status, str):
        return SolverStatus.ERROR

    clean_status = raw_status.strip().upper()

    if clean_status in ("OPTIMAL", "FEASIBLE"):
        if timed_out or not has_candidate:
            return SolverStatus.ERROR
        return SolverStatus.CANDIDATE_FOUND

    if clean_status == "INFEASIBLE":
        if has_candidate or timed_out:
            return SolverStatus.ERROR
        return SolverStatus.INFEASIBLE

    if clean_status == "UNKNOWN":
        if has_candidate:
            return SolverStatus.ERROR
        return SolverStatus.TIMEOUT if timed_out else SolverStatus.UNKNOWN

    if clean_status in ("MODEL_INVALID", "ERROR"):
        return SolverStatus.ERROR

    return SolverStatus.ERROR


def map_dfs_status(found_witness: bool, search_exhausted: bool, timed_out: bool) -> SolverStatus:
    """Map DFS search completion flags to canonical SolverStatus.

    Pure function requiring zero DFS imports.
    Enforces strict mutual exclusivity of terminal search flags.
    """
    flags = [bool(found_witness), bool(search_exhausted), bool(timed_out)]
    if sum(flags) > 1:
        return SolverStatus.ERROR

    if found_witness:
        return SolverStatus.CANDIDATE_FOUND
    if timed_out:
        return SolverStatus.TIMEOUT
    if search_exhausted:
        return SolverStatus.INFEASIBLE

    return SolverStatus.UNKNOWN


# --- Mock Oracle Evaluation Contract ---


def evaluate_schedule_with_oracle(
    candidate: CandidateSchedule,
    problem: dict[str, Any],
    oracle_validator: Callable[[dict[str, Any], list[dict[str, Any]], int | None], list[str]] | None = None,
    c5_duration_ns: int | None = None,
) -> ValidatedResult:
    """Validate candidate schedule against an injected independent oracle validator.

    Strict boundary: Requires an explicit oracle_validator callable.
    Does NOT import or call production scripts/task28a_pilot_oracle.py directly.
    """
    if oracle_validator is None:
        raise ExecutionDeniedError(
            "Oracle validation requires an explicit validator callable. "
            "Direct production oracle execution is not authorized in mock-only scope."
        )

    if not isinstance(candidate, CandidateSchedule):
        raise TypeError("candidate must be an instance of CandidateSchedule")
    if not isinstance(problem, dict):
        raise TypeError("problem must be a dictionary")

    # If raw status was not CANDIDATE_FOUND / OPTIMAL / FEASIBLE, reject immediately
    if candidate.raw_status not in (SolverStatus.CANDIDATE_FOUND.value, "OPTIMAL", "FEASIBLE"):
        return ValidatedResult(
            fixture_id=candidate.fixture_id,
            algorithm=candidate.algorithm,
            status=SolverStatus.ERROR,
            is_feasible=False,
            is_first_feasible=False,
            is_optimal_makespan_proof=False,
            schedule=None,
            makespan=None,
            oracle_errors=("Candidate schedule had invalid raw status",),
            c4_duration_ns=candidate.c4_duration_ns,
            c5_duration_ns=0,
            c4_duration_s=candidate.c4_duration_s,
            c5_duration_s=0.0,
            total_dynamic_wall_s=candidate.c4_duration_s,
            solver_metadata={"raw_status": candidate.raw_status},
        )

    solution_dicts = [
        {
            "job_id": it.job_id,
            "machine_id": it.machine_id,
            "start_time": it.start_time,
            "completion_time": it.completion_time,
        }
        for it in candidate.items
    ]

    t0_ns = time.perf_counter_ns()
    try:
        errors = oracle_validator(problem, solution_dicts, candidate.reported_makespan)
    except Exception as exc:
        t1_ns = time.perf_counter_ns()
        measured_c5_ns = t1_ns - t0_ns if c5_duration_ns is None else c5_duration_ns
        measured_c5_s = measured_c5_ns / 1_000_000_000.0
        return ValidatedResult(
            fixture_id=candidate.fixture_id,
            algorithm=candidate.algorithm,
            status=SolverStatus.ERROR,
            is_feasible=False,
            is_first_feasible=False,
            is_optimal_makespan_proof=False,
            schedule=None,
            makespan=None,
            oracle_errors=(f"Oracle exception: {exc}",),
            c4_duration_ns=candidate.c4_duration_ns,
            c5_duration_ns=measured_c5_ns,
            c4_duration_s=candidate.c4_duration_s,
            c5_duration_s=measured_c5_s,
            total_dynamic_wall_s=candidate.c4_duration_s + measured_c5_s,
            solver_metadata={"oracle_exception": str(exc)},
        )

    t1_ns = time.perf_counter_ns()
    measured_c5_ns = t1_ns - t0_ns if c5_duration_ns is None else c5_duration_ns
    measured_c5_s = measured_c5_ns / 1_000_000_000.0

    if not isinstance(errors, (list, tuple)):
        raise TypeError(f"Oracle validator must return a list or tuple of errors, got {type(errors).__name__}")

    if len(errors) == 0:
        return ValidatedResult(
            fixture_id=candidate.fixture_id,
            algorithm=candidate.algorithm,
            status=SolverStatus.SUCCESS,
            is_feasible=True,
            is_first_feasible=True,
            is_optimal_makespan_proof=False,
            schedule=candidate,
            makespan=candidate.reported_makespan,
            oracle_errors=(),
            c4_duration_ns=candidate.c4_duration_ns,
            c5_duration_ns=measured_c5_ns,
            c4_duration_s=candidate.c4_duration_s,
            c5_duration_s=measured_c5_s,
            total_dynamic_wall_s=candidate.c4_duration_s + measured_c5_s,
            solver_metadata={"raw_status": candidate.raw_status},
        )
    else:
        return ValidatedResult(
            fixture_id=candidate.fixture_id,
            algorithm=candidate.algorithm,
            status=SolverStatus.ORACLE_FAILED,
            is_feasible=False,
            is_first_feasible=False,
            is_optimal_makespan_proof=False,
            schedule=None,
            makespan=None,
            oracle_errors=tuple(str(e) for e in errors),
            c4_duration_ns=candidate.c4_duration_ns,
            c5_duration_ns=measured_c5_ns,
            c4_duration_s=candidate.c4_duration_s,
            c5_duration_s=measured_c5_s,
            total_dynamic_wall_s=candidate.c4_duration_s + measured_c5_s,
            solver_metadata={"raw_status": candidate.raw_status},
        )


# --- Abstract Adapter & Solver Classes ---


class ClassicalSolverAdapter(ABC):
    """Abstract base class for classical solver benchmark adapters."""

    def _verify_guard_and_authorization(self, guard: Any, capability: Any | None) -> None:
        """Enforce strict guard type validation and default-deny execution boundary."""
        if not isinstance(guard, ProtocolGuard):
            raise ExecutionDeniedError(f"Invalid guard instance: {type(guard).__name__}")

        # Reject IsolatedTestProtocolGuard or foreign guard subclasses in production adapter paths
        if type(guard) is not ProtocolGuard or type(guard).__name__ == "IsolatedTestProtocolGuard":
            raise ExecutionDeniedError(
                f"Unauthorized or isolated test guard rejected in production adapter: {type(guard).__name__}"
            )

        # Call canonical ProtocolGuard authorization check (unconditionally raises ExecutionDeniedError in WP1/WP2)
        guard.check_execution_authorization(capability)

        # Even if guard authorization somehow succeeded, real execution is strictly not implemented
        raise NotImplementedError(
            "Real solver execution is NOT_AUTHORIZED and NOT_IMPLEMENTED in WP3 mock-only scope. "
            "Requires Gate G-M3-4B authorization and WP7 ResourceGuard integration."
        )

    @abstractmethod
    def solve(
        self,
        solver_input: SolverInput,
        guard: ProtocolGuard,
        capability: Any | None = None,
        timeout_seconds: float = 30.0,
    ) -> ValidatedResult:
        """Execute solver on sanitized solver_input under strict authorization."""
        ...


class CPSATAdapter(ClassicalSolverAdapter):
    """Adapter interface for Google OR-Tools CP-SAT solver."""
    algorithm: str = "cp_sat"

    def solve(
        self,
        solver_input: SolverInput,
        guard: ProtocolGuard,
        capability: Any | None = None,
        timeout_seconds: float = 30.0,
    ) -> ValidatedResult:
        self._verify_guard_and_authorization(guard, capability)
        raise NotImplementedError("Real CP-SAT solver execution is NOT_AUTHORIZED in WP3 mock-only scope.")


class DFSAdapter(ClassicalSolverAdapter):
    """Adapter interface for deterministic depth-first backtracking search solver."""
    algorithm: str = "dfs"

    def solve(
        self,
        solver_input: SolverInput,
        guard: ProtocolGuard,
        capability: Any | None = None,
        timeout_seconds: float = 30.0,
    ) -> ValidatedResult:
        self._verify_guard_and_authorization(guard, capability)
        raise NotImplementedError("Real DFS solver execution is NOT_AUTHORIZED in WP3 mock-only scope.")
