"""#380 synthetic on-time benchmark, second run (R2): runner and analysis.

Protocol: docs/reports/380_SYNTHETIC_ON_TIME_BENCHMARK_R2_PROTOCOL.md. The campaign is not run here
and no evaluation instance (seeds 11..20) is generated or solved; the runner uses an injected
executor. The preflight runs the real solver only when it has the #430 warm start.
"""

from __future__ import annotations

import pytest

import scripts.analyze_380_synthetic_on_time_r2 as an2
import scripts.gen_380_synthetic_instances as gen
import scripts.run_380_synthetic_on_time as run1
import scripts.run_380_synthetic_on_time_r2 as run2
from qit_solver.cp_sat import is_ortools_available
from qit_solver.scheduling import parse_scheduling_dict

APPLIED = {"status": "APPLIED", "rule": "EDD", "objective_value": 3, "hinted_variables": 50, "model_variables": 50}
DISABLED = {"status": "NOT_APPLIED", "reason": "DISABLED"}


def _solver_has_warm_start() -> bool:
    if not is_ortools_available():
        return False
    problem = parse_scheduling_dict(gen.generate_instance(6, 2, 0.4, False, gen.DEVELOPMENT_SEEDS[0]))
    return run2.run_arm(problem, "CP_SAT", 2.0).get("warm_start") is not None


# --- Pre-registered design ------------------------------------------------------------------------


def test_evaluation_seeds_are_new_and_the_grid_is_360_instances():
    assert run2.EVALUATION_SEEDS_R2 == tuple(range(11, 21))
    assert not set(run2.EVALUATION_SEEDS_R2) & set(gen.EVALUATION_SEEDS)
    assert not set(run2.EVALUATION_SEEDS_R2) & set(gen.DEVELOPMENT_SEEDS)
    specs = list(gen.iter_specs(run2.EVALUATION_SEEDS_R2))
    assert len(specs) == 360 and len({s["cell"] for s in specs}) == 36
    assert not {s["instance_id"] for s in specs} & {s["instance_id"] for s in gen.iter_specs()}


def test_arms_groups_and_shared_constants():
    assert run2.ARMS == ("EDD", "SPT", "CP_SAT", "CP_SAT_COLD")
    assert run2.ARM_GROUPS == (("EDD", "SPT", "CP_SAT"), ("CP_SAT_COLD",))
    assert run2.CP_SAT_TIME_LIMIT == run1.CP_SAT_TIME_LIMIT == 10.0
    assert run2.RLIMIT_AS_BYTES == 512 * 1024 * 1024
    assert [(c[0], c[1], c[2]) for c in an2.COMPARISONS] == [
        ("C1", "CP_SAT", "EDD"), ("C2", "CP_SAT", "SPT"), ("C3", "CP_SAT", "CP_SAT_COLD")]


# --- Runner ---------------------------------------------------------------------------------------


def _spec(k=11, cell="c1"):
    return {"n": 10, "m": 2, "tf": 0.4, "setup": True, "seed": k, "cell": cell, "instance_id": f"{cell}|seed={k}"}


def _arm(arm, tardy, status="OK", **extra):
    out = {"arm": arm, "status": status, "error": None if status == "OK" else "X", "seconds": 0.01}
    if status == "OK":
        out.update({"tardy_jobs_count": tardy, "total_tardiness": float(tardy * 3), "makespan": 100.0})
    if arm == "CP_SAT" and status == "OK":
        out.update({"is_optimal": False, "warm_start": dict(APPLIED)})
    if arm == "CP_SAT_COLD" and status == "OK":
        out.update({"is_optimal": False, "warm_start": dict(DISABLED)})
    out.update(extra)
    return out


def _workers(edd=4, spt=5, warm=2, cold=8):
    return [
        {"lines": [{"instance_sha256": "abc"}, _arm("EDD", edd), _arm("SPT", spt), _arm("CP_SAT", warm)],
         "returncode": 0, "timed_out": False, "stderr_tail": ""},
        {"lines": [{"instance_sha256": "abc"}, _arm("CP_SAT_COLD", cold)],
         "returncode": 0, "timed_out": False, "stderr_tail": ""},
    ]


def test_record_merges_both_worker_groups():
    record = run2.build_record(_spec(), _workers(), 10.0)
    assert set(record["arms"]) == set(run2.ARMS)
    assert record["run"] == "R2" and record["instance_sha256"] == "abc"
    assert record["arms"]["CP_SAT"]["warm_start"]["status"] == "APPLIED"
    assert record["arms"]["CP_SAT_COLD"]["tardy_jobs_count"] == 8


