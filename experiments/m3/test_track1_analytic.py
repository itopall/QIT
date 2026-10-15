"""Tests for Milestone M3 / Track 1: Analytic Finite-Shot Evaluation.

Validates input integrity, numerical accuracy, boundary handling, invariant properties,
and hypothesis classifications under Gate G-M3-1A.
"""

from decimal import Decimal
import json
import math
import tempfile
from pathlib import Path
import pytest

from experiments.m3.track1_analytic import (
    CANONICAL_TRANSFER_RESULTS_PATH,
    CANONICAL_FIXTURES_SHA256_PATH,
    CANONICAL_FIXTURES_DIR,
    EXPECTED_TRANSFER_RESULTS_SHA256,
    SHOT_BUDGETS,
    IntegrityError,
    compute_sha256,
    verify_inputs,
    compute_single_point_metrics,
    evaluate_fixture,
    evaluate_hypotheses,
    compute_cohort_summary,
    run_track1_analytic,
)


def test_input_integrity_canonical():
    """Verify that canonical inputs exist and match frozen SHA-256 digests."""
    assert CANONICAL_TRANSFER_RESULTS_PATH.exists()
    assert compute_sha256(CANONICAL_TRANSFER_RESULTS_PATH) == EXPECTED_TRANSFER_RESULTS_SHA256
    raw_data = verify_inputs()
    assert "fixtures" in raw_data
    assert len(raw_data["fixtures"]) == 32


def test_input_integrity_tampered_fails():
    """Verify that tampered dataset raises IntegrityError fail-closed."""
    with tempfile.NamedTemporaryFile("w", suffix=".json") as tmp:
        tmp.write('{"tampered": true}')
        tmp.flush()
        with pytest.raises(IntegrityError):
            verify_inputs(transfer_results_path=Path(tmp.name))


def test_single_point_metrics_boundary_zero():
    """Verify boundary conditions for p = 0."""
    m = compute_single_point_metrics(0.0, K=256)
    assert m["P_success"] == 0.0
    assert m["P_zero"] == 1.0
    assert m["log_P_zero"] == 0.0
    assert m["E_S_K"] == 0.0
    assert m["Var_S_K"] == 0.0
    assert m["E_T_first"] is None
    assert m["Median_T_first"] is None
    assert m["is_undefined_zero_feasibility"] is True


def test_single_point_metrics_boundary_one():
    """Verify boundary conditions for p = 1."""
    m = compute_single_point_metrics(1.0, K=256)
    assert m["P_success"] == 1.0
    assert m["P_zero"] == 0.0
    assert m["log_P_zero"] == float("-inf")
    assert m["E_S_K"] == 256.0
    assert m["Var_S_K"] == 0.0
    assert m["E_T_first"] == 1.0
    assert m["Median_T_first"] == 1
    assert m["is_undefined_zero_feasibility"] is False


def test_single_point_metrics_invalid_probability():
    """Verify that out-of-bounds probability raises ValueError."""
    with pytest.raises(ValueError):
        compute_single_point_metrics(-0.01, K=256)
    with pytest.raises(ValueError):
        compute_single_point_metrics(1.05, K=256)


def test_single_point_metrics_interior_and_stability():
    """Verify interior values and numerical stability for small and moderate p."""
    for p in [0.001, 0.01, 0.1, 0.5, 0.99]:
        for K in [1, 256, 1024, 4096]:
            m = compute_single_point_metrics(p, K)
            assert 0.0 <= m["P_success"] <= 1.0
            assert 0.0 <= m["P_zero"] <= 1.0
            assert math.isclose(m["P_success"] + m["P_zero"], 1.0, rel_tol=1e-12, abs_tol=1e-12)
            assert math.isclose(m["E_S_K"], K * p, rel_tol=1e-12)
            assert math.isclose(m["Var_S_K"], K * p * (1.0 - p), rel_tol=1e-12)
            assert math.isclose(m["E_T_first"], 1.0 / p, rel_tol=1e-12)

            # Check median formula: smallest integer k where 1 - (1-p)^k >= 0.5
            med = m["Median_T_first"]
            assert med >= 1
            prob_at_med = 1.0 - (1.0 - p) ** med
            assert prob_at_med >= 0.5 - 1e-14
            if med > 1:
                prob_prior = 1.0 - (1.0 - p) ** (med - 1)
                assert prob_prior < 0.5


def test_single_point_underflow_handling():
    """Verify underflow handling for large K and high probability."""
    # When log_p_zero < -745, p_zero underflows float64
    p = 0.5
    K = 4096
    # log1p(-0.5) = -0.693147, 4096 * -0.693147 = -2839.1
    m = compute_single_point_metrics(p, K)
    assert m["P_zero"] == 0.0
    assert m["P_success"] == 1.0
    assert m["log_P_zero"] < -745.0


