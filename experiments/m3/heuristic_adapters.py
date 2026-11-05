"""QIT Milestone M3 / Track 4 — Heuristic Solver Adapters (WP4).

Defines the adapter architecture, data models, pure status mapping, and
mock-only boundaries for Greedy and Randomized Search heuristics under Track 4:
`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`.

Strict Constraints & Boundaries:
- Mock-only execution boundary: Real heuristic execution (Greedy / Randomized Search)
  is NOT_IMPLEMENTED and NOT_AUTHORIZED in this scope.
- Zero solver / oracle imports: Does NOT import OR-Tools, Qiskit, Aer, or real oracle modules.
- Fail-closed authorization: Execution permission is DENIED by default.
  Rejects IsolatedTestProtocolGuard or foreign guard subclasses in production adapter paths.
- Epistemic integrity: Heuristic failures NEVER produce INFEASIBLE (must map to UNKNOWN).
- Oracle arbitration: Status mapping NEVER produces SUCCESS directly; SUCCESS requires
  independent oracle approval via evaluate_schedule_with_oracle.
- C4/C5/C6 accounting: total_dynamic_wall_s == c4_duration_s + c5_duration_s.
  c6_duration_s represents failed attempts partition: 0 <= c6 <= total_dynamic_wall_s.
"""

from __future__ import annotations

import math
from typing import Any

from experiments.m3.benchmark_harness import (
    ExecutionDeniedError,
    ProtocolGuard,
    SolverInput,
)
from experiments.m3.classical_adapters import (
    CandidateSchedule,
    CandidateScheduleItem,
    ClassicalSolverAdapter,
    SolverStatus,
    ValidatedResult,
    evaluate_schedule_with_oracle,
)


# --- Pure Status Mapping Functions ---


def map_greedy_status(solved: Any, timed_out: Any, has_candidate: Any) -> SolverStatus:
    """Map Greedy heuristic execution flags to canonical SolverStatus.

    Pure function requiring zero solver imports.
    Enforces strict boolean type validation (no silent type coercion) and
    fail-closed rejection of contradictory telemetry.
    """
    if type(solved) is not bool or type(timed_out) is not bool or type(has_candidate) is not bool:
        return SolverStatus.ERROR

    # Solved must have a candidate and cannot be timed out
    if solved:
        if timed_out or not has_candidate:
            return SolverStatus.ERROR
        return SolverStatus.CANDIDATE_FOUND

    # Unsolved with candidate is contradictory
    if has_candidate:
        return SolverStatus.ERROR

    # Unsolved: timeout vs unproved failure (UNKNOWN, never INFEASIBLE)
    if timed_out:
        return SolverStatus.TIMEOUT

    return SolverStatus.UNKNOWN


def map_randomized_status(
    found_witness: Any,
    timed_out: Any,
    budget_exhausted: Any,
    has_candidate: Any,
) -> SolverStatus:
    """Map Randomized Search execution flags to canonical SolverStatus.

    Pure function requiring zero solver imports.
    Enforces strict boolean type validation across all 16 boolean combinations and
    fail-closed rejection of contradictory telemetry.
    """
    if (
        type(found_witness) is not bool
        or type(timed_out) is not bool
        or type(budget_exhausted) is not bool
        or type(has_candidate) is not bool
    ):
        return SolverStatus.ERROR

    # Witness found: requires candidate, cannot have timeout or budget exhaustion
    if found_witness:
        if timed_out or budget_exhausted or not has_candidate:
            return SolverStatus.ERROR
        return SolverStatus.CANDIDATE_FOUND

    # No witness: cannot have a candidate schedule
    if has_candidate:
        return SolverStatus.ERROR

    # Mutually exclusive failure states
    if timed_out and budget_exhausted:
        return SolverStatus.ERROR

    if timed_out:
        return SolverStatus.TIMEOUT

    # Budget exhausted or unconfirmed abort maps to UNKNOWN (never INFEASIBLE)
    return SolverStatus.UNKNOWN


# --- Pure Telemetry & Accounting Validator ---


