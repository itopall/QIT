"""Task 31D: Preregistered Statistical Analysis Engine.

Implements the exact confirmatory inference pipeline from Task 31A:
`experiments/task31a/statistical_analysis_plan.md`

1. Primary Confirmatory Test (T0):
   - Sample size N = 32.
   - Primary estimand: Success proportion theta = Pr(Delta_PF > 0).
   - Zero/neutral transfer (Delta_PF <= 0) is strictly non-positive (failure).
   - Exact one-sided binomial sign test under H0: theta <= 0.5 vs H1: theta > 0.5.
   - Preregistered critical rejection threshold: S >= 22 (exact p <= 0.02508 <= 0.05).
   - Wilson Score 95% CI for theta.
   - Hodges–Lehmann location shift estimate (pseudomedian) and 95% CI for Delta_PF.

2. Multiplicity-Gated Secondary Hypotheses (Gate 2):
   - Gate 2 is unlocked ONLY if T0 rejects H0 (S >= 22). If S < 22, secondary hypotheses
     are strictly exploratory and cannot make confirmatory claims.
   - T1: One-sided Fisher's Exact test comparing non-positive rates: Group A vs Group B.
     Effect size: Risk Difference (RD = pi_A - pi_B) with Newcombe–Wilson hybrid-score 95% CI.
   - T2: One-sided Mann-Whitney U test comparing continuous enrichment ratio: Group B > Group A.
     Effect size: Rank-biserial correlation (r_B = 1 - 2U / (n1*n2)) with 10,000 resample BCa bootstrap 95% CI.
   - T3: One-sided Spearman rank correlation between feasibility density phi_F and Delta_PF.
     Effect size: Spearman rho with Fisher z-transformation 95% CI and 10,000 resample BCa bootstrap 95% CI.
   - Family-wide alpha = 0.05 controlled via step-down Holm-Bonferroni adjustment.

3. Missing Data Policy:
   - Zero tolerance for fabricated values or silent dropping of failed fixtures.
   - If N < 32, confirmatory status is revoked and reported as INCOMPLETE_CONFIRMATORY_DATA.
"""

from __future__ import annotations

import math
import warnings
from typing import Any, Callable

import numpy as np
from scipy import stats

TOTAL_PLANNED_FIXTURES: int = 32
PRIMARY_ALPHA: float = 0.05
PRIMARY_REJECTION_THRESHOLD_S: int = 22
Z_95_TWO_SIDED: float = 1.959963984540054
DEFAULT_BOOTSTRAP_SEED: int = 20261015
DEFAULT_BOOTSTRAP_RESAMPLES: int = 10000


def compute_wilson_score_ci(
    successes: int,
    n: int,
    z: float = Z_95_TWO_SIDED,
) -> list[float]:
    """Calculate the two-sided Wilson score confidence interval for a single proportion.

    Formula:
        center = (p + z^2 / (2n)) / (1 + z^2 / n)
        margin = (z * sqrt(p*(1-p)/n + z^2 / (4n^2))) / (1 + z^2 / n)
    """
    if n <= 0:
        return [0.0, 0.0]
    p = successes / n
    denominator = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denominator
    margin = (z * math.sqrt((p * (1.0 - p)) / n + (z * z) / (4.0 * n * n))) / denominator
    return [max(0.0, center - margin), min(1.0, center + margin)]


