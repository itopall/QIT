"""P5/S2-f (Issue #166): classical_heuristic ve adaptive_lns_matched alt-süreç işçisi hedefli testleri."""
from dataclasses import asdict

import pytest

from qit_solver import p5_benchmark as pb
from qit_solver import p5_ext_benchmark as ext
from qit_solver import p5_s2e_design as d
from qit_solver.model import parse_problem_dict
from qit_solver.scaling_generator import generate_scaling_instance


def _cfg(n=10, band="MED", seed=42, group="g"):
    return ext.ExtInstanceConfig(f"t_{group}_n{n}_{band.lower()}_s{seed}", group, n, band, seed)


def _prob(n, band, seed):
    return parse_problem_dict(generate_scaling_instance(n, band, seed, f"p{n}{band}{seed}"))


def _run(solver, cfg, steps=None, rlimit=512):
    spec = {"config": asdict(cfg), "solver": solver, "budget_seconds": 0.5, "rlimit_as_mb": rlimit,
            "shots": ext.QUANTUM_SHOTS, "steps": steps}
    raw = pb.run_isolated(spec, 60, worker_cmd=ext._worker_cmd(), env_overrides=ext.THREAD_ENV)
    return raw, ext.build_ext_record(cfg, solver, 1, 0.5, raw, steps=steps, rlimit_as_mb=rlimit)


@pytest.mark.parametrize("solver,n,band,expected", [
    ("classical_heuristic", 4, "LOW", "SUPPORTED"),
    ("classical_heuristic", 10, "MED", "SUPPORTED"),
    ("classical_heuristic", 20, "MED", "SUPPORTED"),
    ("adaptive_lns_matched", 10, "MED", "SUPPORTED"),
    ("adaptive_lns_matched", 4, "LOW", "NOT_APPLICABLE"),   # n ≤ k
])
def test_preflight_new_solvers(solver, n, band, expected):
    assert ext.preflight(solver, _prob(n, band, 42))[0] == expected


def test_manifest_solvers_are_all_runnable_by_worker():
    m = d.build_manifest()
    used = {c["solver"] for a in m["arms"] for c in a["cell_list"]}
    assert used <= set(ext.WORKER_SOLVERS)


def test_skipped_new_solver_never_spawns_subprocess(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("NOT_APPLICABLE koşuda alt-süreç başlatılmamalı")
    monkeypatch.setattr(pb, "run_isolated", boom)
    cfg = _cfg(4, "LOW", 42, "q")
    res = ext.run_ext_benchmark(groups={"q": {"instances": [cfg], "solvers": ("adaptive_lns_matched",)}}, repetitions=1)
    r = res["results"][0]
    assert r["status"] == "NOT_APPLICABLE" and r["support_decision"] == "NOT_APPLICABLE"
    assert r["objective"] == "NOT_APPLICABLE" and r["exit_code"] == "NOT_MEASURED"


def test_worker_defense_in_depth_refuses_unsupported_new_solver():
    raw, rec = _run("adaptive_lns_matched", _cfg(4, "LOW", 42))
    assert rec.status == "NOT_APPLICABLE" and rec.support_decision == "NOT_APPLICABLE"


def test_heuristic_isolated_run_records_all_channels():
    cfg = _cfg(10, "MED", 42)
    raw, rec = _run("classical_heuristic", cfg)
    assert raw["exit_code"] == 0 and rec.exit_code == 0
    assert rec.status == "FEASIBLE" and rec.validation_status == "VALID" and rec.error_class == "NONE"
    assert isinstance(rec.objective, float) and rec.optimality_evidence == "NOT_PROVEN"
    for f in ("wall_seconds", "solve_seconds", "cpu_user_seconds", "cpu_system_seconds", "peak_rss_mb", "peak_vm_mb"):
        assert isinstance(getattr(rec, f), (int, float)), f
    assert rec.seed == 42 and rec.rlimit_as_mb == 512 and rec.budget_kind == "steps"
    assert rec.budget_steps == ext.HEURISTIC_MAX_RESTARTS * ext.HEURISTIC_MAX_ITERATIONS
    assert rec.peak_vm_mb <= 512 + 1  # RLIMIT_AS altında


def test_heuristic_same_seed_same_objective():
    cfg = _cfg(10, "MED", 101)
    assert _run("classical_heuristic", cfg)[1].objective == _run("classical_heuristic", cfg)[1].objective


def test_matched_lns_is_aligned_with_lns_qaoa():
    cfg = _cfg(10, "MED", 42)
    _, m = _run("adaptive_lns_matched", cfg, steps=2)
    _, q = _run("lns_qaoa", cfg, steps=2)
    for r in (m, q):
        assert r.status in ("FEASIBLE", "VALIDATION_ERROR") and r.exit_code == 0 and r.steps_executed == 2
        assert r.budget_steps == 2
    am, aq = m.budget_detail["alignment"], q.budget_detail["alignment"]
    assert am["initial_assignment_sha256"] == aq["initial_assignment_sha256"]
    assert am["initial_objective"] == aq["initial_objective"]
    assert am["k_per_step"] == aq["k_per_step"] == [4, 4]
    assert am["neighborhood_trace"] == aq["neighborhood_trace"]          # aynı politika → aynı komşuluklar
    assert m.budget_detail["policy"] == q.budget_detail["policy"] == ext.LNS_QAOA_POLICY
    assert m.budget_detail["k"] == q.budget_detail["k"] == 4
    # Gerçek fark: alt-çözücü (kesin CP-SAT vs QAOA simülasyonu) ve shot bütçesi.
    assert m.budget_shots == "NOT_APPLICABLE" and q.budget_shots == ext.QUANTUM_SHOTS
    assert m.budget_detail["subsolver"] == "cp_sat" and q.budget_detail["subsolver"] == "qaoa_p1"
    assert m.objective <= am["initial_objective"] + 1e-9               # kabul kuralı: yalnız iyileştirme


def test_adaptive_lns_s2d_defaults_unchanged():
    assert ext.LNS_STEP_BUDGET == 20 and ext.LNS_QAOA_STEP_BUDGET == 8
    assert ext.EXT_SOLVERS == ("quantum_local", "adaptive_lns", "lns_qaoa")
    bf = ext.budget_fields("adaptive_lns", 2.0)
    assert bf["budget_steps"] == 20 and "policy" not in bf["budget_detail"]


@pytest.mark.parametrize("solver", ["classical_heuristic", "adaptive_lns_matched"])
def test_rlimit_fail_closed_for_new_solvers(solver):
    cfg = _cfg(10, "MED", 42)
    # Parça geçersiz RLIMIT isteği → çözücü başlatılmadan ERROR/RLIMIT_UNAPPLIED
    res = ext.run_ext_benchmark(groups={"g": {"instances": [cfg], "solvers": (solver,)}}, repetitions=1, rlimit_as_mb=-1)
    r = res["results"][0]
    assert r["status"] == "ERROR" and r["error_class"] == ext.ERROR_RLIMIT_UNAPPLIED


def test_timeout_limits_unchanged():
    assert ext.clamp_timeout(30)[0] == 30 and ext.clamp_timeout(999)[0] == 120
    assert ext.DEFAULT_RLIMIT_AS_MB == 512 and ext.THREAD_ENV == {"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
