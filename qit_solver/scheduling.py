"""Canonical parallel-machine scheduling contract, solvers, and independent validation."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Tuple

from qit_solver.exceptions import ProblemValidationError, SolverExecutionError
from qit_solver.model import is_finite_number
from qit_solver.validator import check_objective_integrity

FAMILY = "parallel_machine_scheduling"
EXACT_SAFETY_BOUND = 50_000
EXACT_AUTO_THRESHOLD = 10_000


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

    def __post_init__(self):
        validate_scheduling_problem(self)

    def eligible(self, job: str) -> List[str]:
        return self.job_eligibility[job] if self.job_eligibility and job in self.job_eligibility else self.machines

    def release(self, job: str) -> float:
        return self.release_times.get(job, 0.0) if self.release_times else 0.0

    def to_dict(self) -> Dict[str, Any]:
        d = {"problem_id": self.problem_id, "problem_type": self.problem_type,
             "jobs": list(self.jobs), "machines": list(self.machines),
             "processing_times": {j: dict(row) for j, row in self.processing_times.items()}}
        for name in ("job_eligibility", "release_times", "due_dates"):
            value = getattr(self, name)
            if value is not None:
                d[name] = value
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
            if not is_finite_number(duration) or duration <= 0:
                raise ProblemValidationError(f"Processing time for {j!r}, {m!r} must be finite and positive")
    for name in ("release_times", "due_dates"):
        values = getattr(p, name)
        if values is not None:
            if not isinstance(values, dict) or set(values) - set(p.jobs):
                raise ProblemValidationError(f"Malformed {name}")
            for j, value in values.items():
                if not is_finite_number(value) or value < 0:
                    raise ProblemValidationError(f"{name}[{j!r}] must be finite and non-negative")


def parse_scheduling_dict(data: Mapping[str, Any]) -> SchedulingProblem:
    if data.get("problem_type") != FAMILY:
        raise ProblemValidationError("Unsupported scheduling problem_type")
    for optional in ("job_eligibility", "release_times", "due_dates"):
        if optional in data and data[optional] is None:
            raise ProblemValidationError(f"Malformed {optional}: use omission for an absent optional field")
    return SchedulingProblem(
        problem_id=data.get("problem_id"), problem_type=FAMILY,
        jobs=data.get("jobs"), machines=data.get("machines"),
        processing_times=data.get("processing_times"),
        job_eligibility=data.get("job_eligibility"),
        release_times=data.get("release_times"), due_dates=data.get("due_dates"),
    )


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


@dataclass(frozen=True)
class SchedulingValidationReport:
    validation_status: str
    is_structurally_valid: bool
    is_feasible: bool
    recalculated_objective: Optional[float]
    objective_integrity_status: str
    is_objective_consistent: Optional[bool]
    error_messages: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return vars(self).copy()


def validate_scheduling_candidate(p: SchedulingProblem, candidate: Any) -> SchedulingValidationReport:
    errors: List[str] = []
    if not isinstance(candidate, SchedulingCandidate) or not isinstance(candidate.scheduled_jobs, list):
        errors.append("Candidate must be a SchedulingCandidate with scheduled_jobs list")
        return SchedulingValidationReport("INVALID", False, False, None, "UNCHECKED", None, errors)
    seen: set[str] = set()
    intervals: Dict[str, List[Tuple[float, float, str]]] = {m: [] for m in p.machines}
    completions: List[float] = []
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
        if not is_finite_number(start) or not is_finite_number(end):
            errors.append(f"Non-finite or non-numeric time for job {j!r}")
            continue
        if start < 0:
            errors.append(f"Negative start time for job {j!r}")
        if start < p.release(j) and not math.isclose(start, p.release(j), rel_tol=1e-9, abs_tol=1e-12):
            errors.append(f"Release time violation for job {j!r}")
        duration = p.processing_times[j][m]
        expected_end = start + duration
        if not math.isfinite(expected_end) or not math.isclose(end, expected_end, rel_tol=1e-9, abs_tol=1e-12):
            errors.append(f"Completion time inconsistency for job {j!r}")
        intervals[m].append((start, end, j))
        completions.append(end)
    missing = set(p.jobs) - seen
    if missing:
        errors.append(f"Missing jobs: {sorted(missing)}")
    for m, jobs in intervals.items():
        jobs.sort()
        for previous, following in zip(jobs, jobs[1:]):
            if following[0] < previous[1] and not math.isclose(following[0], previous[1], rel_tol=1e-9, abs_tol=1e-12):
                errors.append(f"Overlap on machine {m!r}: {previous[2]!r}, {following[2]!r}")
    makespan = max(completions) if completions else None
    integrity, consistent = check_objective_integrity(makespan, candidate.reported_makespan)
    if integrity == "MISMATCH":
        errors.append(f"Reported makespan {candidate.reported_makespan!r} differs from recalculated {makespan!r}")
    valid = not errors
    return SchedulingValidationReport("VALID" if valid else "INVALID", valid, valid,
                                      makespan, integrity, consistent, errors)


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


def solve_scheduling_exact(p: SchedulingProblem, safety_bound: int = EXACT_SAFETY_BOUND) -> SchedulingCandidate:
    estimate = estimate_exact_complexity(p)
    if estimate > min(safety_bound, EXACT_SAFETY_BOUND):
        raise SolverExecutionError(f"Scheduling exact safety bound exceeded: {estimate} > {min(safety_bound, EXACT_SAFETY_BOUND)}")
    best: Optional[List[ScheduledJob]] = None
    best_key = None
    leaves = 0

    def visit(remaining: frozenset[str], order: List[Tuple[str, str]]) -> None:
        nonlocal best, best_key, leaves
        if not remaining:
            leaves += 1
            schedule = _schedule(p, order)
            value = max(x.completion_time for x in schedule)
            key = (value, tuple((x.job_id, x.machine_id, x.start_time) for x in schedule))
            if best_key is None or key < best_key:
                best, best_key = schedule, key
            return
        for j in sorted(remaining):
            for m in sorted(p.eligible(j)):
                visit(remaining - {j}, order + [(j, m)])

    visit(frozenset(p.jobs), [])
    return SchedulingCandidate(best or [], "exact_reference", "OPTIMAL", best_key[0],
                               {"method": "exhaustive_order_and_machine_enumeration", "estimated_complexity": estimate,
                                "schedules_evaluated": leaves, "safety_bound": EXACT_SAFETY_BOUND})


def solve_scheduling_heuristic(p: SchedulingProblem) -> SchedulingCandidate:
    """Bounded deterministic list scheduling; no exact solver or optimum information."""
    available = {m: 0.0 for m in p.machines}
    schedule: List[ScheduledJob] = []
    order = sorted(p.jobs, key=lambda j: (p.release(j), len(p.eligible(j)), -min(p.processing_times[j][m] for m in p.eligible(j)), j))
    evaluations = 0
    for j in order:
        choices = []
        for m in sorted(p.eligible(j)):
            start = max(available[m], p.release(j))
            end = start + p.processing_times[j][m]
            choices.append((end, start, m))
            evaluations += 1
        end, start, m = min(choices)
        schedule.append(ScheduledJob(j, m, start, end))
        available[m] = end
    return SchedulingCandidate(schedule, "classical_heuristic", "SUCCESS", max(x.completion_time for x in schedule),
                               {"method": "deterministic_eligibility_aware_list_scheduling",
                                "machine_evaluations": evaluations, "budget": sum(len(p.eligible(j)) for j in p.jobs)})
