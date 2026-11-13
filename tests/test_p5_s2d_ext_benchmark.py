"""P5/S2-d (Issue #166): quantum_local / adaptive_lns / lns_qaoa alt-süreç işçisi hedefli testleri."""
import csv
import dataclasses
import io
import json
import sys
from dataclasses import asdict

import pytest

from qit_solver import p5_benchmark as pb
from qit_solver import p5_ext_benchmark as ext
from qit_solver.model import parse_problem_dict
from qit_solver.scaling_generator import generate_scaling_instance


def _cfg(group="g", n=4, band="LOW", seed=42):
    return ext.ExtInstanceConfig(f"t_{group}_n{n}_{band.lower()}_s{seed}", group, n, band, seed)


def _prob(n, band, seed):
    return parse_problem_dict(generate_scaling_instance(n, band, seed, f"p{n}{band}{seed}"))


def _run(solver, cfg, rlimit=512, **extra):
    spec = {"config": asdict(cfg), "solver": solver, "budget_seconds": 0.5, "rlimit_as_mb": rlimit,
            "shots": ext.QUANTUM_SHOTS, "steps": extra.pop("steps", None)}
    spec.update(extra)
    raw = pb.run_isolated(spec, 60, worker_cmd=ext._worker_cmd(), env_overrides=ext.THREAD_ENV)
    return raw, ext.build_ext_record(cfg, solver, 1, 0.5, raw, rlimit_as_mb=rlimit)


# ---- uygunluk (ön kontrol) ------------------------------------------------------------

@pytest.mark.parametrize("solver,n,band,expected", [
    ("quantum_local", 4, "LOW", "SUPPORTED"),
    ("quantum_local", 10, "MED", "NOT_SUPPORTED"),      # 38 qubit > 16
    ("adaptive_lns", 10, "MED", "SUPPORTED"),
    ("adaptive_lns", 4, "LOW", "NOT_APPLICABLE"),       # n ≤ k
    ("lns_qaoa", 10, "MED", "SUPPORTED"),
    ("lns_qaoa", 4, "LOW", "NOT_APPLICABLE"),
    ("cp_sat", 10, "MED", "SUPPORTED"),
])
def test_preflight_decisions(solver, n, band, expected):
    assert ext.preflight(solver, _prob(n, band, 42))[0] == expected


def test_preflight_shot_limit_and_unknown_solver():
    p = _prob(10, "MED", 42)
    assert ext.preflight("lns_qaoa", p, 1024)[0] == "SUPPORTED"
    assert ext.preflight("lns_qaoa", p, 2048)[0] == "NOT_SUPPORTED"
    assert ext.preflight("nonexistent", p)[0] == "NOT_SUPPORTED"


def test_worst_case_neighborhood_uses_real_data_and_is_le_16_qubits():
    from qit_solver.p5_support import count_options
    p = _prob(10, "MED", 42)
    names = ext.worst_case_neighborhood(p)
    assert len(names) == 4 and set(names) <= set(p.tasks)
    assert count_options(p, names) == 16


def test_skipped_records_not_executed_and_not_measured():
    for dec in ("NOT_SUPPORTED", "NOT_APPLICABLE"):
        r = ext.build_ext_skipped_record(_cfg(), "adaptive_lns", 1, 0.5, dec, "neden")
        assert r.status == dec and r.objective == dec and r.support_decision == dec
        assert r.wall_seconds == pb.NOT_MEASURED and r.peak_rss_mb == pb.NOT_MEASURED and r.exit_code == pb.NOT_MEASURED
        assert r.budget_steps == 20 and r.budget_seconds == pb.NOT_APPLICABLE and r.budget_shots == pb.NOT_APPLICABLE
    with pytest.raises(ValueError):
        ext.build_ext_skipped_record(_cfg(), "adaptive_lns", 1, 0.5, "SUPPORTED", "x")


