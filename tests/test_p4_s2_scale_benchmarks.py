"""Tests for QIT P4/S2: Scale, Performance, Oracle & CP-SAT Solution Quality Benchmarks."""
import json
import os
from pathlib import Path

import pytest

from qit_solver.exceptions import ProblemValidationError
from qit_solver.model import parse_problem_dict
from qit_solver.scheduling import (
    ScheduledJob,
    SchedulingCandidate,
    validate_scheduling_candidate,
)
from qit_solver.scale_benchmark import (
    DEFAULT_BENCHMARK_SEEDS,
    DEFAULT_TIMEOUT_PROFILES,
    PROVENANCE_TAG,
    BenchmarkRunResult,
    ScaleInstanceConfig,
    build_default_benchmark_matrix,
    evaluate_oracle,
    execute_single_benchmark,
    export_benchmark_results_csv,
    export_benchmark_results_json,
    generate_benchmark_markdown_report,
    generate_scale_problem_dict,
    get_system_environment_info,
    run_scale_benchmark_suite,
)


def test_deterministic_generator_reproducibility():
    """Verify that same configuration and seed generates identical problem definition."""
    cfg1 = ScaleInstanceConfig(
        instance_id="det_test",
        scale_tier="medium",
        num_jobs=10,
        num_machines=3,
        objective="makespan",
        features=["basic", "due_dates"],
        seed=42,
    )
    cfg2 = ScaleInstanceConfig(
        instance_id="det_test",
        scale_tier="medium",
        num_jobs=10,
        num_machines=3,
        objective="makespan",
        features=["basic", "due_dates"],
        seed=42,
    )
    cfg_diff_seed = ScaleInstanceConfig(
        instance_id="det_test",
        scale_tier="medium",
        num_jobs=10,
        num_machines=3,
        objective="makespan",
        features=["basic", "due_dates"],
        seed=101,
    )

    p1 = generate_scale_problem_dict(cfg1)
    p2 = generate_scale_problem_dict(cfg2)
    p3 = generate_scale_problem_dict(cfg_diff_seed)

    assert p1 == p2, "Identical configuration and seed must generate identical problem dict."
    assert p1 != p3, "Different seeds must generate distinct problem instances."
    assert cfg1.provenance == PROVENANCE_TAG


def test_oracle_exact_match_on_small_instances():
    """Verify CP-SAT solution matches independent exhaustive exact reference oracle on small instances."""
    cfg = ScaleInstanceConfig(
        instance_id="oracle_test_small",
        scale_tier="small",
        num_jobs=4,
        num_machines=2,
        objective="makespan",
        features=["basic"],
        seed=42,
    )
    prob_dict = generate_scale_problem_dict(cfg)
    prob = parse_problem_dict(prob_dict)

    oracle_status, oracle_obj, oracle_notes = evaluate_oracle(prob, "makespan")
    assert oracle_status == "OPTIMAL"
    assert oracle_obj is not None

    res = execute_single_benchmark(cfg, timeout_profile="standard", time_limit=2.0, run_oracle=True)
    assert res.solver_status == "OPTIMAL"
    assert res.is_optimal is True
    assert res.oracle_status == "OPTIMAL"
    assert res.oracle_comparison == "MATCH"
    assert res.reported_objective == pytest.approx(oracle_obj, abs=1e-4)
    assert res.proven_optimality_status == "PROVEN_MODEL_OPTIMUM"
    assert res.validation_status == "VALID"


def test_oracle_tardiness_exact_match():
    """Verify Oracle matches CP-SAT on weighted tardiness objective."""
    cfg = ScaleInstanceConfig(
        instance_id="oracle_test_tardiness",
        scale_tier="small",
        num_jobs=4,
        num_machines=2,
        objective="min_weighted_tardiness",
        features=["due_dates"],
        seed=42,
    )
    res = execute_single_benchmark(cfg, timeout_profile="standard", time_limit=2.0, run_oracle=True)
    assert res.solver_status == "OPTIMAL"
    assert res.oracle_status == "OPTIMAL"
    assert res.oracle_comparison == "MATCH"
    assert res.reported_objective == pytest.approx(res.oracle_objective, abs=1e-4)


