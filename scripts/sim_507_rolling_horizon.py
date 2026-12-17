"""#507 realistic synthetic pilot (SP): event-driven rolling-horizon simulator.

Protocol: docs/reports/507_REALISTIC_SYNTHETIC_PILOT_PROTOCOL.md (§3.3 P11-P16, §4, §5.1, §9).

``simulate(stream, policy)`` replans at every shift start and at every breakdown start (P13). At a replan
instant ``t0`` it builds the QIT input with ``build_problem`` (clock shifted to 0; a running job and a
known repair become one ``maintenance`` interval of the machine calendar; the last family of the machine
becomes ``initial_setup_times``), calls the policy, checks the plan with ``validate_scheduling_candidate``
and applies it until the next replan instant. A job whose processing starts before the next replan
instant is frozen (P14). A breakdown interrupts the running job, which resumes on the same machine after
the repair with its remaining time (P11). At the end the realized schedule is checked again by an audit
that does not use the solver's validator (``audit_realized``).

Pure apart from the policy: no file is written; ``os.getloadavg`` is read for the replan record only.
Synthetic data only: no result of this simulator supports a claim about a real company.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from scripts.gen_507_synthetic_pilot import (
    PERIOD_MINUTES,
    PERIODS,
    SHIFT_MINUTES,
    WARMUP_PERIODS,
    ExogenousStream,
)

OBJECTIVE = "min_tardy_jobs"
TRIGGER_SHIFT = "SHIFT"
TRIGGER_BREAKDOWN = "BREAKDOWN"
STATUS_OK = "OK"
STATUS_EMPTY = "EMPTY"
STATUS_QIT_SOLVE_FAILURE = "QIT_SOLVE_FAILURE"


class PolicyFailure(RuntimeError):
    """The policy produced no plan (exception, memory, crash, timeout); ``reason`` says which."""

    def __init__(self, reason: str, info: Optional[Dict[str, Any]] = None):
        super().__init__(reason)
        self.reason = reason
        self.info = dict(info or {})


class ArmFailure(RuntimeError):
    """A baseline arm failed and has no fallback (§6: the history is excluded for that arm)."""


class AuditError(AssertionError):
    """The realized schedule broke an invariant of the simulation (§4, independent check)."""


# A policy maps a parsed SchedulingProblem to (candidate, info). ``info`` may carry solution_source,
# solver_status, warm_start, peak_rss_mib and rule; it is copied into the replan record.
Policy = Callable[[Any], Tuple[Any, Dict[str, Any]]]


@dataclass
class Realized:
    job_id: str
    machine: str
    setup: int
    start: int  # processing start
    pieces: List[Tuple[int, int]]  # processing pieces; more than one only after an interruption
    family: str

    @property
    def setup_start(self) -> int:
        return self.start - self.setup

    @property
    def completion(self) -> int:
        return self.pieces[-1][1]


@dataclass
class HistoryRecord:
    history_id: str
    arm: str
    horizon: int
    periods: int
    warmup: int
    realized: Dict[str, Realized]
    replans: List[Dict[str, Any]]
    period_records: List[Dict[str, Any]]
    counts: Dict[str, int] = field(default_factory=dict)


# --- Problem construction -------------------------------------------------------------------------


def machine_block_end(stream: ExogenousStream, machine: str, t0: int, running_completion: Optional[int]) -> int:
    """Absolute time until which ``machine`` is unavailable at ``t0``: running job and known repair (P12)."""
    end = t0
    if running_completion is not None:
        end = max(end, running_completion)
    for b in stream.breakdowns:
        if b.machine == machine and b.start <= t0 < b.end:
            end = max(end, b.end)
    return end


def build_problem(stream: ExogenousStream, pool: List[str], t0: int,
                  block_end: Dict[str, int], last_family: Dict[str, Optional[str]]) -> Dict[str, Any]:
    """QIT input dict at replan instant ``t0`` (§4 "Model girdisi"); every time is an int (§3.3).

    Overdue due dates are clamped to 0 after the shift: such a job is tardy in every plan (its completion
    is at least 1), so the tardy count is unchanged and its total tardiness moves by a constant; the
    lexicographic objective (tardy count, then total tardiness) orders plans the same way.
    """
    if not pool:
        raise ValueError("build_problem needs at least one open job")
    jobs = sorted(pool)
    processing: Dict[str, Dict[str, int]] = {}
    eligibility: Dict[str, List[str]] = {}
    due: Dict[str, int] = {}
    families: Dict[str, str] = {}
    for j in jobs:
        job = stream.job(j)
        processing[j] = dict(job.processing_times)
        eligibility[j] = sorted(job.processing_times)
        due[j] = max(0, job.due - t0)
        families[j] = job.family
    blocks = {m: max(0, block_end[m] - t0) for m in stream.machines}
    max_setup = max(max(row.values()) for row in stream.setup.values())
    work = sum(max(processing[j].values()) + max_setup for j in jobs)
    horizon = max(blocks.values()) + work + max(due.values()) + 1
    calendars: Dict[str, Dict[str, List[List[int]]]] = {}
    for m in stream.machines:
        cal: Dict[str, List[List[int]]] = {"available": [[0, horizon]]}
        if blocks[m] > 0:
            cal["maintenance"] = [[0, blocks[m]]]
        calendars[m] = cal
    data: Dict[str, Any] = {
        "problem_id": f"{stream.history_id}|t0={t0}",
        "problem_type": "parallel_machine_scheduling",
        "jobs": jobs,
        "machines": list(stream.machines),
        "processing_times": processing,
        "job_eligibility": eligibility,
        "due_dates": due,
        "machine_calendars": calendars,
        "horizon": horizon,
        "time_unit": "minute",
        "setup_times": {f: dict(row) for f, row in stream.setup.items()},
        "setup_families": families,
    }
    initial = {m: dict(stream.setup[last_family[m]]) for m in stream.machines if last_family.get(m) is not None}
    if initial:
        data["initial_setup_times"] = initial
    return data


def replan_instants(stream: ExogenousStream, horizon: int) -> List[Tuple[int, str]]:
    """Shift starts and breakdown starts below ``horizon``; a breakdown at a shift start wins the label."""
    triggers: Dict[int, str] = {t: TRIGGER_SHIFT for t in range(0, horizon, SHIFT_MINUTES)}
    for b in stream.breakdowns:
        if b.start < horizon:
            triggers[b.start] = TRIGGER_BREAKDOWN
    return sorted(triggers.items())


# --- Simulation -----------------------------------------------------------------------------------


def _plan_sequences(schedule: List[Any]) -> Dict[str, List[Any]]:
    seq: Dict[str, List[Any]] = {}
    for item in sorted(schedule, key=lambda x: (x.machine_id, x.start_time, x.job_id)):
        seq.setdefault(item.machine_id, []).append(item)
    return seq


def nervousness(previous: Optional[Dict[str, List[str]]], current: Dict[str, List[str]],
                open_jobs: List[str]) -> Tuple[int, int]:
    """(changed, compared): open jobs in both plans whose machine or rank among the common jobs changed."""
    if previous is None:
        return 0, 0
    open_set = set(open_jobs)

    def placement(plan: Dict[str, List[str]], common: set) -> Dict[str, Tuple[str, int]]:
        out = {}
        for m, jobs in plan.items():
            rank = 0
            for j in jobs:
                if j in common:
                    out[j] = (m, rank)
                    rank += 1
        return out

    in_prev = {j for jobs in previous.values() for j in jobs}
    in_cur = {j for jobs in current.values() for j in jobs}
    common = in_prev & in_cur & open_set
    prev_place, cur_place = placement(previous, common), placement(current, common)
    changed = sum(1 for j in common if prev_place[j] != cur_place[j])
    return changed, len(common)


def _validate(problem: Any, candidate: Any) -> Tuple[bool, Optional[Dict[str, Any]], str]:
    from qit_solver.scheduling import validate_scheduling_candidate

    report = validate_scheduling_candidate(problem, candidate, OBJECTIVE)
    if report.validation_status != "VALID":
        return False, None, f"VALIDATION_{report.validation_status}: {report.error_messages[:3]}"
    return True, report.metrics, ""


def simulate(stream: ExogenousStream, policy: Policy, *, periods: int = PERIODS, warmup: int = WARMUP_PERIODS,
             arm: str = "ARM", fallback: Optional[Policy] = None) -> HistoryRecord:
    """Run one arm over one history. ``fallback`` (EDD for the QIT arm, §6) replaces a failed plan."""
    from qit_solver.scheduling import parse_scheduling_dict

    if not 0 <= warmup < periods:
        raise ValueError("need 0 <= warmup < periods")
    horizon = periods * PERIOD_MINUTES
    if horizon > stream.horizon:
        raise ValueError("stream is shorter than the simulated horizon")
    instants = replan_instants(stream, horizon)
    arrivals = sorted((j.arrival, j.job_id) for j in stream.jobs if j.arrival < horizon)
    next_arrival = 0
    pool: List[str] = []
    realized: Dict[str, Realized] = {}
    running: Dict[str, Optional[str]] = {m: None for m in stream.machines}  # last frozen job per machine
    last_family: Dict[str, Optional[str]] = {m: None for m in stream.machines}
    previous_plan: Optional[Dict[str, List[str]]] = None
    replans: List[Dict[str, Any]] = []
    counts = {"replans": 0, "qit_solve_failures": 0, "warm_start_plan_fallbacks": 0, "empty_replans": 0}

    for index, (t0, trigger) in enumerate(instants):
        t1 = instants[index + 1][0] if index + 1 < len(instants) else horizon
        # 1. Breakdowns starting now interrupt the running job (P11: preempt-resume on the same machine).
        for b in stream.breakdowns:
            if b.start != t0:
                continue
            job = running[b.machine]
            if job is None:
                continue
            r = realized[job]
            ps, pe = r.pieces[-1]
            if ps == t0 < pe:
                # The generator keeps at least one minute between a repair end and the next failure, so a
                # running piece cannot start at a breakdown instant; refuse instead of guessing (#509 N1).
                raise AuditError(f"{job} on {b.machine}: breakdown at {t0} hits the piece starting at {ps}")
            if ps < t0 < pe:
                r.pieces[-1] = (ps, t0)
                r.pieces.append((b.end, b.end + (pe - t0)))
        # 2. Arrivals up to and including t0 join the pool.
        while next_arrival < len(arrivals) and arrivals[next_arrival][0] <= t0:
            pool.append(arrivals[next_arrival][1])
            next_arrival += 1
        block_end = {m: machine_block_end(stream, m, t0, realized[running[m]].completion if running[m] else None)
                     for m in stream.machines}
        record: Dict[str, Any] = {"history_id": stream.history_id, "arm": arm, "t0": t0, "trigger": trigger,
                                  "open_jobs": len(pool), "load_avg": round(os.getloadavg()[0], 2)}
        if not pool:
            record.update({"status": STATUS_EMPTY, "solution_source": None, "solve_seconds": 0.0,
                           "peak_rss_mib": None, "plan_changed": 0, "plan_compared": 0})
            counts["empty_replans"] += 1
            replans.append(record)
            continue
        problem = parse_scheduling_dict(build_problem(stream, pool, t0, block_end, last_family))
        # 3. Policy, validation and fallback (§6).
        started = time.perf_counter()
        status, failure, info, candidate = STATUS_OK, None, {}, None
        try:
            candidate, info = policy(problem)
            ok, _, message = _validate(problem, candidate)
            if not ok:
                raise PolicyFailure(message, info)
        except PolicyFailure as exc:
            failure, info = exc.reason, exc.info
        except MemoryError:
            failure = "MEMORY_ERROR"
        except Exception as exc:  # recorded, never hidden (§6)
            failure = f"{type(exc).__name__}: {str(exc)[:300]}"
        solve_seconds = time.perf_counter() - started
        if failure is not None:
            if fallback is None:
                raise ArmFailure(f"{arm} at t0={t0}: {failure}")
            status = STATUS_QIT_SOLVE_FAILURE
            counts["qit_solve_failures"] += 1
            candidate, fb_info = fallback(problem)
            ok, _, message = _validate(problem, candidate)
            if not ok:
                raise ArmFailure(f"{arm} fallback at t0={t0}: {message}")
            info = {**info, "fallback": fb_info.get("rule", "EDD")}
        if info.get("solution_source") == "WARM_START_PLAN":
            counts["warm_start_plan_fallbacks"] += 1
        counts["replans"] += 1
        # 4. Apply the plan until t1: freeze every job whose processing starts before t1 (P14).
        seq = _plan_sequences(candidate.scheduled_jobs)
        plan_ids = {m: [x.job_id for x in items] for m, items in seq.items()}
        changed, compared = nervousness(previous_plan, plan_ids, pool)
        frozen = set()
        for m, items in seq.items():
            for item in items:
                start = t0 + int(item.start_time)
                if start >= t1:
                    break
                job = stream.job(item.job_id)
                # The setup is derived from the stream, not read from the plan: the validator has
                # already checked that the plan leaves this gap.
                setup = 0 if last_family[m] is None else stream.setup[last_family[m]][job.family]
                end = t0 + int(item.completion_time)
                realized[item.job_id] = Realized(item.job_id, m, setup, start, [(start, end)], job.family)
                running[m] = item.job_id
                last_family[m] = job.family
                frozen.add(item.job_id)
        pool = [j for j in pool if j not in frozen]
        previous_plan = {m: [j for j in ids if j not in frozen] for m, ids in plan_ids.items()}
        record.update({
            "status": status, "failure": failure, "solve_seconds": round(solve_seconds, 4),
            "solution_source": info.get("solution_source"), "solver_status": info.get("solver_status"),
            "warm_start_status": (info.get("warm_start") or {}).get("status"),
            "warm_start_fallback_reason": info.get("warm_start_fallback_reason"),
            "rule": info.get("rule"), "fallback": info.get("fallback"),
            "peak_rss_mib": info.get("peak_rss_mib"), "frozen_jobs": len(frozen),
            "plan_changed": changed, "plan_compared": compared,
        })
        replans.append(record)

    audit_realized(stream, realized, horizon)
    hist = HistoryRecord(stream.history_id, arm, horizon, periods, warmup, realized, replans, [], counts)
    hist.period_records = period_metrics(stream, hist)
    return hist


# --- Independent audit of the realized schedule (§4 "Bağımsız doğrulama") ------------------------


def audit_realized(stream: ExogenousStream, realized: Dict[str, Realized], horizon: int) -> None:
    """Check the realized schedule from the stream alone; raise ``AuditError`` on the first violation.

    Checks: eligible machine; total processing equals the job's time on that machine; processing starts
    no earlier than the arrival and before the horizon; pieces are ordered and split only at a breakdown
    of that machine, resuming exactly at its repair end; no setup or processing inside a repair; no two
    activities overlap on a machine; each setup equals s(previous family, family) on that machine (0 for
    the first job of a machine) and fits between the previous job's completion and the start.
    """
    downs: Dict[str, List[Tuple[int, int]]] = {m: [] for m in stream.machines}
    for b in stream.breakdowns:
        downs[b.machine].append((b.start, b.end))
    by_machine: Dict[str, List[Realized]] = {m: [] for m in stream.machines}
    for j, r in realized.items():
        job = stream.job(j)
        if r.machine not in job.processing_times:
            raise AuditError(f"{j} on ineligible machine {r.machine}")
        if r.start < job.arrival:
            raise AuditError(f"{j} starts at {r.start} before its arrival {job.arrival}")
        if r.start >= horizon:
            raise AuditError(f"{j} starts at {r.start} at or after the horizon {horizon}")
        if r.family != job.family:
            raise AuditError(f"{j} realized with family {r.family}, stream says {job.family}")
        total = 0
        for k, (a, b) in enumerate(r.pieces):
            if not a < b:
                raise AuditError(f"{j} has an empty or reversed piece {(a, b)}")
            total += b - a
            if k == 0 and a != r.start:
                raise AuditError(f"{j} first piece starts at {a}, not at its start {r.start}")
            if k > 0:
                cut = r.pieces[k - 1][1]
                if (cut, a) not in downs[r.machine]:
                    raise AuditError(f"{j} resumes at {a} after a cut at {cut} that is no repair of {r.machine}")
        if total != job.processing_times[r.machine]:
            raise AuditError(f"{j} processed {total} min, needs {job.processing_times[r.machine]}")
        by_machine[r.machine].append(r)
    for m, items in by_machine.items():
        items.sort(key=lambda r: r.start)
        intervals: List[Tuple[int, int, str]] = []
        prev: Optional[Realized] = None
        for r in items:
            need = 0 if prev is None else stream.setup[prev.family][r.family]
            if r.setup != need:
                raise AuditError(f"{r.job_id} on {m}: setup {r.setup}, needs {need}")
            if prev is not None and r.setup_start < prev.completion:
                raise AuditError(f"{r.job_id} on {m}: setup starts {r.setup_start} before {prev.job_id} ends")
            if r.setup:
                intervals.append((r.setup_start, r.start, f"setup {r.job_id}"))
            intervals.extend((a, b, r.job_id) for a, b in r.pieces)
            prev = r
        intervals.sort()
        for (a1, b1, n1), (a2, b2, n2) in zip(intervals, intervals[1:]):
            if a2 < b1:
                raise AuditError(f"overlap on {m}: {n1} [{a1},{b1}) and {n2} [{a2},{b2})")
        for a, b, name in intervals:
            for ds, de in downs[m]:
                if a < de and ds < b:
                    raise AuditError(f"{name} on {m} [{a},{b}) runs inside repair [{ds},{de})")


# --- Period cutting and metrics (§5.1, §5.4, §9.2) -----------------------------------------------


def _overlap(a: int, b: int, lo: int, hi: int) -> int:
    return max(0, min(b, hi) - max(a, lo))


def period_metrics(stream: ExogenousStream, hist: HistoryRecord) -> List[Dict[str, Any]]:
    """One record per counted period (week index ``warmup .. periods-1``).

    J_t = jobs whose due date falls in [start_t, end_t). A job is on time if it completes at or before its
    due date; a job not completed by the horizon is tardy (its due date has passed). Tardiness is censored
    at the horizon (unfinished jobs count ``horizon - due``) and ``censored_tardy`` says how many.
    """
    horizon = hist.horizon
    realized = hist.realized
    m_count = len(stream.machines)
    out: List[Dict[str, Any]] = []
    for w in range(hist.warmup, hist.periods):
        lo, hi = w * PERIOD_MINUTES, (w + 1) * PERIOD_MINUTES
        due_jobs = [j for j in stream.jobs if lo <= j.due < hi]
        on_time = tardiness_sum = tardiness_max = censored = rush_due = rush_on_time = 0
        for job in due_jobs:
            r = realized.get(job.job_id)
            completion = r.completion if r is not None and r.completion <= horizon else None
            ok = completion is not None and completion <= job.due
            on_time += ok
            if completion is None:
                censored += 1
            tard = max(0, (completion if completion is not None else horizon) - job.due)
            tardiness_sum += tard
            tardiness_max = max(tardiness_max, tard)
            if job.rush:
                rush_due += 1
                rush_on_time += ok
        wip = sum(1 for j in stream.jobs if j.arrival < hi
                  and not (j.job_id in realized and realized[j.job_id].completion <= hi))
        flows = [r.completion - stream.job(j).arrival for j, r in realized.items() if lo <= r.completion < hi]
        setup_total = sum(r.setup for r in realized.values() if lo <= r.setup_start < hi)
        busy = sum(_overlap(a, b, lo, hi) for r in realized.values() for a, b in r.pieces)
        reps = [x for x in hist.replans if lo <= x["t0"] < hi]
        changed = sum(x.get("plan_changed", 0) for x in reps)
        compared = sum(x.get("plan_compared", 0) for x in reps)
        out.append({
            "history_id": stream.history_id,
            "cell": {"rho": stream.cell.rho, "tightness": stream.cell.tightness, "c": stream.cell.c},
            "seed": stream.seed,
            "arm": hist.arm,
            "period_index": w,
            "due_in_period": len(due_jobs),
            "on_time": on_time,
            "on_time_rate": (on_time / len(due_jobs)) if due_jobs else None,
            "total_tardiness": tardiness_sum,
            "max_tardiness": tardiness_max,
            "censored_tardy": censored,
            "wip_end": wip,
            "mean_flow_time": (sum(flows) / len(flows)) if flows else None,
            "setup_time_total": setup_total,
            "utilization": busy / (m_count * PERIOD_MINUTES),
            "rush_due": rush_due,
            "rush_on_time": rush_on_time,
            "replans": sum(1 for x in reps if x["status"] != STATUS_EMPTY),
            "qit_solve_failures": sum(1 for x in reps if x["status"] == STATUS_QIT_SOLVE_FAILURE),
            "warm_start_plan_fallbacks": sum(1 for x in reps if x.get("solution_source") == "WARM_START_PLAN"),
            "plan_nervousness": (changed / compared) if compared else None,
        })
    return out


# --- Arms (§4) ------------------------------------------------------------------------------------


def edd_policy(problem: Any) -> Tuple[Any, Dict[str, Any]]:
    from qit_solver.dispatching import solve_scheduling_edd

    return solve_scheduling_edd(problem, OBJECTIVE), {"rule": "EDD", "solution_source": "EDD"}


def spt_policy(problem: Any) -> Tuple[Any, Dict[str, Any]]:
    from qit_solver.dispatching import solve_scheduling_spt

    return solve_scheduling_spt(problem, OBJECTIVE), {"rule": "SPT", "solution_source": "SPT"}


def best_rule_policy(problem: Any) -> Tuple[Any, Dict[str, Any]]:
    """§4 BEST_RULE: fewer tardy jobs, then smaller total tardiness, then EDD; scored by the validator."""
    scored = []
    for order, (name, policy) in enumerate((("EDD", edd_policy), ("SPT", spt_policy))):
        candidate, _ = policy(problem)
        ok, metrics, message = _validate(problem, candidate)
        if not ok:
            raise PolicyFailure(f"BEST_RULE {name}: {message}")
        scored.append((metrics["tardy_jobs_count"], metrics["total_tardiness"], order, name, candidate))
    best = min(scored, key=lambda x: x[:3])
    return best[4], {"rule": best[3], "solution_source": f"BEST_RULE:{best[3]}"}


def make_qit_policy(time_limit: float = 10.0, num_workers: int = 1) -> Policy:
    """§4 QIT arm in-process: warm-started CP-SAT ``min_tardy_jobs`` (the runner isolates each solve)."""

    def policy(problem: Any) -> Tuple[Any, Dict[str, Any]]:
        from qit_solver.scheduling import solve_scheduling_cp_sat

        candidate = solve_scheduling_cp_sat(problem, {"objective": OBJECTIVE, "time_limit": float(time_limit),
                                                      "num_workers": int(num_workers)})
        return candidate, qit_info(candidate)

    return policy


def qit_info(candidate: Any) -> Dict[str, Any]:
    meta = candidate.metadata or {}
    return {
        "solution_source": meta.get("solution_source"),
        "solver_status": meta.get("solver_status"),
        "warm_start": meta.get("warm_start"),
        "warm_start_fallback_reason": meta.get("warm_start_fallback_reason"),
    }
