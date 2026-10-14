"""Task 31D: Preregistered Statistical Analysis Engine.

Implements the exact confirmatory inference pipeline from Task 31A:
`experiments/task31a/statistical_analysis_plan.md`

1. Primary Confirmatory Test (T0):
   - Sample size N = 32.
   - Primary estimand: Success proportion theta = Pr(Delta_PF > 0).
   - Zero/neutral transfer (Delta_PF <= 0) is strictly non-positive (failure).
   - Exact one-sided binomial sign test under H0: theta <= 0.5 vs H1: theta > 0.5.
   - Preregistered critical rejection threshold: S >= 22 (exact p <= 0.02508 <= 0.05).

2. Multiplicity-Gated Secondary Hypotheses (Gate 2):
   - Gate 2 is unlocked ONLY if T0 rejects H0 (S >= 22). If S < 22, secondary hypotheses
     are strictly exploratory and cannot make confirmatory claims.
   - T1: One-sided Fisher's Exact test comparing non-positive rates: Group A vs Group B.
   - T2: One-sided Mann-Whitney U test comparing continuous enrichment ratio: Group B > Group A.
   - T3: One-sided Spearman rank correlation between feasibility density phi_F and Delta_PF.
   - Family-wide alpha = 0.05 controlled via step-down Holm-Bonferroni adjustment.

3. Missing Data Policy:
   - Zero tolerance for fabricated values or silent dropping of failed fixtures.
   - If N < 32, confirmatory status is revoked and reported as INCOMPLETE_CONFIRMATORY_DATA.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy import stats

TOTAL_PLANNED_FIXTURES = 32
PRIMARY_ALPHA = 0.05
PRIMARY_REJECTION_THRESHOLD_S = 22


def analyze_transfer_results(fixtures_results: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Execute the full frozen Task 31A statistical analysis protocol on completed fixture results."""
    completed_keys = sorted(fixtures_results.keys())
    n_completed = len(completed_keys)

    # 1. Missing Data Check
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
    # Success count: strictly positive Delta_PF (> 0). Zero or negative is non-positive.
    positive_mask = [dpf > 0 for dpf in delta_pf_list]
    s_stat = sum(positive_mask)

    binom_res = stats.binomtest(k=s_stat, n=TOTAL_PLANNED_FIXTURES, p=0.5, alternative="greater")
    p_value_t0 = float(binom_res.pvalue)

    t0_reject = (s_stat >= PRIMARY_REJECTION_THRESHOLD_S) and (p_value_t0 <= PRIMARY_ALPHA)
    t0_decision = "REJECT_H0" if t0_reject else "FAIL_TO_REJECT_H0"
    gate_2_unlocked = t0_reject

    primary_report = {
        "test_id": "T0",
        "test_name": "Exact one-sided binomial sign test",
        "null_hypothesis": "Pr(Delta_PF > 0) <= 0.5",
        "alternative_hypothesis": "Pr(Delta_PF > 0) > 0.5",
        "sample_size": TOTAL_PLANNED_FIXTURES,
        "successes_S": s_stat,
        "threshold_S": PRIMARY_REJECTION_THRESHOLD_S,
        "sample_positive_proportion": s_stat / TOTAL_PLANNED_FIXTURES,
        "median_delta_p_f": float(np.median(delta_pf_list)),
        "p_value": p_value_t0,
        "alpha": PRIMARY_ALPHA,
        "decision": t0_decision,
        "gate_2_unlocked": gate_2_unlocked,
    }

    # 3. Gate 2: Secondary Hypotheses (T1, T2, T3)
    # Group A: ultra-sparse (N_feas=1), Group B: moderate (6 <= N_feas <= 20)
    idx_a = [i for i, g in enumerate(group_list) if str(g).strip().upper() in ("A", "GROUP_A")]
    idx_b = [i for i, g in enumerate(group_list) if str(g).strip().upper() in ("B", "GROUP_B")]

    # T1: Fisher's exact test on non-positive transfer rate (pi_A > pi_B)
    # Non-positive means Delta_PF <= 0
    nonpos_a = sum(1 for i in idx_a if delta_pf_list[i] <= 0)
    pos_a = len(idx_a) - nonpos_a
    nonpos_b = sum(1 for i in idx_b if delta_pf_list[i] <= 0)
    pos_b = len(idx_b) - nonpos_b

    # Contingency table:
    #                 Non-positive (Delta<=0)    Positive (Delta>0)
    # Group A                nonpos_a                   pos_a
    # Group B                nonpos_b                   pos_b
    table_t1 = [[nonpos_a, pos_a], [nonpos_b, pos_b]]
    fisher_res = stats.fisher_exact(table_t1, alternative="greater")
    p_value_t1 = float(fisher_res.pvalue)
    odds_ratio_t1 = float(fisher_res.statistic)

    # T2: Mann-Whitney U test on enrichment ratio: Group B stochastically larger than Group A
    enrichment_a = [enrichment_list[i] for i in idx_a]
    enrichment_b = [enrichment_list[i] for i in idx_b]
    if len(enrichment_a) > 0 and len(enrichment_b) > 0:
        mwu_res = stats.mannwhitneyu(x=enrichment_b, y=enrichment_a, alternative="greater")
        p_value_t2 = float(mwu_res.pvalue)
        stat_t2 = float(mwu_res.statistic)
    else:
        p_value_t2 = 1.0
        stat_t2 = 0.0

    # T3: One-sided Spearman rank correlation between phi_F (p_uniform) and Delta_PF (rho > 0)
    spearman_res = stats.spearmanr(p_unif_list, delta_pf_list, alternative="greater")
    p_value_t3 = float(spearman_res.pvalue)
    rho_t3 = float(spearman_res.statistic)

    # Holm-Bonferroni step-down correction on (T1, T2, T3)
    raw_secondary = [
        {"id": "T1", "name": "Negative Transfer Group Comparison (Fisher Exact)", "raw_p": p_value_t1, "stat": odds_ratio_t1},
        {"id": "T2", "name": "Continuous Enrichment Difference (Mann-Whitney U)", "raw_p": p_value_t2, "stat": stat_t2},
        {"id": "T3", "name": "Feasibility Density Rank Correlation (Spearman rho)", "raw_p": p_value_t3, "stat": rho_t3},
    ]

    # Sort ascending by p-value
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
            current_rejection = False  # Step-down stops rejecting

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
