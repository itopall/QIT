"""#380 synthetic on-time benchmark: generator, runner and analysis.

Protocol: docs/reports/380_SYNTHETIC_ON_TIME_BENCHMARK_PROTOCOL.md. The campaign itself is not run
here; the runner is exercised with an injected executor and one tiny real instance.
"""

from __future__ import annotations

import json

import pytest

import scripts.analyze_380_synthetic_on_time as an
import scripts.gen_380_synthetic_instances as gen
import scripts.run_380_synthetic_on_time as run
from qit_solver.cp_sat import is_ortools_available
from qit_solver.scheduling import parse_scheduling_dict


# --- Generator ------------------------------------------------------------------------------------


def test_grid_is_the_preregistered_360_instances():
    specs = list(gen.iter_specs())
    assert len(specs) == 360
    assert len({s["instance_id"] for s in specs}) == 360
    cells = {s["cell"] for s in specs}
    assert len(cells) == 36
    assert all(sum(1 for s in specs if s["cell"] == c) == 10 for c in cells)
    assert {s["seed"] for s in specs} == set(range(1, 11))


def test_development_seeds_are_disjoint_from_evaluation_seeds():
    assert not set(gen.DEVELOPMENT_SEEDS) & set(gen.EVALUATION_SEEDS)
    assert len(list(gen.iter_specs(gen.DEVELOPMENT_SEEDS))) == 36 * 3


def test_generator_is_deterministic_and_seed_sensitive():
    a = gen.generate_instance(20, 3, 0.4, True, 1)
    b = gen.generate_instance(20, 3, 0.4, True, 1)
    c = gen.generate_instance(20, 3, 0.4, True, 2)
    assert a == b
    assert gen.instance_sha256(a) == gen.instance_sha256(b)
    assert gen.instance_sha256(a) != gen.instance_sha256(c)


def test_instance_seed_formula_matches_the_protocol():
    import hashlib

    text = "qit-380-synth-v1|n=50|m=6|tf=0.2|setup=0|seed=7"
    assert gen.instance_seed(50, 6, 0.2, False, 7) == int(hashlib.sha256(text.encode()).hexdigest()[:16], 16)


@pytest.mark.parametrize("n,m,tf,setup", [(20, 3, 0.2, False), (50, 6, 0.6, True), (100, 3, 0.4, True)])
def test_generated_instances_are_valid_and_within_the_stated_ranges(n, m, tf, setup):
    for k in gen.DEVELOPMENT_SEEDS:
        data = gen.generate_instance(n, m, tf, setup, k)
        problem = parse_scheduling_dict(data)  # raises on an invalid problem
        assert len(problem.jobs) == n and len(problem.machines) == m
        assert set(data["due_dates"]) == set(data["jobs"])
        for j in data["jobs"]:
            eligible = data["job_eligibility"][j]
            assert eligible and set(eligible) <= set(data["machines"])
            times = data["processing_times"][j]
            assert all(isinstance(v, int) and v >= 1 for v in times.values())
            assert data["due_dates"][j] >= min(times[mm] for mm in eligible)
        assert "release_times" not in data and "machine_calendars" not in data
        if setup:
            assert set(data["setup_families"].values()) <= set(gen.SETUP_FAMILIES)
            for f in gen.SETUP_FAMILIES:
                assert data["setup_times"][f][f] == 0
                assert all(2 <= data["setup_times"][f][g] <= 10 for g in gen.SETUP_FAMILIES if g != f)
        else:
            assert "setup_times" not in data and "setup_families" not in data


def test_tighter_factor_gives_earlier_due_dates_on_average():
    def mean_due(tf):
        vals = []
        for k in gen.DEVELOPMENT_SEEDS:
            vals.extend(gen.generate_instance(50, 3, tf, False, k)["due_dates"].values())
        return sum(vals) / len(vals)

    assert mean_due(0.2) > mean_due(0.4) > mean_due(0.6)


# --- Runner ---------------------------------------------------------------------------------------


def _spec(k=1, cell="c1"):
    return {"n": 10, "m": 2, "tf": 0.4, "setup": False, "seed": k, "cell": cell, "instance_id": f"{cell}|seed={k}"}


def _arm(arm, tardy, status="OK", **extra):
    out = {"arm": arm, "status": status, "error": None if status == "OK" else "X", "seconds": 0.01}
    if status == "OK":
        out.update({"tardy_jobs_count": tardy, "total_tardiness": float(tardy * 3), "makespan": 100.0})
    out.update(extra)
    return out