def compute_hodges_lehmann(data: list[float] | np.ndarray) -> dict[str, Any]:
    """Calculate the one-sample Hodges–Lehmann location estimator (pseudomedian) and 95% CI.

    Walsh averages: W_ij = (x_i + x_j) / 2 for 1 <= i <= j <= N.
    For N = 32, there are M = 528 Walsh averages.
    Exact Wilcoxon critical rank for two-sided alpha=0.05 is k = 160:
        P(W < 160) = 0.024885 <= 0.025.
    Confidence bounds: (W_(k), W_(M - k + 1)) = (W_(160), W_(369)).
    """
    arr = np.asarray(data, dtype=float)
    n = len(arr)
    if n == 0:
        return {"pseudomedian": 0.0, "ci_95": [0.0, 0.0], "n_walsh": 0, "critical_rank_k": 0}

    walsh = [(arr[i] + arr[j]) / 2.0 for i in range(n) for j in range(i, n)]
    walsh_sorted = sorted(walsh)
    m = len(walsh_sorted)

    pseudomedian = float(np.median(walsh_sorted))

    if n == 32:
        k = 160
    else:
        # Exact Wilcoxon signed rank distribution via generating function for small/arbitrary n
        poly = [1.0]
        for i in range(1, n + 1):
            new_poly = [0.0] * (len(poly) + i)
            for j, c in enumerate(poly):
                new_poly[j] += c * 0.5
                new_poly[j + i] += c * 0.5
            poly = new_poly
        cum = 0.0
        k = 1
        for idx_k in range(len(poly)):
            cum += poly[idx_k]
            if cum > 0.025:
                k = idx_k
                break

    k = max(1, min(k, m // 2))
    ci_low = float(walsh_sorted[k - 1])
    ci_high = float(walsh_sorted[m - k])

    return {
        "pseudomedian": pseudomedian,
        "ci_95": [ci_low, ci_high],
        "n_walsh": m,
        "critical_rank_k": k,
        "method": "Exact Walsh averages Wilcoxon signed-rank order statistics",
    }


def compute_newcombe_wilson_ci(
    p_a: float,
    ci_a: list[float],
    p_b: float,
    ci_b: list[float],
) -> list[float]:
    """Calculate the Newcombe–Wilson hybrid-score 95% confidence interval for Risk Difference.

    Formula (Newcombe 1998, Method 10 without continuity correction):
        RD = p_A - p_B
        lower = RD - sqrt((p_A - l_A)^2 + (u_B - p_B)^2)
        upper = RD + sqrt((u_A - p_A)^2 + (p_B - l_B)^2)
    """
    diff = p_a - p_b
    l_a, u_a = ci_a
    l_b, u_b = ci_b

    low = diff - math.hypot(p_a - l_a, u_b - p_b)
    high = diff + math.hypot(u_a - p_a, p_b - l_b)
    return [max(-1.0, low), min(1.0, high)]


def compute_baptista_pike_or_ci(
    x: int,
    n1: int,
    y: int,
    n2: int,
    alpha: float = PRIMARY_ALPHA,
) -> dict[str, Any]:
    """Calculate Baptista-Pike exact conditional confidence interval for odds ratio in a 2x2 table.

    Reference: Baptista, J., & Pike, M. C. (1977). Algorithm AS 115: Exact Two-Sided Confidence
    Limits for the Odds Ratio in a 2x2 Table. Applied Statistics, 26(2), 214-220.

    2x2 Table Layout:
        Group A: x non-positive, n1 - x positive (total n1)
        Group B: y non-positive, n2 - y positive (total n2)

    Conditional on marginal total m1 = x + y, X follows Fisher's non-central hypergeometric
    distribution with odds ratio parameter omega.
    Lower limit omega_L solves: P(X >= x | omega_L) = alpha / 2.
    Upper limit omega_U solves: P(X <= x | omega_U) = alpha / 2.
    """
    import scipy.optimize
    import scipy.special

    m1 = x + y
    k_min = max(0, m1 - n2)
    k_max = min(n1, m1)

    # Point estimate
    if (n1 - x) * y == 0:
        if x * (n2 - y) == 0:
            point_or = 1.0 if (x == 0 and y == 0) else float("nan")
        else:
            point_or = float("inf")
    else:
        point_or = float((x * (n2 - y)) / (y * (n1 - x)))

    if k_min == k_max:
        return {
            "odds_ratio": point_or,
            "ci_95": [0.0, float("inf")],
            "status": "DEGENERATE_TABLE",
            "method": "Baptista-Pike exact conditional confidence interval (AS 115)",
            "alpha": alpha,
        }

    ks = np.arange(k_min, k_max + 1)
    log_c = np.array([
        scipy.special.gammaln(n1 + 1) - scipy.special.gammaln(k + 1) - scipy.special.gammaln(n1 - k + 1) +
        scipy.special.gammaln(n2 + 1) - scipy.special.gammaln(m1 - k + 1) - scipy.special.gammaln(n2 - (m1 - k) + 1)
        for k in ks
    ])

    def tail_prob(log_omega: float, k_start: int, k_end: int) -> float:
        log_terms = log_c + ks * log_omega
        max_log = np.max(log_terms)
        terms = np.exp(log_terms - max_log)
        total = np.sum(terms)
        mask = (ks >= k_start) & (ks <= k_end)
        tail = np.sum(terms[mask])
        return float(tail / total)

    target = alpha / 2.0

    # Lower limit
    if x == k_min:
        ci_low = 0.0
    else:
        f_low = lambda log_w: tail_prob(log_w, x, k_max) - target
        try:
            res_low = scipy.optimize.brentq(f_low, -35.0, 35.0)
            ci_low = float(math.exp(res_low))
        except ValueError:
            ci_low = 0.0

    # Upper limit
    if x == k_max:
        ci_high = float("inf")
    else:
        f_high = lambda log_w: tail_prob(log_w, k_min, x) - target
        try:
            res_high = scipy.optimize.brentq(f_high, -35.0, 35.0)
            ci_high = float(math.exp(res_high))
        except ValueError:
            ci_high = float("inf")

    return {
        "odds_ratio": point_or,
        "ci_95": [ci_low, ci_high],
        "status": "VALID_BAPTISTA_PIKE",
        "method": "Baptista-Pike exact conditional confidence interval (AS 115)",
        "alpha": alpha,
    }



def compute_fisher_z_ci(
    rho: float,
    n: int,
    z_crit: float = Z_95_TWO_SIDED,
) -> list[float]:
    """Calculate the two-sided 95% confidence interval for Spearman's rho using Fisher's z-transformation.

    Formula:
        z = atanh(rho)
        SE = 1 / sqrt(n - 3)
        [tanh(z - z_crit * SE), tanh(z + z_crit * SE)]
    """
    if abs(rho) >= 1.0:
        return [float(rho), float(rho)]
    if n <= 3:
        return [-1.0, 1.0]

    z = math.atanh(rho)
    se = 1.0 / math.sqrt(n - 3)
    z_low = z - z_crit * se
    z_high = z + z_crit * se
    return [max(-1.0, math.tanh(z_low)), min(1.0, math.tanh(z_high))]


def compute_bca_bootstrap_rank_biserial(
    b_group: list[float] | np.ndarray,
    a_group: list[float] | np.ndarray,
    n_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    seed: int = DEFAULT_BOOTSTRAP_SEED,
    alpha: float = PRIMARY_ALPHA,
) -> dict[str, Any]:
    """Calculate 10,000 resample BCa bootstrap 95% CI for the two-sample rank-biserial correlation r_B.

    r_B = 1 - 2U / (n1 * n2) where U is Mann-Whitney U for B > A.
    Stratified resampling with replacement over Group B and Group A independently.
    """
    b = np.asarray(b_group, dtype=float)
    a = np.asarray(a_group, dtype=float)
    n2 = len(b)
    n1 = len(a)

    if n1 == 0 or n2 == 0:
        return {
            "status": "DEGENERATE_BOOTSTRAP",
            "ci_95": [None, None],
            "point_estimate": 0.0,
            "reason": "Empty group array",
        }

    # Point estimate
    diff_orig = b[:, None] - a[None, :]
    u_orig = np.sum(diff_orig > 0) + 0.5 * np.sum(diff_orig == 0)
    theta_hat = float(2.0 * u_orig / (n1 * n2) - 1.0)

    # Check for degenerate constant data
    if np.all(b == b[0]) and np.all(a == a[0]):
        return {
            "status": "DEGENERATE_BOOTSTRAP",
            "ci_95": [None, None],
            "point_estimate": theta_hat,
            "reason": "Degenerate zero-variance data across both groups",
            "n_resamples": n_resamples,
            "seed": seed,
            "seed_specification": "DEFAULT_CONFIGURABLE_SAP_UNSPECIFIED",
        }

    rng = np.random.default_rng(seed)

    # Generate bootstrap replicates in chunks to prevent memory bloat
    boot_stats = np.empty(n_resamples, dtype=float)
    chunk_size = 1000

    for start in range(0, n_resamples, chunk_size):
        end = min(n_resamples, start + chunk_size)
        cur_chunk = end - start
        idx_b = rng.choice(n2, size=(cur_chunk, n2), replace=True)
        idx_a = rng.choice(n1, size=(cur_chunk, n1), replace=True)

        b_samp = b[idx_b]  # shape (cur_chunk, n2)
        a_samp = a[idx_a]  # shape (cur_chunk, n1)

        diff = b_samp[:, :, None] - a_samp[:, None, :]  # shape (cur_chunk, n2, n1)
        u_vals = np.sum(diff > 0, axis=(1, 2)) + 0.5 * np.sum(diff == 0, axis=(1, 2))
        boot_stats[start:end] = 2.0 * u_vals / (n1 * n2) - 1.0

    # Degenerate bootstrap check
    if np.all(boot_stats == boot_stats[0]) or np.isnan(boot_stats).any():
        return {
            "status": "DEGENERATE_BOOTSTRAP",
            "ci_95": [None, None],
            "point_estimate": theta_hat,
            "reason": "Degenerate zero variance across bootstrap replicates",
            "n_resamples": n_resamples,
            "seed": seed,
            "seed_specification": "DEFAULT_CONFIGURABLE_SAP_UNSPECIFIED",
        }

    # 1. Bias correction z0
    prop_less = np.mean(boot_stats < theta_hat)
    if prop_less <= 0.0:
        prop_less = 1.0 / (2.0 * n_resamples)
    elif prop_less >= 1.0:
        prop_less = 1.0 - 1.0 / (2.0 * n_resamples)
    z0 = float(stats.norm.ppf(prop_less))

    # 2. Jackknife acceleration a
    # Jackknife across combined observations (stratified leave-one-out)
    jack_stats = []
    # Leave-one-out in B
    for i in range(n2):
        b_sub = np.delete(b, i)
        d = b_sub[:, None] - a[None, :]
        u = np.sum(d > 0) + 0.5 * np.sum(d == 0)
        jack_stats.append(2.0 * u / (len(b_sub) * n1) - 1.0)
    # Leave-one-out in A
    for j in range(n1):
        a_sub = np.delete(a, j)
        d = b[:, None] - a_sub[None, :]
        u = np.sum(d > 0) + 0.5 * np.sum(d == 0)
        jack_stats.append(2.0 * u / (n2 * len(a_sub)) - 1.0)

    jack_arr = np.array(jack_stats, dtype=float)
    jack_mean = np.mean(jack_arr)
    diff_jack = jack_mean - jack_arr
    num = np.sum(diff_jack ** 3)
    denom = 6.0 * (np.sum(diff_jack ** 2) ** 1.5)
    if denom == 0 or np.isnan(denom):
        a_accel = 0.0
    else:
        a_accel = float(num / denom)

    # 3. Adjusted percentiles
    z_alpha1 = stats.norm.ppf(alpha / 2.0)
    z_alpha2 = stats.norm.ppf(1.0 - alpha / 2.0)

    denom1 = 1.0 - a_accel * (z0 + z_alpha1)
    denom2 = 1.0 - a_accel * (z0 + z_alpha2)
    if denom1 == 0 or denom2 == 0:
        return {
            "status": "DEGENERATE_BOOTSTRAP",
            "ci_95": [None, None],
            "point_estimate": theta_hat,
            "reason": "Singularity in BCa acceleration denominator",
            "n_resamples": n_resamples,
            "seed": seed,
            "seed_specification": "DEFAULT_CONFIGURABLE_SAP_UNSPECIFIED",
        }

    pct1 = stats.norm.cdf(z0 + (z0 + z_alpha1) / denom1) * 100.0
    pct2 = stats.norm.cdf(z0 + (z0 + z_alpha2) / denom2) * 100.0

    pct1 = max(0.0, min(100.0, pct1))
    pct2 = max(0.0, min(100.0, pct2))

    ci_low = float(np.percentile(boot_stats, pct1))
    ci_high = float(np.percentile(boot_stats, pct2))

    return {
        "status": "VALID_BCA",
        "ci_95": [ci_low, ci_high],
        "point_estimate": theta_hat,
        "n_resamples": n_resamples,
        "seed": seed,
        "seed_specification": "DEFAULT_CONFIGURABLE_SAP_UNSPECIFIED",
        "z0_bias": z0,
        "acceleration": a_accel,
    }


def compute_bca_bootstrap_spearman(
    x_data: list[float] | np.ndarray,
    y_data: list[float] | np.ndarray,
    n_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    seed: int = DEFAULT_BOOTSTRAP_SEED,
    alpha: float = PRIMARY_ALPHA,
) -> dict[str, Any]:
    """Calculate 10,000 resample BCa bootstrap 95% CI for paired Spearman rank correlation rho_s.

    Paired resampling with replacement over (x_i, y_i) pairs.
    """
    x = np.asarray(x_data, dtype=float)
    y = np.asarray(y_data, dtype=float)
    n = len(x)

    if n < 3:
        return {
            "status": "DEGENERATE_BOOTSTRAP",
            "ci_95": [None, None],
            "point_estimate": 0.0,
            "reason": "Insufficient pairs for Spearman correlation",
        }

    if np.all(x == x[0]) or np.all(y == y[0]):
        return {
            "status": "DEGENERATE_BOOTSTRAP",
            "ci_95": [None, None],
            "point_estimate": 0.0,
            "reason": "Constant array with zero variance",
            "n_resamples": n_resamples,
            "seed": seed,
            "seed_specification": "DEFAULT_CONFIGURABLE_SAP_UNSPECIFIED",
        }

    # Point estimate
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        orig_res = stats.spearmanr(x, y)
    theta_hat = float(orig_res.statistic)

    rng = np.random.default_rng(seed)

    boot_stats = np.empty(n_resamples, dtype=float)
    chunk_size = 1000

    for start in range(0, n_resamples, chunk_size):
        end = min(n_resamples, start + chunk_size)
        cur_chunk = end - start
        idx = rng.choice(n, size=(cur_chunk, n), replace=True)
        x_samp = x[idx]
        y_samp = y[idx]

        rx = stats.rankdata(x_samp, axis=1)
        ry = stats.rankdata(y_samp, axis=1)
        rx_c = rx - np.mean(rx, axis=1, keepdims=True)
        ry_c = ry - np.mean(ry, axis=1, keepdims=True)
        num = np.sum(rx_c * ry_c, axis=1)
        denom = np.sqrt(np.sum(rx_c ** 2, axis=1) * np.sum(ry_c ** 2, axis=1))
        with np.errstate(divide="ignore", invalid="ignore"):
            corr = np.where(denom == 0, np.nan, num / denom)
        boot_stats[start:end] = corr

    # Remove any NaN replicates if ties caused zero denominator
    valid_mask = ~np.isnan(boot_stats)
    valid_replicates = boot_stats[valid_mask]

    if len(valid_replicates) < n_resamples * 0.5 or np.all(valid_replicates == valid_replicates[0]):
        return {
            "status": "DEGENERATE_BOOTSTRAP",
            "ci_95": [None, None],
            "point_estimate": theta_hat,
            "reason": "Excessive degeneracy or zero variance across bootstrap resamples",
            "n_resamples": n_resamples,
            "seed": seed,
            "seed_specification": "DEFAULT_CONFIGURABLE_SAP_UNSPECIFIED",
        }

    # 1. Bias correction z0
    prop_less = np.mean(valid_replicates < theta_hat)
    if prop_less <= 0.0:
        prop_less = 1.0 / (2.0 * len(valid_replicates))
    elif prop_less >= 1.0:
        prop_less = 1.0 - 1.0 / (2.0 * len(valid_replicates))
    z0 = float(stats.norm.ppf(prop_less))

    # 2. Jackknife acceleration a
    jack_stats = np.empty(n, dtype=float)
    for i in range(n):
        idx_jack = [j for j in range(n) if j != i]
        jack_stats[i] = stats.spearmanr(x[idx_jack], y[idx_jack]).statistic

    jack_mean = np.mean(jack_stats)
    diff_jack = jack_mean - jack_stats
    num = np.sum(diff_jack ** 3)
    denom = 6.0 * (np.sum(diff_jack ** 2) ** 1.5)
    if denom == 0 or np.isnan(denom):
        a_accel = 0.0
    else:
        a_accel = float(num / denom)

    # 3. Adjusted percentiles
    z_alpha1 = stats.norm.ppf(alpha / 2.0)
    z_alpha2 = stats.norm.ppf(1.0 - alpha / 2.0)

    denom1 = 1.0 - a_accel * (z0 + z_alpha1)
    denom2 = 1.0 - a_accel * (z0 + z_alpha2)
    if denom1 == 0 or denom2 == 0:
        return {
            "status": "DEGENERATE_BOOTSTRAP",
            "ci_95": [None, None],
            "point_estimate": theta_hat,
            "reason": "Singularity in BCa acceleration denominator",
            "n_resamples": n_resamples,
            "seed": seed,
            "seed_specification": "DEFAULT_CONFIGURABLE_SAP_UNSPECIFIED",
        }

    pct1 = stats.norm.cdf(z0 + (z0 + z_alpha1) / denom1) * 100.0
    pct2 = stats.norm.cdf(z0 + (z0 + z_alpha2) / denom2) * 100.0

    pct1 = max(0.0, min(100.0, pct1))
    pct2 = max(0.0, min(100.0, pct2))

    ci_low = float(np.percentile(valid_replicates, pct1))
    ci_high = float(np.percentile(valid_replicates, pct2))

    return {
        "status": "VALID_BCA",
        "ci_95": [ci_low, ci_high],
        "point_estimate": theta_hat,
        "n_resamples": n_resamples,
        "seed": seed,
        "seed_specification": "DEFAULT_CONFIGURABLE_SAP_UNSPECIFIED",
        "z0_bias": z0,
        "acceleration": a_accel,
    }


def analyze_transfer_results(
    fixtures_results: dict[str, dict[str, Any]],
    bootstrap_seed: int = DEFAULT_BOOTSTRAP_SEED,
    bootstrap_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
) -> dict[str, Any]:
    """Execute the full frozen Task 31A statistical analysis protocol on completed fixture results."""
    completed_keys = sorted(fixtures_results.keys())
    n_completed = len(completed_keys)

    # 1. Missing Data Check (Shortfall protocol)
    if n_completed < TOTAL_PLANNED_FIXTURES:
        return {
            "status": "INCOMPLETE_CONFIRMATORY_DATA",
            "message": f"Shortfall detected: {n_completed}/{TOTAL_PLANNED_FIXTURES} fixtures completed. "
                       "Confirmatory inferential status revoked per Task 31A protocol Section 5.",
            "n_completed": n_completed,
            "n_planned": TOTAL_PLANNED_FIXTURES,
            "primary_test": {
                "test_id": "T0",
                "test_name": "Exact one-sided binomial sign test",
                "decision": "INCONCLUSIVE_INCOMPLETE_DATA",
            },
            "secondary_tests": {
                "gate_status": "LOCKED",
                "reason": "Incomplete confirmatory sample",
            },
        }

    # Extract vectors
    delta_pf_list = []
    p_unif_list = []
    enrichment_list = []
    group_list = []

    for fix_id in completed_keys:
        res = fixtures_results[fix_id]
        dpf = float(res["delta_p_f"])
        punif = float(res["p_uniform"])
        pf = float(res["p_feasible_qaoa"])
        grp = str(res.get("group", ""))

        delta_pf_list.append(dpf)
        p_unif_list.append(punif)
        enrichment = (pf / punif) if punif > 0 else 0.0
        enrichment_list.append(enrichment)
        group_list.append(grp)

    # 2. Gate 1: Primary Confirmatory Sign Test (T0)
    positive_mask = [dpf > 0 for dpf in delta_pf_list]
    s_stat = sum(positive_mask)

    binom_res = stats.binomtest(k=s_stat, n=TOTAL_PLANNED_FIXTURES, p=0.5, alternative="greater")
    p_value_t0 = float(binom_res.pvalue)

    t0_reject = (s_stat >= PRIMARY_REJECTION_THRESHOLD_S) and (p_value_t0 <= PRIMARY_ALPHA)
    t0_decision = "REJECT_H0" if t0_reject else "FAIL_TO_REJECT_H0"
    gate_2_unlocked = t0_reject

    wilson_ci = compute_wilson_score_ci(s_stat, TOTAL_PLANNED_FIXTURES)
    hl_res = compute_hodges_lehmann(delta_pf_list)

    primary_report = {
        "test_id": "T0",
        "test_name": "Exact one-sided binomial sign test",
        "null_hypothesis": "Pr(Delta_PF > 0) <= 0.5",
        "alternative_hypothesis": "Pr(Delta_PF > 0) > 0.5",
        "sample_size": TOTAL_PLANNED_FIXTURES,
        "successes_S": s_stat,
        "threshold_S": PRIMARY_REJECTION_THRESHOLD_S,
        "sample_positive_proportion": s_stat / TOTAL_PLANNED_FIXTURES,
        "wilson_ci_95": wilson_ci,
        "median_delta_p_f": float(np.median(delta_pf_list)),
        "hodges_lehmann_pseudomedian": hl_res["pseudomedian"],
        "hodges_lehmann_ci_95": hl_res["ci_95"],
        "hodges_lehmann_details": hl_res,
        "p_value": p_value_t0,
        "alpha": PRIMARY_ALPHA,
        "decision": t0_decision,
        "gate_2_unlocked": gate_2_unlocked,
    }

    # 3. Gate 2: Secondary Hypotheses (T1, T2, T3)
    idx_a = [i for i, g in enumerate(group_list) if str(g).strip().upper() in ("A", "GROUP_A")]
    idx_b = [i for i, g in enumerate(group_list) if str(g).strip().upper() in ("B", "GROUP_B")]

    # --- T1: Negative Transfer Group Comparison (Fisher Exact) ---
    nonpos_a = sum(1 for i in idx_a if delta_pf_list[i] <= 0)
    pos_a = len(idx_a) - nonpos_a
    nonpos_b = sum(1 for i in idx_b if delta_pf_list[i] <= 0)
    pos_b = len(idx_b) - nonpos_b

    table_t1 = [[nonpos_a, pos_a], [nonpos_b, pos_b]]
    fisher_res = stats.fisher_exact(table_t1, alternative="greater")
    p_value_t1 = float(fisher_res.pvalue)
    odds_ratio_t1 = float(fisher_res.statistic)

    pi_a = nonpos_a / len(idx_a) if len(idx_a) > 0 else 0.0
    pi_b = nonpos_b / len(idx_b) if len(idx_b) > 0 else 0.0
    risk_diff = pi_a - pi_b
    wilson_a = compute_wilson_score_ci(nonpos_a, len(idx_a))
    wilson_b = compute_wilson_score_ci(nonpos_b, len(idx_b))
    newcombe_ci = compute_newcombe_wilson_ci(pi_a, wilson_a, pi_b, wilson_b)
    bp_res = compute_baptista_pike_or_ci(nonpos_a, len(idx_a), nonpos_b, len(idx_b), alpha=PRIMARY_ALPHA)

    # --- T2: Continuous Enrichment Difference (Mann-Whitney U) ---
    enrichment_a = [enrichment_list[i] for i in idx_a]
    enrichment_b = [enrichment_list[i] for i in idx_b]
    if len(enrichment_a) > 0 and len(enrichment_b) > 0:
        mwu_res = stats.mannwhitneyu(x=enrichment_b, y=enrichment_a, alternative="greater")
        p_value_t2 = float(mwu_res.pvalue)
        stat_t2 = float(mwu_res.statistic)
        # Rank-biserial correlation r_B = 2U / (n1 * n2) - 1
        r_b = float(2.0 * stat_t2 / (len(enrichment_a) * len(enrichment_b)) - 1.0)
    else:
        p_value_t2 = 1.0
        stat_t2 = 0.0
        r_b = 0.0

    bca_t2 = compute_bca_bootstrap_rank_biserial(
        b_group=enrichment_b,
        a_group=enrichment_a,
        n_resamples=bootstrap_resamples,
        seed=bootstrap_seed,
    )

    # --- T3: Feasibility Density Rank Correlation (Spearman rho) ---
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        spearman_res = stats.spearmanr(p_unif_list, delta_pf_list, alternative="greater")
    p_value_t3 = float(spearman_res.pvalue) if not np.isnan(spearman_res.pvalue) else 1.0
    rho_t3 = float(spearman_res.statistic) if not np.isnan(spearman_res.statistic) else 0.0

    fisher_z_ci = compute_fisher_z_ci(rho_t3, len(delta_pf_list))
    bca_t3 = compute_bca_bootstrap_spearman(
        x_data=p_unif_list,
        y_data=delta_pf_list,
        n_resamples=bootstrap_resamples,
        seed=bootstrap_seed,
    )

    # Holm-Bonferroni step-down correction on (T1, T2, T3)
    raw_secondary = [
        {
            "id": "T1",
            "name": "Negative Transfer Group Comparison (Fisher Exact)",
            "raw_p": p_value_t1,
            "stat": odds_ratio_t1,
            "odds_ratio": odds_ratio_t1,
            "baptista_pike_or_ci_95": bp_res["ci_95"],
            "baptista_pike_details": bp_res,
            "risk_difference": risk_diff,
            "pi_a_nonpos": pi_a,
            "pi_b_nonpos": pi_b,
            "wilson_ci_a": wilson_a,
            "wilson_ci_b": wilson_b,
            "newcombe_wilson_ci_95": newcombe_ci,
        },
        {
            "id": "T2",
            "name": "Continuous Enrichment Difference (Mann-Whitney U)",
            "raw_p": p_value_t2,
            "stat": stat_t2,
            "mann_whitney_u": stat_t2,
            "rank_biserial_r_b": r_b,
            "bca_ci_95": bca_t2["ci_95"],
            "bca_details": bca_t2,
        },
        {
            "id": "T3",
            "name": "Feasibility Density Rank Correlation (Spearman rho)",
            "raw_p": p_value_t3,
            "stat": rho_t3,
            "spearman_rho": rho_t3,
            "fisher_z_ci_95": fisher_z_ci,
            "bca_ci_95": bca_t3["ci_95"],
            "bca_details": bca_t3,
        },
    ]

    sorted_secondary = sorted(raw_secondary, key=lambda item: item["raw_p"])
    step_thresholds = [PRIMARY_ALPHA / 3.0, PRIMARY_ALPHA / 2.0, PRIMARY_ALPHA / 1.0]

    current_rejection = True
    for rank, (item, alpha_k) in enumerate(zip(sorted_secondary, step_thresholds)):
        item["rank"] = rank + 1
        item["holm_alpha_threshold"] = alpha_k
        if gate_2_unlocked and current_rejection and item["raw_p"] <= alpha_k:
            item["decision"] = "REJECT_H0"
        else:
            item["decision"] = "FAIL_TO_REJECT_H0"
            current_rejection = False

        if not gate_2_unlocked:
            item["status"] = "EXPLORATORY_ONLY_GATE1_LOCKED"
        else:
            item["status"] = "CONFIRMATORY_GATE2_EVALUATED"

    secondary_by_id = {item["id"]: item for item in sorted_secondary}

    return {
        "status": "VALID_CONFIRMATORY_ANALYSIS",
        "n_completed": n_completed,
        "n_planned": TOTAL_PLANNED_FIXTURES,
        "primary_test": primary_report,
        "secondary_tests": {
            "gate_2_unlocked": gate_2_unlocked,
            "family_alpha": PRIMARY_ALPHA,
            "correction_method": "Holm-Bonferroni step-down",
            "tests": secondary_by_id,
        },
    }
