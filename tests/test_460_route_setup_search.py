"""#460 pre-registered run: design, seal integrity, runner and analysis.

Protocol: docs/reports/460_ROUTE_SETUP_SEARCH_PROTOCOL.md. No evaluation instance (seeds 51..90) is
solved here: evaluation instances are only generated and hashed for the seal check, the campaign runs
with an injected executor, and the analysis runs on fabricated records.
"""

from __future__ import annotations

import json

import pytest

import scripts.analyze_460_route_setup_search as an
import scripts.gen_430_r4_instances as gen4
import scripts.run_430_r4_calendar_routes as run4
import scripts.run_460_route_setup_search as run

SEAL = run.load_seal()
APPLIED = {"status": "APPLIED", "rule": "EDD", "objective_value": 40, "hinted_variables": 9, "model_variables": 9}


# --- Pre-registered design ------------------------------------------------------------------------


def test_evaluation_seeds_are_51_to_90_and_never_tuning_or_earlier_seeds():
    assert run.EVALUATION_SEEDS == tuple(range(51, 91))
    assert not set(run.EVALUATION_SEEDS) & set(range(1, 51))
    assert not set(run.EVALUATION_SEEDS) & set(gen4.DEVELOPMENT_SEEDS)
    assert run.FORBIDDEN_SEEDS == frozenset(range(1, 51))
    with pytest.raises(run.PreflightError):
        run.check_seeds([50, 51])
    with pytest.raises(run.PreflightError):
        run.check_seeds([31])
    run.check_seeds(run.EVALUATION_SEEDS)


def test_population_is_the_four_r4_fallback_cells_160_instances():
    specs = list(run.iter_specs())
    assert len(specs) == 160 and len({s["instance_id"] for s in specs}) == 160
    cells = {s["cell"] for s in specs}
    assert cells == {gen4.cell_id(100, m, True, 2, cal) for m in (3, 6) for cal in (False, True)}
    assert all(sum(1 for s in specs if s["cell"] == c) == 40 for c in cells)


def test_arm_settings_match_the_protocol_and_the_reused_r4_arm_call():
    assert run.OBJECTIVE == run4.OBJECTIVE == "min_tardy_jobs"
    # run4.run_arm passes its own CP_SAT_WORKERS; it must be the pre-registered request.
    assert run.CP_SAT_WORKERS == run4.CP_SAT_WORKERS == 2
    assert run.CP_SAT_TIME_LIMIT == 30.0
    assert run.RLIMIT_AS_BYTES == 1024 ** 3
    assert run.ARMS == ("EDD", "SPT", "CP_SAT")


# --- Seal --------------------------------------------------------------------------------------------


def test_seal_file_matches_protocol_code_generator_and_instances():
    assert SEAL == run.seal_payload(SEAL["solver_commit"])


def test_sealed_solver_commit_is_full_sha_and_solver_files_are_recorded():
    commit = SEAL["solver_commit"]
    assert len(commit) == 40 and all(c in "0123456789abcdef" for c in commit)
    assert set(SEAL["solver_file_sha256"]) == set(run.SOLVER_FILES)
    assert len(SEAL["instance_sha256"]) == 160


def _preflight_args(**over):
    args = dict(seal=SEAL, solver_commit=SEAL["solver_commit"], clean=True, solver_identical=True,
                current_instances=dict(SEAL["instance_sha256"]), current_sealed_files=dict(SEAL["sealed_file_sha256"]))
    args.update(over)
    return args


def test_evaluation_preflight_passes_only_on_the_sealed_state():
    run.check_evaluation_preflight(**_preflight_args())
    changed_instance = dict(SEAL["instance_sha256"])
    changed_instance[next(iter(changed_instance))] = "0" * 64
    changed_file = dict(SEAL["sealed_file_sha256"])
    changed_file["scripts/analyze_460_route_setup_search.py"] = "0" * 64
    for bad in (dict(clean=False), dict(solver_identical=False), dict(solver_commit="f" * 40),
                dict(current_instances=changed_instance), dict(current_sealed_files=changed_file)):
        with pytest.raises(run.PreflightError):
            run.check_evaluation_preflight(**_preflight_args(**bad))


def test_main_refuses_unregistered_evaluation_settings(tmp_path):
    out = str(tmp_path / "r.jsonl")
    for argv in (["--out", out, "--solver-commit", SEAL["solver_commit"], "--time-limit", "10"],
                 ["--out", out, "--solver-commit", SEAL["solver_commit"], "--limit", "3"],
                 ["--out", out]):
        with pytest.raises(SystemExit):
            run.main(argv)


# --- Runner with an injected executor ---------------------------------------------------------------


