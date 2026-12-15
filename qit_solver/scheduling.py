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
    DEFAULT_SCHEDULING_CP_SAT_WORKERS,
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
class Operation:
    operation_id: str
    job_id: str
    processing_times: Dict[str, float]
    eligible_machines: Optional[List[str]] = None
    predecessors: Tuple[str, ...] = ()
    release_time: Optional[float] = None
    setup_family: Optional[str] = None

    def eligible(self, all_machines: List[str]) -> List[str]:
        if self.eligible_machines is not None:
            return self.eligible_machines
        return [m for m in all_machines if m in self.processing_times]

    def to_dict(self) -> Dict[str, Any]:
        d: Dict[str, Any] = {
            "operation_id": self.operation_id,
            "job_id": self.job_id,
            "processing_times": {m: v for m, v in self.processing_times.items()},
        }
        if self.eligible_machines is not None:
            d["eligible_machines"] = list(self.eligible_machines)
        if self.predecessors:
            d["predecessors"] = list(self.predecessors)
        if self.release_time is not None:
            d["release_time"] = self.release_time
        if self.setup_family is not None:
            d["setup_family"] = self.setup_family
        return d


@dataclass(frozen=True)
class SchedulingProblem:
    problem_id: str
    problem_type: str
    jobs: List[str]
    machines: List[str]
    processing_times: Optional[Dict[str, Dict[str, float]]] = None
    job_eligibility: Optional[Dict[str, List[str]]] = None
    release_times: Optional[Dict[str, float]] = None
    due_dates: Optional[Dict[str, float]] = None
    priority_weights: Optional[Dict[str, float]] = None
    machine_calendars: Optional[Dict[str, Dict[str, List[List[int]]]]] = None
    horizon: Optional[int] = None
    time_unit: Optional[str] = None
    operations: Optional[Dict[str, Operation]] = None
    dependencies: Optional[List[Tuple[str, str]]] = None
    setup_times: Optional[Dict[str, Any]] = None
    setup_families: Optional[Dict[str, str]] = None
    initial_setup_times: Optional[Dict[str, Any]] = None

    def __post_init__(self):
        validate_scheduling_problem(self)

    def has_multi_operations(self) -> bool:
        return self.operations is not None

    def has_setup_times(self) -> bool:
        return self.setup_times is not None or self.initial_setup_times is not None

    def is_machine_dependent_setup(self) -> bool:
        if not self.setup_times:
            return False
        if all(k in self.machines for k in self.setup_times.keys()):
            first_val = next(iter(self.setup_times.values()))
            if isinstance(first_val, dict):
                inner_val = next(iter(first_val.values()), None)
                if isinstance(inner_val, dict):
                    return True
        return False

    def is_machine_dependent_initial_setup(self) -> bool:
        if not self.initial_setup_times:
            return False
        if all(k in self.machines for k in self.initial_setup_times.keys()):
            first_val = next(iter(self.initial_setup_times.values()))
            if isinstance(first_val, dict):
                return True
        return False

    def get_family(self, item_id: str) -> str:
        if self.operations is not None and item_id in self.operations:
            op = self.operations[item_id]
            if op.setup_family is not None:
                return op.setup_family
            if self.setup_families and item_id in self.setup_families:
                return self.setup_families[item_id]
            if self.setup_families and op.job_id in self.setup_families:
                return self.setup_families[op.job_id]
            return item_id
        if self.setup_families and item_id in self.setup_families:
            return self.setup_families[item_id]
        return item_id

    def get_initial_setup(self, machine: str, family: str) -> float:
        default_zero = 0 if self.machine_calendars is not None else 0.0
        if not self.initial_setup_times:
            return default_zero
        if self.is_machine_dependent_initial_setup():
            return self.initial_setup_times.get(machine, {}).get(family, default_zero)
        return self.initial_setup_times.get(family, default_zero)

    def get_setup_time(self, machine: str, from_family: str, to_family: str) -> float:
        default_zero = 0 if self.machine_calendars is not None else 0.0
        if not self.setup_times:
            return default_zero
        if from_family == to_family:
            if self.is_machine_dependent_setup():
                val = self.setup_times.get(machine, {}).get(from_family, {}).get(to_family)
            else:
                val = self.setup_times.get(from_family, {}).get(to_family)
            return val if val is not None else default_zero
        if self.is_machine_dependent_setup():
            m_matrix = self.setup_times.get(machine, {})
            row = m_matrix.get(from_family, {})
            if to_family not in row:
                raise ProblemValidationError(
                    f"Missing setup time transition on machine {machine!r} from {from_family!r} to {to_family!r}"
                )
            return row[to_family]
        else:
            row = self.setup_times.get(from_family, {})
            if to_family not in row:
                raise ProblemValidationError(
                    f"Missing setup time transition from {from_family!r} to {to_family!r}"
                )
            return row[to_family]

    def get_operations(self) -> List[Operation]:
        if self.operations is not None:
            return list(self.operations.values())
        ops = []
        for j in self.jobs:
            ops.append(Operation(
                operation_id=j,
                job_id=j,
                processing_times=self.processing_times[j] if self.processing_times and j in self.processing_times else {},
                eligible_machines=self.job_eligibility[j] if self.job_eligibility and j in self.job_eligibility else None,
                predecessors=(),
                release_time=self.release(j),
                setup_family=self.setup_families.get(j) if self.setup_families and j in self.setup_families else None,
            ))
        return ops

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
             "jobs": list(self.jobs), "machines": list(self.machines)}
        if self.processing_times is not None:
            d["processing_times"] = {j: dict(row) for j, row in self.processing_times.items()}
        for name in ("job_eligibility", "release_times", "due_dates", "priority_weights"):
            value = getattr(self, name)
            if value is not None:
                d[name] = value
        if self.machine_calendars is not None:
            d["machine_calendars"] = {m: {k: [list(interval) for interval in v] for k, v in calendar.items()}
                                      for m, calendar in self.machine_calendars.items()}
            d["horizon"] = self.horizon
            d["time_unit"] = self.time_unit
        if self.operations is not None:
            d["operations"] = [op.to_dict() for op in self.operations.values()]
        if self.dependencies is not None:
            d["dependencies"] = [list(edge) for edge in self.dependencies]
        if self.setup_times is not None:
            d["setup_times"] = self.setup_times
        if self.setup_families is not None:
            d["setup_families"] = self.setup_families
        if self.initial_setup_times is not None:
            d["initial_setup_times"] = self.initial_setup_times
        return d


def _ids(value: Any, name: str) -> List[str]:
    if not isinstance(value, list) or not value:
        raise ProblemValidationError(f"{name} must be a non-empty list")
    if any(not isinstance(v, str) or not v.strip() for v in value):
        raise ProblemValidationError(f"{name} IDs must be non-empty strings")
    if len(set(value)) != len(value):
        raise ProblemValidationError(f"Duplicate {name} ID")
    return list(value)


def _detect_precedence_cycle(nodes: List[str], edges: List[Tuple[str, str]]) -> Optional[List[str]]:
    adj: Dict[str, List[str]] = {n: [] for n in nodes}
    for u, v in edges:
        if u in adj:
            adj[u].append(v)
    state: Dict[str, int] = {n: 0 for n in nodes}  # 0: unvisited, 1: visiting, 2: visited
    parent: Dict[str, Optional[str]] = {n: None for n in nodes}

    for start_node in sorted(nodes):
        if state[start_node] == 0:
            stack = [(start_node, 0)]
            state[start_node] = 1
            while stack:
                curr, idx = stack[-1]
                neighbors = adj.get(curr, [])
                if idx < len(neighbors):
                    nxt = neighbors[idx]
                    stack[-1] = (curr, idx + 1)
                    if state.get(nxt, 0) == 1:
                        cycle = [nxt, curr]
                        p = parent.get(curr)
                        while p is not None and p != nxt:
                            cycle.append(p)
                            p = parent.get(p)
                        cycle.append(nxt)
                        cycle.reverse()
                        return cycle
                    elif state.get(nxt, 0) == 0:
                        state[nxt] = 1
                        parent[nxt] = curr
                        stack.append((nxt, 0))
                else:
                    state[curr] = 2
                    stack.pop()
    return None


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

    if p.has_multi_operations():
        if p.processing_times is not None and any(bool(t) for t in p.processing_times.values()):
            raise ProblemValidationError("Cannot specify both job-level processing_times and operations")
        if p.job_eligibility is not None:
            raise ProblemValidationError("Cannot specify both job_eligibility and operations")
        if not isinstance(p.operations, dict) or not p.operations:
            raise ProblemValidationError("operations must be a non-empty dictionary")
        edges: List[Tuple[str, str]] = []
        jobs_with_ops: set[str] = set()

        for op_id, op in p.operations.items():
            if not isinstance(op_id, str) or not op_id.strip():
                raise ProblemValidationError("operation_id must be a non-empty string")
            if not isinstance(op, Operation) or op.operation_id != op_id:
                raise ProblemValidationError(f"Malformed operation {op_id!r}")
            if op.job_id not in p.jobs:
                raise ProblemValidationError(f"Operation {op_id!r} references unknown job {op.job_id!r}")
            jobs_with_ops.add(op.job_id)

            if not isinstance(op.processing_times, dict) or not op.processing_times:
                raise ProblemValidationError(f"Operation {op_id!r} processing_times must be a non-empty dict")
            if set(op.processing_times) - set(p.machines):
                raise ProblemValidationError(f"Operation {op_id!r} processing_times contains unknown machine")

            eligible_m = op.eligible(p.machines)
            if not eligible_m:
                raise ProblemValidationError(f"Operation {op_id!r} has no eligible machines")
            for m in eligible_m:
                if m not in op.processing_times:
                    raise ProblemValidationError(f"Missing processing time for operation {op_id!r} on machine {m!r}")
                dur = op.processing_times[m]
                if (not _safe_time(dur) if p.machine_calendars is not None else not is_finite_number(dur)) or dur <= 0:
                    raise ProblemValidationError(f"Processing time for {op_id!r}, {m!r} must be finite and positive")

            if op.eligible_machines is not None:
                if not isinstance(op.eligible_machines, list) or not op.eligible_machines:
                    raise ProblemValidationError(f"eligible_machines for {op_id!r} must be a non-empty list")
                if any(not isinstance(m, str) or m not in p.machines for m in op.eligible_machines):
                    raise ProblemValidationError(f"eligible_machines for {op_id!r} contains unknown machine")
                if len(set(op.eligible_machines)) != len(op.eligible_machines):
                    raise ProblemValidationError(f"Duplicate eligible_machines for {op_id!r}")

            if op.release_time is not None:
                if (not _safe_time(op.release_time) if p.machine_calendars is not None else not is_finite_number(op.release_time)) or op.release_time < 0:
                    raise ProblemValidationError(f"release_time for {op_id!r} must be finite and non-negative")

            for pred in op.predecessors:
                if not isinstance(pred, str) or pred not in p.operations:
                    raise ProblemValidationError(f"Unknown predecessor {pred!r} for operation {op_id!r}")
                if pred == op_id:
                    raise ProblemValidationError(f"Precedence cycle detected: {op_id} -> {op_id}")
                edges.append((pred, op_id))

        missing_jobs = set(p.jobs) - jobs_with_ops
        if missing_jobs:
            raise ProblemValidationError(f"Jobs without operations: {sorted(missing_jobs)}")

        if p.dependencies is not None:
            if not isinstance(p.dependencies, list):
                raise ProblemValidationError("dependencies must be a list of pairs")
            for edge in p.dependencies:
                if not isinstance(edge, (list, tuple)) or len(edge) != 2:
                    raise ProblemValidationError(f"Dependency edge must be a pair (pred, succ), got {edge!r}")
                u, v = str(edge[0]), str(edge[1])
                if u not in p.operations:
                    raise ProblemValidationError(f"Unknown operation {u!r} in dependency {edge!r}")
                if v not in p.operations:
                    raise ProblemValidationError(f"Unknown operation {v!r} in dependency {edge!r}")
                if u == v:
                    raise ProblemValidationError(f"Precedence cycle detected: {u} -> {v}")
                edges.append((u, v))

        cycle = _detect_precedence_cycle(list(p.operations.keys()), edges)
        if cycle:
            raise ProblemValidationError(f"Precedence cycle detected: {' -> '.join(cycle)}")

    else:
        if p.dependencies is not None:
            raise ProblemValidationError("dependencies require multi-operation problem")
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

    if p.setup_families is not None:
        if not isinstance(p.setup_families, dict) or not p.setup_families:
            raise ProblemValidationError("setup_families must be a non-empty dictionary")
        valid_keys = set(p.jobs)
        if p.operations:
            valid_keys = valid_keys | set(p.operations.keys())
        for k, v in p.setup_families.items():
            if not isinstance(k, str) or not k.strip() or k not in valid_keys:
                raise ProblemValidationError(f"setup_families references unknown job or operation {k!r}")
            if not isinstance(v, str) or not v.strip():
                raise ProblemValidationError(f"setup_families[{k!r}] must be a non-empty string")
        if p.operations:
            for op_id, op in p.operations.items():
                if op.setup_family is not None:
                    fam_from_map = p.setup_families.get(op_id) or p.setup_families.get(op.job_id)
                    if fam_from_map is not None and fam_from_map != op.setup_family:
                        raise ProblemValidationError(f"Conflicting setup family for operation {op_id!r}")

    if p.operations:
        for op_id, op in p.operations.items():
            if op.setup_family is not None:
                if not isinstance(op.setup_family, str) or not op.setup_family.strip():
                    raise ProblemValidationError(f"Operation {op_id!r} setup_family must be a non-empty string")

    if p.initial_setup_times is not None:
        if not isinstance(p.initial_setup_times, dict):
            raise ProblemValidationError("initial_setup_times must be a dictionary")
        if p.is_machine_dependent_initial_setup():
            if set(p.initial_setup_times.keys()) - set(p.machines):
                raise ProblemValidationError("initial_setup_times contains unknown machine(s)")
            for m, row in p.initial_setup_times.items():
                if not isinstance(row, dict):
                    raise ProblemValidationError(f"initial_setup_times for machine {m!r} must be a dictionary")
                for f, dur in row.items():
                    if not isinstance(f, str) or not f.strip():
                        raise ProblemValidationError(f"Invalid family key in initial_setup_times[{m!r}]")
                    if (not _safe_time(dur) if p.machine_calendars is not None else not is_finite_number(dur)) or dur < 0:
                        raise ProblemValidationError(f"initial_setup_times[{m!r}][{f!r}] must be finite and non-negative")
        else:
            for f, dur in p.initial_setup_times.items():
                if not isinstance(f, str) or not f.strip():
                    raise ProblemValidationError("Invalid family key in initial_setup_times")
                if (not _safe_time(dur) if p.machine_calendars is not None else not is_finite_number(dur)) or dur < 0:
                    raise ProblemValidationError(f"initial_setup_times[{f!r}] must be finite and non-negative")

    if p.setup_times is not None:
        if not isinstance(p.setup_times, dict) or not p.setup_times:
            raise ProblemValidationError("setup_times must be a non-empty dictionary")
        if p.is_machine_dependent_setup():
            if set(p.setup_times.keys()) - set(p.machines):
                raise ProblemValidationError("setup_times contains unknown machine(s)")
            for m, m_matrix in p.setup_times.items():
                if not isinstance(m_matrix, dict):
                    raise ProblemValidationError(f"setup_times for machine {m!r} must be a dictionary")
                for from_f, row in m_matrix.items():
                    if not isinstance(from_f, str) or not from_f.strip():
                        raise ProblemValidationError(f"Invalid from-family in setup_times[{m!r}]")
                    if not isinstance(row, dict):
                        raise ProblemValidationError(f"setup_times[{m!r}][{from_f!r}] must be a dictionary")
                    for to_f, dur in row.items():
                        if not isinstance(to_f, str) or not to_f.strip():
                            raise ProblemValidationError(f"Invalid to-family in setup_times[{m!r}][{from_f!r}]")
                        if (not _safe_time(dur) if p.machine_calendars is not None else not is_finite_number(dur)) or dur < 0:
                            raise ProblemValidationError(f"setup_times[{m!r}][{from_f!r}][{to_f!r}] must be finite and non-negative")
        else:
            for from_f, row in p.setup_times.items():
                if not isinstance(from_f, str) or not from_f.strip():
                    raise ProblemValidationError("Invalid from-family in setup_times")
                if not isinstance(row, dict):
                    raise ProblemValidationError(f"setup_times[{from_f!r}] must be a dictionary")
                for to_f, dur in row.items():
                    if not isinstance(to_f, str) or not to_f.strip():
                        raise ProblemValidationError(f"Invalid to-family in setup_times[{from_f!r}]")
                    if (not _safe_time(dur) if p.machine_calendars is not None else not is_finite_number(dur)) or dur < 0:
                        raise ProblemValidationError(f"setup_times[{from_f!r}][{to_f!r}] must be finite and non-negative")

    if p.has_setup_times():
        if p.setup_families is None and not any(op.setup_family is not None for op in p.get_operations()):
            raise ProblemValidationError("setup_times requires setup_families or operation setup_family to be defined")
        ops = p.get_operations()
        missing_fams = []
        for op in ops:
            has_explicit = (
                (op.setup_family is not None)
                or (p.setup_families is not None and (op.operation_id in p.setup_families or op.job_id in p.setup_families))
            )
            if not has_explicit:
                missing_fams.append(op.operation_id)
            else:
                fam = p.get_family(op.operation_id)
                if not isinstance(fam, str) or not fam.strip():
                    missing_fams.append(op.operation_id)
        if missing_fams:
            raise ProblemValidationError(f"Missing or invalid setup family for operation(s): {sorted(missing_fams)}")

        if p.setup_times is not None:
            for m in p.machines:
                cand_fams = {p.get_family(op.operation_id) for op in ops if m in op.eligible(p.machines)}
                if len(cand_fams) >= 2:
                    for f1 in cand_fams:
                        for f2 in cand_fams:
                            if f1 != f2:
                                if p.is_machine_dependent_setup():
                                    row = p.setup_times.get(m, {}).get(f1)
                                    if row is None or f2 not in row:
                                        raise ProblemValidationError(
                                            f"Missing setup time transition on machine {m!r} from {f1!r} to {f2!r}"
                                        )
                                else:
                                    row = p.setup_times.get(f1)
                                    if row is None or f2 not in row:
                                        raise ProblemValidationError(
                                            f"Missing setup time transition from {f1!r} to {f2!r}"
                                        )


