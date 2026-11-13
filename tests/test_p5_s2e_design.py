import math

import pytest

from qit_solver import p5_s2e_design as d


def test_manifest_meets_minimums_and_is_deterministic():
    m = d.build_manifest()
    assert m["design"]["repetitions"] >= 5 and len(m["design"]["seeds"]) >= 3
    assert m["manifest_sha256"] == d.build_manifest()["manifest_sha256"]
    assert m["design"]["budget_equivalence"].startswith("YOK")
    assert {a["name"]: a["status"] for a in m["arms"]}["C_walltime"] == "PROPOSED_NOT_RUN"


def test_manifest_rejects_too_few_reps_or_seeds():
    with pytest.raises(ValueError):
        d.build_manifest(repetitions=4)
    with pytest.raises(ValueError):
        d.build_manifest(seeds=(1, 2))


def test_quantum_arm_is_small_only_and_pairing_ids_shared():
    m = d.build_manifest()
    arms = {a["name"]: a for a in m["arms"]}
    q = [c for c in arms["B_quantum_small"]["cell_list"] if c["solver"] == "quantum_local"]
    assert q and all(c["n_tasks"] <= 4 for c in q)
    assert not any(c["solver"] == "quantum_local" for c in arms["A_core"]["cell_list"])
    ids = lambda arm, s: {c["instance_id"] for c in arms[arm]["cell_list"] if c["solver"] == s}  # noqa: E731
    assert ids("A_core", "adaptive_lns") == ids("A_core", "lns_qaoa") == ids("A_core", "cp_sat")
    assert ids("A2_matched_lns", "adaptive_lns_matched") == ids("A2_matched_lns", "lns_qaoa")


def test_budget_kinds_not_merged():
    assert d.BUDGETS["cp_sat"]["kind"] == "seconds" and d.BUDGETS["quantum_local"]["kind"] == "shots"
    assert d.BUDGETS["adaptive_lns"]["kind"] == "steps" and "shots" in d.BUDGETS["lns_qaoa"]
    m = d.BUDGETS
    assert m["adaptive_lns_matched"]["policy"] == m["lns_qaoa"]["policy"] and m["adaptive_lns_matched"]["value"] == m["lns_qaoa"]["value"]


def test_tiers_supported_by_preflight():
    from qit_solver.model import parse_problem_dict
    from qit_solver.scaling_generator import generate_scaling_instance
    for name, n, band, _ in d.TIERS:
        p = parse_problem_dict(generate_scaling_instance(n, band, 42, "t"))
        want = d.SOLVER_QUANTUM_LOCAL if n <= 4 else d.SOLVER_LNS_QAOA
        assert d.ext.preflight(want, p)[0] == d.SUPPORTED, name


def test_stats_basics():
    assert d.percentile([], 0.5) is None
    s = d.describe([1, 2, 3, 4, 5])
    assert s["median"] == 3 and s["iqr"] == 2 and math.isclose(s["p95"], 4.8)
    assert d.sign_test_p([0, 0]) is None
    assert d.sign_test_p([1, 1, 1, 1, 1]) == pytest.approx(0.0625)
    assert d.bootstrap_ci_median([]) is None
    assert d.bootstrap_ci_median([1, 2, 3]) == d.bootstrap_ci_median([1, 2, 3])


def _rec(i, sv, obj, st="FEASIBLE", rep=1):
    return {"instance_id": i, "solver": sv, "scale_tier": "t", "status": st, "objective": obj, "validation_status": "VALID", "wall_seconds": 1.0}


def test_analyze_paired_diff_and_skips():
    recs = [_rec("a", "cp_sat", 10, "OPTIMAL"), _rec("b", "cp_sat", 20, "OPTIMAL"),
            _rec("a", "x", 12), _rec("a", "x", 14), _rec("b", "x", 20),
            {"instance_id": "a", "solver": "y", "scale_tier": "t", "status": "NOT_SUPPORTED", "objective": None}]
    r = d.analyze(recs)
    p = {x["solver"]: x for x in r["paired"]}
    assert set(p) == {"x"} and p["x"]["pairs"] == 2 and p["x"]["pairs_vs_proven_optimal"] == 2
    assert p["x"]["paired_diff"]["median"] == 1.5 and p["x"]["match_rate_vs_reference"] == 0.5 and p["x"]["small_sample_warning"]


def test_audit_flags_policy_and_step_mismatch_and_failures():
    ok = {"instance_payload_equal_modulo_id": True, "initial_solution_identical": True, "matched_vs_qaoa_same_policy_steps": True, "initial_objective": 1}
    codes = {f["code"]: f["level"] for f in d.audit_comparability(ok)}
    assert codes["POLICY_MISMATCH"] == "WARN" and codes["STEP_BUDGET_MISMATCH"] == "WARN" and codes["SAME_INITIAL_SOLUTION"] == "OK"
    bad = dict(ok, initial_solution_identical=False, instance_payload_equal_modulo_id=False, matched_vs_qaoa_same_policy_steps=False)
    levels = {f["code"]: f["level"] for f in d.audit_comparability(bad)}
    assert levels["SAME_INITIAL_SOLUTION"] == levels["SAME_INSTANCE_CONTENT"] == levels["MATCHED_ARM_NOT_ALIGNED"] == "FAIL"


def test_s2d_defaults_and_rlimit_failclosed_unchanged():
    from qit_solver import p5_ext_benchmark as e
    assert (e.LNS_STEP_BUDGET, e.LNS_QAOA_STEP_BUDGET, e.QUANTUM_SHOTS, e.DEFAULT_RLIMIT_AS_MB) == (20, 8, 1024, 512)
    assert e.validate_rlimit_request(0) is not None and e.validate_rlimit_request("x") is not None
    assert d.MEMORY["fail_closed"] and d.MEMORY["rlimit_as_mb"] == 512


def test_prevalidation_small_and_within_cap():
    r = d.run_prevalidation(wall_cap=110.0, repetitions=1, seeds=(42,))
    assert r["within_cap"] and r["suite_wall_seconds"] <= 110
    lv = {f["code"]: f["level"] for f in r["comparability_audit"]}
    assert lv["SAME_INITIAL_SOLUTION"] == "OK" and lv["MATCHED_ARM_ALIGNED"] == "OK"
    assert all(x["validation_status"] == "VALID" for x in r["heuristic_inprocess"])
    assert not any(x["status"] == "OPTIMAL" for x in r["records"] if x["solver"] != "cp_sat")