def _worker(spec, cp_source="CP_SAT_SEARCH", cp_tardy=38, rules=(40, 41), crash=False):
    lines = [{"instance_sha256": "ab" * 32},
             {"arm": "EDD", "status": "OK", "tardy_jobs_count": rules[0], "validation_status": "VALID"},
             {"arm": "SPT", "status": "OK", "tardy_jobs_count": rules[1], "validation_status": "VALID"}]
    if not crash:
        lines.append({"arm": "CP_SAT", "status": "OK", "tardy_jobs_count": cp_tardy, "validation_status": "VALID",
                      "solution_source": cp_source, "warm_start": APPLIED,
                      "warm_start_fallback_reason": None if cp_source == "CP_SAT_SEARCH" else "MODEL_SIZE_LIMIT",
                      "model_size_check": {"estimated_peak_address_space_mib": 1000.0, "exceeds": False,
                                           "worker_downgrade": {"requested": 2, "used": 1},
                                           "route_setup_single_worker": {"estimated_peak_address_space_mib": 600.0,
                                                                         "exceeds": False,
                                                                         "outside_calibrated_region": None}},
                      "seconds": 31.0})
        lines.append({"proc": {"vm_peak_kib": 500 * 1024, "vm_hwm_kib": 400 * 1024}})
    return {"lines": lines, "returncode": -6 if crash else 0, "timed_out": False, "stderr_tail": "bad_alloc"}


def test_campaign_records_every_instance_and_resumes(tmp_path):
    out = tmp_path / "r.jsonl"
    specs = list(run.iter_specs())[:3]
    counts = run.run_campaign(specs, out, executor=lambda s, t: _worker(s, crash=s["seed"] == 52), log=lambda _: None)
    assert counts == {"skipped_already_done": 0, "run": 3}
    records = [json.loads(x) for x in out.read_text().splitlines()]
    assert records[1]["arms"]["CP_SAT"]["status"] == "FAILED"
    assert records[1]["arms"]["CP_SAT"]["error"] == "WORKER_EXIT_-6"
    assert records[0]["proc"]["vm_peak_kib"] == 500 * 1024
    again = run.run_campaign(specs, out, executor=lambda s, t: pytest.fail("rerun"), log=lambda _: None)
    assert again == {"skipped_already_done": 3, "run": 0}


# --- Analysis on fabricated records ------------------------------------------------------------------


def _records(make):
    return [run.build_record(s, make(s), 30.0) for s in run.iter_specs()]


def test_clopper_pearson_known_values():
    low, high = an.clopper_pearson(80, 80, 0.0125)
    assert high == 1.0 and low == pytest.approx(0.00625 ** (1 / 80), abs=1e-9)
    low0, high0 = an.clopper_pearson(0, 80, 0.0125)
    assert low0 == 0.0 and high0 == pytest.approx(1 - 0.00625 ** (1 / 80), abs=1e-9)
    # Decision boundary used in the protocol: 73/80 passes the 0.80 threshold, 72/80 does not.
    assert an.clopper_pearson(73, 80, 0.0125)[0] >= 0.80 > an.clopper_pearson(72, 80, 0.0125)[0]


def test_all_search_and_gain_supports_h1_and_h2():
    report = an.analyze(_records(lambda s: _worker(s)), resamples=500)
    for m in ("m=3", "m=6"):
        assert report["h1"][m]["verdict"] == "SUPPORTED" and report["h1"][m]["searched"] == 80
        assert report["h2"][m]["verdict"] == "SUPPORTED"
        assert report["h2"][m]["mean"] == pytest.approx(0.02)
        assert report["h2"][m]["size_label"].startswith("positive but below")
    assert report["coverage"]["missing"] == [] and report["structural_checks"]["cp_sat_worse_than_better_rule"] == []
    assert report["descriptive_overall"]["guard_estimate_to_vm_peak_given_search"]["min"] == pytest.approx(1.2)


def test_fallback_everywhere_refutes_both():
    report = an.analyze(_records(lambda s: _worker(s, cp_source="WARM_START_PLAN", cp_tardy=40)), resamples=500)
    for m in ("m=3", "m=6"):
        assert report["h1"][m]["verdict"] == "NOT_SUPPORTED" and report["h1"][m]["searched"] == 0
        assert report["h2"][m]["verdict"] == "NOT_SUPPORTED" and report["h2"][m]["mean"] == 0.0
    assert report["descriptive_overall"]["fallback_reason"] == {"MODEL_SIZE_LIMIT": 160}


def test_cp_sat_failure_counts_zero_and_no_search():
    def make(s):
        return _worker(s, crash=s["m"] == 6)
    report = an.analyze(_records(make), resamples=500)
    assert report["h1"]["m=6"]["searched"] == 0
    assert report["h2"]["m=6"]["mean"] == pytest.approx(-0.60)  # r = 0 against the better rule's 0.60
    assert len(report["structural_checks"]["cp_sat_failed"]) == 80
    assert len(report["structural_checks"]["cp_sat_worse_than_better_rule"]) == 80


