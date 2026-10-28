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
from typing import Any, Dict, List, Optional, Sequence, Tuple

from qit_solver.constants import (
    BENCHMARK_SOLVER_MODES,
    CANONICAL_SCALING_MATRIX_SLOTS,
    CLASSICAL_HEURISTIC_SOLVER_ID,
    CP_SAT_SOLVER_ID,
    EXACT_REFERENCE_SOLVER_ID,
    QUANTUM_LOCAL_SOLVER_ID,
    QUANTUM_RAW_SOLVER_ID,
    QUANTUM_REPAIRED_SOLVER_ID,
    RANDOM_RAW_SOLVER_ID,
    RANDOM_REPAIRED_SOLVER_ID,
    STOCHASTIC_SOLVER_IDS,
)
from qit_solver.exceptions import ProblemValidationError, SolutionValidationError, SolverExecutionError
from qit_solver.lower_bound import (GAP_INCONSISTENT_NEGATIVE, METHOD as LOWER_BOUND_METHOD, RELATIVE_TOLERANCE,
                                    checked_gap, gap_fields, lp_lower_bound)
from qit_solver.model import parse_problem_dict
from qit_solver.optimality import PROVEN_OPTIMAL, optimality_scope, proof_status, reported_solver_status
from qit_solver.quantum_search import (
    DEFAULT_BETA_GRID,
    DEFAULT_GAMMA_GRID,
    DEFAULT_QUANTUM_STRATEGY,
)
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


