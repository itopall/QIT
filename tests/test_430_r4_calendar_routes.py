"""#430 R4 (calendar and route benchmark): generator, runner and analysis.

Protocol: docs/reports/430_R4_CALENDAR_ROUTE_BENCHMARK_PROTOCOL.md. The campaign is not run here
and no evaluation instance (seeds 31..40) is solved; the runner uses an injected executor. The
generator is exercised on development seeds only. The real-solver preflight runs only when this
tree's dispatching rules schedule routes (the #430 calendar route PR).
"""

from __future__ import annotations

import json

import pytest

import scripts.analyze_430_r4_calendar_routes as an4
import scripts.gen_380_synthetic_instances as gen1
import scripts.gen_430_r4_instances as gen4
import scripts.run_430_r4_calendar_routes as run4
from qit_solver.cp_sat import is_ortools_available
from qit_solver.scheduling import parse_scheduling_dict

APPLIED = {"status": "APPLIED", "rule": "SPT", "objective_value": 3, "hinted_variables": 50, "model_variables": 50}
DEV = gen4.DEVELOPMENT_SEEDS[0]


def _rules_dispatch_routes() -> bool:
    problem = parse_scheduling_dict(gen4.generate_instance(6, 2, False, 2, False, DEV))
    return run4.run_arm(problem, "SPT", 1.0).get("route_level") == "operation"


# --- Pre-registered design ------------------------------------------------------------------------


def test_evaluation_seeds_are_new_and_the_grid_is_480_instances():
    assert gen4.EVALUATION_SEEDS == tuple(range(31, 41))
    used_before = set(range(1, 31)) | set(gen1.DEVELOPMENT_SEEDS)  # R1, R2, R3 and their development seeds
    assert not set(gen4.EVALUATION_SEEDS) & used_before
    assert not set(gen4.DEVELOPMENT_SEEDS) & (used_before | set(gen4.EVALUATION_SEEDS))
    specs = list(gen4.iter_specs())
    assert len(specs) == 480 and len({s["cell"] for s in specs}) == 48
    assert len({s["instance_id"] for s in specs}) == 480


def test_runner_constants():
    assert run4.ARMS == ("EDD", "SPT", "CP_SAT")
    assert run4.CP_SAT_TIME_LIMIT == 10.0
    assert run4.CP_SAT_WORKERS == 2
    assert run4.RLIMIT_AS_BYTES == 1024 * 1024 * 1024
    assert run4.OBJECTIVE == "min_tardy_jobs"


# --- Generator (development seeds only) ----------------------------------------------------------


def test_generator_is_deterministic_and_variants_share_their_base_jobs():
    a = gen4.generate_instance(20, 3, True, 2, True, DEV)
    assert a == gen4.generate_instance(20, 3, True, 2, True, DEV)
    variants = [gen4.generate_instance(20, 3, True, r, c, DEV) for r in (1, 2) for c in (False, True)]
    assert len({json.dumps(v["due_dates"], sort_keys=True) for v in variants}) == 1
    assert len({gen4.instance_sha256(v) for v in variants}) == 4


@pytest.mark.parametrize("setup", [False, True])
@pytest.mark.parametrize("calendar", [False, True])
def test_two_stage_routes_are_valid_problems(setup, calendar):
    data = gen4.generate_instance(12, 3, setup, 2, calendar, DEV)
    p = parse_scheduling_dict(data)
    ops = p.get_operations()
    assert p.has_multi_operations() and len(ops) == 24
    for op in ops:
        assert list(op.predecessors) == ([] if op.operation_id.endswith("-1") else [op.operation_id[:-2] + "-1"])
        assert all(t >= 1 for t in op.processing_times.values())
    if setup:
        assert set(data["setup_families"]) == {op.operation_id for op in ops}


def test_calendar_breaks_lie_inside_the_horizon_and_windows_hold_the_longest_operation():
    data = gen4.generate_instance(50, 6, True, 1, True, DEV)
    horizon = data["horizon"]
    assert horizon % gen4.MAINTENANCE_PERIOD == 0
    longest = max(max(t.values()) for t in data["processing_times"].values())
    largest_setup = max(max(row.values()) for row in data["setup_times"].values())
    assert longest + largest_setup <= gen4.MAINTENANCE_PERIOD - gen4.MAINTENANCE_LENGTH
    for cal in data["machine_calendars"].values():
        assert cal["available"] == [[0, horizon]]
        assert all(0 <= a < b <= horizon and b - a == gen4.MAINTENANCE_LENGTH for a, b in cal["maintenance"])
    parse_scheduling_dict(data)


