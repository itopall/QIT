"""Canonical parallel-machine scheduling contract, solvers, and independent validation."""

from __future__ import annotations

import csv
import io
import math
import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Tuple

from qit_solver.constants import (
    CP_SAT_SOLVER_ID,
    DEFAULT_CP_SAT_SEED,
    DEFAULT_CP_SAT_TIME_LIMIT,
    DEFAULT_CP_SAT_WORKERS,
)
from qit_solver.exceptions import ProblemValidationError, SolutionValidationError, SolverExecutionError
from qit_solver.model import is_finite_number
from qit_solver.validator import check_objective_integrity

FAMILY = "parallel_machine_scheduling"
EXACT_SAFETY_BOUND = 50_000
EXACT_AUTO_THRESHOLD = 10_000
MAX_SAFE_TIME = 2**53 - 1
MAX_AVAILABLE = 128
MAX_MAINTENANCE = 128
MAX_INTERVALS = 2048
EXACT_WINDOW_BUDGET = 1_000_000
CALENDAR_INTENT_TERMS = ("calendar", "maintenance", "shift", "availability", "downtime",
                         "available_window", "work_window", "working_hours", "vardiya", "bakım", "bakim")


def is_calendar_intent_key(key: Any) -> bool:
    return isinstance(key, str) and any(term in key.lower() for term in CALENDAR_INTENT_TERMS)


def _safe_time(value: Any) -> bool:
    return type(value) is int and 0 <= value <= MAX_SAFE_TIME


def _windows(calendar: Mapping[str, Any]) -> List[Tuple[int, int]]:
    """Solver-only subtraction; validation reconstructs windows independently."""
    result = []
    maintenance = calendar.get("maintenance", [])
    for start, end in calendar["available"]:
        cursor = start
        for left, right in maintenance:
            if right <= cursor or left >= end:
                continue
            if left > cursor:
                result.append((cursor, left))
            cursor = max(cursor, right)
        if cursor < end:
            result.append((cursor, end))
    return result


def _place(windows: List[Tuple[int, int]], ready: int, duration: int, budget: List[int]) -> Optional[Tuple[int, int]]:
    for left, right in windows:
        budget[0] += 1
        if budget[0] > EXACT_WINDOW_BUDGET:
            raise SolverExecutionError("Scheduling calendar window access safety bound exceeded")
        start = max(left, ready)
        if start + duration <= right and start + duration <= MAX_SAFE_TIME:
            return start, start + duration
    return None


@dataclass(frozen=True)
class SchedulingProblem:
    problem_id: str
    problem_type: str
    jobs: List[str]
    machines: List[str]
    processing_times: Dict[str, Dict[str, float]]
    job_eligibility: Optional[Dict[str, List[str]]] = None
    release_times: Optional[Dict[str, float]] = None
    due_dates: Optional[Dict[str, float]] = None
    priority_weights: Optional[Dict[str, float]] = None
    machine_calendars: Optional[Dict[str, Dict[str, List[List[int]]]]] = None
    horizon: Optional[int] = None
    time_unit: Optional[str] = None

    def __post_init__(self):
        validate_scheduling_problem(self)

    def eligible(self, job: str) -> List[str]:
        return self.job_eligibility[job] if self.job_eligibility and job in self.job_eligibility else self.machines

    def release(self, job: str) -> float:
        return self.release_times.get(job, 0 if self.machine_calendars is not None else 0.0) if self.release_times else (0 if self.machine_calendars is not None else 0.0)

    def due_date(self, job: str) -> Optional[float]:
        return self.due_dates.get(job) if self.due_dates else None

    def priority_weight(self, job: str) -> float:
        if self.priority_weights is not None and job in self.priority_weights:
            return self.priority_weights[job]
        return 1 if self.machine_calendars is not None else 1.0

    def to_dict(self) -> Dict[str, Any]:
        d = {"problem_id": self.problem_id, "problem_type": self.problem_type,
             "jobs": list(self.jobs), "machines": list(self.machines),
             "processing_times": {j: dict(row) for j, row in self.processing_times.items()}}
        for name in ("job_eligibility", "release_times", "due_dates", "priority_weights"):
            value = getattr(self, name)
            if value is not None:
                d[name] = value
        if self.machine_calendars is not None:
            d["machine_calendars"] = {m: {k: [list(interval) for interval in v] for k, v in calendar.items()}
                                      for m, calendar in self.machine_calendars.items()}
            d["horizon"] = self.horizon
            d["time_unit"] = self.time_unit
        return d


def _ids(value: Any, name: str) -> List[str]:
    if not isinstance(value, list) or not value:
        raise ProblemValidationError(f"{name} must be a non-empty list")
    if any(not isinstance(v, str) or not v.strip() for v in value):
        raise ProblemValidationError(f"{name} IDs must be non-empty strings")
    if len(set(value)) != len(value):
        raise ProblemValidationError(f"Duplicate {name} ID")
    return list(value)


def validate_scheduling_problem(p: SchedulingProblem) -> None:
    if not isinstance(p.problem_id, str) or not p.problem_id.strip():
        raise ProblemValidationError("problem_id must be a non-empty string")
    if p.problem_type != FAMILY:
        raise ProblemValidationError(f"Unsupported problem_type {p.problem_type!r}")
    _ids(p.jobs, "job")
    _ids(p.machines, "machine")
    if p.machine_calendars is not None:
        if not _safe_time(p.horizon) or p.horizon == 0:
            raise ProblemValidationError("horizon must be a positive safe integer")
        if p.time_unit != "minute":
            raise ProblemValidationError("time_unit must be 'minute'")
        calendars = p.machine_calendars
        if not isinstance(calendars, dict) or set(calendars) != set(p.machines):
            raise ProblemValidationError("machine_calendars must contain exactly the known machines")
        total = 0
        for m, calendar in calendars.items():
            if not isinstance(calendar, dict) or set(calendar) - {"available", "maintenance"} or "available" not in calendar:
                raise ProblemValidationError(f"machine_calendars[{m!r}] requires available and optional maintenance")
            for kind, limit in (("available", MAX_AVAILABLE), ("maintenance", MAX_MAINTENANCE)):
                values = calendar.get(kind, [])
                if not isinstance(values, list) or len(values) > limit:
                    raise ProblemValidationError(f"machine_calendars[{m!r}].{kind} exceeds limit {limit} or is not a list")
                total += len(values)
                previous = -1
                for interval in values:
                    if (not isinstance(interval, (list, tuple)) or len(interval) != 2 or
                            not all(_safe_time(v) for v in interval) or not previous <= interval[0] < interval[1] <= p.horizon):
                        raise ProblemValidationError(f"Invalid machine_calendars[{m!r}].{kind} interval {interval!r}")
                    previous = interval[1]
            for left, right in calendar.get("maintenance", []):
                if not any(start <= left < right <= end for start, end in calendar["available"]):
                    raise ProblemValidationError(f"machine_calendars[{m!r}].maintenance outside one available interval")
        if total > MAX_INTERVALS:
            raise ProblemValidationError(f"machine_calendars total intervals exceed {MAX_INTERVALS}")
    elif p.horizon is not None or p.time_unit is not None:
        raise ProblemValidationError("horizon/time_unit require machine_calendars")
    if not isinstance(p.processing_times, dict) or set(p.processing_times) != set(p.jobs):
        raise ProblemValidationError("processing_times must contain exactly the known jobs")
    if p.job_eligibility is not None:
        if not isinstance(p.job_eligibility, dict) or set(p.job_eligibility) - set(p.jobs):
            raise ProblemValidationError("Malformed job_eligibility or unknown job")
        for j, machines in p.job_eligibility.items():
            if not isinstance(machines, list) or not machines or any(not isinstance(m, str) or m not in p.machines for m in machines) or len(set(machines)) != len(machines):
                raise ProblemValidationError(f"Malformed eligibility for job {j!r}")
    for j in p.jobs:
        row = p.processing_times[j]
        if not isinstance(row, dict) or set(row) - set(p.machines):
            raise ProblemValidationError(f"Malformed processing_times for job {j!r}")
        for m in p.eligible(j):
            if m not in row:
                raise ProblemValidationError(f"Missing processing time for eligible pair {j!r}, {m!r}")
        for m, duration in row.items():
            if (not _safe_time(duration) if p.machine_calendars is not None else not is_finite_number(duration)) or duration <= 0:
                raise ProblemValidationError(f"Processing time for {j!r}, {m!r} must be finite and positive")
    for name in ("release_times", "due_dates", "priority_weights"):
        values = getattr(p, name)
        if values is not None:
            if not isinstance(values, dict) or set(values) - set(p.jobs):
                raise ProblemValidationError(f"Malformed {name}")
            for j, value in values.items():
                if name == "priority_weights":
                    if not is_finite_number(value) or value < 0:
                        raise ProblemValidationError(f"{name}[{j!r}] must be finite and non-negative")
                else:
                    if (not _safe_time(value) if p.machine_calendars is not None else not is_finite_number(value)) or value < 0:
                        raise ProblemValidationError(f"{name}[{j!r}] must be finite and non-negative")


