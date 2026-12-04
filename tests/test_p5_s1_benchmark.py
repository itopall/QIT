"""P5/S1 (Issue #166): alt-süreç benchmark modülü hedefli testleri."""
import csv
import json
import sys

import pytest

from qit_solver import p5_benchmark as pb
from qit_solver.scale_benchmark import ScaleInstanceConfig, build_default_benchmark_matrix


def _cfg(tier="small", **kw):
    base = dict(instance_id="t_small", scale_tier=tier, num_jobs=4, num_machines=2,
                objective="makespan", features=["basic"], seed=42)
    base.update(kw)
    return ScaleInstanceConfig(**base)


def test_percentile_and_stats_small_sample():
    assert pb.percentile_nearest_rank([1, 2, 3, 4, 5], 95) == 5
    assert pb.percentile_nearest_rank([7], 95) == 7
    st = pb._stats([1.0, 2.0, 3.0])
    assert st["median"] == 2.0 and st["p95"] == 3.0 and st["small_sample"] is True
    assert pb._stats([])["median"] == pb.NOT_MEASURED


def test_smoke_matrix_scope():
    m = pb.build_smoke_matrix()
    assert {c.scale_tier for c in m} == {"small", "medium"}
    assert {c.seed for c in m} == {42, 101, 20261104}
    assert pb.SMOKE_REPETITIONS == 2 and pb.SMOKE_BUDGET_SECONDS == 0.5


def test_support_checks():
    from qit_solver.model import parse_problem_dict
    from qit_solver.scale_benchmark import generate_scale_problem_dict
    by_id = {c.instance_id: c for c in build_default_benchmark_matrix((42,))}
    prob = lambda i: parse_problem_dict(generate_scale_problem_dict(by_id[i]))
    small, medium = by_id["small_makespan_basic_s42"], by_id["medium_makespan_heterogeneous_s42"]
    assert pb.check_solver_support(pb.SOLVER_EXACT, prob(small.instance_id), "makespan") is None
    assert pb.check_solver_support(pb.SOLVER_EXACT, prob(medium.instance_id), "makespan")
    assert pb.check_solver_support(pb.SOLVER_HEURISTIC, prob(small.instance_id), "min_weighted_tardiness")
    assert pb.check_solver_support(pb.SOLVER_HEURISTIC, prob("small_makespan_setup_times_s42"), "makespan")
    assert pb.check_solver_support(pb.SOLVER_EXACT, prob("small_multi_op_routing_s42"), "makespan")
    assert pb.check_solver_support(pb.SOLVER_CP_SAT, prob(medium.instance_id), "makespan") is None


def test_isolated_real_run_cp_sat_has_per_child_metrics():
    res = pb.run_p5_benchmark(matrix=[_cfg()], solvers=[pb.SOLVER_CP_SAT], repetitions=1)
    r = res["results"][0]
    assert r["status"] == "OPTIMAL" and r["optimality_evidence"] == "PROVEN_MODEL_OPTIMUM"
    assert r["validation_status"] == "VALID" and r["error_class"] == "NONE"
    assert isinstance(r["peak_rss_mb"], float) and r["peak_rss_mb"] > 5
    assert r["memory_scope"] == "CHILD_PROCESS_VMHWM"
    for k in ("wall_seconds", "solve_seconds", "cpu_user_seconds", "cpu_system_seconds", "objective"):
        assert isinstance(r[k], (int, float)), k


def test_child_rss_is_not_parent_cumulative():
    # Ebeveyn büyük bellek ayırsa bile çocuk RSS'i etkilenmez.
    ballast = bytearray(300 * 1024 * 1024)
    ballast[::4096] = b"x" * len(ballast[::4096])
    res = pb.run_p5_benchmark(matrix=[_cfg()], solvers=[pb.SOLVER_EXACT], repetitions=1)
    assert res["results"][0]["peak_rss_mb"] < 200
    assert res["results"][0]["memory_scope"] == "CHILD_PROCESS_VMHWM"
    del ballast