def test_evaluate_fixture_structure():
    """Verify structure and content of a single fixture evaluation."""
    sample_raw = {
        "group": "A",
        "n_feas": 1,
        "p_uniform": 0.05,
        "p_feasible_qaoa": 0.12,
        "delta_p_f": 0.07,
        "enrichment_ratio": 2.4,
    }
    res = evaluate_fixture(slot=1, fixture_id="fixture_01", raw_fixture=sample_raw)
    assert res["slot"] == 1
    assert res["fixture_id"] == "fixture_01"
    assert res["group"] == "A"
    assert res["N_feas"] == 1
    assert "budgets" in res
    assert set(res["budgets"].keys()) == {"256", "1024", "4096"}
    for k_str, b_data in res["budgets"].items():
        assert math.isclose(b_data["sum_P_qaoa"], 1.0, rel_tol=1e-12, abs_tol=1e-12)
        assert math.isclose(b_data["sum_P_uniform"], 1.0, rel_tol=1e-12, abs_tol=1e-12)


def test_run_track1_analytic_full():
    """Run complete analytic evaluation and verify all outputs, schemas, and invariants."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_output = Path(tmpdir) / "test_analytic_results.json"
        report = run_track1_analytic(output_path=tmp_output)

        assert tmp_output.exists()
        assert report["meta"]["evidence_class"] == "IDEAL_STATEVECTOR_DERIVED_ANALYTIC"
        assert report["meta"]["total_fixtures"] == 32
        assert report["meta"]["total_evaluation_points"] == 96

        # Telemetry verification
        telem = report["meta"]["execution_telemetry"]
        assert telem["wall_time_sec"] < 30.0
        assert telem["peak_rss_mib"] < 512.0
        assert telem["qpu_calls"] == 0
        assert telem["aer_simulator_calls"] == 0
        assert telem["new_qaoa_evaluations"] == 0

        # Subgroup verification
        subs = report["subgroup_summary"]
        assert subs["Group_A"]["count"] == 16
        assert subs["Group_B"]["count"] == 16
        assert subs["Pooled"]["count"] == 32

        # Invariant checks across all 32 fixtures and 96 evaluation points
        fixtures = report["fixtures"]
        assert len(fixtures) == 32

        for fix in fixtures:
            assert fix["group"] in ("A", "B")
            assert fix["P_F_qaoa"] > 0.0
            assert fix["P_uniform"] > 0.0
            assert fix["E_T_first"] >= 1.0
            assert fix["Median_T_first"] >= 1

            for K in SHOT_BUDGETS:
                k_data = fix["budgets"][str(K)]
                assert 0.0 <= k_data["P_success_qaoa"] <= 1.0
                assert 0.0 <= k_data["P_zero_qaoa"] <= 1.0
                assert 0.0 <= k_data["P_success_uniform"] <= 1.0
                assert 0.0 <= k_data["P_zero_uniform"] <= 1.0
                assert math.isclose(
                    k_data["P_success_qaoa"] + k_data["P_zero_qaoa"],
                    1.0,
                    rel_tol=1e-12,
                    abs_tol=1e-12,
                )
                assert math.isclose(
                    k_data["P_success_uniform"] + k_data["P_zero_uniform"],
                    1.0,
                    rel_tol=1e-12,
                    abs_tol=1e-12,
                )
                assert k_data["E_S_K"] >= 0.0
                assert k_data["Var_S_K"] >= 0.0

        # Hypotheses checks
        hyps = report["hypotheses_evaluation"]

        # H1.1 checks
        h1_1 = hyps["H1_1"]
        assert h1_1["classification"] == "MATHEMATICAL_IDENTITY"
        assert h1_1["status"] == "SUPPORTED_ANALYTIC_IDENTITY"
        assert h1_1["positive_transfer_fixtures_count"] == 31
        assert h1_1["negative_transfer_fixtures_count"] == 1
        assert h1_1["negative_transfer_fixture_id"] == "fixture_12"
        assert h1_1["negative_transfer_uncensored"] is True
        assert h1_1["monotonicity_verified"] is True

        # H1.2 checks
        h1_2 = hyps["H1_2"]
        assert h1_2["classification"] == "EXPLORATORY_POST_HOC"
        assert h1_2["status"] == "NOT_SUPPORTED_EXPLORATORY"
        assert h1_2["decision_rule_met"] is False
        assert h1_2["group_a_risk_count"] == 2
        assert h1_2["group_a_total"] == 16
        assert math.isclose(h1_2["group_a_risk_fraction"], 0.125)
        assert set(h1_2["group_a_fixtures_exceeding_threshold"]) == {"fixture_10", "fixture_12"}

        # H1.3 checks
        h1_3 = hyps["H1_3"]
        assert h1_3["classification"] == "MATHEMATICAL_IDENTITY"
        assert h1_3["status"] == "SUPPORTED_ANALYTIC_IDENTITY"
        assert h1_3["exact_arithmetic_all_concave"] is True
        assert h1_3["fixtures_satisfying_concavity"] == "32/32"
