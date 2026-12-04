"""Deterministic dispatching-rule baselines (EDD, SPT) for parallel-machine scheduling.

These rules are comparison baselines for the business-value measurement in issue #380, used when a
company has no actual plan to compare against. They are heuristics: they make no optimality claim and
always report proof status ``NONE``.

Algorithm (static priority list scheduling):

1. Sort jobs once by the rule's priority key; ties are broken by ``job_id``.
   - ``EDD``: earliest due date first. Every job must have a due date (fail-closed).
   - ``SPT``: shortest processing time first. On unrelated machines the key is the job's shortest
     processing time over its eligible machines.
2. Take jobs in that order and append each one to the eligible machine where it would complete
   earliest, after that machine's previous job. Ties: earlier start, then ``machine_id``.

Honoured constraints: ``job_eligibility``, release times, machine calendars and maintenance
(the setup and the operation are placed together inside one maintenance-free window), and
sequence-dependent and initial setup times. Multi-operation routes are not supported and are
rejected before any plan is built. When a job fits on no machine the rule fails with
``DISPATCHING_NO_SCHEDULE``; this is not a proof that the problem is infeasible.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from qit_solver.exceptions import ProblemValidationError, SolverExecutionError
from qit_solver.optimality import NO_PROOF
from qit_solver.scheduling import (
    DUE_DATE_OBJECTIVES,
    SUPPORTED_SCHEDULING_OBJECTIVES,
    TARDY_JOBS_TIE_BREAKER,
    ScheduledJob,
    SchedulingCandidate,
    SchedulingProblem,
    _place,
    _windows,
    normalize_scheduling_objective,
    tardy_jobs_optimality_scope,
)

DISPATCHING_RULES: Tuple[str, ...] = ("EDD", "SPT")
DISPATCHING_SOLVER_IDS: Dict[str, str] = {"EDD": "dispatching_edd", "SPT": "dispatching_spt"}
DISPATCHING_METHOD = "static_priority_list_scheduling_earliest_completion_machine"
PRIORITY_KEYS: Dict[str, str] = {
    "EDD": "due_date, job_id",
    "SPT": "min_processing_time_over_eligible_machines, job_id",
}


def normalize_dispatching_rule(rule: Any) -> str:
    cleaned = str(rule or "").strip().upper()
    if cleaned not in DISPATCHING_RULES:
        raise SolverExecutionError(f"Unsupported dispatching rule: {rule!r}; supported: {list(DISPATCHING_RULES)}")
    return cleaned


def _missing_due_dates(p: SchedulingProblem) -> List[str]:
    return sorted(set(p.jobs) - set(p.due_dates or {}))


def dispatch_order(p: SchedulingProblem, rule: str) -> List[str]:
    """Job order the rule dispatches in; deterministic, ties broken by job_id."""
    eff_rule = normalize_dispatching_rule(rule)
    if eff_rule == "EDD":
        missing = _missing_due_dates(p)
        if missing:
            raise ProblemValidationError(f"EDD dispatching requires due dates for all jobs; missing: {missing}")
        return sorted(p.jobs, key=lambda j: (p.due_dates[j], j))
    return sorted(p.jobs, key=lambda j: (min(p.processing_times[j][m] for m in p.eligible(j)), j))


def _schedule_metrics(p: SchedulingProblem, schedule: List[ScheduledJob]) -> Dict[str, Any]:
    zero = 0 if p.machine_calendars is not None else 0.0
    metrics: Dict[str, Any] = {
        "makespan": max(x.completion_time for x in schedule),
        "total_tardiness": None,
        "weighted_tardiness": None,
        "tardy_jobs_count": None,
    }
    if p.due_dates is not None and not _missing_due_dates(p):
        tardiness = {x.job_id: max(zero, x.completion_time - p.due_dates[x.job_id]) for x in schedule}
        metrics["total_tardiness"] = sum(tardiness.values(), zero)
        metrics["weighted_tardiness"] = sum((p.priority_weight(j) * t for j, t in tardiness.items()), zero)
        metrics["tardy_jobs_count"] = sum(1 for t in tardiness.values() if t > 0)
    return metrics


def solve_scheduling_dispatching(
    p: SchedulingProblem,
    rule: str,
    objective: str = "makespan",
) -> SchedulingCandidate:
    """Build one schedule with the EDD or SPT dispatching rule and report it under ``objective``.

    The schedule does not depend on ``objective``; the objective only selects the reported value.
    The candidate is meant to be checked with ``validate_scheduling_candidate``.
    """
    eff_rule = normalize_dispatching_rule(rule)
    eff_obj = normalize_scheduling_objective(objective)
    if eff_obj not in SUPPORTED_SCHEDULING_OBJECTIVES:
        raise SolverExecutionError(f"Unsupported scheduling objective: {objective!r}")
    if eff_obj in DUE_DATE_OBJECTIVES and _missing_due_dates(p):
        raise ProblemValidationError(
            f"Scheduling tardiness objective requires due dates for all jobs; missing: {_missing_due_dates(p)}"
        )
    if p.has_multi_operations():
        raise SolverExecutionError(
            "UNSUPPORTED_MULTI_OPERATION: dispatching rules schedule single-operation jobs only; "
            "multi-operation routes are not supported"
        )

    order = dispatch_order(p, eff_rule)
    calendar = p.machine_calendars is not None
    windows = {m: _windows(p.machine_calendars[m]) for m in p.machines} if calendar else None
    budget = [0]
    available: Dict[str, Any] = {m: (0 if calendar else 0.0) for m in p.machines}
    last_family: Dict[str, Optional[str]] = {m: None for m in p.machines}
    schedule: List[ScheduledJob] = []
    evaluations = 0

    for j in order:
        family = p.get_family(j)
        release = p.release(j)
        choices = []
        for m in sorted(p.eligible(j)):
            if last_family[m] is None:
                setup = p.get_initial_setup(m, family)
            else:
                setup = p.get_setup_time(m, last_family[m], family)
            duration = p.processing_times[j][m]
            if calendar:
                setup, duration = int(setup), int(duration)
                # The setup and the operation share one window, and the operation starts no earlier
                # than the release time: block start >= max(machine free time, release - setup).
                placement = _place(windows[m], max(available[m], release - setup, 0), setup + duration, budget)
                if placement is None:
                    continue
                block_start, end = placement
                start = block_start + setup
            else:
                start = max(available[m] + setup, release)
                end = start + duration
            evaluations += 1
            choices.append((end, start, m, setup))
        if not choices:
            raise SolverExecutionError(
                f"DISPATCHING_NO_SCHEDULE: {eff_rule} could not place job {j!r} on any eligible machine; "
                "this is not a proof of infeasibility"
            )
        end, start, m, setup = min(choices)
        schedule.append(ScheduledJob(j, m, start, end, setup_time=setup if p.has_setup_times() else None))
        available[m] = end
        last_family[m] = family

    metrics = _schedule_metrics(p, schedule)
    reported = {
        "makespan": metrics["makespan"],
        "min_total_tardiness": metrics["total_tardiness"],
        "min_weighted_tardiness": metrics["weighted_tardiness"],
        "min_tardy_jobs": metrics["tardy_jobs_count"],
    }[eff_obj]
    metadata: Dict[str, Any] = {
        "method": DISPATCHING_METHOD,
        "rule": eff_rule,
        "priority_key": PRIORITY_KEYS[eff_rule],
        "machine_choice": "earliest_completion, then earliest_start, then machine_id",
        "dispatch_order": list(order),
        "objective_name": eff_obj,
        "proof_status": NO_PROOF,
        "optimality_claim": False,
        "machine_evaluations": evaluations,
        **metrics,
    }
    if calendar:
        metadata["window_accesses"] = budget[0]
    if eff_obj == "min_tardy_jobs":
        metadata.update({
            "lexicographic_objectives": ["tardy_jobs_count", TARDY_JOBS_TIE_BREAKER],
            "tie_breaker_objective": TARDY_JOBS_TIE_BREAKER,
            "tie_breaker_value": metrics["total_tardiness"],
            "tie_breaker_status": "NOT_PROVEN",
            **tardy_jobs_optimality_scope(False, False),
        })
    return SchedulingCandidate(
        schedule,
        DISPATCHING_SOLVER_IDS[eff_rule],
        "SUCCESS",
        reported_makespan=metrics["makespan"],
        metadata=metadata,
        objective_name=eff_obj,
        reported_objective=reported,
    )


def solve_scheduling_edd(p: SchedulingProblem, objective: str = "makespan") -> SchedulingCandidate:
    return solve_scheduling_dispatching(p, "EDD", objective)


def solve_scheduling_spt(p: SchedulingProblem, objective: str = "makespan") -> SchedulingCandidate:
    return solve_scheduling_dispatching(p, "SPT", objective)