def _same_value(left: Any, right: Any) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is type(right) and left == right
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(_same_value(left[k], right[k]) for k in left)
    if isinstance(left, (list, tuple)) and isinstance(right, (list, tuple)):
        return len(left) == len(right) and all(_same_value(a, b) for a, b in zip(left, right))
    return left == right


def parse_scheduling_dict(data: Mapping[str, Any]) -> SchedulingProblem:
    if data.get("problem_type") != FAMILY:
        raise ProblemValidationError("Unsupported scheduling problem_type")
    unknown_calendar = [key for key in data if is_calendar_intent_key(key) and key != "machine_calendars"]
    if unknown_calendar:
        raise ProblemValidationError(f"Unknown calendar field(s): {unknown_calendar}")
    for optional in (
        "job_eligibility", "release_times", "due_dates", "priority_weights",
        "operations", "dependencies", "routes", "precedences", "job_routes",
        "setup_times", "changeover_times", "setup_matrix",
        "setup_families", "job_families", "families",
        "initial_setup_times", "initial_setup",
    ):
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

    # Setup times and families aliases
    s_times = data.get("setup_times")
    for alias in ("changeover_times", "setup_matrix"):
        if alias in data:
            if s_times is not None and not _same_value(s_times, data[alias]):
                raise ProblemValidationError(f"Conflicting values for setup_times: {alias} disagrees")
            if s_times is None:
                s_times = data[alias]

    s_fams = data.get("setup_families")
    for alias in ("job_families", "families"):
        if alias in data:
            if s_fams is not None and not _same_value(s_fams, data[alias]):
                raise ProblemValidationError(f"Conflicting values for setup_families: {alias} disagrees")
            if s_fams is None:
                s_fams = data[alias]

    init_s_times = data.get("initial_setup_times")
    if "initial_setup" in data:
        if init_s_times is not None and not _same_value(init_s_times, data["initial_setup"]):
            raise ProblemValidationError("Conflicting values for initial_setup_times: initial_setup disagrees")
        if init_s_times is None:
            init_s_times = data["initial_setup"]

    jobs_val = data.get("jobs")
    raw_ops = data.get("operations")
    raw_deps = data.get("dependencies") or data.get("precedences")
    raw_routes = data.get("routes") or data.get("job_routes")

    if raw_ops is not None and isinstance(raw_ops, list) and all(isinstance(x, str) for x in raw_ops):
        # Historical alias: operations was passed as a list of strings representing jobs
        if jobs_val is not None:
            if jobs_val != raw_ops:
                raise ProblemValidationError("Conflicting values for jobs: operations disagrees")
        else:
            jobs_val = raw_ops
        if raw_deps is not None or raw_routes is not None:
            raise ProblemValidationError("dependencies and routes require multi-operation definitions, cannot be used with string operations alias")
        raw_ops = None

    if raw_ops is None and raw_deps is not None:
        raise ProblemValidationError("dependencies require operations to be defined")
    if raw_ops is None and raw_routes is not None:
        raise ProblemValidationError("routes require operations to be defined")

    all_deps: List[Tuple[str, str]] = []
    if raw_deps is not None:
        if isinstance(raw_deps, dict):
            for succ, preds in raw_deps.items():
                if not isinstance(preds, (list, tuple)):
                    raise ProblemValidationError(f"Dependencies for {succ!r} must be a list")
                for pred in preds:
                    all_deps.append((str(pred), str(succ)))
        elif isinstance(raw_deps, list):
            for edge in raw_deps:
                if not isinstance(edge, (list, tuple)) or len(edge) != 2:
                    raise ProblemValidationError(f"Dependency edge must be a pair (pred, succ), got {edge!r}")
                all_deps.append((str(edge[0]), str(edge[1])))
        else:
            raise ProblemValidationError("dependencies must be a list of pairs or dict")

    if raw_routes is not None:
        if not isinstance(raw_routes, dict):
            raise ProblemValidationError("routes must be a dict mapping job_id to ordered list of operation_ids")
        for j, route in raw_routes.items():
            if not isinstance(route, list) or not route:
                raise ProblemValidationError(f"Route for job {j!r} must be a non-empty list of operation IDs")
            for pred_op, succ_op in zip(route, route[1:]):
                all_deps.append((str(pred_op), str(succ_op)))

    parsed_ops: Optional[Dict[str, Operation]] = None
    if raw_ops is not None:
        parsed_ops = {}
        if isinstance(raw_ops, dict):
            op_list = []
            for k, v in raw_ops.items():
                if isinstance(v, dict) and "operation_id" not in v and "id" not in v:
                    op_list.append(dict(v, operation_id=str(k)))
                else:
                    op_list.append(v)
        else:
            op_list = raw_ops
        if not isinstance(op_list, (list, tuple)) and not isinstance(raw_ops, dict):
            raise ProblemValidationError("operations must be a list of dicts or dict of dicts")
        for item in op_list:
            if isinstance(item, Operation):
                op = item
            elif isinstance(item, dict):
                op_id = item.get("operation_id") or item.get("id")
                j_id = item.get("job_id") or item.get("job")
                durations = item.get("processing_times") or item.get("durations")
                if op_id is None or not isinstance(op_id, str):
                    raise ProblemValidationError(f"Missing or invalid operation_id in {item!r}")
                if j_id is None or not isinstance(j_id, str):
                    raise ProblemValidationError(f"Missing or invalid job_id in {item!r}")
                if durations is None or not isinstance(durations, dict):
                    raise ProblemValidationError(f"Missing or invalid processing_times in {item!r}")
                preds = item.get("predecessors") or item.get("dependencies") or ()
                if isinstance(preds, list):
                    preds = tuple(preds)
                elif not isinstance(preds, tuple):
                    raise ProblemValidationError(f"predecessors for {op_id!r} must be a list or tuple")
                fam = item.get("setup_family")
                if "family" in item:
                    if fam is not None and fam != item["family"]:
                        raise ProblemValidationError(f"Conflicting setup_family for operation {op_id!r}")
                    if fam is None:
                        fam = item["family"]
                op = Operation(
                    operation_id=str(op_id),
                    job_id=str(j_id),
                    processing_times={str(m): v for m, v in durations.items()},
                    eligible_machines=[str(m) for m in item["eligible_machines"]] if "eligible_machines" in item and item["eligible_machines"] is not None else None,
                    predecessors=preds,
                    release_time=item.get("release_time"),
                    setup_family=str(fam) if fam is not None else None,
                )
            else:
                raise ProblemValidationError(f"Invalid operation item {item!r}")
            if op.operation_id in parsed_ops:
                raise ProblemValidationError(f"Duplicate operation ID {op.operation_id!r}")
            parsed_ops[op.operation_id] = op

        raw_pt = data.get("processing_times")
        if raw_pt is not None and any(bool(t) for t in raw_pt.values()):
            raise ProblemValidationError("Cannot specify both job-level processing_times and operations")
        if data.get("job_eligibility") is not None:
            raise ProblemValidationError("Cannot specify both job_eligibility and operations")

    if parsed_ops is not None and all_deps:
        new_ops = {}
        for op_id, op in parsed_ops.items():
            extra_preds = [u for u, v in all_deps if v == op_id]
            merged_preds = tuple(dict.fromkeys(list(op.predecessors) + extra_preds))
            new_ops[op_id] = Operation(
                operation_id=op.operation_id,
                job_id=op.job_id,
                processing_times=op.processing_times,
                eligible_machines=op.eligible_machines,
                predecessors=merged_preds,
                release_time=op.release_time,
                setup_family=op.setup_family,
            )
        parsed_ops = new_ops

    proc_times = data.get("processing_times")
    if proc_times is None and parsed_ops is not None and jobs_val:
        # Auto-synthesize empty processing_times dict if omitted in multi-operation
        proc_times = {j: {} for j in jobs_val}

    return SchedulingProblem(
        problem_id=data.get("problem_id"), problem_type=FAMILY,
        jobs=jobs_val, machines=data.get("machines"),
        processing_times=proc_times,
        job_eligibility=data.get("job_eligibility"),
        release_times=data.get("release_times"), due_dates=data.get("due_dates"),
        priority_weights=p_weights,
        machine_calendars=data.get("machine_calendars") if "machine_calendars" not in data or data["machine_calendars"] is not None else _invalid_calendar(),
        horizon=data.get("horizon"), time_unit=data.get("time_unit"),
        operations=parsed_ops,
        dependencies=all_deps if all_deps else None,
        setup_times=s_times,
        setup_families=s_fams,
        initial_setup_times=init_s_times,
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
    if cleaned in ("min_tardy_jobs", "tardy_jobs", "min_late_jobs", "minimize_tardy_jobs"):
        return "min_tardy_jobs"
    return cleaned


# Objectives that read due dates; every job must have one (fail-closed).
DUE_DATE_OBJECTIVES: Tuple[str, ...] = ("min_total_tardiness", "min_weighted_tardiness", "min_tardy_jobs")
SUPPORTED_SCHEDULING_OBJECTIVES: Tuple[str, ...] = ("makespan",) + DUE_DATE_OBJECTIVES
# min_tardy_jobs is lexicographic: first the number of tardy jobs, then total tardiness as tie-breaker.
TARDY_JOBS_TIE_BREAKER = "total_tardiness"


def tardy_jobs_optimality_scope(primary_proven: bool, tie_breaker_proven: bool) -> Dict[str, str]:
    """What a min_tardy_jobs optimality claim covers, given which lexicographic stages were proven."""
    if primary_proven and tie_breaker_proven:
        return {
            "proven_optimality_scope": "tardy_jobs_count_and_total_tardiness",
            "proven_optimality_scope_tr": (
                "Kanıtlanan optimumluk her iki aşamayı kapsar: geciken iş sayısı en azdır ve bu sayıyı veren "
                "planlar arasında toplam gecikme en azdır."
            ),
        }
    if primary_proven:
        return {
            "proven_optimality_scope": "tardy_jobs_count_only",
            "proven_optimality_scope_tr": (
                "Kanıtlanan optimumluk yalnız geciken iş sayısını kapsar. Eşitlik bozucu (toplam gecikme) "
                "için optimumluk kanıtlanmamıştır."
            ),
        }
    return {
        "proven_optimality_scope": "none",
        "proven_optimality_scope_tr": "Geciken iş sayısı için optimumluk kanıtlanmamıştır.",
    }


@dataclass(frozen=True)
class ScheduledJob:
    job_id: str
    machine_id: str
    start_time: float
    completion_time: float
    operation_id: Optional[str] = None
    setup_time: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "job_id": self.job_id,
            "machine_id": self.machine_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
        }
        if self.operation_id is not None:
            d["operation_id"] = self.operation_id
        if self.setup_time is not None:
            d["setup_time"] = self.setup_time
        return d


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
    if eff_objective not in SUPPORTED_SCHEDULING_OBJECTIVES:
        errors.append(f"Unsupported scheduling objective: {raw_objective!r}")

    # Check objective contract: tardiness objectives require due dates for all jobs
    if eff_objective in DUE_DATE_OBJECTIVES:
        if p.due_dates is None or set(p.jobs) - set(p.due_dates):
            missing_dd = sorted(set(p.jobs) - set(p.due_dates or {}))
            errors.append(f"Tardiness objective ({eff_objective}) requires due dates for all jobs; missing: {missing_dd}")

    is_multi_op = p.has_multi_operations()
    all_ops: Dict[str, Operation] = p.operations if is_multi_op else {
        j: Operation(j, j, p.processing_times[j] if p.processing_times and j in p.processing_times else {},
                     eligible_machines=p.job_eligibility[j] if p.job_eligibility and j in p.job_eligibility else None,
                     predecessors=(), release_time=p.release(j))
        for j in p.jobs
    }

    seen_ops: set[str] = set()
    intervals: Dict[str, List[Tuple[float, float, str]]] = {m: [] for m in p.machines}
    completions: List[float] = []
    op_completions: Dict[str, float] = {}
    op_starts: Dict[str, float] = {}

    for item in candidate.scheduled_jobs:
        if not isinstance(item, ScheduledJob):
            errors.append("Scheduled job must be a ScheduledJob")
            continue
        j, m, start, end = item.job_id, item.machine_id, item.start_time, item.completion_time
        op_id = item.operation_id if is_multi_op else j
        if op_id is None and is_multi_op:
            op_id = j if j in all_ops else None

        if not isinstance(j, str) or j not in p.jobs:
            errors.append(f"Unknown job {j!r}")
            continue

        if op_id not in all_ops:
            errors.append(f"Unknown operation {op_id!r}")
            continue

        if op_id in seen_ops:
            errors.append(f"Duplicate operation {op_id!r}" if is_multi_op else f"Duplicate job {j!r}")
        seen_ops.add(op_id)

        op = all_ops[op_id]
        if op.job_id != j:
            errors.append(f"Operation {op_id!r} belongs to job {op.job_id!r}, not {j!r}")

        if not isinstance(m, str) or m not in p.machines:
            errors.append(f"Unknown machine {m!r}")
            continue
        if m not in op.eligible(p.machines):
            errors.append(f"Ineligible machine {m!r} for operation {op_id!r}" if is_multi_op else f"Ineligible machine {m!r} for job {j!r}")
            continue
        if (not _safe_time(start) or not _safe_time(end)) if p.machine_calendars is not None else (not is_finite_number(start) or not is_finite_number(end)):
            errors.append(f"Non-finite or non-numeric time for operation {op_id!r}" if is_multi_op else f"Non-finite or non-numeric time for job {j!r}")
            continue
        if start < 0:
            errors.append(f"Negative start time for operation {op_id!r}" if is_multi_op else f"Negative start time for job {j!r}")

        rel_time = op.release_time if op.release_time is not None else p.release(j)
        if start < rel_time and (p.machine_calendars is not None or not math.isclose(start, rel_time, rel_tol=1e-9, abs_tol=1e-12)):
            errors.append(f"Release time violation for operation {op_id!r}" if is_multi_op else f"Release time violation for job {j!r}")

        duration = op.processing_times.get(m)
        if duration is None:
            errors.append(f"Missing duration for machine {m!r} on operation {op_id!r}")
            continue
        expected_end = start + duration
        if (not _safe_time(expected_end) or end != expected_end) if p.machine_calendars is not None else (not math.isfinite(expected_end) or not math.isclose(end, expected_end, rel_tol=1e-9, abs_tol=1e-12)):
            errors.append(f"Completion time inconsistency for operation {op_id!r}" if is_multi_op else f"Completion time inconsistency for job {j!r}")

        if p.machine_calendars is not None:
            if end <= start or end > p.horizon:
                errors.append(f"Horizon or interval violation for operation {op_id!r} on machine {m!r}" if is_multi_op else f"Horizon or interval violation for job {j!r} on machine {m!r}")
            maintenance_overlap = any(start < right and left < end
                                      for left, right in p.machine_calendars[m].get("maintenance", []))
            contained = False
            for left, right in p.machine_calendars[m]["available"]:
                if left <= start < end <= right:
                    contained = True
                    break
            if maintenance_overlap:
                errors.append(f"MAINTENANCE_OVERLAP: operation {op_id!r}, machine {m!r}, [{start},{end})" if is_multi_op else f"MAINTENANCE_OVERLAP: job {j!r}, machine {m!r}, [{start},{end})")
            elif not contained:
                errors.append(f"CALENDAR_WINDOW_VIOLATION: operation {op_id!r}, machine {m!r}, [{start},{end})" if is_multi_op else f"CALENDAR_WINDOW_VIOLATION: job {j!r}, machine {m!r}, [{start},{end})")

        intervals[m].append((start, end, op_id, item))
        completions.append(end)
        op_completions[op_id] = end
        op_starts[op_id] = start

    missing_ops = set(all_ops) - seen_ops
    if missing_ops:
        errors.append(f"Missing operations: {sorted(missing_ops)}" if is_multi_op else f"Missing jobs: {sorted(missing_ops)}")

    # Check precedence constraints
    for op_id, op in all_ops.items():
        if op_id not in op_starts:
            continue
        for pred_id in op.predecessors:
            if pred_id in op_completions:
                pred_end = op_completions[pred_id]
                cur_start = op_starts[op_id]
                if cur_start < pred_end and (p.machine_calendars is not None or not math.isclose(cur_start, pred_end, rel_tol=1e-9, abs_tol=1e-12)):
                    errors.append(
                        f"Precedence violation: operation {op_id!r} started at {cur_start} before predecessor {pred_id!r} finished at {pred_end}"
                    )

    for m, items in intervals.items():
        items.sort(key=lambda x: (x[0], x[1], x[2]))
        for previous, following in zip(items, items[1:]):
            if following[0] < previous[1] and (p.machine_calendars is not None or not math.isclose(following[0], previous[1], rel_tol=1e-9, abs_tol=1e-12)):
                errors.append(f"Overlap on machine {m!r}: {previous[2]!r}, {following[2]!r}")

    total_setup_time = 0.0 if p.machine_calendars is None else 0
    setup_times_by_machine: Dict[str, float] = {m: (0.0 if p.machine_calendars is None else 0) for m in p.machines}
    op_setup_times: Dict[str, float] = {}

    if p.has_setup_times():
        for m, items in intervals.items():
            if not items:
                continue
            first_start, first_end, first_op_id, first_item = items[0]
            first_fam = p.get_family(first_op_id)
            init_s = p.get_initial_setup(m, first_fam)
            op_setup_times[first_op_id] = init_s
            total_setup_time += init_s
            setup_times_by_machine[m] += init_s

            if first_item.setup_time is not None:
                if (p.machine_calendars is not None and first_item.setup_time != init_s) or (p.machine_calendars is None and not math.isclose(first_item.setup_time, init_s, rel_tol=1e-9, abs_tol=1e-12)):
                    errors.append(f"Setup time reported mismatch for {first_op_id!r} on machine {m!r}: {first_item.setup_time} != {init_s}")

            if init_s > 0:
                if first_start < init_s and (p.machine_calendars is not None or not math.isclose(first_start, init_s, rel_tol=1e-9, abs_tol=1e-12)):
                    errors.append(f"Initial setup violation on machine {m!r}: operation {first_op_id!r} started at {first_start} but required initial setup {init_s}")
                if p.machine_calendars is not None:
                    w_start = first_start - init_s
                    w_end = first_start
                    if w_start < 0:
                        errors.append(f"Initial setup underflow on machine {m!r}: [{w_start}, {w_end})")
                    maint_overlap = any(w_start < right and left < w_end for left, right in p.machine_calendars[m].get("maintenance", []))
                    if maint_overlap:
                        errors.append(f"MAINTENANCE_OVERLAP: setup for {first_op_id!r} on machine {m!r}, [{w_start},{w_end})")
                    contained = any(left <= w_start and w_end <= right for left, right in p.machine_calendars[m]["available"])
                    if not contained:
                        errors.append(f"CALENDAR_WINDOW_VIOLATION: setup for {first_op_id!r} on machine {m!r}, [{w_start},{w_end})")

            for (p_start, p_end, p_op_id, p_item), (f_start, f_end, f_op_id, f_item) in zip(items, items[1:]):
                p_fam = p.get_family(p_op_id)
                f_fam = p.get_family(f_op_id)
                req_s = p.get_setup_time(m, p_fam, f_fam)
                op_setup_times[f_op_id] = req_s
                total_setup_time += req_s
                setup_times_by_machine[m] += req_s

                if f_item.setup_time is not None:
                    if (p.machine_calendars is not None and f_item.setup_time != req_s) or (p.machine_calendars is None and not math.isclose(f_item.setup_time, req_s, rel_tol=1e-9, abs_tol=1e-12)):
                        errors.append(f"Setup time reported mismatch for {f_op_id!r} on machine {m!r}: {f_item.setup_time} != {req_s}")

                gap = f_start - p_end
                if gap < req_s and (p.machine_calendars is not None or not math.isclose(gap, req_s, rel_tol=1e-9, abs_tol=1e-12)):
                    errors.append(f"Setup time violation on machine {m!r}: gap between {p_op_id!r} (ends {p_end}) and {f_op_id!r} (starts {f_start}) is {gap}, but required setup is {req_s}")

                if p.machine_calendars is not None and req_s > 0:
                    w_start = f_start - req_s
                    w_end = f_start
                    maint_overlap = any(w_start < right and left < w_end for left, right in p.machine_calendars[m].get("maintenance", []))
                    if maint_overlap:
                        errors.append(f"MAINTENANCE_OVERLAP: setup for {f_op_id!r} on machine {m!r}, [{w_start},{w_end})")
                    contained = any(left <= w_start and w_end <= right for left, right in p.machine_calendars[m]["available"])
                    if not contained:
                        errors.append(f"CALENDAR_WINDOW_VIOLATION: setup for {f_op_id!r} on machine {m!r}, [{w_start},{w_end})")

    # Job-level completions
    job_completions: Dict[str, float] = {}
    for j in p.jobs:
        job_op_ids = [oid for oid, op in all_ops.items() if op.job_id == j]
        j_ends = [op_completions[oid] for oid in job_op_ids if oid in op_completions]
        if j_ends:
            job_completions[j] = max(j_ends)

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
        "job_completions": job_completions,
    }
    if p.has_setup_times():
        metrics["total_setup_time"] = total_setup_time
        metrics["setup_times_by_machine"] = setup_times_by_machine
        metrics["op_setup_times"] = op_setup_times

    if eff_objective == "makespan":
        recalculated_objective = makespan
    elif eff_objective == "min_total_tardiness":
        recalculated_objective = total_tardiness
    elif eff_objective == "min_weighted_tardiness":
        recalculated_objective = weighted_tardiness
    elif eff_objective == "min_tardy_jobs":
        # Recounted from job completions and due dates; never taken from the candidate.
        recalculated_objective = tardy_jobs_count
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
    if p.has_multi_operations():
        return EXACT_SAFETY_BOUND + 1
    result = math.factorial(len(p.jobs))
    for j in p.jobs:
        result *= len(p.eligible(j))
    return result