def test_rule_failures_above_one_percent_make_h2_inconclusive():
    def make(s):
        w = _worker(s)
        if s["seed"] == 51 and s["calendar"] is False:  # two instances: m=3 and m=6
            w["lines"][1] = {"arm": "EDD", "status": "FAILED", "error": "boom"}
        return w
    report = an.analyze(_records(make), resamples=500)
    assert report["h2"]["m=3"]["verdict"] == "INCONCLUSIVE"
    assert [e["instance_id"] for e in report["h2"]["m=3"]["excluded"]] == [gen4.cell_id(100, 3, True, 2, False) + "|seed=51"]
    assert report["h1"]["m=3"]["verdict"] == "SUPPORTED"  # H1 does not need the rules


def test_missing_instances_are_reported():
    records = _records(lambda s: _worker(s))[:-1]
    report = an.analyze(records, resamples=200)
    assert report["coverage"]["recorded"] == 159 and len(report["coverage"]["missing"]) == 1
    # Missing: not a search for H1 (denominator stays 80) and excluded for H2 (1/160 <= 1%).
    assert report["h1"]["m=6"]["instances"] == 80 and report["h1"]["m=6"]["searched"] == 79
    assert report["h2"]["m=6"]["excluded"] == [{"instance_id": report["coverage"]["missing"][0],
                                                "reason": "missing record"}]
    assert report["h2"]["m=6"]["verdict"] == "SUPPORTED"
    two_missing = _records(lambda s: _worker(s))[:-2]
    assert an.analyze(two_missing, resamples=200)["h2"]["m=3"]["verdict"] == "INCONCLUSIVE"


# --- #479 rework: seal scope, analysis seal check, lock record ----------------------------------------


def test_seal_covers_the_imported_380_helpers():
    # stratified_bootstrap_ci decides H2; load_records/load_done drive analysis input and resume (B2).
    for name in ("scripts/analyze_380_synthetic_on_time.py", "scripts/run_380_synthetic_on_time.py"):
        assert name in run.SEALED_FILES and name in SEAL["sealed_file_sha256"]


def test_analysis_seal_check_flags_any_changed_sealed_file():
    assert an.seal_check(SEAL, run.sealed_file_hashes()) == {"status": "MATCH", "differing": []}
    changed = run.sealed_file_hashes()
    changed["scripts/analyze_380_synthetic_on_time.py"] = "0" * 64
    assert an.seal_check(SEAL, changed) == {"status": "MISMATCH",
                                            "differing": ["scripts/analyze_380_synthetic_on_time.py"]}


def _sealed_records():
    records = _records(lambda s: _worker(s))
    for r in records:
        r["instance_sha256"] = SEAL["instance_sha256"][r["instance_id"]]
    return records


def test_analysis_compares_every_record_hash_with_the_seal():
    records = _sealed_records()
    records[5]["instance_sha256"] = "0" * 64
    checks = an.analyze(records, resamples=200, seal=SEAL)["structural_checks"]
    assert [x["instance_id"] for x in checks["instance_sha256_mismatch"]] == [records[5]["instance_id"]]
    assert an.analyze(records, resamples=200)["structural_checks"]["instance_sha256_mismatch"] == "NOT_CHECKED"


def test_analysis_main_refuses_a_tree_that_differs_from_the_seal(tmp_path, monkeypatch, capsys):
    results = tmp_path / "results.jsonl"
    results.write_text("".join(json.dumps(r) + "\n" for r in _sealed_records()), encoding="utf-8")
    assert an.main([str(results), "--resamples", "200"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["seal_check"]["status"] == "MATCH"
    assert report["structural_checks"]["instance_sha256_mismatch"] == []
    changed = run.sealed_file_hashes()
    changed["scripts/run_380_synthetic_on_time.py"] = "0" * 64
    monkeypatch.setattr(an, "sealed_file_hashes", lambda: changed)
    assert an.main([str(results), "--resamples", "200"]) == 2
    assert "SEAL_CHECK_FAILED" in capsys.readouterr().err


def test_bench_lock_held_detects_a_lock_taken_by_another_descriptor(tmp_path):
    import fcntl
    import os

    lock = tmp_path / "bench.lock"
    assert run.bench_lock_held(lock) is False  # missing file: not held
    lock.write_text("")
    assert run.bench_lock_held(lock) is False
    fd = os.open(str(lock), os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        assert run.bench_lock_held(lock) is True
    finally:
        os.close(fd)
    assert run.bench_lock_held(lock) is False
