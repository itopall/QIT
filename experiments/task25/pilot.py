"""Task 25 synthetic, local, reproducible pilot runner; no solver changes."""

import argparse
import hashlib
import json
import math
import os
import platform
import random
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from qit_solver import __version__
from qit_solver.classical_heuristic import DEFAULT_HEURISTIC_SEEDS
from qit_solver.model import parse_problem_dict
from qit_solver.scheduling import (ScheduledJob, SchedulingCandidate,
                                   estimate_exact_complexity, validate_scheduling_candidate)
from qit_solver.selector import compute_exact_search_space
from qit_solver.service import solve
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

HERE = Path(__file__).resolve().parent
INPUT = HERE / "inputs"
RAW = HERE / "raw"
REPORTS = ROOT / "reports"
TIMEOUT = 15


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate():
    specs = []
    for i, n in enumerate([4, 5, 5, 7, 8, 9, 10, 11, 12, 13], 1):
        rng = random.Random(25000 + i)
        tasks = [f"T{k:02}" for k in range(n)]
        resources = ["W1", "W2", "W3"]
        rates = {r: rng.randint(18, 33) for r in resources}
        hours = {t: rng.randint(1, 5) for t in tasks}
        problem = {
            "problem_id": f"W{i:02}", "problem_type": "constrained_resource_allocation",
            "tasks": tasks, "resources": resources,
            "capacities": {r: math.ceil(n / 3) for r in resources},
            "cost_matrix": {t: {r: hours[t] * rates[r] + rng.randint(0, 8)
                                for r in resources} for t in tasks},
            "drop_enabled": False,
            "task_eligibility": {t: resources[:] for t in tasks},
        }
        tier = "small" if i <= 3 else "medium" if i <= 6 else "hard"
        ref = {t: resources[k % 3] for k, t in enumerate(tasks)}
        specs.append((problem, tier, 25000 + i, ref))
    for i, (n, m) in enumerate([(3, 2), (4, 2), (4, 3), (5, 2), (5, 2), (6, 2),
                                 (7, 2), (7, 3), (8, 2), (9, 2)], 1):
        rng = random.Random(26000 + i)
        jobs = [f"J{k:02}" for k in range(n)]
        machines = [f"M{k+1}" for k in range(m)]
        problem = {
            "problem_id": f"S{i:02}", "problem_type": "parallel_machine_scheduling",
            "jobs": jobs, "machines": machines,
            "processing_times": {j: {machine: rng.randint(2, 11) for machine in machines}
                                 for j in jobs},
            "job_eligibility": {j: machines[:] for j in jobs},
            "release_times": {j: rng.randint(0, 3) for j in jobs},
        }
        tier = "small" if i <= 3 else "medium" if i <= 6 else "hard"
        # Fixed round-robin list schedule, independent of the QIT solver selector.
        available = {machine: 0 for machine in machines}
        ref = []
        for k, j in enumerate(jobs):
            machine = machines[k % m]
            start = max(available[machine], problem["release_times"][j])
            end = start + problem["processing_times"][j][machine]
            ref.append({"job_id": j, "machine_id": machine,
                        "start_time": start, "completion_time": end})
            available[machine] = end
        specs.append((problem, tier, 26000 + i, ref))
    entries = []
    for problem, tier, seed, ref in specs:
        path = INPUT / (problem["problem_id"] + ".json")
        dump(path, problem)
        parsed = parse_problem_dict(json.loads(path.read_text(encoding="utf-8")))
        if parse_problem_dict(parsed.to_dict()).to_dict() != parsed.to_dict():
            raise RuntimeError(f"Canonical round trip failed: {path}")
        complexity = (compute_exact_search_space(parsed) if problem["problem_type"] ==
                      "constrained_resource_allocation" else estimate_exact_complexity(parsed))
        entries.append({"id": problem["problem_id"], "family": problem["problem_type"],
                        "tier": tier, "generation_seed": seed,
                        "path": str(path.relative_to(ROOT)), "sha256": digest(path),
                        "exact_complexity": complexity, "reference_plan": ref})
    return entries


def independently_validate(problem, solution, objective, solver):
    if problem.problem_type == "constrained_resource_allocation":
        report = validate_candidate_solution(problem, CandidateAssignment(solution, objective))
    else:
        report = validate_scheduling_candidate(problem, SchedulingCandidate(
            [ScheduledJob(**job) for job in solution], solver, reported_makespan=objective))
    return report.to_dict()


def worker(entry, method):
    problem = parse_problem_dict(json.loads((ROOT / entry["path"]).read_text(encoding="utf-8")))
    if method == "reference":
        solution = entry["reference_plan"]
        if problem.problem_type == "constrained_resource_allocation":
            objective = sum(problem.get_cost(t, solution[t]) for t in problem.tasks)
        else:
            objective = max(job["completion_time"] for job in solution)
        selected = "fixed_round_robin"
        metadata = {"method": "fixed_round_robin"}
    else:
        result = solve(problem, solver_id=method)
        selected = result.solver_id if problem.problem_type == "constrained_resource_allocation" else result.selected_solver
        solution = result.assignment if problem.problem_type == "constrained_resource_allocation" else result.solution
        objective = result.recalculated_objective if problem.problem_type == "constrained_resource_allocation" else result.objective_value
        metadata = result.metadata
    return {"solution": solution, "objective": objective, "selected_solver": selected,
            "metadata": metadata, "validator": independently_validate(problem, solution, objective, selected)}