def test_cold_worker_crash_fails_only_the_cold_arm_and_sha_mismatch_is_flagged():
    workers = _workers()
    workers[1] = {"lines": [{"instance_sha256": "abc"}], "returncode": -6, "timed_out": False, "stderr_tail": "abort"}
    record = run2.build_record(_spec(), workers, 10.0)
    assert record["arms"]["CP_SAT"]["status"] == "OK"
    assert record["arms"]["CP_SAT_COLD"] == {"arm": "CP_SAT_COLD", "status": "FAILED", "error": "WORKER_EXIT_-6",
                                             "seconds": None}
    assert record["worker_stderr_tails"] == ["", "abort"]
    mismatch = _workers()
    mismatch[1]["lines"][0] = {"instance_sha256": "other"}
    assert run2.build_record(_spec(), mismatch, 10.0)["instance_sha256"] is None


def test_campaign_resumes_without_rerunning_recorded_instances(tmp_path):
    out = tmp_path / "r2.jsonl"
    calls = []

    def executor(spec, time_limit):
        calls.append(spec["instance_id"])
        return _workers()

    specs = [_spec(11), _spec(12), _spec(13)]
    assert run2.run_campaign(specs[:2], out, 1.0, executor, log=lambda s: None) == {"skipped_already_done": 0, "run": 2}
    assert run2.run_campaign(specs, out, 1.0, executor, log=lambda s: None) == {"skipped_already_done": 2, "run": 1}
    assert calls == [s["instance_id"] for s in specs]
    assert len(an2.load_records(out)) == 3


def test_preflight_check_accepts_only_a_complete_warm_hint_and_a_disabled_cold_arm():
    warm, cold = _arm("CP_SAT", 2), _arm("CP_SAT_COLD", 8)
    run2.check_warm_start_arms(warm, cold)
    with pytest.raises(run2.PreflightError, match="did not apply"):
        run2.check_warm_start_arms(_arm("CP_SAT", 2, warm_start=None), cold)  # solver without #430
    incomplete = _arm("CP_SAT", 2, warm_start={**APPLIED, "hinted_variables": 49})
    with pytest.raises(run2.PreflightError, match="incomplete"):
        run2.check_warm_start_arms(incomplete, cold)
    with pytest.raises(run2.PreflightError, match="cold"):
        run2.check_warm_start_arms(warm, _arm("CP_SAT_COLD", 8, warm_start=None))


def test_main_refuses_to_run_when_preflight_fails(tmp_path, monkeypatch, capsys):
    def failing():
        raise run2.PreflightError("solver has no warm start")

    monkeypatch.setattr(run2, "preflight", failing)
    out = tmp_path / "x.jsonl"
    assert run2.main(["--out", str(out)]) == 2
    assert "PREFLIGHT_FAILED" in capsys.readouterr().err
    assert not out.exists()


def test_evaluation_run_rejects_development_only_options(tmp_path):
    with pytest.raises(SystemExit):
        run2.main(["--out", str(tmp_path / "x.jsonl"), "--limit", "2"])
    with pytest.raises(SystemExit):
        run2.main(["--out", str(tmp_path / "x.jsonl"), "--time-limit", "30"])


def test_real_preflight_matches_the_solver_in_this_tree():
    if not is_ortools_available():
        pytest.skip("OR-Tools not installed")
    if _solver_has_warm_start():
        run2.preflight()  # must pass once PR #431 is in this tree
    else:
        with pytest.raises(run2.PreflightError):
            run2.preflight()  # this tree predates the #430 warm start: the run must refuse to start


# --- Analysis -------------------------------------------------------------------------------------


def _record(k, cell, edd, spt, warm, cold, n=10, setup=True, warm_status="OK", cold_status="OK", edd_status="OK",
            warm_extra=None):
    return {**_spec(k, cell), "n": n, "setup": setup, "loadavg_1m_before": 0.5,
            "arms": {"EDD": _arm("EDD", edd, edd_status), "SPT": _arm("SPT", spt),
                     "CP_SAT": _arm("CP_SAT", warm, warm_status, **(warm_extra or {})),
                     "CP_SAT_COLD": _arm("CP_SAT_COLD", cold, cold_status)}}