# --- Runner ---------------------------------------------------------------------------------------


def _spec(k=31, cell="c1"):
    return {"n": 10, "m": 2, "setup": True, "route": 2, "calendar": True, "seed": k, "cell": cell,
            "instance_id": f"{cell}|seed={k}"}


def _arm(arm, tardy, status="OK", **extra):
    out = {"arm": arm, "status": status, "error": None if status == "OK" else "X", "seconds": 0.01}
    if status == "OK":
        out["tardy_jobs_count"] = tardy
    out.update(extra)
    return out


def _worker(lines, returncode=0, timed_out=False):
    return {"lines": [{"instance_sha256": "abc"}] + lines, "returncode": returncode, "timed_out": timed_out,
            "stderr_tail": ""}


def test_an_arm_the_worker_never_reported_is_failed():
    record = run4.build_record(_spec(), _worker([_arm("EDD", 3), _arm("SPT", 4)], returncode=-6), 10.0)
    assert record["arms"]["CP_SAT"] == {"arm": "CP_SAT", "status": "FAILED", "error": "WORKER_EXIT_-6", "seconds": None}
    assert record["arms"]["EDD"]["tardy_jobs_count"] == 3
    assert record["rlimit_as_bytes"] == run4.RLIMIT_AS_BYTES and record["run"] == "R4"


def test_campaign_appends_and_resumes(tmp_path):
    out = tmp_path / "r.jsonl"
    calls = []

    def executor(spec, limit):
        calls.append(spec["instance_id"])
        return _worker([_arm("EDD", 3), _arm("SPT", 2), _arm("CP_SAT", 1, warm_start=APPLIED)])

    specs = [_spec(31), _spec(32)]
    assert run4.run_campaign(specs, out, executor=executor, log=lambda s: None) == {"skipped_already_done": 0, "run": 2}
    assert run4.run_campaign(specs + [_spec(33)], out, executor=executor, log=lambda s: None) == {
        "skipped_already_done": 2, "run": 1}
    assert calls == ["c1|seed=31", "c1|seed=32", "c1|seed=33"]
    assert len(out.read_text().splitlines()) == 3


def test_preflight_check_rejects_rules_that_do_not_dispatch_routes():
    ok_rule = {"arm": "EDD", "status": "OK", "route_level": "operation"}
    warm = {"arm": "CP_SAT", "status": "OK", "warm_start": APPLIED}
    run4.check_preflight_arms(ok_rule, dict(ok_rule, arm="SPT"), warm)
    with pytest.raises(run4.PreflightError, match="operation level"):
        run4.check_preflight_arms({"arm": "EDD", "status": "FAILED", "error": "UNSUPPORTED_MULTI_OPERATION"},
                                  dict(ok_rule, arm="SPT"), warm)
    with pytest.raises(run4.PreflightError, match="incomplete"):
        run4.check_preflight_arms(ok_rule, dict(ok_rule, arm="SPT"),
                                  dict(warm, warm_start=dict(APPLIED, hinted_variables=49)))


@pytest.mark.skipif(not is_ortools_available() or not _rules_dispatch_routes(),
                    reason="needs OR-Tools and the #430 calendar route solver")
def test_preflight_passes_on_the_real_solver():
    run4.preflight()


# --- Analysis -------------------------------------------------------------------------------------


def _record(k, edd, spt, cp, cp_status="OK", warm=APPLIED, route=2, calendar=True):
    arms = {"EDD": _arm("EDD", edd, "OK" if edd is not None else "FAILED"),
            "SPT": _arm("SPT", spt, "OK" if spt is not None else "FAILED"),
            "CP_SAT": _arm("CP_SAT", cp, cp_status, warm_start=warm, solver_status="FEASIBLE")}
    return {"instance_id": f"c|seed={k}", "cell": f"c{route}{int(calendar)}", "n": 10, "route": route,
            "calendar": calendar, "arms": arms}