def parse_scheduling_dict(data: Mapping[str, Any]) -> SchedulingProblem:
    if data.get("problem_type") != FAMILY:
        raise ProblemValidationError("Unsupported scheduling problem_type")
    unknown_calendar = [key for key in data if is_calendar_intent_key(key) and key != "machine_calendars"]
    if unknown_calendar:
        raise ProblemValidationError(f"Unknown calendar field(s): {unknown_calendar}")
    for optional in ("job_eligibility", "release_times", "due_dates", "priority_weights"):
        if optional in data and data[optional] is None:
            raise ProblemValidationError(f"Malformed {optional}: use omission for an absent optional field")
    p_weights = data.get("priority_weights")
    if p_weights is None and "priority_weights" not in data:
        for alias in ("weights", "tardiness_weights", "job_weights"):
            if alias in data:
                if data[alias] is None:
                    raise ProblemValidationError(f"Malformed {alias}: use omission for an absent optional field")
                p_weights = data[alias]
                break
    return SchedulingProblem(
        problem_id=data.get("problem_id"), problem_type=FAMILY,
        jobs=data.get("jobs"), machines=data.get("machines"),
        processing_times=data.get("processing_times"),
        job_eligibility=data.get("job_eligibility"),
        release_times=data.get("release_times"), due_dates=data.get("due_dates"),
        priority_weights=p_weights,
        machine_calendars=data.get("machine_calendars") if "machine_calendars" not in data or data["machine_calendars"] is not None else _invalid_calendar(),
        horizon=data.get("horizon"), time_unit=data.get("time_unit"),
    )


def _invalid_calendar():
    raise ProblemValidationError("machine_calendars cannot be null")


def normalize_scheduling_objective(objective: Optional[str]) -> str:
    if not objective:
        return "makespan"
    cleaned = str(objective).strip().lower()
    if cleaned in ("makespan", "min_makespan", "minimize_makespan"):
        return "makespan"
    if cleaned in ("min_total_tardiness", "total_tardiness", "minimize_total_tardiness", "tardiness"):
        return "min_total_tardiness"
    if cleaned in ("min_weighted_tardiness", "weighted_tardiness", "minimize_weighted_tardiness"):
        return "min_weighted_tardiness"
    return cleaned


@dataclass(frozen=True)
class ScheduledJob:
    job_id: str
    machine_id: str
    start_time: float
    completion_time: float

    def to_dict(self) -> Dict[str, Any]:
        return vars(self).copy()


@dataclass(frozen=True)
class SchedulingCandidate:
    scheduled_jobs: List[ScheduledJob]
    solver_id: str
    solver_status: str = "SUCCESS"
    reported_makespan: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    objective_name: str = "makespan"
    reported_objective: Optional[float] = None

    def __post_init__(self):
        if self.reported_objective is None and self.reported_makespan is not None:
            object.__setattr__(self, "reported_objective", self.reported_makespan)
        elif self.reported_makespan is None and self.reported_objective is not None and normalize_scheduling_objective(self.objective_name) == "makespan":
            object.__setattr__(self, "reported_makespan", self.reported_objective)


@dataclass(frozen=True)
class SchedulingValidationReport:
    validation_status: str
    is_structurally_valid: bool
    is_feasible: bool
    recalculated_objective: Optional[float]
    objective_integrity_status: str
    is_objective_consistent: Optional[bool]
    error_messages: List[str]
    objective_name: str = "makespan"
    metrics: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return vars(self).copy()