def execute(entry, method, repeat):
    stem = f'{entry["id"]}_{method}_{repeat}'
    command = [sys.executable, str(Path(__file__).resolve()), "--worker", entry["id"], method]
    env = os.environ.copy()
    for key in ("OPENAI_API_KEY", "QIT_RUN_OPENAI_LIVE", "PYTHONPATH"):
        env.pop(key, None)
    start = time.perf_counter_ns()
    try:
        run = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, timeout=TIMEOUT)
        elapsed = (time.perf_counter_ns() - start) / 1e9
        (RAW / f"{stem}.stdout.json").write_text(run.stdout, encoding="utf-8")
        (RAW / f"{stem}.stderr.txt").write_text(run.stderr, encoding="utf-8")
        if run.returncode:
            return {"status": "ERROR", "error_class": "PROCESS_EXIT", "exit_code": run.returncode,
                    "duration_s": elapsed, "raw_stem": stem}
        payload = json.loads(run.stdout)
        if payload.get("status") != "SUCCESS":
            return {"status": "ERROR", "error_class": payload.get("error_class", "WORKER_ERROR"),
                    "error": payload.get("error"), "duration_s": elapsed, "raw_stem": stem}
        output = payload["output"]
        problem = parse_problem_dict(json.loads((ROOT / entry["path"]).read_text(encoding="utf-8")))
        report = independently_validate(problem, output["solution"], output["objective"], output["selected_solver"])
        dump(RAW / f"{stem}.validator.json", report)
        okay = (report["validation_status"], report["objective_integrity_status"]) == ("VALID", "MATCH")
        return {"status": "SUCCESS" if okay else "VALIDATION_FAILED", "duration_s": elapsed,
                "objective": report["recalculated_objective"], "selected_solver": output["selected_solver"],
                "solution": output["solution"], "validator": report, "raw_stem": stem,
                "metadata": output["metadata"]}
    except subprocess.TimeoutExpired as exc:
        elapsed = (time.perf_counter_ns() - start) / 1e9
        (RAW / f"{stem}.stdout.json").write_bytes(exc.stdout or b"")
        (RAW / f"{stem}.stderr.txt").write_bytes(exc.stderr or b"")
        return {"status": "TIMEOUT", "error_class": "TIMEOUT", "duration_s": elapsed,
                "raw_stem": stem}


def main():
    entries = generate()
    manifest = {"schema": 1, "release": __version__, "head": subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "environment": {"python": sys.version, "python_executable": sys.executable,
                        "platform": platform.platform(),
                        "machine": platform.machine(), "processor": platform.processor(),
                        "cpu_count": os.cpu_count()},
        "heuristic_seeds": DEFAULT_HEURISTIC_SEEDS, "worker_timeout_s": TIMEOUT,
        "generation_command": "python3 experiments/task25/pilot.py",
        "trial_command_template": "<sys.executable> experiments/task25/pilot.py --worker <instance_id> <method>",
        "methods": ["reference", "auto", "exact_reference", "classical_heuristic"],
        "auto_exact_threshold": 10000, "exact_safety_bound": 50000,
        "entries": entries}
    dump(REPORTS / "task25_pilot_manifest.json", manifest)
    results = []
    for entry in entries:
        trials = {}
        for method in ("reference", "auto", "exact_reference", "classical_heuristic"):
            if method == "exact_reference" and entry["exact_complexity"] > 50000:
                trials[method] = {"status": "SKIPPED", "reason":
                                  f'estimated complexity {entry["exact_complexity"]} exceeds safety bound 50000'}
                continue
            trials[method] = execute(entry, method, 1)
            if trials[method]["status"] == "SUCCESS":
                replay = execute(entry, method, 2)
                trials[method]["repeat"] = {"status": replay["status"],
                    "duration_s": replay["duration_s"], "raw_stem": replay["raw_stem"],
                    "same_solution": replay.get("solution") == trials[method].get("solution"),
                    "same_objective": replay.get("objective") == trials[method].get("objective"),
                    "selected_solver": replay.get("selected_solver")}
        reference = trials["reference"]
        for method, trial in trials.items():
            if method != "reference" and trial["status"] == "SUCCESS" and reference["status"] == "SUCCESS":
                trial["delta_from_reference"] = trial["objective"] - reference["objective"]
        results.append({"id": entry["id"], "family": entry["family"], "tier": entry["tier"],
                        "input_sha256": entry["sha256"], "trials": trials})
        print(f'{entry["id"]}: ' + ', '.join(f'{m}={t["status"]}' for m,t in trials.items()), flush=True)
        dump(REPORTS / "task25_pilot_results.json", {"schema": 1, "results": results})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", nargs=2)
    args = parser.parse_args()
    if args.worker:
        try:
            all_entries = json.loads((REPORTS / "task25_pilot_manifest.json").read_text(encoding="utf-8"))["entries"]
            entry = next(e for e in all_entries if e["id"] == args.worker[0])
            print(json.dumps({"status": "SUCCESS", "output": worker(entry, args.worker[1])}, sort_keys=True))
        except Exception as exc:
            print(json.dumps({"status": "ERROR", "error_class": type(exc).__name__, "error": str(exc)}))
    else:
        main()
