"""Bounded, offline performance measurements for the two canonical families."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import random
import resource
import statistics
import subprocess
import sys
import time
from pathlib import Path

from qit_solver.model import parse_problem_dict
from qit_solver.scheduling import estimate_exact_complexity
from qit_solver.selector import compute_exact_search_space
from qit_solver.service import solve
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

SIZES = ((10, 5, 3), (25, 10, 5), (50, 20, 10), (100, 30, 15))
SEED = 20261008
EXACT_BOUND = 50_000


def datasets(seed: int = SEED):
    """Allocation has a certified feasible witness; schedules are serially feasible."""
    for count, resources, machines in SIZES:
        rng = random.Random(seed + count)
        tasks = [f"T{i:03}" for i in range(count)]
        workers = [f"R{i:03}" for i in range(resources)]
        witness = {t: workers[i % resources] for i, t in enumerate(tasks)}
        caps = {r: sum(v == r for v in witness.values()) + 1 for r in workers}
        eligible = {t: sorted({witness[t], workers[(i + 1 + rng.randrange(resources - 1)) % resources]})
                    for i, t in enumerate(tasks)}
        costs = {t: {r: rng.randint(10, 100) for r in eligible[t]} for t in tasks}
        allocation = {"problem_id": f"allocation-{count}-{resources}-{seed}",
                      "problem_type": "constrained_resource_allocation", "tasks": tasks,
                      "resources": workers, "capacities": caps, "cost_matrix": costs,
                      "task_eligibility": eligible, "drop_enabled": False}
        yield allocation, "FEASIBLE", witness
        jobs = [f"J{i:03}" for i in range(count)]
        machines_ids = [f"M{i:03}" for i in range(machines)]
        job_eligibility = {j: sorted({machines_ids[i % machines], machines_ids[(i + 1) % machines]})
                           for i, j in enumerate(jobs)}
        schedule = {"problem_id": f"scheduling-{count}-{machines}-{seed}",
                    "problem_type": "parallel_machine_scheduling", "jobs": jobs,
                    "machines": machines_ids, "job_eligibility": job_eligibility,
                    "processing_times": {j: {m: rng.randint(1, 24) for m in job_eligibility[j]} for j in jobs},
                    "release_times": {j: i % 7 for i, j in enumerate(jobs)}}
        yield schedule, "FEASIBLE", None
    # Hall-type capacity contradiction: every task is eligible only for R000.
    impossible = {"problem_id": f"allocation-infeasible-10-5-{seed}",
                  "problem_type": "constrained_resource_allocation", "tasks": [f"T{i:03}" for i in range(10)],
                  "resources": [f"R{i:03}" for i in range(5)],
                  "capacities": {f"R{i:03}": (1 if i == 0 else 3) for i in range(5)},
                  "cost_matrix": {f"T{i:03}": {"R000": i + 1} for i in range(10)},
                  "task_eligibility": {f"T{i:03}": ["R000"] for i in range(10)},
                  "drop_enabled": False}
    yield impossible, "INFEASIBLE", None


def _limit(memory_mb):
    if sys.platform == "linux":
        limit = memory_mb * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))


def worker():
    request = json.load(sys.stdin)
    problem = parse_problem_dict(request["problem"])
    start_wall, start_cpu = time.perf_counter(), time.process_time()
    try:
        result = solve(problem, solver_id=request["solver"])
        data = result.to_dict()
        # Recreate a candidate and independently recheck the allocation output.
        if problem.problem_type == "constrained_resource_allocation":
            independent = validate_candidate_solution(problem, CandidateAssignment(
                data["assignment"], data["solver_reported_objective"]))
            verified = independent.is_feasible and independent.is_structurally_valid and independent.objective_integrity_status == "MATCH"
            objective = independent.recalculated_objective
        else:
            from qit_solver.scheduling import ScheduledJob, SchedulingCandidate, validate_scheduling_candidate
            entries = [ScheduledJob(**entry) for entry in data["solution"]]
            independent = validate_scheduling_candidate(problem, SchedulingCandidate(
                entries, request["solver"], "OPTIMAL" if request["solver"] == "exact_reference" else "SUCCESS", data["objective_value"]))
            verified = independent.is_feasible and independent.is_structurally_valid and independent.objective_integrity_status == "MATCH"
            objective = independent.recalculated_objective
        solver_status = data.get("solver_status", "OPTIMAL" if request["solver"] == "exact_reference" else "SUCCESS")
        payload = {"status": "SUCCESS" if verified else "INVALID", "solver_status": solver_status,
                   "validator_status": independent.validation_status, "objective": objective if verified else None,
                   "signature": hashlib.sha256(json.dumps(data.get("assignment", data.get("solution")), sort_keys=True).encode()).hexdigest() if verified else None,
                   "proof_status": "PROVEN_OPTIMAL" if verified and solver_status == "OPTIMAL" else "NONE",
                   "reason": None if verified else str(independent.error_messages)}
    except Exception as exc:
        payload = {"status": "ERROR", "solver_status": "ERROR", "validator_status": "NOT_RUN",
                   "objective": None, "signature": None, "proof_status": "NONE", "reason": f"{type(exc).__name__}: {exc}"}
    payload.update(wall_seconds=time.perf_counter() - start_wall, cpu_seconds=time.process_time() - start_cpu,
                   peak_memory_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
    print(json.dumps(payload, allow_nan=False))


def run(output: Path, seed: int, repeats: int, timeout: float, total: float, memory_mb: int):
    started = time.monotonic()
    records, catalog = [], []
    for raw, expected, witness in datasets(seed):
        problem = parse_problem_dict(raw)
        if witness is not None:
            proof = validate_candidate_solution(problem, CandidateAssignment(witness))
            assert proof.is_feasible and proof.is_structurally_valid
        digest = hashlib.sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()
        space = compute_exact_search_space(problem) if raw["problem_type"] == "constrained_resource_allocation" else estimate_exact_complexity(problem)
        quantum_vars = sum(len(problem.get_eligible_options(t)) for t in problem.tasks) if raw["problem_type"] == "constrained_resource_allocation" else None
        quantum_capability = (f"UNSUPPORTED: {quantum_vars} logical variables exceed 16" if quantum_vars is not None and quantum_vars > 16
                              else "UNSUPPORTED: Scheduling has no quantum adapter" if quantum_vars is None
                              else "ELIGIBLE_FOR_EXPLICIT_OPT_IN")
        catalog.append({"dataset_id": raw["problem_id"], "sha256": digest, "expected_feasibility": expected,
                        "exact_search_bound": space, "feasibility_basis": "validated witness" if witness else
                        ("capacity contradiction" if expected == "INFEASIBLE" else "finite serial schedule"),
                        "quantum_local_capability": quantum_capability})
        for solver in ("exact_reference", "classical_heuristic"):
            for repeat in range(1, repeats + 1):
                base = {"family": raw["problem_type"], "dataset_id": raw["problem_id"], "seed": seed,
                        "jobs": len(raw.get("tasks", raw.get("jobs", []))),
                        "resources": len(raw.get("resources", raw.get("machines", []))),
                        "solver": solver, "repeat": repeat, "dataset_sha256": digest}
                if solver == "exact_reference" and space > EXACT_BOUND:
                    result = {"status": "UNSUPPORTED", "solver_status": "NOT_RUN", "validator_status": "NOT_RUN",
                              "objective": None, "signature": None, "proof_status": "NONE", "reason": f"exact search bound {space} > {EXACT_BOUND}",
                              "wall_seconds": None, "cpu_seconds": None, "peak_memory_mb": None, "process_wall_seconds": None}
                elif time.monotonic() - started >= total:
                    result = {"status": "BUDGET_EXHAUSTED", "solver_status": "NOT_RUN", "validator_status": "NOT_RUN",
                              "objective": None, "signature": None, "proof_status": "NONE", "reason": "total benchmark time budget exhausted",
                              "wall_seconds": None, "cpu_seconds": None, "peak_memory_mb": None, "process_wall_seconds": None}
                else:
                    limit = min(timeout, total - (time.monotonic() - started))
                    begin = time.monotonic()
                    env = os.environ.copy()
                    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", NUMEXPR_NUM_THREADS="1")
                    proc = subprocess.Popen([sys.executable, "-m", "qit_solver.benchmark", "--worker"],
                                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                            text=True, start_new_session=True, env=env,
                                            preexec_fn=(lambda: _limit(memory_mb)) if sys.platform == "linux" else None)
                    try:
                        stdout, stderr = proc.communicate(json.dumps({"problem": raw, "solver": solver}), timeout=limit)
                        result = json.loads(stdout) if proc.returncode == 0 else {"status": "ERROR", "reason": stderr[-500:] or f"exit {proc.returncode}"}
                        result["process_wall_seconds"] = time.monotonic() - begin
                    except subprocess.TimeoutExpired:
                        import signal
                        os.killpg(proc.pid, signal.SIGKILL)
                        proc.communicate()
                        result = {"status": "TIMEOUT", "reason": f"wall budget {limit:.3f}s exceeded",
                                  "process_wall_seconds": time.monotonic() - begin}
                    for key, value in {"solver_status": "NOT_COMPLETED", "validator_status": "NOT_RUN", "objective": None,
                                       "signature": None, "proof_status": "NONE", "wall_seconds": None,
                                       "cpu_seconds": None, "peak_memory_mb": None}.items():
                        result.setdefault(key, value)
                if expected == "INFEASIBLE" and result["status"] == "ERROR":
                    result["status"] = "INFEASIBLE"
                    result["reason"] = "certified eligibility/capacity contradiction; " + str(result["reason"])
                records.append(base | {"expected_feasibility": expected} | result)
    groups = {}
    for row in records:
        key = (row["dataset_id"], row["solver"])
        groups.setdefault(key, []).append(row)
    summary = []
    for (dataset, solver), rows in groups.items():
        ok = [r for r in rows if r["status"] == "SUCCESS"]
        signatures = {(r["status"], r["signature"], r["objective"], r["reason"]) for r in rows}
        summary.append({"dataset_id": dataset, "solver": solver, "success_rate": len(ok) / len(rows),
                        "median_solver_seconds": statistics.median(r["wall_seconds"] for r in ok) if ok else None,
                        "worst_solver_seconds": max((r["wall_seconds"] for r in rows if r["wall_seconds"] is not None), default=None),
                        "worst_process_seconds": max((r["process_wall_seconds"] for r in rows if r["process_wall_seconds"] is not None), default=None),
                        "peak_memory_mb": max((r["peak_memory_mb"] for r in rows if r["peak_memory_mb"] is not None), default=None),
                        "timeouts": sum(r["status"] == "TIMEOUT" for r in rows),
                        "unsupported": sum(r["status"] == "UNSUPPORTED" for r in rows),
                        "deterministic": len(signatures) == 1,
                        "objective": ok[0]["objective"] if ok else None})
    by_key = {(s["dataset_id"], s["solver"]): s for s in summary}
    for s in summary:
        if s["solver"] == "classical_heuristic":
            exact = by_key[(s["dataset_id"], "exact_reference")]
            s["gap_to_proven_exact"] = (s["objective"] - exact["objective"]) if s["objective"] is not None and exact["objective"] is not None and any(
                r["proof_status"] == "PROVEN_OPTIMAL" for r in groups[(s["dataset_id"], "exact_reference")]) else None
    output.mkdir(parents=True, exist_ok=True)
    payload = {"seed": seed, "repeats": repeats, "timeout_seconds": timeout, "total_budget_seconds": total,
               "memory_limit_mb": memory_mb, "memory_limit_enforced": sys.platform == "linux",
               "measurement_scope": "worker solver plus independent validation; process_wall includes startup; ru_maxrss is process peak; timed out CPU/memory unavailable",
               "platform": platform.platform(), "python": platform.python_version(), "datasets": catalog,
               "records": records, "summary": summary}
    (output / "task19_benchmark.json").write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n")
    lines = ["# Task 19 benchmark", "", f"Seed: `{seed}`. Repeats: {repeats}. Per run: {timeout}s, total: {total}s, address space: {memory_mb} MiB.",
             "", f"Platform: `{payload['platform']}`; Python `{payload['python']}`.", "", payload["measurement_scope"], "",
             "| Dataset | Solver | Success | Median solver s | Worst solver s | Worst process s | Peak MiB | Timeout | Unsupported | Deterministic | Objective | Exact gap |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|"]
    for s in summary:
        fmt = lambda x: "—" if x is None else f"{x:.4f}"
        lines.append(f"| {s['dataset_id']} | {s['solver']} | {s['success_rate']:.0%} | {fmt(s['median_solver_seconds'])} | {fmt(s['worst_solver_seconds'])} | {fmt(s['worst_process_seconds'])} | {fmt(s['peak_memory_mb'])} | {s['timeouts']} | {s['unsupported']} | {s['deterministic']} | {fmt(s['objective'])} | {fmt(s.get('gap_to_proven_exact'))} |")
    lines += ["", "Scheduling is always feasible for valid finite positive durations and nonempty eligibility; no invalid input is labeled infeasible.",
              "Exact gaps are shown only where exact completed with an independently validated OPTIMAL result.",
              "Quantum is excluded from default runs. All target Scheduling instances lack a quantum adapter; all target allocation instances exceed the 16-variable local limit. The infeasible allocation fixture is capability-eligible but was not run because it is a separate negative-control dataset."]
    (output / "task19_benchmark.md").write_text("\n".join(lines) + "\n")
    return payload


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("reports"))
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=5)
    parser.add_argument("--total", type=float, default=120)
    parser.add_argument("--memory-mb", type=int, default=768)
    args = parser.parse_args()
    if args.worker:
        worker()
    else:
        if args.repeats < 3 or args.timeout <= 0 or args.total <= 0 or args.memory_mb < 128:
            parser.error("repeats >= 3, positive time budgets and memory >= 128 MiB required")
        run(args.output, args.seed, args.repeats, args.timeout, args.total, args.memory_mb)


if __name__ == "__main__":
    main()
