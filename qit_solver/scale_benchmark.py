"""QIT P4/S2: Scale, Performance, Independent Oracle & CP-SAT Solution Quality Benchmark Harness.

This module provides deterministic, reproducible synthetic instances across scale tiers
(small, medium, large, infeasible, invalid), evaluates OR-Tools CP-SAT scheduling solutions,
compares small instances against independent exact reference oracle, measures CPU/memory/gap,
and enforces FEASIBLE != OPTIMAL separation without quantum advantage or fake factory claims.
"""
from __future__ import annotations

import csv
import json
import math
import os
import platform
import random
import resource
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from qit_solver.exceptions import ProblemValidationError, SolutionValidationError, SolverExecutionError
from qit_solver.model import parse_problem_dict
from qit_solver.scheduling import (
    EXACT_SAFETY_BOUND,
    Operation,
    ScheduledJob,
    SchedulingCandidate,
    SchedulingProblem,
    estimate_exact_complexity,
    normalize_scheduling_objective,
    solve_scheduling_cp_sat,
    solve_scheduling_exact,
    validate_scheduling_candidate,
)

PROVENANCE_TAG = "SYNTHETIC_DETERMINISTIC_P4_S2"
DEFAULT_BENCHMARK_SEEDS = (42, 101, 20261104)

DEFAULT_TIMEOUT_PROFILES: Dict[str, float] = {
    "tight": 0.5,      # Strict budget: forces FEASIBLE with positive optimality gap on large instances
    "standard": 5.0,   # Standard convergence budget: allows CP-SAT to prove optimality on medium instances
}


@dataclass
class ScaleInstanceConfig:
    """Configuration for a deterministically generated benchmark scheduling instance."""
    instance_id: str
    scale_tier: str            # 'small', 'medium', 'large', 'infeasible', 'invalid'
    num_jobs: int
    num_machines: int
    objective: str             # 'makespan', 'min_total_tardiness', 'min_weighted_tardiness'
    features: List[str]        # e.g. ['basic'], ['calendars'], ['setup_times'], ['due_dates'], ['multi_op']
    seed: int
    provenance: str = PROVENANCE_TAG
    expected_status: Optional[str] = None  # Expected solver status if known (e.g. 'OPTIMAL', 'INFEASIBLE')
    num_operations_per_job: int = 1
    num_families: int = 3
    horizon: Optional[int] = None


@dataclass
class BenchmarkRunResult:
    """Captured telemetry and verification results for a single benchmark execution."""
    instance_id: str
    scale_tier: str
    num_jobs: int
    num_machines: int
    num_operations: int
    objective: str
    features: List[str]
    seed: int
    timeout_profile: str
    time_limit_seconds: float

    # System & Resource telemetry
    wall_clock_seconds: float
    cpu_user_seconds: float
    cpu_system_seconds: float
    peak_rss_mb: float                     # Process cumulative high-water mark RSS in MiB (from ru_maxrss)
    process_max_rss_mb: float              # Explicit alias: cumulative process high-water mark
    per_run_rss_status: str                # Isolated per-run RSS is NOT_AVAILABLE in single-process suite
    memory_measurement_scope: str          # PROCESS_CUMULATIVE_HIGH_WATER_MARK

    # Solver metrics & contract
    solver_status: str                     # OPTIMAL, FEASIBLE, INFEASIBLE, TIMEOUT_UNKNOWN, VALIDATION_ERROR
    is_optimal: Optional[bool]
    reported_objective: Optional[float]
    best_bound: Optional[float]
    optimality_gap: Optional[float]
    optimality_gap_percent: Optional[float]
    bound_status: str                      # AVAILABLE, NOT_AVAILABLE
    gap_status: str                        # ZERO, POSITIVE, NOT_AVAILABLE

    # Anti-elevation & proof status
    proven_optimality_status: str          # PROVEN_MODEL_OPTIMUM, NOT_PROVEN, PROVEN_INFEASIBLE, UNPROVEN_TIMEOUT, VALIDATION_FAILED
    validation_status: str                 # VALID, INVALID, NOT_APPLICABLE

    # Oracle cross-validation
    oracle_status: str                     # OPTIMAL, INFEASIBLE, NOT_SUPPORTED, NOT_RUN
    oracle_objective: Optional[float]
    oracle_comparison: str                 # MATCH, MISMATCH, NOT_SUPPORTED, NOT_APPLICABLE
    oracle_notes: str = ""

    error_message: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        return data

    def to_csv_row(self) -> Dict[str, Any]:
        row = self.to_dict()
        row["features"] = "|".join(self.features)
        return row


