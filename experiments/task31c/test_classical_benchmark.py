"""Tests for Task 31C Classical Benchmark Results and Reproducibility.

Zero QAOA execution.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.task31c.classical_benchmark import (
    AUTHORIZED_FIXTURES,
    solve_cp_sat,
    solve_dfs,
    solve_greedy,
    verify_integrity,
)
from scripts.task28a_pilot_oracle import check_schedule

RESULTS_PATH = ROOT / "experiments/task31c/classical_results.json"
VALIDATION_PATH = ROOT / "experiments/task31c/validation_report.json"
FIXTURES_DIR = ROOT / "fixtures/task31b"


def test_task31a_and_31b_integrity():
    """Verify that protocol files and all 32 fixture hashes match canonical digests."""
    digests = verify_integrity()
    assert len(digests) == 5 + 32  # 5 protocol files + 32 fixtures


def test_results_file_integrity():
    """Verify that classical_results.json exists, is non-empty, and covers all 32 fixtures."""
    assert RESULTS_PATH.exists()
    assert VALIDATION_PATH.exists()

    results = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    assert len(results["fixtures"]) == 32

    validation = json.loads(VALIDATION_PATH.read_text(encoding="utf-8"))
    assert validation["all_valid"] is True
    assert len(validation["fixture_validations"]) == 32


def test_all_solutions_oracle_verified():
    """Verify that every solution found by CP-SAT, DFS, and Greedy passes check_schedule."""
    results = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))

    for fix_id, fentry in results["fixtures"].items():
        cpath = FIXTURES_DIR / fix_id / "canonical.json"
        problem = json.loads(cpath.read_text(encoding="utf-8"))["problem"]

        # CP-SAT solution check
        assert fentry["cp_sat"]["solved"] is True
        assert fentry["cp_sat"]["oracle_validated"] is True
        cp_errors = check_schedule(problem, fentry["cp_sat"]["solution"])
        assert cp_errors == [], f"CP-SAT oracle error in {fix_id}: {cp_errors}"

        # DFS solution check
        assert fentry["dfs"]["solved"] is True
        assert fentry["dfs"]["oracle_validated"] is True
        dfs_errors = check_schedule(problem, fentry["dfs"]["solution"])
        assert dfs_errors == [], f"DFS oracle error in {fix_id}: {dfs_errors}"

        # Greedy solution check
        if fentry["greedy"]["solved"]:
            assert fentry["greedy"]["oracle_validated"] is True
            greedy_errors = check_schedule(problem, fentry["greedy"]["solution"])
            assert greedy_errors == [], f"Greedy oracle error in {fix_id}: {greedy_errors}"
        else:
            assert fentry["greedy"]["status"] == "UNSOLVED"


def test_deterministic_solver_replay():
    """Rerun CP-SAT, DFS, and Greedy on sample fixtures to verify exact reproducibility."""
    sample_fixtures = ["fixture_01", "fixture_08", "fixture_17", "fixture_32"]

    for fix_id in sample_fixtures:
        cpath = FIXTURES_DIR / fix_id / "canonical.json"
        payload = json.loads(cpath.read_text(encoding="utf-8"))
        problem = payload["problem"]
        T = payload["threshold_T"]

        # Replay CP-SAT
        cp1 = solve_cp_sat(problem, T)
        cp2 = solve_cp_sat(problem, T)
        assert cp1["solved"] == cp2["solved"] == True
        assert cp1["makespan"] == cp2["makespan"]
        assert cp1["solution"] == cp2["solution"]

        # Replay DFS
        dfs1 = solve_dfs(problem, T)
        dfs2 = solve_dfs(problem, T)
        assert dfs1["solved"] == dfs2["solved"] == True
        assert dfs1["nodes_explored"] == dfs2["nodes_explored"]
        assert dfs1["solution"] == dfs2["solution"]

        # Replay Greedy
        gr1 = solve_greedy(problem, T)
        gr2 = solve_greedy(problem, T)
        assert gr1["solved"] == gr2["solved"]
        assert gr1["solution"] == gr2["solution"]


def test_randomized_search_accounting():
    """Verify total sampling draws, repeat accounting, and zero failed repeats."""
    results = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))

    total_draws = 0
    total_failed_repeats = 0

    for fix_id, fentry in results["fixtures"].items():
        rs = fentry["randomized_search"]
        assert rs["k_samples_per_repeat"] == 4096
        assert rs["r_repeats"] == 10
        assert rs["total_draws"] == 40960
        assert len(rs["repeats"]) == 10
        total_draws += rs["total_draws"]
        total_failed_repeats += rs["failed_repeats_count"]

    assert total_draws == 32 * 40960 == 1310720
    assert total_failed_repeats == 0
