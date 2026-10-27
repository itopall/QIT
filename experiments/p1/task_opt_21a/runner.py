"""TASK_OPT_21A: Pilot experiment execution engine and validation runner.

Executes:
1. 36 primary pilot runs with full telemetry and dual validation.
2. Cross-surface parity evaluation (Direct, Service, CLI, REST API, Web Decision).
3. 10 focused negative and adversarial cases.
4. Summary metrics and quantitative acceptance evaluation.
"""

from __future__ import annotations

import io
import json
import math
import os
import resource
import sys
import time
from contextlib import redirect_stdout
from typing import Any, Dict, List, Optional, Tuple

# Ensure repository root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../")))

from starlette.testclient import TestClient

from qit_solver.api import app
from qit_solver.cli import main as cli_main
from qit_solver.constants import CP_SAT_SOLVER_ID
from qit_solver.cp_sat import solve_cp_sat
from qit_solver.exceptions import (
    InfeasibleAllocationError,
    ProblemValidationError,
    SolutionValidationError,
    SolverExecutionError,
)
from qit_solver.model import ResourceAllocationProblem, parse_problem_dict
from qit_solver.optimality import proof_status
from qit_solver.service import solve
from qit_solver.validator import validate_candidate_solution

from experiments.p1.task_opt_21a.oracle import verify_pilot_solution


def get_peak_memory_mb() -> float:
    """Return peak RSS in MiB."""
    rusage = resource.getrusage(resource.RUSAGE_SELF)
    # Linux reports ru_maxrss in kilobytes
    return round(rusage.ru_maxrss / 1024.0, 2)


def run_single_primary_instance(
    instance_meta: Dict[str, Any],
) -> Dict[str, Any]:
    """Execute a single primary pilot instance with CP-SAT and audit all criteria."""
    filepath = instance_meta["filepath"]
    with open(filepath, "r", encoding="utf-8") as f:
        problem_dict = json.load(f)

    problem = parse_problem_dict(problem_dict)

    # 1. Direct CP-SAT solver execution
    t_solver_start = time.perf_counter()
    solver_cand = solve_cp_sat(
        problem,
        config={"time_limit": 30.0, "random_seed": 20261015, "num_workers": 1, "raise_on_infeasible": False},
    )
    solver_runtime = time.perf_counter() - t_solver_start

    # 2. Service execution for full pipeline & proof minting
    t_e2e_start = time.perf_counter()
    service_result = solve(
        problem,
        solver_id=CP_SAT_SOLVER_ID,
        cp_sat_config={"time_limit": 30.0, "random_seed": 20261015, "num_workers": 1, "raise_on_infeasible": False},
    )
    e2e_runtime = time.perf_counter() - t_e2e_start

    # Independent validator report from service
    val_report = service_result.validation_report

    # Certified optimality proof evaluation
    minted_proof = proof_status(problem, service_result, val_report)

    # 3. Independent oracle audit
    meta = solver_cand.metadata or {}
    oracle_res = verify_pilot_solution(
        problem=problem,
        assignment=service_result.assignment,
        solver_reported_objective=service_result.solver_reported_objective,
        solver_status=service_result.solver_status,
        proven_optimality_status=minted_proof,
        best_objective_bound=meta.get("best_objective_bound"),
        optimality_gap=meta.get("optimality_gap"),
    )

    # Telemetry and metrics
    assignment = service_result.assignment
    assigned_count = sum(1 for v in assignment.values() if v != "DROP")
    dropped_count = sum(1 for v in assignment.values() if v == "DROP")

    # Resource workloads
    task_workload_map = problem.task_workload or {}
    resource_loads = {r: 0 for r in problem.resources}
    for t, opt in assignment.items():
        if opt in resource_loads:
            resource_loads[opt] += task_workload_map.get(t, 1)

    peak_rss = get_peak_memory_mb()

    return {
        "problem_id": problem.problem_id,
        "scale": instance_meta["scale"],
        "scenario": instance_meta["scenario"],
        "seed": instance_meta["seed"],
        "task_count": len(problem.tasks),
        "resource_count": len(problem.resources),
        "input_sha256": instance_meta["sha256"],
        "compatible_pairs": instance_meta["metrics"]["compatible_pairs"],
        "skill_compatibility_density": instance_meta["metrics"]["skill_compatibility_density"],
        "solver_status": service_result.solver_status,
        "solver_runtime_ms": round(solver_runtime * 1000.0, 2),
        "e2e_runtime_ms": round(e2e_runtime * 1000.0, 2),
        "peak_rss_mb": peak_rss,
        "objective_value": service_result.recalculated_objective,
        "best_objective_bound": meta.get("best_objective_bound"),
        "optimality_gap": meta.get("optimality_gap"),
        "validation_status": val_report.validation_status,
        "is_feasible": val_report.is_feasible,
        "objective_integrity": val_report.objective_integrity_status,
        "proof_status": minted_proof,
        "assigned_task_count": assigned_count,
        "dropped_task_count": dropped_count,
        "oracle_audit": {
            "is_valid": oracle_res.is_valid,
            "is_optimal_claim_valid": oracle_res.is_optimal_claim_valid,
            "violations": oracle_res.violations,
            "skill_violations": oracle_res.skill_violations,
            "capacity_violations": oracle_res.capacity_violations,
            "min_workload_violations": oracle_res.min_workload_violations,
            "max_workload_violations": oracle_res.max_workload_violations,
            "objective_match": oracle_res.objective_match,
        },
        "resource_load_summary": {
            "min": min(resource_loads.values()),
            "max": max(resource_loads.values()),
            "mean": round(sum(resource_loads.values()) / len(resource_loads), 2),
        },
    }