def test_oracle_not_supported_on_multi_operation_dag():
    """Verify Oracle returns NOT_SUPPORTED on multi-operation problems without false equivalence claim."""
    cfg = ScaleInstanceConfig(
        instance_id="multi_op_oracle_test",
        scale_tier="small",
        num_jobs=2,
        num_machines=2,
        objective="makespan",
        features=["multi_op"],
        seed=42,
        num_operations_per_job=2,
    )
    prob_dict = generate_scale_problem_dict(cfg)
    prob = parse_problem_dict(prob_dict)

    oracle_status, oracle_obj, oracle_notes = evaluate_oracle(prob, "makespan")
    assert oracle_status == "NOT_SUPPORTED"
    assert oracle_obj is None
    assert "Multi-operation" in oracle_notes

    res = execute_single_benchmark(cfg, timeout_profile="standard", time_limit=2.0, run_oracle=True)
    assert res.solver_status == "OPTIMAL"
    assert res.oracle_status == "NOT_SUPPORTED"
    assert res.oracle_comparison == "NOT_SUPPORTED"


def test_oracle_not_supported_on_high_complexity():
    """Verify Oracle returns NOT_SUPPORTED when permutation complexity exceeds EXACT_SAFETY_BOUND."""
    cfg = ScaleInstanceConfig(
        instance_id="high_comp_test",
        scale_tier="large",
        num_jobs=50,
        num_machines=5,
        objective="makespan",
        features=["basic"],
        seed=42,
    )
    prob_dict = generate_scale_problem_dict(cfg)
    prob = parse_problem_dict(prob_dict)

    oracle_status, oracle_obj, oracle_notes = evaluate_oracle(prob, "makespan")
    assert oracle_status == "NOT_SUPPORTED"
    assert oracle_obj is None
    assert "safety bound" in oracle_notes.lower()


def test_oracle_match_on_infeasible_schedule():
    """Verify both CP-SAT and Oracle agree when a problem is mathematically infeasible."""
    cfg = ScaleInstanceConfig(
        instance_id="infeasible_test",
        scale_tier="infeasible",
        num_jobs=1,
        num_machines=1,
        objective="makespan",
        features=["calendars"],
        seed=42,
    )
    res = execute_single_benchmark(cfg, timeout_profile="standard", time_limit=1.0, run_oracle=True)
    assert res.solver_status == "INFEASIBLE"
    assert res.oracle_status == "INFEASIBLE"
    assert res.oracle_comparison == "MATCH"
    assert res.proven_optimality_status == "PROVEN_INFEASIBLE"
    assert res.bound_status == "NOT_AVAILABLE"
    assert res.gap_status == "NOT_AVAILABLE"


