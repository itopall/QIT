"""Task 30C: Controlled Classical Benchmark Execution.

Executes CP-SAT, DFS, Greedy, and Randomized Search on the 10 frozen Task 30B fixtures.
Adheres strictly to experiments/task30a/protocol.md, shortfall_addendum_v1.md, and randomized_search_addendum_v1.md.
"""

from __future__ import annotations

import hashlib
import json
import math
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

PROTOCOL_PATH = ROOT / "experiments/task30a/protocol.md"
SHORTFALL_ADDENDUM_PATH = ROOT / "experiments/task30a/shortfall_addendum_v1.md"
RANDOMIZED_SEARCH_ADDENDUM_PATH = ROOT / "experiments/task30a/randomized_search_addendum_v1.md"
FIXTURES_MANIFEST_PATH = ROOT / "fixtures/task30b/sha256.json"
FIXTURE_MANIFEST_30B = ROOT / "experiments/task30b/fixture_manifest.json"
OUTPUT_DIR = ROOT / "experiments/task30c"

EXPECTED_HASHES = {
    "protocol.md": "68d93c3b4bd80d0e28bc75c1d6dd9537b81df465edce936aa8b385e75258faa4",
    "shortfall_addendum_v1.md": "18939daf1b51816e6be97bd4af865ce57196052edf40b85203545a930f9ccf4f",
    "randomized_search_addendum_v1.md": "2798981c54afcfd651b865f4dc4a0c25196e1ef418fa60fd1a7055b27225239d",
}

AUTHORIZED_FIXTURES = [
    "fixture_01",
    "fixture_04",
    "fixture_05",
    "fixture_06",
    "fixture_07",
    "fixture_08",
    "fixture_09",
    "fixture_10",
    "fixture_11",
    "fixture_12",
]


def verify_integrity() -> dict[str, str]:
    """Verify SHA-256 hashes of protocol and all 10 canonical fixtures."""
    digests = {}
    for filename, expected_hash in EXPECTED_HASHES.items():
        if filename == "protocol.md":
            path = PROTOCOL_PATH
        elif filename == "shortfall_addendum_v1.md":
            path = SHORTFALL_ADDENDUM_PATH
        else:
            path = RANDOMIZED_SEARCH_ADDENDUM_PATH
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected_hash:
            raise ValueError(f"Hash mismatch on {filename}: expected {expected_hash}, got {actual}")
        digests[filename] = actual

    fixtures_manifest = json.loads(FIXTURES_MANIFEST_PATH.read_text(encoding="utf-8"))
    for fix_id in AUTHORIZED_FIXTURES:
        if fix_id not in fixtures_manifest:
            raise ValueError(f"Fixture {fix_id} missing from {FIXTURES_MANIFEST_PATH}")
        expected_file_hash = fixtures_manifest[fix_id]["files"]["canonical.json"]
        expected_canonical_hash = fixtures_manifest[fix_id]["canonical_sha256"]

        file_bytes = (ROOT / "fixtures/task30b" / fix_id / "canonical.json").read_bytes()
        actual_file_hash = hashlib.sha256(file_bytes).hexdigest()
        if actual_file_hash != expected_file_hash:
            raise ValueError(f"Fixture {fix_id} file hash mismatch: expected {expected_file_hash}, got {actual_file_hash}")

        obj = json.loads(file_bytes.decode("utf-8"))
        canonical_bytes = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        actual_canonical_hash = hashlib.sha256(canonical_bytes).hexdigest()
        if actual_canonical_hash != expected_canonical_hash:
            raise ValueError(f"Fixture {fix_id} canonical hash mismatch: expected {expected_canonical_hash}, got {actual_canonical_hash}")
        digests[f"{fix_id}_canonical_sha256"] = actual_canonical_hash

    return digests


def solve_cp_sat(problem: dict, threshold_t: int) -> dict:
    """Solve via OR-Tools CP-SAT (9.15.6755) with exact protocol constraints."""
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
    solver.parameters.random_seed = 20261015

    status = solver.Solve(model)
    status_name = solver.StatusName(status)
    wall_time = solver.WallTime()
    det_time = getattr(solver, "deterministic_time", None)
    branches = solver.NumBranches()

    solution = None
    makespan = None
    oracle_errors = []
    solved = status in (cp_model.OPTIMAL, cp_model.FEASIBLE)

    if solved:
        solution = [
            {"job_id": c[0], "machine_id": c[1], "start_time": c[2], "completion_time": c[3]}
            for c in cand_list if solver.BooleanValue(x[c])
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
        "solved": solved,
        "solver_status": status_name,
        "wall_time_seconds": wall_time,
        "deterministic_time": det_time,
        "num_branches": branches,
        "makespan": makespan,
        "solution": solution,
        "oracle_validated": len(oracle_errors) == 0 and solved,
        "oracle_errors": oracle_errors,
    }