def _schedule(p: SchedulingProblem, order: List[Tuple[str, str]]) -> List[ScheduledJob]:
    available = {m: 0.0 for m in p.machines}
    last_fam = {m: None for m in p.machines}
    jobs = []
    for j, m in order:
        fam = p.get_family(j)
        if last_fam[m] is None:
            s = p.get_initial_setup(m, fam)
        else:
            s = p.get_setup_time(m, last_fam[m], fam)
        start = max(available[m] + s, p.release(j))
        end = start + p.processing_times[j][m]
        jobs.append(ScheduledJob(j, m, start, end, setup_time=s if p.has_setup_times() else None))
        available[m] = end
        last_fam[m] = fam
    return jobs


def solve_scheduling_exact(
    p: SchedulingProblem,
    safety_bound: int = EXACT_SAFETY_BOUND,
    objective: str = "makespan",
) -> SchedulingCandidate:
    eff_obj = normalize_scheduling_objective(objective)
    if eff_obj not in SUPPORTED_SCHEDULING_OBJECTIVES:
        raise SolverExecutionError(f"Unsupported scheduling objective: {objective!r}")
    if eff_obj in DUE_DATE_OBJECTIVES:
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

    def eval_schedule(schedule: List[ScheduledJob]) -> Tuple[float, ...]:
        """Comparable objective key; its first element is the reported objective value."""
        zero = 0 if p.machine_calendars is not None else 0.0
        if eff_obj == "makespan":
            return (max(x.completion_time for x in schedule),)
        elif eff_obj == "min_total_tardiness":
            return (sum(max(zero, x.completion_time - p.due_dates[x.job_id]) for x in schedule),)
        elif eff_obj == "min_tardy_jobs":
            # Lexicographic: tardy job count first, total tardiness breaks ties.
            tardiness = [max(zero, x.completion_time - p.due_dates[x.job_id]) for x in schedule]
            return (sum(1 for t in tardiness if t > 0), sum(tardiness))
        else:
            return (sum(p.priority_weight(x.job_id) * max(zero, x.completion_time - p.due_dates[x.job_id]) for x in schedule),)

    def tie_breaker_metadata() -> Dict[str, Any]:
        # Exhaustive enumeration over the lexicographic key proves both stages.
        if eff_obj != "min_tardy_jobs" or best_key is None:
            return {}
        return {
            "lexicographic_objectives": ["tardy_jobs_count", TARDY_JOBS_TIE_BREAKER],
            "tie_breaker_objective": TARDY_JOBS_TIE_BREAKER,
            "tie_breaker_value": best_key[0][1],
            "tie_breaker_status": "PROVEN_OPTIMAL",
            **tardy_jobs_optimality_scope(True, True),
        }

    if windows is not None:
        def calendar_visit(
            remaining: frozenset[str],
            schedule: List[ScheduledJob],
            available: Dict[str, int],
            last_fams: Dict[str, Optional[str]],
        ) -> None:
            nonlocal best, best_key, leaves
            if not remaining:
                leaves += 1
                value = eval_schedule(schedule)
                key = (value, tuple((x.job_id, x.machine_id, x.start_time) for x in schedule))
                if best_key is None or key < best_key:
                    best, best_key = schedule, key
                return
            for j in sorted(remaining):
                fam = p.get_family(j)
                for m in sorted(p.eligible(j)):
                    if last_fams[m] is None:
                        s = int(p.get_initial_setup(m, fam))
                    else:
                        s = int(p.get_setup_time(m, last_fams[m], fam))
                    dur = int(p.processing_times[j][m])
                    rel = int(p.release(j))
                    min_window_start = max(available[m], rel - s if rel >= s else 0)
                    placement = _place(windows[m], min_window_start, s + dur, budget)
                    if placement is None:
                        continue
                    tot_start, tot_end = placement
                    op_start = tot_start + s
                    if op_start < rel:
                        shift = rel - op_start
                        if tot_end + shift > p.horizon:
                            continue
                        placement = _place(windows[m], tot_start + shift, s + dur, budget)
                        if placement is None:
                            continue
                        tot_start, tot_end = placement
                        op_start = tot_start + s
                    calendar_visit(
                        remaining - {j},
                        schedule + [ScheduledJob(j, m, op_start, tot_end, setup_time=s if p.has_setup_times() else None)],
                        {**available, m: tot_end},
                        {**last_fams, m: fam},
                    )
        calendar_visit(frozenset(p.jobs), [], {m: 0 for m in p.machines}, {m: None for m in p.machines})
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
                **tie_breaker_metadata(),
            },
            objective_name=eff_obj,
            reported_objective=best_key[0][0],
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
            **tie_breaker_metadata(),
        },
        objective_name=eff_obj,
        reported_objective=best_key[0][0] if best_key is not None else None,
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