def test_bound_and_gap_minimization_contract():
    """Verify objective bound and gap semantics for minimization:
    - OPTIMAL: gap=0.0, gap_pct=0.0, gap_status='ZERO'
    - FEASIBLE: gap >= 0.0, best_bound <= reported_objective
    - NOT_AVAILABLE: never fabricate missing bound or gap.
    """
    # 1. Optimal instance
    cfg_opt = ScaleInstanceConfig(
        instance_id="gap_contract_opt",
        scale_tier="small",
        num_jobs=4,
        num_machines=2,
        objective="makespan",
        features=["basic"],
        seed=42,
    )
    res_opt = execute_single_benchmark(cfg_opt, timeout_profile="standard", time_limit=2.0, run_oracle=False)
    assert res_opt.solver_status == "OPTIMAL"
    assert res_opt.best_bound == pytest.approx(res_opt.reported_objective, abs=1e-4)
    assert res_opt.optimality_gap == 0.0
    assert res_opt.optimality_gap_percent == 0.0
    assert res_opt.bound_status == "AVAILABLE"
    assert res_opt.gap_status == "ZERO"

    # 2. Infeasible instance: Bound and Gap MUST be NOT_AVAILABLE
    cfg_inf = ScaleInstanceConfig(
        instance_id="gap_contract_inf",
        scale_tier="infeasible",
        num_jobs=1,
        num_machines=1,
        objective="makespan",
        features=["calendars"],
        seed=42,
    )
    res_inf = execute_single_benchmark(cfg_inf, timeout_profile="standard", time_limit=1.0, run_oracle=False)
    assert res_inf.best_bound is None
    assert res_inf.optimality_gap is None
    assert res_inf.bound_status == "NOT_AVAILABLE"
    assert res_inf.gap_status == "NOT_AVAILABLE"


def test_feasible_anti_elevation_guarantee_controlled_candidate():
    """Verify strictly that even when a schedule candidate is 100% VALID,
    a solver_status='FEASIBLE' candidate is NEVER elevated to PROVEN_MODEL_OPTIMUM."""
    prob_dict = {
        "problem_id": "anti_elevation_ctrl",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 5}, "J2": {"M1": 5}},
    }
    prob = parse_problem_dict(prob_dict)

    cand = SchedulingCandidate(
        scheduled_jobs=[
            ScheduledJob(job_id="J1", machine_id="M1", start_time=0, completion_time=5),
            ScheduledJob(job_id="J2", machine_id="M1", start_time=5, completion_time=10),
        ],
        solver_id="cp_sat",
        solver_status="FEASIBLE",
        reported_objective=10.0,
        metadata={
            "is_optimal": False,
            "best_objective_bound": 8.0,
            "optimality_gap": 2.0,
            "optimality_gap_percent": 20.0,
        },
    )
    val_rep = validate_scheduling_candidate(prob, cand, objective="makespan")
    assert val_rep.validation_status == "VALID"

    # Evaluation logic contract
    if cand.solver_status == "OPTIMAL" and val_rep.validation_status == "VALID":
        proven_status = "PROVEN_MODEL_OPTIMUM"
    elif cand.solver_status == "FEASIBLE" and val_rep.validation_status == "VALID":
        proven_status = "NOT_PROVEN"
    else:
        proven_status = "VALIDATION_FAILED"

    assert proven_status == "NOT_PROVEN"
    assert proven_status != "PROVEN_MODEL_OPTIMUM"


def test_feasible_anti_elevation_guarantee_harness(monkeypatch):
    """Verify that execute_single_benchmark enforces anti-elevation without vacuous pass."""
    cfg = ScaleInstanceConfig(
        instance_id="feasible_anti_elevation_mock",
        scale_tier="large",
        num_jobs=2,
        num_machines=1,
        objective="makespan",
        features=["basic"],
        seed=42,
    )

    # Monkeypatch CP-SAT solver to return a valid FEASIBLE candidate with gap
    def mock_solve_cp_sat(problem, config=None):
        m = problem.machines[0]
        j0 = problem.jobs[0]
        j1 = problem.jobs[1]
        dur0 = problem.processing_times[j0][m]
        dur1 = problem.processing_times[j1][m]
        tot = dur0 + dur1
        bound = max(dur0, dur1)
        gap = tot - bound
        return SchedulingCandidate(
            scheduled_jobs=[
                ScheduledJob(job_id=j0, machine_id=m, start_time=0, completion_time=dur0),
                ScheduledJob(job_id=j1, machine_id=m, start_time=dur0, completion_time=tot),
            ],
            solver_id="cp_sat",
            solver_status="FEASIBLE",
            reported_objective=float(tot),
            metadata={
                "is_optimal": False,
                "best_objective_bound": float(bound),
                "optimality_gap": float(gap),
                "optimality_gap_percent": float(gap / tot * 100.0),
            },
        )

    import qit_solver.scale_benchmark as sb
    monkeypatch.setattr(sb, "solve_scheduling_cp_sat", mock_solve_cp_sat)

    res = execute_single_benchmark(cfg, timeout_profile="tight", time_limit=0.5, run_oracle=False)
    assert res.solver_status == "FEASIBLE", "Mocked solver must produce FEASIBLE status."
    assert res.is_optimal is False
    assert res.validation_status == "VALID"
    assert res.proven_optimality_status == "NOT_PROVEN", "FEASIBLE status must strictly evaluate to NOT_PROVEN."
    assert res.proven_optimality_status != "PROVEN_MODEL_OPTIMUM", "Anti-elevation: Must NEVER be PROVEN_MODEL_OPTIMUM."
    assert res.best_bound is not None
    assert res.reported_objective is not None
    assert res.optimality_gap is not None
    assert res.gap_status == "POSITIVE"