def test_worker_refuses_unsupported_even_if_parent_skipped(monkeypatch, capsys):
    from qit_solver import adapter as ad
    monkeypatch.setattr(ad.QuantumLocalAdapter, "solve", lambda *a, **k: pytest.fail("çalıştırılmamalıydı"))
    spec = {"config": asdict(_cfg(n=10, band="MED")), "solver": "quantum_local", "budget_seconds": 0.5, "rlimit_as_mb": None}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(spec)))
    assert ext._worker_main() == 0
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["status"] == "NOT_SUPPORTED" and out["preflight_refused"] is True
    rec = ext.build_ext_record(_cfg(n=10, band="MED"), "quantum_local", 1, 0.5, {"payload": out, "timed_out": False})
    assert rec.status == "NOT_SUPPORTED" and rec.wall_seconds == pb.NOT_MEASURED


def test_runner_records_skipped_without_spawning(monkeypatch):
    groups = {"gq": {"instances": [_cfg("gq", n=10, band="MED")], "solvers": ("quantum_local",)},
              "gl": {"instances": [_cfg("gl", n=4, band="LOW")], "solvers": ("adaptive_lns", "lns_qaoa")}}
    monkeypatch.setattr(pb, "run_isolated", lambda *a, **k: pytest.fail("alt-süreç başlatılmamalıydı"))
    res = ext.run_ext_benchmark(groups, repetitions=1)
    got = {(r["solver"], r["status"]) for r in res["results"]}
    assert got == {("quantum_local", "NOT_SUPPORTED"), ("adaptive_lns", "NOT_APPLICABLE"), ("lns_qaoa", "NOT_APPLICABLE")}
    assert all(g["executed_runs"] == 0 for g in res["summary"]["groups"])
    assert res["repeatability"]["pairs_compared"] == 0


# ---- gerçek alt-süreç duman (RLIMIT_AS 512 MiB) ---------------------------------------

@pytest.mark.parametrize("solver,cfg,steps,shots,sec", [
    ("quantum_local", _cfg("q", 4, "LOW", 42), "NOT_APPLICABLE", 1024, "NOT_APPLICABLE"),
    ("adaptive_lns", _cfg("l", 10, "MED", 42), 20, "NOT_APPLICABLE", "NOT_APPLICABLE"),
    ("lns_qaoa", _cfg("lq", 10, "MED", 42), 8, 1024, "NOT_APPLICABLE"),
])
def test_solver_smoke_under_512mib(solver, cfg, steps, shots, sec):
    raw, rec = _run(solver, cfg)
    assert rec.status == "FEASIBLE" and rec.validation_status == "VALID", rec.error_message
    assert rec.error_class == "NONE" and rec.exit_code == 0 and rec.optimality_evidence == "NOT_PROVEN"
    assert rec.budget_steps == steps and rec.budget_shots == shots and rec.budget_seconds == sec
    assert rec.rlimit_as_mb == 512 and rec.problem_family == "constrained_resource_allocation"
    assert isinstance(rec.objective, float) and rec.objective_name == "total_cost"
    assert rec.memory_scope == "CHILD_PROCESS_VMHWM" and isinstance(rec.peak_vm_mb, float) and rec.peak_vm_mb <= 512 + 1
    assert isinstance(rec.cpu_user_seconds, float) and isinstance(rec.solve_seconds, float)
    if solver != "quantum_local":
        assert rec.steps_executed == steps


def test_objective_not_below_cp_sat_reference_same_instance():
    cfg = _cfg("q", 4, "LOW", 42)
    _, q = _run("quantum_local", cfg)
    _, c = _run("cp_sat", cfg)
    assert c.status == "OPTIMAL" and q.objective >= c.objective - 1e-9