def _fake_executor(spec, time_limit):
    return {"lines": [{"instance_sha256": "abc"}, _arm("EDD", 4), _arm("SPT", 5), _arm("CP_SAT", 2, is_optimal=True)],
            "returncode": 0, "timed_out": False, "stderr_tail": ""}


def test_campaign_appends_one_record_per_instance_and_resumes_without_rerun(tmp_path):
    out = tmp_path / "r.jsonl"
    calls = []

    def executor(spec, time_limit):
        calls.append(spec["instance_id"])
        return _fake_executor(spec, time_limit)

    specs = [_spec(1), _spec(2), _spec(3)]
    counts = run.run_campaign(specs[:2], out, 1.0, executor, log=lambda s: None)
    assert counts == {"skipped_already_done": 0, "run": 2}
    counts = run.run_campaign(specs, out, 1.0, executor, log=lambda s: None)
    assert counts == {"skipped_already_done": 2, "run": 1}
    assert calls == [s["instance_id"] for s in specs]
    records = an.load_records(out)
    assert [r["instance_id"] for r in records] == calls
    assert records[0]["rlimit_as_bytes"] == 512 * 1024 * 1024
    assert records[0]["arms"]["CP_SAT"]["tardy_jobs_count"] == 2


def test_worker_crash_keeps_reported_baselines_and_fails_the_missing_arm():
    worker = {"lines": [{"instance_sha256": "abc"}, _arm("EDD", 4), _arm("SPT", 5)],
              "returncode": -9, "timed_out": False, "stderr_tail": "killed"}
    record = run.build_record(_spec(), worker, 10.0)
    assert record["arms"]["EDD"]["status"] == "OK"
    assert record["arms"]["CP_SAT"] == {"arm": "CP_SAT", "status": "FAILED", "error": "WORKER_EXIT_-9", "seconds": None}
    timed_out = dict(worker, returncode=None, timed_out=True)
    assert run.build_record(_spec(), timed_out, 10.0)["arms"]["CP_SAT"]["error"] == "WORKER_TIMEOUT"


def test_evaluation_run_rejects_development_only_options(tmp_path):
    with pytest.raises(SystemExit):
        run.main(["--out", str(tmp_path / "x.jsonl"), "--limit", "2"])
    with pytest.raises(SystemExit):
        run.main(["--out", str(tmp_path / "x.jsonl"), "--time-limit", "30"])


def test_preregistered_constants():
    assert run.CP_SAT_TIME_LIMIT == 10.0 and run.CP_SAT_WORKERS == 1
    assert run.OBJECTIVE == "min_tardy_jobs" and run.ARMS == ("EDD", "SPT", "CP_SAT")
    assert an.BOOTSTRAP_RESAMPLES == 10_000 and an.BOOTSTRAP_SEED == 380
    assert an.FAMILY_ALPHA == 0.05 and an.PRACTICAL_THRESHOLD == 0.05


@pytest.mark.skipif(not is_ortools_available(), reason="OR-Tools not installed")
def test_real_arms_on_a_tiny_instance_use_validator_metrics():
    problem = parse_scheduling_dict(gen.generate_instance(8, 2, 0.4, True, 9001))
    results = {arm: run.run_arm(problem, arm, 5.0) for arm in run.ARMS}
    for arm, res in results.items():
        assert res["status"] == "OK" and res["validation_status"] == "VALID", res
        assert 0 <= res["tardy_jobs_count"] <= 8
    cp = results["CP_SAT"]
    assert cp["is_optimal"] is True
    assert cp["tardy_jobs_count"] <= min(results["EDD"]["tardy_jobs_count"], results["SPT"]["tardy_jobs_count"])


def test_run_arm_records_a_failure_instead_of_raising():
    problem = parse_scheduling_dict(gen.generate_instance(8, 2, 0.4, False, 9001))
    res = run.run_arm(problem, "NOPE", 1.0)
    assert res["status"] == "FAILED" and res["error"].startswith("ValueError")


# --- Analysis -------------------------------------------------------------------------------------


def _record(k, cell, edd, spt, cp, n=10, cp_status="OK", edd_status="OK"):
    return {**_spec(k, cell), "n": n, "loadavg_1m_before": 0.5,
            "arms": {"EDD": _arm("EDD", edd, edd_status), "SPT": _arm("SPT", spt),
                     "CP_SAT": _arm("CP_SAT", cp, cp_status, is_optimal=(cp_status == "OK"))}}


def _records(edd, spt, cp, cells=4, per_cell=10, **kw):
    return [_record(k, f"c{c}", edd, spt, cp, **kw) for c in range(cells) for k in range(per_cell)]