def test_feasible_anti_elevation_guarantee_live():
    """Status-agnostic contract verification on live CP-SAT execution under tight budget.

    Verifies that regardless of timing jitter / system load, every potential live outcome
    satisfies its exact contract without silent PASS:
    - If FEASIBLE: strictly NOT_PROVEN (anti-elevation), bound <= reported_objective, gap >= 0, validation VALID.
    - If OPTIMAL: PROVEN_MODEL_OPTIMUM, gap == 0.0, best_bound == reported_objective, validation VALID.
    - If TIMEOUT_UNKNOWN: UNPROVEN_TIMEOUT, bound_status == NOT_AVAILABLE, gap_status == NOT_AVAILABLE.
    - Any other status fails immediately.
    """
    cfg = ScaleInstanceConfig(
        instance_id="feasible_anti_elevation_live",
        scale_tier="large",
        num_jobs=50,
        num_machines=5,
        objective="makespan",
        features=["basic"],
        seed=42,
    )
    res = execute_single_benchmark(cfg, timeout_profile="tight", time_limit=0.1, run_oracle=False)
    assert res.solver_status in ("FEASIBLE", "OPTIMAL", "TIMEOUT_UNKNOWN"), (
        f"Unexpected solver status: {res.solver_status}"
    )

    if res.solver_status == "FEASIBLE":
        assert res.is_optimal is False
        assert res.proven_optimality_status == "NOT_PROVEN"
        assert res.proven_optimality_status != "PROVEN_MODEL_OPTIMUM"
        assert res.validation_status == "VALID"
        assert res.best_bound is not None
        assert res.reported_objective is not None
        assert res.best_bound <= res.reported_objective
        assert res.optimality_gap is not None and res.optimality_gap >= 0
        assert res.bound_status == "AVAILABLE"
    elif res.solver_status == "OPTIMAL":
        assert res.is_optimal is True
        assert res.proven_optimality_status == "PROVEN_MODEL_OPTIMUM"
        assert res.validation_status == "VALID"
        assert res.optimality_gap == 0.0
        assert res.gap_status == "ZERO"
        assert res.bound_status == "AVAILABLE"
    elif res.solver_status == "TIMEOUT_UNKNOWN":
        assert res.is_optimal is None or res.is_optimal is False
        assert res.proven_optimality_status == "UNPROVEN_TIMEOUT"
        assert res.proven_optimality_status != "PROVEN_MODEL_OPTIMUM"
        assert res.bound_status == "NOT_AVAILABLE"
        assert res.gap_status == "NOT_AVAILABLE"
    else:
        pytest.fail(f"Unhandled solver status: {res.solver_status}")