def validate_scheduling_candidate(
    p: SchedulingProblem,
    candidate: Any,
    objective: Optional[str] = None,
) -> SchedulingValidationReport:
    errors: List[str] = []
    if not isinstance(candidate, SchedulingCandidate) or not isinstance(candidate.scheduled_jobs, list):
        errors.append("Candidate must be a SchedulingCandidate with scheduled_jobs list")
        return SchedulingValidationReport("INVALID", False, False, None, "UNCHECKED", None, errors)

    raw_objective = objective or getattr(candidate, "objective_name", "makespan") or "makespan"
    eff_objective = normalize_scheduling_objective(raw_objective)
    if eff_objective not in ("makespan", "min_total_tardiness", "min_weighted_tardiness"):
        errors.append(f"Unsupported scheduling objective: {raw_objective!r}")

    # Check objective contract: tardiness objectives require due dates for all jobs
    if eff_objective in ("min_total_tardiness", "min_weighted_tardiness"):
        if p.due_dates is None or set(p.jobs) - set(p.due_dates):
            missing_dd = sorted(set(p.jobs) - set(p.due_dates or {}))
            errors.append(f"Tardiness objective ({eff_objective}) requires due dates for all jobs; missing: {missing_dd}")

    seen: set[str] = set()
    intervals: Dict[str, List[Tuple[float, float, str]]] = {m: [] for m in p.machines}
    completions: List[float] = []
    job_completions: Dict[str, float] = {}

    for item in candidate.scheduled_jobs:
        if not isinstance(item, ScheduledJob):
            errors.append("Scheduled job must be a ScheduledJob")
            continue
        j, m, start, end = item.job_id, item.machine_id, item.start_time, item.completion_time
        if not isinstance(j, str) or j not in p.jobs:
            errors.append(f"Unknown job {j!r}")
            continue
        if j in seen:
            errors.append(f"Duplicate job {j!r}")
        seen.add(j)
        if not isinstance(m, str) or m not in p.machines:
            errors.append(f"Unknown machine {m!r}")
            continue
        if m not in p.eligible(j):
            errors.append(f"Ineligible machine {m!r} for job {j!r}")
            continue
        if (not _safe_time(start) or not _safe_time(end)) if p.machine_calendars is not None else (not is_finite_number(start) or not is_finite_number(end)):
            errors.append(f"Non-finite or non-numeric time for job {j!r}")
            continue
        if start < 0:
            errors.append(f"Negative start time for job {j!r}")
        if start < p.release(j) and (p.machine_calendars is not None or not math.isclose(start, p.release(j), rel_tol=1e-9, abs_tol=1e-12)):
            errors.append(f"Release time violation for job {j!r}")
        duration = p.processing_times[j][m]
        expected_end = start + duration
        if (not _safe_time(expected_end) or end != expected_end) if p.machine_calendars is not None else (not math.isfinite(expected_end) or not math.isclose(end, expected_end, rel_tol=1e-9, abs_tol=1e-12)):
            errors.append(f"Completion time inconsistency for job {j!r}")
        if p.machine_calendars is not None:
            if end <= start or end > p.horizon:
                errors.append(f"Horizon or interval violation for job {j!r} on machine {m!r}")
            # Reconstruct from original intervals without solver window helpers.
            maintenance_overlap = any(start < right and left < end
                                      for left, right in p.machine_calendars[m].get("maintenance", []))
            contained = False
            for left, right in p.machine_calendars[m]["available"]:
                if left <= start < end <= right:
                    contained = True
                    break
            if maintenance_overlap:
                errors.append(f"MAINTENANCE_OVERLAP: job {j!r}, machine {m!r}, [{start},{end})")
            elif not contained:
                errors.append(f"CALENDAR_WINDOW_VIOLATION: job {j!r}, machine {m!r}, [{start},{end})")
        intervals[m].append((start, end, j))
        completions.append(end)
        job_completions[j] = end

    missing = set(p.jobs) - seen
    if missing:
        errors.append(f"Missing jobs: {sorted(missing)}")
    for m, jobs in intervals.items():
        jobs.sort()
        for previous, following in zip(jobs, jobs[1:]):
            if following[0] < previous[1] and (p.machine_calendars is not None or not math.isclose(following[0], previous[1], rel_tol=1e-9, abs_tol=1e-12)):
                errors.append(f"Overlap on machine {m!r}: {previous[2]!r}, {following[2]!r}")

    makespan = max(completions) if completions else None

    total_tardiness: Optional[float] = None
    weighted_tardiness: Optional[float] = None
    tardy_jobs_count = 0
    job_tardiness: Dict[str, float] = {}

    if p.due_dates is not None:
        tt = 0.0 if p.machine_calendars is None else 0
        wt = 0.0 if p.machine_calendars is None else 0
        for j in p.jobs:
            if j in job_completions and j in p.due_dates:
                c_j = job_completions[j]
                d_j = p.due_dates[j]
                t_j = max(0, c_j - d_j) if p.machine_calendars is not None else max(0.0, c_j - d_j)
                job_tardiness[j] = t_j
                if t_j > 0:
                    tardy_jobs_count += 1
                w_j = p.priority_weight(j)
                tt += t_j
                wt += w_j * t_j
        total_tardiness = tt
        weighted_tardiness = wt

    metrics: Dict[str, Any] = {
        "makespan": makespan,
        "total_tardiness": total_tardiness,
        "weighted_tardiness": weighted_tardiness,
        "tardy_jobs_count": tardy_jobs_count,
        "job_tardiness": job_tardiness,
    }

    if eff_objective == "makespan":
        recalculated_objective = makespan
    elif eff_objective == "min_total_tardiness":
        recalculated_objective = total_tardiness
    elif eff_objective == "min_weighted_tardiness":
        recalculated_objective = weighted_tardiness
    else:
        recalculated_objective = None

    cand_obj_name = getattr(candidate, "objective_name", None)
    if cand_obj_name and normalize_scheduling_objective(cand_obj_name) != eff_objective:
        errors.append(
            f"Candidate objective_name {cand_obj_name!r} contradicts requested objective {eff_objective!r}"
        )

    if eff_objective == "makespan" and candidate.reported_makespan is not None:
        reported = candidate.reported_makespan
    else:
        reported = getattr(candidate, "reported_objective", None)
        if reported is None and eff_objective == "makespan":
            reported = candidate.reported_makespan

    if p.machine_calendars is not None and isinstance(recalculated_objective, int):
        consistent = reported is None or (_safe_time(reported) and reported == recalculated_objective)
        integrity = "NOT_REPORTED" if reported is None else "MATCH" if consistent else "MISMATCH"
    else:
        integrity, consistent = check_objective_integrity(recalculated_objective, reported)

    if integrity == "MISMATCH":
        errors.append(f"Reported objective ({eff_objective}) {reported!r} differs from recalculated {recalculated_objective!r}")

    valid = not errors
    return SchedulingValidationReport(
        "VALID" if valid else "INVALID",
        valid,
        valid,
        recalculated_objective,
        integrity,
        consistent,
        errors,
        eff_objective,
        metrics,
    )


def estimate_exact_complexity(p: SchedulingProblem) -> int:
    """Upper bound: each permutation times each eligible machine assignment."""
    result = math.factorial(len(p.jobs))
    for j in p.jobs:
        result *= len(p.eligible(j))
    return result


def _schedule(p: SchedulingProblem, order: List[Tuple[str, str]]) -> List[ScheduledJob]:
    available = {m: 0.0 for m in p.machines}
    jobs = []
    for j, m in order:
        start = max(available[m], p.release(j))
        end = start + p.processing_times[j][m]
        jobs.append(ScheduledJob(j, m, start, end))
        available[m] = end
    return jobs