def test_on_time_rate_and_paired_difference():
    rec = _record(1, "c", 4, 5, 2)
    assert an.on_time_rate(rec, "EDD") == 0.6 and an.on_time_rate(rec, "CP_SAT") == 0.8
    pairs, excluded = an.paired_differences([rec], "SPT")
    assert excluded == 0 and pairs[0][0] == "c" and pairs[0][1] == pytest.approx(0.3)


def test_constant_positive_difference_is_supported_with_a_degenerate_interval():
    summary = an.analyze(_records(4, 5, 2), resamples=200)
    assert summary["verdict"] == "SUPPORTED"
    edd = summary["primary"]["EDD"]
    assert edd["mean_difference"] == pytest.approx(0.2)
    assert edd["ci_low"] == pytest.approx(0.2) and edd["ci_high"] == pytest.approx(0.2)
    assert edd["ci_level_each"] == pytest.approx(0.975)
    assert edd["practical_label"] == "ABOVE_PRACTICAL_THRESHOLD"
    assert summary["arm_runs_total"] == 120 and summary["arm_status"]["CP_SAT"] == {"OK": 40, "FAILED": 0}
    assert summary["mean_on_time_rate"] == pytest.approx({"EDD": 0.6, "SPT": 0.5, "CP_SAT": 0.8})


def test_no_difference_is_not_supported_and_one_sided_win_is_partial():
    assert an.analyze(_records(3, 3, 3), resamples=200)["verdict"] == "NOT_SUPPORTED"
    partial = an.analyze(_records(3, 5, 3), resamples=200)
    assert partial["verdict"] == "PARTIALLY_SUPPORTED"
    assert partial["primary"]["SPT"]["supported"] and not partial["primary"]["EDD"]["supported"]


def test_small_positive_difference_gets_the_below_threshold_label():
    summary = an.analyze(_records(3, 3, 2, n=100), resamples=200)
    assert summary["verdict"] == "SUPPORTED"
    assert summary["primary"]["EDD"]["practical_label"] == "POSITIVE_BELOW_PRACTICAL_THRESHOLD"


def test_failed_cp_sat_counts_as_zero_on_time_and_is_reported():
    records = _records(4, 5, 2)
    records[0] = _record(0, "c0", 4, 5, 0, cp_status="FAILED")
    summary = an.analyze(records, resamples=200)
    pairs, excluded = an.paired_differences(records, "EDD")
    assert excluded == 0 and pairs[0][1] == pytest.approx(-0.6)
    assert summary["arm_status"]["CP_SAT"] == {"OK": 39, "FAILED": 1}
    assert summary["failures"] == [{"instance_id": "c0|seed=0", "arm": "CP_SAT", "error": "X"}]
    assert summary["cp_sat"]["failed"] == 1
    assert summary["secondary_descriptive"]["tardy_jobs_count"]["paired_difference_cp_sat_minus"]["EDD"]["instances"] == 39


def test_failed_baseline_is_excluded_and_too_many_exclusions_are_inconclusive():
    records = _records(4, 5, 2, cells=40)  # 400 instances; 1% = 4
    for i in range(4):
        records[i] = _record(i, "c0", 4, 5, 2, edd_status="FAILED")
    summary = an.analyze(records, resamples=100)
    assert summary["primary"]["EDD"]["excluded_baseline_failed"] == 4
    assert summary["verdict"] == "SUPPORTED"
    records[4] = _record(4, "c0", 4, 5, 2, edd_status="FAILED")
    assert an.analyze(records, resamples=100)["verdict"] == "INCONCLUSIVE"


def test_bootstrap_is_deterministic_and_covers_the_mean():
    import random

    rng = random.Random(1)
    pairs = [(f"c{i % 6}", rng.uniform(-0.1, 0.3)) for i in range(60)]
    first = an.stratified_bootstrap_ci(pairs, 0.025, 500)
    assert first == an.stratified_bootstrap_ci(pairs, 0.025, 500)
    mean = sum(v for _, v in pairs) / len(pairs)
    assert first[0] < mean < first[1]
    wider = an.stratified_bootstrap_ci(pairs, 0.001, 500)
    assert wider[0] <= first[0] and wider[1] >= first[1]


def test_load_records_rejects_duplicate_instances(tmp_path):
    path = tmp_path / "dup.jsonl"
    line = json.dumps(_record(1, "c", 4, 5, 2))
    path.write_text(line + "\n" + line + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
        an.load_records(path)