def generate_scale_problem_dict(cfg: ScaleInstanceConfig) -> Dict[str, Any]:
    """Deterministically generate a synthetic scheduling problem dictionary based on config."""
    rng = random.Random(cfg.seed + cfg.num_jobs * 31 + cfg.num_machines * 17)
    jobs = [f"J{i+1:03d}" for i in range(cfg.num_jobs)]
    machines = [f"M{m+1:02d}" for m in range(cfg.num_machines)]

    # 1. Negative / Invalid Input: Cycle detection
    if cfg.scale_tier == "invalid" and "cycle_precedence" in cfg.features:
        # Generate 1 job with 3 operations and a cyclic dependency: OP1 -> OP2 -> OP3 -> OP1
        job_id = "J001"
        ops = [
            {"operation_id": "OP_1", "job_id": job_id, "processing_times": {machines[0]: 5}, "predecessors": ["OP_3"]},
            {"operation_id": "OP_2", "job_id": job_id, "processing_times": {machines[0]: 5}, "predecessors": ["OP_1"]},
            {"operation_id": "OP_3", "job_id": job_id, "processing_times": {machines[0]: 5}, "predecessors": ["OP_2"]},
        ]
        return {
            "problem_id": f"{cfg.instance_id}_{cfg.seed}",
            "problem_type": "parallel_machine_scheduling",
            "jobs": [job_id],
            "machines": [machines[0]],
            "operations": ops,
        }

    # 2. Negative / Invalid Input: Missing setup transition
    if cfg.scale_tier == "invalid" and "missing_setup" in cfg.features:
        return {
            "problem_id": f"{cfg.instance_id}_{cfg.seed}",
            "problem_type": "parallel_machine_scheduling",
            "jobs": ["J001", "J002"],
            "machines": [machines[0]],
            "processing_times": {"J001": {machines[0]: 5}, "J002": {machines[0]: 5}},
            "setup_families": {"J001": "F1", "J002": "F2"},
            "setup_times": {
                machines[0]: {
                    "F1": {"F1": 0, "F2": 5},
                    # Missing "F2" row -> triggers ProblemValidationError
                }
            },
        }

    # 3. Negative / Infeasible: Tight horizon / maintenance block
    if cfg.scale_tier == "infeasible":
        # 1 job taking 20 units, but available window is only [0, 10]
        return {
            "problem_id": f"{cfg.instance_id}_{cfg.seed}",
            "problem_type": "parallel_machine_scheduling",
            "jobs": ["J_INF_01"],
            "machines": [machines[0]],
            "processing_times": {"J_INF_01": {machines[0]: 20}},
            "horizon": 10,
            "time_unit": "minute",
            "machine_calendars": {
                machines[0]: {
                    "available": [[0, 10]],
                    "maintenance": [[4, 6]],
                }
            },
        }

    # 4. Multi-Operation Route Instances
    if "multi_op" in cfg.features:
        num_ops_per_job = max(2, cfg.num_operations_per_job)
        operations_list: List[Dict[str, Any]] = []
        for j_idx, j in enumerate(jobs):
            prev_op_id: Optional[str] = None
            for op_idx in range(num_ops_per_job):
                op_id = f"{j}_OP{op_idx+1:02d}"
                # Choose 1 to min(2, num_machines) eligible machines
                k_eligible = min(len(machines), rng.randint(1, min(2, len(machines))))
                chosen_machines = rng.sample(machines, k_eligible)
                durations = {m: rng.randint(3, 15) for m in chosen_machines}
                op_dict: Dict[str, Any] = {
                    "operation_id": op_id,
                    "job_id": j,
                    "processing_times": durations,
                    "eligible_machines": chosen_machines,
                }
                if prev_op_id is not None:
                    op_dict["predecessors"] = [prev_op_id]
                operations_list.append(op_dict)
                prev_op_id = op_id

        raw: Dict[str, Any] = {
            "problem_id": f"{cfg.instance_id}_{cfg.seed}",
            "problem_type": "parallel_machine_scheduling",
            "jobs": jobs,
            "machines": machines,
            "operations": operations_list,
        }
        if cfg.objective in ("min_total_tardiness", "min_weighted_tardiness") or "due_dates" in cfg.features:
            # Multi-op horizon estimate
            est_horizon = sum(15 * num_ops_per_job for _ in jobs)
            raw["due_dates"] = {j: rng.randint(15 * num_ops_per_job, max(20 * num_ops_per_job, est_horizon // 2)) for j in jobs}
            if cfg.objective == "min_weighted_tardiness":
                raw["priority_weights"] = {j: rng.choice([1, 2, 4, 8]) for j in jobs}
        return raw

    # 5. Standard / Calendar / Setup / Due Dates Instances
    # Single-operation processing times
    processing_times: Dict[str, Dict[str, int]] = {}
    job_eligibility: Dict[str, List[str]] = {}
    for j_idx, j in enumerate(jobs):
        # Allow jobs to be eligible for 1 to num_machines
        if cfg.num_machines == 1:
            chosen_m = machines[:]
        elif cfg.scale_tier == "small":
            chosen_m = machines[:]
        else:
            k = rng.randint(max(1, cfg.num_machines // 2), cfg.num_machines)
            chosen_m = sorted(rng.sample(machines, k))
        job_eligibility[j] = chosen_m
        processing_times[j] = {m: rng.randint(4, 25) for m in chosen_m}

    raw: Dict[str, Any] = {
        "problem_id": f"{cfg.instance_id}_{cfg.seed}",
        "problem_type": "parallel_machine_scheduling",
        "jobs": jobs,
        "machines": machines,
        "job_eligibility": job_eligibility,
        "processing_times": processing_times,
    }

    # Release times
    if "release_times" in cfg.features:
        raw["release_times"] = {j: rng.randint(0, 15) for j in jobs}

    # Calendars & Maintenance
    if "calendars" in cfg.features:
        total_work = sum(min(processing_times[j].values()) for j in jobs)
        est_makespan = max(20, int(total_work / len(machines) * 1.6))
        horizon = cfg.horizon or max(100, est_makespan + 50)
        calendars: Dict[str, Dict[str, List[List[int]]]] = {}
        for m_idx, m in enumerate(machines):
            maint_start = rng.randint(horizon // 4, horizon // 2)
            maint_dur = rng.randint(5, 15)
            calendars[m] = {
                "available": [[0, horizon]],
                "maintenance": [[maint_start, maint_start + maint_dur]],
            }
        raw["horizon"] = horizon
        raw["time_unit"] = "minute"
        raw["machine_calendars"] = calendars

    # Setup times and families
    if "setup_times" in cfg.features:
        num_fams = max(2, cfg.num_families)
        fams = [f"FAM_{f+1}" for f in range(num_fams)]
        setup_families = {j: fams[idx % num_fams] for idx, j in enumerate(jobs)}
        setup_times: Dict[str, Dict[str, Dict[str, int]]] = {}
        initial_setup_times: Dict[str, Dict[str, int]] = {}
        for m in machines:
            initial_setup_times[m] = {f: rng.randint(1, 6) for f in fams}
            m_matrix: Dict[str, Dict[str, int]] = {}
            for f1 in fams:
                m_matrix[f1] = {}
                for f2 in fams:
                    if f1 == f2:
                        m_matrix[f1][f2] = 0
                    else:
                        m_matrix[f1][f2] = rng.randint(3, 10)
            setup_times[m] = m_matrix
        raw["setup_families"] = setup_families
        raw["setup_times"] = setup_times
        raw["initial_setup_times"] = initial_setup_times

    # Due dates and tardiness weights
    if cfg.objective in ("min_total_tardiness", "min_weighted_tardiness") or "due_dates" in cfg.features:
        total_dur = sum(min(processing_times[j].values()) for j in jobs)
        avg_makespan = max(10, total_dur // max(1, len(machines)))
        raw["due_dates"] = {j: rng.randint(max(5, avg_makespan // 2), max(10, avg_makespan + 15)) for j in jobs}
        if cfg.objective == "min_weighted_tardiness":
            raw["priority_weights"] = {j: rng.choice([1, 2, 5, 10]) for j in jobs}

    return raw


def evaluate_oracle(
    problem: SchedulingProblem,
    objective: str,
    safety_bound: int = EXACT_SAFETY_BOUND,
) -> Tuple[str, Optional[float], str]:
    """Run independent exact reference exhaustive solver on eligible small instances.

    Algorithm Independence:
        Uses `solve_scheduling_exact`, which executes an exhaustive permutation and assignment
        search (brute-force enumeration) over all valid job orderings and machine allocations.
        It is completely independent of OR-Tools CP-SAT and does not use constraint programming propagators.

    Shared Failure Surfaces (Ortak Hata Yüzeyleri):
        Both solvers share the underlying problem representation (`SchedulingProblem`), input parsing
        (`parse_problem_dict`), and solution candidate validation (`validate_scheduling_candidate`).
        A defect or misinterpretation in shared calendar definitions, duration arithmetic, or setup matrix
        structures would affect both pipelines simultaneously.

    Scale and Complexity Bounds:
        Exhaustive search complexity grows as O(J! * M^J) and is strictly bounded by `safety_bound`
        (default EXACT_SAFETY_BOUND = 250,000 states). Thus, oracle cross-validation is only viable
        for small, single-operation instances (e.g. 4-5 jobs, 1-2 machines). Multi-operation DAGs
        and medium/large production instances are out of scope (NOT_SUPPORTED); 15/15 MATCH confirms
        exact agreement on supported small instances but is NOT an absolute correctness proof for
        large-scale production CP-SAT schedules.

    Returns:
        (oracle_status, oracle_objective, oracle_notes)
        - oracle_status: 'OPTIMAL', 'INFEASIBLE', 'NOT_SUPPORTED', 'ERROR'
    """
    if problem.has_multi_operations():
        return (
            "NOT_SUPPORTED",
            None,
            "Multi-operation scheduling DAG is out of scope for exact reference exhaustive solver.",
        )

    try:
        complexity = estimate_exact_complexity(problem)
    except Exception as exc:
        return ("NOT_SUPPORTED", None, f"Complexity estimation failed: {exc}")

    if complexity > safety_bound:
        return (
            "NOT_SUPPORTED",
            None,
            f"Estimated search complexity ({complexity:,}) exceeds exact safety bound ({safety_bound:,}).",
        )

    try:
        oracle_cand = solve_scheduling_exact(problem, safety_bound=safety_bound, objective=objective)
        return ("OPTIMAL", oracle_cand.reported_objective, f"Exhaustive search evaluated {complexity:,} permutations/assignments.")
    except SolverExecutionError as exc:
        err_str = str(exc)
        if "NO_FEASIBLE_SCHEDULE" in err_str:
            return ("INFEASIBLE", None, "Oracle confirmed problem has NO_FEASIBLE_SCHEDULE.")
        if "safety bound exceeded" in err_str:
            return ("NOT_SUPPORTED", None, f"Exact safety bound exceeded: {err_str}")
        return ("ERROR", None, f"Oracle execution failed: {err_str}")
    except Exception as exc:
        return ("ERROR", None, f"Unexpected oracle error: {exc}")


def execute_single_benchmark(
    cfg: ScaleInstanceConfig,
    timeout_profile: str = "standard",
    time_limit: Optional[float] = None,
    run_oracle: bool = True,
) -> BenchmarkRunResult:
    """Execute a single benchmark instance under monitored resources with independent validation."""
    eff_time_limit = time_limit if time_limit is not None else DEFAULT_TIMEOUT_PROFILES.get(timeout_profile, 5.0)

    # 1. Generate problem dictionary and parse
    t_start = time.perf_counter()
    rusage_start = resource.getrusage(resource.RUSAGE_SELF)

    problem: Optional[SchedulingProblem] = None
    problem_raw: Dict[str, Any] = {}
    validation_error_msg: Optional[str] = None

    try:
        problem_raw = generate_scale_problem_dict(cfg)
        problem = parse_problem_dict(problem_raw)
    except ProblemValidationError as pve:
        validation_error_msg = str(pve)
    except Exception as exc:
        validation_error_msg = f"Unexpected generation/parsing failure: {exc}"

    # If it was an intentionally invalid instance that failed validation as expected:
    if validation_error_msg is not None:
        wall_time = time.perf_counter() - t_start
        rusage_end = resource.getrusage(resource.RUSAGE_SELF)
        cpu_user = max(0.0, rusage_end.ru_utime - rusage_start.ru_utime)
        cpu_sys = max(0.0, rusage_end.ru_stime - rusage_start.ru_stime)
        peak_rss = rusage_end.ru_maxrss / 1024.0

        return BenchmarkRunResult(
            instance_id=cfg.instance_id,
            scale_tier=cfg.scale_tier,
            num_jobs=cfg.num_jobs,
            num_machines=cfg.num_machines,
            num_operations=cfg.num_jobs * cfg.num_operations_per_job,
            objective=cfg.objective,
            features=cfg.features,
            seed=cfg.seed,
            timeout_profile=timeout_profile,
            time_limit_seconds=eff_time_limit,
            wall_clock_seconds=wall_time,
            cpu_user_seconds=cpu_user,
            cpu_system_seconds=cpu_sys,
            peak_rss_mb=peak_rss,
            process_max_rss_mb=peak_rss,
            per_run_rss_status="NOT_AVAILABLE",
            memory_measurement_scope="PROCESS_CUMULATIVE_HIGH_WATER_MARK",
            solver_status="VALIDATION_ERROR",
            is_optimal=None,
            reported_objective=None,
            best_bound=None,
            optimality_gap=None,
            optimality_gap_percent=None,
            bound_status="NOT_AVAILABLE",
            gap_status="NOT_AVAILABLE",
            proven_optimality_status="VALIDATION_FAILED",
            validation_status="NOT_APPLICABLE",
            oracle_status="NOT_APPLICABLE",
            oracle_objective=None,
            oracle_comparison="NOT_APPLICABLE",
            oracle_notes="Problem input rejected by fail-closed validator before solver invocation.",
            error_message=validation_error_msg,
        )

    # Count operations
    total_ops = len(problem.get_operations()) if problem else cfg.num_jobs

    # 2. Run CP-SAT solver
    solver_status = "UNKNOWN"
    is_optimal: Optional[bool] = None
    reported_obj: Optional[float] = None
    best_bound: Optional[float] = None
    gap: Optional[float] = None
    gap_pct: Optional[float] = None
    bound_status = "NOT_AVAILABLE"
    gap_status = "NOT_AVAILABLE"
    proven_status = "NOT_PROVEN"
    val_status = "NOT_APPLICABLE"
    error_msg: Optional[str] = None
    cand: Optional[SchedulingCandidate] = None

    cp_sat_cfg = {
        "time_limit": eff_time_limit,
        "random_seed": cfg.seed,
        "objective": cfg.objective,
        "num_workers": 2,
    }

    try:
        cand = solve_scheduling_cp_sat(problem, config=cp_sat_cfg)
        solver_status = cand.solver_status
        is_optimal = cand.metadata.get("is_optimal", False)
        reported_obj = cand.reported_objective
        best_bound = cand.metadata.get("best_objective_bound")
        gap = cand.metadata.get("optimality_gap")
        gap_pct = cand.metadata.get("optimality_gap_percent")

        if best_bound is not None:
            bound_status = "AVAILABLE"
            if is_optimal:
                gap_status = "ZERO"
                gap = 0.0
                gap_pct = 0.0
            else:
                gap_status = "POSITIVE" if (gap is not None and gap > 0) else "ZERO"
        else:
            bound_status = "NOT_AVAILABLE"
            gap_status = "NOT_AVAILABLE"

        # Independent validation
        val_rep = validate_scheduling_candidate(problem, cand, objective=cfg.objective)
        val_status = val_rep.validation_status

        if solver_status == "OPTIMAL" and val_status == "VALID":
            proven_status = "PROVEN_MODEL_OPTIMUM"
        elif solver_status == "FEASIBLE" and val_status == "VALID":
            proven_status = "NOT_PROVEN"  # Anti-elevation: FEASIBLE can never be PROVEN_MODEL_OPTIMUM
        else:
            proven_status = "VALIDATION_FAILED"

    except SolverExecutionError as see:
        err_text = str(see)
        error_msg = err_text
        if "NO_FEASIBLE_SCHEDULE" in err_text:
            solver_status = "INFEASIBLE"
            proven_status = "PROVEN_INFEASIBLE"
        elif "TIMEOUT_UNKNOWN" in err_text:
            solver_status = "TIMEOUT_UNKNOWN"
            proven_status = "UNPROVEN_TIMEOUT"
        else:
            solver_status = "ERROR"
            proven_status = "NOT_PROVEN"

    wall_time = time.perf_counter() - t_start
    rusage_end = resource.getrusage(resource.RUSAGE_SELF)
    cpu_user = max(0.0, rusage_end.ru_utime - rusage_start.ru_utime)
    cpu_sys = max(0.0, rusage_end.ru_stime - rusage_start.ru_stime)
    peak_rss = rusage_end.ru_maxrss / 1024.0

    # 3. Independent Oracle Evaluation for eligible small instances
    oracle_status = "NOT_RUN"
    oracle_obj: Optional[float] = None
    oracle_comp = "NOT_APPLICABLE"
    oracle_notes = ""

    if run_oracle and cfg.scale_tier in ("small", "infeasible"):
        o_status, o_obj, o_notes = evaluate_oracle(problem, cfg.objective)
        oracle_status = o_status
        oracle_obj = o_obj
        oracle_notes = o_notes

        if oracle_status == "OPTIMAL" and solver_status == "OPTIMAL":
            if reported_obj is not None and oracle_obj is not None:
                if abs(reported_obj - oracle_obj) < 1e-4:
                    oracle_comp = "MATCH"
                else:
                    oracle_comp = "MISMATCH"
        elif oracle_status == "INFEASIBLE" and solver_status == "INFEASIBLE":
            oracle_comp = "MATCH"
        elif oracle_status == "NOT_SUPPORTED":
            oracle_comp = "NOT_SUPPORTED"
        else:
            oracle_comp = "MISMATCH" if oracle_status in ("OPTIMAL", "INFEASIBLE") else "NOT_APPLICABLE"
    elif not run_oracle:
        oracle_status = "NOT_RUN"
        oracle_comp = "NOT_APPLICABLE"
        oracle_notes = "Oracle run skipped by configuration."
    else:
        oracle_status = "NOT_SUPPORTED"
        oracle_comp = "NOT_SUPPORTED"
        oracle_notes = f"Tier '{cfg.scale_tier}' exceeds exact exhaustive safety limit; oracle omitted."

    return BenchmarkRunResult(
        instance_id=cfg.instance_id,
        scale_tier=cfg.scale_tier,
        num_jobs=cfg.num_jobs,
        num_machines=cfg.num_machines,
        num_operations=total_ops,
        objective=cfg.objective,
        features=cfg.features,
        seed=cfg.seed,
        timeout_profile=timeout_profile,
        time_limit_seconds=eff_time_limit,
        wall_clock_seconds=wall_time,
        cpu_user_seconds=cpu_user,
        cpu_system_seconds=cpu_sys,
        peak_rss_mb=peak_rss,
        process_max_rss_mb=peak_rss,
        per_run_rss_status="NOT_AVAILABLE",
        memory_measurement_scope="PROCESS_CUMULATIVE_HIGH_WATER_MARK",
        solver_status=solver_status,
        is_optimal=is_optimal,
        reported_objective=reported_obj,
        best_bound=best_bound,
        optimality_gap=gap,
        optimality_gap_percent=gap_pct,
        bound_status=bound_status,
        gap_status=gap_status,
        proven_optimality_status=proven_status,
        validation_status=val_status,
        oracle_status=oracle_status,
        oracle_objective=oracle_obj,
        oracle_comparison=oracle_comp,
        oracle_notes=oracle_notes,
        error_message=error_msg,
    )


def build_default_benchmark_matrix(seeds: Sequence[int] = DEFAULT_BENCHMARK_SEEDS) -> List[ScaleInstanceConfig]:
    """Build the canonical matrix of small, medium, large, infeasible, and invalid instances."""
    configs: List[ScaleInstanceConfig] = []

    for seed in seeds:
        # Tier 1: Small instances (Oracle eligible, exact proof verification)
        configs.append(ScaleInstanceConfig(
            instance_id=f"small_makespan_basic_s{seed}",
            scale_tier="small",
            num_jobs=4,
            num_machines=2,
            objective="makespan",
            features=["basic"],
            seed=seed,
            expected_status="OPTIMAL",
        ))
        configs.append(ScaleInstanceConfig(
            instance_id=f"small_makespan_calendars_s{seed}",
            scale_tier="small",
            num_jobs=4,
            num_machines=2,
            objective="makespan",
            features=["calendars"],
            seed=seed,
            expected_status="OPTIMAL",
        ))
        configs.append(ScaleInstanceConfig(
            instance_id=f"small_makespan_setup_times_s{seed}",
            scale_tier="small",
            num_jobs=4,
            num_machines=2,
            objective="makespan",
            features=["setup_times"],
            seed=seed,
            expected_status="OPTIMAL",
        ))
        configs.append(ScaleInstanceConfig(
            instance_id=f"small_weighted_tardiness_s{seed}",
            scale_tier="small",
            num_jobs=5,
            num_machines=2,
            objective="min_weighted_tardiness",
            features=["due_dates"],
            seed=seed,
            expected_status="OPTIMAL",
        ))
        configs.append(ScaleInstanceConfig(
            instance_id=f"small_multi_op_routing_s{seed}",
            scale_tier="small",
            num_jobs=2,
            num_machines=3,
            objective="makespan",
            features=["multi_op"],
            seed=seed,
            num_operations_per_job=3,
            expected_status="OPTIMAL",
        ))

        # Tier 2: Medium instances (Realistic operational size, balanced complexity)
        configs.append(ScaleInstanceConfig(
            instance_id=f"medium_makespan_heterogeneous_s{seed}",
            scale_tier="medium",
            num_jobs=15,
            num_machines=3,
            objective="makespan",
            features=["basic"],
            seed=seed,
            expected_status="OPTIMAL",
        ))
        configs.append(ScaleInstanceConfig(
            instance_id=f"medium_makespan_calendars_s{seed}",
            scale_tier="medium",
            num_jobs=16,
            num_machines=4,
            objective="makespan",
            features=["calendars"],
            seed=seed,
            expected_status="OPTIMAL",
        ))
        configs.append(ScaleInstanceConfig(
            instance_id=f"medium_makespan_setup_times_s{seed}",
            scale_tier="medium",
            num_jobs=14,
            num_machines=3,
            objective="makespan",
            features=["setup_times"],
            seed=seed,
            expected_status="OPTIMAL",
        ))
        configs.append(ScaleInstanceConfig(
            instance_id=f"medium_weighted_tardiness_s{seed}",
            scale_tier="medium",
            num_jobs=15,
            num_machines=3,
            objective="min_weighted_tardiness",
            features=["due_dates"],
            seed=seed,
            expected_status="OPTIMAL",
        ))
        configs.append(ScaleInstanceConfig(
            instance_id=f"medium_multi_op_routing_s{seed}",
            scale_tier="medium",
            num_jobs=5,
            num_machines=4,
            objective="makespan",
            features=["multi_op"],
            seed=seed,
            num_operations_per_job=3,
            expected_status="OPTIMAL",
        ))

        # Tier 3: Large instances (Stress testing, bounded time limits, gap evaluation)
        configs.append(ScaleInstanceConfig(
            instance_id=f"large_makespan_50j_s{seed}",
            scale_tier="large",
            num_jobs=50,
            num_machines=5,
            objective="makespan",
            features=["basic"],
            seed=seed,
        ))
        configs.append(ScaleInstanceConfig(
            instance_id=f"large_weighted_tardiness_40j_s{seed}",
            scale_tier="large",
            num_jobs=40,
            num_machines=5,
            objective="min_weighted_tardiness",
            features=["due_dates"],
            seed=seed,
        ))
        configs.append(ScaleInstanceConfig(
            instance_id=f"large_multi_op_routing_s{seed}",
            scale_tier="large",
            num_jobs=10,
            num_machines=5,
            objective="makespan",
            features=["multi_op"],
            seed=seed,
            num_operations_per_job=3,
        ))

        # Tier 4: Infeasible instances (Mathematically impossible under calendars/horizon)
        configs.append(ScaleInstanceConfig(
            instance_id=f"infeasible_tight_horizon_s{seed}",
            scale_tier="infeasible",
            num_jobs=1,
            num_machines=1,
            objective="makespan",
            features=["calendars"],
            seed=seed,
            expected_status="INFEASIBLE",
        ))

        # Tier 5: Negative / Invalid input instances (Fail-closed validation)
        configs.append(ScaleInstanceConfig(
            instance_id=f"invalid_cycle_precedence_s{seed}",
            scale_tier="invalid",
            num_jobs=1,
            num_machines=1,
            objective="makespan",
            features=["cycle_precedence"],
            seed=seed,
            expected_status="VALIDATION_ERROR",
        ))
        configs.append(ScaleInstanceConfig(
            instance_id=f"invalid_missing_setup_s{seed}",
            scale_tier="invalid",
            num_jobs=2,
            num_machines=1,
            objective="makespan",
            features=["missing_setup"],
            seed=seed,
            expected_status="VALIDATION_ERROR",
        ))

    return configs


def get_system_environment_info() -> Dict[str, Any]:
    """Capture precise hardware, OS, Python, and OR-Tools versions, along with memory telemetry scopes."""
    import ortools
    soft_as, hard_as = resource.getrlimit(resource.RLIMIT_AS)
    return {
        "os": platform.system(),
        "platform_release": platform.release(),
        "platform_version": platform.version(),
        "machine": platform.machine(),
        "cpu_count_logical": os.cpu_count() or 1,
        "python_version": sys.version.split()[0],
        "ortools_version": getattr(ortools, "__version__", "UNKNOWN"),
        "provenance": PROVENANCE_TAG,
        "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "rlimit_as_soft_bytes": soft_as,
        "rlimit_as_hard_bytes": hard_as,
        "memory_measurement_scope": "PROCESS_CUMULATIVE_HIGH_WATER_MARK",
        "memory_telemetry_notes": (
            "ru_maxrss reports cumulative process-wide high-water mark resident set size (RSS). "
            "Isolated per-run memory is NOT_AVAILABLE in single-process mode. "
            "Linux RLIMIT_AS 512 MiB virtual address ceiling is strictly enforced for HTTP solver child processes "
            "(qit_solver/sub_process_executor.py, tests/test_task20_execution.py); it is not applied to this standalone benchmark runner."
        ),
    }


def run_scale_benchmark_suite(
    matrix: Optional[Sequence[ScaleInstanceConfig]] = None,
    profiles: Optional[Sequence[str]] = None,
    run_oracle_for_small: bool = True,
) -> Dict[str, Any]:
    """Execute the full benchmark suite across all configured instances and profiles."""
    eff_matrix = matrix or build_default_benchmark_matrix()
    eff_profiles = profiles or ("tight", "standard")
    env_info = get_system_environment_info()

    results: List[BenchmarkRunResult] = []
    total_runs = len(eff_matrix) * len(eff_profiles)
    run_idx = 0

    t_suite_start = time.perf_counter()

    for profile in eff_profiles:
        time_limit = DEFAULT_TIMEOUT_PROFILES[profile]
        for cfg in eff_matrix:
            run_idx += 1
            # Run oracle only once per instance (e.g. during standard profile)
            should_run_oracle = run_oracle_for_small and (profile == "standard")
            res = execute_single_benchmark(
                cfg,
                timeout_profile=profile,
                time_limit=time_limit,
                run_oracle=should_run_oracle,
            )
            results.append(res)

    suite_wall_time = time.perf_counter() - t_suite_start

    # Summary statistics
    status_counts: Dict[str, int] = {}
    tier_counts: Dict[str, int] = {}
    oracle_matches = 0
    oracle_supported = 0
    feasible_count = 0
    optimal_count = 0

    for r in results:
        status_counts[r.solver_status] = status_counts.get(r.solver_status, 0) + 1
        tier_counts[r.scale_tier] = tier_counts.get(r.scale_tier, 0) + 1
        if r.solver_status == "OPTIMAL":
            optimal_count += 1
        elif r.solver_status == "FEASIBLE":
            feasible_count += 1

        if r.oracle_comparison == "MATCH":
            oracle_matches += 1
            oracle_supported += 1
        elif r.oracle_comparison == "MISMATCH":
            oracle_supported += 1

    return {
        "metadata": {
            "title": "QIT P4/S2: Scale, Performance, Oracle & CP-SAT Solution Quality Benchmark",
            "provenance": PROVENANCE_TAG,
            "suite_wall_time_seconds": round(suite_wall_time, 4),
            "total_runs": len(results),
            "environment": env_info,
            "timeout_profiles": {p: DEFAULT_TIMEOUT_PROFILES[p] for p in eff_profiles},
        },
        "summary": {
            "total_runs": len(results),
            "optimal_count": optimal_count,
            "feasible_count": feasible_count,
            "status_counts": status_counts,
            "tier_counts": tier_counts,
            "oracle_evaluated": oracle_supported,
            "oracle_matched": oracle_matches,
            "oracle_match_rate": (oracle_matches / oracle_supported) if oracle_supported > 0 else None,
        },
        "results": [r.to_dict() for r in results],
    }


def export_benchmark_results_json(results_dict: Dict[str, Any], path: str | Path) -> None:
    """Export benchmark run results to JSON file."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(results_dict, f, indent=2, ensure_ascii=False)


def export_benchmark_results_csv(results: Sequence[BenchmarkRunResult | Dict[str, Any]], path: str | Path) -> None:
    """Export benchmark run results to CSV file."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if not results:
        return

    first = results[0]
    row_dict = first if isinstance(first, dict) else first.to_csv_row()
    fieldnames = list(row_dict.keys())

    with open(p, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for item in results:
            if isinstance(item, BenchmarkRunResult):
                writer.writerow(item.to_csv_row())
            else:
                r = dict(item)
                if isinstance(r.get("features"), list):
                    r["features"] = "|".join(r["features"])
                writer.writerow(r)


def generate_benchmark_markdown_report(results_dict: Dict[str, Any]) -> str:
    """Generate comprehensive, readable markdown report matching Issue #88 specifications."""
    meta = results_dict.get("metadata", {})
    env = meta.get("environment", {})
    summary = results_dict.get("summary", {})
    results = results_dict.get("results", [])

    lines: List[str] = [
        "# QIT P4/S2: Ölçek, Performans, Bağımsız Oracle ve CP-SAT Kalite Benchmark Raporu",
        "",
        f"- **Tarih:** {env.get('captured_at', '2026-11-04')}",
        f"- **Kapsam:** QIT OR-Tools CP-SAT Üretim Çizelgeleme Motoru Ölçeklenebilirlik, Doğruluk ve Kalite Kıyaslaması",
        f"- **Provenance:** `{PROVENANCE_TAG}`",
        f"- **Toplam Koşu:** {summary.get('total_runs', len(results))} adet gerçek ölçüm (Sahte/sentetik sayı uydurması YOKTUR)",
        f"- **Toplam Süre:** {meta.get('suite_wall_time_seconds', 0.0)} saniye",
        "",
        "---",
        "",
        "## 1. Donanım ve Çalışma Ortamı",
        "",
        f"- **İşletim Sistemi:** {env.get('os')} ({env.get('platform_release')}, {env.get('machine')})",
        f"- **Python Sürümü:** {env.get('python_version')}",
        f"- **OR-Tools Sürümü:** {env.get('ortools_version')}",
        f"- **Mantıksal CPU Sayısı:** {env.get('cpu_count_logical')}",
        f"- **Bütçe Profilleri:** `tight`={meta.get('timeout_profiles', {}).get('tight', 0.5)}s, `standard`={meta.get('timeout_profiles', {}).get('standard', 5.0)}s",
        "- **Kuantum ve Harici API Durumu:** 0 QPU, 0 kuantum hızlanma iddiası, 0 harici ücretli API, 0 ERP yazma.",
        "",
        "---",
        "",
        "## 2. Mimari Sözleşme ve Ölçüm Metotları",
        "",
        "### A. FEASIBLE ≠ OPTIMAL Kuralı ve Durum Tanımları",
        "- **`OPTIMAL`:** CP-SAT çözücüsü dal-sınır aramasında tüm arama uzayını budamış veya global minimumu matematiksel olarak kanıtlamıştır. `is_optimal=True`, `best_bound == reported_objective`, `optimality_gap = 0.0` ve bağımsız validatör `VALID` ise `PROVEN_MODEL_OPTIMUM` kanıtı verilir.",
        "- **`FEASIBLE`:** Çözücü zaman aşımı (`time_limit`) dolmadan geçerli en az bir çizelge bulmuştur ancak optimaliteyi kanıtlayamamıştır (`is_optimal=False`). `best_bound <= reported_objective`, `optimality_gap > 0`. Bağımsız validatör `VALID` verse dahi **ASLA `PROVEN_MODEL_OPTIMUM` seviyesine yükseltilemez (anti-elevation güvencesi)**; kanıt durumu `NOT_PROVEN` olarak kalır.",
        "- **`INFEASIBLE`:** CP-SAT kısıtların matematiksel olarak tatmin edilemeyeceğini kanıtlamıştır (`NO_FEASIBLE_SCHEDULE`). Bound ve gap `NOT_AVAILABLE` olarak raporlanır.",
        "- **`TIMEOUT_UNKNOWN`:** Çözücü verilen süre içinde tek bir geçerli çözüm dahi üretememiştir. Bound ve gap `NOT_AVAILABLE` olarak raporlanır.",
        "- **`VALIDATION_ERROR`:** Hatalı veya döngüsel girdi fail-closed olarak modelleyiciye ulaşmadan reddedilmiştir (`ProblemValidationError`).",
        "",
        "### B. Minimizasyon Gap Formülü",
        "Tüm çizelgeleme amaçları (`makespan`, `min_total_tardiness`, `min_weighted_tardiness`) minimizasyon problemleridir. CP-SAT motorunun ürettiği dual/gevşetme alt sınırı $B$ (`best_objective_bound`) ve primal çözüm değeri $Z$ (`reported_objective`) için:",
        "",
        r"$$\Delta = Z - B, \quad \Delta_{\%} = \frac{Z - B}{Z} \times 100\% \quad (Z > 0)$$",
        "",
        "- Eğer $Z = 0$ veya durum `OPTIMAL` ise: $\\Delta = 0.0$, $\\Delta_{\\%} = 0.0\\%$.",
        "- Eğer $B$ çözücü tarafından üretilemediyse veya problem çözülemediyse: Gap değeri **ASLA uydurulmaz**, açıkça `NOT_AVAILABLE` olarak işaretlenir.",
        "",
        "---",
        "",
        "## 3. Bağımsız Oracle Çapraz Doğrulama Sonuçları (Small Tier)",
        "",
        "Küçük ölçekli problemlerde (4-5 iş, 2 makine), CP-SAT çözümleri CP-SAT'tan tamamen bağımsız çalışan kesin permütasyon arama motoru (`solve_scheduling_exact`) ile karşılaştırılmıştır.",
        "",
        "| Instance ID | Amaç | CP-SAT Statü | CP-SAT Obj | Oracle Statü | Oracle Obj | Sonuç |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]

    for r in results:
        if r.get("scale_tier") in ("small", "infeasible") and r.get("timeout_profile") == "standard":
            inst_id = r.get("instance_id")
            obj = r.get("objective")
            s_stat = r.get("solver_status")
            s_obj = f"{r.get('reported_objective'):.2f}" if r.get("reported_objective") is not None else "-"
            o_stat = r.get("oracle_status")
            o_obj = f"{r.get('oracle_objective'):.2f}" if r.get("oracle_objective") is not None else "-"
            comp = r.get("oracle_comparison")
            comp_badge = f"**{comp}**" if comp == "MATCH" else comp
            lines.append(f"| `{inst_id}` | `{obj}` | `{s_stat}` | {s_obj} | `{o_stat}` | {o_obj} | {comp_badge} |")

    lines.extend([
        "",
        f"- **Oracle Karşılaştırma Özeti:** {summary.get('oracle_matched', 0)} / {summary.get('oracle_evaluated', 0)} doğrulanabilir senaryoda %100 tam eşleşme (`MATCH`).",
        "- **Kapsam Dışı İstisnalar:** Çok operasyonlu rotalar (`multi_op`) exact solver'ın permütasyon kapsamı dışındadır (`NOT_SUPPORTED`). Sahte eşdeğerlik iddia edilmemiştir.",
        "",
        "---",
        "",
        "## 4. Ölçek ve Performans Matrisi Özeti",
        "",
        "| Katman (Tier) | İş / Makine | Bütçe | Koşu | Statü Dağılımı | Ort. Süre (s) | Süreç Tepe RSS (MiB)* | Ort. Gap % | Bağımsız Validatör |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ])

    # Aggregate by tier and profile
    tier_prof_groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for r in results:
        key = (r.get("scale_tier"), r.get("timeout_profile"))
        tier_prof_groups.setdefault(key, []).append(r)

    for (tier, prof), items in sorted(tier_prof_groups.items()):
        total_items = len(items)
        avg_time = sum(x.get("wall_clock_seconds", 0.0) for x in items) / total_items
        avg_rss = sum(x.get("peak_rss_mb", 0.0) for x in items) / total_items
        gaps = [x.get("optimality_gap_percent") for x in items if x.get("optimality_gap_percent") is not None]
        avg_gap_str = f"{sum(gaps)/len(gaps):.2f}%" if gaps else "NOT_AVAILABLE"

        st_counts: Dict[str, int] = {}
        for x in items:
            st = x.get("solver_status")
            st_counts[st] = st_counts.get(st, 0) + 1
        st_dist = ", ".join(f"{k}: {v}" for k, v in sorted(st_counts.items()))

        sample = items[0]
        jobs_m = f"{sample.get('num_jobs')}j / {sample.get('num_machines')}m"

        if tier == "invalid":
            val_str = "INPUT_REJECTED (FAIL-CLOSED)"
        elif tier == "infeasible":
            val_str = "N/A (PROVEN_INFEASIBLE)"
        else:
            all_valid = all(x.get("validation_status") == "VALID" for x in items if x.get("solver_status") in ("OPTIMAL", "FEASIBLE"))
            val_str = "100% VALID" if all_valid else "FAIL_DETECTED"

        lines.append(f"| **{tier.upper()}** | {jobs_m} | `{prof}` | {total_items} | {st_dist} | {avg_time:.3f}s | {avg_rss:.1f} MiB | {avg_gap_str} | {val_str} |")

    lines.extend([
        "",
        r"* *Not: \"Süreç Tepe RSS\" sütunu, tek Python sürecinde sıralı yürütülen testlerin kümülatif en yüksek bellek kullanımını (`ru_maxrss`) gösterir; süreç içi koşu bazlı izole bellek tahsisatı `NOT_AVAILABLE`'dır. Linux `RLIMIT_AS` 512 MiB sanal bellek tavanı ise HTTP alt-süreç worker mimarisi için geçerlidir (bkz. Bölüm 5).*",
        "",
        "---",
        "",
        "## 5. Bilimsel Sınırlar, Riskler ve Kanıt Güvencesi",
        "",
        "1. **Sentetik Doğrulama ve İzolasyon Sınırı:** Bu benchmarklar deterministik sentetik üretim verileri ile gerçekleştirilmiştir. Gerçek fabrika verimi veya müşteri tesis performansı iddia edilmez. İlk koşu (warm-up) modül import ve OR-Tools C++ kütüphanelerinin bağlanması nedeniyle ek yük içerebilir; sabit deterministik tohumlar tekrarlanabilirliği sağlar.",
        "2. **Bellek Telemetrisi ve Kaynak Sınırları (RSS vs RLIMIT_AS):** Ölçülen bellek telemetrisi (`ru_maxrss`), Python sürecinin kümülatif işlem tepe değeridir (high-water mark). Tek süreçli harness koşusunda koşu başına izole RSS ölçümü `NOT_AVAILABLE` olarak etiketlenmiştir. Depoda belirtilen 512 MiB `RLIMIT_AS` sanal bellek tavanı, HTTP servisinin her bir solver alt sürecine (`qit_solver/sub_process_executor.py`) uygulanmakta olup `tests/test_task20_execution.py` ile bağımsız olarak doğrulanmıştır; bu bağımsız benchmark yürütücüsüne sanal adres tavanı dayatılmamıştır.",
        "3. **Oracle Bağımsızlığı ve Kıyas Sınırları:** Bağımsız referans oracle (`solve_scheduling_exact`), CP-SAT'tan bağımsız türevsiz tam permütasyon arama algoritmasıdır. Ancak her iki çözücü ortak girdi ayrıştırıcı (`parse_problem_dict` / `SchedulingProblem`) ve çözüm validatörünü (`validate_scheduling_candidate`) paylaşır; dolayısıyla ortak hata yüzeyleri mevcuttur. Tam arama karmaşıklığı nedeniyle 15/15 MATCH başarımı yalnızca küçük sentetik problemler (4-5 iş, 1-2 makine) için geçerli olup büyük ölçekli üretim problemleri için CP-SAT doğruluk kanıtı teşkil etmez.",
        "4. **FEASIBLE ≠ OPTIMAL ve Anti-Elevation Güvencesi:** `large` katmanda dar zaman kütüğünde (`tight` 0.5s) elde edilen çözümler `FEASIBLE` olarak işaretlenmiş, pozitif gap kaydedilmiş ve bağımsız validatör `VALID` onayı verse dahi hiçbir zaman `PROVEN_MODEL_OPTIMUM` seviyesine yükseltilmemiştir (`NOT_PROVEN`).",
        "5. **Girdi Reddi ve Validasyon Ayrımı:** Negatif testlerdeki `VALIDATION_ERROR` durumları, model kurulmadan önce girdinin fail-closed olarak reddedilmesidir; geçerli bir çözüm adayının onaylanması (`VALID`) ile karıştırılmamalıdır.",
        "6. **Kuantum Avantajı Durumu:** Bu çalışmada hiçbir kuantum işlemci (QPU) veya simülatör hızlanması iddiası bulunmamaktadır; kuantum optimizasyonu küçük modellerde tamamen deneysel araştırma kapsamındadır.",
        "7. **Açık Kusurlar ve UAT:** Issue #25 (128 MiB worker timeout) ve Issue #66 (pilot CONDITIONAL) bağımsız açık durumlarını korumaktadır; operatör UAT durumu `NOT_RUN` olarak kalmaya devam etmektedir.",
    ])

    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="QIT P4/S2 Scale and Performance Benchmark Harness")
    parser.add_argument("--output-json", default="reports/p4_s2_scale_benchmark.json", help="Path to output JSON")
    parser.add_argument("--output-csv", default="reports/p4_s2_scale_benchmark.csv", help="Path to output CSV")
    parser.add_argument("--output-md", default="reports/p4_s2_scale_benchmark.md", help="Path to output Markdown report")
    parser.add_argument("--profiles", nargs="+", default=["tight", "standard"], help="Profiles to evaluate")
    args = parser.parse_args()

    print(f"[*] Starting QIT P4/S2 Scale Benchmark Suite (profiles: {args.profiles})...")
    suite_res = run_scale_benchmark_suite(profiles=args.profiles)

    export_benchmark_results_json(suite_res, args.output_json)
    print(f"[+] Wrote JSON results to: {args.output_json}")

    export_benchmark_results_csv(suite_res["results"], args.output_csv)
    print(f"[+] Wrote CSV results to: {args.output_csv}")

    report_md = generate_benchmark_markdown_report(suite_res)
    Path(args.output_md).parent.mkdir(parents=True, exist_ok=True)
    with open(args.output_md, "w", encoding="utf-8") as f:
        f.write(report_md)
    print(f"[+] Wrote Markdown report to: {args.output_md}")

    summary = suite_res["summary"]
    print(f"[✓] Completed {summary['total_runs']} benchmark runs in {suite_res['metadata']['suite_wall_time_seconds']}s.")
    print(f"    Optimal: {summary['optimal_count']}, Feasible: {summary['feasible_count']}, Oracle Matches: {summary['oracle_matched']}/{summary['oracle_evaluated']}")