def solve_scheduling_exact(
    p: SchedulingProblem,
    safety_bound: int = EXACT_SAFETY_BOUND,
    objective: str = "makespan",
) -> SchedulingCandidate:
    eff_obj = normalize_scheduling_objective(objective)
    if eff_obj not in ("makespan", "min_total_tardiness", "min_weighted_tardiness"):
        raise SolverExecutionError(f"Unsupported scheduling objective: {objective!r}")
    if eff_obj in ("min_total_tardiness", "min_weighted_tardiness"):
        if p.due_dates is None or set(p.jobs) - set(p.due_dates):
            missing = sorted(set(p.jobs) - set(p.due_dates or {}))
            raise ProblemValidationError(f"Scheduling tardiness objective requires due dates for all jobs; missing: {missing}")

    estimate = estimate_exact_complexity(p)
    if estimate > min(safety_bound, EXACT_SAFETY_BOUND):
        raise SolverExecutionError(f"Scheduling exact safety bound exceeded: {estimate} > {min(safety_bound, EXACT_SAFETY_BOUND)}")
    best: Optional[List[ScheduledJob]] = None
    best_key = None
    leaves = 0
    windows = {m: _windows(p.machine_calendars[m]) for m in p.machines} if p.machine_calendars is not None else None
    budget = [0]

    def eval_schedule(schedule: List[ScheduledJob]) -> float:
        if eff_obj == "makespan":
            return max(x.completion_time for x in schedule)
        elif eff_obj == "min_total_tardiness":
            return sum(max(0 if p.machine_calendars is not None else 0.0, x.completion_time - p.due_dates[x.job_id]) for x in schedule)
        else:
            return sum(p.priority_weight(x.job_id) * max(0 if p.machine_calendars is not None else 0.0, x.completion_time - p.due_dates[x.job_id]) for x in schedule)

    if windows is not None:
        def calendar_visit(remaining: frozenset[str], schedule: List[ScheduledJob], available: Dict[str, int]) -> None:
            nonlocal best, best_key, leaves
            if not remaining:
                leaves += 1
                value = eval_schedule(schedule)
                key = (value, tuple((x.job_id, x.machine_id, x.start_time) for x in schedule))
                if best_key is None or key < best_key:
                    best, best_key = schedule, key
                return
            for j in sorted(remaining):
                for m in sorted(p.eligible(j)):
                    placement = _place(windows[m], max(available[m], p.release(j)), p.processing_times[j][m], budget)
                    if placement is None:
                        continue
                    start, end = placement
                    calendar_visit(remaining - {j}, schedule + [ScheduledJob(j, m, start, end)], {**available, m: end})
        calendar_visit(frozenset(p.jobs), [], {m: 0 for m in p.machines})
        if best is None:
            raise SolverExecutionError("NO_FEASIBLE_SCHEDULE: complete exact calendar search")
        makespan_val = max(x.completion_time for x in best)
        return SchedulingCandidate(
            best,
            "exact_reference",
            "OPTIMAL",
            reported_makespan=makespan_val,
            metadata={
                "method": "exhaustive_order_and_machine_enumeration",
                "estimated_complexity": estimate,
                "schedules_evaluated": leaves,
                "window_accesses": budget[0],
                "search_complete": True,
                "objective_name": eff_obj,
            },
            objective_name=eff_obj,
            reported_objective=best_key[0],
        )

    def visit(remaining: frozenset[str], order: List[Tuple[str, str]]) -> None:
        nonlocal best, best_key, leaves
        if not remaining:
            leaves += 1
            schedule = _schedule(p, order)
            value = eval_schedule(schedule)
            key = (value, tuple((x.job_id, x.machine_id, x.start_time) for x in schedule))
            if best_key is None or key < best_key:
                best, best_key = schedule, key
            return
        for j in sorted(remaining):
            for m in sorted(p.eligible(j)):
                visit(remaining - {j}, order + [(j, m)])

    visit(frozenset(p.jobs), [])
    makespan_val = max(x.completion_time for x in best) if best else 0.0
    return SchedulingCandidate(
        best or [],
        "exact_reference",
        "OPTIMAL",
        reported_makespan=makespan_val,
        metadata={
            "method": "exhaustive_order_and_machine_enumeration",
            "estimated_complexity": estimate,
            "schedules_evaluated": leaves,
            "safety_bound": EXACT_SAFETY_BOUND,
            "objective_name": eff_obj,
        },
        objective_name=eff_obj,
        reported_objective=best_key[0] if best_key is not None else None,
    )


def solve_scheduling_heuristic(p: SchedulingProblem) -> SchedulingCandidate:
    """Bounded deterministic list scheduling; no exact solver or optimum information."""
    available = {m: 0.0 for m in p.machines}
    schedule: List[ScheduledJob] = []
    order = sorted(p.jobs, key=lambda j: (p.release(j), len(p.eligible(j)), -min(p.processing_times[j][m] for m in p.eligible(j)), j))
    evaluations = 0
    windows = {m: _windows(p.machine_calendars[m]) for m in p.machines} if p.machine_calendars is not None else None
    budget = [0]
    for j in order:
        choices = []
        for m in sorted(p.eligible(j)):
            if windows is not None:
                placement = _place(windows[m], max(available[m], p.release(j)), p.processing_times[j][m], budget)
                if placement is None:
                    continue
                start, end = placement
            else:
                start = max(available[m], p.release(j))
                end = start + p.processing_times[j][m]
            choices.append((end, start, m))
            evaluations += 1
        if not choices:
            raise SolverExecutionError("HEURISTIC_NO_SCHEDULE: no fitting window for job " + j)
        end, start, m = min(choices)
        schedule.append(ScheduledJob(j, m, start, end))
        available[m] = end
    return SchedulingCandidate(schedule, "classical_heuristic", "SUCCESS", max(x.completion_time for x in schedule),
                               {"method": "deterministic_eligibility_aware_list_scheduling",
                                "machine_evaluations": evaluations, "budget": sum(len(p.eligible(j)) for j in p.jobs)})