def validate_heuristic_telemetry(
    c4_duration_s: float,
    c5_duration_s: float,
    total_dynamic_wall_s: float,
    c6_duration_s: float | None = None,
    attempt_count: int | None = None,
    budget: int | None = None,
) -> None:
    """Validate C4/C5/C6 duration invariants and metadata consistency.

    Invariants:
    1. Durations must be finite, non-negative numbers (rejects negative, NaN, Inf).
    2. total_dynamic_wall_s must equal c4_duration_s + c5_duration_s within 1e-9 tolerance.
    3. If c6_duration_s is provided, it represents failed retries: 0.0 <= c6 <= total_dynamic_wall_s.
    4. If attempt_count / budget are provided, attempt_count >= 1 and attempt_count <= budget.
    """
    for name, val in [
        ("c4_duration_s", c4_duration_s),
        ("c5_duration_s", c5_duration_s),
        ("total_dynamic_wall_s", total_dynamic_wall_s),
    ]:
        if not isinstance(val, (int, float)) or isinstance(val, bool):
            raise TypeError(f"{name} must be a real float")
        if math.isnan(val) or math.isinf(val) or val < 0.0:
            raise ValueError(f"{name} must be a finite non-negative number, got {val}")

    expected_total = c4_duration_s + c5_duration_s
    if abs(total_dynamic_wall_s - expected_total) > 1e-9:
        raise ValueError(
            f"total_dynamic_wall_s ({total_dynamic_wall_s}) must equal c4 + c5 ({expected_total})"
        )

    if c6_duration_s is not None:
        if not isinstance(c6_duration_s, (int, float)) or isinstance(c6_duration_s, bool):
            raise TypeError("c6_duration_s must be a real float")
        if math.isnan(c6_duration_s) or math.isinf(c6_duration_s) or c6_duration_s < 0.0:
            raise ValueError(f"c6_duration_s must be a finite non-negative number, got {c6_duration_s}")
        if c6_duration_s > total_dynamic_wall_s + 1e-9:
            raise ValueError(
                f"c6_duration_s ({c6_duration_s}) cannot exceed total_dynamic_wall_s ({total_dynamic_wall_s})"
            )

    if attempt_count is not None:
        if not isinstance(attempt_count, int) or isinstance(attempt_count, bool) or attempt_count < 1:
            raise ValueError(f"attempt_count must be an integer >= 1, got {attempt_count}")

    if budget is not None:
        if not isinstance(budget, int) or isinstance(budget, bool) or budget < 1:
            raise ValueError(f"budget must be an integer >= 1, got {budget}")
        if attempt_count is not None and attempt_count > budget:
            raise ValueError(
                f"attempt_count ({attempt_count}) cannot exceed budget ({budget})"
            )


# --- Heuristic Adapter Classes ---


class HeuristicSolverAdapter(ClassicalSolverAdapter):
    """Abstract base class for classical heuristic benchmark adapters."""
    pass


class GreedyAdapter(HeuristicSolverAdapter):
    """Adapter interface for deterministic earliest-finish list scheduling heuristic."""
    algorithm: str = "greedy"

    def solve(
        self,
        solver_input: SolverInput,
        guard: ProtocolGuard,
        capability: Any | None = None,
        timeout_seconds: float = 30.0,
    ) -> ValidatedResult:
        """Execute Greedy on sanitized solver_input under strict authorization."""
        self._verify_guard_and_authorization(guard, capability)
        raise NotImplementedError("Real Greedy solver execution is NOT_AUTHORIZED in WP4 mock-only scope.")


class RandomizedSearchAdapter(HeuristicSolverAdapter):
    """Adapter interface for streaming one-hot Monte Carlo search heuristic."""
    algorithm: str = "randomized_search"

    def __init__(self, seed: int | None = None, max_draws: int = 4096) -> None:
        if not isinstance(max_draws, int) or isinstance(max_draws, bool) or max_draws <= 0:
            raise ValueError(f"max_draws must be a positive integer, got {max_draws}")
        if seed is not None and (not isinstance(seed, int) or isinstance(seed, bool)):
            raise TypeError(f"seed must be an integer or None, got {type(seed).__name__}")

        self.seed = seed
        self.max_draws = max_draws

    def solve(
        self,
        solver_input: SolverInput,
        guard: ProtocolGuard,
        capability: Any | None = None,
        timeout_seconds: float = 30.0,
        seed: int | None = None,
    ) -> ValidatedResult:
        """Execute single-invocation Randomized Search under strict authorization.

        Executes at most max_draws draws with the provided PRNG seed.
        Repetition loops (R=10) are orchestrated strictly by WP6 BenchmarkRunner.
        """
        self._verify_guard_and_authorization(guard, capability)
        raise NotImplementedError(
            "Real Randomized Search solver execution is NOT_AUTHORIZED in WP4 mock-only scope."
        )
