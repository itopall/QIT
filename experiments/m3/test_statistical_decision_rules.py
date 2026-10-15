"""Simulation-Free Unit Tests for M3 Track 1 Statistical Decision Rules and H1.2 Reconciliation.

CRITICAL PROTOCOL CONSTRAINTS:
- ZERO Aer quantum circuit simulations executed.
- ZERO statevectors allocated or evolved.
- ZERO real shots sampled.
- Fully offline, deterministic, and resource-bounded tests.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
TASK31D_RESULTS_PATH = ROOT / "experiments/task31d/transfer_results.json"


def compute_p_zero(p_f: float, K: int) -> float:
    """Compute P_zero(K) = (1 - P_F)^K stably in log-space."""
    if p_f <= 0.0:
        return 1.0
    if p_f >= 1.0:
        return 0.0
    return math.exp(K * math.log1p(-p_f))


def compute_exact_two_tailed_binomial_pvalue(successes: int, trials: int, p_null: float) -> float:
    """Compute two-tailed exact binomial p-value (Clopper-Pearson / probability-sum formulation)."""
    if trials <= 0:
        return 1.0
    if p_null <= 0.0:
        return 1.0 if successes == 0 else 0.0
    if p_null >= 1.0:
        return 1.0 if successes == trials else 0.0

    # Probability mass function for all k in [0, trials]
    def binom_pmf(k: int) -> float:
        # log PMF for numerical stability
        log_prob = (
            math.lgamma(trials + 1)
            - math.lgamma(k + 1)
            - math.lgamma(trials - k + 1)
            + k * math.log(p_null)
            + (trials - k) * math.log1p(-p_null)
        )
        return math.exp(log_prob)

    prob_observed = binom_pmf(successes)
    # Sum all outcomes with probability <= observed (with float tolerance)
    p_value = 0.0
    for k in range(trials + 1):
        pk = binom_pmf(k)
        if pk <= prob_observed * (1.0 + 1e-12):
            p_value += pk

    return min(1.0, max(0.0, p_value))


def compute_overdispersion(
    observed_proportions: list[float],
    trials_per_run: int,
    p_null: float,
) -> tuple[float, float, float]:
    """Compute empirical sample variance, theoretical binomial variance, and overdispersion ratio."""
    R = len(observed_proportions)
    if R < 2:
        raise ValueError("Overdispersion requires at least R=2 repeats")

    mean_p = sum(observed_proportions) / R
    sample_var = sum((p - mean_p) ** 2 for p in observed_proportions) / (R - 1)
    binom_var = (p_null * (1.0 - p_null)) / trials_per_run

    phi_hat = sample_var / binom_var if binom_var > 0 else 1.0
    return sample_var, binom_var, phi_hat


def apply_benjamini_hochberg(p_values: list[float], q: float = 0.05) -> list[bool]:
    """Apply Benjamini-Hochberg FDR control to a list of p-values."""
    m = len(p_values)
    if m == 0:
        return []

    # Sort p-values with original indices
    indexed_p = sorted(enumerate(p_values), key=lambda x: x[1])
    is_significant = [False] * m

    # Find the largest k such that P_(k) <= (k/m) * q
    max_k = -1
    for rank, (orig_idx, pval) in enumerate(indexed_p, start=1):
        threshold = (rank / m) * q
        if pval <= threshold:
            max_k = rank

    if max_k != -1:
        for rank in range(1, max_k + 1):
            orig_idx = indexed_p[rank - 1][0]
            is_significant[orig_idx] = True

    return is_significant


# --- Tests ---

def test_h1_2_canonical_reconciliation_group_a():
    """Verify Group A P_zero(256) directly from canonical Task 31D data.

    Specifically re-verifies fixture_04, fixture_10, and fixture_12.
    """
    assert TASK31D_RESULTS_PATH.exists(), f"Task 31D results missing: {TASK31D_RESULTS_PATH}"
    data = json.loads(TASK31D_RESULTS_PATH.read_text(encoding="utf-8"))
    fixtures = data["fixtures"]

    group_a_fixtures = {fid: fix for fid, fix in fixtures.items() if fix["slot"] <= 16}
    assert len(group_a_fixtures) == 16, "Group A must contain exactly 16 fixtures"

    exceeding_fixtures = []
    p_zero_map = {}

    for fid, fix in group_a_fixtures.items():
        pf = fix["p_feasible_qaoa"]
        p_zero_256 = compute_p_zero(pf, K=256)
        p_zero_map[fid] = (pf, p_zero_256)
        if p_zero_256 > 0.01:
            exceeding_fixtures.append(fid)

    # 1. Verify fixture_04 is FAR below 0.01
    pf_04, p_zero_04 = p_zero_map["fixture_04"]
    assert 0.048 < pf_04 < 0.050, f"fixture_04 P_F unexpected: {pf_04}"
    assert p_zero_04 < 1e-5, f"fixture_04 P_zero(256) must be << 0.01, got {p_zero_04}"
    assert abs(p_zero_04 - 2.4847e-6) < 1e-8

    # 2. Verify fixture_10 exceeds 0.01
    pf_10, p_zero_10 = p_zero_map["fixture_10"]
    assert 0.016 < pf_10 < 0.018, f"fixture_10 P_F unexpected: {pf_10}"
    assert p_zero_10 > 0.01, f"fixture_10 P_zero(256) must exceed 0.01, got {p_zero_10}"
    assert abs(p_zero_10 - 0.011757) < 1e-4

    # 3. Verify fixture_12 exceeds 0.01
    pf_12, p_zero_12 = p_zero_map["fixture_12"]
    assert 0.012 < pf_12 < 0.014, f"fixture_12 P_F unexpected: {pf_12}"
    assert p_zero_12 > 0.01, f"fixture_12 P_zero(256) must exceed 0.01, got {p_zero_12}"
    assert abs(p_zero_12 - 0.034723) < 1e-4

    # 4. Total count exceeding threshold
    assert set(exceeding_fixtures) == {"fixture_10", "fixture_12"}
    risk_fraction = len(exceeding_fixtures) / 16
    assert risk_fraction == 0.125  # 2/16 = 12.5%

    # 5. Decision rule: 12.5% < 25.0% threshold -> NOT_SUPPORTED_EXPLORATORY
    assert risk_fraction < 0.25, "H1.2 must evaluate to NOT_SUPPORTED_EXPLORATORY"


def test_exact_binomial_pvalue_concordance():
    """Verify exact two-tailed binomial p-value calculation on edge cases."""
    # Perfect match: observed = expected
    p_exact = compute_exact_two_tailed_binomial_pvalue(successes=50, trials=100, p_null=0.5)
    assert math.isclose(p_exact, 1.0, rel_tol=1e-9)

    # Mild variation: 52 out of 100 with p=0.5
    p_mild = compute_exact_two_tailed_binomial_pvalue(successes=52, trials=100, p_null=0.5)
    assert 0.6 < p_mild <= 1.0

    # Extreme variation: 80 out of 100 with p=0.5
    p_extreme = compute_exact_two_tailed_binomial_pvalue(successes=80, trials=100, p_null=0.5)
    assert p_extreme < 1e-7


def test_overdispersion_computation():
    """Verify overdispersion ratio diagnostic on synthetic repeat data."""
    # Case A: Near-theoretical variance (R=10 repeats around p=0.20, K=256)
    # Theoretical binom variance = 0.20 * 0.80 / 256 = 0.000625 (std = 0.025)
    p_null = 0.20
    K = 256
    synthetic_repeats_ideal = [0.19, 0.21, 0.20, 0.22, 0.18, 0.20, 0.23, 0.19, 0.21, 0.17]
    s_var, b_var, phi_hat = compute_overdispersion(synthetic_repeats_ideal, K, p_null)
    assert 0.5 < phi_hat < 1.5, f"Expected phi_hat near 1.0, got {phi_hat}"

    # Case B: Strongly overdispersed repeats (std much larger than theoretical)
    synthetic_repeats_overdispersed = [0.10, 0.30, 0.08, 0.32, 0.12, 0.28, 0.09, 0.31, 0.11, 0.29]
    _, _, phi_hat_over = compute_overdispersion(synthetic_repeats_overdispersed, K, p_null)
    assert phi_hat_over > 15.0, f"Expected large phi_hat for high variance, got {phi_hat_over}"


def test_multiple_comparison_fdr_and_bonferroni():
    """Verify Benjamini-Hochberg FDR control and Bonferroni threshold."""
    # 96 cells
    m = 96
    # 5 strong signals (p < 0.0001), 91 nulls (uniform p in 0.1 to 1.0)
    p_values = [1e-5, 2e-5, 3e-5, 4e-5, 5e-5] + [0.1 + 0.009 * i for i in range(91)]
    assert len(p_values) == m

    sig_bh = apply_benjamini_hochberg(p_values, q=0.05)
    assert sum(sig_bh) == 5
    assert all(sig_bh[:5])
    assert not any(sig_bh[5:])

    # Bonferroni check
    alpha_bonf = 0.05 / m
    assert abs(alpha_bonf - 0.000520833) < 1e-6
    sig_bonf = [p <= alpha_bonf for p in p_values]
    assert sum(sig_bonf) == 5


def test_chi_square_small_count_safeguard():
    """Verify that expected count < 5 triggers exact binomial fallback."""
    # For fixture_12: P_F = 0.013041. At K=256, expected count = 256 * 0.013041 = 3.338 < 5
    p_f_12 = 0.013040637947742918
    k_256 = 256
    expected_count = k_256 * p_f_12

    assert expected_count < 5.0
    # Rule check: chi-square is invalid when expected_count < 5
    is_chi_square_valid = min(expected_count, k_256 * (1.0 - p_f_12)) >= 5.0
    assert not is_chi_square_valid, "Chi-square must be flagged invalid for small expected count"

    # At K=1024: expected count = 1024 * 0.013041 = 13.35 >= 5
    k_1024 = 1024
    expected_count_1024 = k_1024 * p_f_12
    assert expected_count_1024 >= 5.0
    assert min(expected_count_1024, k_1024 * (1.0 - p_f_12)) >= 5.0