def test_criterion_check_cases():
    assert an4.criterion_check(_record(1, 3, 2, 2)) == ("MET", None)
    assert an4.criterion_check(_record(1, 3, 2, 3))[0] == "VIOLATION"
    assert an4.criterion_check(_record(1, 3, 2, None, cp_status="FAILED"))[0] == "VIOLATION"
    assert an4.criterion_check(_record(1, 3, 2, 1, warm={"status": "NOT_APPLIED", "reason": "PLAN_OUTSIDE_MODEL"}))[0] == "VIOLATION"
    assert an4.criterion_check(_record(1, 3, 2, 1, warm=dict(APPLIED, hinted_variables=1)))[0] == "VIOLATION"
    assert an4.criterion_check(_record(1, None, 2, 1))[0] == "EXCLUDED"


def test_verdicts():
    met = [_record(k, 3, 2, 1 + (k % 2), route=1 + k % 2, calendar=bool(k % 3)) for k in range(200)]
    result = an4.analyze(met, resamples=200)
    assert result["h1"]["verdict"] == "SUPPORTED" and result["h1"]["met"] == 200
    fallback = an4.analyze([_record(1, 3, 2, 2)] + [dict(_record(2, 3, 2, 2))], resamples=20)
    assert fallback["descriptive_overall"]["cp_sat_solution_source_counts"] == {"NONE": 2}
    assert set(result["descriptive_by_route_calendar"]) == {"route=1|cal=0", "route=1|cal=1", "route=2|cal=0", "route=2|cal=1"}
    assert an4.analyze(met + [_record(999, 3, 2, 4)], resamples=50)["h1"]["verdict"] == "NOT_SUPPORTED"
    excluded = [_record(1000 + k, None, 2, 1) for k in range(3)]
    assert an4.analyze(met + excluded, resamples=50)["h1"]["verdict"] == "INCONCLUSIVE"
    assert an4.analyze([], resamples=10)["h1"]["verdict"] == "INCONCLUSIVE"


def test_a_warm_start_fallback_is_not_a_violation_and_is_counted():
    record = _record(1, 3, 2, 2)
    record["arms"]["CP_SAT"]["solution_source"] = "WARM_START_PLAN"
    assert an4.criterion_check(record) == ("MET", None)
    counts = an4.analyze([record], resamples=20)["descriptive_overall"]["cp_sat_solution_source_counts"]
    assert counts == {"WARM_START_PLAN": 1}


def test_size_guard_fallbacks_report_estimate_to_budget():
    guarded = _record(1, 3, 2, 2)
    guarded["arms"]["CP_SAT"].update({
        "solution_source": "WARM_START_PLAN", "warm_start_fallback_reason": "MODEL_SIZE_LIMIT",
        "model_size_check": {"estimated_peak_address_space_mib": 1044.0, "budget_mib": 870.4,
                             "address_space_limit_mib": 1024.0, "exceeds": True}})
    searched = _record(1, 3, 2, 2)
    summary = an4.analyze([guarded, searched], resamples=20)["descriptive_overall"]
    guard = summary["model_size_limit_estimate_to_budget"]
    assert guard["instances"] == 1 and guard["with_size_check"] == 1
    assert guard["min"] == guard["max"] == guard["median"] == pytest.approx(1044.0 / 870.4)


def test_solver_identity_check():
    same = {name: "a" for name in run4.SOLVER_FILES}
    run4.check_solver_identity(same, dict(same), clean=True)
    with pytest.raises(run4.PreflightError, match="clean tree"):
        run4.check_solver_identity(same, dict(same), clean=False)
    other = dict(same, **{run4.SOLVER_FILES[0]: "b"})
    with pytest.raises(run4.PreflightError, match="differ from the declared solver commit"):
        run4.check_solver_identity(same, other, clean=True)


def test_evaluation_run_requires_the_solver_commit(tmp_path):
    with pytest.raises(SystemExit):
        run4.main(["--out", str(tmp_path / "r.jsonl")])


def test_solver_hashes_at_head_match_a_clean_checkout():
    head = run4.solver_file_hashes_at("HEAD")
    assert set(head) == set(run4.SOLVER_FILES)
    if run4.tracked_tree_clean():
        assert head == run4.solver_file_hashes()