def resolve_stochastic_sample_budget(
    solver_id: str,
    requested_total_shots: int,
    quantum_config: Optional[Dict[str, Any]] = None,
) -> Tuple[int, int, int]:
    """Resolve exact sample budget allocation for stochastic solvers in benchmark execution.

    Parameters:
        solver_id: The identifier of the solver being executed.
        requested_total_shots: Total sampling budget requested across the entire solver trial.
        quantum_config: Optional solver configuration dictionary.

    Returns:
        (shots_per_configuration, parameter_configuration_count, requested_total_shots)

    Raises:
        SolverExecutionError: If budget cannot be distributed evenly across parameter configurations.
    """
    if not isinstance(requested_total_shots, int) or isinstance(requested_total_shots, bool) or requested_total_shots <= 0:
        raise SolverExecutionError(f"Requested total sample budget must be a positive integer, got {requested_total_shots!r}")

    # Random solvers do not use parameter search grids; total budget is sampled directly
    if solver_id in (RANDOM_RAW_SOLVER_ID, RANDOM_REPAIRED_SOLVER_ID):
        return requested_total_shots, 1, requested_total_shots

    # Quantum solvers (quantum_local, quantum_raw, quantum_repaired)
    cfg = quantum_config or {}
    strategy = cfg.get("quantum_strategy", DEFAULT_QUANTUM_STRATEGY)
    if strategy not in ("fixed", "parameter_search"):
        raise SolverExecutionError(f"quantum_strategy must be 'fixed' or 'parameter_search', got {strategy!r}")

    if strategy == "fixed":
        num_configs = 1
    else:
        gamma_grid = tuple(cfg.get("gamma_grid", DEFAULT_GAMMA_GRID))
        beta_grid = tuple(cfg.get("beta_grid", DEFAULT_BETA_GRID))
        if not gamma_grid or not beta_grid:
            raise SolverExecutionError("parameter grids must not be empty")
        pairs = [(float(g), float(b)) for g in gamma_grid for b in beta_grid]
        if len(set(pairs)) != len(pairs):
            raise SolverExecutionError("parameter grid contains duplicate configurations")
        num_configs = len(pairs)

    if num_configs <= 0:
        raise SolverExecutionError(f"Effective parameter configuration count must be positive, got {num_configs}")

    if requested_total_shots < num_configs:
        raise SolverExecutionError(
            f"Requested total sample budget ({requested_total_shots}) is smaller than parameter configuration count ({num_configs})."
        )

    if requested_total_shots % num_configs != 0:
        remainder = requested_total_shots % num_configs
        raise SolverExecutionError(
            f"Requested total sample budget ({requested_total_shots}) cannot be evenly distributed across "
            f"{num_configs} parameter configurations without remainder ({remainder})."
        )

    shots_per_config = requested_total_shots // num_configs
    return shots_per_config, num_configs, requested_total_shots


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
        solver_id = request["solver"]
        q_cfg: Dict[str, Any] = {}
        if "seed" in request:
            q_cfg["seed"] = request["seed"]
        if "max_repair_nodes" in request:
            q_cfg["max_repair_nodes"] = request["max_repair_nodes"]
        if "gamma_grid" in request:
            q_cfg["gamma_grid"] = request["gamma_grid"]
        if "beta_grid" in request:
            q_cfg["beta_grid"] = request["beta_grid"]
        if "quantum_strategy" in request:
            q_cfg["quantum_strategy"] = request["quantum_strategy"]

        if solver_id in (QUANTUM_RAW_SOLVER_ID, "quantum_raw"):
            q_cfg["enable_classical_repair"] = False
        elif solver_id in (QUANTUM_REPAIRED_SOLVER_ID, "quantum_repaired"):
            q_cfg["enable_classical_repair"] = True
        elif solver_id in (RANDOM_RAW_SOLVER_ID, "random_raw"):
            q_cfg["enable_classical_repair"] = False
        elif solver_id in (RANDOM_REPAIRED_SOLVER_ID, "random_repaired"):
            q_cfg["enable_classical_repair"] = True

        is_stochastic = solver_id in STOCHASTIC_SOLVER_IDS
        if is_stochastic and "shots" in request:
            shots_per_cfg, num_configs, req_total_shots = resolve_stochastic_sample_budget(
                solver_id=solver_id,
                requested_total_shots=request["shots"],
                quantum_config=q_cfg,
            )
            q_cfg["shots"] = shots_per_cfg
        elif "shots" in request:
            shots_per_cfg = request["shots"]
            num_configs = None
            req_total_shots = request["shots"]
            q_cfg["shots"] = request["shots"]
        else:
            shots_per_cfg = None
            num_configs = None
            req_total_shots = None

        registry = create_default_registry(include_controls=True)
        try:
            result = solve(
                problem,
                solver_id=solver_id,
                registry=registry,
                quantum_config=q_cfg if q_cfg else None,
            )
            data = result.to_dict()
        except SolutionValidationError:
            adapter = registry.get(solver_id)
            cand = adapter.solve(problem, config=q_cfg if q_cfg else None)
            data = {
                "assignment": cand.assignment,
                "solver_reported_objective": cand.solver_reported_objective,
                "solver_status": cand.solver_status,
                "metadata": cand.metadata,
            }
            result = None

        # Recreate a candidate and independently recheck the allocation output.
        if problem.problem_type == "constrained_resource_allocation":
            independent = validate_candidate_solution(problem, CandidateAssignment(
                data["assignment"], data["solver_reported_objective"], solver_id=solver_id))
            verified = independent.is_feasible and independent.is_structurally_valid and independent.objective_integrity_status == "MATCH"
            objective = independent.recalculated_objective
        else:
            from qit_solver.scheduling import ScheduledJob, SchedulingCandidate, validate_scheduling_candidate
            entries = [ScheduledJob(**entry) for entry in data["solution"]]
            independent = validate_scheduling_candidate(problem, SchedulingCandidate(
                entries, request["solver"], reported_solver_status(data) or "UNKNOWN", data["objective_value"]))
            verified = independent.is_feasible and independent.is_structurally_valid and independent.objective_integrity_status == "MATCH"
            objective = independent.recalculated_objective
        solver_status = reported_solver_status(data) or data.get("solver_status") or "UNKNOWN"
        meta = data.get("metadata") or {}
        provenance = meta.get("provenance")
        raw_feasible_shots = meta.get("raw_feasible_shots")
        raw_feasible_rate = meta.get("raw_feasible_rate")
        repaired_candidate_count = meta.get("repaired_candidate_count")
        repaired_success_rate = meta.get("repaired_success_rate")
        best_raw_objective = meta.get("best_raw_objective")
        best_repaired_objective = meta.get("best_repaired_objective")
        unique_feasible_assignments = meta.get("unique_feasible_assignments")
        quantum_sim_time = meta.get("quantum_simulation_time")
        random_samp_time = meta.get("sampling_time_seconds") or meta.get("random_sampling_time")
        classical_rep_time = meta.get("classical_repair_execution_time")

        actual_total_shots = meta.get("total_shots")
        actual_configs = meta.get("parameter_configurations_evaluated") or num_configs
        actual_shots_per_cfg = meta.get("shots_per_configuration") or meta.get("shots") or shots_per_cfg

        if is_stochastic:
            budget_match_status = "MATCH" if (actual_total_shots is not None and actual_total_shots == req_total_shots) else "MISMATCH"
        else:
            budget_match_status = "NOT_APPLICABLE"

        payload = {
            "status": "SUCCESS" if verified else "INVALID",
            "solver_status": solver_status,
            "validator_status": independent.validation_status,
            "objective": objective if verified else None,
            "signature": hashlib.sha256(json.dumps(data.get("assignment", data.get("solution")), sort_keys=True).encode()).hexdigest() if verified else None,
            "proof_status": proof_status(problem, result, independent) if verified else "NONE",
            "reason": None if verified else str(independent.error_messages),
            "provenance": provenance,
            "raw_feasible_shots": raw_feasible_shots,
            "raw_feasible_rate": raw_feasible_rate,
            "repaired_candidate_count": repaired_candidate_count,
            "repaired_success_rate": repaired_success_rate,
            "best_raw_objective": best_raw_objective,
            "best_repaired_objective": best_repaired_objective,
            "unique_feasible_assignments": unique_feasible_assignments,
            "quantum_simulation_time": quantum_sim_time,
            "random_sampling_time": random_samp_time,
            "classical_repair_time": classical_rep_time,
            "requested_total_shots": req_total_shots,
            "actual_total_shots": actual_total_shots,
            "parameter_configuration_count": actual_configs,
            "shots_per_configuration": actual_shots_per_cfg,
            "budget_match_status": budget_match_status,
        }
        if "seed" in request:
            payload["feasible"] = independent.is_feasible and independent.is_structurally_valid
    except Exception as exc:
        payload = {
            "status": "ERROR", "solver_status": "ERROR", "validator_status": "NOT_RUN",
            "objective": None, "signature": None, "proof_status": "NONE", "reason": f"{type(exc).__name__}: {exc}",
            "provenance": None, "raw_feasible_shots": None, "raw_feasible_rate": None,
            "repaired_candidate_count": None, "repaired_success_rate": None,
            "best_raw_objective": None, "best_repaired_objective": None,
            "unique_feasible_assignments": None,
            "quantum_simulation_time": None, "random_sampling_time": None,
            "classical_repair_time": None,
            "requested_total_shots": request.get("shots"),
            "actual_total_shots": None,
            "parameter_configuration_count": None,
            "shots_per_configuration": None,
            "budget_match_status": "ERROR",
        }
    payload.update(wall_seconds=time.perf_counter() - start_wall, cpu_seconds=time.process_time() - start_cpu,
                   peak_memory_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
    print(json.dumps(payload, allow_nan=False))


def _run_worker(request, limit, memory_mb):
    """Run one solve in a fresh session-isolated, address-space-limited worker process."""
    begin = time.monotonic()
    env = os.environ.copy()
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", NUMEXPR_NUM_THREADS="1",
               RAYON_NUM_THREADS="1", MALLOC_ARENA_MAX="2")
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
                       "cpu_seconds": None, "peak_memory_mb": None, "provenance": None,
                       "raw_feasible_shots": None, "raw_feasible_rate": None,
                       "repaired_candidate_count": None, "repaired_success_rate": None,
                       "best_raw_objective": None, "best_repaired_objective": None,
                       "unique_feasible_assignments": None, "quantum_simulation_time": None,
                       "random_sampling_time": None, "classical_repair_time": None,
                       "requested_total_shots": None, "actual_total_shots": None,
                       "parameter_configuration_count": None, "shots_per_configuration": None,
                       "budget_match_status": None}.items():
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
    if result.get("status") != "SUCCESS":
        return "NO_VALID_SOLUTION"
    # The worker's shared proof rule already requires exact_reference or cp_sat with certified proof; contradictory rows never upgrade.
    if result.get("proof_status") == PROVEN_OPTIMAL and solver in (EXACT_REFERENCE_SOLVER_ID, CP_SAT_SOLVER_ID):
        return "VALIDATED_PROVEN_OPTIMAL"
    if solver == CP_SAT_SOLVER_ID:
        return "VALIDATED_FEASIBLE_CP_SAT"
    if solver in (QUANTUM_LOCAL_SOLVER_ID, QUANTUM_RAW_SOLVER_ID, QUANTUM_REPAIRED_SOLVER_ID):
        return "VALIDATED_FEASIBLE_LOCAL_SIMULATOR"
    if solver in (RANDOM_RAW_SOLVER_ID, RANDOM_REPAIRED_SOLVER_ID):
        return "VALIDATED_FEASIBLE_RANDOM_CONTROL"
    return "VALIDATED_FEASIBLE_HEURISTIC"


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
    registry = create_default_registry(include_controls=True)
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
    registry = create_default_registry(include_controls=True)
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