def _records(edd, spt, warm, cold, cells=4, per_cell=10, **kw):
    return [_record(k, f"c{c}", edd, spt, warm, cold, **kw) for c in range(cells) for k in range(per_cell)]


def test_three_comparisons_use_the_bonferroni_level_and_both_hypotheses_are_supported():
    summary = an2.analyze(_records(4, 5, 2, 8), resamples=200)
    assert summary["verdict_h1"] == "SUPPORTED" and summary["verdict_h2"] == "SUPPORTED"
    c = summary["comparisons"]
    assert c["C1"]["mean_difference"] == pytest.approx(0.2)
    assert c["C2"]["mean_difference"] == pytest.approx(0.3)
    assert c["C3"]["mean_difference"] == pytest.approx(0.6)
    assert all(c[name]["ci_level_each"] == pytest.approx(1 - 0.05 / 3) for name in ("C1", "C2", "C3"))
    assert summary["arm_runs_total"] == 160
    assert summary["checks"] == {"fix_failures": [], "hint_problems": [], "warm_strictly_better_than_best_rule": 40}


def test_warm_equal_to_the_best_rule_is_partial_and_counts_no_improvement():
    summary = an2.analyze(_records(4, 5, 4, 8), resamples=200)
    assert summary["verdict_h1"] == "PARTIALLY_SUPPORTED"
    assert not summary["comparisons"]["C1"]["supported"] and summary["comparisons"]["C2"]["supported"]
    assert summary["checks"]["warm_strictly_better_than_best_rule"] == 0
    assert summary["checks"]["fix_failures"] == []


def test_h2_is_not_supported_when_warm_equals_cold():
    summary = an2.analyze(_records(4, 5, 2, 2), resamples=200)
    assert summary["verdict_h1"] == "SUPPORTED" and summary["verdict_h2"] == "NOT_SUPPORTED"


def test_fix_failures_and_hint_problems_are_listed():
    records = _records(4, 5, 2, 8)
    records[0] = _record(0, "c0", 4, 5, 6, 8)                                   # warm worse than the best rule
    records[1] = _record(1, "c0", 4, 5, 0, 8, warm_status="FAILED")             # warm found nothing
    records[2] = _record(2, "c0", 4, 5, 2, 8, warm_extra={"warm_start": {**APPLIED, "hinted_variables": 10}})
    summary = an2.analyze(records, resamples=200)
    assert [f["instance_id"] for f in summary["checks"]["fix_failures"]] == ["c0|seed=0", "c0|seed=1"]
    assert [h["instance_id"] for h in summary["checks"]["hint_problems"]] == ["c0|seed=2"]
    assert summary["arm_status"]["CP_SAT"] == {"OK": 39, "FAILED": 1}


def test_failed_cp_sat_arms_count_as_zero_in_both_directions():
    records = [_record(0, "c0", 4, 5, 0, 8, warm_status="FAILED"), _record(1, "c0", 4, 5, 2, 0, cold_status="FAILED")]
    pairs, excluded = an2.paired(records, "CP_SAT", "CP_SAT_COLD")
    assert excluded == 0
    assert [v for _, v in pairs] == pytest.approx([-0.2, 0.8])


def test_failed_dispatching_arm_is_excluded_and_too_many_make_that_comparison_inconclusive():
    records = _records(4, 5, 2, 8, cells=40)
    for i in range(5):
        records[i] = _record(i, "c0", 4, 5, 2, 8, edd_status="FAILED")
    summary = an2.analyze(records, resamples=100)
    assert summary["comparisons"]["C1"]["excluded"] == 5 and summary["comparisons"]["C1"]["inconclusive"]
    assert summary["verdict_h1"] == "INCONCLUSIVE"
    assert summary["verdict_h2"] == "SUPPORTED"


def test_setup_split_and_cells_are_reported_descriptively():
    records = _records(4, 5, 2, 8, cells=2) + _records(3, 3, 1, 1, cells=2, setup=False)
    for i, record in enumerate(records):
        record["cell"] = f"c{i // 10}"
        record["instance_id"] = f"c{i // 10}|seed={i}"
    summary = an2.analyze(records, resamples=100)
    assert summary["setup_split_descriptive"]["setup"]["on_time_CP_SAT_COLD"] == pytest.approx(0.2)
    assert summary["setup_split_descriptive"]["no_setup"]["on_time_CP_SAT_COLD"] == pytest.approx(0.9)
    assert len(summary["cells_descriptive"]) == 4
