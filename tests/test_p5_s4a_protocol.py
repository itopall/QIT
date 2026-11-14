"""P5/S4-a protokol testleri: tasarım, istatistik, anytime okuma, hüküm kuralları, değişmezlik korumaları."""
import hashlib
import json
import math
import subprocess
from pathlib import Path

import pytest

from qit_solver import p5_s4a_protocol as p

ROOT = Path(__file__).resolve().parent.parent


def test_design_counts_and_no_advantage():
    des = p.build_design()
    assert des["counts"]["instances"] == 120 and des["counts"]["primary_runs"] == 720
    assert des["counts"]["holm_family_size"] == 9
    assert set(des["statistics"]["verdicts"]) == {"NOT_WORSE", "WORSE", "INCONCLUSIVE"}
    assert "simülatör" in des["no_claims"] and "QPU yok" in des["no_claims"]
    assert des["matching"]["resources"]["rlimit_as_mb"] == 512 and des["matching"]["resources"]["worker"] == 1
    assert "alignment_controls" in des["matching"]
    assert des == p.build_design()  # deterministik
    assert len(des["design_sha256"]) == 64


def test_seed_list_independent_and_unique():
    s = p.seed_list()
    assert len(s) == len(set(s)) == p.SEEDS_PER_TIER and s[0] == p.SEED_BASE


def test_wilcoxon_exact_and_degenerate():
    assert p.wilcoxon_signed_rank_p([0, 0]) is None
    assert p.wilcoxon_signed_rank_p([1, 2, 3, 4, 5]) == pytest.approx(2 / 32)
    assert p.wilcoxon_signed_rank_p([1.0, -1.0 + 1e-9, 3.0]) >= 0.5
    big = [0.1 * (i + 1) for i in range(40)]
    assert p.wilcoxon_signed_rank_p(big) < 1e-6   # normal yaklaşım dalı