def solve_scheduling_cp_sat(
    p: SchedulingProblem,
    config: Optional[Dict[str, Any]] = None,
) -> SchedulingCandidate:
    """Solve parallel-machine scheduling problem using Google OR-Tools CP-SAT solver."""
    from qit_solver.cp_sat import (
        _get_cp_model,
        compute_exact_integer_scaling,
        is_ortools_available,
    )

    if not is_ortools_available():
        raise SolverExecutionError("Google OR-Tools is not installed or unavailable; cannot execute CP-SAT solver.")

    cp_model = _get_cp_model()
    if cp_model is None:
        raise SolverExecutionError("Failed to initialize Google OR-Tools CP-SAT model engine.")

    cfg = dict(config or {})
    raw_objective = cfg.get("objective", "makespan")
    eff_obj = normalize_scheduling_objective(raw_objective)
    if eff_obj not in ("makespan", "min_total_tardiness", "min_weighted_tardiness"):
        raise SolverExecutionError(f"Unsupported scheduling objective: {raw_objective!r}")

    if eff_obj in ("min_total_tardiness", "min_weighted_tardiness"):
        if p.due_dates is None or set(p.jobs) - set(p.due_dates):
            missing = sorted(set(p.jobs) - set(p.due_dates or {}))
            raise ProblemValidationError(
                f"Scheduling tardiness objective requires due dates for all jobs; missing: {missing}"
            )

    time_limit_raw = cfg.get("time_limit", cfg.get("max_time_in_seconds", DEFAULT_CP_SAT_TIME_LIMIT))
    try:
        time_limit = float(time_limit_raw)
        if not math.isfinite(time_limit) or time_limit <= 0:
            raise ValueError
    except (TypeError, ValueError):
        raise SolverExecutionError(
            f"Invalid CP-SAT time_limit: {time_limit_raw!r}. Must be a positive finite number."
        )

    seed_raw = cfg.get("random_seed", cfg.get("seed", DEFAULT_CP_SAT_SEED))
    try:
        seed = int(seed_raw)
        if seed < 0 or isinstance(seed_raw, bool):
            raise ValueError
    except (TypeError, ValueError):
        raise SolverExecutionError(
            f"Invalid CP-SAT random_seed: {seed_raw!r}. Must be a non-negative integer."
        )

    num_workers_raw = cfg.get("num_workers", DEFAULT_CP_SAT_WORKERS)
    try:
        num_workers = int(num_workers_raw)
        if num_workers < 1 or isinstance(num_workers_raw, bool):
            raise ValueError
    except (TypeError, ValueError):
        raise SolverExecutionError(
            f"Invalid CP-SAT num_workers: {num_workers_raw!r}. Must be an integer >= 1."
        )

    model = cp_model.CpModel()
    time_scale = 1
    weight_scale = 1

    if p.machine_calendars is not None:
        horizon = p.horizon
        windows = {m: _windows(p.machine_calendars[m]) for m in p.machines}
        machine_intervals: Dict[str, List[Any]] = {m: [] for m in p.machines}
        assigned: Dict[Tuple[str, str], Any] = {}
        job_start_vars: Dict[Tuple[str, str], Any] = {}
        job_end_vars: Dict[Tuple[str, str], Any] = {}

        if eff_obj == "min_weighted_tardiness":
            weights_list = [p.priority_weight(j) for j in p.jobs]
            weight_scale, scaled_weights_map = compute_exact_integer_scaling(weights_list)
            scaled_weights = {j: scaled_weights_map[p.priority_weight(j)] for j in p.jobs}
        else:
            weight_scale = 1
            scaled_weights = {j: 1 for j in p.jobs}

        for j in p.jobs:
            rel = int(p.release(j))
            candidate_machines = []
            for m in p.eligible(j):
                dur = int(p.processing_times[j][m])
                fitting_windows = [
                    (idx, w) for idx, w in enumerate(windows[m])
                    if w[1] - max(w[0], rel) >= dur and w[1] <= horizon
                ]
                if not fitting_windows:
                    continue
                candidate_machines.append(m)
                asgn = model.NewBoolVar(f"assigned_{j}_{m}")
                assigned[j, m] = asgn

                if len(fitting_windows) == 1:
                    _, w = fitting_windows[0]
                    w_start = max(w[0], rel)
                    w_end = min(w[1], horizon)
                    start_var = model.NewIntVar(w_start, w_end - dur, f"start_{j}_{m}")
                    end_var = model.NewIntVar(w_start + dur, w_end, f"end_{j}_{m}")
                    interval_var = model.NewOptionalIntervalVar(
                        start_var, dur, end_var, asgn, f"interval_{j}_{m}"
                    )
                    machine_intervals[m].append(interval_var)
                    job_start_vars[j, m] = start_var
                    job_end_vars[j, m] = end_var
                else:
                    min_start = min(max(w[0], rel) for _, w in fitting_windows)
                    max_end = max(min(w[1], horizon) for _, w in fitting_windows)
                    start_var = model.NewIntVar(min_start, max_end - dur, f"start_{j}_{m}")
                    end_var = model.NewIntVar(min_start + dur, max_end, f"end_{j}_{m}")
                    interval_var = model.NewOptionalIntervalVar(
                        start_var, dur, end_var, asgn, f"interval_{j}_{m}"
                    )
                    machine_intervals[m].append(interval_var)
                    job_start_vars[j, m] = start_var
                    job_end_vars[j, m] = end_var

                    window_vars = []
                    for idx, w in fitting_windows:
                        w_var = model.NewBoolVar(f"w_{j}_{m}_{idx}")
                        window_vars.append(w_var)
                        w_start = max(w[0], rel)
                        w_end = min(w[1], horizon)
                        model.Add(start_var >= w_start).OnlyEnforceIf(w_var)
                        model.Add(end_var <= w_end).OnlyEnforceIf(w_var)
                    model.Add(sum(window_vars) == asgn)

            if not candidate_machines:
                raise SolverExecutionError(
                    f"NO_FEASIBLE_SCHEDULE: job {j!r} has no fitting calendar window on any eligible machine"
                )
            model.Add(sum(assigned[j, m] for m in candidate_machines) == 1)

        for m in p.machines:
            if machine_intervals[m]:
                model.AddNoOverlap(machine_intervals[m])

        if eff_obj == "makespan":
            makespan_var = model.NewIntVar(0, horizon, "makespan")
            for j in p.jobs:
                for m in p.eligible(j):
                    if (j, m) in assigned:
                        model.Add(makespan_var >= job_end_vars[j, m]).OnlyEnforceIf(assigned[j, m])
            model.Minimize(makespan_var)
        else:
            tardiness_terms = []
            zero_const = model.NewConstant(0)
            for j in p.jobs:
                j_end = model.NewIntVar(0, horizon, f"completion_{j}")
                for m in p.eligible(j):
                    if (j, m) in assigned:
                        model.Add(j_end == job_end_vars[j, m]).OnlyEnforceIf(assigned[j, m])
                d_j = int(p.due_dates[j])
                diff_var = model.NewIntVar(-horizon, horizon, f"diff_{j}")
                model.Add(diff_var == j_end - d_j)
                t_var = model.NewIntVar(0, horizon, f"tardiness_{j}")
                model.AddMaxEquality(t_var, [diff_var, zero_const])
                tardiness_terms.append(scaled_weights[j] * t_var)
            model.Minimize(sum(tardiness_terms))

    else:
        all_times = [p.release(j) for j in p.jobs]
        for j in p.jobs:
            for m in p.eligible(j):
                all_times.append(p.processing_times[j][m])
        if p.due_dates is not None:
            for j in p.jobs:
                if j in p.due_dates:
                    all_times.append(p.due_dates[j])
        time_scale, scaled_times = compute_exact_integer_scaling(all_times)
        scaled_release = {j: scaled_times[p.release(j)] for j in p.jobs}
        scaled_durations = {j: {m: scaled_times[p.processing_times[j][m]] for m in p.eligible(j)} for j in p.jobs}
        max_rel = max(scaled_release.values(), default=0)
        sum_dur = sum(max(scaled_durations[j][m] for m in p.eligible(j)) for j in p.jobs)
        max_due = max([scaled_times[p.due_dates[j]] for j in p.jobs if j in p.due_dates], default=0) if p.due_dates else 0
        upper_bound = max_rel + sum_dur + max_due
        if upper_bound <= 0:
            upper_bound = 1

        if eff_obj == "min_weighted_tardiness":
            weights_list = [p.priority_weight(j) for j in p.jobs]
            weight_scale, scaled_weights_map = compute_exact_integer_scaling(weights_list)
            scaled_weights = {j: scaled_weights_map[p.priority_weight(j)] for j in p.jobs}
        else:
            weight_scale = 1
            scaled_weights = {j: 1 for j in p.jobs}

        assigned = {}
        job_start_vars = {}
        job_end_vars = {}
        machine_intervals = {m: [] for m in p.machines}

        for j in p.jobs:
            rel = scaled_release[j]
            for m in p.eligible(j):
                dur = scaled_durations[j][m]
                asgn = model.NewBoolVar(f"assigned_{j}_{m}")
                assigned[j, m] = asgn
                start_var = model.NewIntVar(rel, upper_bound - dur, f"start_{j}_{m}")
                end_var = model.NewIntVar(rel + dur, upper_bound, f"end_{j}_{m}")
                interval_var = model.NewOptionalIntervalVar(
                    start_var, dur, end_var, asgn, f"interval_{j}_{m}"
                )
                machine_intervals[m].append(interval_var)
                job_start_vars[j, m] = start_var
                job_end_vars[j, m] = end_var
            model.Add(sum(assigned[j, m] for m in p.eligible(j)) == 1)

        for m in p.machines:
            if machine_intervals[m]:
                model.AddNoOverlap(machine_intervals[m])

        if eff_obj == "makespan":
            makespan_var = model.NewIntVar(0, upper_bound, "makespan")
            for j in p.jobs:
                for m in p.eligible(j):
                    model.Add(makespan_var >= job_end_vars[j, m]).OnlyEnforceIf(assigned[j, m])
            model.Minimize(makespan_var)
        else:
            tardiness_terms = []
            zero_const = model.NewConstant(0)
            for j in p.jobs:
                j_end = model.NewIntVar(0, upper_bound, f"completion_{j}")
                for m in p.eligible(j):
                    model.Add(j_end == job_end_vars[j, m]).OnlyEnforceIf(assigned[j, m])
                d_j = scaled_times[p.due_dates[j]]
                diff_var = model.NewIntVar(-upper_bound, upper_bound, f"diff_{j}")
                model.Add(diff_var == j_end - d_j)
                t_var = model.NewIntVar(0, upper_bound, f"tardiness_{j}")
                model.AddMaxEquality(t_var, [diff_var, zero_const])
                tardiness_terms.append(scaled_weights[j] * t_var)
            model.Minimize(sum(tardiness_terms))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.random_seed = seed
    solver.parameters.num_workers = num_workers

    t0 = time.perf_counter()
    status = solver.Solve(model)
    wall_clock = time.perf_counter() - t0

    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        scheduled_jobs: List[ScheduledJob] = []
        for j in p.jobs:
            chosen_m = None
            for m in p.eligible(j):
                if (j, m) in assigned and solver.Value(assigned[j, m]) == 1:
                    chosen_m = m
                    break
            if chosen_m is None:
                raise SolverExecutionError(f"Internal solver error: job {j!r} was not assigned to any machine")
            raw_start = solver.Value(job_start_vars[j, chosen_m])
            raw_end = solver.Value(job_end_vars[j, chosen_m])
            if p.machine_calendars is not None:
                start_val = int(raw_start)
                end_val = int(raw_end)
            else:
                start_val = float(raw_start) / time_scale
                end_val = float(raw_end) / time_scale
            scheduled_jobs.append(ScheduledJob(j, chosen_m, start_val, end_val))

        scheduled_jobs.sort(key=lambda x: (x.start_time, x.completion_time, x.machine_id, x.job_id))
        makespan_val = max((x.completion_time for x in scheduled_jobs), default=0.0)
        raw_obj = solver.ObjectiveValue()
        total_divisor = time_scale * weight_scale

        if eff_obj == "makespan":
            reported_makespan = int(raw_obj) if p.machine_calendars is not None else (float(raw_obj) / time_scale)
            reported_objective = reported_makespan
        elif eff_obj == "min_total_tardiness":
            calc_tard = sum(max(0 if p.machine_calendars is not None else 0.0, x.completion_time - p.due_dates[x.job_id]) for x in scheduled_jobs)
            reported_makespan = makespan_val
            reported_objective = int(calc_tard) if p.machine_calendars is not None else float(calc_tard)
        else:
            calc_wt = sum(p.priority_weight(x.job_id) * max(0 if p.machine_calendars is not None else 0.0, x.completion_time - p.due_dates[x.job_id]) for x in scheduled_jobs)
            reported_makespan = makespan_val
            reported_objective = int(calc_wt) if p.machine_calendars is not None else float(calc_wt)

        raw_bound = solver.BestObjectiveBound()
        best_bound = float(raw_bound) / total_divisor

        is_optimal = (status == cp_model.OPTIMAL)
        solver_status = "OPTIMAL" if is_optimal else "FEASIBLE"
        gap = 0.0 if is_optimal else (abs(reported_objective - best_bound) if (reported_objective is not None and best_bound is not None) else None)
        gap_pct = 0.0 if is_optimal else ((gap / reported_objective * 100.0) if (gap is not None and reported_objective and reported_objective > 0) else None)

        metadata = {
            "solver_id": CP_SAT_SOLVER_ID,
            "solver_status": solver_status,
            "is_optimal": is_optimal,
            "best_objective_bound": best_bound,
            "optimality_gap": gap,
            "optimality_gap_percent": gap_pct,
            "wall_clock_runtime": wall_clock,
            "time_limit": time_limit,
            "deterministic_seed": seed,
            "worker_count": num_workers,
            "proven_optimality_status": "PROVEN_OPTIMAL" if is_optimal else "FEASIBLE",
            "integer_scaling_factor": time_scale,
            "integer_time_scaling_factor": time_scale,
            "integer_weight_scaling_factor": weight_scale,
            "objective_name": eff_obj,
            "reported_makespan": makespan_val,
        }
        candidate = SchedulingCandidate(
            scheduled_jobs=scheduled_jobs,
            solver_id=CP_SAT_SOLVER_ID,
            solver_status=solver_status,
            reported_makespan=reported_makespan,
            metadata=metadata,
            objective_name=eff_obj,
            reported_objective=reported_objective,
        )
        report = validate_scheduling_candidate(p, candidate, objective=eff_obj)
        if report.validation_status != "VALID":
            raise SolutionValidationError(
                f"CP-SAT scheduling solution failed independent validation: {report.error_messages}"
            )
        return candidate

    elif status == cp_model.INFEASIBLE:
        raise SolverExecutionError("NO_FEASIBLE_SCHEDULE: CP-SAT proved scheduling problem infeasible")
    elif status == cp_model.UNKNOWN:
        raise SolverExecutionError(
            f"TIMEOUT_UNKNOWN: CP-SAT reached time limit ({time_limit}s) without finding a feasible schedule"
        )
    else:
        raise SolverExecutionError(f"CP-SAT solver failed with status {solver.StatusName(status)}")


