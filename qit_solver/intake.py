"""Deterministic structured intake before the canonical QIT validation boundary."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from qit_solver.exceptions import ProblemValidationError
from qit_solver.model import ResourceAllocationProblem
from qit_solver.scheduling import SchedulingProblem, is_calendar_intent_key

RA = "constrained_resource_allocation"
SCHEDULING = "parallel_machine_scheduling"
RA_FIELDS = {"tasks": "tasks", "items": "tasks", "resources": "resources",
             "capacities": "capacities", "resource_limits": "capacities",
             "cost_matrix": "cost_matrix", "costs": "cost_matrix",
             "task_eligibility": "task_eligibility", "eligible_resources": "task_eligibility",
             "drop_enabled": "drop_enabled", "allow_unassigned": "drop_enabled",
             "drop_penalties": "drop_penalties", "unassigned_penalty": "drop_penalties",
             "drop_option": "drop_option",
             "required_skills": "required_skills", "task_skills": "required_skills",
             "available_skills": "available_skills", "resource_skills": "available_skills",
             "skills": "available_skills",
             "task_workload": "task_workload", "task_workloads": "task_workload",
             "workload": "task_workload", "workloads": "task_workload",
             "min_workload": "min_workload", "min_workloads": "min_workload",
             "resource_min_workload": "min_workload", "resource_min_workloads": "min_workload",
             "max_workload": "max_workload", "max_workloads": "max_workload",
             "resource_max_workload": "max_workload", "resource_max_workloads": "max_workload",
             "metadata": "metadata"}
SCHED_FIELDS = {"jobs": "jobs", "machines": "machines",
                "workers": "machines", "processing_times": "processing_times",
                "durations": "processing_times", "job_eligibility": "job_eligibility",
                "eligible_machines": "job_eligibility", "release_times": "release_times",
                "available_from": "release_times", "due_dates": "due_dates",
                "deadlines": "due_dates", "priority_weights": "priority_weights",
                "weights": "priority_weights", "tardiness_weights": "priority_weights",
                "job_weights": "priority_weights",
                "operations": "operations",
                "dependencies": "dependencies", "precedences": "dependencies",
                "routes": "routes", "job_routes": "routes",
                "machine_calendars": "machine_calendars",
                "horizon": "horizon", "time_unit": "time_unit",
                "setup_times": "setup_times", "changeover_times": "setup_times", "setup_matrix": "setup_times",
                "setup_families": "setup_families", "job_families": "setup_families", "families": "setup_families",
                "initial_setup_times": "initial_setup_times", "initial_setup": "initial_setup_times"}
RA_EVIDENCE = set(RA_FIELDS) - {"resources", "metadata"}
SCHED_EVIDENCE = set(SCHED_FIELDS) - {"machines"}
OBJECTIVES = {
    RA: {"total_cost": "total_cost", "min_total_cost": "total_cost", "minimize_total_cost": "total_cost"},
    SCHEDULING: {
        "makespan": "makespan", "min_makespan": "makespan", "minimize_makespan": "makespan",
        "min_total_tardiness": "min_total_tardiness", "total_tardiness": "min_total_tardiness",
        "minimize_total_tardiness": "min_total_tardiness", "tardiness": "min_total_tardiness",
        "min_weighted_tardiness": "min_weighted_tardiness", "weighted_tardiness": "min_weighted_tardiness",
        "minimize_weighted_tardiness": "min_weighted_tardiness",
        "min_tardy_jobs": "min_tardy_jobs", "tardy_jobs": "min_tardy_jobs", "min_late_jobs": "min_tardy_jobs",
        "minimize_tardy_jobs": "min_tardy_jobs",
    },
}
FAMILY_ALIASES = {RA: RA, "resource_allocation": RA, SCHEDULING: SCHEDULING,
                  "scheduling": SCHEDULING}
REQUIRED = {RA: ("problem_id", "tasks", "resources", "capacities", "cost_matrix"),
            SCHEDULING: ("problem_id", "jobs", "machines")}


def _json_safe(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return value


def _same_value(left: Any, right: Any) -> bool:
    """Compare alias values without treating bool as the numeric value 0 or 1."""
    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is type(right) and left == right
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(_same_value(left[k], right[k]) for k in left)
    if isinstance(left, (list, tuple)) and isinstance(right, (list, tuple)):
        return len(left) == len(right) and all(_same_value(a, b) for a, b in zip(left, right))
    return left == right


@dataclass
class IntakeResult:
    status: str
    classification: str
    problem_id: Any = None
    objective: str | None = None
    classification_reasons: list[str] = field(default_factory=list)
    field_mappings: list[dict[str, str]] = field(default_factory=list)
    missing_fields: list[str] = field(default_factory=list)
    unconsumed_fields: list[str] = field(default_factory=list)
    warnings: list[dict[str, str]] = field(default_factory=list)
    normalized_input: dict[str, Any] | None = None
    canonical_problem: ResourceAllocationProblem | SchedulingProblem | None = None

    def to_dict(self) -> dict[str, Any]:
        return _json_safe({
            "status": self.status, "classification": self.classification,
            "problem_id": self.problem_id, "objective": self.objective,
            "classification_reasons": self.classification_reasons,
            "field_mappings": self.field_mappings, "missing_fields": self.missing_fields,
            "unconsumed_fields": self.unconsumed_fields, "warnings": self.warnings,
            "normalized_input": self.normalized_input,
            "canonical_problem": self.canonical_problem.to_dict() if self.canonical_problem else None,
        })


class IntakeError(ProblemValidationError):
    def __init__(self, result: IntakeResult):
        self.result = result
        super().__init__(f"Intake {result.status}: {'; '.join(result.classification_reasons)}")


def intake(data: Any, *, strict: bool = False) -> IntakeResult:
    """Classify and model structured input. This function never calls a solver."""
    r = IntakeResult(status="INVALID", classification="UNSUPPORTED")
    if not isinstance(data, dict):
        r.classification_reasons.append("Input must be a dictionary")
        return r
    if not data:
        r.status = "NEEDS_CLARIFICATION"
        r.classification_reasons.append("No family evidence supplied")
        r.missing_fields.extend(["problem_kind", "objective", "problem_id"])
        return r

    r.problem_id = data.get("problem_id")
    declarations = [(key, data[key]) for key in ("problem_kind", "problem_type") if key in data]
    declared = [FAMILY_ALIASES.get(value) if isinstance(value, str) else None for _, value in declarations]
    if declarations and any(value is None for value in declared):
        r.status = "UNSUPPORTED"
        r.classification_reasons.append("Unsupported declared problem family")
        return r
    if len(set(declared)) > 1:
        r.classification = "AMBIGUOUS"
        r.classification_reasons.append("problem_kind and problem_type disagree")
        return r

    keys = set(data)
    unknown_calendar = sorted(key for key in keys if is_calendar_intent_key(key) and key != 'machine_calendars')
    if unknown_calendar:
        r.status = "INVALID"
        r.classification_reasons.append("Unknown calendar field(s): " + ", ".join(unknown_calendar))
        return r
    ra = sorted(keys & RA_EVIDENCE)
    sched = sorted(keys & SCHED_EVIDENCE)
    if declared:
        family = declared[0]
        r.classification = family
        r.classification_reasons.append(f"Explicit {declarations[0][0]} selects {family}")
        opposite = sched if family == RA else ra
        if opposite:
            r.status = "INVALID"
            r.classification_reasons.append(f"Contradictory other-family fields: {', '.join(opposite)}")
            return r
    elif ra and sched:
        r.status, r.classification = "AMBIGUOUS", "AMBIGUOUS"
        r.classification_reasons.append(f"Resource allocation evidence: {', '.join(ra)}")
        r.classification_reasons.append(f"Scheduling evidence: {', '.join(sched)}")
        return r
    elif ra or sched:
        family = RA if ra else SCHEDULING
        r.classification = family
    else:
        objective = data.get("objective")
        matches = [family for family, aliases in OBJECTIVES.items() if isinstance(objective, str) and objective in aliases]
        if matches:
            family = matches[0]
            r.classification = family
        else:
            r.status = "UNSUPPORTED" if objective is not None else "NEEDS_CLARIFICATION"
            r.classification_reasons.append("No supported family structure or objective identifies the input")
            return r

    fields = RA_FIELDS if family == RA else SCHED_FIELDS
    if family == RA and keys & {"machine_calendars", "horizon", "time_unit"}:
        r.status = "INVALID"
        r.classification_reasons.append("Scheduling calendar fields are unsupported for resource allocation")
        return r
    for key in sorted(keys & (set(fields) | {"objective"})):
        if key == "objective":
            r.classification_reasons.append(f"objective {data[key]!r} supplied")
        else:
            target = fields[key]
            r.classification_reasons.append(f"{key} field {'maps to ' + target if key != target else 'present'}")
    aliases = OBJECTIVES[family]
    raw_objective = data.get("objective")
    canonical_passthrough = data.get("problem_type") == family and not (keys & (set(fields) - set(fields.values())))
    if raw_objective is None and canonical_passthrough:
        r.objective = "total_cost" if family == RA else "makespan"
        r.classification_reasons.append("Canonical problem_type fixes the family objective")
    elif isinstance(raw_objective, str) and raw_objective in aliases:
        r.objective = aliases[raw_objective]
    elif raw_objective is None:
        r.missing_fields.append("objective")
    else:
        r.status = "UNSUPPORTED"
        r.classification_reasons.append(f"Unsupported objective {raw_objective!r} for {family}")
        return r

    normalized: dict[str, Any] = {"problem_type": family}
    if "problem_id" in data:
        normalized["problem_id"] = data["problem_id"]

    if family == SCHEDULING and "operations" in data:
        raw_ops = data["operations"]
        if isinstance(raw_ops, list) and all(isinstance(x, str) for x in raw_ops):
            if "jobs" in data:
                if _same_value(data["jobs"], raw_ops):
                    normalized["jobs"] = data["jobs"]
                    r.field_mappings.append({"from": "operations", "to": "jobs"})
                else:
                    r.status = "INVALID"
                    r.classification_reasons.append("Conflicting values for jobs: operations disagrees")
                    return r
            else:
                normalized["jobs"] = raw_ops
                r.field_mappings.append({"from": "operations", "to": "jobs"})

    for key, target in fields.items():
        if key not in data:
            continue
        if family == SCHEDULING and key == "operations" and isinstance(data["operations"], list) and all(isinstance(x, str) for x in data["operations"]):
            continue
        if target in normalized:
            if not _same_value(normalized[target], data[key]):
                r.status = "INVALID"
                r.classification_reasons.append(f"Conflicting values for {target}: {key} disagrees")
                return r
        else:
            normalized[target] = data[key]
        if key != target:
            r.field_mappings.append({"from": key, "to": target})

    if family == SCHEDULING and "processing_times" not in normalized:
        if "operations" not in normalized:
            r.missing_fields.append("processing_times")
        else:
            normalized["processing_times"] = {j: {} for j in normalized.get("jobs", [])}

    r.unconsumed_fields = sorted(keys - set(fields) - {"problem_id", "problem_type", "problem_kind", "objective"})
    r.warnings = [{"code": "UNCONSUMED_FIELD", "field": key} for key in r.unconsumed_fields]
    r.normalized_input = normalized
    if strict and r.unconsumed_fields:
        r.status = "INVALID"
        r.classification_reasons.append("Strict mode rejects unconsumed fields")
        return r
    r.missing_fields.extend(name for name in REQUIRED[family] if name not in normalized)
    if r.missing_fields:
        r.status = "NEEDS_CLARIFICATION"
        return r
    try:
        if family == RA:
            canonical = ResourceAllocationProblem(
                problem_id=normalized["problem_id"], problem_type=family,
                tasks=normalized["tasks"], resources=normalized["resources"],
                capacities=normalized["capacities"], cost_matrix=normalized["cost_matrix"],
                drop_enabled=normalized.get("drop_enabled", True),
                drop_option=normalized.get("drop_option", "DROP"),
                drop_penalties=normalized.get("drop_penalties"),
                task_eligibility=normalized.get("task_eligibility"),
                required_skills=normalized.get("required_skills"),
                available_skills=normalized.get("available_skills"),
                task_workload=normalized.get("task_workload"),
                min_workload=normalized.get("min_workload"),
                max_workload=normalized.get("max_workload"),
                metadata=normalized.get("metadata"))
        else:
            from qit_solver.scheduling import parse_scheduling_dict
            canonical = parse_scheduling_dict(normalized)
    except (ProblemValidationError, TypeError, ValueError, KeyError) as exc:
        r.status = "INVALID"
        r.classification_reasons.append(f"Canonical validation failed: {exc}")
        return r
    r.canonical_problem = canonical
    r.status = "READY"
    return r


def _calendar_or_none(normalized: dict[str, Any]):
    if "machine_calendars" in normalized:
        raise ProblemValidationError("machine_calendars cannot be null")
    return None


def solve_intake(data: Any, *, strict: bool = False, **solve_options: Any):
    """Run the existing solving layer only after successful canonical modeling."""
    result = intake(data, strict=strict)
    if result.status != "READY":
        raise IntakeError(result)
    from qit_solver.service import solve
    return solve(result.canonical_problem, **solve_options)