def test_mcnemar_wilson_holm_bh():
    assert p.mcnemar_exact_p(0, 0) is None and p.mcnemar_exact_p(5, 0) == pytest.approx(2 / 32)
    lo, hi = p.wilson_ci(0, 10)
    assert lo == 0.0 and 0.2 < hi < 0.4
    assert p.wilson_ci(0, 0) is None
    assert p.holm_adjust([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert p.holm_adjust([None, 0.5]) == [None, 0.5]
    adj = p.bh_adjust([0.01, 0.02, 0.03, 0.5])
    assert adj[0] <= adj[1] <= adj[2] <= adj[3] and adj[0] == pytest.approx(0.04)


def test_bootstrap_ci_reproducible_and_covers_median():
    xs = [0.01, 0.02, 0.03, 0.02, 0.05, 0.04, 0.02, 0.01]
    ci = p.bootstrap_median_ci(xs, n_boot=500)
    assert ci == p.bootstrap_median_ci(xs, n_boot=500) and ci[0] <= 0.02 <= ci[1]
    assert p.bootstrap_median_ci([]) is None


def test_power_mde_monotone():
    assert p.mde_standardized(40, 0.05) < p.mde_standardized(20, 0.05) < p.mde_standardized(10, 0.05)
    assert p.mde_standardized(40, 0.05 / 9) > p.mde_standardized(40, 0.05)
    assert 0.4 < p.mde_standardized(40, 0.05) < 0.5


def test_cost_at_wall_anytime_readout():
    tr = [{"step_wall": 0.5, "objective_after": 9.0}, {"step_wall": 0.5, "objective_after": 7.0}, {"step_wall": 0.5, "objective_after": 6.0}]
    assert p.cost_at_wall(tr, 10.0, 0.1, 0.05) == (10.0, 0, 0.1)      # başlangıç süresi bütçeyi aşıyor: adım yok
    assert p.cost_at_wall(tr, 10.0, 0.1, 1.2) == (7.0, 2, pytest.approx(1.1))
    assert p.cost_at_wall(tr, 10.0, 0.1, 99) == (6.0, 3, pytest.approx(1.6))


def test_prefix_agreement():
    a = [["T1", "T2"], ["T3", "T4"], ["T5", "T6"]]
    r = p.prefix_agreement(a, [["T2", "T1"], ["T3", "T4"], ["T9", "T6"], ["T1", "T2"]])
    assert r["compared_steps"] == 3 and r["common_prefix"] == 2 and r["first_equal"] and r["step_equal_rate"] == pytest.approx(2 / 3)
    assert p.prefix_agreement([], [])["step_equal_rate"] is None


def test_failure_imputation_itt():
    ok = {"status": "FEASIBLE", "validation_status": "VALID", "objective": 5.0}
    assert p.impute_failure(ok, 9.0) == 5.0
    for bad in ({"status": "ERROR"}, {"status": "TIMEOUT_UNKNOWN"}, {"status": "FEASIBLE", "validation_status": "INVALID", "objective": 1.0},
                {"status": "OPTIMAL", "validation_status": "VALID", "objective": None}):
        assert p.impute_failure(bad, 9.0) == 9.0
    assert p.relative_diff(11, 10) == pytest.approx(0.1) and p.relative_diff(1, 0) is None


def test_verdict_rules_never_advantage():
    assert p.verdict_for_cell([0.0] * 9 + [0.01], 0.5, 0.0) == "INCONCLUSIVE"            # beraberlik >%80: bilgi yok
    assert p.verdict_for_cell([0.05] * 10, 0.001, 0.06) == "WORSE"
    assert p.verdict_for_cell([0.001, -0.002, 0.0, 0.002, -0.001], 0.9, 0.004) == "NOT_WORSE"
    assert p.verdict_for_cell([-0.2] * 10, 0.001, -0.1) == "NOT_WORSE"                   # daha iyi bile olsa "avantaj" hükmü yok
    assert p.verdict_for_cell([0.1, -0.1, 0.1, -0.1, 0.2], 0.9, 0.2) == "INCONCLUSIVE"
    assert p.verdict_for_cell([], None, None) == "INCONCLUSIVE"
    for forbidden in ("ADVANTAGE", "SUPERIORITY"):
        assert forbidden not in p.ALLOWED_VERDICTS


def _pre(**kw):
    tier = {"alignment": {"same_initial_solution": True}, "cp_sat": {"generation_seconds": 0.1}}
    base = {"rlimit_verified_all_probes": True, "within_cap": True, "probe_errors": [], "probes_skipped_for_wall_cap": [], "probes_run": 11,
            "vmpeak_headroom_mib": 180.0, "prefix_property_holds": True, "matched_long_run": {"steps": 300},
            "tiers": [tier, tier, tier]}
    base.update(kw)
    return base


def test_decide_ready_and_blocked_gates():
    des = p.build_design()
    assert p.decide(pre=_pre(), design=des)["decision"] == "READY"
    for key, val, gate in (("rlimit_verified_all_probes", False, "rlimit_512_verified"), ("within_cap", False, "preflight_within_2min"),
                           ("probe_errors", ["x"], "no_probe_errors"), ("vmpeak_headroom_mib", 10.0, "memory_headroom_ge_64MiB"),
                           ("prefix_property_holds", False, "prefix_property"), ("probes_skipped_for_wall_cap", ["a"], "all_probes_ran")):
        v = p.decide(pre=_pre(**{key: val}), design=des)
        assert v["decision"] == "BLOCKED" and gate in v["blockers"]
    bad = dict(_pre(), tiers=[{"alignment": {"same_initial_solution": False}}])
    assert "same_initial_solution_all_tiers" in p.decide(pre=bad, design=des)["blockers"]


def test_estimate_is_upper_bound_labelled_estimate():
    est = p.estimate_full_run(p.build_design(), _pre())
    assert est["total_upper_bound_hours"] < 24 and "Üst sınır" in est["note"]


def test_probe_rlimit_failclosed(monkeypatch):
    monkeypatch.setattr(p.pb, "run_isolated", lambda spec, t, **k: {"wall": 0.1, "timed_out": False, "exit_code": 0, "max_rss_mb": 1.0,
                                                                  "payload": {"status": "ERROR", "error_class": "RLIMIT_UNAPPLIED"}})
    r = p.run_probe({"solver": "cp_sat", "n": 4, "band": "LOW", "seed": 1}, 5)
    assert r["error_class"] == "RLIMIT_UNAPPLIED"


def test_child_applies_rlimit_and_runs_small_probe():
    spec = {"solver": "cp_sat", "n": 10, "band": "MED", "seed": 42, "wall_budget": 2.0, "rlimit_as_mb": 512}
    r = p.run_probe({k: v for k, v in spec.items() if k != "rlimit_as_mb"}, 30)
    assert r["rlimit_applied_mb"] == 512 and r["status"] in ("OPTIMAL", "FEASIBLE") and r["validation_status"] == "VALID"
    assert r["vm"]["VmPeak"] < 512


def test_summarize_preflight_prefix_and_alignment():
    mk = lambda tasks: {"trace": [{"step_wall": 0.1, "objective_after": 5.0, "tasks": t} for t in tasks], "initial_assignment_sha256": "x",
                        "objective": 5.0, "initial_objective": 5.0, "vm": {"VmPeak": 300.0}, "rlimit_applied_mb": 512, "exit_code": 0}
    probes = []
    for t in p.TIERS:
        probes.append({"probe": f"{t['name']}|cp_sat", "status": "OPTIMAL", "rlimit_applied_mb": 512, "vm": {"VmPeak": 100.0}, "exit_code": 0})
        probes.append(dict(mk([["a"], ["b"]]), probe=f"{t['name']}|{p.SOLVER_LNS_MATCHED}"))
        probes.append(dict(mk([["a"], ["b"]]), probe=f"{t['name']}|{p.SOLVER_LNS_QAOA}"))
    probes.append(dict(mk([["a"]]), probe="prefix|lns_qaoa_S3"))
    probes.append(dict(mk([["a"]] * 3), probe="long|lns_matched_S%d" % p.LONG_MATCHED_STEPS))
    out = p.summarize_preflight(probes, [], 10.0, 110.0)
    assert out["prefix_property_holds"] is True and out["rlimit_verified_all_probes"] and out["vmpeak_max_mib"] == 300.0
    assert all(t["alignment"]["same_initial_solution"] for t in out["tiers"]) and out["matched_long_run"]["steps"] == 3


def _sha(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def test_protected_artifacts_untouched():
    """S3-c ham kayıtları, manifest, H4.2 ve experiments/m3 bu PR'da değişmemiştir (main'e göre fark yok)."""
    diff = subprocess.run(["git", "diff", "--name-only", "origin/main...HEAD"], cwd=ROOT, capture_output=True, text=True)
    if diff.returncode != 0:
        pytest.skip("origin/main yok")
    changed = diff.stdout.split()
    forbidden = ("reports/p5_s3c_checkpoint.jsonl", "reports/p5_s2e_experiment_manifest.json", "experiments/m3/", "docs/m3/TRACK4_COMPARISON_PROTOCOL.md")
    assert not [c for c in changed if c.startswith(forbidden)], changed
    assert json.loads((ROOT / "reports/p5_s2e_experiment_manifest.json").read_text())["manifest_sha256"].startswith("ae74d83f34ea")