@pytest.mark.parametrize("solver,cfg", [("quantum_local", _cfg("q", 4, "LOW", 42)), ("adaptive_lns", _cfg("l", 10, "MED", 101))])
def test_reproducible_same_seed(solver, cfg):
    _, a = _run(solver, cfg)
    _, b = _run(solver, cfg)
    assert (a.status, a.objective) == (b.status, b.objective)


def test_input_rejected_for_uncalibratable_instance():
    _, rec = _run("quantum_local", _cfg("q", 4, "MED", 42))  # n=4/MED üretici kalibrasyon hatası
    assert rec.status == "VALIDATION_ERROR" and rec.error_class == "INPUT_REJECTED"


# ---- hata / timeout / bellek / doğrulama --------------------------------------------

def test_validation_mismatch_marks_error(monkeypatch, capsys):
    from qit_solver import validator as v
    real = v.validate_candidate_solution
    monkeypatch.setattr(v, "validate_candidate_solution",
                        lambda p, c: dataclasses.replace(real(p, c), validation_status="INVALID", error_messages=["zorla"]))
    spec = {"config": asdict(_cfg("q", 4, "LOW", 42)), "solver": "quantum_local", "budget_seconds": 0.5, "rlimit_as_mb": None}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(spec)))
    ext._worker_main()
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["status"] == "VALIDATION_ERROR" and out["error_class"] == "VALIDATION_MISMATCH"
    assert out["optimality_evidence"] == "NOT_PROVEN"


def test_lns_result_is_independently_revalidated(monkeypatch, capsys):
    """LNS son atamasındaki amaç yalnız bağımsız doğrulayıcının yeniden hesabıdır (çözücü raporu değil)."""
    from qit_solver import decomposition as d
    real = d.run_adaptive_decomposition_harness

    def lying(*a, **k):
        r = real(*a, **k)
        return dataclasses.replace(r, final_objective=r.final_objective - 5.0)

    monkeypatch.setattr(d, "run_adaptive_decomposition_harness", lying)
    spec = {"config": asdict(_cfg("l", 10, "MED", 42)), "solver": "adaptive_lns", "budget_seconds": 0.5, "rlimit_as_mb": None, "steps": 3}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(spec)))
    ext._worker_main()
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["status"] == "VALIDATION_ERROR" and out["error_class"] == "VALIDATION_MISMATCH"
    assert out["objective"] != out["solver_reported_objective"]


def test_timeout_kills_child_and_classifies():
    raw = pb.run_isolated({}, 0.3, worker_cmd=[sys.executable, "-c", "import time; time.sleep(30)"])
    rec = ext.build_ext_record(_cfg(), "quantum_local", 1, 0.5, raw)
    assert rec.status == "ERROR" and rec.error_class == "TIMEOUT"


def test_crash_exit_code_preserved():
    raw = pb.run_isolated({}, 20, worker_cmd=[sys.executable, "-c", "import sys; sys.exit(3)"])
    rec = ext.build_ext_record(_cfg(), "adaptive_lns", 1, 0.5, raw)
    assert rec.error_class == "CRASH" and rec.exit_code == 3


def test_tiny_rlimit_yields_oom_or_crash_not_success():
    raw, rec = _run("lns_qaoa", _cfg("lq", 10, "MED", 42), rlimit=40)
    assert rec.status == "ERROR" and rec.error_class in ("OOM", "CRASH"), (rec.status, rec.error_class)
    assert rec.objective == pb.NOT_MEASURED and rec.exit_code != pb.NOT_MEASURED


def test_env_overrides_reach_child():
    code = "import os,json;print(json.dumps({'status':'ERROR','m':os.environ.get('OPENBLAS_NUM_THREADS')+os.environ.get('OMP_NUM_THREADS')}))"
    raw = pb.run_isolated({}, 20, worker_cmd=[sys.executable, "-c", code], env_overrides=ext.THREAD_ENV)
    assert raw["payload"]["m"] == "11"


