"""QIT Milestone M3 / Track 4 — Classical Solver Adapters (WP7.2).

Real solver execution bindings, heuristic backends, and independent oracle arbitration
under Gate G-WP7.2, Task ID TASK-06B, and Contract QIT-M3-WP7-CONTRACT-01 v1.0 §9.

Solvers Implemented:
1. CPSATSolver: Google OR-Tools CP-SAT constraint satisfaction solver.
2. DFSSolver: Deterministic depth-first backtracking search solver.
3. GreedySolver: Deterministic priority-based greedy heuristic.
4. RandomizedSearchSolver: Stochastic construction heuristic with C6 failure accounting.

Epistemic & Telemetry Invariants:
- is_optimal_makespan_proof is ALWAYS False. Feasibility satisfaction NEVER proves makespan optimality.
- Exact refutation invariant: Only exhaustive exact solvers (CP-SAT, DFS) can return INFEASIBLE.
  Heuristics (Greedy, Randomized Search) NEVER claim INFEASIBLE (must return UNKNOWN or TIMEOUT).
- Precision Timing: C4 (solver in ns), C5 (oracle check in ns), T_dynamic = C4 + C5.
  C6 (failed attempts) is strictly bounded (0 <= C6 <= C4) and NOT added to T_dynamic.
- Independent Oracle Arbitration: Every candidate schedule is verified by
  scripts.task28a_pilot_oracle.check_schedule.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
import random
import time
from typing import Any, Callable, Sequence

from experiments.m3.benchmark_harness import SolverInput
from experiments.m3.classical_adapters import (
    CandidateSchedule,
    CandidateScheduleItem,
    SolverStatus,
    ValidatedResult,
)
from experiments.m3.heuristic_adapters import validate_heuristic_telemetry


def _get_cp_model() -> Any:
    """Lazy import of Google OR-Tools cp_model."""
    from ortools.sat.python import cp_model
    return cp_model


def _get_check_schedule() -> Callable[[dict[str, Any], list[dict[str, Any]], int | None], list[str]]:
    """Lazy import of independent pilot oracle check_schedule."""
    from scripts.task28a_pilot_oracle import check_schedule
    return check_schedule


# --- Problem Input Parsing & Unary Candidate Pruning ---


def normalize_problem_input(
    problem_input: dict[str, Any] | SolverInput,
    horizon: int | None = None,
) -> tuple[str, dict[str, Any], int]:
    """Normalize input into (fixture_id, problem_dict, effective_horizon).

    Handles SolverInput dataclass, top-level canonical fixture JSON dict,
    or pure problem dictionary.
    """
    if isinstance(problem_input, SolverInput):
        fixture_id = problem_input.fixture_id
        problem_dict = problem_input.problem
        thresh = problem_input.threshold_T
    elif isinstance(problem_input, dict):
        if "problem" in problem_input and isinstance(problem_input["problem"], dict):
            problem_dict = problem_input["problem"]
            fixture_id = str(
                problem_input.get(
                    "fixture_id",
                    problem_input.get("problem", {}).get("problem_id", "unknown_fixture"),
                )
            )
            thresh = problem_input.get("threshold_T", problem_input.get("threshold_t"))
        else:
            problem_dict = problem_input
            fixture_id = str(problem_input.get("problem_id", "unknown_fixture"))
            thresh = problem_input.get("threshold_T", problem_input.get("threshold_t"))
    else:
        raise TypeError(f"Expected dict or SolverInput, got {type(problem_input).__name__}")

    if horizon is not None:
        eff_horizon = int(horizon)
    elif "horizon" in problem_dict:
        eff_horizon = int(problem_dict["horizon"])
    elif thresh is not None:
        eff_horizon = int(thresh)
    else:
        raise ValueError("Cannot determine horizon: problem dictionary lacks 'horizon'")

    if eff_horizon <= 0:
        raise ValueError(f"effective_horizon must be positive, got {eff_horizon}")

    return fixture_id, problem_dict, eff_horizon


def generate_candidates(
    problem: dict[str, Any],
    horizon: int,
) -> list[tuple[str, str, int, int]]:
    """Enumerate all unary-valid task placements: (job_id, machine_id, start_time, completion_time).

    Prunes placements violating:
    - Machine eligibility
    - Release times: start_time >= release_times[job]
    - Horizon bound: completion_time <= horizon
    - Machine calendar availability: placement must fit entirely inside at least one available window
    - Machine calendar maintenance: placement must not overlap any maintenance window
    """
    candidates: list[tuple[str, str, int, int]] = []
    jobs: list[str] = problem["jobs"]
    machines: list[str] = problem["machines"]
    calendars: dict[str, dict[str, Any]] = problem["machine_calendars"]
    processing_times: dict[str, dict[str, int]] = problem["processing_times"]
    release_times: dict[str, int] = problem.get("release_times", {})
    eligibility: dict[str, list[str]] = problem.get("job_eligibility", {})

    for job in jobs:
        eligible_machines = eligibility.get(job, machines)
        r_j = release_times.get(job, 0)
        for m in eligible_machines:
            if m not in machines or m not in processing_times.get(job, {}):
                continue
            duration = processing_times[job][m]
            if duration <= 0:
                continue
            cal = calendars.get(m, {})
            available = cal.get("available", [])
            maintenance = cal.get("maintenance", [])

            for start in range(r_j, horizon - duration + 1):
                end = start + duration
                # 1. Available window check: [start, end) must be within [left, right]
                if not any(left <= start and end <= right for left, right in available):
                    continue
                # 2. Maintenance window check: [start, end) must not intersect [left, right]
                if any(start < right and left < end for left, right in maintenance):
                    continue
                candidates.append((job, m, start, end))

    return candidates


def intervals_overlap(a: tuple[str, str, int, int], b: tuple[str, str, int, int]) -> bool:
    """Check if two placements conflict on the same machine."""
    # a = (job_a, machine_a, start_a, end_a), b = (job_b, machine_b, start_b, end_b)
    return a[1] == b[1] and a[2] < b[3] and b[2] < a[3]


# --- Oracle Arbitration ---


def arbitrate_candidate_with_oracle(
    fixture_id: str,
    algorithm: str,
    candidate: CandidateSchedule | None,
    problem: dict[str, Any],
    raw_status: str,
    c4_duration_ns: int,
    solver_metadata: dict[str, Any] | None = None,
    oracle_validator: Callable[[dict[str, Any], list[dict[str, Any]], int | None], list[str]] | None = None,
) -> ValidatedResult:
    """Arbitrate candidate schedule against the independent pilot oracle.

    Measures C5 in nanoseconds. Enforces is_optimal_makespan_proof == False.
    """
    validator = oracle_validator if oracle_validator is not None else _get_check_schedule()
    metadata = dict(solver_metadata or {})
    metadata["raw_status"] = raw_status
    c4_duration_s = c4_duration_ns / 1_000_000_000.0

    if candidate is None:
        if raw_status == "TIMEOUT":
            status = SolverStatus.TIMEOUT
        elif raw_status == "INFEASIBLE":
            status = SolverStatus.INFEASIBLE
        else:
            status = SolverStatus.UNKNOWN

        return ValidatedResult(
            fixture_id=fixture_id,
            algorithm=algorithm,
            status=status,
            is_feasible=False,
            is_first_feasible=False,
            is_optimal_makespan_proof=False,
            schedule=None,
            makespan=None,
            oracle_errors=(),
            c4_duration_ns=c4_duration_ns,
            c5_duration_ns=0,
            c4_duration_s=c4_duration_s,
            c5_duration_s=0.0,
            total_dynamic_wall_s=c4_duration_s,
            solver_metadata=metadata,
        )

    solution_dicts = [
        {
            "job_id": item.job_id,
            "machine_id": item.machine_id,
            "start_time": item.start_time,
            "completion_time": item.completion_time,
        }
        for item in candidate.items
    ]

    t0_c5 = time.perf_counter_ns()
    oracle_errors = validator(problem, solution_dicts, candidate.reported_makespan)
    t1_c5 = time.perf_counter_ns()
    c5_duration_ns = max(0, t1_c5 - t0_c5)
    c5_duration_s = c5_duration_ns / 1_000_000_000.0
    total_dynamic_wall_s = c4_duration_s + c5_duration_s

    if len(oracle_errors) == 0:
        return ValidatedResult(
            fixture_id=fixture_id,
            algorithm=algorithm,
            status=SolverStatus.SUCCESS,
            is_feasible=True,
            is_first_feasible=True,
            is_optimal_makespan_proof=False,
            schedule=candidate,
            makespan=candidate.reported_makespan,
            oracle_errors=(),
            c4_duration_ns=c4_duration_ns,
            c5_duration_ns=c5_duration_ns,
            c4_duration_s=c4_duration_s,
            c5_duration_s=c5_duration_s,
            total_dynamic_wall_s=total_dynamic_wall_s,
            solver_metadata=metadata,
        )
    else:
        return ValidatedResult(
            fixture_id=fixture_id,
            algorithm=algorithm,
            status=SolverStatus.ORACLE_FAILED,
            is_feasible=False,
            is_first_feasible=False,
            is_optimal_makespan_proof=False,
            schedule=None,
            makespan=None,
            oracle_errors=tuple(str(e) for e in oracle_errors),
            c4_duration_ns=c4_duration_ns,
            c5_duration_ns=c5_duration_ns,
            c4_duration_s=c4_duration_s,
            c5_duration_s=c5_duration_s,
            total_dynamic_wall_s=total_dynamic_wall_s,
            solver_metadata=metadata,
        )


# --- Abstract Base Solver Backend ---


class BaseSolverBackend(ABC):
    """Abstract base class for classical solver and heuristic backends."""

    algorithm: str

    @abstractmethod
    def find_candidate(
        self,
        problem_input: dict[str, Any] | SolverInput,
        timeout_seconds: float = 30.0,
        horizon: int | None = None,
        **kwargs: Any,
    ) -> tuple[CandidateSchedule | None, str, int, dict[str, Any]]:
        """Execute core solver search, returning (candidate, raw_status, c4_duration_ns, metadata)."""
        ...

    def solve_candidate(
        self,
        problem_input: dict[str, Any] | SolverInput,
        timeout_seconds: float = 30.0,
        horizon: int | None = None,
        **kwargs: Any,
    ) -> CandidateSchedule | None:
        """Convenience method returning CandidateSchedule or None."""
        candidate, _, _, _ = self.find_candidate(
            problem_input, timeout_seconds=timeout_seconds, horizon=horizon, **kwargs
        )
        return candidate

    def solve(
        self,
        problem_input: dict[str, Any] | SolverInput,
        timeout_seconds: float = 30.0,
        horizon: int | None = None,
        **kwargs: Any,
    ) -> ValidatedResult:
        """Execute solver and perform independent oracle arbitration."""
        fixture_id, problem_dict, eff_horizon = normalize_problem_input(problem_input, horizon)
        candidate, raw_status, c4_duration_ns, metadata = self.find_candidate(
            problem_input, timeout_seconds=timeout_seconds, horizon=eff_horizon, **kwargs
        )
        return arbitrate_candidate_with_oracle(
            fixture_id=fixture_id,
            algorithm=self.algorithm,
            candidate=candidate,
            problem=problem_dict,
            raw_status=raw_status,
            c4_duration_ns=c4_duration_ns,
            solver_metadata=metadata,
        )


# --- 1. CP-SAT Solver ---


class CPSATSolver(BaseSolverBackend):
    """Google OR-Tools CP-SAT parallel machine scheduling solver."""

    algorithm: str = "cp_sat"

    def __init__(
        self,
        seed: int | None = 20271101,
        num_search_workers: int = 1,
        default_timeout_seconds: float = 30.0,
    ) -> None:
        self.seed = seed
        self.num_search_workers = num_search_workers
        self.default_timeout_seconds = default_timeout_seconds

    def find_candidate(
        self,
        problem_input: dict[str, Any] | SolverInput,
        timeout_seconds: float | None = None,
        horizon: int | None = None,
        seed: int | None = None,
        **kwargs: Any,
    ) -> tuple[CandidateSchedule | None, str, int, dict[str, Any]]:
        fixture_id, problem_dict, eff_horizon = normalize_problem_input(problem_input, horizon)
        eff_timeout = self.default_timeout_seconds if timeout_seconds is None else timeout_seconds
        eff_seed = self.seed if seed is None else seed

        t0_c4 = time.perf_counter_ns()
        cand_list = generate_candidates(problem_dict, eff_horizon)

        # Check if any job has 0 feasible placements
        jobs_with_candidates = {c[0] for c in cand_list}
        if set(problem_dict["jobs"]) - jobs_with_candidates:
            t1_c4 = time.perf_counter_ns()
            c4_ns = max(0, t1_c4 - t0_c4)
            return None, "INFEASIBLE", c4_ns, {"reason": "missing_job_candidates"}

        cp_model = _get_cp_model()
        model = cp_model.CpModel()
        intervals_by_machine: dict[str, list[Any]] = {m: [] for m in problem_dict["machines"]}
        x_vars: dict[tuple[str, str, int, int], Any] = {}

        # Add optional interval variables for task candidates
        for c in cand_list:
            j, m, s, e = c
            var = model.NewBoolVar(f"x_{j}_{m}_{s}_{e}")
            x_vars[c] = var
            iv = model.NewOptionalIntervalVar(s, e - s, e, var, f"opt_{j}_{m}_{s}_{e}")
            intervals_by_machine[m].append(iv)

        # Exactly one candidate placement per job
        for j in problem_dict["jobs"]:
            model.AddExactlyOne([x_vars[c] for c in cand_list if c[0] == j])

        # Non-overlapping machine constraints
        for m in problem_dict["machines"]:
            if intervals_by_machine[m]:
                model.AddNoOverlap(intervals_by_machine[m])

        solver = cp_model.CpSolver()
        if eff_timeout is not None and eff_timeout > 0:
            solver.parameters.max_time_in_seconds = float(eff_timeout)
        solver.parameters.num_search_workers = self.num_search_workers
        if eff_seed is not None:
            solver.parameters.random_seed = int(eff_seed)

        status_code = solver.Solve(model)
        t1_c4 = time.perf_counter_ns()
        c4_duration_ns = max(0, t1_c4 - t0_c4)

        status_name = solver.StatusName(status_code)
        metadata = {
            "solver_status_name": status_name,
            "wall_time": solver.WallTime(),
            "deterministic_time": getattr(solver, "deterministic_time", None),
            "num_branches": solver.NumBranches(),
        }

        if status_code in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            chosen = [c for c in cand_list if solver.BooleanValue(x_vars[c])]
            # Deterministic ordering by start time, machine, job
            chosen.sort(key=lambda it: (it[2], it[1], it[0]))
            items = tuple(
                CandidateScheduleItem(
                    job_id=c[0],
                    machine_id=c[1],
                    start_time=c[2],
                    completion_time=c[3],
                )
                for c in chosen
            )
            makespan = max(it.completion_time for it in items) if items else None
            candidate = CandidateSchedule(
                fixture_id=fixture_id,
                algorithm=self.algorithm,
                items=items,
                raw_status=status_name,
                reported_makespan=makespan,
                c4_duration_ns=c4_duration_ns,
                c4_duration_s=c4_duration_ns / 1_000_000_000.0,
            )
            return candidate, status_name, c4_duration_ns, metadata

        if status_code == cp_model.INFEASIBLE:
            return None, "INFEASIBLE", c4_duration_ns, metadata

        # Status is UNKNOWN or MODEL_INVALID; check if timed out
        timed_out = (
            solver.WallTime() >= eff_timeout
            or (c4_duration_ns / 1_000_000_000.0) >= eff_timeout
        )
        raw_status = "TIMEOUT" if timed_out else "UNKNOWN"
        return None, raw_status, c4_duration_ns, metadata


# --- 2. Deterministic DFS Search Solver ---


class DFSSolver(BaseSolverBackend):
    """Deterministic recursive depth-first backtracking search solver."""

    algorithm: str = "dfs"

    def __init__(self, default_timeout_seconds: float = 30.0) -> None:
        self.default_timeout_seconds = default_timeout_seconds

    def find_candidate(
        self,
        problem_input: dict[str, Any] | SolverInput,
        timeout_seconds: float | None = None,
        horizon: int | None = None,
        **kwargs: Any,
    ) -> tuple[CandidateSchedule | None, str, int, dict[str, Any]]:
        fixture_id, problem_dict, eff_horizon = normalize_problem_input(problem_input, horizon)
        eff_timeout = self.default_timeout_seconds if timeout_seconds is None else timeout_seconds
        timeout_ns = int(eff_timeout * 1_000_000_000)

        t0_c4 = time.perf_counter_ns()
        cand_list = generate_candidates(problem_dict, eff_horizon)
        groups = {j: [c for c in cand_list if c[0] == j] for j in problem_dict["jobs"]}

        # If any job has 0 candidates, search is immediately refutable as INFEASIBLE
        if any(len(groups[j]) == 0 for j in problem_dict["jobs"]):
            t1_c4 = time.perf_counter_ns()
            c4_ns = max(0, t1_c4 - t0_c4)
            return None, "INFEASIBLE", c4_ns, {"nodes_explored": 0, "reason": "empty_domain"}

        # Deterministic MRV variable ordering (fewest candidate branches first, tie-break by job_id)
        job_order = sorted(problem_dict["jobs"], key=lambda j: (len(groups[j]), j))

        selected: list[tuple[str, str, int, int]] = []
        witness: list[tuple[str, str, int, int]] | None = None
        nodes = 0
        timed_out = False

        def dfs(depth: int) -> bool:
            nonlocal nodes, witness, timed_out
            nodes += 1
            if time.perf_counter_ns() - t0_c4 >= timeout_ns:
                timed_out = True
                return True
            if depth == len(job_order):
                witness = list(selected)
                return True

            job = job_order[depth]
            # Deterministic value ordering: completion_time, start_time, machine_id
            ranked = sorted(groups[job], key=lambda c: (c[3], c[2], c[1]))
            for cand in ranked:
                if all(not intervals_overlap(cand, prev) for prev in selected):
                    selected.append(cand)
                    if dfs(depth + 1):
                        return True
                    selected.pop()
                    if timed_out:
                        return True
            return False

        dfs(0)
        t1_c4 = time.perf_counter_ns()
        c4_duration_ns = max(0, t1_c4 - t0_c4)
        metadata = {"nodes_explored": nodes}

        if timed_out:
            return None, "TIMEOUT", c4_duration_ns, metadata

        if witness is not None:
            # Deterministic ordering by start time, machine, job
            witness.sort(key=lambda it: (it[2], it[1], it[0]))
            items = tuple(
                CandidateScheduleItem(
                    job_id=c[0],
                    machine_id=c[1],
                    start_time=c[2],
                    completion_time=c[3],
                )
                for c in witness
            )
            makespan = max(it.completion_time for it in items) if items else None
            candidate = CandidateSchedule(
                fixture_id=fixture_id,
                algorithm=self.algorithm,
                items=items,
                raw_status="FEASIBLE",
                reported_makespan=makespan,
                c4_duration_ns=c4_duration_ns,
                c4_duration_s=c4_duration_ns / 1_000_000_000.0,
            )
            return candidate, "FEASIBLE", c4_duration_ns, metadata

        # Exhaustive search completed without witness -> INFEASIBLE proof
        return None, "INFEASIBLE", c4_duration_ns, metadata


# --- 3. Deterministic Priority-Based Greedy Solver ---


class GreedySolver(BaseSolverBackend):
    """Deterministic priority-based greedy heuristic solver."""

    algorithm: str = "greedy"

    def __init__(self, default_timeout_seconds: float = 30.0) -> None:
        self.default_timeout_seconds = default_timeout_seconds

    def find_candidate(
        self,
        problem_input: dict[str, Any] | SolverInput,
        timeout_seconds: float | None = None,
        horizon: int | None = None,
        **kwargs: Any,
    ) -> tuple[CandidateSchedule | None, str, int, dict[str, Any]]:
        fixture_id, problem_dict, eff_horizon = normalize_problem_input(problem_input, horizon)
        eff_timeout = self.default_timeout_seconds if timeout_seconds is None else timeout_seconds
        timeout_ns = int(eff_timeout * 1_000_000_000)

        t0_c4 = time.perf_counter_ns()
        cand_list = generate_candidates(problem_dict, eff_horizon)
        groups = {j: [c for c in cand_list if c[0] == j] for j in problem_dict["jobs"]}

        release_times = problem_dict.get("release_times", {})
        processing_times = problem_dict["processing_times"]

        # Deterministic job priority: earliest release time, shortest min duration, job_id
        job_order = sorted(
            problem_dict["jobs"],
            key=lambda j: (
                release_times.get(j, 0),
                min(processing_times[j].values()) if processing_times.get(j) else 0,
                j,
            ),
        )

        selected: list[tuple[str, str, int, int]] = []
        timed_out = False

        for job in job_order:
            if time.perf_counter_ns() - t0_c4 >= timeout_ns:
                timed_out = True
                break

            # Earliest feasible placement: sorted by start_time, completion_time, machine_id
            ranked = sorted(groups.get(job, []), key=lambda c: (c[2], c[3], c[1]))
            found = next(
                (c for c in ranked if all(not intervals_overlap(c, prev) for prev in selected)),
                None,
            )
            if found is None:
                # Greedy cannot place this job; aborts placement
                break
            selected.append(found)

        t1_c4 = time.perf_counter_ns()
        c4_duration_ns = max(0, t1_c4 - t0_c4)
        metadata = {
            "placed_jobs": len(selected),
            "total_jobs": len(problem_dict["jobs"]),
        }

        if timed_out:
            return None, "TIMEOUT", c4_duration_ns, metadata

        if len(selected) == len(problem_dict["jobs"]):
            selected.sort(key=lambda it: (it[2], it[1], it[0]))
            items = tuple(
                CandidateScheduleItem(
                    job_id=c[0],
                    machine_id=c[1],
                    start_time=c[2],
                    completion_time=c[3],
                )
                for c in selected
            )
            makespan = max(it.completion_time for it in items) if items else None
            candidate = CandidateSchedule(
                fixture_id=fixture_id,
                algorithm=self.algorithm,
                items=items,
                raw_status="FEASIBLE",
                reported_makespan=makespan,
                c4_duration_ns=c4_duration_ns,
                c4_duration_s=c4_duration_ns / 1_000_000_000.0,
            )
            return candidate, "FEASIBLE", c4_duration_ns, metadata

        # Incomplete placement -> maps to UNKNOWN, NEVER INFEASIBLE (Epistemic invariant)
        return None, "UNKNOWN", c4_duration_ns, metadata


# --- 4. Stochastic Randomized Search Solver ---


class RandomizedSearchSolver(BaseSolverBackend):
    """Stochastic heuristic search solver with C6 failed-attempts measurement."""

    algorithm: str = "randomized_search"

    def __init__(
        self,
        seed: int | None = 20271101,
        max_attempts: int = 10000,
        default_timeout_seconds: float = 30.0,
    ) -> None:
        self.seed = seed
        self.max_attempts = max_attempts
        self.default_timeout_seconds = default_timeout_seconds

    def find_candidate(
        self,
        problem_input: dict[str, Any] | SolverInput,
        timeout_seconds: float | None = None,
        horizon: int | None = None,
        seed: int | None = None,
        max_attempts: int | None = None,
        **kwargs: Any,
    ) -> tuple[CandidateSchedule | None, str, int, dict[str, Any]]:
        fixture_id, problem_dict, eff_horizon = normalize_problem_input(problem_input, horizon)
        eff_timeout = self.default_timeout_seconds if timeout_seconds is None else timeout_seconds
        eff_max_attempts = self.max_attempts if max_attempts is None else max_attempts
        eff_seed = self.seed if seed is None else seed
        timeout_ns = int(eff_timeout * 1_000_000_000)

        t0_c4 = time.perf_counter_ns()
        cand_list = generate_candidates(problem_dict, eff_horizon)
        by_job = {j: [c for c in cand_list if c[0] == j] for j in problem_dict["jobs"]}

        # If any job has no candidates, cannot construct schedule
        if any(len(by_job[j]) == 0 for j in problem_dict["jobs"]):
            t1_c4 = time.perf_counter_ns()
            c4_ns = max(0, t1_c4 - t0_c4)
            return None, "UNKNOWN", c4_ns, {"c6_duration_ns": c4_ns, "c6_duration_s": c4_ns / 1e9, "attempts": 0}

        rng = random.Random(eff_seed)
        c6_duration_ns = 0
        witness: list[tuple[str, str, int, int]] | None = None
        attempts_executed = 0
        timed_out = False

        jobs = sorted(problem_dict["jobs"])

        for attempt in range(eff_max_attempts):
            t_att_start = time.perf_counter_ns()
            if t_att_start - t0_c4 >= timeout_ns:
                timed_out = True
                break

            attempts_executed += 1
            draw = [rng.choice(by_job[j]) for j in jobs]
            conflict = any(intervals_overlap(a, b) for i, a in enumerate(draw) for b in draw[i + 1 :])
            t_att_end = time.perf_counter_ns()

            if not conflict:
                witness = draw
                break
            else:
                c6_duration_ns += max(0, t_att_end - t_att_start)

        t1_c4 = time.perf_counter_ns()
        c4_duration_ns = max(0, t1_c4 - t0_c4)

        # Enforce C6 invariant: 0 <= c6 <= c4
        c6_duration_ns = min(c6_duration_ns, c4_duration_ns)
        c6_duration_s = c6_duration_ns / 1_000_000_000.0

        metadata = {
            "seed": eff_seed,
            "attempts": attempts_executed,
            "max_attempts": eff_max_attempts,
            "c6_duration_ns": c6_duration_ns,
            "c6_duration_s": c6_duration_s,
        }

        if timed_out:
            return None, "TIMEOUT", c4_duration_ns, metadata

        if witness is not None:
            witness.sort(key=lambda it: (it[2], it[1], it[0]))
            items = tuple(
                CandidateScheduleItem(
                    job_id=c[0],
                    machine_id=c[1],
                    start_time=c[2],
                    completion_time=c[3],
                )
                for c in witness
            )
            makespan = max(it.completion_time for it in items) if items else None
            candidate = CandidateSchedule(
                fixture_id=fixture_id,
                algorithm=self.algorithm,
                items=items,
                raw_status="FEASIBLE",
                reported_makespan=makespan,
                c4_duration_ns=c4_duration_ns,
                c4_duration_s=c4_duration_ns / 1_000_000_000.0,
            )
            return candidate, "FEASIBLE", c4_duration_ns, metadata

        # Budget exhausted without finding witness -> maps to UNKNOWN, NEVER INFEASIBLE
        return None, "UNKNOWN", c4_duration_ns, metadata


# --- Registry & Lookup ---


ALL_SOLVERS: dict[str, type[BaseSolverBackend]] = {
    "cp_sat": CPSATSolver,
    "dfs": DFSSolver,
    "greedy": GreedySolver,
    "randomized_search": RandomizedSearchSolver,
}


def get_solver(algorithm: str, **kwargs: Any) -> BaseSolverBackend:
    """Instantiate a solver backend by algorithm identifier."""
    clean = algorithm.strip().lower()
    if clean not in ALL_SOLVERS:
        raise ValueError(f"Unknown solver algorithm: {algorithm!r}. Available: {list(ALL_SOLVERS.keys())}")
    return ALL_SOLVERS[clean](**kwargs)