SCHEDULING_CSV_HEADERS: Tuple[str, ...] = (
    "machine_id",
    "job_id",
    "start_time",
    "completion_time",
    "duration",
    "time_unit",
    "status",
)
FORMULA_PREFIXES: Tuple[str, ...] = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: Any) -> str:
    """
    RFC 4180 quoting and formula injection defense for spreadsheet cells.

    Reversible escaping contract:
    - If string starts with an apostrophe (') or formula trigger (=, +, -, @, \\t, \\r),
      prepend a leading apostrophe (').
    - Embedded double quotes are escaped as "".
    - All cells are enclosed in double quotes.
    """
    if value is None:
        return '""'
    s = str(value)
    if s and (s[0] == "'" or s[0] in FORMULA_PREFIXES):
        s = "'" + s
    escaped = s.replace('"', '""')
    return f'"{escaped}"'


def desanitize_csv_cell(cell: str) -> str:
    """
    Reversibly restore cell text escaped with sanitize_csv_cell.

    Contract:
    - If cell starts with "'" and len(cell) > 1:
        if cell[1] == "'" or cell[1] in FORMULA_PREFIXES:
            return cell[1:]
    - Otherwise, returns cell as-is without stripping literal leading apostrophes.
    """
    if cell.startswith("'") and len(cell) > 1:
        if cell[1] == "'" or cell[1] in FORMULA_PREFIXES:
            return cell[1:]
    return cell