def _best_dispatching_plan(p: SchedulingProblem, objective: str) -> Tuple[Optional["SchedulingCandidate"], Dict[str, str]]:
    """Better of the EDD and SPT dispatching plans on ``objective`` (ties: EDD), for the CP-SAT warm start.

    A rule that cannot run (EDD without due dates, a job that fits nowhere) is skipped and its reason
    is returned; the caller records it instead of failing the solve.
    """
    from qit_solver.dispatching import DISPATCHING_RULES, solve_scheduling_dispatching

    best: Optional[SchedulingCandidate] = None
    best_key: Optional[Tuple[Any, ...]] = None
    errors: Dict[str, str] = {}
    for rule in DISPATCHING_RULES:
        try:
            candidate = solve_scheduling_dispatching(p, rule, objective)
        except (ProblemValidationError, SolverExecutionError) as exc:
            errors[rule] = str(exc)[:200]
            continue
        key: Tuple[Any, ...] = (candidate.reported_objective,)
        if objective == "min_tardy_jobs":
            key = (candidate.reported_objective, candidate.metadata["total_tardiness"])
        if best_key is None or key < best_key:
            best, best_key = candidate, key
    return best, errors


# #430 model size guard. CP-SAT aborts the process (no Python exception) when it cannot reserve
# address space for a worker thread under RLIMIT_AS (#448). Peak virtual memory grows with the model
# and the worker count; the coefficients below are fitted on #430 R4 development instances (seeds
# 9101-9102, n <= 100, m <= 6, 2 workers, unlimited address space): VmPeak ~ 360 MiB + 18-20 KiB
# per variable without calendars, + 6-7 KiB per variable with calendars. The guard only applies
# when an address-space limit is set and a complete warm-start plan exists.
CP_SAT_VM_BASE_MIB = 60.0
CP_SAT_VM_PER_WORKER_MIB = 150.0
CP_SAT_VM_KIB_PER_VARIABLE = {False: 20.0, True: 7.5}  # keyed by "model has machine calendars"
CP_SAT_VM_SAFETY_FRACTION = 0.85
# #460 single-worker second check for models with routes and setup times. The variable-count estimate
# above does not follow this class: peak VmPeak follows the number of (operation pair, shared eligible
# machine) combinations S = sum over machines of k_m * (k_m - 1), k_m = operations eligible on machine m.
# The coefficients below are for the shrunk models (one multiple circuit, same-machine clauses; #460
# model shrink). On #460 tuning instances (R4 generator, n=100, setup, route=2, m in {3, 6}, with and
# without calendars, seeds 41-50, one worker, 1 GiB, 30 s, 40 runs) the peak stayed below
# 268 MiB (no calendars) / 419 MiB (calendars) + 2.5 KiB * S; the bases below add ~50 / ~40 MiB, so the
# estimate was at least 1.06 times every measured peak.
# The estimate is trusted only inside the measured region: per machine count, the measured S range
# (the 82k-142k gap between the m=3 and m=6 cells is unmeasured), at most 200 operations, the measured
# variable counts and machine-independent setups (the machine-dependent models were not measured).
# Every other model keeps the first check's MODEL_SIZE_LIMIT fallback.
# docs/reports/460_MODEL_SIZE_LIMIT_DIAGNOSIS.md, docs/reports/460_M6_MODEL_SHRINK.md
CP_SAT_ROUTE_SETUP_VM_BASE_MIB = {False: 320.0, True: 460.0}  # keyed by "has calendars"
CP_SAT_ROUTE_SETUP_VM_KIB_PER_PAIR_MACHINE = 2.5
CP_SAT_ROUTE_SETUP_REGION_MAX_OPERATIONS = 200
# machine count -> measured S range and variable counts (keyed by "has calendars")
CP_SAT_ROUTE_SETUP_REGIONS: Dict[int, Dict[str, Any]] = {
    3: {"pairs": (68_000, 82_100), "max_variables": {False: 42_400, True: 67_800}},
    6: {"pairs": (142_000, 165_700), "max_variables": {False: 44_900, True: 71_300}},
}


def _address_space_limit_mib() -> Optional[float]:
    try:
        import resource
    except ImportError:  # not POSIX: no RLIMIT_AS
        return None
    soft, _ = resource.getrlimit(resource.RLIMIT_AS)
    if soft == resource.RLIM_INFINITY or soft <= 0:
        return None
    return soft / (1024.0 * 1024.0)


def cp_sat_model_size_check(variables: int, calendar: bool, num_workers: int,
                            limit_mib: Optional[float]) -> Dict[str, Any]:
    """Estimated CP-SAT peak address space against the process limit; ``exceeds`` decides the guard."""
    estimate = (CP_SAT_VM_BASE_MIB + CP_SAT_VM_PER_WORKER_MIB * num_workers
                + CP_SAT_VM_KIB_PER_VARIABLE[calendar] * variables / 1024.0)
    budget = None if limit_mib is None else CP_SAT_VM_SAFETY_FRACTION * limit_mib
    return {
        "estimated_peak_address_space_mib": round(estimate, 1),
        "address_space_limit_mib": None if limit_mib is None else round(limit_mib, 1),
        "budget_mib": None if budget is None else round(budget, 1),
        "exceeds": budget is not None and estimate > budget,
    }


def cp_sat_route_setup_multi_worker_check(variables: int, calendar: bool, num_workers: int,
                                          limit_mib: Optional[float]) -> Dict[str, Any]:
    """#475: multi-worker estimate for route + setup models that pass the first check.

    The first check charges 150 MiB per extra worker; in this class a second worker about doubles the
    peak address space (R4, setup, route=2, n in {30, 50, 70}, m in {2, 4, 8, 12}, unlimited, 30 s:
    peak(2 workers) / peak(1 worker) 1.7-2.8). Here every worker is charged the whole single-worker
    estimate. Measured (seeds 41-50, 120 runs): single-worker estimate >= 1.21 x peak(1 worker); where
    2 x estimate fits the 1 GiB budget, 2 x estimate >= 1.36 x peak(2 workers). Only 2 workers were
    measured. docs/reports/475_ROUTE_SETUP_WORKER_GATE.md
    """
    single = (CP_SAT_VM_BASE_MIB + CP_SAT_VM_PER_WORKER_MIB
              + CP_SAT_VM_KIB_PER_VARIABLE[calendar] * variables / 1024.0)
    estimate = num_workers * single
    budget = None if limit_mib is None else CP_SAT_VM_SAFETY_FRACTION * limit_mib
    return {
        "workers": num_workers,
        "single_worker_estimate_mib": round(single, 1),
        "estimated_peak_address_space_mib": round(estimate, 1),
        "budget_mib": None if budget is None else round(budget, 1),
        "exceeds": budget is not None and estimate > budget,
    }


def shared_machine_pair_count(eligible_machines: List[List[str]]) -> int:
    """Number of (ordered operation pair, shared eligible machine) combinations: sum of k_m * (k_m - 1)."""
    per_machine: Dict[str, int] = {}
    for machines in eligible_machines:
        for m in set(machines):
            per_machine[m] = per_machine.get(m, 0) + 1
    return sum(k * (k - 1) for k in per_machine.values())


def cp_sat_route_setup_single_worker_check(pair_machines: int, calendar: bool,
                                           limit_mib: Optional[float]) -> Dict[str, Any]:
    """#460: single-worker peak address space estimate for route + setup models against the limit."""
    estimate = (CP_SAT_ROUTE_SETUP_VM_BASE_MIB[calendar]
                + CP_SAT_ROUTE_SETUP_VM_KIB_PER_PAIR_MACHINE * pair_machines / 1024.0)
    budget = None if limit_mib is None else CP_SAT_VM_SAFETY_FRACTION * limit_mib
    return {
        "shared_machine_pairs": pair_machines,
        "estimated_peak_address_space_mib": round(estimate, 1),
        "budget_mib": None if budget is None else round(budget, 1),
        "exceeds": budget is not None and estimate > budget,
    }


