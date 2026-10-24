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

from qit_solver.constants import EXACT_REFERENCE_SOLVER_ID, QUANTUM_LOCAL_SOLVER_ID
from qit_solver.exceptions import ProblemValidationError, SolverExecutionError
from qit_solver.lower_bound import (GAP_INCONSISTENT_NEGATIVE, METHOD as LOWER_BOUND_METHOD, RELATIVE_TOLERANCE,
                                    checked_gap, gap_fields, lp_lower_bound)
from qit_solver.model import parse_problem_dict
from qit_solver.optimality import PROVEN_OPTIMAL, optimality_scope, proof_status, reported_solver_status
from qit_solver.registry import create_default_registry
from qit_solver.scheduling import estimate_exact_complexity
from qit_solver.selector import compute_exact_search_space
from qit_solver.service import solve
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

SIZES = ((10, 5, 3), (25, 10, 5), (50, 20, 10), (100, 30, 15))
SEED = 20261008
EXACT_BOUND = 50_000
# Protective virtual address space ceiling (RLIMIT_AS) for SciPy HiGHS LP relaxation in the observed 64-bit Linux
# runtime environment. While HiGHS resident memory (RSS) is typically modest (~120 MiB), virtual address space
# allocation during C++ runtime initialization and thread setups can exceed lower limits (e.g., 512 MiB RLIMIT_AS),
# triggering std::terminate. 768 MiB is documented and enforced as a protective environment threshold,
# not as an intrinsic universal mathematical requirement.
LOWER_BOUND_MIN_MEMORY_MB = 768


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
    if request.get("bound"):
        try:
            payload = lp_lower_bound(problem, request.get("time_limit"))
        except Exception as exc:
            payload = {"bound_status": "ERROR", "lower_bound": None, "lower_bound_method": LOWER_BOUND_METHOD,
                       "lp_objective": None, "certificate_gap": None, "reason": f"{type(exc).__name__}: {exc}"}
        payload.update(wall_seconds=time.perf_counter() - start_wall, cpu_seconds=time.process_time() - start_cpu,
                       peak_memory_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
        print(json.dumps(payload, allow_nan=False))
        return
    try:
        result = solve(problem, solver_id=request["solver"],
                       quantum_config={"seed": request["seed"]} if "seed" in request else None)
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
                entries, request["solver"], reported_solver_status(data) or "UNKNOWN", data["objective_value"]))
            verified = independent.is_feasible and independent.is_structurally_valid and independent.objective_integrity_status == "MATCH"
            objective = independent.recalculated_objective
        solver_status = reported_solver_status(data) or "UNKNOWN"
        payload = {"status": "SUCCESS" if verified else "INVALID", "solver_status": solver_status,
                   "validator_status": independent.validation_status, "objective": objective if verified else None,
                   "signature": hashlib.sha256(json.dumps(data.get("assignment", data.get("solution")), sort_keys=True).encode()).hexdigest() if verified else None,
                   "proof_status": proof_status(problem, result, independent) if verified else "NONE",
                   "reason": None if verified else str(independent.error_messages)}
        if "seed" in request:
            payload["feasible"] = independent.is_feasible and independent.is_structurally_valid
    except Exception as exc:
        payload = {"status": "ERROR", "solver_status": "ERROR", "validator_status": "NOT_RUN",
                   "objective": None, "signature": None, "proof_status": "NONE", "reason": f"{type(exc).__name__}: {exc}"}
    payload.update(wall_seconds=time.perf_counter() - start_wall, cpu_seconds=time.process_time() - start_cpu,
                   peak_memory_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
    print(json.dumps(payload, allow_nan=False))


def _run_worker(request, limit, memory_mb):
    """Run one solve in a fresh session-isolated, address-space-limited worker process."""
    begin = time.monotonic()
    env = os.environ.copy()
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", NUMEXPR_NUM_THREADS="1")
    proc = subprocess.Popen([sys.executable, "-m", "qit_solver.benchmark", "--worker"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, start_new_session=True, env=env,
                            preexec_fn=(lambda: _limit(memory_mb)) if sys.platform == "linux" else None)
    try:
        stdout, stderr = proc.communicate(json.dumps(request), timeout=limit)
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
    return result


def _summarize(records):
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
    return groups, summary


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
                    result = _run_worker({"problem": raw, "solver": solver},
                                         min(timeout, total - (time.monotonic() - started)), memory_mb)
                if expected == "INFEASIBLE" and result["status"] == "ERROR":
                    result["status"] = "INFEASIBLE"
                    result["reason"] = "certified eligibility/capacity contradiction; " + str(result["reason"])
                records.append(base | {"expected_feasibility": expected} | result)
    groups, summary = _summarize(records)
    by_key = {(s["dataset_id"], s["solver"]): s for s in summary}
    for s in summary:
        if s["solver"] == "classical_heuristic":
            exact = by_key[(s["dataset_id"], "exact_reference")]
            proven = any(r["proof_status"] == "PROVEN_OPTIMAL" for r in groups[(s["dataset_id"], "exact_reference")])
            s["gap_to_proven_exact"], s["gap_to_proven_exact_status"] = checked_gap(s["objective"], exact["objective"] if proven else None)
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
        lines.append(f"| {s['dataset_id']} | {s['solver']} | {s['success_rate']:.0%} | {fmt(s['median_solver_seconds'])} | {fmt(s['worst_solver_seconds'])} | {fmt(s['worst_process_seconds'])} | {fmt(s['peak_memory_mb'])} | {s['timeouts']} | {s['unsupported']} | {s['deterministic']} | {fmt(s['objective'])} | {_gap_cell(s, fmt)} |")
    lines += ["", "Scheduling is always feasible for valid finite positive durations and nonempty eligibility; no invalid input is labeled infeasible.",
              "Exact gaps are shown only where exact completed with an independently validated OPTIMAL result.",
              "Quantum is excluded from default runs. All target Scheduling instances lack a quantum adapter; all target allocation instances exceed the 16-variable local limit. The infeasible allocation fixture is capability-eligible but was not run because it is a separate negative-control dataset."]
    (output / "task19_benchmark.md").write_text("\n".join(lines) + "\n")
    return payload


def evidence_class(solver, result):
    if result["status"] != "SUCCESS":
        return "NO_VALID_SOLUTION"
    # The worker's shared proof rule already requires exact_reference; contradictory rows never upgrade.
    if result["proof_status"] == PROVEN_OPTIMAL and solver == EXACT_REFERENCE_SOLVER_ID:
        return "VALIDATED_PROVEN_OPTIMAL"
    return "VALIDATED_FEASIBLE_LOCAL_SIMULATOR" if solver == QUANTUM_LOCAL_SOLVER_ID else "VALIDATED_FEASIBLE_HEURISTIC"


def load_external_problem(path: Path):
    """Read a user JSON instance and reject anything the canonical parser does not accept."""
    try:
        raw = json.loads(path.read_text())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProblemValidationError(f"cannot read problem JSON {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ProblemValidationError(f"problem JSON {path} must be an object")
    try:
        return raw, parse_problem_dict(raw)
    except ProblemValidationError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ProblemValidationError(f"malformed problem JSON {path}: {type(exc).__name__}: {exc}") from exc


def _check_solvers(registry, solvers):
    unknown = [s for s in solvers if not registry.has(s)]
    if unknown or not solvers or len(set(solvers)) != len(solvers):
        raise SolverExecutionError(f"invalid solver list {solvers}; registered solvers: {registry.list_solver_ids()}")


def _feasible_assignment_count(problem, space):
    """Validator-based count of feasible allocations, only inside the exact enumeration bound."""
    if problem.problem_type != "constrained_resource_allocation" or space > EXACT_BOUND:
        return None
    import itertools
    options = [problem.get_eligible_options(t) for t in problem.tasks]
    return sum(validate_candidate_solution(problem, CandidateAssignment(dict(zip(problem.tasks, choice)))).is_feasible
               for choice in itertools.product(*options))


def run_external(problem_path: Path, solvers, output: Path, seed: int, repeats: int, timeout: float, total: float, memory_mb: int,
                 lower_bound: bool = False):
    """Benchmark one user-supplied instance through the same isolated worker and independent validation."""
    if lower_bound and memory_mb < LOWER_BOUND_MIN_MEMORY_MB:
        raise SolverExecutionError(
            f"--lower-bound requires memory_mb >= {LOWER_BOUND_MIN_MEMORY_MB} MiB to protect against SciPy HiGHS "
            f"virtual address space exhaustion (configured: {memory_mb} MiB)"
        )
    raw, problem = load_external_problem(problem_path)
    registry = create_default_registry()
    _check_solvers(registry, solvers)
    payload = _external_payload(problem_path, raw, problem, registry, solvers, seed, repeats, timeout, total, memory_mb, lower_bound)
    target = output if output.suffix == ".json" else output / "external_benchmark.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n")
    return payload, target


def run_external_set(problem_paths, solvers, output: Path, seed: int, repeats: int, timeout: float, total: float, memory_mb: int,
                     lower_bound: bool = False):
    """Benchmark several instances; every input is validated before any solver runs. Budgets apply per instance."""
    if lower_bound and memory_mb < LOWER_BOUND_MIN_MEMORY_MB:
        raise SolverExecutionError(
            f"--lower-bound requires memory_mb >= {LOWER_BOUND_MIN_MEMORY_MB} MiB to protect against SciPy HiGHS "
            f"virtual address space exhaustion (configured: {memory_mb} MiB)"
        )
    loaded = [(path, *load_external_problem(path)) for path in problem_paths]
    registry = create_default_registry()
    _check_solvers(registry, solvers)
    instances = [_external_payload(path, raw, problem, registry, solvers, seed, repeats, timeout, total, memory_mb, lower_bound)
                 for path, raw, problem in loaded]
    payload = {"mode": "external_problem_set", "solvers": list(solvers), "seed": seed, "repeats": repeats,
               "timeout_seconds": timeout, "total_budget_seconds_per_instance": total, "memory_limit_mb": memory_mb,
               "memory_limit_enforced": sys.platform == "linux", "platform": platform.platform(),
               "python": platform.python_version(), "instances": instances}
    target = output if output.suffix == ".json" else output / "external_benchmark_set.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n")
    target.with_suffix(".md").write_text(_external_markdown(payload))
    return payload, target


def _gap_cell(summary, fmt):
    """A validated objective below the proven exact optimum is shown as an inconsistency, never as a blank or zero."""
    if summary.get("gap_to_proven_exact_status") == GAP_INCONSISTENT_NEGATIVE:
        return "INCONSISTENT (objective below proven optimum)"
    return fmt(summary.get("gap_to_proven_exact"))


def _external_markdown(payload):
    fmt = lambda x: "—" if x is None else (f"{x:.4f}" if isinstance(x, float) else str(x))
    lines = ["# External instance benchmark", "",
             f"Solvers: {', '.join(payload['solvers'])}. Seed: `{payload['seed']}`. Repeats: {payload['repeats']}. "
             f"Per run: {payload['timeout_seconds']}s, per instance: {payload['total_budget_seconds_per_instance']}s, "
             f"address space: {payload['memory_limit_mb']} MiB.", "",
             f"Platform: `{payload['platform']}`; Python `{payload['python']}`.", "",
             "| Instance | SHA-256 | Tasks | Variables | Exact space | Feasible assignments | Solver | Success | Feasible runs | Objective | Gap to exact | Median solver s | Deterministic | Evidence class | Note |",
             "|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|---|---|"]
    for inst in payload["instances"]:
        rows = {}
        for r in inst["records"]:
            rows.setdefault(r["solver"], []).append(r)
        for s in inst["summary"]:
            runs = rows[s["solver"]]
            classes = sorted({r["evidence_class"] for r in runs})
            reasons = sorted({str(r["reason"]) for r in runs if r["status"] != "SUCCESS"})
            note = "; ".join(f"{st}: {rs}" for st, rs in zip(sorted({r["status"] for r in runs if r["status"] != "SUCCESS"}), reasons))
            lines.append(f"| {inst['problem_id']} | `{inst['instance_sha256'][:12]}` | {inst['tasks']} | {fmt(inst['logical_variables'])} | "
                         f"{inst['exact_search_bound']} | {fmt(inst['feasible_assignment_count'])} | {s['solver']} | {s['success_rate']:.0%} | "
                         f"{sum(r['feasible'] is True for r in runs)}/{len(runs)} | {fmt(s['objective'])} | {_gap_cell(s, fmt)} | "
                         f"{fmt(s['median_solver_seconds'])} | {s['deterministic']} | {', '.join(classes)} | {note.replace('|', '/')[:160]} |")
    bounded = [inst for inst in payload["instances"] if "lower_bound_result" in inst]
    if bounded:
        lines += ["", "## Lower bounds", "",
                  "The LP bound is a certified lower bound, not an optimum; exact optimum appears only from a validated `PROVEN_OPTIMAL` run.", "",
                  "| Instance | Exact optimum | Lower bound | Bound status | Method | Solver | Objective | Gap to bound | Gap % |",
                  "|---|---:|---:|---|---|---|---:|---:|---:|"]
        for inst in bounded:
            bound = inst["lower_bound_result"]
            exact = next((r["objective"] for r in inst["records"] if r["proof_status"] == "PROVEN_OPTIMAL"), None)
            for s in inst["summary"]:
                lines.append(f"| {inst['problem_id']} | {fmt(exact)} | {fmt(bound['lower_bound'])} | {bound['bound_status']} | "
                             f"{bound['lower_bound_method']} | {s['solver']} | {fmt(s['objective'])} | {fmt(s['gap_to_lower_bound'])} | "
                             f"{fmt(s['gap_percent'])} |")
    lines += ["", "Objectives and feasibility come from the worker's independent validator; only `SUCCESS` runs count as successes.",
              "Gap to exact uses only an independently validated `PROVEN_OPTIMAL` exact objective; gap to bound uses only a certified lower bound.",
              "Feasible assignments are counted by the validator only inside the exact enumeration bound.",
              "quantum_local results are local simulator samples, not hardware runs or advantage claims."]
    return "\n".join(lines) + "\n"


def _external_payload(problem_path, raw, problem, registry, solvers, seed, repeats, timeout, total, memory_mb, lower_bound=False):
    started = time.monotonic()
    digest = hashlib.sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()
    allocation = problem.problem_type == "constrained_resource_allocation"
    space = compute_exact_search_space(problem) if allocation else estimate_exact_complexity(problem)
    records = []
    for solver in solvers:
        capability = registry.get(solver).can_solve(problem)
        for repeat in range(1, repeats + 1):
            base = {"family": problem.problem_type, "dataset_id": problem.problem_id, "instance_sha256": digest,
                    "solver": solver, "repeat": repeat, "seed": seed}
            not_run = {"solver_status": "NOT_RUN", "validator_status": "NOT_RUN", "objective": None, "signature": None,
                       "proof_status": "NONE", "feasible": None, "wall_seconds": None, "cpu_seconds": None,
                       "peak_memory_mb": None, "process_wall_seconds": None}
            if not capability.can_solve:
                result = not_run | {"status": "UNSUPPORTED", "reason": capability.reason}
            elif solver == EXACT_REFERENCE_SOLVER_ID and space > EXACT_BOUND:
                result = not_run | {"status": "UNSUPPORTED", "reason": f"exact search bound {space} > {EXACT_BOUND}"}
            elif time.monotonic() - started >= total:
                result = not_run | {"status": "BUDGET_EXHAUSTED", "reason": "total benchmark time budget exhausted"}
            else:
                result = _run_worker({"problem": raw, "solver": solver, "seed": seed},
                                     min(timeout, total - (time.monotonic() - started)), memory_mb)
                result.setdefault("feasible", None)
            records.append(base | result | {"evidence_class": evidence_class(solver, result)})
    groups, summary = _summarize(records)
    exact_rows = groups.get((problem.problem_id, EXACT_REFERENCE_SOLVER_ID), [])
    proven = next((r["objective"] for r in exact_rows if r["proof_status"] == "PROVEN_OPTIMAL"), None)
    for s in summary:
        if s["solver"] != EXACT_REFERENCE_SOLVER_ID:
            s["gap_to_proven_exact"], s["gap_to_proven_exact_status"] = checked_gap(s["objective"], proven)
    payload = {"mode": "external_problem", "problem_path": str(problem_path), "instance_sha256": digest,
               "problem_id": problem.problem_id, "family": problem.problem_type, "exact_search_bound": space,
               "optimality_scope": optimality_scope(problem),
               "tasks": len(raw.get("tasks", raw.get("jobs", []))),
               "logical_variables": sum(len(problem.get_eligible_options(t)) for t in problem.tasks) if allocation else None,
               "feasible_assignment_count": _feasible_assignment_count(problem, space),
               "solvers": list(solvers), "seed": seed, "repeats": repeats, "timeout_seconds": timeout,
               "total_budget_seconds": total, "memory_limit_mb": memory_mb, "memory_limit_enforced": sys.platform == "linux",
               "measurement_scope": "worker solver plus independent validation; process_wall includes startup; ru_maxrss is process peak; timed out CPU/memory unavailable",
               "platform": platform.platform(), "python": platform.python_version(),
               "records": records, "summary": summary}
    if lower_bound:
        payload["lower_bound_result"] = bound = _isolated_lower_bound(raw, timeout, memory_mb)
        lower = bound["lower_bound"]
        tolerance = RELATIVE_TOLERANCE * max(1.0, abs(lower)) if lower is not None else 0.0
        # A validated objective below the bound means the bound (or a validator) is wrong: never report gaps then.
        if lower is not None and any(r["status"] == "SUCCESS" and r["objective"] < lower - tolerance for r in records):
            bound.update(bound_status="CONTRADICTED", reason="a validated objective is below the lower bound",
                         rejected_lower_bound=lower, lower_bound=None)
        for s in summary:
            s.update({"lower_bound": bound["lower_bound"], "lower_bound_method": bound["lower_bound_method"],
                      "bound_status": bound["bound_status"]} | gap_fields(s["objective"], bound))
    return payload


def _isolated_lower_bound(raw, timeout, memory_mb):
    """LP bound in the same session-isolated, memory-limited worker and wall timeout as solver runs."""
    result = _run_worker({"problem": raw, "bound": True, "time_limit": timeout}, timeout, memory_mb)
    keys = ("lower_bound", "lp_objective", "certificate_gap", "reason", "wall_seconds", "cpu_seconds",
            "peak_memory_mb", "process_wall_seconds")
    return {k: result.get(k) for k in keys} | {"lower_bound_method": result.get("lower_bound_method", LOWER_BOUND_METHOD),
                                               "bound_status": result["bound_status"] if "bound_status" in result else result["status"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("reports"))
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=5)
    parser.add_argument("--total", type=float, default=120)
    parser.add_argument("--memory-mb", type=int, default=768)
    parser.add_argument("--problem", type=Path, action="append",
                        help="benchmark an external JSON instance instead of the generated datasets; repeat for a comparison set")
    parser.add_argument("--lower-bound", action="store_true",
                        help="with --problem: add a certified LP-relaxation lower bound and gaps to it")
    parser.add_argument("--solvers", help="comma-separated solver ids for --problem (default: exact_reference,classical_heuristic)")
    args = parser.parse_args()
    if args.worker:
        worker()
    else:
        if args.repeats < 3 or args.timeout <= 0 or args.total <= 0 or args.memory_mb < 128:
            parser.error("repeats >= 3, positive time budgets and memory >= 128 MiB required")
        if args.problem is None:
            if args.solvers is not None or args.lower_bound:
                parser.error("--solvers and --lower-bound require --problem")
            run(args.output, args.seed, args.repeats, args.timeout, args.total, args.memory_mb)
            return
        if args.lower_bound and args.memory_mb < LOWER_BOUND_MIN_MEMORY_MB:
            parser.error(
                f"--lower-bound requires --memory-mb >= {LOWER_BOUND_MIN_MEMORY_MB} "
                f"to protect against SciPy HiGHS virtual address space exhaustion (configured: {args.memory_mb} MiB)"
            )
        solvers = [s.strip() for s in (args.solvers or "exact_reference,classical_heuristic").split(",")]
        runner = run_external if len(args.problem) == 1 else run_external_set
        try:
            payload, target = runner(args.problem[0] if len(args.problem) == 1 else args.problem, solvers, args.output,
                                     args.seed, args.repeats, args.timeout, args.total, args.memory_mb, args.lower_bound)
        except (ProblemValidationError, SolverExecutionError) as exc:
            parser.error(str(exc))
        for inst in payload.get("instances", [payload]):
            for s in inst["summary"]:
                print(f"{inst['problem_id']} {s['solver']}: success_rate={s['success_rate']:.0%} objective={s['objective']} "
                      f"deterministic={s['deterministic']} gap_to_proven_exact={s.get('gap_to_proven_exact')}"
                      + (f" lower_bound={s['lower_bound']} bound_status={s['bound_status']} gap_to_lower_bound={s['gap_to_lower_bound']}"
                         if "bound_status" in s else ""))
        print(f"wrote {target}")


if __name__ == "__main__":
    main()
