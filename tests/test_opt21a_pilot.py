"""TASK_OPT_21A: Automated pilot regression and parity test suite."""

import json
import os
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RESULTS_PATH = os.path.join(ROOT, "reports/task_opt_21a/pilot_results.json")
MANIFEST_PATH = os.path.join(ROOT, "experiments/p1/task_opt_21a/instances/pilot_manifest.json")


@pytest.fixture(scope="module")
def pilot_data():
    assert os.path.exists(RESULTS_PATH), f"Results file missing: {RESULTS_PATH}"
    with open(RESULTS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def test_pilot_runs_count_and_completion(pilot_data):
    summary = pilot_data["summary"]
    assert summary["primary_runs_planned"] == 36
    assert summary["primary_runs_completed"] == 36
    assert summary["feasible_runs"] == 36
    assert summary["proven_optimal_count"] >= 32  # 35 achieved
    assert summary["unknown_or_timeout_count"] == 0


def test_pilot_correctness_gates(pilot_data):
    correctness = pilot_data["summary"]["correctness_audit"]
    assert correctness["skill_violations"] == 0
    assert correctness["capacity_violations"] == 0
    assert correctness["min_workload_violations"] == 0
    assert correctness["max_workload_violations"] == 0
    assert correctness["objective_mismatches"] == 0
    assert correctness["proof_violations"] == 0
    assert correctness["all_independent_validations_passed"] is True


def test_pilot_performance_targets(pilot_data):
    summary = pilot_data["summary"]
    # Feasible solution rate >= 95%
    assert summary["feasible_solution_rate_pct"] >= 95.0
    # Proven optimal rate >= 90%
    assert summary["proven_optimal_rate_pct"] >= 90.0
    # N=500 median <= 5000ms
    assert summary["n500_median_solver_ms"] <= 5000.0
    # N=500 p95 <= 15000ms
    assert summary["n500_p95_solver_ms"] <= 15000.0


def test_pilot_cross_surface_parity(pilot_data):
    parity = pilot_data["parity"]
    assert len(parity) == 4
    for p in parity:
        assert p["all_surfaces_valid"] is True
        assert p["all_objectives_match"] is True
        assert p["all_assignments_identical"] is True
        assert p["cli_exit_code"] == 0
        assert p["api_status_code"] == 200
        assert p["web_status_code"] == 200


def test_pilot_adversarial_cases(pilot_data):
    adversarial = pilot_data["adversarial"]
    assert len(adversarial) == 10
    for adv in adversarial:
        assert adv["passed"] is True, f"Adversarial case failed: {adv}"