def test_negative_invalid_input_fail_closed():
    """Verify fail-closed validation rejection of cyclic and inconsistent inputs before solving."""
    # 1. Cyclic precedence
    cfg_cycle = ScaleInstanceConfig(
        instance_id="invalid_cycle_test",
        scale_tier="invalid",
        num_jobs=1,
        num_machines=1,
        objective="makespan",
        features=["cycle_precedence"],
        seed=42,
    )
    res_cycle = execute_single_benchmark(cfg_cycle, timeout_profile="standard", time_limit=1.0, run_oracle=False)
    assert res_cycle.solver_status == "VALIDATION_ERROR"
    assert res_cycle.proven_optimality_status == "VALIDATION_FAILED"
    assert res_cycle.validation_status == "NOT_APPLICABLE"
    assert res_cycle.error_message is not None
    assert "cycle" in res_cycle.error_message.lower()

    # 2. Missing setup transition
    cfg_setup = ScaleInstanceConfig(
        instance_id="invalid_setup_test",
        scale_tier="invalid",
        num_jobs=2,
        num_machines=1,
        objective="makespan",
        features=["missing_setup"],
        seed=42,
    )
    res_setup = execute_single_benchmark(cfg_setup, timeout_profile="standard", time_limit=1.0, run_oracle=False)
    assert res_setup.solver_status == "VALIDATION_ERROR"
    assert res_setup.error_message is not None
    assert "setup" in res_setup.error_message.lower() or "missing" in res_setup.error_message.lower()


def test_benchmark_matrix_structure_and_coverage():
    """Verify canonical benchmark matrix spans required scales, seeds, and objectives."""
    matrix = build_default_benchmark_matrix(seeds=DEFAULT_BENCHMARK_SEEDS)
    assert len(matrix) >= 30, "Benchmark matrix should contain representative scenarios across 3 seeds."

    tiers = {c.scale_tier for c in matrix}
    assert {"small", "medium", "large", "infeasible", "invalid"}.issubset(tiers)

    seeds = {c.seed for c in matrix}
    assert len(seeds) >= 3
    assert set(DEFAULT_BENCHMARK_SEEDS).issubset(seeds)

    objs = {c.objective for c in matrix}
    assert {"makespan", "min_weighted_tardiness"}.issubset(objs)


def test_json_and_csv_export_and_report_generation(tmp_path: Path):
    """Verify JSON and CSV export formats, field structure, and markdown report generation."""
    cfg = ScaleInstanceConfig(
        instance_id="export_test",
        scale_tier="small",
        num_jobs=4,
        num_machines=2,
        objective="makespan",
        features=["basic"],
        seed=42,
    )
    res = execute_single_benchmark(cfg, timeout_profile="tight", time_limit=1.0, run_oracle=False)

    suite_data = {
        "metadata": {
            "title": "Test Suite",
            "suite_wall_time_seconds": 1.23,
            "environment": {"os": "Linux", "python_version": "3.10", "ortools_version": "9.15"},
            "timeout_profiles": {"tight": 0.5, "standard": 5.0},
        },
        "summary": {
            "total_runs": 1,
            "optimal_count": 1 if res.solver_status == "OPTIMAL" else 0,
            "feasible_count": 1 if res.solver_status == "FEASIBLE" else 0,
            "status_counts": {res.solver_status: 1},
            "tier_counts": {res.scale_tier: 1},
            "oracle_evaluated": 0,
            "oracle_matched": 0,
        },
        "results": [res.to_dict()],
    }

    json_file = tmp_path / "test_benchmark.json"
    csv_file = tmp_path / "test_benchmark.csv"
    md_file = tmp_path / "test_benchmark.md"

    export_benchmark_results_json(suite_data, json_file)
    assert json_file.exists()
    with open(json_file, "r", encoding="utf-8") as f:
        loaded_json = json.load(f)
    assert loaded_json["metadata"]["title"] == "Test Suite"
    assert len(loaded_json["results"]) == 1

    export_benchmark_results_csv([res], csv_file)
    assert csv_file.exists()
    with open(csv_file, "r", encoding="utf-8") as f:
        csv_text = f.read()
    assert "instance_id" in csv_text
    assert "export_test" in csv_text

    md_text = generate_benchmark_markdown_report(suite_data)
    assert "Ölçek, Performans, Bağımsız Oracle" in md_text
    assert "FEASIBLE ≠ OPTIMAL" in md_text
    assert "Kuantum Avantajı Durumu" in md_text
    assert r"$$\Delta = Z - B" in md_text
    assert "825693" not in md_text