def test_clamp_timeout():
    assert ext.clamp_timeout(30) == (30.0, None)
    v, w = ext.clamp_timeout(500)
    assert v == 120.0 and w
    for bad in (0, -1, True, "5"):
        with pytest.raises(ValueError):
            ext.clamp_timeout(bad)
    assert ext.DEFAULT_TIMEOUT_SECONDS == 30.0 and ext.DEFAULT_RLIMIT_AS_MB == 512


def test_rlimit_failure_is_reported(monkeypatch):
    assert ext._apply_rlimit(None) is None
    for bad in (-5, 0, True, "512"):
        assert ext._apply_rlimit(bad) is not None  # geçersiz limit uygulanmaz → hata metni
    for bad in (float("nan"), float("inf")):
        assert ext.validate_rlimit_request(bad) is not None


def _poison_solvers(monkeypatch):
    from qit_solver import adapter as ad
    monkeypatch.setattr(ad.QuantumLocalAdapter, "solve", lambda *a, **k: pytest.fail("çözücü başlatılmamalıydı"))
    monkeypatch.setattr(ext, "_solve", lambda *a, **k: pytest.fail("çözücü başlatılmamalıydı"))


@pytest.mark.parametrize("failure", ["oserror", "valueerror", "mismatch"])
def test_worker_fail_closed_when_rlimit_cannot_be_applied(monkeypatch, capsys, failure):
    import resource
    _poison_solvers(monkeypatch)
    if failure == "oserror":
        monkeypatch.setattr(resource, "setrlimit", lambda *a: (_ for _ in ()).throw(OSError("izin yok")))
    elif failure == "valueerror":
        monkeypatch.setattr(resource, "setrlimit", lambda *a: (_ for _ in ()).throw(ValueError("hard limit aşıldı")))
    else:  # setrlimit sessizce başarılı ama getrlimit farklı → doğrulama başarısız
        monkeypatch.setattr(resource, "setrlimit", lambda *a: None)
        monkeypatch.setattr(resource, "getrlimit", lambda *a: (resource.RLIM_INFINITY, resource.RLIM_INFINITY))
    cfg = _cfg("q", 4, "LOW", 42)
    spec = {"config": asdict(cfg), "solver": "quantum_local", "budget_seconds": 0.5, "rlimit_as_mb": 512}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(spec)))
    assert ext._worker_main() == 0
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["status"] == "ERROR" and out["error_class"] == "RLIMIT_UNAPPLIED"
    assert out["rlimit_applied_mb"] is None and out["rlimit_error"]
    assert "objective" not in out and "steps_executed" not in out
    raw = {"payload": out, "timed_out": False, "wall": 0.01, "cpu_user": 0.0, "cpu_system": 0.0, "max_rss_mb": None,
           "exit_code": 0, "signal": None, "stderr_tail": ""}
    rec = ext.build_ext_record(cfg, "quantum_local", 1, 0.5, raw, rlimit_as_mb=512)
    assert rec.status == "ERROR" and rec.error_class == "RLIMIT_UNAPPLIED"
    assert rec.objective == pb.NOT_MEASURED and rec.rlimit_as_mb == "NOT_APPLIED"
    assert "RLIMIT_AS UYGULANAMADI" in rec.notes


@pytest.mark.parametrize("bad", [-1, 0, True, "512", float("nan"), float("inf")])
def test_runner_does_not_spawn_when_rlimit_request_invalid(monkeypatch, bad):
    monkeypatch.setattr(pb, "run_isolated", lambda *a, **k: pytest.fail("alt-süreç başlatılmamalıydı"))
    groups = {"gq": {"instances": [_cfg("gq", 4, "LOW", 42)], "solvers": ("quantum_local",)}}
    res = ext.run_ext_benchmark(groups, repetitions=1, rlimit_as_mb=bad)
    recs = res["results"]
    assert len(recs) == 1 and recs[0]["status"] == "ERROR" and recs[0]["error_class"] == "RLIMIT_UNAPPLIED"
    assert recs[0]["objective"] == pb.NOT_MEASURED and recs[0]["rlimit_as_mb"] == "NOT_APPLIED"
    assert "RLIMIT_AS UYGULANAMADI" in recs[0]["notes"]