def test_exact_labeled_separately_and_heuristic_never_optimal():
    res = pb.run_p5_benchmark(matrix=[_cfg()], solvers=[pb.SOLVER_EXACT, pb.SOLVER_HEURISTIC], repetitions=1)
    by = {r["solver"]: r for r in res["results"]}  # sıra karıştırıldığı için çözücüye göre
    ex, he = by[pb.SOLVER_EXACT], by[pb.SOLVER_HEURISTIC]
    assert ex["optimality_evidence"] == "EXHAUSTIVE_REFERENCE_OPTIMUM"
    assert he["status"] == "FEASIBLE" and he["optimality_evidence"] == "NOT_PROVEN"
    assert he["best_bound"] == pb.NOT_MEASURED


def test_not_supported_not_executed():
    cfg = _cfg(tier="medium", instance_id="t_med", num_jobs=15, num_machines=3)
    res = pb.run_p5_benchmark(matrix=[cfg], solvers=[pb.SOLVER_EXACT], repetitions=2,
                              worker_cmd=[sys.executable, "-c", "raise SystemExit(9)"])
    for r in res["results"]:
        assert r["status"] == pb.NOT_SUPPORTED and r["objective"] == pb.NOT_SUPPORTED
        assert r["wall_seconds"] == pb.NOT_MEASURED and r["notes"]
    assert res["summary"]["groups"][0]["executed_runs"] == 0


@pytest.mark.parametrize("code,expected,deadline", [
    ("import os; os._exit(3)", pb.ERROR_CRASH, 10.0),
    # apport çekirdek dökümü ~1 s sürebildiğinden SEGV için geniş süre
    ("import os, signal; os.kill(os.getpid(), signal.SIGSEGV)", pb.ERROR_CRASH, 10.0),
    ("raise MemoryError('x')", pb.ERROR_OOM, 10.0),
    ("import time; time.sleep(30)", pb.ERROR_TIMEOUT, 1.0),
])
def test_error_classification(code, expected, deadline):
    raw = pb.run_isolated({"x": 1}, deadline_seconds=deadline, worker_cmd=[sys.executable, "-c", code])
    rec = pb.build_record(_cfg(), pb.SOLVER_CP_SAT, 1, 0.5, raw)
    assert rec.error_class == expected
    assert rec.status == "ERROR"
    if expected == pb.ERROR_TIMEOUT:
        assert raw["timed_out"] and raw["wall"] < 5


def test_input_rejected_and_validation_mismatch_payloads():
    raw = {"wall": 0.1, "cpu_user": 0.1, "cpu_system": 0.0, "max_rss_mb": 30.0, "exit_code": 0, "signal": None,
           "timed_out": False, "stderr_tail": "",
           "payload": {"status": "VALIDATION_ERROR", "error_class": "INPUT_REJECTED", "error_message": "bad"}}
    rec = pb.build_record(_cfg(), pb.SOLVER_CP_SAT, 1, 0.5, raw)
    assert rec.error_class == "INPUT_REJECTED" and rec.objective == pb.NOT_MEASURED
    assert rec.optimality_evidence == pb.NOT_MEASURED


def test_feasible_never_proven_optimal():
    res = pb.run_p5_benchmark(matrix=[_cfg(tier="medium", instance_id="t_med", num_jobs=40, num_machines=4)],
                              solvers=[pb.SOLVER_CP_SAT], repetitions=1)
    for r in res["results"]:
        if r["status"] == "FEASIBLE":
            assert r["optimality_evidence"] == "NOT_PROVEN"


def test_repeatability_detects_difference():
    def rec(rep, obj):
        return pb.build_unsupported_record(_cfg(), "s", rep, 0.5, "x").__class__(
            **{**pb.build_unsupported_record(_cfg(), "s", rep, 0.5, "x").to_dict(), "status": "FEASIBLE", "objective": obj})
    out = pb.repeatability([rec(1, 10.0), rec(2, 10.0)])
    assert out["pairs_compared"] == 1 and out["identical_status_and_objective"] == 1
    out = pb.repeatability([rec(1, 10.0), rec(2, 11.0)])
    assert len(out["differing"]) == 1


def test_export_schema_json_csv_md(tmp_path):
    res = pb.run_p5_benchmark(matrix=[_cfg()], solvers=[pb.SOLVER_CP_SAT, pb.SOLVER_EXACT], repetitions=2)
    pb.export_json(res, tmp_path / "r.json")
    pb.export_csv(res["results"], tmp_path / "r.csv")
    data = json.loads((tmp_path / "r.json").read_text())
    assert data["metadata"]["schema_version"] == pb.SCHEMA_VERSION
    rows = list(csv.DictReader((tmp_path / "r.csv").open()))
    assert len(rows) == len(data["results"]) == 4
    assert tuple(rows[0].keys()) == pb.CSV_COLUMNS
    for r in data["results"]:
        assert set(r) >= set(pb.CSV_COLUMNS)
    md = pb.generate_markdown_report(res)
    assert "small_sample" in md and "maksimuma eşit" in md and "P5/S2" in md