def run_cross_surface_parity(
    representative_instances: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Test parity across 5 execution surfaces on representative instances."""
    client = TestClient(app, base_url="http://127.0.0.1")
    parity_results = []

    for item in representative_instances:
        filepath = item["filepath"]
        with open(filepath, "r", encoding="utf-8") as f:
            problem_dict = json.load(f)
        problem = parse_problem_dict(problem_dict)

        # Surface 1: Direct CP-SAT solver
        cand_direct = solve_cp_sat(problem, config={"time_limit": 30.0, "random_seed": 20261015, "num_workers": 1})
        val_direct = validate_candidate_solution(problem, cand_direct)

        # Surface 2: Service layer
        res_service = solve(problem, solver_id=CP_SAT_SOLVER_ID, cp_sat_config={"time_limit": 30.0, "random_seed": 20261015, "num_workers": 1})

        # Surface 3: CLI
        buf = io.StringIO()
        with redirect_stdout(buf):
            exit_code = cli_main(["solve", filepath, "--solver", "cp_sat"])
        cli_output = json.loads(buf.getvalue())

        # Surface 4: REST API (/v1/solve)
        api_resp = client.post("/v1/solve", json={"problem": problem_dict, "solver": "cp_sat", "include_evidence": True})
        api_body = api_resp.json()

        # Surface 5: Web Decision Backend (/v1/decision/solve)
        web_resp = client.post("/v1/decision/solve", json={"problem": problem_dict, "solver": "cp_sat"})
        web_body = web_resp.json()
        web_res = web_body.get("result", web_body)

        # Compare outputs
        obj_direct = cand_direct.solver_reported_objective
        obj_service = res_service.recalculated_objective
        obj_cli = cli_output.get("recalculated_objective")
        obj_api = api_body.get("recalculated_objective")
        obj_web = web_res.get("recalculated_objective")

        objs = [obj_direct, obj_service, obj_cli, obj_api, obj_web]
        all_objs_match = all(math.isclose(o, obj_direct, rel_tol=1e-7, abs_tol=1e-9) for o in objs if o is not None)

        val_statuses = [
            val_direct.validation_status,
            res_service.validation_status,
            cli_output.get("validation_status"),
            api_body.get("validation_status"),
            web_res.get("validation_status"),
        ]
        all_valid = all(s == "VALID" for s in val_statuses)

        proof_service = proof_status(problem, res_service, res_service.validation_report)
        api_evidence = api_body.get("evidence", {})
        api_proof = api_evidence.get("proof_status")

        assignment_direct = cand_direct.assignment
        assignment_service = res_service.assignment
        assignment_cli = cli_output.get("assignment")
        assignment_api = api_body.get("assignment")
        assignment_web = web_res.get("assignment")

        all_assignments_identical = (
            assignment_direct == assignment_service == assignment_cli == assignment_api == assignment_web
        )

        parity_record = {
            "problem_id": problem.problem_id,
            "scenario": item["scenario"],
            "scale": item["scale"],
            "all_surfaces_valid": all_valid,
            "all_objectives_match": all_objs_match,
            "all_assignments_identical": all_assignments_identical,
            "cli_exit_code": exit_code,
            "api_status_code": api_resp.status_code,
            "web_status_code": web_resp.status_code,
            "objectives": {
                "direct": obj_direct,
                "service": obj_service,
                "cli": obj_cli,
                "api": obj_api,
                "web": obj_web,
            },
            "proof_statuses": {
                "service": proof_service,
                "api_evidence_proof": api_proof,
            },
        }
        parity_results.append(parity_record)

    return parity_results


def run_adversarial_and_negative_cases() -> List[Dict[str, Any]]:
    """Execute 10 focused negative and adversarial cases."""
    results = []

    base_problem = {
        "problem_id": "ADV_BASE",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T1", "T2"],
        "resources": ["R1", "R2"],
        "capacities": {"R1": 2, "R2": 2},
        "cost_matrix": {
            "T1": {"R1": 10.0, "R2": 20.0, "DROP": 100.0},
            "T2": {"R1": 20.0, "R2": 15.0, "DROP": 100.0},
        },
        "drop_enabled": True,
        "drop_option": "DROP",
    }

    # Case 1: Missing required skill on all resources (drop_enabled=False -> InfeasibleAllocationError)
    c1 = dict(base_problem)
    c1["problem_id"] = "ADV_01_MISSING_SKILL"
    c1["drop_enabled"] = False
    c1["required_skills"] = {"T1": ["quantum_compiler"], "T2": []}
    c1["available_skills"] = {"R1": ["python"], "R2": ["java"]}
    try:
        p1 = parse_problem_dict(c1)
        res1 = solve(p1, solver_id=CP_SAT_SOLVER_ID)
        r1_status = f"FEASIBLE_UNEXPECTED (status={res1.solver_status})"
        r1_passed = False
    except InfeasibleAllocationError as e:
        r1_status = "PROVEN_INFEASIBLE (InfeasibleAllocationError caught as expected)"
        r1_passed = True
    results.append({"case_id": "ADV_01", "name": "Missing required skill (drop_enabled=False)", "expected": "INFEASIBLE (422)", "actual": r1_status, "passed": r1_passed})

    # Case 2: Impossible skill combination (task requires [A, B], no single resource has both; drop_enabled=False)
    c2 = dict(base_problem)
    c2["problem_id"] = "ADV_02_IMPOSSIBLE_SKILL_COMBINATION"
    c2["drop_enabled"] = False
    c2["required_skills"] = {"T1": ["backend", "mobile"], "T2": []}
    c2["available_skills"] = {"R1": ["backend"], "R2": ["mobile"]}
    try:
        p2 = parse_problem_dict(c2)
        res2 = solve(p2, solver_id=CP_SAT_SOLVER_ID)
        r2_status = f"FEASIBLE_UNEXPECTED (status={res2.solver_status})"
        r2_passed = False
    except InfeasibleAllocationError:
        r2_status = "PROVEN_INFEASIBLE (InfeasibleAllocationError caught as expected)"
        r2_passed = True
    results.append({"case_id": "ADV_02", "name": "Impossible skill combination (drop_enabled=False)", "expected": "INFEASIBLE (422)", "actual": r2_status, "passed": r2_passed})

    # Case 3: Minimum workload > attainable workload (resource min_workload > total compatible tasks)
    c3 = dict(base_problem)
    c3["problem_id"] = "ADV_03_UNATTAINABLE_MIN_WORKLOAD"
    c3["drop_enabled"] = True
    c3["task_workload"] = {"T1": 2, "T2": 2}
    c3["min_workload"] = {"R1": 100, "R2": 0}  # total task workload is only 4
    try:
        p3 = parse_problem_dict(c3)
        res3 = solve(p3, solver_id=CP_SAT_SOLVER_ID)
        r3_status = f"FEASIBLE_UNEXPECTED (status={res3.solver_status})"
        r3_passed = False
    except InfeasibleAllocationError:
        r3_status = "PROVEN_INFEASIBLE (InfeasibleAllocationError caught as expected)"
        r3_passed = True
    results.append({"case_id": "ADV_03", "name": "Min workload > attainable workload", "expected": "INFEASIBLE (422)", "actual": r3_status, "passed": r3_passed})

    # Case 4: Maximum workload below required allocation (drop_enabled=False, max_workload sum < total task workload)
    c4 = dict(base_problem)
    c4["problem_id"] = "ADV_04_MAX_WORKLOAD_TOO_LOW"
    c4["drop_enabled"] = False
    c4["task_workload"] = {"T1": 5, "T2": 5}  # total 10
    c4["max_workload"] = {"R1": 2, "R2": 2}  # max total capacity 4
    try:
        p4 = parse_problem_dict(c4)
        res4 = solve(p4, solver_id=CP_SAT_SOLVER_ID)
        r4_status = f"FEASIBLE_UNEXPECTED (status={res4.solver_status})"
        r4_passed = False
    except InfeasibleAllocationError:
        r4_status = "PROVEN_INFEASIBLE (InfeasibleAllocationError caught as expected)"
        r4_passed = True
    results.append({"case_id": "ADV_04", "name": "Max workload below required total (drop_enabled=False)", "expected": "INFEASIBLE (422)", "actual": r4_status, "passed": r4_passed})

    # Case 5: Conflicting count capacity and weighted workload (capacity=1, each task w=2, min_workload=5)
    c5 = dict(base_problem)
    c5["problem_id"] = "ADV_05_CONFLICTING_CAPACITY_AND_WORKLOAD"
    c5["capacities"] = {"R1": 1, "R2": 0}
    c5["task_workload"] = {"T1": 2, "T2": 2}
    c5["min_workload"] = {"R1": 5, "R2": 0}  # requires >= 3 tasks to reach 5, but capacity is 1
    try:
        p5 = parse_problem_dict(c5)
        res5 = solve(p5, solver_id=CP_SAT_SOLVER_ID)
        r5_status = f"FEASIBLE_UNEXPECTED (status={res5.solver_status})"
        r5_passed = False
    except InfeasibleAllocationError:
        r5_status = "PROVEN_INFEASIBLE (InfeasibleAllocationError caught as expected)"
        r5_passed = True
    results.append({"case_id": "ADV_05", "name": "Conflicting count capacity and min workload", "expected": "INFEASIBLE (422)", "actual": r5_status, "passed": r5_passed})

    # Case 6: Zero-weight tasks (validly supported integer >= 0)
    c6 = dict(base_problem)
    c6["problem_id"] = "ADV_06_ZERO_WEIGHT_TASKS"
    c6["task_workload"] = {"T1": 0, "T2": 3}
    c6["max_workload"] = {"R1": 5, "R2": 5}
    p6 = parse_problem_dict(c6)
    res6 = solve(p6, solver_id=CP_SAT_SOLVER_ID)
    r6_passed = (res6.validation_status == "VALID" and res6.is_feasible)
    results.append({"case_id": "ADV_06", "name": "Zero-weight tasks (w=0)", "expected": "VALID (feasible)", "actual": f"Status={res6.validation_status}, Feasible={res6.is_feasible}", "passed": r6_passed})

    # Case 7: Empty skill requirements (tasks with required_skills=[])
    c7 = dict(base_problem)
    c7["problem_id"] = "ADV_07_EMPTY_SKILL_REQUIREMENTS"
    c7["required_skills"] = {"T1": [], "T2": []}
    c7["available_skills"] = {"R1": ["python"], "R2": []}
    p7 = parse_problem_dict(c7)
    res7 = solve(p7, solver_id=CP_SAT_SOLVER_ID)
    r7_passed = (res7.validation_status == "VALID" and res7.is_feasible)
    results.append({"case_id": "ADV_07", "name": "Empty skill requirements (req=[])", "expected": "VALID (freely compatible)", "actual": f"Status={res7.validation_status}, Feasible={res7.is_feasible}", "passed": r7_passed})

    # Case 8: Resource with no available skills (can only take req=[])
    c8 = dict(base_problem)
    c8["problem_id"] = "ADV_08_RESOURCE_WITH_NO_SKILLS"
    c8["required_skills"] = {"T1": ["python"], "T2": []}
    c8["available_skills"] = {"R1": ["python"], "R2": []}  # R2 has no skills, can only take T2
    p8 = parse_problem_dict(c8)
    res8 = solve(p8, solver_id=CP_SAT_SOLVER_ID)
    # T1 must be assigned to R1 or DROP, cannot be on R2
    t1_valid = res8.assignment["T1"] in ("R1", "DROP")
    r8_passed = (res8.validation_status == "VALID" and t1_valid)
    results.append({"case_id": "ADV_08", "name": "Resource with no available skills", "expected": "VALID (respects skills)", "actual": f"Status={res8.validation_status}, T1={res8.assignment['T1']}", "passed": r8_passed})

    # Case 9: Invalid input types (negative workload, string workload -> 400 ProblemValidationError)
    c9 = dict(base_problem)
    c9["problem_id"] = "ADV_09_INVALID_INPUT_TYPES"
    c9["task_workload"] = {"T1": -5, "T2": "invalid_string"}
    try:
        p9 = parse_problem_dict(c9)
        r9_status = "UNEXPECTED_PARSE_SUCCESS"
        r9_passed = False
    except ProblemValidationError:
        r9_status = "REJECTED_400 (ProblemValidationError caught as expected)"
        r9_passed = True
    results.append({"case_id": "ADV_09", "name": "Invalid workload types (negative/string)", "expected": "REJECT (400)", "actual": r9_status, "passed": r9_passed})

    # Case 10: Invalid workload bounds (min_workload > max_workload -> 400 ProblemValidationError)
    c10 = dict(base_problem)
    c10["problem_id"] = "ADV_10_MIN_GT_MAX_WORKLOAD"
    c10["min_workload"] = {"R1": 20}
    c10["max_workload"] = {"R1": 10}
    try:
        p10 = parse_problem_dict(c10)
        r10_status = "UNEXPECTED_PARSE_SUCCESS"
        r10_passed = False
    except ProblemValidationError:
        r10_status = "REJECTED_400 (ProblemValidationError caught as expected)"
        r10_passed = True
    results.append({"case_id": "ADV_10", "name": "Invalid workload bounds (min > max)", "expected": "REJECT (400)", "actual": r10_status, "passed": r10_passed})

    return results


def compute_summary_and_targets(
    primary_results: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute performance percentiles and gate evaluations."""
    total_runs = len(primary_results)
    completed_runs = sum(1 for r in primary_results if r["solver_status"] in ("OPTIMAL", "FEASIBLE", "INFEASIBLE"))
    feasible_runs = sum(1 for r in primary_results if r["is_feasible"])
    proven_optimal_runs = sum(1 for r in primary_results if r["proof_status"] == "PROVEN_OPTIMAL")
    feasible_not_proven = sum(1 for r in primary_results if r["is_feasible"] and r["proof_status"] != "PROVEN_OPTIMAL")
    proven_infeasible = sum(1 for r in primary_results if r["solver_status"] == "INFEASIBLE")
    unknown_or_timeout = sum(1 for r in primary_results if r["solver_status"] in ("UNKNOWN", "TIMEOUT"))

    # Correctness violations
    total_skill_violations = sum(r["oracle_audit"]["skill_violations"] for r in primary_results)
    total_capacity_violations = sum(r["oracle_audit"]["capacity_violations"] for r in primary_results)
    total_min_workload_violations = sum(r["oracle_audit"]["min_workload_violations"] for r in primary_results)
    total_max_workload_violations = sum(r["oracle_audit"]["max_workload_violations"] for r in primary_results)
    total_obj_mismatches = sum(0 if r["oracle_audit"]["objective_match"] else 1 for r in primary_results)
    total_proof_violations = sum(0 if r["oracle_audit"]["is_optimal_claim_valid"] else 1 for r in primary_results)
    all_oracle_valid = all(r["oracle_audit"]["is_valid"] for r in primary_results)

    # N=500 metrics (Large scale)
    n500_runs = [r for r in primary_results if r["scale"] == "large"]
    n500_solver_times = sorted(r["solver_runtime_ms"] for r in n500_runs)

    # Linear interpolation for percentiles
    def get_percentile(sorted_vals: List[float], p: float) -> float:
        if not sorted_vals:
            return 0.0
        n = len(sorted_vals)
        if n == 1:
            return sorted_vals[0]
        pos = p * (n - 1)
        base = int(pos)
        rest = pos - base
        if base + 1 < n:
            return sorted_vals[base] + rest * (sorted_vals[base + 1] - sorted_vals[base])
        return sorted_vals[base]

    n500_median = get_percentile(n500_solver_times, 0.50)
    n500_p95 = get_percentile(n500_solver_times, 0.95)

    feasible_solution_rate = (feasible_runs / total_runs) * 100.0 if total_runs > 0 else 0.0
    proven_optimal_rate = (proven_optimal_runs / feasible_runs) * 100.0 if feasible_runs > 0 else 0.0

    return {
        "primary_runs_planned": 36,
        "primary_runs_completed": completed_runs,
        "feasible_runs": feasible_runs,
        "proven_optimal_count": proven_optimal_runs,
        "feasible_not_proven_count": feasible_not_proven,
        "proven_infeasible_count": proven_infeasible,
        "unknown_or_timeout_count": unknown_or_timeout,
        "feasible_solution_rate_pct": round(feasible_solution_rate, 2),
        "proven_optimal_rate_pct": round(proven_optimal_rate, 2),
        "n500_median_solver_ms": round(n500_median, 2),
        "n500_p95_solver_ms": round(n500_p95, 2),
        "n500_sample_size": len(n500_solver_times),
        "correctness_audit": {
            "skill_violations": total_skill_violations,
            "capacity_violations": total_capacity_violations,
            "min_workload_violations": total_min_workload_violations,
            "max_workload_violations": total_max_workload_violations,
            "objective_mismatches": total_obj_mismatches,
            "proof_violations": total_proof_violations,
            "all_independent_validations_passed": all_oracle_valid,
        },
    }


def main():
    base_dir = os.path.dirname(__file__)
    instances_dir = os.path.join(base_dir, "instances")
    manifest_path = os.path.join(instances_dir, "pilot_manifest.json")

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    print(f"Starting pilot execution for {len(manifest)} primary instances...")
    primary_results = []
    for idx, item in enumerate(manifest, 1):
        print(f"[{idx:02d}/36] Running {item['problem_id']} (scale={item['scale']}, scenario={item['scenario']})...")
        res = run_single_primary_instance(item)
        primary_results.append(res)
        print(
            f"       Status: {res['solver_status']} | Proof: {res['proof_status']} | "
            f"Solver: {res['solver_runtime_ms']} ms | E2E: {res['e2e_runtime_ms']} ms | "
            f"Oracle Valid: {res['oracle_audit']['is_valid']}"
        )

    # Cross-surface parity test on 4 representative instances (1 from each scenario, small scale, seed 20261021)
    rep_ids = [
        "PILOT_SMALL_S1_BALANCED_SEED_20261021",
        "PILOT_SMALL_S2_SKILL_SCARCITY_SEED_20261021",
        "PILOT_SMALL_S3_WORKLOAD_PRESSURE_SEED_20261021",
        "PILOT_SMALL_S4_MIXED_STRESS_SEED_20261021",
    ]
    rep_items = [item for item in manifest if item["problem_id"] in rep_ids]
    print(f"\nRunning cross-surface parity on {len(rep_items)} representative instances...")
    parity_results = run_cross_surface_parity(rep_items)
    for p in parity_results:
        print(
            f"Parity {p['problem_id']}: All Valid={p['all_surfaces_valid']}, "
            f"All Obj Match={p['all_objectives_match']}, All Assign Identical={p['all_assignments_identical']}"
        )

    # Negative & Adversarial cases
    print("\nRunning 10 focused negative and adversarial cases...")
    adversarial_results = run_adversarial_and_negative_cases()
    for adv in adversarial_results:
        print(f"[{adv['case_id']}] {adv['name']}: {adv['actual']} | Passed: {adv['passed']}")

    # Summary metrics
    summary = compute_summary_and_targets(primary_results)
    print("\n" + "=" * 60)
    print("PILOT VALIDATION SUMMARY METRICS")
    print("=" * 60)
    print(f"Runs completed: {summary['primary_runs_completed']} / {summary['primary_runs_planned']}")
    print(f"Proven Optimal: {summary['proven_optimal_count']}")
    print(f"Feasible Solution Rate: {summary['feasible_solution_rate_pct']}% (Target >= 95%)")
    print(f"Proven Optimal Rate: {summary['proven_optimal_rate_pct']}% (Target >= 90%)")
    print(f"N=500 Median Solver: {summary['n500_median_solver_ms']} ms (Target <= 5000 ms)")
    print(f"N=500 P95 Solver: {summary['n500_p95_solver_ms']} ms (Target <= 15000 ms)")
    print(f"Total Correctness Violations: {sum(summary['correctness_audit'].values()) - (1 if summary['correctness_audit']['all_independent_validations_passed'] else 0)}")

    # Persist results in experiments directory
    with open(os.path.join(base_dir, "primary_runs_results.json"), "w", encoding="utf-8") as f:
        json.dump(primary_results, f, indent=2)

    with open(os.path.join(base_dir, "cross_surface_parity_results.json"), "w", encoding="utf-8") as f:
        json.dump(parity_results, f, indent=2)

    with open(os.path.join(base_dir, "adversarial_results.json"), "w", encoding="utf-8") as f:
        json.dump(adversarial_results, f, indent=2)

    with open(os.path.join(base_dir, "summary_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    # Mirror to reports/task_opt_21a/
    reports_dir = os.path.abspath(os.path.join(base_dir, "../../../reports/task_opt_21a"))
    os.makedirs(reports_dir, exist_ok=True)

    with open(os.path.join(reports_dir, "pilot_results.json"), "w", encoding="utf-8") as f:
        json.dump(
            {
                "summary": summary,
                "primary_runs": primary_results,
                "parity": parity_results,
                "adversarial": adversarial_results,
            },
            f,
            indent=2,
        )

    print(f"\nAll artifacts saved successfully to {base_dir} and {reports_dir}")


if __name__ == "__main__":
    main()