def sanitize_filename_id(raw_id: Any) -> str:
    """Produce a safe ASCII identifier for exported file names."""
    if not isinstance(raw_id, str) or not raw_id.strip():
        return "solution"
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "_", raw_id).strip("_")
    return clean or "solution"


def _fmt_coord(n: Any) -> str:
    if isinstance(n, (int, float)) and math.isfinite(n):
        return str(int(n)) if float(n).is_integer() else f"{float(n):g}"
    return str(n)


def export_scheduling_csv(
    problem: Any,
    solution: Any,
    *,
    time_unit: Optional[str] = None,
    trusted_verified_result: bool = False,
) -> str:
    """
    Produce a deterministic, secure operational CSV for parallel machine scheduling.

    Normalized Schema:
      machine_id,job_id,start_time,completion_time,duration,time_unit,status

    Security & Encoding:
      - Formula injection prefixes (=, +, -, @, \\t, \\r) and leading apostrophes neutralized
        with a prepended apostrophe for lossless round-trip desanitization.
      - RFC 4180 compliant: all cells quoted, embedded double quotes escaped as "".
      - UTF-8 with BOM (\\ufeff) for seamless Excel / LibreOffice Turkish character support.
      - CRLF (\\r\\n) row terminators.
      - Deterministic sorting: (machine_id ASC, start_time ASC, completion_time ASC, job_id ASC).

    Validation & Fail-Closed:
      - By default, performs canonical independent scheduling validation against the full problem.
      - Verifies: problem.jobs coverage (no missing jobs), job uniqueness (no duplicates),
        known machines/jobs, eligibility constraints, duration match (duration == completion - start),
        and processing time contract.
      - To export pre-verified tabular results without a full SchedulingProblem instance,
        pass trusted_verified_result=True. Internal table integrity (duration match, job uniqueness,
        non-negative finite intervals, no machine overlaps) is still strictly enforced.
      - Raises SolutionValidationError on invalid, inconsistent, or unverified schedules.
    """
    if solution is None:
        raise SolutionValidationError("Cannot export empty or missing scheduling solution")

    if isinstance(solution, dict) and "analysis" in solution and isinstance(solution["analysis"], dict):
        an = solution["analysis"]
        if an.get("validation_status") is not None and an.get("validation_status") != "VALID":
            raise SolutionValidationError(
                f"Cannot export invalid scheduling solution: validation_status={an.get('validation_status')}"
            )
        if an.get("is_feasible") is False:
            raise SolutionValidationError("Cannot export infeasible scheduling solution")

    raw_jobs = None
    if hasattr(solution, "scheduled_jobs"):
        raw_jobs = solution.scheduled_jobs
    elif hasattr(solution, "solution"):
        raw_jobs = solution.solution
    elif isinstance(solution, dict):
        if "solution" in solution and isinstance(solution["solution"], list):
            raw_jobs = solution["solution"]
        elif "scheduled_jobs" in solution and isinstance(solution["scheduled_jobs"], list):
            raw_jobs = solution["scheduled_jobs"]
        elif "analysis" in solution and isinstance(solution["analysis"], dict):
            raw_jobs = solution["analysis"].get("metrics", {}).get("jobs")
    elif isinstance(solution, list):
        raw_jobs = solution

    if not isinstance(raw_jobs, list) or not raw_jobs:
        raise SolutionValidationError("Scheduling solution must contain a non-empty list of jobs")

    # Determine time unit
    resolved_unit = ""
    if time_unit is not None:
        resolved_unit = str(time_unit)
    elif hasattr(problem, "time_unit") and problem.time_unit:
        resolved_unit = str(problem.time_unit)
    elif isinstance(problem, dict) and problem.get("time_unit"):
        resolved_unit = str(problem["time_unit"])

    normalized_rows = []
    seen_jobs = set()
    machine_intervals: Dict[str, List[Tuple[float, float, str]]] = {}

    for idx, item in enumerate(raw_jobs):
        if hasattr(item, "to_dict"):
            data = item.to_dict()
        elif isinstance(item, dict):
            data = item
        elif hasattr(item, "__dict__"):
            data = vars(item)
        else:
            raise SolutionValidationError(f"Invalid scheduled job item at index {idx}: {item!r}")

        m = data.get("machine_id") or data.get("machine")
        j = data.get("job_id") or data.get("job")

        if not isinstance(m, str) or not m.strip():
            raise SolutionValidationError(f"Invalid machine_id at index {idx}: {m!r}")
        if not isinstance(j, str) or not j.strip():
            raise SolutionValidationError(f"Invalid job_id at index {idx}: {j!r}")

        if j in seen_jobs:
            raise SolutionValidationError(f"Duplicate job {j!r} in scheduling solution")
        seen_jobs.add(j)

        start = data.get("start_time") if "start_time" in data else data.get("start")
        finish = data.get("completion_time") if "completion_time" in data else data.get("finish")

        if start is None or finish is None:
            raise SolutionValidationError(f"Missing time values for job {j!r} on machine {m!r}")

        try:
            start_f = float(start)
            finish_f = float(finish)
        except (ValueError, TypeError) as exc:
            raise SolutionValidationError(f"Non-numeric time values for job {j!r}: start={start!r}, finish={finish!r}") from exc

        if not math.isfinite(start_f) or not math.isfinite(finish_f) or start_f < 0 or finish_f < start_f:
            raise SolutionValidationError(
                f"Invalid scheduling interval for job {j!r} on {m!r}: start={start_f}, finish={finish_f}"
            )

        duration = data.get("duration")
        if duration is not None:
            try:
                duration_f = float(duration)
            except (ValueError, TypeError) as exc:
                raise SolutionValidationError(f"Non-numeric duration for job {j!r}: {duration!r}") from exc
            if not math.isfinite(duration_f) or duration_f < 0:
                raise SolutionValidationError(f"Invalid duration for job {j!r}: {duration_f}")
            if not math.isclose(finish_f - start_f, duration_f, rel_tol=1e-9, abs_tol=1e-12):
                raise SolutionValidationError(
                    f"Duration mismatch for job {j!r}: duration {duration_f} != completion {finish_f} - start {start_f}"
                )
        else:
            duration_f = finish_f - start_f

        row_unit = data.get("time_unit") or resolved_unit
        status = data.get("status") or "SCHEDULED"

        if m not in machine_intervals:
            machine_intervals[m] = []
        machine_intervals[m].append((start_f, finish_f, j))

        normalized_rows.append({
            "machine_id": m,
            "job_id": j,
            "start_time": start_f,
            "completion_time": finish_f,
            "duration": duration_f,
            "time_unit": row_unit,
            "status": status,
        })

    # Fail-closed check: detect overlaps on each machine
    for m, intervals in machine_intervals.items():
        sorted_intervals = sorted(intervals, key=lambda x: (x[0], x[1], x[2]))
        for i in range(len(sorted_intervals) - 1):
            cur_start, cur_end, cur_j = sorted_intervals[i]
            next_start, next_end, next_j = sorted_intervals[i + 1]
            if cur_end > next_start and not math.isclose(cur_end, next_start, rel_tol=1e-9, abs_tol=1e-12):
                raise SolutionValidationError(
                    f"Machine overlap detected on machine {m!r}: job {cur_j!r} finishes at {cur_end} "
                    f"but next job {next_j!r} starts at {next_start}"
                )

    # Problem validation boundary
    sched_problem: Optional[SchedulingProblem] = None
    if isinstance(problem, SchedulingProblem):
        sched_problem = problem
    elif isinstance(problem, dict) and "jobs" in problem and "machines" in problem and "processing_times" in problem:
        prob_dict = dict(problem)
        if "problem_id" not in prob_dict or not prob_dict["problem_id"]:
            prob_dict["problem_id"] = "scheduling_problem"
        if "problem_type" not in prob_dict or not prob_dict["problem_type"]:
            prob_dict["problem_type"] = FAMILY
        try:
            sched_problem = parse_scheduling_dict(prob_dict)
        except ProblemValidationError as err:
            raise SolutionValidationError(f"Invalid scheduling problem for export: {err}") from err

    if sched_problem is not None:
        candidate_obj: SchedulingCandidate
        if isinstance(solution, SchedulingCandidate):
            candidate_obj = solution
        else:
            scheduled_jobs_list = [
                ScheduledJob(
                    job_id=r["job_id"],
                    machine_id=r["machine_id"],
                    start_time=r["start_time"],
                    completion_time=r["completion_time"],
                )
                for r in normalized_rows
            ]
            candidate_obj = SchedulingCandidate(
                scheduled_jobs=scheduled_jobs_list,
                solver_id="exported_solution",
            )

        val_report = validate_scheduling_candidate(sched_problem, candidate_obj)
        if not val_report.is_feasible or val_report.validation_status != "VALID":
            raise SolutionValidationError(
                f"Scheduling validation failed: {'; '.join(val_report.error_messages)}"
            )
    elif not trusted_verified_result:
        raise SolutionValidationError(
            "Cannot export scheduling CSV: full SchedulingProblem is required for canonical validation, "
            "or specify trusted_verified_result=True for verified tabular data."
        )

    # Sort rows deterministically: machine_id, start_time, completion_time, job_id
    sorted_rows = sorted(
        normalized_rows,
        key=lambda r: (r["machine_id"], r["start_time"], r["completion_time"], r["job_id"]),
    )

    lines = [
        ",".join(sanitize_csv_cell(h) for h in SCHEDULING_CSV_HEADERS)
    ]
    for r in sorted_rows:
        row_cells = [
            sanitize_csv_cell(r["machine_id"]),
            sanitize_csv_cell(r["job_id"]),
            sanitize_csv_cell(_fmt_coord(r["start_time"])),
            sanitize_csv_cell(_fmt_coord(r["completion_time"])),
            sanitize_csv_cell(_fmt_coord(r["duration"])),
            sanitize_csv_cell(r["time_unit"]),
            sanitize_csv_cell(r["status"]),
        ]
        lines.append(",".join(row_cells))

    return "\ufeff" + "\r\n".join(lines) + "\r\n"