def solve_dfs(problem: dict, threshold_t: int) -> dict:
    """Solve via canonical depth-first backtracking search (5.0s timeout)."""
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


def solve_randomized_search(
    problem: dict, threshold_t: int, slot: int, n_feas: int, n_onehot: int
) -> dict:
    """Execute frozen Randomized Search contract (K=4096, R=10, Python 3.10 random.Random)."""
    cand_list = candidates(problem, threshold_t)
    by_job = {j: [c for c in cand_list if c[0] == j] for j in problem["jobs"]}
    p_uniform = n_feas / n_onehot

    repeats_data = []
    p_feas_list = []
    first_success_indices = []
    total_benchmark_t0 = time.perf_counter()

    for repeat in range(10):
        seed = 20261015 + 10000 * slot + repeat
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
    std_p = math.sqrt(sum((x - mean_p) ** 2 for x in p_feas_list) / 9.0)
    min_p = min(p_feas_list)
    max_p = max(p_feas_list)

    # Student's t 95% interval for R=10 (df=9, t=2.262157)
    t_crit = 2.26215716274
    t_spread = t_crit * (std_p / math.sqrt(10.0))
    t_ci_95 = [max(0.0, mean_p - t_spread), min(1.0, mean_p + t_spread)]

    failed_repeats_count = sum(1 for r in repeats_data if r["successes"] == 0)

    # Median calculation handling censoring
    uncensored_indices = [idx for idx in first_success_indices if idx is not None]
    if uncensored_indices:
        uncensored_sorted = sorted(uncensored_indices)
        n_unc = len(uncensored_sorted)
        if n_unc % 2 == 1:
            median_uncensored = float(uncensored_sorted[n_unc // 2])
        else:
            median_uncensored = (uncensored_sorted[n_unc // 2 - 1] + uncensored_sorted[n_unc // 2]) / 2.0
    else:
        median_uncensored = None

    # Censored median across all 10 repeats:
    # If failed_repeats_count <= 4, at least 6 repeats succeeded, so the 5th and 6th order statistics are finite.
    if failed_repeats_count <= 4:
        # Sort where None is treated as +infinity (> 4096)
        sorted_all = sorted(first_success_indices, key=lambda x: x if x is not None else 1000000)
        median_censored = (sorted_all[4] + sorted_all[5]) / 2.0
        censored_median_status = "EXACT"
    else:
        median_censored = None
        censored_median_status = "CENSORED_GREATER_THAN_4096"

    return {
        "algorithm": "randomized_search",
        "exact_p_uniform": p_uniform,
        "n_feas": n_feas,
        "n_onehot": n_onehot,
        "k_samples_per_repeat": 4096,
        "r_repeats": 10,
        "total_draws": 40960,
        "repeats": repeats_data,
        "aggregate_statistics": {
            "mean_p_feas": mean_p,
            "std_p_feas": std_p,
            "min_p_feas": min_p,
            "max_p_feas": max_p,
            "t_ci_95": t_ci_95,
            "failed_repeats_count": failed_repeats_count,
            "first_success_indices": first_success_indices,
            "median_first_success_index_uncensored": median_uncensored,
            "median_first_success_index_censored": median_censored,
            "censored_median_status": censored_median_status,
            "total_wall_time_ms": total_wall_time_ms,
        },
    }


def run_benchmark() -> dict:
    """Execute complete classical benchmark on all 10 fixtures."""
    print("Verifying protocol and fixture integrity...")
    integrity_hashes = verify_integrity()
    print("Integrity verified: all hashes match canonical references.")

    fixture_manifest_all = json.loads(FIXTURE_MANIFEST_30B.read_text(encoding="utf-8"))
    fixtures_data = fixture_manifest_all["fixtures"]

    results = {
        "benchmark_id": "task30c_classical_benchmark",
        "date": "2026-10-15",
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "ortools_version": ortools.__version__,
        "integrity_hashes": integrity_hashes,
        "fixtures": {},
        "summary": {},
    }

    total_bench_t0 = time.perf_counter()

    for fix_id in AUTHORIZED_FIXTURES:
        meta = fixtures_data[fix_id]
        slot = meta["slot"]
        tier = meta["tier"]
        threshold_t = meta["threshold_T"]
        n_feas = meta["n_feas"]
        n_onehot = meta["one_hot_states"]
        n_qubits = meta["n_qubits"]

        prob_path = ROOT / "fixtures/task30b" / fix_id / "canonical.json"
        problem = json.loads(prob_path.read_text(encoding="utf-8"))

        print(f"\nRunning benchmark for {fix_id} (Slot {slot}, Tier {tier}, T={threshold_t}, Qubits={n_qubits})...")

        # 1. CP-SAT
        cp_res = solve_cp_sat(problem, threshold_t)
        print(f"  CP-SAT: solved={cp_res['solved']}, status={cp_res['solver_status']}, wall={cp_res['wall_time_seconds']:.4f}s, branches={cp_res['num_branches']}, makespan={cp_res['makespan']}")

        # 2. DFS
        dfs_res = solve_dfs(problem, threshold_t)
        print(f"  DFS:    solved={dfs_res['solved']}, status={dfs_res['status']}, wall={dfs_res['wall_time_ms']:.3f}ms, nodes={dfs_res['nodes_explored']}, makespan={dfs_res['makespan']}")

        # 3. Greedy
        greedy_res = solve_greedy(problem, threshold_t)
        print(f"  Greedy: solved={greedy_res['solved']}, status={greedy_res['status']}, wall={greedy_res['wall_time_ms']:.3f}ms, makespan={greedy_res['makespan']}")

        # 4. Randomized Search
        rs_res = solve_randomized_search(problem, threshold_t, slot, n_feas, n_onehot)
        rs_agg = rs_res["aggregate_statistics"]
        print(f"  RandSr: P_unif={rs_res['exact_p_uniform']:.6f}, mean_P_feas={rs_agg['mean_p_feas']:.6f} (std={rs_agg['std_p_feas']:.6f}), min/max=[{rs_agg['min_p_feas']:.4f}, {rs_agg['max_p_feas']:.4f}], median_idx={rs_agg['median_first_success_index_censored']}, wall={rs_agg['total_wall_time_ms']:.1f}ms")

        results["fixtures"][fix_id] = {
            "metadata": {
                "slot": slot,
                "tier": tier,
                "threshold_t": threshold_t,
                "n_feas": n_feas,
                "n_onehot": n_onehot,
                "n_qubits": n_qubits,
                "canonical_sha256": meta["canonical_sha256"],
            },
            "algorithms": {
                "cp_sat": cp_res,
                "dfs": dfs_res,
                "greedy": greedy_res,
                "randomized_search": rs_res,
            },
        }

    total_bench_time = time.perf_counter() - total_bench_t0

    # Summary metrics
    cp_sat_solved = sum(1 for f in results["fixtures"].values() if f["algorithms"]["cp_sat"]["solved"])
    dfs_solved = sum(1 for f in results["fixtures"].values() if f["algorithms"]["dfs"]["solved"])
    greedy_solved = sum(1 for f in results["fixtures"].values() if f["algorithms"]["greedy"]["solved"])
    rs_total_draws = sum(f["algorithms"]["randomized_search"]["total_draws"] for f in results["fixtures"].values())

    results["summary"] = {
        "total_fixtures": len(AUTHORIZED_FIXTURES),
        "total_algorithms": 4,
        "total_wall_time_seconds": total_bench_time,
        "solved_counts": {
            "cp_sat": cp_sat_solved,
            "dfs": dfs_solved,
            "greedy": greedy_solved,
            "randomized_search_repeats_with_solution": sum(
                10 - f["algorithms"]["randomized_search"]["aggregate_statistics"]["failed_repeats_count"]
                for f in results["fixtures"].values()
            ),
        },
        "total_randomized_search_draws": rs_total_draws,
    }

    out_file = OUTPUT_DIR / "classical_results.json"
    out_file.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nAll results saved to {out_file} (Total execution time: {total_bench_time:.2f}s)")
    return results


if __name__ == "__main__":
    run_benchmark()