def route_setup_calibrated_region(operations: int, machines: int, pair_machines: int, variables: int,
                                  calendar: bool, machine_dependent_setup: bool = False) -> Optional[str]:
    """#460/#463: ``None`` when the model lies in the measured region of the single-worker estimate,
    otherwise the first bound it violates."""
    region = CP_SAT_ROUTE_SETUP_REGIONS.get(machines)
    if region is None:
        return "MACHINE_COUNT"
    if machine_dependent_setup:
        return "MACHINE_DEPENDENT_SETUP"
    if operations > CP_SAT_ROUTE_SETUP_REGION_MAX_OPERATIONS:
        return "OPERATION_COUNT"
    low, high = region["pairs"]
    if not low <= pair_machines <= high:
        return "SHARED_MACHINE_PAIRS"
    if variables > region["max_variables"][calendar]:
        return "VARIABLE_COUNT"
    return None


class _HintSolution:
    """Reads a complete warm-start hint like a CP-SAT solver's solution (#430 fallback)."""

    def __init__(self, values: Dict[int, int], makespan_var: Any) -> None:
        self._values = values
        self._makespan_var = makespan_var

    def Value(self, var: Any) -> int:
        return self._values[var.Index()]

    def ObjectiveValue(self) -> float:
        # Only the makespan objective is read back from the solver; the others are recomputed.
        return float(self._values[self._makespan_var.Index()]) if self._makespan_var is not None else 0.0


class _IntegerTimes(dict):
    """Identity time map for the calendar model, whose times are already integers (scale 1)."""

    def __missing__(self, key: Any) -> int:
        return int(key)


