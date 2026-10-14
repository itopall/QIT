"""Independent integer-time pilot oracle; never imports QIT solver or validator code."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def _integer(value: object) -> bool:
    return type(value) is int and 0 <= value <= 2**53 - 1


def check_schedule(problem: dict, solution: list[dict], reported_makespan: int | None = None) -> list[str]:
    """Return all detected hard-rule violations. Due dates are intentionally not constraints."""
    errors: list[str] = []
    jobs, machines = problem["jobs"], problem["machines"]
    calendars, horizon = problem["machine_calendars"], problem["horizon"]
    seen: set[str] = set()
    placed: dict[str, list[tuple[int, int, str]]] = {m: [] for m in machines}
    ends: list[int] = []
    for index, item in enumerate(solution):
        job, machine = item.get("job_id"), item.get("machine_id")
        start, end = item.get("start_time"), item.get("completion_time")
        label = f"row {index} job {job!r}"
        if job not in jobs:
            errors.append(f"{label}: unknown job")
            continue
        if job in seen:
            errors.append(f"{label}: duplicate job")
        seen.add(job)
        if machine not in machines:
            errors.append(f"{label}: unknown machine")
            continue
        eligible = problem.get("job_eligibility", {}).get(job, machines)
        if machine not in eligible:
            errors.append(f"{label}: ineligible machine")
            continue
        if not _integer(start) or not _integer(end):
            errors.append(f"{label}: unsafe or noninteger time")
            continue
        duration = problem["processing_times"][job][machine]
        if end != start + duration or end <= start:
            errors.append(f"{label}: wrong duration")
        if start < problem.get("release_times", {}).get(job, 0):
            errors.append(f"{label}: before release")
        if end > horizon:
            errors.append(f"{label}: past horizon")
        available = calendars[machine]["available"]
        maintenance = calendars[machine].get("maintenance", [])
        if not any(left <= start < end <= right for left, right in available):
            errors.append(f"{label}: outside one available window")
        if any(start < right and left < end for left, right in maintenance):
            errors.append(f"{label}: maintenance overlap")
        placed[machine].append((start, end, job))
        ends.append(end)
    for job in jobs:
        if job not in seen:
            errors.append(f"missing job {job!r}")
    for machine, rows in placed.items():
        for previous, current in zip(sorted(rows), sorted(rows)[1:]):
            if current[0] < previous[1]:
                errors.append(f"machine {machine!r}: overlap {previous[2]!r}/{current[2]!r}")
    makespan = max(ends) if ends else None
    if reported_makespan is not None and (not _integer(reported_makespan) or reported_makespan != makespan):
        errors.append(f"makespan mismatch: reported {reported_makespan!r}, calculated {makespan!r}")
    return errors


def exhaustive_optimum(problem: dict) -> tuple[int | None, list[dict] | None]:
    """Enumerate every eligible machine and integer start; intended only for tiny fixtures."""
    horizon = problem["horizon"]
    if horizon > 100 or len(problem["jobs"]) > 8:
        raise ValueError("oracle enumeration limited to horizon <=100 and <=8 jobs")
    choices: dict[str, list[dict]] = {}
    for job in problem["jobs"]:
        choices[job] = []
        for machine in problem.get("job_eligibility", {}).get(job, problem["machines"]):
            duration = problem["processing_times"][job][machine]
            for start in range(problem.get("release_times", {}).get(job, 0), horizon - duration + 1):
                item = {"job_id": job, "machine_id": machine,
                        "start_time": start, "completion_time": start + duration}
                if not check_schedule({**problem, "jobs": [job]}, [item]):
                    choices[job].append(item)
    order = sorted(problem["jobs"], key=lambda job: (len(choices[job]), job))
    best: tuple[int, list[dict]] | None = None

    def visit(index: int, selected: list[dict]) -> None:
        nonlocal best
        if index == len(order):
            score = max(item["completion_time"] for item in selected)
            if best is None or score < best[0]:
                best = score, [dict(item) for item in selected]
            return
        for item in choices[order[index]]:
            if best is not None and item["completion_time"] > best[0]:
                continue
            if any(other["machine_id"] == item["machine_id"] and
                   item["start_time"] < other["completion_time"] and
                   other["start_time"] < item["completion_time"] for other in selected):
                continue
            visit(index + 1, selected + [item])

    if all(choices.values()):
        visit(0, [])
    return best if best is not None else (None, None)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("problem", type=Path)
    parser.add_argument("--solution", type=Path, help="JSON list or decision packet with result.solution")
    args = parser.parse_args()
    problem = json.loads(args.problem.read_text(encoding="utf-8"))
    if args.solution:
        packet = json.loads(args.solution.read_text(encoding="utf-8"))
        if isinstance(packet, dict):
            packet = packet.get("result", packet)
            errors = check_schedule(problem, packet["solution"], packet.get("objective_value"))
        else:
            errors = check_schedule(problem, packet)
        print(json.dumps({"valid": not errors, "errors": errors}, ensure_ascii=False))
        raise SystemExit(0 if not errors else 1)
    optimum, witness = exhaustive_optimum(problem)
    print(json.dumps({"optimum": optimum, "witness": witness}, ensure_ascii=False))


if __name__ == "__main__":
    main()