def test_rlimit_success_applied_and_verified_in_real_child():
    code = ("import json,resource; from qit_solver import p5_ext_benchmark as e; "
            "err=e._apply_rlimit(300); s,h=resource.getrlimit(resource.RLIMIT_AS); "
            "print(json.dumps({'status':'ERROR','err':err,'soft':s,'hard':h}))")
    raw = pb.run_isolated({}, 30, worker_cmd=[sys.executable, "-c", code], env_overrides=ext.THREAD_ENV)
    assert raw["payload"]["err"] is None
    assert raw["payload"]["soft"] == raw["payload"]["hard"] == 300 * 1024 * 1024


def test_rlimit_success_recorded_in_real_run():
    raw, rec = _run("quantum_local", _cfg("q", 4, "LOW", 42), rlimit=512)
    assert raw["payload"]["rlimit_applied_mb"] == 512 and "rlimit_error" not in raw["payload"]
    assert rec.rlimit_as_mb == 512 and rec.status in ("FEASIBLE", "OPTIMAL") and rec.error_class == "NONE"


def test_skip_records_reporting_not_in_stats(monkeypatch):
    groups = {"gq": {"instances": [_cfg("gq", n=10, band="MED")], "solvers": ("quantum_local",)},
              "gl": {"instances": [_cfg("gl", n=4, band="LOW")], "solvers": ("adaptive_lns",)}}
    monkeypatch.setattr(pb, "run_isolated", lambda *a, **k: pytest.fail("alt-süreç başlatılmamalıydı"))
    res = ext.run_ext_benchmark(groups, repetitions=2)
    assert len(res["results"]) == 4
    for r in res["results"]:
        assert r["status"] in ("NOT_SUPPORTED", "NOT_APPLICABLE") and r["support_decision"] == r["status"]
        assert r["wall_seconds"] == pb.NOT_MEASURED and r["peak_rss_mb"] == pb.NOT_MEASURED
        assert r["exit_code"] == pb.NOT_MEASURED and r["rlimit_as_mb"] == pb.NOT_APPLICABLE
    assert all(g["executed_runs"] == 0 for g in res["summary"]["groups"])
    assert res["repeatability"]["pairs_compared"] == 0
    md = ext.generate_markdown_report(res)
    assert "| gq | quantum_local | 0 | 2 | 0 |" in md       # koşu=0, NOT_SUPPORTED=2, NOT_APPLICABLE=0
    assert "| gl | adaptive_lns | 0 | 0 | 2 |" in md       # koşu=0, NOT_SUPPORTED=0, NOT_APPLICABLE=2
    assert "| NOT_SUPPORTED | NOT_SUPPORTED |" in md and "| NOT_APPLICABLE | NOT_APPLICABLE |" in md


# ---- özet / referans / rapor ----------------------------------------------------------

def _rec(solver, inst, status, obj, tier="g", **kw):
    r = pb.build_unsupported_record(_cfg(tier), solver, 1, 0.5, "x")
    r = pb.to_s2_record(r, problem_family="constrained_resource_allocation", objective_name="total_cost")
    d = r.to_dict()
    d.update(instance_id=inst, run_id=f"{inst}|{solver}|r1", status=status, objective=obj, validation_status="VALID", scale_tier=tier, **kw)
    return ext.RunRecordS2d(**d)


def test_reference_only_same_instance():
    recs = [_rec("cp_sat", "A", "OPTIMAL", 10.0), _rec("quantum_local", "A", "FEASIBLE", 14.0),
            _rec("quantum_local", "B", "FEASIBLE", 7.0)]  # B için CP-SAT yok → fark ölçülemez
    ref = ext.reference_comparison_ext(recs)
    by = {(r["solver"], r["run_id"].split("|")[0]): r["objective_minus_reference"] for r in ref["rows"]}
    assert by[("quantum_local", "A")] == 4.0 and by[("quantum_local", "B")] == pb.NOT_MEASURED
    assert ref["optimal_claim_mismatches"] == []