def _multi_op_warm_plan(
    p: SchedulingProblem,
    ops: List["Operation"],
    objective: str,
    time_scale: int,
    weight_scale: int,
    scaled_times: Dict[Any, int],
    scaled_release: Dict[str, int],
    scaled_durations: Dict[str, Dict[str, int]],
    scaled_weights: Dict[str, int],
    windows: Optional[Dict[str, List[Tuple[int, int]]]] = None,
) -> Tuple[Optional[Dict[str, Any]], Dict[str, str]]:
    """Better of an EDD and an SPT operation-level list plan for a multi-operation route, in scaled integers.

    An operation is ready when all its predecessors are placed; the ready operation of the job with the
    best rule key goes next, onto the eligible machine where it completes earliest (ties: earlier start,
    machine id). Precedence, release times and sequence-dependent and initial setups are honoured, so the
    plan is a complete CP-SAT solution hint. With ``windows`` (calendar model, integer time, scale 1) the
    setup and the operation are placed together in the first maintenance-free window that holds them,
    as the calendar model and the single-operation dispatching rules do; a machine with no such window
    is skipped. Returns ``(plan, rule_errors)``; the plan is None when no rule produced one.
    """
    op_by_id = {op.operation_id: op for op in ops}
    order_index = {op.operation_id: i for i, op in enumerate(ops)}
    setups = p.has_setup_times()
    best: Optional[Dict[str, Any]] = None
    best_key: Optional[Tuple[Any, ...]] = None
    errors: Dict[str, str] = {}
    for rule in ("EDD", "SPT"):
        if rule == "EDD":
            if p.due_dates is None or set(p.jobs) - set(p.due_dates):
                errors[rule] = "EDD needs due dates for all jobs"
                continue
            job_key = {j: (scaled_times[p.due_dates[j]], j) for j in p.jobs}
        else:
            job_key = {
                j: (sum(min(scaled_durations[o.operation_id].values()) for o in ops if o.job_id == j), j)
                for j in p.jobs
            }
        available = {m: 0 for m in p.machines}
        last_family: Dict[str, Optional[str]] = {m: None for m in p.machines}
        sequences: Dict[str, List[str]] = {m: [] for m in p.machines}
        chosen: Dict[str, str] = {}
        start: Dict[str, int] = {}
        end: Dict[str, int] = {}
        setup_used: Dict[str, int] = {}
        pending = set(op_by_id)
        failure: Optional[str] = None
        budget = [0]
        while pending:
            ready = [o for o in pending if all(pr in end for pr in op_by_id[o].predecessors if pr in op_by_id)]
            if not ready:  # a precedence cycle; the problem validation should have rejected it
                failure = "no ready operation (precedence cycle)"
                break
            oid = min(ready, key=lambda o: (job_key[op_by_id[o].job_id], order_index[o]))
            pending.discard(oid)
            op = op_by_id[oid]
            family = p.get_family(oid)
            pred_end = max((end[pr] for pr in op.predecessors if pr in end), default=0)
            earliest = max(scaled_release[oid], pred_end)
            choices = []
            for m in sorted(op.eligible(p.machines)):
                setup_scaled = 0
                if setups:
                    raw = p.get_initial_setup(m, family) if last_family[m] is None else p.get_setup_time(m, last_family[m], family)
                    setup_scaled = scaled_times[raw]
                duration = scaled_durations[oid][m]
                if windows is None:
                    s = max(available[m] + setup_scaled, earliest)
                    choices.append((s + duration, s, m, setup_scaled))
                    continue
                # Setup block starts after the machine is free and at time >= 0; the operation itself
                # starts no earlier than its release and its predecessors' completion.
                try:
                    placement = _place(windows[m], max(available[m], earliest - setup_scaled, 0),
                                       setup_scaled + duration, budget)
                except SolverExecutionError as exc:
                    failure = str(exc)[:200]
                    break
                if placement is not None:
                    block_start, e = placement
                    choices.append((e, block_start + setup_scaled, m, setup_scaled))
            if failure is not None:
                break
            if not choices:
                failure = f"operation {oid!r} fits in no calendar window on any eligible machine"
                break
            e, s, m, setup_scaled = min(choices)
            chosen[oid], start[oid], end[oid], setup_used[oid] = m, s, e, setup_scaled
            sequences[m].append(oid)
            available[m] = e
            last_family[m] = family
        if failure is not None:
            errors[rule] = failure
            continue
        completion = {j: max(end[o.operation_id] for o in ops if o.job_id == j) for j in p.jobs}
        tardy = {j: max(0, completion[j] - scaled_times[p.due_dates[j]]) for j in p.jobs} if p.due_dates else {}
        if objective == "makespan":
            value, key = max(completion.values()) / time_scale, (max(completion.values()),)
        elif objective == "min_total_tardiness":
            value, key = sum(tardy.values()) / time_scale, (sum(tardy.values()),)
        elif objective == "min_weighted_tardiness":
            weighted = sum(scaled_weights[j] * t for j, t in tardy.items())
            value, key = weighted / (time_scale * weight_scale), (weighted,)
        else:  # min_tardy_jobs: tardy count, then total tardiness (the CP-SAT tie-breaker)
            count = sum(1 for t in tardy.values() if t > 0)
            value, key = count, (count, sum(tardy.values()))
        if best_key is None or key < best_key:
            best_key = key
            best = {"rule": rule, "objective_value": value, "sequences": sequences, "chosen": chosen,
                    "start": start, "end": end, "setup": setup_used, "completion": completion}
    return best, errors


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
    if eff_obj not in SUPPORTED_SCHEDULING_OBJECTIVES:
        raise SolverExecutionError(f"Unsupported scheduling objective: {raw_objective!r}")

    if eff_obj in DUE_DATE_OBJECTIVES:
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

    # Calendar models were not part of #430's diagnosis and stay single-worker (deterministic) by default.
    default_workers = DEFAULT_CP_SAT_WORKERS if p.machine_calendars is not None else DEFAULT_SCHEDULING_CP_SAT_WORKERS
    num_workers_raw = cfg.get("num_workers", default_workers)
    try:
        num_workers = int(num_workers_raw)
        if num_workers < 1 or isinstance(num_workers_raw, bool):
            raise ValueError
    except (TypeError, ValueError):
        raise SolverExecutionError(
            f"Invalid CP-SAT num_workers: {num_workers_raw!r}. Must be an integer >= 1."
        )

    warm_start_raw = cfg.get("warm_start", True)
    if not isinstance(warm_start_raw, bool):
        raise SolverExecutionError(f"Invalid CP-SAT warm_start: {warm_start_raw!r}. Must be a boolean.")

    model = cp_model.CpModel()
    time_scale = 1
    weight_scale = 1
    ops = p.get_operations()
    # Dispatching warm start (#430): filled by the model branch that supports it.
    warm_start_info: Dict[str, Any] = {"status": "NOT_APPLIED", "reason": "DISABLED"}
    complete_hint_vars: List[Any] = []
    # Values of the applied warm-start hint, by variable index: the fallback solution when CP-SAT
    # returns none (#430).
    warm_hint_values: Dict[int, int] = {}
    # #460: variables the model had before the shrink minus the variables it has now. The first size
    # check's coefficients were calibrated on the pre-shrink models, so it reads the pre-shrink count and
    # keeps its admission decisions (the shrunk calendar model would otherwise pass it with two workers
    # and exhaust the address space).
    pre_shrink_extra_variables = 0
    # Filled by the due-date objectives; min_tardy_jobs uses both for its two lexicographic stages.
    tardiness_vars: Dict[str, Any] = {}
    late_vars: Dict[str, Any] = {}

    if p.machine_calendars is not None:
        horizon = p.horizon
        windows = {m: _windows(p.machine_calendars[m]) for m in p.machines}
        machine_intervals: Dict[str, List[Any]] = {m: [] for m in p.machines}
        assigned: Dict[Tuple[str, str], Any] = {}
        job_start_vars: Dict[Tuple[str, str], Any] = {}
        job_end_vars: Dict[Tuple[str, str], Any] = {}
        global_op_starts: Dict[str, Any] = {}
        global_op_ends: Dict[str, Any] = {}
        job_completion_vars: Dict[str, Any] = {}

        if eff_obj == "min_weighted_tardiness":
            weights_list = [p.priority_weight(j) for j in p.jobs]
            weight_scale, scaled_weights_map = compute_exact_integer_scaling(weights_list)
            scaled_weights = {j: scaled_weights_map[p.priority_weight(j)] for j in p.jobs}
        else:
            weight_scale = 1
            scaled_weights = {j: 1 for j in p.jobs}

        op_machine_windows: Dict[Tuple[str, str], List[Tuple[Tuple[int, int], Any]]] = {}
        # Kept only to build a complete warm-start hint (#430).
        idle_values: Dict[Tuple[str, str], Tuple[int, int]] = {}
        first_vars: Dict[str, Any] = {}
        last_vars: Dict[str, Any] = {}
        succ_vars: Dict[Tuple[str, str], Any] = {}
        setup_in_vars: Dict[Tuple[str, str], Any] = {}
        route_vars: Dict[Tuple[str, str], Any] = {}
        diff_vars: Dict[str, Any] = {}
        makespan_var = None
        zero_const = None

        for op in ops:
            op_id = op.operation_id
            rel = int(op.release_time if op.release_time is not None else p.release(op.job_id))
            candidate_machines = []
            for m in op.eligible(p.machines):
                dur = int(op.processing_times[m])
                fitting_windows = [
                    (idx, w) for idx, w in enumerate(windows[m])
                    if w[1] - max(w[0], rel) >= dur and w[1] <= horizon
                ]
                if not fitting_windows:
                    continue
                candidate_machines.append(m)
                asgn = model.NewBoolVar(f"assigned_{op_id}_{m}")
                assigned[op_id, m] = asgn

                if len(fitting_windows) == 1:
                    _, w = fitting_windows[0]
                    w_start = max(w[0], rel)
                    w_end = min(w[1], horizon)
                    start_var = model.NewIntVar(w_start, w_end - dur, f"start_{op_id}_{m}")
                    end_var = model.NewIntVar(w_start + dur, w_end, f"end_{op_id}_{m}")
                    interval_var = model.NewOptionalIntervalVar(
                        start_var, dur, end_var, asgn, f"interval_{op_id}_{m}"
                    )
                    machine_intervals[m].append(interval_var)
                    job_start_vars[op_id, m] = start_var
                    job_end_vars[op_id, m] = end_var
                    idle_values[op_id, m] = (w_start, w_start + dur)
                    op_machine_windows[op_id, m] = [(w, asgn)]
                else:
                    min_start = min(max(w[0], rel) for _, w in fitting_windows)
                    max_end = max(min(w[1], horizon) for _, w in fitting_windows)
                    start_var = model.NewIntVar(min_start, max_end - dur, f"start_{op_id}_{m}")
                    end_var = model.NewIntVar(min_start + dur, max_end, f"end_{op_id}_{m}")
                    interval_var = model.NewOptionalIntervalVar(
                        start_var, dur, end_var, asgn, f"interval_{op_id}_{m}"
                    )
                    machine_intervals[m].append(interval_var)
                    job_start_vars[op_id, m] = start_var
                    job_end_vars[op_id, m] = end_var
                    idle_values[op_id, m] = (min_start, min_start + dur)

                    window_vars = []
                    op_windows = []
                    for idx, w in fitting_windows:
                        w_var = model.NewBoolVar(f"w_{op_id}_{m}_{idx}")
                        window_vars.append(w_var)
                        op_windows.append((w, w_var))
                        w_start = max(w[0], rel)
                        w_end = min(w[1], horizon)
                        model.Add(start_var >= w_start).OnlyEnforceIf(w_var)
                        model.Add(end_var <= w_end).OnlyEnforceIf(w_var)
                    model.Add(sum(window_vars) == asgn)
                    op_machine_windows[op_id, m] = op_windows

            if not candidate_machines:
                raise SolverExecutionError(
                    f"NO_FEASIBLE_SCHEDULE: operation {op_id!r} has no fitting calendar window on any eligible machine"
                )
            model.Add(sum(assigned[op_id, m] for m in candidate_machines) == 1)

            s_var = model.NewIntVar(0, horizon, f"op_start_{op_id}")
            e_var = model.NewIntVar(0, horizon, f"op_end_{op_id}")
            for m in candidate_machines:
                model.Add(s_var == job_start_vars[op_id, m]).OnlyEnforceIf(assigned[op_id, m])
                model.Add(e_var == job_end_vars[op_id, m]).OnlyEnforceIf(assigned[op_id, m])
            global_op_starts[op_id] = s_var
            global_op_ends[op_id] = e_var

        for m in p.machines:
            if machine_intervals[m]:
                model.AddNoOverlap(machine_intervals[m])

        if p.has_setup_times():
            # #460 model shrink: one multiple circuit over all operations, as in the model without
            # calendars (#430), instead of one circuit per machine. The successor literal exists once per
            # operation pair with a common candidate machine, not once per pair and machine. A successor
            # arc keeps both operations on one machine (clauses over the assignment literals) and each
            # machine opens at most one route, so every machine's operations form one sequence. When the
            # setup does not depend on the machine, the precedence and the setup in front of an operation
            # are stated once per pair on operation-level variables; the per-(pair, machine) constraints
            # made the peak address space follow S = sum_m k_m (k_m - 1) (#460 diagnosis, section 3.3).
            node = {op.operation_id: idx for idx, op in enumerate(ops, 1)}
            cand_of = {op.operation_id: [m for m in p.machines if (op.operation_id, m) in assigned] for op in ops}
            fam_of = {op.operation_id: p.get_family(op.operation_id) for op in ops}
            per_op_setup = not p.is_machine_dependent_setup()
            op_setup_in: Dict[str, Any] = {}
            arcs = []
            for m in p.machines:
                on_m = [oid for oid in node if (oid, m) in assigned]
                if not on_m:
                    continue
                max_setup = max([int(p.get_initial_setup(m, fam_of[o])) for o in on_m]
                                + [int(p.get_setup_time(m, fam_of[a], fam_of[b])) for a in on_m for b in on_m if a != b])
                for o in on_m:
                    if per_op_setup:
                        if o not in op_setup_in:
                            upper = max([int(p.get_initial_setup(mm, fam_of[o])) for mm in cand_of[o]]
                                        + [int(p.get_setup_time(mm, fam_of[b], fam_of[o]))
                                           for mm in cand_of[o] for b in node if b != o and (b, mm) in assigned])
                            op_setup_in[o] = model.NewIntVar(0, upper, f"setup_in_{o}")
                        setup_in = op_setup_in[o]
                    else:
                        setup_in = model.NewIntVar(0, max_setup, f"setup_in_{o}_{m}")
                    # The same variable under every machine key when the setup is per operation; only the
                    # assigned machine's windows are enforced.
                    setup_in_vars[o, m] = setup_in
                    for w, w_var in op_machine_windows.get((o, m), []):
                        model.Add(job_start_vars[o, m] >= w[0] + setup_in).OnlyEnforceIf(w_var)
            for oi in node:
                b_0_i = model.NewBoolVar(f"first_{oi}")
                first_vars[oi] = b_0_i
                arcs.append((0, node[oi], b_0_i))
                b_i_0 = model.NewBoolVar(f"last_{oi}")
                last_vars[oi] = b_i_0
                arcs.append((node[oi], 0, b_i_0))
                for m in cand_of[oi]:
                    route = model.NewBoolVar(f"route_{oi}_{m}")  # operation oi opens machine m's route
                    route_vars[oi, m] = route
                    model.AddBoolAnd([b_0_i, assigned[oi, m]]).OnlyEnforceIf(route)
                    model.AddBoolOr([b_0_i.Not(), assigned[oi, m].Not(), route])
                    init_s = int(p.get_initial_setup(m, fam_of[oi]))
                    if init_s > 0:
                        model.Add(setup_in_vars[oi, m] >= init_s).OnlyEnforceIf(route)
                for oj in node:
                    if oi == oj:
                        continue
                    common = [m for m in cand_of[oi] if m in cand_of[oj]]
                    if not common:
                        continue
                    b_i_j = model.NewBoolVar(f"succ_{oi}_{oj}")
                    succ_vars[oi, oj] = b_i_j
                    arcs.append((node[oi], node[oj], b_i_j))
                    for m in cand_of[oi]:
                        if m in cand_of[oj]:
                            model.AddBoolOr([b_i_j.Not(), assigned[oi, m].Not(), assigned[oj, m]])
                        else:
                            model.AddBoolOr([b_i_j.Not(), assigned[oi, m].Not()])
                    if per_op_setup:
                        s_val = int(p.get_setup_time(common[0], fam_of[oi], fam_of[oj]))
                        model.Add(global_op_starts[oj] >= global_op_ends[oi] + s_val).OnlyEnforceIf(b_i_j)
                        if s_val > 0:
                            model.Add(op_setup_in[oj] >= s_val).OnlyEnforceIf(b_i_j)
                    else:
                        for m in common:
                            s_val = int(p.get_setup_time(m, fam_of[oi], fam_of[oj]))
                            model.Add(job_start_vars[oj, m] >= job_end_vars[oi, m] + s_val).OnlyEnforceIf(
                                [b_i_j, assigned[oi, m]])
                            if s_val > 0:
                                model.Add(setup_in_vars[oj, m] >= s_val).OnlyEnforceIf([b_i_j, assigned[oj, m]])
            model.AddMultipleCircuit(arcs)
            for m in p.machines:
                opens = [route_vars[oid, m] for oid in node if (oid, m) in route_vars]
                if len(opens) > 1:
                    model.AddAtMostOne(opens)
            # Pre-shrink calendar model: per machine with k >= 2 candidate operations one empty literal,
            # k first, k last and k setup variables and k (k - 1) successor literals; nothing for k = 1.
            counts = [sum(1 for oid in node if (oid, m) in assigned) for m in p.machines]
            pre_shrink_extra_variables = (
                sum(1 + 3 * k + k * (k - 1) for k in counts if k >= 2)
                - (2 * len(node) + sum(counts) + len(succ_vars) + len({v.Index() for v in setup_in_vars.values()})))

        # Precedence constraints: op_start[succ] >= op_end[pred]
        for op in ops:
            for pred_id in op.predecessors:
                if pred_id in global_op_ends:
                    model.Add(global_op_starts[op.operation_id] >= global_op_ends[pred_id])

        # Job-level completion
        for j in p.jobs:
            j_end = model.NewIntVar(0, horizon, f"completion_{j}")
            job_ops = [op for op in ops if op.job_id == j]
            for op in job_ops:
                model.Add(j_end >= global_op_ends[op.operation_id])
            job_completion_vars[j] = j_end

        if eff_obj == "makespan":
            makespan_var = model.NewIntVar(0, horizon, "makespan")
            for j in p.jobs:
                model.Add(makespan_var >= job_completion_vars[j])
            model.Minimize(makespan_var)
        else:
            tardiness_terms = []
            zero_const = model.NewConstant(0)
            for j in p.jobs:
                d_j = int(p.due_dates[j])
                diff_var = model.NewIntVar(-horizon, horizon, f"diff_{j}")
                diff_vars[j] = diff_var
                model.Add(diff_var == job_completion_vars[j] - d_j)
                t_var = model.NewIntVar(0, horizon, f"tardiness_{j}")
                model.AddMaxEquality(t_var, [diff_var, zero_const])
                tardiness_terms.append(scaled_weights[j] * t_var)
                tardiness_vars[j] = t_var
                if eff_obj == "min_tardy_jobs":
                    # Integer time: late_j <=> C_j > d_j <=> C_j >= d_j + 1.
                    late = model.NewBoolVar(f"late_{j}")
                    model.Add(job_completion_vars[j] <= d_j).OnlyEnforceIf(late.Not())
                    model.Add(job_completion_vars[j] >= d_j + 1).OnlyEnforceIf(late)
                    late_vars[j] = late
            if eff_obj == "min_tardy_jobs":
                model.Minimize(sum(late_vars.values()))
            else:
                model.Minimize(sum(tardiness_terms))

        # Warm start (#430, calendar model): the better EDD/SPT plan becomes a complete solution hint.
        # Setup and operation share one window in the rules, the operation-level route plan and this
        # model alike; single-operation jobs use the dispatching rules, routes the operation-level plan.
        if not warm_start_raw:
            pass
        else:
            cal_plan: Optional[Dict[str, Any]] = None
            if p.has_multi_operations():
                identity_times = _IntegerTimes()
                cal_plan, rule_errors = _multi_op_warm_plan(
                    p, ops, eff_obj, 1, weight_scale, identity_times,
                    {op.operation_id: int(op.release_time if op.release_time is not None else p.release(op.job_id))
                     for op in ops},
                    {op.operation_id: {m: int(op.processing_times[m]) for m in op.eligible(p.machines)} for op in ops},
                    scaled_weights,
                    windows={m: [w for w in windows[m] if w[1] <= horizon] for m in p.machines},
                )
            else:
                single, rule_errors = _best_dispatching_plan(p, eff_obj)
                if single is not None:
                    seq_c: Dict[str, List[str]] = {m: [] for m in p.machines}
                    for sj in sorted(single.scheduled_jobs, key=lambda x: (x.start_time, x.completion_time, x.job_id)):
                        seq_c[sj.machine_id].append(sj.job_id)
                    cal_plan = {
                        "rule": single.metadata["rule"], "objective_value": single.reported_objective,
                        "sequences": seq_c,
                        "chosen": {sj.job_id: sj.machine_id for sj in single.scheduled_jobs},
                        "start": {sj.job_id: int(sj.start_time) for sj in single.scheduled_jobs},
                        "end": {sj.job_id: int(sj.completion_time) for sj in single.scheduled_jobs},
                        "setup": {sj.job_id: int(sj.setup_time or 0) for sj in single.scheduled_jobs},
                        "completion": {sj.job_id: int(sj.completion_time) for sj in single.scheduled_jobs},
                    }
            if cal_plan is None:
                warm_start_info = {"status": "NOT_APPLIED", "reason": "NO_DISPATCHING_PLAN", "rule_errors": rule_errors}
            else:
                hint: Dict[int, Tuple[Any, int]] = {}

                def put(var: Any, value: int) -> None:
                    hint[var.Index()] = (var, int(value))

                sequences = cal_plan["sequences"]
                chosen = cal_plan["chosen"]
                op_release = {
                    op.operation_id: int(op.release_time if op.release_time is not None else p.release(op.job_id))
                    for op in ops
                }
                in_model = set(chosen) == set(global_op_starts) and all((o, m) in assigned for o, m in chosen.items())
                for (o, m), asgn in assigned.items():
                    chosen_here = chosen.get(o) == m
                    put(asgn, 1 if chosen_here else 0)
                    if chosen_here:
                        start, end = int(cal_plan["start"][o]), int(cal_plan["end"][o])
                        setup_len = int(cal_plan["setup"].get(o, 0))
                        put(job_start_vars[o, m], start)
                        put(job_end_vars[o, m], end)
                        chosen_window = None
                        for w, w_var in op_machine_windows[o, m]:
                            if w[0] <= start - setup_len and start >= op_release[o] and end <= min(w[1], horizon):
                                chosen_window = w_var
                                break
                        if chosen_window is None:
                            in_model = False
                        for _, w_var in op_machine_windows[o, m]:
                            if w_var is not asgn:
                                put(w_var, 1 if w_var is chosen_window else 0)
                    else:
                        put(job_start_vars[o, m], idle_values[o, m][0])
                        put(job_end_vars[o, m], idle_values[o, m][1])
                        for _, w_var in op_machine_windows[o, m]:
                            if w_var is not asgn:
                                put(w_var, 0)
                if not in_model:
                    warm_start_info = {"status": "NOT_APPLIED", "reason": "PLAN_OUTSIDE_MODEL", "rule_errors": rule_errors}
                else:
                    for o, var in first_vars.items():
                        put(var, 1 if sequences[chosen[o]][0] == o else 0)
                    for o, var in last_vars.items():
                        put(var, 1 if sequences[chosen[o]][-1] == o else 0)
                    for (o, m), var in route_vars.items():
                        put(var, 1 if chosen[o] == m and sequences[m][0] == o else 0)
                    follows = {(a, b) for m in p.machines for a, b in zip(sequences[m], sequences[m][1:])}
                    for key, var in succ_vars.items():
                        put(var, 1 if key in follows else 0)
                    for (o, m), var in setup_in_vars.items():
                        if chosen.get(o) == m:
                            put(var, int(cal_plan["setup"].get(o, 0)))
                        elif var.Index() not in hint:  # operation-level setup variables are shared
                            put(var, 0)
                    for o in chosen:
                        put(global_op_starts[o], int(cal_plan["start"][o]))
                        put(global_op_ends[o], int(cal_plan["end"][o]))
                    completion: Dict[str, int] = {j: int(v) for j, v in cal_plan["completion"].items()}
                    for j, value in completion.items():
                        put(job_completion_vars[j], value)
                    if makespan_var is not None:
                        put(makespan_var, max(completion.values()))
                    if zero_const is not None:
                        put(zero_const, 0)
                    for j, var in diff_vars.items():
                        late_by = completion[j] - int(p.due_dates[j])
                        put(var, late_by)
                        put(tardiness_vars[j], max(0, late_by))
                        if j in late_vars:
                            put(late_vars[j], 1 if late_by > 0 else 0)
                    for var, value in hint.values():
                        model.AddHint(var, value)
                    complete_hint_vars = [var for var, _ in hint.values()]
                    warm_hint_values = {var.Index(): value for var, value in hint.values()}
                    warm_start_info = {
                        "status": "APPLIED",
                        "rule": cal_plan["rule"],
                        "objective_value": cal_plan["objective_value"],
                        "hinted_variables": len(hint),
                        "model_variables": len(model.Proto().variables),
                        "rule_errors": rule_errors,
                    }

    else:
        all_times = [op.release_time if op.release_time is not None else p.release(op.job_id) for op in ops]
        for op in ops:
            for m in op.eligible(p.machines):
                all_times.append(op.processing_times[m])
        if p.due_dates is not None:
            for j in p.jobs:
                if j in p.due_dates:
                    all_times.append(p.due_dates[j])
        if p.has_setup_times():
            for m in p.machines:
                cand_ops = [op for op in ops if m in op.eligible(p.machines)]
                fams = {p.get_family(op.operation_id) for op in cand_ops}
                for f in fams:
                    all_times.append(p.get_initial_setup(m, f))
                for f1 in fams:
                    for f2 in fams:
                        all_times.append(p.get_setup_time(m, f1, f2))
        time_scale, scaled_times = compute_exact_integer_scaling(all_times)
        scaled_release = {
            op.operation_id: scaled_times[op.release_time if op.release_time is not None else p.release(op.job_id)]
            for op in ops
        }
        scaled_durations = {
            op.operation_id: {m: scaled_times[op.processing_times[m]] for m in op.eligible(p.machines)}
            for op in ops
        }
        max_rel = max(scaled_release.values(), default=0)
        sum_dur = sum(max(scaled_durations[op.operation_id][m] for m in op.eligible(p.machines)) for op in ops)
        max_due = max([scaled_times[p.due_dates[j]] for j in p.jobs if j in p.due_dates], default=0) if p.due_dates else 0
        max_setup_sum = 0
        if p.has_setup_times():
            for m in p.machines:
                cand_ops = [op for op in ops if m in op.eligible(p.machines)]
                fams = {p.get_family(op.operation_id) for op in cand_ops}
                max_s = max([scaled_times[p.get_setup_time(m, f1, f2)] for f1 in fams for f2 in fams] + [0])
                max_init_s = max([scaled_times[p.get_initial_setup(m, f)] for f in fams] + [0])
                max_setup_sum += max_init_s + max_s * len(cand_ops)
        upper_bound = max_rel + sum_dur + max_due + max_setup_sum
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
        global_op_starts = {}
        global_op_ends = {}
        job_completion_vars = {}
        machine_intervals = {m: [] for m in p.machines}
        # Kept only to build a complete warm-start hint (#430).
        first_vars: Dict[str, Any] = {}
        last_vars: Dict[str, Any] = {}
        succ_vars: Dict[Tuple[str, str], Any] = {}
        route_vars: Dict[Tuple[str, str], Any] = {}
        diff_vars: Dict[str, Any] = {}
        makespan_var = None
        zero_const = None

        for op in ops:
            op_id = op.operation_id
            rel = scaled_release[op_id]
            eligible_m = op.eligible(p.machines)
            for m in eligible_m:
                dur = scaled_durations[op_id][m]
                asgn = model.NewBoolVar(f"assigned_{op_id}_{m}")
                assigned[op_id, m] = asgn
                start_var = model.NewIntVar(rel, upper_bound - dur, f"start_{op_id}_{m}")
                end_var = model.NewIntVar(rel + dur, upper_bound, f"end_{op_id}_{m}")
                interval_var = model.NewOptionalIntervalVar(
                    start_var, dur, end_var, asgn, f"interval_{op_id}_{m}"
                )
                machine_intervals[m].append(interval_var)
                job_start_vars[op_id, m] = start_var
                job_end_vars[op_id, m] = end_var
            model.Add(sum(assigned[op_id, m] for m in eligible_m) == 1)

            s_var = model.NewIntVar(0, upper_bound, f"op_start_{op_id}")
            e_var = model.NewIntVar(0, upper_bound, f"op_end_{op_id}")
            for m in eligible_m:
                model.Add(s_var == job_start_vars[op_id, m]).OnlyEnforceIf(assigned[op_id, m])
                model.Add(e_var == job_end_vars[op_id, m]).OnlyEnforceIf(assigned[op_id, m])
            global_op_starts[op_id] = s_var
            global_op_ends[op_id] = e_var

        for m in p.machines:
            if machine_intervals[m]:
                model.AddNoOverlap(machine_intervals[m])

        if p.has_setup_times():
            # One multiple circuit over all operations instead of one circuit per machine (#430): the
            # successor literal exists once per operation pair, not once per pair and machine, so the
            # model has O(n^2) instead of O(m * n^2) literals. Every route is one machine's sequence:
            # a successor arc keeps both operations on one machine and each machine starts at most one route, so all
            # operations of a machine lie on a single route and consecutive operations pay the setup.
            node = {op.operation_id: idx for idx, op in enumerate(ops, 1)}
            eligible_of = {op.operation_id: op.eligible(p.machines) for op in ops}
            arcs = []
            for op_i in ops:
                oi = op_i.operation_id
                fam_i = p.get_family(oi)
                b_0_i = model.NewBoolVar(f"first_{oi}")
                first_vars[oi] = b_0_i
                arcs.append((0, node[oi], b_0_i))
                b_i_0 = model.NewBoolVar(f"last_{oi}")
                last_vars[oi] = b_i_0
                arcs.append((node[oi], 0, b_i_0))
                for m in eligible_of[oi]:
                    init_s = scaled_times[p.get_initial_setup(m, fam_i)]
                    route = model.NewBoolVar(f"route_{oi}_{m}")  # operation oi opens machine m's route
                    route_vars[oi, m] = route
                    model.AddBoolAnd([b_0_i, assigned[oi, m]]).OnlyEnforceIf(route)
                    model.AddBoolOr([b_0_i.Not(), assigned[oi, m].Not(), route])
                    if init_s > 0:
                        model.Add(job_start_vars[oi, m] >= init_s).OnlyEnforceIf(route)
                for op_j in ops:
                    oj = op_j.operation_id
                    if oi == oj:
                        continue
                    common = [m for m in eligible_of[oi] if m in eligible_of[oj]]
                    if not common:
                        continue
                    fam_j = p.get_family(oj)
                    b_i_j = model.NewBoolVar(f"succ_{oi}_{oj}")
                    succ_vars[oi, oj] = b_i_j
                    arcs.append((node[oi], node[oj], b_i_j))
                    # Same machine on a successor arc, as clauses over the assignment literals (#460):
                    # an enforced equality of machine-index variables made the peak address space
                    # follow S = sum_m k_m (k_m - 1) instead of the pair count.
                    for m in eligible_of[oi]:
                        if m in eligible_of[oj]:
                            model.AddBoolOr([b_i_j.Not(), assigned[oi, m].Not(), assigned[oj, m]])
                        else:
                            model.AddBoolOr([b_i_j.Not(), assigned[oi, m].Not()])
                    if p.is_machine_dependent_setup():
                        for m in common:
                            s_val = scaled_times[p.get_setup_time(m, fam_i, fam_j)]
                            model.Add(job_start_vars[oj, m] >= job_end_vars[oi, m] + s_val).OnlyEnforceIf(
                                [b_i_j, assigned[oi, m]])
                    else:
                        s_val = scaled_times[p.get_setup_time(common[0], fam_i, fam_j)]
                        model.Add(global_op_starts[oj] >= global_op_ends[oi] + s_val).OnlyEnforceIf(b_i_j)
            model.AddMultipleCircuit(arcs)
            for m in p.machines:
                opens = [route_vars[oid, m] for oid in node if (oid, m) in route_vars]
                if len(opens) > 1:
                    model.AddAtMostOne(opens)
            pre_shrink_extra_variables = len(ops)  # one machine-index variable per operation

        # Precedence constraints: op_start[succ] >= op_end[pred]
        for op in ops:
            for pred_id in op.predecessors:
                if pred_id in global_op_ends:
                    model.Add(global_op_starts[op.operation_id] >= global_op_ends[pred_id])

        # Job-level completion
        for j in p.jobs:
            j_end = model.NewIntVar(0, upper_bound, f"completion_{j}")
            job_ops = [op for op in ops if op.job_id == j]
            for op in job_ops:
                model.Add(j_end >= global_op_ends[op.operation_id])
            job_completion_vars[j] = j_end

        if eff_obj == "makespan":
            makespan_var = model.NewIntVar(0, upper_bound, "makespan")
            for j in p.jobs:
                model.Add(makespan_var >= job_completion_vars[j])
            model.Minimize(makespan_var)
        else:
            tardiness_terms = []
            zero_const = model.NewConstant(0)
            for j in p.jobs:
                d_j = scaled_times[p.due_dates[j]]
                diff_var = model.NewIntVar(-upper_bound, upper_bound, f"diff_{j}")
                diff_vars[j] = diff_var
                model.Add(diff_var == job_completion_vars[j] - d_j)
                t_var = model.NewIntVar(0, upper_bound, f"tardiness_{j}")
                model.AddMaxEquality(t_var, [diff_var, zero_const])
                tardiness_terms.append(scaled_weights[j] * t_var)
                tardiness_vars[j] = t_var
                if eff_obj == "min_tardy_jobs":
                    # Integer time: late_j <=> C_j > d_j <=> C_j >= d_j + 1.
                    late = model.NewBoolVar(f"late_{j}")
                    model.Add(job_completion_vars[j] <= d_j).OnlyEnforceIf(late.Not())
                    model.Add(job_completion_vars[j] >= d_j + 1).OnlyEnforceIf(late)
                    late_vars[j] = late
            if eff_obj == "min_tardy_jobs":
                model.Minimize(sum(late_vars.values()))
            else:
                model.Minimize(sum(tardiness_terms))

        # Warm start (#430): the better EDD/SPT plan becomes a complete solution hint, so the first
        # incumbent is never worse than the dispatching rules. Single-worker search otherwise starts
        # from a plan where every job is late and improves one job at a time. The hint must cover
        # every variable: CP-SAT does not complete a partial hint on large setup models in time.
        if not warm_start_raw:
            pass
        else:
            plan: Optional[Dict[str, Any]]
            if p.has_multi_operations():
                plan, rule_errors = _multi_op_warm_plan(
                    p, ops, eff_obj, time_scale, weight_scale, scaled_times, scaled_release,
                    scaled_durations, scaled_weights)
            else:
                single, rule_errors = _best_dispatching_plan(p, eff_obj)
                plan = None
                if single is not None:
                    sequences_s: Dict[str, List[str]] = {m: [] for m in p.machines}
                    for sj in single.scheduled_jobs:  # dispatch order is the per-machine sequence
                        sequences_s[sj.machine_id].append(sj.job_id)
                    start_s: Dict[str, int] = {}
                    end_s: Dict[str, int] = {}
                    for m in p.machines:
                        clock = 0
                        prev = None
                        for j in sequences_s[m]:
                            setup_scaled = 0
                            if p.has_setup_times():  # scaled_times holds setup values only for setup problems
                                fam = p.get_family(j)
                                setup = p.get_initial_setup(m, fam) if prev is None else p.get_setup_time(m, p.get_family(prev), fam)
                                setup_scaled = scaled_times[setup]
                            # Recomputed in scaled integers: no float rounding between the plan and the model.
                            start_s[j] = max(clock + setup_scaled, scaled_release[j])
                            clock = end_s[j] = start_s[j] + scaled_durations[j][m]
                            prev = j
                    plan = {
                        "rule": single.metadata["rule"], "objective_value": single.reported_objective,
                        "sequences": sequences_s, "chosen": {sj.job_id: sj.machine_id for sj in single.scheduled_jobs},
                        "start": start_s, "end": end_s, "completion": dict(end_s),
                    }
            if plan is None:
                warm_start_info = {"status": "NOT_APPLIED", "reason": "NO_DISPATCHING_PLAN", "rule_errors": rule_errors}
            else:
                hint: Dict[int, Tuple[Any, int]] = {}

                def put(var: Any, value: int) -> None:
                    hint[var.Index()] = (var, int(value))

                sequences = plan["sequences"]
                chosen = plan["chosen"]
                completion = plan["completion"]
                for o, m in chosen.items():
                    put(job_start_vars[o, m], plan["start"][o])
                    put(job_end_vars[o, m], plan["end"][o])
                    put(global_op_starts[o], plan["start"][o])
                    put(global_op_ends[o], plan["end"][o])
                for j, value in completion.items():
                    put(job_completion_vars[j], value)
                for (o, m), var in assigned.items():
                    put(var, 1 if chosen[o] == m else 0)
                    if chosen[o] != m:  # optional interval that is not used: any in-domain value
                        put(job_start_vars[o, m], scaled_release[o])
                        put(job_end_vars[o, m], scaled_release[o] + scaled_durations[o][m])
                for o, var in first_vars.items():
                    put(var, 1 if sequences[chosen[o]][0] == o else 0)
                for o, var in last_vars.items():
                    put(var, 1 if sequences[chosen[o]][-1] == o else 0)
                for (o, m), var in route_vars.items():
                    put(var, 1 if chosen[o] == m and sequences[m][0] == o else 0)
                follows = {(a, b) for m in p.machines for a, b in zip(sequences[m], sequences[m][1:])}
                for key, var in succ_vars.items():
                    put(var, 1 if key in follows else 0)
                if makespan_var is not None:
                    put(makespan_var, max(completion.values()))
                if zero_const is not None:
                    put(zero_const, 0)
                for j, var in diff_vars.items():
                    late_by = completion[j] - scaled_times[p.due_dates[j]]
                    put(var, late_by)
                    put(tardiness_vars[j], max(0, late_by))
                    if j in late_vars:
                        put(late_vars[j], 1 if late_by > 0 else 0)
                for var, value in hint.values():
                    model.AddHint(var, value)
                complete_hint_vars = [var for var, _ in hint.values()]
                warm_hint_values = {var.Index(): value for var, value in hint.values()}
                warm_start_info = {
                    "status": "APPLIED",
                    "rule": plan["rule"],
                    "objective_value": plan["objective_value"],
                    "hinted_variables": len(hint),
                    "model_variables": len(model.Proto().variables),
                    "rule_errors": rule_errors,
                }

    def new_solver(limit: float) -> Any:
        s = cp_model.CpSolver()
        s.parameters.max_time_in_seconds = limit
        s.parameters.random_seed = seed
        s.parameters.num_workers = num_workers
        return s

    solution_source = "CP_SAT_SEARCH"
    fallback_reason: Optional[str] = None
    size_check: Optional[Dict[str, Any]] = None
    if warm_hint_values:
        limit_mib = _address_space_limit_mib()
        size_check = cp_sat_model_size_check(
            len(model.Proto().variables) + pre_shrink_extra_variables, p.machine_calendars is not None,
            num_workers, limit_mib)
        if pre_shrink_extra_variables:
            size_check["model_variables"] = len(model.Proto().variables)
            size_check["pre_shrink_variables"] = len(model.Proto().variables) + pre_shrink_extra_variables
        if (not size_check["exceeds"] and num_workers > 1 and p.has_multi_operations()
                and p.has_setup_times()):
            # #475: the first check under-charges extra workers in this class. When the multi-worker
            # estimate exceeds the budget, CP-SAT runs with one worker, whose first-check estimate
            # (at most the one that just passed) covered every measured single-worker peak.
            multi = cp_sat_route_setup_multi_worker_check(
                len(model.Proto().variables) + pre_shrink_extra_variables, p.machine_calendars is not None,
                num_workers, limit_mib)
            size_check["route_setup_multi_worker"] = multi
            if multi["exceeds"]:
                size_check["worker_downgrade"] = {"requested": num_workers, "used": 1}
                num_workers = 1
        if size_check["exceeds"] and p.has_multi_operations() and p.has_setup_times():
            # #460: route + setup models get a second, single-worker check. When it fits, CP-SAT runs
            # with one worker (a second worker about doubles the peak address space in this class);
            # otherwise the guard keeps returning the validated warm-start plan.
            pairs = shared_machine_pair_count([op.eligible(p.machines) for op in ops])
            single = cp_sat_route_setup_single_worker_check(pairs, p.machine_calendars is not None, limit_mib)
            # #463: outside the measured region the estimate is not trusted; the plan is returned.
            single["outside_calibrated_region"] = route_setup_calibrated_region(
                len(ops), len(p.machines), pairs, len(model.Proto().variables), p.machine_calendars is not None,
                p.is_machine_dependent_setup())
            size_check["route_setup_single_worker"] = single
            if single["outside_calibrated_region"] is None and not single["exceeds"]:
                size_check["exceeds"] = False
                if num_workers > 1:
                    size_check["worker_downgrade"] = {"requested": num_workers, "used": 1}
                num_workers = 1
    solver = new_solver(time_limit)
    t0 = time.perf_counter()
    try:
        if size_check is not None and size_check["exceeds"]:
            status, fallback_reason = cp_model.UNKNOWN, "MODEL_SIZE_LIMIT"
        else:
            status = solver.Solve(model)
    except MemoryError:
        if not warm_hint_values:
            raise
        status, fallback_reason = cp_model.UNKNOWN, "CP_SAT_MEMORY_ERROR"
    if status == cp_model.UNKNOWN and warm_hint_values:
        # Fallback (#430): CP-SAT returned no solution within its limits (large calendar or route
        # models can spend the budget in presolve), so the validated warm-start plan is returned.
        # It is no worse than the better dispatching rule; it carries no bound and no proof.
        fallback_reason = fallback_reason or "CP_SAT_NO_SOLUTION_IN_TIME_LIMIT"
        solver = _HintSolution(warm_hint_values, makespan_var)
        status = cp_model.FEASIBLE
        solution_source = "WARM_START_PLAN"
    primary_bound_raw = (solver.BestObjectiveBound()
                         if status in (cp_model.OPTIMAL, cp_model.FEASIBLE) and solution_source == "CP_SAT_SEARCH"
                         else None)
    tie_breaker_status = None
    if solution_source == "WARM_START_PLAN":
        tie_breaker_status = "NOT_RUN_NO_CP_SAT_SOLUTION" if eff_obj == "min_tardy_jobs" else None
    elif eff_obj == "min_tardy_jobs" and status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        # Stage 2 (tie-breaker): keep the tardy count at most the stage-1 value and minimize total
        # tardiness within the remaining time budget. The stage-1 status and bound stay the proof basis.
        stage1_count = int(round(solver.ObjectiveValue()))
        remaining = time_limit - (time.perf_counter() - t0)
        if remaining > 0.05:
            hint_vars = complete_hint_vars or (
                list(assigned.values()) + list(job_start_vars.values()) + list(job_end_vars.values())
                + list(job_completion_vars.values()) + list(late_vars.values()) + list(tardiness_vars.values()))
            model.ClearHints()  # the dispatching warm start (#430) must not collide with these hints
            for v in hint_vars:
                model.AddHint(v, solver.Value(v))
            model.Add(sum(late_vars.values()) <= stage1_count)
            model.Minimize(sum(tardiness_vars.values()))
            stage2 = new_solver(remaining)
            status2 = stage2.Solve(model)
            if status2 in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                solver = stage2
                tie_breaker_status = "PROVEN_OPTIMAL" if status2 == cp_model.OPTIMAL else "FEASIBLE"
            else:
                tie_breaker_status = "NOT_IMPROVED_TIME_LIMIT"
        else:
            tie_breaker_status = "NOT_RUN_TIME_LIMIT"
    wall_clock = time.perf_counter() - t0

    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        scheduled_jobs: List[ScheduledJob] = []
        for op in ops:
            chosen_m = None
            for m in op.eligible(p.machines):
                if (op.operation_id, m) in assigned and solver.Value(assigned[op.operation_id, m]) == 1:
                    chosen_m = m
                    break
            if chosen_m is None:
                raise SolverExecutionError(f"Internal solver error: operation {op.operation_id!r} was not assigned to any machine")
            raw_start = solver.Value(job_start_vars[op.operation_id, chosen_m])
            raw_end = solver.Value(job_end_vars[op.operation_id, chosen_m])
            if p.machine_calendars is not None:
                start_val = int(raw_start)
                end_val = int(raw_end)
            else:
                start_val = float(raw_start) / time_scale
                end_val = float(raw_end) / time_scale
            scheduled_jobs.append(ScheduledJob(
                job_id=op.job_id,
                machine_id=chosen_m,
                start_time=start_val,
                completion_time=end_val,
                operation_id=op.operation_id if p.has_multi_operations() else None,
            ))

        scheduled_jobs.sort(key=lambda x: (x.start_time, x.completion_time, x.machine_id, x.job_id, x.operation_id or ""))

        if p.has_setup_times():
            m_jobs: Dict[str, List[ScheduledJob]] = {m: [] for m in p.machines}
            for sj in scheduled_jobs:
                m_jobs[sj.machine_id].append(sj)
            new_scheduled_jobs = []
            for m in p.machines:
                jobs_on_m = sorted(m_jobs[m], key=lambda x: (x.start_time, x.completion_time))
                for idx, sj in enumerate(jobs_on_m):
                    op_or_j = sj.operation_id if sj.operation_id is not None else sj.job_id
                    fam = p.get_family(op_or_j)
                    if idx == 0:
                        s_time = p.get_initial_setup(m, fam)
                    else:
                        prev_sj = jobs_on_m[idx - 1]
                        prev_op_or_j = prev_sj.operation_id if prev_sj.operation_id is not None else prev_sj.job_id
                        prev_fam = p.get_family(prev_op_or_j)
                        s_time = p.get_setup_time(m, prev_fam, fam)
                    new_scheduled_jobs.append(ScheduledJob(
                        job_id=sj.job_id,
                        machine_id=sj.machine_id,
                        start_time=sj.start_time,
                        completion_time=sj.completion_time,
                        operation_id=sj.operation_id,
                        setup_time=s_time,
                    ))
            scheduled_jobs = new_scheduled_jobs
            scheduled_jobs.sort(key=lambda x: (x.start_time, x.completion_time, x.machine_id, x.job_id, x.operation_id or ""))
        makespan_val = max((x.completion_time for x in scheduled_jobs), default=0.0)
        # The tardy-job count is unitless; the time-based objectives are scaled back to input units.
        total_divisor = 1 if eff_obj == "min_tardy_jobs" else time_scale * weight_scale

        job_completions: Dict[str, float] = {}
        for j in p.jobs:
            j_ends = [x.completion_time for x in scheduled_jobs if x.job_id == j]
            if j_ends:
                job_completions[j] = max(j_ends)

        if eff_obj == "makespan":
            # Read from the schedule, like the other objectives: the model only bounds the makespan
            # variable from below (makespan >= job completion >= operation ends), so a time-limited
            # FEASIBLE solution can leave it above the latest completion.
            reported_makespan = int(makespan_val) if p.machine_calendars is not None else makespan_val
            reported_objective = reported_makespan
        elif eff_obj == "min_total_tardiness":
            calc_tard = sum(max(0 if p.machine_calendars is not None else 0.0, job_completions.get(j, 0.0) - p.due_dates[j]) for j in p.jobs if p.due_dates and j in p.due_dates)
            reported_makespan = makespan_val
            reported_objective = int(calc_tard) if p.machine_calendars is not None else float(calc_tard)
        elif eff_obj == "min_tardy_jobs":
            zero = 0 if p.machine_calendars is not None else 0.0
            job_tard = {j: max(zero, job_completions.get(j, 0.0) - p.due_dates[j]) for j in p.jobs}
            reported_makespan = makespan_val
            reported_objective = sum(1 for t in job_tard.values() if t > 0)
            tie_breaker_value = int(sum(job_tard.values())) if p.machine_calendars is not None else float(sum(job_tard.values()))
        else:
            calc_wt = sum(p.priority_weight(j) * max(0 if p.machine_calendars is not None else 0.0, job_completions.get(j, 0.0) - p.due_dates[j]) for j in p.jobs if p.due_dates and j in p.due_dates)
            reported_makespan = makespan_val
            reported_objective = int(calc_wt) if p.machine_calendars is not None else float(calc_wt)

        # For min_tardy_jobs the bound is the stage-1 (tardy count) bound, never the tie-breaker's.
        raw_bound = primary_bound_raw
        best_bound = float(raw_bound) / total_divisor if raw_bound is not None else None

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
            "warm_start": warm_start_info,
            "solution_source": solution_source,
        }
        if fallback_reason is not None:
            metadata["warm_start_fallback_reason"] = fallback_reason
        if size_check is not None:
            metadata["model_size_check"] = size_check
        if eff_obj == "min_tardy_jobs":
            metadata.update({
                "lexicographic_objectives": ["tardy_jobs_count", TARDY_JOBS_TIE_BREAKER],
                "primary_objective_status": "PROVEN_OPTIMAL" if is_optimal else "FEASIBLE",
                "tie_breaker_objective": TARDY_JOBS_TIE_BREAKER,
                "tie_breaker_value": tie_breaker_value,
                "tie_breaker_status": tie_breaker_status,
                **tardy_jobs_optimality_scope(is_optimal, is_optimal and tie_breaker_status == "PROVEN_OPTIMAL"),
            })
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
    seen_ops = set()
    is_multi_op = hasattr(problem, "has_multi_operations") and problem.has_multi_operations()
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
        op_id = data.get("operation_id") or data.get("operation")

        if not isinstance(m, str) or not m.strip():
            raise SolutionValidationError(f"Invalid machine_id at index {idx}: {m!r}")
        if not isinstance(j, str) or not j.strip():
            raise SolutionValidationError(f"Invalid job_id at index {idx}: {j!r}")

        if is_multi_op and op_id:
            if op_id in seen_ops:
                raise SolutionValidationError(f"Duplicate operation {op_id!r} in scheduling solution")
            seen_ops.add(op_id)
        else:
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
        machine_intervals[m].append((start_f, finish_f, op_id if (is_multi_op and op_id) else j))

        row_dict = {
            "machine_id": m,
            "job_id": j,
            "start_time": start_f,
            "completion_time": finish_f,
            "duration": duration_f,
            "time_unit": row_unit,
            "status": status,
        }
        if op_id is not None:
            row_dict["operation_id"] = op_id
        normalized_rows.append(row_dict)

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
                    operation_id=r.get("operation_id"),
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
