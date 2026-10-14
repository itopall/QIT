"""Task 31C: Controlled Classical Benchmark Runner.

Executes CP-SAT, DFS, Greedy, and Randomized Search on the 32 frozen Task 31B fixtures.
Adheres strictly to experiments/task31a/ protocol and resource budget.
Zero QAOA evaluations.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import ortools
from ortools.sat.python import cp_model

from experiments.task29b.offline import candidates, overlap
from scripts.task28a_pilot_oracle import check_schedule

TASK31A_DIR = ROOT / "experiments/task31a"
TASK31B_DIR = ROOT / "experiments/task31b"
FIXTURES_31B_DIR = ROOT / "fixtures/task31b"
OUTPUT_DIR = ROOT / "experiments/task31c"

TASK31A_EXPECTED_DIGESTS = {
    "preregistration.md": "617b5ccebf80793ad44eb42d806091a8b2ec987bde59360bb1021a90a15c80de",
    "statistical_analysis_plan.md": "d0b95a3b125893f6ebcdc0d277630e0fc9e86084a9e8f2dc2a67f7f1cc4074fc",
    "fixture_design.md": "363f99b84c362ada76a9c41628798e9834ce6b8c0745d19c8170f2e60a9f273f",
    "resource_budget.md": "d688c1083e80e36484c541a23c206bfbb8ed7c359a2d4ece21b5bd32057e832f",
    "freeze_manifest.md": "5842812a24f5b3e3cf424737b0706a200289e2e1862f3dea8d5540fa6e8d258d",
}

AUTHORIZED_FIXTURES = [f"fixture_{i:02d}" for i in range(1, 33)]


def verify_integrity() -> dict[str, str]:
    """Verify SHA-256 hashes of Task 31A protocol and all 32 Task 31B fixtures."""
    digests = {}

    # Verify Task 31A protocol files
    for filename, expected in TASK31A_EXPECTED_DIGESTS.items():
        path = TASK31A_DIR / filename
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"Task 31A hash mismatch on {filename}: expected {expected}, got {actual}")
        digests[f"task31a_{filename}"] = actual

    # Verify Task 31B fixtures
    sha_manifest = json.loads((FIXTURES_31B_DIR / "sha256.json").read_text(encoding="utf-8"))
    fixture_manifest = json.loads((TASK31B_DIR / "fixture_manifest.json").read_text(encoding="utf-8"))

    if len(sha_manifest) != 32 or len(fixture_manifest["fixtures"]) != 32:
        raise ValueError(f"Expected 32 fixtures in manifests, got {len(sha_manifest)} and {len(fixture_manifest['fixtures'])}")

    for fix_id in AUTHORIZED_FIXTURES:
        if fix_id not in sha_manifest:
            raise ValueError(f"Fixture {fix_id} missing from sha256.json")
        expected_file_hash = sha_manifest[fix_id]["files"]["canonical.json"]
        expected_canonical_hash = sha_manifest[fix_id]["canonical_sha256"]

        cpath = FIXTURES_31B_DIR / fix_id / "canonical.json"
        content = cpath.read_bytes()
        actual_file_hash = hashlib.sha256(content).hexdigest()
        if actual_file_hash != expected_file_hash:
            raise ValueError(f"Fixture {fix_id} file hash mismatch: expected {expected_file_hash}, got {actual_file_hash}")

        obj = json.loads(content.decode("utf-8"))
        canonical_bytes = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        actual_canonical_hash = hashlib.sha256(canonical_bytes).hexdigest()
        if actual_canonical_hash != expected_canonical_hash:
            raise ValueError(f"Fixture {fix_id} canonical hash mismatch: expected {expected_canonical_hash}, got {actual_canonical_hash}")

        digests[f"{fix_id}_sha256"] = actual_canonical_hash

    return digests


def solve_cp_sat(problem: dict, threshold_t: int) -> dict:
    """Solve via OR-Tools CP-SAT with exact protocol constraints."""
    cand_list = candidates(problem, threshold_t)
    model = cp_model.CpModel()
    x = {}
    intervals_by_machine = {m: [] for m in problem["machines"]}

    # Fixed intervals for machine maintenance
    for m in problem["machines"]:
        cal = problem["machine_calendars"][m]
        for s_m, e_m in cal.get("maintenance", []):
            maint_iv = model.NewIntervalVar(s_m, e_m - s_m, e_m, f"maint_{m}_{s_m}_{e_m}")
            intervals_by_machine[m].append(maint_iv)

    # Optional intervals for task candidates
    for c in cand_list:
        j, m, s, e = c
        var = model.NewBoolVar(f"x_{j}_{m}_{s}_{e}")
        x[c] = var
        iv = model.NewOptionalIntervalVar(s, e - s, e, var, f"opt_{j}_{m}_{s}_{e}")
        intervals_by_machine[m].append(iv)

    # Exactly one candidate per job
    for j in problem["jobs"]:
        model.AddExactlyOne([x[c] for c in cand_list if c[0] == j])

    # No overlap per machine
    for m in problem["machines"]:
        model.AddNoOverlap(intervals_by_machine[m])

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 10.0
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 20271101

    t0 = time.perf_counter()
    status = solver.Solve(model)
    wall_time = solver.WallTime()
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    status_name = solver.StatusName(status)
    det_time = getattr(solver, "deterministic_time", None)
    branches = solver.NumBranches()

    solution = None
    makespan = None
    oracle_errors = []
    solved = status in (cp_model.OPTIMAL, cp_model.FEASIBLE)

    if solved:
        solution = [
            {"job_id": c[0], "machine_id": c[1], "start_time": c[2], "completion_time": c[3]}
            for c in cand_list
            if solver.BooleanValue(x[c])
        ]
        makespan = max(item["completion_time"] for item in solution)
        oracle_errors = check_schedule(problem, solution)
        if oracle_errors:
            status_name = "ORACLE_VALIDATION_FAILED"
            solved = False
    elif status == cp_model.INFEASIBLE:
        status_name = "INFEASIBLE"
    elif status == cp_model.UNKNOWN:
        if wall_time >= 10.0:
            status_name = "TIMEOUT"
        else:
            status_name = "UNKNOWN"

    return {
        "algorithm": "cp_sat",
        "solver_version": f"ortools {ortools.__version__}",
        "solved": solved,
        "solver_status": status_name,
        "solution_type": "FEASIBLE_SATISFACTION_NO_OBJECTIVE" if solved else "NONE",
        "is_optimal_makespan_proof": False,
        "wall_time_seconds": wall_time,
        "elapsed_ms": elapsed_ms,
        "deterministic_time": det_time,
        "num_branches": branches,
        "makespan": makespan,
        "solution": solution,
        "oracle_validated": len(oracle_errors) == 0 and solved,
        "oracle_errors": oracle_errors,
    }


def solve_dfs(problem: dict, threshold_t: int) -> dict:
    """Solve via depth-first backtracking search (5.0s timeout)."""
    cand_list = candidates(problem, threshold_t)
    groups = {j: [c for c in cand_list if c[0] == j] for j in problem["jobs"]}
    order = sorted(problem["jobs"], key=lambda j: (len(groups[j]), j))
    selected = []
    nodes = 0
    witness = None
    timeout = False
    t0 = time.perf_counter()

    def dfs(depth: int) -> bool:
        nonlocal nodes, witness, timeout
        nodes += 1
        if time.perf_counter() - t0 > 5.0:
            timeout = True
            return True
        if depth == len(order):
            witness = list(selected)
            return True
        for row in sorted(groups[order[depth]], key=lambda item: (item[3], item[2], item[1])):
            if all(not overlap(row, other) for other in selected):
                selected.append(row)
                if dfs(depth + 1):
                    return True
                selected.pop()
        return False

    dfs(0)
    wall_time_ms = (time.perf_counter() - t0) * 1000.0

    if timeout:
        status = "TIMEOUT"
        solved = False
        solution = None
        makespan = None
        oracle_errors = ["TIMEOUT_AFTER_5S"]
    else:
        solved = witness is not None
        status = "FEASIBLE" if solved else "INFEASIBLE"
        solution = (
            [{"job_id": c[0], "machine_id": c[1], "start_time": c[2], "completion_time": c[3]} for c in witness]
            if solved
            else None
        )
        makespan = max(item["completion_time"] for item in solution) if solved else None
        oracle_errors = check_schedule(problem, solution) if solved else ["NO_SOLUTION"]

    return {
        "algorithm": "dfs",
        "solved": solved,
        "status": status,
        "wall_time_ms": wall_time_ms,
        "nodes_explored": nodes,
        "makespan": makespan,
        "solution": solution,
        "oracle_validated": len(oracle_errors) == 0 and solved,
        "oracle_errors": oracle_errors if not solved else [],
    }


def solve_greedy(problem: dict, threshold_t: int) -> dict:
    """Solve via canonical single-pass earliest-finish greedy heuristic (5.0s timeout)."""
    cand_list = candidates(problem, threshold_t)
    groups = {j: [c for c in cand_list if c[0] == j] for j in problem["jobs"]}
    order = sorted(problem["jobs"], key=lambda j: (len(groups[j]), j))
    selected = []
    t0 = time.perf_counter()

    for j in order:
        if time.perf_counter() - t0 > 5.0:
            return {
                "algorithm": "greedy",
                "solved": False,
                "status": "TIMEOUT",
                "wall_time_ms": (time.perf_counter() - t0) * 1000.0,
                "makespan": None,
                "solution": None,
                "oracle_validated": False,
                "oracle_errors": ["TIMEOUT_AFTER_5S"],
            }
        ranked = sorted(groups[j], key=lambda row: (row[3], row[2], row[1]))
        found = next((row for row in ranked if all(not overlap(row, other) for other in selected)), None)
        if found is None:
            break
        selected.append(found)

    wall_time_ms = (time.perf_counter() - t0) * 1000.0
    solved = len(selected) == len(order)
    status = "SOLVED" if solved else "UNSOLVED"
    solution = (
        [{"job_id": c[0], "machine_id": c[1], "start_time": c[2], "completion_time": c[3]} for c in selected]
        if solved
        else None
    )
    makespan = max(item["completion_time"] for item in solution) if solved else None
    oracle_errors = check_schedule(problem, solution) if solved else ["INCOMPLETE_ASSIGNMENT"]

    return {
        "algorithm": "greedy",
        "solved": solved,
        "status": status,
        "wall_time_ms": wall_time_ms,
        "makespan": makespan,
        "solution": solution,
        "oracle_validated": len(oracle_errors) == 0 and solved,
        "oracle_errors": oracle_errors if not solved else [],
    }


def wilson_ci(successes: int, total: int, z: float = 1.95996398454) -> list[float]:
    """Compute 95% Wilson score confidence interval."""
    if total == 0:
        return [0.0, 0.0]
    p = successes / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    spread = (z * math.sqrt((p * (1.0 - p) / total) + ((z * z) / (4.0 * total * total)))) / denom
    return [max(0.0, center - spread), min(1.0, center + spread)]


def solve_randomized_search(problem: dict, threshold_t: int, slot: int, n_feas: int, n_onehot: int) -> dict:
    """Execute frozen Randomized Search contract (K=4096, R=10, Python 3.10 random.Random)."""
    cand_list = candidates(problem, threshold_t)
    by_job = {j: [c for c in cand_list if c[0] == j] for j in problem["jobs"]}
    p_uniform = n_feas / n_onehot

    repeats_data = []
    p_feas_list = []
    first_success_indices = []
    total_benchmark_t0 = time.perf_counter()

    for repeat in range(10):
        seed = 20271101 + 10000 * slot + repeat
        rng = random.Random(seed)
        successes = 0
        first_idx = None
        first_time_ms = None
        t_rep0 = time.perf_counter()

        for k in range(1, 4097):
            draw = [rng.choice(by_job[j]) for j in problem["jobs"]]
            sol = [
                {"job_id": c[0], "machine_id": c[1], "start_time": c[2], "completion_time": c[3]}
                for c in draw
            ]
            if not check_schedule(problem, sol):
                successes += 1
                if first_idx is None:
                    first_idx = k
                    first_time_ms = (time.perf_counter() - t_rep0) * 1000.0

        rep_wall_time_ms = (time.perf_counter() - t_rep0) * 1000.0
        p_feas = successes / 4096.0
        p_feas_list.append(p_feas)
        first_success_indices.append(first_idx)

        w_ci = wilson_ci(successes, 4096)
        repeats_data.append({
            "repeat": repeat,
            "seed": seed,
            "successes": successes,
            "total_samples": 4096,
            "p_feas": p_feas,
            "first_success_index": first_idx,
            "first_success_time_ms": first_time_ms,
            "wall_time_ms": rep_wall_time_ms,
            "wilson_ci_95": w_ci,
        })

    total_wall_time_ms = (time.perf_counter() - total_benchmark_t0) * 1000.0

    mean_p = sum(p_feas_list) / 10.0
    std_p = math.sqrt(sum((x - mean_p) ** 2 for x in p_feas_list) / 9.0) if len(p_feas_list) > 1 else 0.0
    min_p = min(p_feas_list)
    max_p = max(p_feas_list)

    # Student's t 95% interval for R=10 (df=9, t=2.262157)
    t_crit = 2.26215716274
    t_spread = t_crit * (std_p / math.sqrt(10.0))
    t_ci = [max(0.0, mean_p - t_spread), min(1.0, mean_p + t_spread)]

    valid_indices = [idx for idx in first_success_indices if idx is not None]
    if valid_indices:
        s_sorted = sorted(valid_indices)
        mid = len(s_sorted) // 2
        median_first_index = (s_sorted[mid - 1] + s_sorted[mid]) / 2.0 if len(s_sorted) % 2 == 0 else float(s_sorted[mid])
    else:
        median_first_index = None

    failed_repeats = sum(1 for idx in first_success_indices if idx is None)

    return {
        "algorithm": "randomized_search",
        "k_samples_per_repeat": 4096,
        "r_repeats": 10,
        "total_draws": 40960,
        "exact_p_uniform": p_uniform,
        "observed_mean_p_feas": mean_p,
        "observed_std_p_feas": std_p,
        "min_p_feas": min_p,
        "max_p_feas": max_p,
        "students_t_ci_95": t_ci,
        "median_first_success_index": median_first_index,
        "failed_repeats_count": failed_repeats,
        "total_wall_time_ms": total_wall_time_ms,
        "repeats": repeats_data,
    }


def run_benchmark() -> dict:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    provenance = verify_integrity()

    metadata = {
        "benchmark_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "processor": platform.processor(),
        "ortools_version": ortools.__version__,
        "total_fixtures": len(AUTHORIZED_FIXTURES),
        "provenance_digests": provenance,
    }

    results = {
        "metadata": metadata,
        "fixtures": {},
    }
    validation_report = {
        "total_fixtures": len(AUTHORIZED_FIXTURES),
        "all_valid": True,
        "fixture_validations": {},
    }

    t_start = time.perf_counter()

    for fix_id in AUTHORIZED_FIXTURES:
        cpath = FIXTURES_31B_DIR / fix_id / "canonical.json"
        payload = json.loads(cpath.read_text(encoding="utf-8"))
        problem = payload["problem"]
        T = payload["threshold_T"]
        meta = payload["metadata"]
        slot = meta["slot"]
        n_feas = meta["n_feas"]
        n_onehot = meta["one_hot_states"]

        cp_res = solve_cp_sat(problem, T)
        dfs_res = solve_dfs(problem, T)
        greedy_res = solve_greedy(problem, T)
        rs_res = solve_randomized_search(problem, T, slot, n_feas, n_onehot)

        fixture_entry = {
            "fixture_id": fix_id,
            "slot": slot,
            "group": meta["group"],
            "threshold_t": T,
            "n_qubits": meta["n_qubits"],
            "n_feas": n_feas,
            "n_onehot": n_onehot,
            "exact_p_uniform": n_feas / n_onehot,
            "cp_sat": cp_res,
            "dfs": dfs_res,
            "greedy": greedy_res,
            "randomized_search": rs_res,
        }
        results["fixtures"][fix_id] = fixture_entry

        # Validation check
        valid = (
            cp_res["oracle_validated"]
            and dfs_res["oracle_validated"]
            and (not greedy_res["solved"] or greedy_res["oracle_validated"])
        )
        validation_report["fixture_validations"][fix_id] = {
            "valid": valid,
            "cp_sat_solved": cp_res["solved"],
            "dfs_solved": dfs_res["solved"],
            "greedy_solved": greedy_res["solved"],
            "rs_mean_p_feas": rs_res["observed_mean_p_feas"],
            "rs_t_ci_contains_uniform": (
                rs_res["students_t_ci_95"][0] <= (n_feas / n_onehot) <= rs_res["students_t_ci_95"][1]
            ),
        }
        if not valid:
            validation_report["all_valid"] = False

    total_duration_s = time.perf_counter() - t_start
    results["metadata"]["total_benchmark_duration_seconds"] = total_duration_s

    # Save output artifacts
    results_path = OUTPUT_DIR / "classical_results.json"
    results_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

    validation_path = OUTPUT_DIR / "validation_report.json"
    validation_path.write_text(json.dumps(validation_report, indent=2), encoding="utf-8")

    return results


if __name__ == "__main__":
    res = run_benchmark()
    dur = res["metadata"]["total_benchmark_duration_seconds"]
    print(f"Benchmark completed in {dur:.2f} seconds across 32 fixtures.")