def test_summary_excludes_skipped_and_feasible_not_optimal():
    recs = [_rec("adaptive_lns", "A", "FEASIBLE", 3.0, tier="lns"), _rec("adaptive_lns", "B", "NOT_APPLICABLE", "NOT_APPLICABLE", tier="lns"),
            _rec("quantum_local", "C", "NOT_SUPPORTED", "NOT_SUPPORTED", tier="q")]
    s = ext.summarize_ext(recs)
    g = {(x["solver"], x["scale_tier"]): x for x in s["groups"]}
    assert g[("adaptive_lns", "lns")]["executed_runs"] == 1 and g[("adaptive_lns", "lns")]["not_applicable"] == 1
    assert g[("quantum_local", "q")]["executed_runs"] == 0 and g[("quantum_local", "q")]["not_supported"] == 1
    assert "OPTIMAL" not in g[("adaptive_lns", "lns")]["status_counts"]


def test_groups_are_separate_with_expected_sizes():
    g = ext.build_smoke_groups()
    assert {c.num_tasks for c in g[ext.GROUP_QUANTUM]["instances"]} == {4}
    assert {c.num_tasks for c in g[ext.GROUP_LNS]["instances"]} == {10}
    assert {c.num_tasks for c in g[ext.GROUP_LNS_QAOA]["instances"]} == {10}
    ids = [c.instance_id for v in g.values() for c in v["instances"]]
    assert len(ids) == len(set(ids))
    assert "lns_qaoa" in g[ext.GROUP_LNS_QAOA]["solvers"] and "quantum_local" not in g[ext.GROUP_LNS]["solvers"]


def test_exports_and_s1_s2_compat(tmp_path):
    cfgs = [_cfg("q", 4, "LOW", 42)]
    groups = {"q": {"instances": cfgs, "solvers": ("cp_sat", "quantum_local", "adaptive_lns")}}
    res = ext.run_ext_benchmark(groups, repetitions=2)
    recs = res["results"]
    assert len(recs) == 6 and {r["status"] for r in recs if r["solver"] == "adaptive_lns"} == {"NOT_APPLICABLE"}
    q = [r for r in recs if r["solver"] == "quantum_local"]
    assert all(r["status"] == "FEASIBLE" for r in q) and len({r["objective"] for r in q}) == 1
    assert res["repeatability"]["pairs_compared"] == 2 and not res["repeatability"]["differing"]
    ext.export_json(res, tmp_path / "r.json")
    ext.export_csv(recs, tmp_path / "r.csv")
    md = ext.generate_markdown_report(res)
    assert "kuantum avantajı" in md.lower() and "NOT_APPLICABLE" in md and "RLIMIT_AS" in md
    rows = list(csv.DictReader((tmp_path / "r.csv").open(encoding="utf-8")))
    assert tuple(rows[0].keys()) == ext.CSV_COLUMNS_S2D and ext.CSV_COLUMNS_S2D[:len(pb.CSV_COLUMNS_S2)] == pb.CSV_COLUMNS_S2
    assert pb.CSV_COLUMNS_S2[:len(pb.CSV_COLUMNS)] == pb.CSV_COLUMNS  # S1 sütun düzeni korunur
    assert json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))["metadata"]["schema_version"] == "p5_s2.v1"


def test_run_isolated_env_overrides_default_is_noop():
    raw = pb.run_isolated({}, 20, worker_cmd=[sys.executable, "-c", "print('{\"status\":\"ok\"}')"])
    assert raw["payload"] == {"status": "ok"} and raw["exit_code"] == 0