def parse_scheduling_csv(csv_text: str) -> List[Dict[str, Any]]:
    """Parse and validate an exported operational scheduling CSV string."""
    if not isinstance(csv_text, str) or not csv_text.strip():
        raise ProblemValidationError("CSV content must be a non-empty string")

    clean_text = csv_text.lstrip("\ufeff")
    reader = csv.reader(io.StringIO(clean_text), lineterminator="\r\n")
    rows = list(reader)
    if not rows:
        raise ProblemValidationError("CSV contains no rows")

    headers = [h.strip() for h in rows[0]]
    if tuple(headers) != SCHEDULING_CSV_HEADERS:
        raise ProblemValidationError(
            f"Invalid scheduling CSV headers: expected {list(SCHEDULING_CSV_HEADERS)}, got {headers}"
        )

    parsed_rows: List[Dict[str, Any]] = []
    seen_jobs: set[str] = set()
    machine_intervals: Dict[str, List[Tuple[float, float, str]]] = {}

    for line_num, cells in enumerate(rows[1:], start=2):
        if not cells or all(c.strip() == "" for c in cells):
            continue
        if len(cells) != len(SCHEDULING_CSV_HEADERS):
            raise ProblemValidationError(f"Row {line_num} has {len(cells)} cells, expected {len(SCHEDULING_CSV_HEADERS)}")

        m_raw, j_raw, s_raw, c_raw, d_raw, u_raw, stat_raw = cells

        m = desanitize_csv_cell(m_raw)
        j = desanitize_csv_cell(j_raw)
        u = desanitize_csv_cell(u_raw)
        stat = desanitize_csv_cell(stat_raw)

        s_clean = desanitize_csv_cell(s_raw)
        c_clean = desanitize_csv_cell(c_raw)
        d_clean = desanitize_csv_cell(d_raw)

        if not m.strip():
            raise ProblemValidationError(f"Row {line_num} has empty machine_id")
        if not j.strip():
            raise ProblemValidationError(f"Row {line_num} has empty job_id")

        if j in seen_jobs:
            raise ProblemValidationError(f"Row {line_num} contains duplicate job_id {j!r}")
        seen_jobs.add(j)

        try:
            start_val = float(s_clean)
            finish_val = float(c_clean)
            duration_val = float(d_clean)
        except ValueError as exc:
            raise ProblemValidationError(f"Row {line_num} contains invalid numeric value: {exc}") from exc

        if not math.isfinite(start_val) or not math.isfinite(finish_val) or not math.isfinite(duration_val):
            raise ProblemValidationError(f"Row {line_num} contains non-finite time values")
        if start_val < 0 or finish_val < start_val or duration_val < 0:
            raise ProblemValidationError(f"Row {line_num} contains invalid intervals: start={start_val}, finish={finish_val}, duration={duration_val}")

        if not math.isclose(start_val + duration_val, finish_val, rel_tol=1e-9, abs_tol=1e-12):
            raise ProblemValidationError(f"Row {line_num} duration mismatch: {duration_val} != finish {finish_val} - start {start_val}")

        if m not in machine_intervals:
            machine_intervals[m] = []
        machine_intervals[m].append((start_val, finish_val, j))

        parsed_rows.append({
            "machine_id": m,
            "job_id": j,
            "start_time": int(start_val) if start_val.is_integer() else start_val,
            "completion_time": int(finish_val) if finish_val.is_integer() else finish_val,
            "duration": int(duration_val) if duration_val.is_integer() else duration_val,
            "time_unit": u,
            "status": stat,
        })

    # Validate no overlaps on machines in parsed CSV
    for m, intervals in machine_intervals.items():
        sorted_intervals = sorted(intervals, key=lambda x: (x[0], x[1], x[2]))
        for i in range(len(sorted_intervals) - 1):
            cur_start, cur_end, cur_j = sorted_intervals[i]
            next_start, next_end, next_j = sorted_intervals[i + 1]
            if cur_end > next_start and not math.isclose(cur_end, next_start, rel_tol=1e-9, abs_tol=1e-12):
                raise ProblemValidationError(
                    f"Machine overlap detected in CSV for machine {m!r}: job {cur_j!r} finishes at {cur_end} "
                    f"but next job {next_j!r} starts at {next_start}"
                )

    return parsed_rows
