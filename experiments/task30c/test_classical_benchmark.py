"""Task 30C: Comprehensive Test Suite for Classical Benchmark.

Covers all 12 mandatory test domains required by Section 8:
1. Manifest/hash integrity
2. Oracle semantic equivalence
3. Half-open boundary semantics
4. Maintenance overlap detection
5. CP-SAT solution verification
6. DFS deterministic ordering
7. Greedy deterministic ordering
8. Randomized Search seed reproducibility
9. Exactly 4096 draws per repeat (409,600 total)
10. Exactly 10 repeats per fixture
11. Failure vs timeout distinction
12. Statistical calculation accuracy
"""

import json
import math
import random
from pathlib import Path
import pytest

from experiments.task29b.offline import candidates, overlap
from scripts.task28a_pilot_oracle import check_schedule
from experiments.task30c.classical_benchmark import (
    ROOT,
    EXPECTED_HASHES,
    AUTHORIZED_FIXTURES,
    verify_integrity,
    solve_cp_sat,
    solve_dfs,
    solve_greedy,
    solve_randomized_search,
    wilson_ci,
)

RESULTS_PATH = ROOT / "experiments/task30c/classical_results.json"
MANIFEST_30B_PATH = ROOT / "experiments/task30b/fixture_manifest.json"


@pytest.fixture(scope="module")
def results():
    assert RESULTS_PATH.exists(), f"Results file {RESULTS_PATH} does not exist"
    return json.loads(RESULTS_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def manifest():
    return json.loads(MANIFEST_30B_PATH.read_text(encoding="utf-8"))


def test_01_manifest_hash_integrity():
    """Verify hashes of protocol, shortfall addendum, randomized search addendum, and fixtures."""
    digests = verify_integrity()
    assert digests["protocol.md"] == EXPECTED_HASHES["protocol.md"]
    assert digests["shortfall_addendum_v1.md"] == EXPECTED_HASHES["shortfall_addendum_v1.md"]
    assert digests["randomized_search_addendum_v1.md"] == EXPECTED_HASHES["randomized_search_addendum_v1.md"]
    for fix_id in AUTHORIZED_FIXTURES:
        assert f"{fix_id}_canonical_sha256" in digests


def test_02_oracle_semantic_equivalence():
    """Test check_schedule with known valid and invalid schedules."""
    problem = json.loads((ROOT / "fixtures/task30b/fixture_01/canonical.json").read_text())
    valid_sol = [
        {"job_id": "J1", "machine_id": "M1", "start_time": 3, "completion_time": 6},
        {"job_id": "J2", "machine_id": "M2", "start_time": 0, "completion_time": 4},
        {"job_id": "J3", "machine_id": "M1", "start_time": 0, "completion_time": 3},
    ]
    errs = check_schedule(problem, valid_sol)
    assert errs == []

    # Invalid: missing job
    errs_missing = check_schedule(problem, valid_sol[:2])
    assert any("missing job" in e for e in errs_missing)

    # Invalid: wrong duration (J1 duration on M1 is 3)
    bad_dur = [dict(valid_sol[0], completion_time=5), valid_sol[1], valid_sol[2]]
    errs_dur = check_schedule(problem, bad_dur)
    assert any("wrong duration" in e for e in errs_dur)

    # Invalid: start before release (J1 release time is 1)
    bad_rel = [dict(valid_sol[0], start_time=0, completion_time=3), valid_sol[1], valid_sol[2]]
    errs_rel = check_schedule(problem, bad_rel)
    assert any("before release" in e for e in errs_rel)


def test_03_half_open_boundary():
    """Test half-open [start, end) interval semantics."""
    a = ("J1", "M1", 0, 3)
    b = ("J2", "M1", 3, 6)
    # Touching at boundary (3 == 3) does NOT overlap
    assert not overlap(a, b)
    assert not overlap(b, a)

    # Overlapping (2 < 3) DOES overlap
    c = ("J2", "M1", 2, 5)
    assert overlap(a, c)
    assert overlap(c, a)

    # Different machines do NOT overlap
    d = ("J2", "M2", 0, 3)
    assert not overlap(a, d)


def test_04_maintenance_overlap():
    """Test maintenance window overlap detection."""
    # fixture_01 M2 maintenance is [4, 5]
    problem = json.loads((ROOT / "fixtures/task30b/fixture_01/canonical.json").read_text())
    # J2 on M2 with [3, 7] spans over [4, 5]
    bad_maint = [
        {"job_id": "J1", "machine_id": "M1", "start_time": 3, "completion_time": 6},
        {"job_id": "J2", "machine_id": "M2", "start_time": 3, "completion_time": 7},
        {"job_id": "J3", "machine_id": "M1", "start_time": 0, "completion_time": 3},
    ]
    errs = check_schedule(problem, bad_maint)
    assert any("maintenance overlap" in e for e in errs)


def test_05_cpsat_solution_verification(results):
    """Verify all 10 CP-SAT solutions against independent oracle and makespan bound."""
    for fix_id, fix_res in results["fixtures"].items():
        cp_data = fix_res["algorithms"]["cp_sat"]
        assert cp_data["solved"] is True
        assert cp_data["solver_status"] == "OPTIMAL"
        assert cp_data["oracle_validated"] is True
        assert cp_data["oracle_errors"] == []
        t_bound = fix_res["metadata"]["threshold_t"]
        assert cp_data["makespan"] <= t_bound

        # Re-check with oracle directly
        problem = json.loads((ROOT / "fixtures/task30b" / fix_id / "canonical.json").read_text())
        errs = check_schedule(problem, cp_data["solution"])
        assert errs == []


def test_06_dfs_deterministic_ordering():
    """Verify DFS produces identical nodes and schedules across multiple runs."""
    problem = json.loads((ROOT / "fixtures/task30b/fixture_01/canonical.json").read_text())
    res1 = solve_dfs(problem, 6)
    res2 = solve_dfs(problem, 6)
    assert res1["solved"] is True
    assert res1["status"] == "FEASIBLE"
    assert res1["nodes_explored"] == res2["nodes_explored"]
    assert res1["solution"] == res2["solution"]
    assert res1["makespan"] == res2["makespan"]
    assert res1["oracle_validated"] is True


def test_07_greedy_deterministic_ordering(results):
    """Verify Greedy deterministic execution, preserving solved/unsolved fixtures."""
    problem_01 = json.loads((ROOT / "fixtures/task30b/fixture_01/canonical.json").read_text())
    g1 = solve_greedy(problem_01, 6)
    g2 = solve_greedy(problem_01, 6)
    assert g1["solved"] == g2["solved"]
    assert g1["status"] == g2["status"] == "UNSOLVED"

    # Check 5 solved and 5 unsolved pattern across the 10 fixtures
    expected_solved = {
        "fixture_01": False,
        "fixture_04": False,
        "fixture_05": False,
        "fixture_06": True,
        "fixture_07": True,
        "fixture_08": False,
        "fixture_09": True,
        "fixture_10": True,
        "fixture_11": False,
        "fixture_12": True,
    }
    for fix_id, exp in expected_solved.items():
        actual = results["fixtures"][fix_id]["algorithms"]["greedy"]["solved"]
        assert actual == exp, f"{fix_id} expected solved={exp}, got {actual}"
        if exp:
            assert results["fixtures"][fix_id]["algorithms"]["greedy"]["oracle_validated"] is True


def test_08_randomized_search_seed_reproducibility():
    """Verify that same seed produces identical draws and metrics."""
    problem = json.loads((ROOT / "fixtures/task30b/fixture_01/canonical.json").read_text())
    res1 = solve_randomized_search(problem, 6, slot=1, n_feas=1, n_onehot=112)
    res2 = solve_randomized_search(problem, 6, slot=1, n_feas=1, n_onehot=112)
    for r1, r2 in zip(res1["repeats"], res2["repeats"]):
        assert r1["seed"] == r2["seed"]
        assert r1["successes"] == r2["successes"]
        assert r1["first_success_index"] == r2["first_success_index"]
        assert r1["p_feas"] == r2["p_feas"]


def test_09_full_4096_draws_per_repeat(results):
    """Verify full 4096 draws per repeat and 409,600 draws overall."""
    total_draws = 0
    for fix_id, fix_res in results["fixtures"].items():
        rs_data = fix_res["algorithms"]["randomized_search"]
        assert rs_data["total_draws"] == 40960
        for rep in rs_data["repeats"]:
            assert rep["total_samples"] == 4096
            total_draws += rep["total_samples"]
    assert total_draws == 409600


def test_10_full_10_repeats_per_fixture(results):
    """Verify exactly 10 repeats (0..9) with correct seed formula for each fixture."""
    for fix_id, fix_res in results["fixtures"].items():
        slot = fix_res["metadata"]["slot"]
        rs_data = fix_res["algorithms"]["randomized_search"]
        assert len(rs_data["repeats"]) == 10
        for i, rep in enumerate(rs_data["repeats"]):
            assert rep["repeat"] == i
            expected_seed = 20261015 + 10000 * slot + i
            assert rep["seed"] == expected_seed


def test_11_failure_and_timeout_distinction():
    """Verify that unsolvable threshold produces INFEASIBLE/UNSOLVED without timeout."""
    problem = json.loads((ROOT / "fixtures/task30b/fixture_01/canonical.json").read_text())
    # Setting threshold T=1 (all jobs duration >= 2) makes problem impossible
    cand_t1 = candidates(problem, 1)
    assert len(cand_t1) == 0

    cp_res = solve_cp_sat(problem, 1)
    assert cp_res["solved"] is False
    assert cp_res["solver_status"] == "INFEASIBLE"

    dfs_res = solve_dfs(problem, 1)
    assert dfs_res["solved"] is False
    assert dfs_res["status"] == "INFEASIBLE"

    greedy_res = solve_greedy(problem, 1)
    assert greedy_res["solved"] is False
    assert greedy_res["status"] == "UNSOLVED"


def test_12_statistical_calculations_accuracy(results):
    """Verify Wilson intervals, Student's t interval, and sample statistics formulas."""
    for fix_id, fix_res in results["fixtures"].items():
        rs_data = fix_res["algorithms"]["randomized_search"]
        agg = rs_data["aggregate_statistics"]

        p_list = [r["p_feas"] for r in rs_data["repeats"]]
        expected_mean = sum(p_list) / 10.0
        expected_std = math.sqrt(sum((x - expected_mean) ** 2 for x in p_list) / 9.0)

        assert abs(agg["mean_p_feas"] - expected_mean) < 1e-9
        assert abs(agg["std_p_feas"] - expected_std) < 1e-9
        assert agg["min_p_feas"] == min(p_list)
        assert agg["max_p_feas"] == max(p_list)

        # Wilson intervals check for each repeat
        for rep in rs_data["repeats"]:
            w_lower, w_upper = rep["wilson_ci_95"]
            assert 0.0 <= w_lower <= rep["p_feas"] <= w_upper <= 1.0

        # Student's t interval check
        t_lower, t_upper = agg["t_ci_95"]
        assert t_lower <= agg["mean_p_feas"] <= t_upper

        # Exact P_uniform check
        expected_p_unif = fix_res["metadata"]["n_feas"] / fix_res["metadata"]["n_onehot"]
        assert abs(rs_data["exact_p_uniform"] - expected_p_unif) < 1e-9