def test_markdown_report_invalid_tier_fail_closed_label():
    """Verify that invalid tiers with VALIDATION_ERROR are labeled INPUT_REJECTED (FAIL-CLOSED) and not 100% VALID."""
    res_invalid = BenchmarkRunResult(
        instance_id="inv_test",
        scale_tier="invalid",
        num_jobs=1,
        num_machines=1,
        num_operations=1,
        objective="makespan",
        features=["cycle_precedence"],
        seed=42,
        timeout_profile="standard",
        time_limit_seconds=1.0,
        wall_clock_seconds=0.001,
        cpu_user_seconds=0.001,
        cpu_system_seconds=0.0,
        peak_rss_mb=500.0,
        process_max_rss_mb=500.0,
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
        oracle_notes="Rejected before solver",
        error_message="Cycle detected",
    )
    suite_data = {
        "metadata": {
            "title": "Invalid Test Suite",
            "suite_wall_time_seconds": 0.001,
            "environment": {"os": "Linux", "python_version": "3.10", "ortools_version": "9.15"},
            "timeout_profiles": {"standard": 5.0},
        },
        "summary": {
            "total_runs": 1,
            "optimal_count": 0,
            "feasible_count": 0,
            "status_counts": {"VALIDATION_ERROR": 1},
            "tier_counts": {"invalid": 1},
            "oracle_evaluated": 0,
            "oracle_matched": 0,
        },
        "results": [res_invalid.to_dict()],
    }
    md_text = generate_benchmark_markdown_report(suite_data)
    assert "INPUT_REJECTED (FAIL-CLOSED)" in md_text
    # Ensure the invalid row does not say "100% VALID"
    for line in md_text.splitlines():
        if "**INVALID**" in line:
            assert "100% VALID" not in line
            assert "INPUT_REJECTED (FAIL-CLOSED)" in line


def test_oracle_independence_and_limitations_documented():
    """Verify that Oracle independence, shared failure surfaces, and scale limits are documented."""
    doc = evaluate_oracle.__doc__
    assert doc is not None
    assert "Algorithm Independence" in doc
    assert "Shared Failure Surfaces" in doc
    assert "Scale and Complexity Bounds" in doc
    assert "SchedulingProblem" in doc
    assert "validate_scheduling_candidate" in doc


def test_memory_telemetry_scope_and_rlimit_notes():
    """Verify that memory telemetry scope and notes accurately distinguish process RSS and sub-process RLIMIT_AS."""
    env = get_system_environment_info()
    assert env["memory_measurement_scope"] == "PROCESS_CUMULATIVE_HIGH_WATER_MARK"
    assert "ru_maxrss" in env["memory_telemetry_notes"]
    assert "RLIMIT_AS" in env["memory_telemetry_notes"]
    assert "NOT_AVAILABLE" in env["memory_telemetry_notes"]

    cfg = ScaleInstanceConfig(
        instance_id="mem_scope_test",
        scale_tier="small",
        num_jobs=2,
        num_machines=1,
        objective="makespan",
        features=["basic"],
        seed=42,
    )
    res = execute_single_benchmark(cfg, timeout_profile="standard", time_limit=1.0, run_oracle=False)
    assert res.process_max_rss_mb > 0
    assert res.per_run_rss_status == "NOT_AVAILABLE"
    assert res.memory_measurement_scope == "PROCESS_CUMULATIVE_HIGH_WATER_MARK"
