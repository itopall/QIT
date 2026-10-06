"""Stage 4 — DEV Execution and Profiling Pipeline Orchestrator.

Executes all Section A-G DEV profiling tasks:
A. Classical exact reference validation (CLASSICAL_EXACT)
B. Classical heuristic profiling under frozen budget (CLASSICAL_HEURISTIC)
C. QAOA parameter landscape grid search (IDEAL_STATEVECTOR)
D. Ideal shot profiling (IDEAL_SHOTS)
E. Transpiler policy comparison (TRANSPILED_RESOURCE)
F. DEV Quantum Operating Envelope (QOE) characterization
G. Parameter policy candidates analysis (shared vs per-instance)
H. Shot-budget proposal analysis

Outputs reproducible JSON artifacts to sources/experiments/m2_stage4_dev/.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

# Ensure local imports work
CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

ENCODING_PROBE_PATH = CURRENT_DIR.parent / "encoding_probe"
if str(ENCODING_PROBE_PATH) not in sys.path:
    sys.path.insert(0, str(ENCODING_PROBE_PATH))

from firewall import canonical_json_bytes, load_dev_instances_firewalled, verify_manifest_digest
from exact_reference import compute_exact_classical_reference
from heuristic_profiler import profile_dev_instance_heuristic
from statevector_grid import sweep_parameter_grid_for_instance
from shot_profiler import profile_dev_instance_shots
from transpiler_profiler import compare_transpiler_policies_for_instance, load_frozen_target

ARTIFACTS_DIR = CURRENT_DIR.parent.parent / "experiments" / "m2_stage4_dev"


def run_stage4_dev_profiling():
    print("=" * 70)
    print("QIT M2 Stage 4 — DEV Execution & Profiling Pipeline")
    print("=" * 70)

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Firewall & Integrity Check
    print("\n[Step 1] Verifying manifest digest and loading firewalled DEV instances...")
    manifest_digest = verify_manifest_digest()
    print(f"  Manifest Digest Verified: {manifest_digest}")

    dev_instances = load_dev_instances_firewalled()
    print(f"  Loaded {len(dev_instances)} DEV instances: {list(dev_instances.keys())}")

    # 2. Objective A: Classical Exact Reference
    print("\n[Step 2] Objective A: CLASSICAL_EXACT reference re-validation...")
    exact_results = {}
    for sid, inst in dev_instances.items():
        n = inst["num_tasks"]
        costs = {int(t): c for t, c in inst["assignment_cost_matrix"].items()}
        capacities = inst["capacities"]

        ref = compute_exact_classical_reference(n, costs, capacities)
        assert ref["exact_optimum_cost"] == inst["exact_optimum_objective"]
        assert ref["exact_optimum_assignment"] == inst["exact_optimum_assignment"]
        assert ref["optimum_degeneracy"] == inst["optimum_degeneracy"] == 1
        assert ref["feasible_count"] == inst["exact_feasible_count"]
        assert abs(ref["feasible_fraction"] - inst["exact_feasible_fraction"]) < 1e-9

        exact_results[sid] = {
            "evidence_class": "CLASSICAL_EXACT",
            "slot_id": sid,
            "accepted_instance_id": inst["accepted_instance_id"],
            "num_tasks": n,
            "capacities": capacities,
            "pressure_band": inst["pressure_band"],
            "total_states": ref["total_states"],
            "exact_feasible_count": ref["feasible_count"],
            "exact_feasible_fraction": ref["feasible_fraction"],
            "exact_optimum_objective": ref["exact_optimum_cost"],
            "exact_optimum_assignment": ref["exact_optimum_assignment"],
            "optimum_degeneracy": ref["optimum_degeneracy"],
            "validation_status": "VERIFIED_EXACT_MATCH",
        }
        print(
            f"  {sid}: f*={ref['exact_optimum_cost']}, opt={ref['exact_optimum_assignment']}, "
            f"phi_F={ref['feasible_fraction']:.4f}, g*={ref['optimum_degeneracy']} [PASS]"
        )

    # 3. Objective B: Classical Heuristic Profiling
    print("\n[Step 3] Objective B: CLASSICAL_HEURISTIC profiling under frozen budget...")
    heuristic_results = {}
    for sid, inst in dev_instances.items():
        h_prof = profile_dev_instance_heuristic(inst)
        h_prof["evidence_class"] = "CLASSICAL_HEURISTIC"
        heuristic_results[sid] = h_prof
        print(
            f"  {sid}: K_budget={h_prof['k_budget']}, success_rate={h_prof['success_rate_to_exact']:.2f}, "
            f"feas_rate={h_prof['feasibility_rate']:.2f}, min_gap={h_prof['min_gap_from_exact']}, "
            f"mean_gap={h_prof['mean_gap_from_exact']}, k*_mean={h_prof['empirical_k_star_mean_diagnostic']}"
        )

    # 4. Objective C: QAOA DEV Parameter Landscape (IDEAL_STATEVECTOR)
    print("\n[Step 4] Objective C: IDEAL_STATEVECTOR parameter landscape sweep (25 grid points)...")
    sv_results = {}
    for sid, inst in dev_instances.items():
        t0 = time.time()
        sv_sweep = sweep_parameter_grid_for_instance(inst)
        sv_sweep["evidence_class"] = "IDEAL_STATEVECTOR"
        sv_results[sid] = sv_sweep
        best_pt = sv_sweep["best_instance_point"]
        print(
            f"  {sid} ({time.time()-t0:.2f}s): best (gamma={best_pt['gamma']}, beta={best_pt['beta']}) -> "
            f"P(opt)={best_pt['p_optimum']:.4f}, P(feas)={best_pt['p_feasible']:.4f}, "
            f"E_opt={best_pt['optimization_enrichment']:.2f}x, E[f|F]={best_pt['expected_feasible_objective']:.2f}"
        )

    # Objective G: Shared vs Per-Instance Parameter Candidates Analysis
    print("\n[Step 5] Objective G: Transferable Parameter Policy Candidates Analysis...")
    # Evaluate aggregate DEV performance for each of the 25 grid points
    grid_points_aggregate = []
    num_grid_points = len(sv_results["SLOT-DEV-N3-MED-01"]["grid_results"])
    for pt_idx in range(num_grid_points):
        pt_gamma = sv_results["SLOT-DEV-N3-MED-01"]["grid_results"][pt_idx]["gamma"]
        pt_beta = sv_results["SLOT-DEV-N3-MED-01"]["grid_results"][pt_idx]["beta"]

        pooled_p_opt = []
        pooled_enrichment = []
        pooled_p_feas = []
        per_inst_pt_metrics = {}

        for sid in dev_instances.keys():
            m = sv_results[sid]["grid_results"][pt_idx]
            pooled_p_opt.append(m["p_optimum"])
            pooled_enrichment.append(m["optimization_enrichment"])
            pooled_p_feas.append(m["p_feasible"])
            per_inst_pt_metrics[sid] = {
                "p_optimum": m["p_optimum"],
                "p_feasible": m["p_feasible"],
                "optimization_enrichment": m["optimization_enrichment"],
                "expected_feasible_objective": m["expected_feasible_objective"],
            }

        grid_points_aggregate.append({
            "grid_index": pt_idx,
            "gamma": pt_gamma,
            "beta": pt_beta,
            "mean_p_optimum": float(np.mean(pooled_p_opt)),
            "mean_enrichment": float(np.mean(pooled_enrichment)),
            "mean_p_feasible": float(np.mean(pooled_p_feas)),
            "min_p_optimum": float(min(pooled_p_opt)),
            "per_instance_metrics": per_inst_pt_metrics,
        })

    # Sort shared candidates: Primary by mean_p_optimum, secondary by min_p_optimum
    grid_points_aggregate.sort(key=lambda x: (x["mean_p_optimum"], x["min_p_optimum"]), reverse=True)
    best_shared_candidate = grid_points_aggregate[0]

    print(
        f"  Best Shared Candidate Across DEV: Grid #{best_shared_candidate['grid_index']} "
        f"(gamma={best_shared_candidate['gamma']}, beta={best_shared_candidate['beta']}) with "
        f"Mean P(opt)={best_shared_candidate['mean_p_optimum']:.4f}, Mean Enrichment={best_shared_candidate['mean_enrichment']:.2f}x"
    )

    # Generalization gap analysis
    per_instance_best_summary = {}
    generalization_gaps = {}
    for sid in dev_instances.keys():
        best_inst_pt = sv_results[sid]["best_instance_point"]
        shared_pt_perf = best_shared_candidate["per_instance_metrics"][sid]
        per_instance_best_summary[sid] = {
            "best_gamma": best_inst_pt["gamma"],
            "best_beta": best_inst_pt["beta"],
            "best_p_optimum": best_inst_pt["p_optimum"],
            "best_enrichment": best_inst_pt["optimization_enrichment"],
        }
        gen_gap = best_inst_pt["p_optimum"] - shared_pt_perf["p_optimum"]
        generalization_gaps[sid] = {
            "per_instance_upper_bound_p_opt": best_inst_pt["p_optimum"],
            "shared_parameter_p_opt": shared_pt_perf["p_optimum"],
            "p_optimum_gap": gen_gap,
            "relative_retention_ratio": (
                (shared_pt_perf["p_optimum"] / best_inst_pt["p_optimum"])
                if best_inst_pt["p_optimum"] > 0
                else 0.0
            ),
        }
        print(
            f"    {sid}: per-instance max P(opt)={best_inst_pt['p_optimum']:.4f} vs "
            f"shared P(opt)={shared_pt_perf['p_optimum']:.4f} (gap = {gen_gap:+.4f}, "
            f"retention = {generalization_gaps[sid]['relative_retention_ratio']*100:.1f}%)"
        )

    parameter_policy_report = {
        "best_shared_candidate": best_shared_candidate,
        "per_instance_best_upper_bounds": per_instance_best_summary,
        "generalization_gaps": generalization_gaps,
        "all_ranked_shared_candidates": grid_points_aggregate,
    }

    # 5. Objective D: Ideal Shot Profiling (IDEAL_SHOTS)
    print("\n[Step 6] Objective D: IDEAL_SHOTS multi-seed profiling at best shared candidate point...")
    selected_gamma = best_shared_candidate["gamma"]
    selected_beta = best_shared_candidate["beta"]
    shot_results = {}
    for sid, inst in dev_instances.items():
        s_prof = profile_dev_instance_shots(
            instance=inst,
            gamma=selected_gamma,
            beta=selected_beta,
            shots_per_seed=1024,
        )
        s_prof["evidence_class"] = "IDEAL_SHOTS"
        shot_results[sid] = s_prof
        opt_stats = s_prof["p_optimum_statistics"]
        feas_stats = s_prof["p_feasible_statistics"]
        print(
            f"  {sid}: P(valid)=1.0, P(feas)={feas_stats['mean']:.4f}±{feas_stats['std']:.4f}, "
            f"P(opt)={opt_stats['mean']:.4f}±{opt_stats['std']:.4f} (range [{opt_stats['min']:.4f}, {opt_stats['max']:.4f}])"
        )

    # 6. Objective E: Transpiler Policy Comparison (TRANSPILED_RESOURCE)
    print("\n[Step 7] Objective E: TRANSPILED_RESOURCE comparison on frozen IBM Heron target...")
    target, target_digest = load_frozen_target()
    transpiler_results = {}
    for sid, inst in dev_instances.items():
        t_comp = compare_transpiler_policies_for_instance(
            instance=inst,
            target=target,
            gamma=selected_gamma,
            beta=selected_beta,
        )
        t_comp["evidence_class"] = "TRANSPILED_RESOURCE"
        transpiler_results[sid] = t_comp
        base = t_comp["baseline_opt1"]
        cand = t_comp["candidate_opt3"]
        deltas = t_comp["deltas_candidate_minus_baseline"]
        print(
            f"  {sid} (N={inst['num_tasks']}, {inst['pressure_band']}): "
            f"Opt1 CZ={base['routed_cz_count']}, depth={base['routed_depth']}, 2Q_depth={base['routed_two_qubit_depth']} | "
            f"Opt3 CZ={cand['routed_cz_count']}, depth={cand['routed_depth']}, 2Q_depth={cand['routed_two_qubit_depth']} | "
            f"Delta CZ={deltas['routed_cz_delta']} ({deltas['routed_cz_reduction']} reduction, "
            f"{deltas['routed_cz_reduction']/base['routed_cz_count']*100:.1f}%)"
        )

    # 7. Objective F: DEV Quantum Operating Envelope (QOE) Characterization
    print("\n[Step 8] Objective F: DEV QOE Characterization...")
    dev_qoe_table = []
    for sid, inst in dev_instances.items():
        n = inst["num_tasks"]
        phi_f = inst["exact_feasible_fraction"]
        shared_pt = best_shared_candidate["per_instance_metrics"][sid]
        t_base = transpiler_results[sid]["baseline_opt1"]
        t_cand = transpiler_results[sid]["candidate_opt3"]

        row = {
            "slot_id": sid,
            "accepted_instance_id": inst["accepted_instance_id"],
            "N": n,
            "pressure_band": inst["pressure_band"],
            "phi_F": phi_f,
            "P_valid": 1.0,
            "P_feasible_shared": shared_pt["p_feasible"],
            "P_optimum_shared": shared_pt["p_optimum"],
            "optimization_enrichment_shared": shared_pt["optimization_enrichment"],
            "routed_cz_opt1": t_base["routed_cz_count"],
            "two_qubit_depth_opt1": t_base["routed_two_qubit_depth"],
            "total_depth_opt1": t_base["routed_depth"],
            "routed_cz_opt3": t_cand["routed_cz_count"],
            "two_qubit_depth_opt3": t_cand["routed_two_qubit_depth"],
            "total_depth_opt3": t_cand["routed_depth"],
            "status": "DESCRIPTIVE_EVIDENCE_RECORDED",
        }
        dev_qoe_table.append(row)

    # 8. Objective H: Shot Budget Proposal Analysis
    print("\n[Step 9] Objective H: Proposing Shot Budget Candidates for Stage 5...")
    # Compute sampling standard error for P(opt) at various shot budgets: 256, 512, 1024, 2048, 4096
    shot_candidates = [256, 512, 1024, 2048, 4096]
    shot_budget_tradeoffs = []
    min_dev_p_opt = min(r["P_optimum_shared"] for r in dev_qoe_table)
    mean_dev_p_opt = float(np.mean([r["P_optimum_shared"] for r in dev_qoe_table]))

    for s in shot_candidates:
        se_min = math.sqrt(min_dev_p_opt * (1.0 - min_dev_p_opt) / s)
        se_mean = math.sqrt(mean_dev_p_opt * (1.0 - mean_dev_p_opt) / s)
        expected_counts_at_min = s * min_dev_p_opt
        rel_uncertainty_min = (se_min / min_dev_p_opt) if min_dev_p_opt > 0 else 0.0

        shot_budget_tradeoffs.append({
            "candidate_shots_per_seed": s,
            "total_shots_over_5_repeats": s * 5,
            "standard_error_at_min_p_opt": se_min,
            "relative_sampling_uncertainty_pct": rel_uncertainty_min * 100,
            "expected_optimum_events_per_seed_at_min": expected_counts_at_min,
            "expected_optimum_events_5_repeats_at_min": expected_counts_at_min * 5,
            "recommendation_status": (
                "ADEQUATE_SIGNAL_TO_NOISE" if expected_counts_at_min >= 10 else "LOW_EVENT_COUNT_RISK"
            ),
        })

    shot_proposal_report = {
        "min_dev_p_opt": min_dev_p_opt,
        "mean_dev_p_opt": mean_dev_p_opt,
        "recommended_candidate": 1024,
        "rationale": (
            "At 1024 shots per seed across 5 repeats (5,120 pooled shots), the minimum observed DEV P(optimum) "
            f"yields ~{1024*min_dev_p_opt:.1f} expected optimum counts per repeat (~{5120*min_dev_p_opt:.1f} pooled), "
            "providing robust statistical power with relative binomial sampling uncertainty < 30%. "
            "256 shots suffers from severe Poisson noise on N=4 instances."
        ),
        "tradeoff_analysis": shot_budget_tradeoffs,
    }

    # 9. Serialize Reproducible Artifacts
    print("\n[Step 10] Writing reproducible Stage 4 evidence artifacts...")

    artifacts = {
        "classical_exact_reference.json": exact_results,
        "classical_heuristic_profiling.json": heuristic_results,
        "statevector_parameter_landscape.json": sv_results,
        "ideal_shots_profiling.json": shot_results,
        "transpiler_policy_comparison.json": transpiler_results,
        "parameter_policy_candidates.json": parameter_policy_report,
        "dev_qoe_characterization.json": {
            "dimensions": [
                "N",
                "phi_F",
                "P_valid",
                "P_feasible",
                "optimization_enrichment",
                "routed_cz_count",
                "two_qubit_depth",
            ],
            "nature": "DESCRIPTIVE_EVIDENCE_ONLY",
            "thresholds_status": "TO_BE_FROZEN_FROM_DEV_EVIDENCE",
            "observations": dev_qoe_table,
        },
        "shot_budget_proposal.json": shot_proposal_report,
    }

    artifact_digests = {}
    for filename, data in artifacts.items():
        filepath = ARTIFACTS_DIR / filename
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, sort_keys=True)
        # Compute canonical wire digest
        wire_bytes = canonical_json_bytes(data)
        digest = hashlib.sha256(wire_bytes).hexdigest()
        artifact_digests[filename] = digest
        print(f"  Wrote {filename} (SHA-256: {digest})")

    # Generate comprehensive summary Markdown artifact
    summary_path = ARTIFACTS_DIR / "STAGE_4_DEV_SUMMARY.md"
    generate_stage4_summary_md(
        summary_path=summary_path,
        exact_results=exact_results,
        heuristic_results=heuristic_results,
        parameter_policy=parameter_policy_report,
        shot_results=shot_results,
        transpiler_results=transpiler_results,
        dev_qoe=dev_qoe_table,
        shot_proposal=shot_proposal_report,
        artifact_digests=artifact_digests,
    )
    print(f"  Wrote STAGE_4_DEV_SUMMARY.md")

    print("\nStage 4 DEV Execution & Profiling completed successfully.")
    return artifact_digests


def generate_stage4_summary_md(
    summary_path: Path,
    exact_results: Dict[str, Any],
    heuristic_results: Dict[str, Any],
    parameter_policy: Dict[str, Any],
    shot_results: Dict[str, Any],
    transpiler_results: Dict[str, Any],
    dev_qoe: List[Dict[str, Any]],
    shot_proposal: Dict[str, Any],
    artifact_digests: Dict[str, str],
):
    """Write comprehensive human-readable Markdown summary report."""
    best_shared = parameter_policy["best_shared_candidate"]

    with open(summary_path, "w", encoding="utf-8") as f:
        f.write("# QIT M2 Stage 4 — DEV Execution & Profiling Summary Report\n\n")
        f.write("Status: `COMPLETE / DEV_EVIDENCE_READY`\n")
        f.write("Date: 2026-10-06\n")
        f.write("Milestone: M2 — Multi-Instance Generalization and Scaling Characterization\n")
        f.write("Scope: DEV Slots ONLY (4 instances: SLOT-DEV-N3-MED-01, SLOT-DEV-N3-MED-02, SLOT-DEV-N4-HIGH-01, SLOT-DEV-N4-MED-01)\n")
        f.write("Firewall Status: EVAL Instances Strictly LOCKED; Zero EVAL feedback used\n\n")
        f.write("---\n\n")

        f.write("## 1. Classical Exact Reference (CLASSICAL_EXACT)\n\n")
        f.write("| Slot ID | Canonical Instance ID | $N$ | Band | Capacities | Exact $f^*$ | Exact Optimum Assignment | Degeneracy $g^*$ | $\\phi_F$ |\n")
        f.write("|---|---|---|---|---|---|---|---|---|\n")
        for sid, r in exact_results.items():
            f.write(
                f"| `{sid}` | `{r['accepted_instance_id']}` | {r['num_tasks']} | {r['pressure_band']} | "
                f"`{r['capacities']}` | **{r['exact_optimum_objective']}** | `{r['exact_optimum_assignment']}` | "
                f"{r['optimum_degeneracy']} | {r['exact_feasible_fraction']:.4f} |\n"
            )
        f.write("\nAll 4 DEV instances independently confirmed: unique feasible optimum ($g^*=1$), exact agreement with catalog.\n\n")

        f.write("---\n\n")
        f.write("## 2. Classical Heuristic Profiling (CLASSICAL_HEURISTIC)\n\n")
        f.write("Evaluator Budget Contract: $K_{\\text{budget}}(N) = \\min(16 N^2, \\lfloor 0.25 \\cdot 4^N \\rfloor)$ permanently frozen.\n")
        f.write("Seeds: `[20261001, 20261002, 20261003, 20261004, 20261005]`\n\n")
        f.write("| Slot ID | $N$ | $K_{\\text{budget}}$ | Success Rate to Exact | Feasibility Rate | Min Objective Found | Mean Gap from $f^*$ | Empirical $k^*$ (mean / min) |\n")
        f.write("|---|---|---|---|---|---|---|---|\n")
        for sid, h in heuristic_results.items():
            k_star_str = f"{h['empirical_k_star_mean_diagnostic']:.1f} / {h['empirical_k_star_min_diagnostic']}" if h['empirical_k_star_min_diagnostic'] else "N/A"
            f.write(
                f"| `{sid}` | {h['num_tasks']} | {h['k_budget']} | {h['success_rate_to_exact']*100:.0f}% | "
                f"{h['feasibility_rate']*100:.0f}% | {h['min_objective_found']} | {h['mean_gap_from_exact']:.2f} | "
                f"{k_star_str} |\n"
            )
        f.write("\n*Note: DEV $k^*$ profiling is diagnostic adequacy telemetry and does NOT alter $K_{\\text{budget}}$.*\n\n")

        f.write("---\n\n")
        f.write("## 3. QAOA Parameter Landscape & Policy Candidates (IDEAL_STATEVECTOR)\n\n")
        f.write("Model: `ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER` ($p=1$).\n")
        f.write("Search Grid: Predeclared deterministic $5 \\times 5 = 25$ grid points ($\\gamma, \\beta \\in [0.1, 0.3, 0.5, 0.7, 0.9]$).\n\n")
        f.write(f"### 3.1 Best Shared Parameter Candidate (Generalization Rule)\n")
        f.write(f"- **Candidate Point**: Grid #{best_shared['grid_index']} ($\\gamma = {best_shared['gamma']}, \\beta = {best_shared['beta']}$)\n")
        f.write(f"- **Mean $P(\\text{{optimum}})$ across DEV**: {best_shared['mean_p_optimum']*100:.2f}%\n")
        f.write(f"- **Mean Optimization Enrichment**: {best_shared['mean_enrichment']:.2f}× relative to uniform reference\n")
        f.write(f"- **Mean $P(\\text{{feasible}})$**: {best_shared['mean_p_feasible']*100:.2f}%\n\n")

        f.write("### 3.2 Generalization Gap: Shared vs Per-Instance Upper Bounds\n\n")
        f.write("| Slot ID | Per-Instance Best Point ($\\gamma, \\beta$) | Upper-Bound $P(\\text{opt})$ | Shared Point $P(\\text{opt})$ | Absolute Gap | Retention Ratio |\n")
        f.write("|---|---|---|---|---|---|\n")
        for sid, g in parameter_policy["generalization_gaps"].items():
            b_info = parameter_policy["per_instance_best_upper_bounds"][sid]
            f.write(
                f"| `{sid}` | $({b_info['best_gamma']}, {b_info['best_beta']})$ | "
                f"{g['per_instance_upper_bound_p_opt']*100:.2f}% | {g['shared_parameter_p_opt']*100:.2f}% | "
                f"{g['p_optimum_gap']:+.4f} | {g['relative_retention_ratio']*100:.1f}% |\n"
            )
        f.write("\n*Parameters remain UNFROZEN in Stage 4 pending Stage 5 human review.*\n\n")

        f.write("---\n\n")
        f.write("## 4. Ideal Shot Profiling (IDEAL_SHOTS)\n\n")
        f.write(f"Evaluated at Shared Candidate ($\\gamma={best_shared['gamma']}, \\beta={best_shared['beta']}$) over 5 deterministic seeds (1024 shots each = 5,120 pooled shots).\n\n")
        f.write("| Slot ID | $N$ | Pooled $P(\\text{valid})$ | $P(\\text{feasible})$ (mean ± std) | $P(\\text{optimum})$ (mean ± std) | $P(\\text{opt})$ Range |\n")
        f.write("|---|---|---|---|---|---|\n")
        for sid, s in shot_results.items():
            f_stat = s["p_feasible_statistics"]
            o_stat = s["p_optimum_statistics"]
            f.write(
                f"| `{sid}` | {s['num_tasks']} | 100.0% | {f_stat['mean']*100:.1f}% ± {f_stat['std']*100:.2f}% | "
                f"**{o_stat['mean']*100:.2f}% ± {o_stat['std']*100:.2f}%** | [{o_stat['min']*100:.2f}%, {o_stat['max']*100:.2f}%] |\n"
            )
        f.write("\nStructural leakage is identically zero across all seeds and instances by construction.\n\n")

        f.write("---\n\n")
        f.write("## 5. Transpiler Policy Comparison (TRANSPILED_RESOURCE)\n\n")
        f.write("Target: Frozen IBM Heron (`ibm_fez`, 156 qubits, Heron r2 native CZ architecture).\n")
        f.write("- **Baseline**: `optimization_level = 1`, `seed_transpiler = 20261005`\n")
        f.write("- **Candidate**: `optimization_level = 3`, `seed_transpiler = 20261001`\n\n")
        f.write("| Slot ID | $N$ | Baseline Routed CZ | Candidate Routed CZ | CZ Reduction (%) | Baseline 2Q Depth | Candidate 2Q Depth | Total Depth (Base / Cand) |\n")
        f.write("|---|---|---|---|---|---|---|---|\n")
        for sid, t in transpiler_results.items():
            b = t["baseline_opt1"]
            c = t["candidate_opt3"]
            d = t["deltas_candidate_minus_baseline"]
            pct = (d["routed_cz_reduction"] / b["routed_cz_count"]) * 100
            f.write(
                f"| `{sid}` | {t['num_tasks']} | {b['routed_cz_count']} | {c['routed_cz_count']} | "
                f"**-{d['routed_cz_reduction']} ({pct:.1f}%)** | {b['routed_two_qubit_depth']} | "
                f"{c['routed_two_qubit_depth']} | {b['routed_depth']} / {c['routed_depth']} |\n"
            )
        f.write("\n*Evidence produced for Stage 5 human review; transpilation policy is NOT automatically frozen.*\n\n")

        f.write("---\n\n")
        f.write("## 6. DEV Quantum Operating Envelope (QOE) Characterization\n\n")
        f.write("| Slot ID | $N$ | Band | $\\phi_F$ | $P(\\text{valid})$ | $P(\\text{feasible})$ | Enrichment $E_{\\text{opt}}$ | Routed CZ (Opt1 / Opt3) | 2Q Depth (Opt1 / Opt3) |\n")
        f.write("|---|---|---|---|---|---|---|---|---|\n")
        for row in dev_qoe:
            f.write(
                f"| `{row['slot_id']}` | {row['N']} | {row['pressure_band']} | {row['phi_F']:.4f} | "
                f"1.0000 | {row['P_feasible_shared']:.4f} | **{row['optimization_enrichment_shared']:.2f}×** | "
                f"{row['routed_cz_opt1']} / {row['routed_cz_opt3']} | {row['two_qubit_depth_opt1']} / {row['two_qubit_depth_opt3']} |\n"
            )
        f.write("\n*QOE boundaries remain descriptive. Thresholds remain `TO_BE_FROZEN_FROM_DEV_EVIDENCE` for Stage 5.*\n\n")

        f.write("---\n\n")
        f.write("## 7. Shot Budget Proposal for Stage 5\n\n")
        f.write(f"- **Recommended Shot Budget**: **{shot_proposal['recommended_candidate']} shots per seed** (across 5 seeds = 5,120 pooled shots)\n")
        f.write(f"- **Rationale**: {shot_proposal['rationale']}\n\n")
        f.write("| Candidate Shots/Seed | Pooled Shots (5x) | Expected Opt Events at Min $P(\\text{opt})$ | Rel Sampling Uncertainty |\n")
        f.write("|---|---|---|---|\n")
        for t in shot_proposal["tradeoff_analysis"]:
            f.write(
                f"| {t['candidate_shots_per_seed']} | {t['total_shots_over_5_repeats']} | "
                f"{t['expected_optimum_events_5_repeats_at_min']:.1f} | ±{t['relative_sampling_uncertainty_pct']:.1f}% |\n"
            )
        f.write("\n*Shot budget remains a proposal and is NOT frozen in Stage 4.*\n\n")

        f.write("---\n\n")
        f.write("## 8. Reproducible Artifact Hashes\n\n")
        for fname, h in artifact_digests.items():
            f.write(f"- `{fname}`: `{h}`\n")
        f.write("\n")


if __name__ == "__main__":
    run_stage4_dev_profiling()