def load_canonical_scaling_matrix(
    catalog_path: Path = Path("sources/QIT_M2_INSTANCES.json"),
    slots: Optional[Sequence[str]] = None,
) -> Dict[str, Dict[str, Any]]:
    """Load canonical scaling matrix slots from sealed catalog without modifying fixtures."""
    target_slots = list(slots or CANONICAL_SCALING_MATRIX_SLOTS)
    if not catalog_path.exists():
        raise FileNotFoundError(f"Sealed catalog not found at {catalog_path}")
    raw_catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    instances = raw_catalog.get("instances", {})
    matrix = {}
    for slot in target_slots:
        if slot not in instances:
            raise KeyError(f"Slot {slot} not present in catalog {catalog_path}")
        matrix[slot] = instances[slot]
    return matrix


def _scaling_markdown(payload: Dict[str, Any]) -> str:
    fmt = lambda x: "—" if x is None else (f"{x:.4f}" if isinstance(x, float) else str(x))
    fmt_pct = lambda x: "—" if x is None else f"{x:.1%}"

    lines = [
        "# Canonical Scaling Matrix Benchmark",
        "",
        "> [!IMPORTANT]",
        f"> **Fairness Disclosure:** {payload['fairness_notice']}",
        "",
        f"**Solvers:** {', '.join(payload['solvers'])}  ",
        f"**Slots:** {', '.join(payload['slots'])}  ",
        f"**Seed:** `{payload['seed']}` | **Repeats:** {payload['repeats']} | **Shots:** {payload['shots']} | **Repair Limit:** {payload['repair_search_limit']} nodes  ",
        f"**Platform:** `{payload['platform']}`; Python `{payload['python']}`  ",
        "",
        "## Summary Matrix",
        "",
        "| Slot | N | Qubits | Pressure | Exact Opt | Solver | Success | Budget | Req Shots | Act Shots | Cfg | Shots/Cfg | Raw Feas % | Rep Feas % | Best Obj | Median Obj | Gap (Abs) | Gap (Rel) | Sim/Samp (s) | Repair (s) | Wall (s) | Evidence Class |",
        "|---|---:|---:|---|---:|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for s in payload["summary"]:
        sim_samp = s["median_quantum_sim_seconds"] if s["median_quantum_sim_seconds"] is not None else s["median_random_sampling_seconds"]
        lines.append(
            f"| {s['slot_id']} | {s['num_tasks']} | {s['logical_qubits']} | {s['pressure_band']} | "
            f"{fmt(s['exact_optimum'])} | {s['solver']} | {s['success_rate']:.0%} | "
            f"{s.get('budget_match_status', '—')} | {fmt(s.get('requested_total_shots'))} | {fmt(s.get('actual_total_shots'))} | "
            f"{fmt(s.get('parameter_configuration_count'))} | {fmt(s.get('shots_per_configuration'))} | "
            f"{fmt_pct(s['mean_raw_feasible_rate'])} | {fmt_pct(s['mean_repaired_success_rate'])} | "
            f"{fmt(s['best_objective'])} | {fmt(s['median_objective'])} | "
            f"{fmt(s['median_gap_abs'])} | {fmt_pct(s['median_gap_rel'])} | "
            f"{fmt(sim_samp)} | {fmt(s['median_classical_repair_seconds'])} | "
            f"{fmt(s['median_wall_seconds'])} | {s['evidence_class']} |"
        )
    lines.extend([
        "",
        "## Methodological Distinctions",
        "- **Native Quantum Sampling (`quantum_raw`):** Raw measurements evaluated directly for feasibility without repair.",
        "- **Quantum + Classical Repair (`quantum_repaired`):** Quantum measurements projected to feasibility via minimum Hamming distance search.",
        "- **Uniform Random Sampling (`random_raw`):** Independent Bernoulli(0.5) sampling across logical assignment space.",
        "- **Random + Classical Repair (`random_repaired`):** Uniform random bitstrings repaired via identical minimum Hamming distance repair operator.",
        "- **Exact Reference (`exact_reference`):** Certified global optimum through exhaustive search space verification.",
        "- **Classical Heuristic (`classical_heuristic`):** Deterministic greedy allocation heuristic.",
    ])
    return "\n".join(lines) + "\n"


def run_scaling_benchmark(
    output: Path = Path("reports"),
    slots: Optional[Sequence[str]] = None,
    solvers: Optional[Sequence[str]] = None,
    seed: int = SEED,
    repeats: int = 3,
    shots: int = 1024,
    repair_search_limit: int = 1000,
    timeout: float = 15.0,
    total: float = 300.0,
    memory_mb: int = 768,
    catalog_path: Path = Path("sources/QIT_M2_INSTANCES.json"),
) -> Tuple[Dict[str, Any], Path, Path]:
    """Execute multi-solver benchmark across the canonical resource-allocation scaling matrix."""
    target_slots = list(slots or CANONICAL_SCALING_MATRIX_SLOTS)
    target_solvers = list(solvers or BENCHMARK_SOLVER_MODES)
    matrix = load_canonical_scaling_matrix(catalog_path=catalog_path, slots=target_slots)
    registry = create_default_registry(include_controls=True)
    _check_solvers(registry, target_solvers)

    # Exact budget pre-flight validation for stochastic solvers
    for s in target_solvers:
        if s in STOCHASTIC_SOLVER_IDS:
            resolve_stochastic_sample_budget(s, shots)

    started = time.monotonic()
    records = []
    catalog_summary = []

    for slot_id in target_slots:
        raw_instance = matrix[slot_id]
        problem = parse_problem_dict(raw_instance)
        digest = hashlib.sha256(json.dumps(raw_instance, sort_keys=True).encode()).hexdigest()
        exact_optimum = raw_instance.get("exact_optimum_objective")
        num_tasks = raw_instance.get("num_tasks", len(problem.tasks))
        logical_vars = raw_instance.get("logical_qubit_count")
        if logical_vars is None:
            logical_vars = sum(len(problem.get_eligible_options(t)) for t in problem.tasks)
        pressure_band = raw_instance.get("pressure_band", "UNKNOWN")

        catalog_summary.append({
            "slot_id": slot_id,
            "problem_id": problem.problem_id,
            "sha256": digest,
            "num_tasks": num_tasks,
            "logical_qubits": logical_vars,
            "pressure_band": pressure_band,
            "exact_optimum_objective": exact_optimum,
        })

        for solver in target_solvers:
            capability = registry.get(solver).can_solve(problem)
            for repeat in range(1, repeats + 1):
                rep_seed = seed + (repeat - 1)
                is_stochastic = solver in (
                    QUANTUM_RAW_SOLVER_ID,
                    QUANTUM_REPAIRED_SOLVER_ID,
                    RANDOM_RAW_SOLVER_ID,
                    RANDOM_REPAIRED_SOLVER_ID,
                    QUANTUM_LOCAL_SOLVER_ID,
                )
                base = {
                    "slot_id": slot_id,
                    "problem_id": problem.problem_id,
                    "num_tasks": num_tasks,
                    "logical_qubits": logical_vars,
                    "pressure_band": pressure_band,
                    "exact_optimum": exact_optimum,
                    "solver": solver,
                    "repeat": repeat,
                    "seed": rep_seed,
                    "shots": shots if is_stochastic else None,
                    "instance_sha256": digest,
                }
                not_run = {
                    "solver_status": "NOT_RUN", "validator_status": "NOT_RUN", "objective": None, "signature": None,
                    "proof_status": "NONE", "feasible": None, "wall_seconds": None, "cpu_seconds": None,
                    "peak_memory_mb": None, "process_wall_seconds": None, "provenance": None,
                    "raw_feasible_shots": None, "raw_feasible_rate": None,
                    "repaired_candidate_count": None, "repaired_success_rate": None,
                    "best_raw_objective": None, "best_repaired_objective": None,
                    "unique_feasible_assignments": None, "quantum_simulation_time": None,
                    "random_sampling_time": None, "classical_repair_time": None,
                    "requested_total_shots": shots if is_stochastic else None,
                    "actual_total_shots": None,
                    "parameter_configuration_count": None,
                    "shots_per_configuration": None,
                    "budget_match_status": "NOT_RUN",
                }
                if not capability.can_solve:
                    result = not_run | {"status": "UNSUPPORTED", "reason": capability.reason}
                elif time.monotonic() - started >= total:
                    result = not_run | {"status": "BUDGET_EXHAUSTED", "reason": "total benchmark time budget exhausted"}
                else:
                    req = {
                        "problem": raw_instance,
                        "solver": solver,
                        "seed": rep_seed,
                        "shots": shots,
                        "max_repair_nodes": repair_search_limit,
                    }
                    remaining_time = max(0.1, total - (time.monotonic() - started))
                    result = _run_worker(req, min(timeout, remaining_time), memory_mb)
                    result.setdefault("feasible", None)

                gap_abs, gap_status = checked_gap(result.get("objective"), exact_optimum)
                gap_rel = None
                if gap_abs is not None:
                    if exact_optimum not in (None, 0):
                        gap_rel = gap_abs / abs(exact_optimum)
                    else:
                        gap_rel = 0.0 if gap_abs == 0.0 else None

                record = base | result | {
                    "evidence_class": evidence_class(solver, result),
                    "optimality_gap_abs": gap_abs,
                    "optimality_gap_rel": gap_rel,
                    "gap_status": gap_status,
                }
                records.append(record)

    groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for r in records:
        groups.setdefault((r["slot_id"], r["solver"]), []).append(r)

    summary = []
    for (slot_id, solver), rows in groups.items():
        ok = [r for r in rows if r["status"] == "SUCCESS"]
        signatures = {(r["status"], r["signature"], r["objective"], r["reason"]) for r in rows}
        first = rows[0]

        ok_objs = [r["objective"] for r in ok if r["objective"] is not None]
        best_obj = min(ok_objs) if ok_objs else None
        median_obj = statistics.median(ok_objs) if ok_objs else None

        ok_gaps_abs = [r["optimality_gap_abs"] for r in ok if r["optimality_gap_abs"] is not None]
        median_gap_abs = statistics.median(ok_gaps_abs) if ok_gaps_abs else None

        ok_gaps_rel = [r["optimality_gap_rel"] for r in ok if r["optimality_gap_rel"] is not None]
        median_gap_rel = statistics.median(ok_gaps_rel) if ok_gaps_rel else None

        executed_walls = [r["wall_seconds"] for r in rows if r.get("wall_seconds") is not None]
        median_wall = statistics.median(executed_walls) if executed_walls else None

        ok_q_sim = [r["quantum_simulation_time"] for r in rows if r.get("quantum_simulation_time") is not None]
        median_q_sim = statistics.median(ok_q_sim) if ok_q_sim else None

        ok_rnd_samp = [r["random_sampling_time"] for r in rows if r.get("random_sampling_time") is not None]
        median_rnd_samp = statistics.median(ok_rnd_samp) if ok_rnd_samp else None

        ok_cls_rep = [r["classical_repair_time"] for r in rows if r.get("classical_repair_time") is not None]
        median_cls_rep = statistics.median(ok_cls_rep) if ok_cls_rep else None

        raw_rates = [r["raw_feasible_rate"] for r in rows if r.get("raw_feasible_rate") is not None]
        mean_raw_rate = statistics.mean(raw_rates) if raw_rates else None

        rep_rates = [r["repaired_success_rate"] for r in rows if r.get("repaired_success_rate") is not None]
        mean_rep_rate = statistics.mean(rep_rates) if rep_rates else None

        summary.append({
            "slot_id": slot_id,
            "problem_id": first["problem_id"],
            "num_tasks": first["num_tasks"],
            "logical_qubits": first["logical_qubits"],
            "pressure_band": first["pressure_band"],
            "exact_optimum": first["exact_optimum"],
            "solver": solver,
            "evidence_class": first["evidence_class"] if ok else "NO_VALID_SOLUTION",
            "runs": len(rows),
            "success_rate": len(ok) / len(rows),
            "deterministic": len(signatures) == 1,
            "best_objective": best_obj,
            "median_objective": median_obj,
            "median_gap_abs": median_gap_abs,
            "median_gap_rel": median_gap_rel,
            "mean_raw_feasible_rate": mean_raw_rate,
            "mean_repaired_success_rate": mean_rep_rate,
            "median_wall_seconds": median_wall,
            "median_quantum_sim_seconds": median_q_sim,
            "median_random_sampling_seconds": median_rnd_samp,
            "median_classical_repair_seconds": median_cls_rep,
            "requested_total_shots": first.get("requested_total_shots"),
            "actual_total_shots": first.get("actual_total_shots"),
            "parameter_configuration_count": first.get("parameter_configuration_count"),
            "shots_per_configuration": first.get("shots_per_configuration"),
            "budget_match_status": first.get("budget_match_status"),
        })

    payload = {
        "mode": "canonical_scaling_matrix",
        "solvers": target_solvers,
        "slots": target_slots,
        "seed": seed,
        "repeats": repeats,
        "shots": shots,
        "repair_search_limit": repair_search_limit,
        "timeout_seconds": timeout,
        "total_budget_seconds": total,
        "memory_limit_mb": memory_mb,
        "memory_limit_enforced": sys.platform == "linux",
        "fairness_notice": (
            "Equal sample counts do not imply equal computational cost. "
            "Quantum simulation executes unitary matrix state operations, while random sampling uses pseudo-random Bernoulli operations. "
            "Classical repair adds branch-and-bound search time. Repaired candidates are classical projections and are never counted as native quantum or random successes."
        ),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "instances": catalog_summary,
        "records": records,
        "summary": summary,
    }

    target_json = output if output.suffix == ".json" else output / "scaling_benchmark.json"
    target_md = target_json.with_suffix(".md")
    target_json.parent.mkdir(parents=True, exist_ok=True)
    target_json.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n")
    target_md.write_text(_scaling_markdown(payload))
    return payload, target_json, target_md


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("reports"))
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=5)
    parser.add_argument("--total", type=float, default=120)
    parser.add_argument("--memory-mb", type=int, default=768)
    parser.add_argument("--scaling-matrix", action="store_true",
                        help="run benchmark across canonical scaling matrix slots")
    parser.add_argument("--slots", help="comma-separated slot IDs for --scaling-matrix (default: canonical 5 slots)")
    parser.add_argument("--shots", type=int, default=1024, help="sample count for stochastic solvers (default: 1024)")
    parser.add_argument("--repair-search-limit", type=int, default=1000, help="node budget for classical repair (default: 1000)")
    parser.add_argument("--problem", type=Path, action="append",
                        help="benchmark an external JSON instance instead of the generated datasets; repeat for a comparison set")
    parser.add_argument("--lower-bound", action="store_true",
                        help="with --problem: add a certified LP-relaxation lower bound and gaps to it")
    parser.add_argument("--solvers", help="comma-separated solver ids for --problem or --scaling-matrix")
    args = parser.parse_args()
    if args.worker:
        worker()
    else:
        if args.repeats < 3 or args.timeout <= 0 or args.total <= 0 or args.memory_mb < 128:
            parser.error("repeats >= 3, positive time budgets and memory >= 128 MiB required")
        if args.scaling_matrix:
            slots = [s.strip() for s in args.slots.split(",")] if args.slots else None
            solvers = [s.strip() for s in args.solvers.split(",")] if args.solvers else None
            payload, json_path, md_path = run_scaling_benchmark(
                output=args.output,
                slots=slots,
                solvers=solvers,
                seed=args.seed,
                repeats=args.repeats,
                shots=args.shots,
                repair_search_limit=args.repair_search_limit,
                timeout=args.timeout,
                total=args.total,
                memory_mb=args.memory_mb,
            )
            for s in payload["summary"]:
                print(f"{s['slot_id']} {s['solver']}: success_rate={s['success_rate']:.0%} "
                      f"best_obj={s['best_objective']} median_gap_abs={s['median_gap_abs']}")
            print(f"wrote {json_path} and {md_path}")
            return
        if args.problem is None:
            if args.solvers is not None or args.lower_bound:
                parser.error("--solvers and --lower-bound require --problem (or --scaling-matrix)")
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
