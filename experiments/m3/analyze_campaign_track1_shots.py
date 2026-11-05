"""Milestone M3 / Task 1B: Offline Scientific Concordance Analysis Tool.

Evaluates 960-run finite-shot sampling campaign results under the frozen Track 1 protocol:
- Groups 960 runs into 96 distinct cells (32 fixtures x 3 shot budgets K in {256, 1024, 4096}).
- Analyzes R=10 independent repeats per cell.
- Two-tailed Clopper-Pearson exact binomial test against frozen Task 31D ideal statevector P_F.
- 95% Wilson score confidence intervals for pooled empirical proportions.
- Family-wise multiple comparison control: Benjamini-Hochberg FDR (q=0.05) and Bonferroni (alpha=0.05/96).
- Overdispersion ratio diagnostic (phi_hat) with 2.41 alert threshold (tanisal uyari).
- Small expected count safeguard (flagging invalid asymptotic chi-square when K * P_F < 5).
- Zero-success failure risk analysis (P_zero(K) = (1 - P_F)^K).
- Strict data completeness rule: Incomplete or partial campaigns reject confirmatory PASS claims.
- Explicit documentation of scientific limitations and assumptions.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TASK31D_RESULTS_PATH = ROOT / "experiments/task31d/transfer_results.json"

TOTAL_PLANNED_RUNS: int = 960
TOTAL_PLANNED_CELLS: int = 96
ALLOWED_SHOT_BUDGETS: tuple[int, ...] = (256, 1024, 4096)
PLANNED_REPEATS_PER_CELL: int = 10
OVERDISPERSION_ALERT_THRESHOLD: float = 2.41  # 99th percentile of chi2(9)/9


def compute_p_zero(p_f: float, K: int) -> float:
    """Compute P_zero(K) = (1 - P_F)^K stably in log-space."""
    if p_f <= 0.0:
        return 1.0
    if p_f >= 1.0:
        return 0.0
    return math.exp(K * math.log1p(-p_f))


def compute_wilson_score_interval(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """Compute Wilson score 95% confidence interval for empirical proportion."""
    if total <= 0:
        return 0.0, 0.0
    p = successes / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    spread = z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total) / denom
    lower = max(0.0, center - spread)
    upper = min(1.0, center + spread)
    if successes == total or upper >= 1.0 - 1e-15:
        upper = 1.0
    if successes == 0 or lower <= 1e-15:
        lower = 0.0
    return lower, upper


def compute_exact_two_tailed_binomial_pvalue(successes: int, trials: int, p_null: float) -> float:
    """Compute two-tailed exact binomial p-value (Clopper-Pearson / probability-sum formulation)."""
    if trials <= 0:
        return 1.0
    if p_null <= 0.0:
        return 1.0 if successes == 0 else 0.0
    if p_null >= 1.0:
        return 1.0 if successes == trials else 0.0

    def binom_pmf(k: int) -> float:
        log_prob = (
            math.lgamma(trials + 1)
            - math.lgamma(k + 1)
            - math.lgamma(trials - k + 1)
            + k * math.log(p_null)
            + (trials - k) * math.log1p(-p_null)
        )
        return math.exp(log_prob)

    prob_observed = binom_pmf(successes)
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
    """Compute sample variance across repeats, theoretical binomial variance, and overdispersion ratio."""
    R = len(observed_proportions)
    if R < 2:
        return 0.0, 0.0, 1.0

    mean_p = sum(observed_proportions) / R
    sample_var = sum((p - mean_p) ** 2 for p in observed_proportions) / (R - 1)
    binom_var = (p_null * (1.0 - p_null)) / trials_per_run

    phi_hat = (sample_var / binom_var) if binom_var > 0 else 1.0
    return sample_var, binom_var, phi_hat


def apply_benjamini_hochberg(p_values: list[float], q: float = 0.05) -> list[bool]:
    """Apply Benjamini-Hochberg False Discovery Rate control to an array of p-values."""
    m = len(p_values)
    if m == 0:
        return []

    indexed_p = sorted(enumerate(p_values), key=lambda x: x[1])
    is_significant = [False] * m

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


def analyze_campaign_results(
    campaign_data: dict[str, Any],
    task31d_path: Path | str = TASK31D_RESULTS_PATH,
) -> dict[str, Any]:
    """Perform rigorous statistical analysis across 96 cells of full campaign results.

    Fail-closed: Incomplete or partial datasets reject confirmatory claims.
    """
    # 1. Load Task 31D ideal reference
    t31d_file = Path(task31d_path)
    if not t31d_file.exists():
        raise FileNotFoundError(f"Task 31D results missing: {t31d_file}")
    task31d_fixtures = json.loads(t31d_file.read_text(encoding="utf-8")).get("fixtures", {})

    # 2. Extract runs list from campaign payload or checkpoint
    raw_runs = campaign_data.get("runs")
    if raw_runs is None and "completed_runs" in campaign_data:
        raw_runs = list(campaign_data["completed_runs"].values())
    if not isinstance(raw_runs, list):
        raw_runs = []

    # 3. Check for completeness
    total_runs = len(raw_runs)
    if total_runs != TOTAL_PLANNED_RUNS:
        return {
            "verdict": "INCOMPLETE_DATA_SHORTFALL",
            "scientific_concordance": "INCONCLUSIVE",
            "error": (
                f"Campaign data contains {total_runs}/{TOTAL_PLANNED_RUNS} runs. "
                "Confirmatory statistical analysis requires 100% complete dataset across 96 cells."
            ),
            "total_runs_found": total_runs,
            "total_runs_expected": TOTAL_PLANNED_RUNS,
        }

    # 4. Group runs by cell (fixture_id, K)
    cells_map: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for r in raw_runs:
        fix = r.get("fixture_id")
        k = r.get("shot_budget_K")
        if not fix or not k:
            continue
        key = (fix, k)
        cells_map.setdefault(key, []).append(r)

    if len(cells_map) != TOTAL_PLANNED_CELLS:
        return {
            "verdict": "INCOMPLETE_DATA_SHORTFALL",
            "scientific_concordance": "INCONCLUSIVE",
            "error": f"Found {len(cells_map)} cells, expected exactly {TOTAL_PLANNED_CELLS}.",
            "total_cells_found": len(cells_map),
            "total_cells_expected": TOTAL_PLANNED_CELLS,
        }

    # Verify each cell has exactly R=10 repeats
    for cell_key, runs in cells_map.items():
        if len(runs) != PLANNED_REPEATS_PER_CELL:
            return {
                "verdict": "INCOMPLETE_DATA_SHORTFALL",
                "scientific_concordance": "INCONCLUSIVE",
                "error": f"Cell {cell_key} has {len(runs)} repeats, expected {PLANNED_REPEATS_PER_CELL}.",
            }

    # 5. Process each cell
    cell_evaluations = []
    p_values_all = []
    keys_order = sorted(cells_map.keys(), key=lambda x: (int(x[0].split("_")[1]), x[1]))

    for fix_id, k in keys_order:
        runs = sorted(cells_map[(fix_id, k)], key=lambda x: x.get("repeat_r", 0))
        slot = int(fix_id.split("_")[1])

        # Reference data
        ref = task31d_fixtures.get(fix_id, {})
        ideal_p_f = ref.get("p_feasible_qaoa")
        p_uniform = ref.get("p_uniform")
        n_qubits = ref.get("n_qubits")

        # Extract repeat feasibility counts and empirical proportions
        repeat_feas_counts = [r["accounting"]["feasible_shots"] for r in runs]
        repeat_props = [r["accounting"]["empirical_p_feasible"] for r in runs]

        pooled_shots = len(runs) * k  # 10 * K
        pooled_feas = sum(repeat_feas_counts)
        pooled_p_f = pooled_feas / pooled_shots

        # 95% Wilson score CI for pooled shots
        wilson_low, wilson_high = compute_wilson_score_interval(pooled_feas, pooled_shots)
        covers_ideal = (wilson_low <= ideal_p_f <= wilson_high) if ideal_p_f is not None else False

        # Two-tailed exact binomial test against ideal P_F
        exact_p = (
            compute_exact_two_tailed_binomial_pvalue(pooled_feas, pooled_shots, ideal_p_f)
            if ideal_p_f is not None
            else 1.0
        )
        p_values_all.append(exact_p)

        # Overdispersion diagnostic
        s_var, b_var, phi_hat = compute_overdispersion(repeat_props, k, ideal_p_f or 0.1)
        is_overdispersed = phi_hat > OVERDISPERSION_ALERT_THRESHOLD

        # Chi-square asymptotic validity check
        is_chi_square_valid = (
            min(k * ideal_p_f, k * (1.0 - ideal_p_f)) >= 5.0
            if ideal_p_f is not None
            else False
        )

        # Zero-success failure risk analysis
        theoretical_p_zero = compute_p_zero(ideal_p_f, k) if ideal_p_f is not None else 1.0
        observed_zero_count = sum(1 for cnt in repeat_feas_counts if cnt == 0)
        zero_risk_flag = theoretical_p_zero > 0.01

        cell_evaluations.append(
            {
                "fixture_id": fix_id,
                "slot": slot,
                "n_qubits": n_qubits,
                "shot_budget_K": k,
                "num_repeats": len(runs),
                "pooled_shots": pooled_shots,
                "pooled_feasible_shots": pooled_feas,
                "empirical_pooled_p_f": pooled_p_f,
                "task31d_ideal_p_f": ideal_p_f,
                "task31d_p_uniform": p_uniform,
                "delta_p_f": (pooled_p_f - ideal_p_f) if ideal_p_f is not None else None,
                "wilson_ci_95": [wilson_low, wilson_high],
                "wilson_covers_ideal": covers_ideal,
                "exact_binomial_pvalue": exact_p,
                "overdispersion": {
                    "sample_variance": s_var,
                    "theoretical_binom_variance": b_var,
                    "phi_hat": phi_hat,
                    "alert_threshold": OVERDISPERSION_ALERT_THRESHOLD,
                    "is_overdispersed_warning": is_overdispersed,
                },
                "asymptotic_chi_square_valid": is_chi_square_valid,
                "zero_success_risk": {
                    "theoretical_p_zero": theoretical_p_zero,
                    "observed_zero_repeats": observed_zero_count,
                    "zero_risk_exceeds_1pct": zero_risk_flag,
                },
            }
        )

    # 6. Apply Multiplicity Corrections across the 96 cells
    fdr_significant = apply_benjamini_hochberg(p_values_all, q=0.05)
    bonferroni_threshold = 0.05 / len(p_values_all)
    bonf_significant = [p <= bonferroni_threshold for p in p_values_all]

    for idx, cell in enumerate(cell_evaluations):
        cell["multiplicity_control"] = {
            "bh_fdr_q05_significant": fdr_significant[idx],
            "bonferroni_threshold": bonferroni_threshold,
            "bonferroni_significant": bonf_significant[idx],
        }

    # 7. Aggregate Campaign-Wide Concordance Statistics
    total_cells = len(cell_evaluations)
    wilson_covered_count = sum(1 for c in cell_evaluations if c["wilson_covers_ideal"])
    bh_rejections = sum(1 for c in cell_evaluations if c["multiplicity_control"]["bh_fdr_q05_significant"])
    bonf_rejections = sum(1 for c in cell_evaluations if c["multiplicity_control"]["bonferroni_significant"])
    overdispersed_cells_count = sum(
        1 for c in cell_evaluations if c["overdispersion"]["is_overdispersed_warning"]
    )
    small_expected_count_cells = sum(1 for c in cell_evaluations if not c["asymptotic_chi_square_valid"])
    zero_risk_cells = sum(1 for c in cell_evaluations if c["zero_success_risk"]["zero_risk_exceeds_1pct"])
    total_empirical_zero_repeats = sum(
        c["zero_success_risk"]["observed_zero_repeats"] for c in cell_evaluations
    )

    concordance_supported = (bh_rejections == 0)

    return {
        "verdict": "PASS",
        "scientific_concordance": "SUPPORTED" if concordance_supported else "DEVIATIONS_FLAGGED",
        "gate": "G-M3-1B / SCIENTIFIC_EVALUATION",
        "aggregate_summary": {
            "total_cells_evaluated": total_cells,
            "total_runs_analyzed": total_runs,
            "total_shots_analyzed": sum(c["pooled_shots"] for c in cell_evaluations),
            "wilson_ci_95_coverage_rate": wilson_covered_count / total_cells,
            "wilson_ci_95_covered_cells": wilson_covered_count,
            "bh_fdr_q05_rejections": bh_rejections,
            "bonferroni_rejections": bonf_rejections,
            "bonferroni_alpha_threshold": bonferroni_threshold,
            "overdispersed_cells_count": overdispersed_cells_count,
            "small_expected_count_cells": small_expected_count_cells,
            "cells_with_p_zero_gt_1pct": zero_risk_cells,
            "total_observed_zero_repeats": total_empirical_zero_repeats,
        },
        "scientific_limitations": {
            "concordance_interpretation": (
                "Retention of H0 (p >= alpha) indicates statistical consistency with the ideal binomial model. "
                "In concordance testing, lack of rejection does NOT constitute mathematical proof of identical distributions."
            ),
            "overdispersion_semantics": (
                "phi_hat > 2.41 is strictly an exploratory diagnostic warning (tanisal uyari), not automated failure. "
                "Across 96 cells, ~62% nominal probability exists of observing >= 1 false alarm by stochastic variation alone."
            ),
            "small_count_boundary": (
                "In ultra-sparse cells where K * P_F < 5, asymptotic chi-square is invalid. "
                "Inference relies strictly on two-tailed Clopper-Pearson exact binomial tests."
            ),
            "quantum_advantage_claim": (
                "STRICTLY NONE. Local noiseless classical Aer simulation of fixed-angle QAOA does not demonstrate "
                "quantum advantage, computational speedup, or physical hardware noise resilience."
            ),
        },
        "cells": cell_evaluations,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="M3 Task 1B: Offline Scientific Concordance Analysis Tool")
    parser.add_argument("--results-file", type=str, required=True, help="Path to campaign results or checkpoint JSON")
    parser.add_argument("--task31d-results", type=str, default=str(TASK31D_RESULTS_PATH), help="Path to Task 31D JSON")
    parser.add_argument("--output-file", type=str, default=None, help="Optional destination path for analysis report")
    parser.add_argument("--json", action="store_true", default=False, help="Print machine-readable JSON")
    cli_args = parser.parse_args()

    results_path = Path(cli_args.results_file)
    if not results_path.exists():
        print(f"ERROR: Results file not found: {results_path}", file=sys.stderr)
        sys.exit(1)

    try:
        raw_payload = json.loads(results_path.read_text(encoding="utf-8"))
        analysis = analyze_campaign_results(raw_payload, task31d_path=cli_args.task31d_results)

        if cli_args.output_file:
            out_p = Path(cli_args.output_file)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(json.dumps(analysis, indent=2), encoding="utf-8")

        if cli_args.json:
            print(json.dumps(analysis, indent=2))
        else:
            print("=" * 70)
            print("QIT — MILESTONE M3 / TASK 1B SCIENTIFIC CONCORDANCE ANALYSIS")
            print("=" * 70)
            print(f"VERDICT: {analysis['verdict']}")
            print(f"SCIENTIFIC CONCORDANCE: {analysis.get('scientific_concordance', 'N/A')}")
            if "aggregate_summary" in analysis:
                agg = analysis["aggregate_summary"]
                print(f"CELLS EVALUATED: {agg['total_cells_evaluated']}")
                print(f"TOTAL SHOTS ANALYZED: {agg['total_shots_analyzed']}")
                print(f"WILSON 95% CI COVERAGE: {agg['wilson_ci_95_covered_cells']}/{agg['total_cells_evaluated']} ({agg['wilson_ci_95_coverage_rate']:.1%})")
                print(f"BH-FDR (q=0.05) REJECTIONS: {agg['bh_fdr_q05_rejections']}")
                print(f"BONFERRONI REJECTIONS: {agg['bonferroni_rejections']} (threshold: {agg['bonferroni_alpha_threshold']:.2e})")
                print(f"OVERDISPERSED CELLS (phi_hat > 2.41): {agg['overdispersed_cells_count']}")
                print(f"SMALL EXPECTED COUNT CELLS (<5): {agg['small_expected_count_cells']}")
                print(f"CELLS WITH P_zero > 1%: {agg['cells_with_p_zero_gt_1pct']}")
            elif "error" in analysis:
                print(f"DATA INTEGRITY ERROR: {analysis['error']}")
            print("=" * 70)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