def test_csv_formula_injection_guard(tmp_path):
    rec = pb.build_unsupported_record(_cfg(), "s", 1, 0.5, "=HYPERLINK(1)").to_dict()
    pb.export_csv([rec], tmp_path / "x.csv")
    assert "'=HYPERLINK" in (tmp_path / "x.csv").read_text()


def test_protected_files_untouched():
    import hashlib, subprocess
    root = pb._repo_root()
    # qit_solver/scheduling.py was guarded only for the P5/S1 PR scope (#166); it is the production solver
    # and #380 adds the min_tardy_jobs objective there. The H4.2 harness and protocol stay untouchable.
    diff = subprocess.run(["git", "diff", "--name-only", "origin/main", "--", "experiments/m3",
                           "docs/m3/TRACK4_COMPARISON_PROTOCOL.md",
                           "qit_solver/scale_benchmark.py"], cwd=root, capture_output=True, text=True)
    if diff.returncode == 0:
        assert diff.stdout.strip() == ""


def test_fallback_rss_scope_labeled_when_child_cannot_report():
    raw = pb.run_isolated({}, 10.0, [sys.executable, "-c", "import os; os._exit(3)"])
    rec = pb.build_record(_cfg(), pb.SOLVER_CP_SAT, 1, 0.5, raw)
    assert rec.memory_scope == "CHILD_RU_MAXRSS_UPPER_BOUND_MAY_INCLUDE_PARENT"


def test_returncode_matches_wait4_status():
    raw = pb.run_isolated({}, 10.0, [sys.executable, "-c", "import os; os._exit(3)"])
    assert raw["returncode"] == 3 and raw["exit_code"] == 3 and raw["signal"] is None
    raw = pb.run_isolated({}, 10.0, [sys.executable, "-c", "pass"])
    assert raw["returncode"] == 0
    raw = pb.run_isolated({}, 10.0, [sys.executable, "-c", "import os, signal; os.kill(os.getpid(), signal.SIGKILL)"])
    assert raw["returncode"] == -9 and raw["signal"] == 9
    raw = pb.run_isolated({}, 0.5, [sys.executable, "-c", "import time; time.sleep(30)"])
    assert raw["timed_out"] and raw["returncode"] == -9


def test_execution_plan_seeded_shuffle_reproducible():
    cfgs = pb.build_smoke_matrix()
    ids = lambda plan: [(r, c.instance_id, s) for r, c, s in plan]
    a = pb.build_execution_plan(cfgs, pb.DEFAULT_SOLVERS, 2, 123)
    b = pb.build_execution_plan(cfgs, pb.DEFAULT_SOLVERS, 2, 123)
    c = pb.build_execution_plan(cfgs, pb.DEFAULT_SOLVERS, 2, 124)
    assert ids(a) == ids(b)            # aynı tohum → aynı sıra
    assert ids(a) != ids(c)            # farklı tohum → farklı sıra
    assert sorted(ids(a)) == sorted(ids(c)) and len(a) == len(cfgs) * 3 * 2  # aynı küme, tam kapsama
    natural = [(r, c.instance_id, s) for r in (1, 2) for c in cfgs for s in pb.DEFAULT_SOLVERS]
    assert ids(a) != natural           # gerçekten karıştırılmış


def test_run_records_execution_order_and_seed():
    cfgs = [_cfg(instance_id="a"), _cfg(instance_id="b", seed=101)]
    kw = dict(matrix=cfgs, solvers=[pb.SOLVER_EXACT], repetitions=2, order_seed=7)
    r1 = pb.run_p5_benchmark(**kw)
    r2 = pb.run_p5_benchmark(**kw)
    key = lambda res: [(r["run_id"], r["execution_order"]) for r in res["results"]]
    assert key(r1) == key(r2)
    assert [r["execution_order"] for r in r1["results"]] == [1, 2, 3, 4]
    assert r1["metadata"]["order_seed"] == 7 and r1["metadata"]["run_order"] == "SEEDED_SHUFFLE"
