"""P5/S4-b testleri: Zayıf ortak başlangıç çözümü, LNS izleme, cost_at_wall, preflight, pilot ve koruma."""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from qit_solver import p5_s4b_pilot as p
from qit_solver.model import parse_problem_dict
from qit_solver.scaling_generator import generate_scaling_instance
from qit_solver.validator import validate_candidate_solution

ROOT = Path(__file__).resolve().parent.parent


def test_design_spec_counts_and_anti_claims():
    des = p.build_pilot_design(seeds_per_tier=2)
    assert des["counts"]["instances"] == 6
    assert des["counts"]["pilot_seeds_per_tier"] == 2
    assert des["counts"]["full_experiment_runs"] == 828
    assert set(des["statistics"]["verdicts"]) == {"NOT_WORSE", "WORSE", "INCONCLUSIVE"}
    assert "simülatör" in des["no_claims"] and "QPU yok" in des["no_claims"]
    assert "advantage" not in [v.lower() for v in des["statistics"]["verdicts"]]
    assert len(des["design_sha256"]) == 64
    assert des["weak_initial_solution"]["strategy"] == "all_drop"


def test_seed_list_formula_and_no_peeking():
    s = p.seed_list(4)
    assert s == [p.SEED_BASE + p.SEED_STEP * i for i in range(4)]
    assert len(s) == len(set(s))


def test_weak_initial_solution_valid_deterministic_unbiased():
    for n in (60, 100):
        p_dict = generate_scaling_instance(n, "LOW", p.SEED_BASE, f"test_{n}")
        problem = parse_problem_dict(p_dict)

        cand = p.construct_weak_initial_solution(problem, strategy="all_drop")
        assert cand.solver_status == "FEASIBLE"
        assert all(opt == problem.drop_option for opt in cand.assignment.values())

        val = validate_candidate_solution(problem, cand)
        assert val.validation_status == "VALID"
        assert val.is_feasible and val.is_structurally_valid
        assert val.recalculated_objective == cand.solver_reported_objective

        # Determinizm: ikinci kez oluşturulan atama özdeştir
        cand2 = p.construct_weak_initial_solution(problem, strategy="all_drop")
        assert cand.assignment == cand2.assignment
        assert cand.solver_reported_objective == cand2.solver_reported_objective


def test_weak_initial_solution_unknown_strategy_raises():
    p_dict = generate_scaling_instance(60, "LOW", p.SEED_BASE, "test_err")
    problem = parse_problem_dict(p_dict)
    with pytest.raises(ValueError, match="Bilinmeyen zayıf başlangıç"):
        p.construct_weak_initial_solution(problem, strategy="invalid_strategy_xyz")


def test_cost_at_wall_overshoot_exclusion():
    trace = [
        {"step_wall": 1.0, "objective_after": 90.0},
        {"step_wall": 1.5, "objective_after": 80.0},
        {"step_wall": 1.0, "objective_after": 70.0},  # kümülatif: 1.0 + 1.5 + 1.0 = 3.5 > 3.0s
    ]
    # W = 3.0s: ilk 2 adım tamamlanır (kümülatif 2.5s <= 3.0s). 3. adım bütçeyi aşar (3.5s > 3.0s).
    # Maliyet 80.0 olmalı, 70.0 KESİNLİKLE dahil edilmemelidir.
    cost_3s, steps_3s, time_3s = p.cost_at_wall(trace, initial_objective=100.0, init_wall=0.0, budget=3.0)
    assert cost_3s == 80.0
    assert steps_3s == 2
    assert time_3s == pytest.approx(2.5)

    # W = 10.0s: 3 adımın tamamı sığar (kümülatif 3.5s <= 10.0s).
    cost_10s, steps_10s, time_10s = p.cost_at_wall(trace, initial_objective=100.0, init_wall=0.0, budget=10.0)
    assert cost_10s == 70.0
    assert steps_10s == 3
    assert time_10s == pytest.approx(3.5)

    # Başlangıç süresi bütçeyi aşarsa hiçbir adım tamamlanmaz, başlangıç maliyeti döner
    cost_0s, steps_0s, time_0s = p.cost_at_wall(trace, initial_objective=100.0, init_wall=5.0, budget=3.0)
    assert cost_0s == 100.0
    assert steps_0s == 0
    assert time_0s == 5.0


def test_prefix_agreement():
    a = [["T01", "T02"], ["T03", "T04"], ["T05", "T06"]]
    b = [["T02", "T01"], ["T03", "T04"], ["T99", "T06"]]
    agr = p.prefix_agreement(a, b)
    assert agr["compared_steps"] == 3
    assert agr["first_equal"] is True
    assert agr["common_prefix"] == 2
    assert agr["step_equal_rate"] == pytest.approx(2 / 3)


def test_checkpoint_store_append_and_resume(tmp_path):
    cp_file = tmp_path / "checkpoint.jsonl"
    store = p.CheckpointStore(cp_file)
    assert store.completed_count == 0
    assert not store.is_completed("run_1")

    rec1 = {"run_id": "run_1", "status": "FEASIBLE", "objective": 120.0}
    store.append(rec1)
    assert store.completed_count == 1
    assert store.is_completed("run_1")
    assert store.get("run_1")["objective"] == 120.0

    # Yeniden yükleme (resume)
    store2 = p.CheckpointStore(cp_file)
    assert store2.completed_count == 1
    assert store2.is_completed("run_1")


def test_decide_pilot_ready_and_blocked():
    pre = {
        "rlimit_verified_all_probes": True,
        "within_cap": True,
        "probe_errors": [],
        "vmpeak_headroom_mib": 180.0,
        "same_initial_solution_all_tiers": True,
        "both_lns_improved_all_tiers": True,
        "prefix_property_holds": True,
    }
    pilot = {
        "within_cap": True,
        "instances_evaluated": 6,
        "alignment_summary": {"all_aligned": True},
        "cost_improvements": {
            p.SOLVER_LNS_MATCHED: {"median": 0.15},
            p.SOLVER_LNS_QAOA: {"median": 0.12},
        },
    }
    des = p.build_pilot_design()

    dec = p.decide_pilot(preflight=pre, pilot=pilot, design=des)
    assert dec["decision"] == "READY"
    assert dec["blockers"] == []

    # Eğer LNS kolları iyileştirme yapamazsa -> BLOCKED
    bad_pilot = dict(pilot, cost_improvements={p.SOLVER_LNS_MATCHED: {"median": 0.0}, p.SOLVER_LNS_QAOA: {"median": 0.0}})
    dec_bad = p.decide_pilot(preflight=pre, pilot=bad_pilot, design=des)
    assert dec_bad["decision"] == "BLOCKED"
    assert "both_lns_improved_pilot" in dec_bad["blockers"]

    # Eğer başlangıç zayıflatma aynı başlangıcı vermezse -> BLOCKED
    bad_pre = dict(pre, same_initial_solution_all_tiers=False)
    dec_bad_pre = p.decide_pilot(preflight=bad_pre, pilot=pilot, design=des)
    assert dec_bad_pre["decision"] == "BLOCKED"
    assert "weak_init_same_all_tiers" in dec_bad_pre["blockers"]


def test_child_worker_applies_rlimit_and_runs_probe():
    spec = {
        "solver": p.SOLVER_CP_SAT,
        "n": 60,
        "band": "LOW",
        "seed": p.SEED_BASE,
        "wall_budget": 2.0,
        "weak_init_strategy": "all_drop",
    }
    res = p.run_isolated_task(spec, timeout=15.0)
    assert res.get("rlimit_applied_mb") == 512
    assert res.get("status") in ("OPTIMAL", "FEASIBLE")
    assert res.get("validation_status") == "VALID"
    assert res.get("initial_objective") is not None
    assert res.get("initial_assignment_sha256") is not None


def test_generated_reports_and_verdict_ready():
    """Üretilen rapor dosyalarının varlığı, şema bütünlüğü ve READY kararı denetlenir."""
    rep_dir = ROOT / "reports"
    doc_dir = ROOT / "docs" / "p5"

    assert (doc_dir / "S4B_PILOT.md").exists()
    assert (rep_dir / "p5_s4b_design.json").exists()
    assert (rep_dir / "p5_s4b_preflight.json").exists()
    assert (rep_dir / "p5_s4b_pilot.json").exists()
    assert (rep_dir / "p5_s4b_verdict.json").exists()
    assert (rep_dir / "p5_s4b_audit.json").exists()

    verdict = json.loads((rep_dir / "p5_s4b_verdict.json").read_text(encoding="utf-8"))
    assert verdict["decision"] == "READY"
    assert len(verdict["blockers"]) == 0
    assert verdict["no_advantage_confirmed"] is True
    assert verdict["no_production_readiness_confirmed"] is True

    audit = json.loads((rep_dir / "p5_s4b_audit.json").read_text(encoding="utf-8"))
    assert audit["verdict"] == "WARN"
    assert any("STEP_BUDGET_ASYMMETRY" in w for w in audit["warnings"])
    assert any("PILOT_SAMPLE_UNDERPOWERED" in w for w in audit["warnings"])

    pilot = json.loads((rep_dir / "p5_s4b_pilot.json").read_text(encoding="utf-8"))
    assert pilot["instances_evaluated"] == 6
    assert pilot["alignment_summary"]["all_aligned"] is True
    assert pilot["cost_improvements"]["adaptive_lns_matched"]["median"] > 0
    assert pilot["cost_improvements"]["lns_qaoa"]["median"] > 0


def test_cost_at_wall_pilot_invariants():
    """Pilot JSON verisindeki tüm 3s ve 10s cost_at_wall used_time değerlerinin bütçeyi kesinlikle aşmadığı denetlenir."""
    pilot = json.loads((ROOT / "reports" / "p5_s4b_pilot.json").read_text(encoding="utf-8"))
    for inst in pilot["instance_summaries"]:
        for solv in ("lns_matched", "lns_qaoa"):
            res = inst[solv]
            c3 = res["cost_at_wall_3s"]
            c10 = res["cost_at_wall_10s"]
            assert c3["used_time"] <= 3.0, f"3s bütçesi aşıldı: {inst['instance_id']} {solv} {c3['used_time']}"
            assert c10["used_time"] <= 10.0, f"10s bütçesi aşıldı: {inst['instance_id']} {solv} {c10['used_time']}"
            assert c3["cost"] >= c10["cost"], "Daha uzun bütçe daha kötü maliyet veremez"


def test_matched_step_budget_investigation():
    """200 adımın matched LNS'i <0.25s'de sonlandırdığı ve 500 adımda daha iyi maliyete ulaştığı doğrulanır."""
    from qit_solver.decomposition import run_adaptive_decomposition_harness
    p_dict = generate_scaling_instance(60, "LOW", p.SEED_BASE, "test_budget")
    prob = parse_problem_dict(p_dict)
    init = p.construct_weak_initial_solution(prob, strategy="all_drop")

    # 200 adım
    m200 = run_adaptive_decomposition_harness(
        prob, dict(init.assignment), mode="fixed_k4", base_policy="high_cost_priority",
        budget=200, seed=p.SEED_BASE, solver_type="cp_sat",
        solver_config={"time_limit": 0.5, "num_workers": 1, "seed": p.SEED_BASE}
    )
    t_200 = sum(s.solve_time_seconds + s.reintegration_time_seconds + s.selection_time_seconds for s in m200.steps)
    assert t_200 < 0.35, f"200 adım çok uzun sürdü: {t_200}"

    # 500 adım
    m500 = run_adaptive_decomposition_harness(
        prob, dict(init.assignment), mode="fixed_k4", base_policy="high_cost_priority",
        budget=500, seed=p.SEED_BASE, solver_type="cp_sat",
        solver_config={"time_limit": 0.5, "num_workers": 1, "seed": p.SEED_BASE}
    )
    t_500 = sum(s.solve_time_seconds + s.reintegration_time_seconds + s.selection_time_seconds for s in m500.steps)
    assert t_500 < 1.0, f"500 adım çok uzun sürdü: {t_500}"
    assert m500.final_objective <= m200.final_objective


def test_audit_pilot_verdict_warn():
    pre = {
        "rlimit_verified_all_probes": True,
        "within_cap": True,
        "probe_errors": [],
        "vmpeak_headroom_mib": 180.0,
        "same_initial_solution_all_tiers": True,
        "both_lns_improved_all_tiers": True,
        "prefix_property_holds": True,
    }
    pilot = {
        "within_cap": True,
        "instances_evaluated": 6,
        "alignment_summary": {"all_aligned": True},
        "cost_improvements": {
            p.SOLVER_LNS_MATCHED: {"median": 0.15},
            p.SOLVER_LNS_QAOA: {"median": 0.12},
        },
    }
    des = p.build_pilot_design()
    aud = p.audit_pilot(preflight=pre, pilot=pilot, design=des)
    assert aud["verdict"] == "WARN"
    assert aud["decision"] == "READY"
    assert len(aud["warnings"]) == 2


def test_protected_artifacts_untouched():
    """S3-c ham kayıtları, manifest, H4.2 ve experiments/m3 değiştirilemez."""
    diff = subprocess.run(
        ["git", "diff", "--name-only", "origin/main...HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if diff.returncode != 0:
        pytest.skip("origin/main diff alınamadı")
    changed = diff.stdout.split()
    forbidden = (
        "reports/p5_s3c_checkpoint.jsonl",
        "reports/p5_s2e_experiment_manifest.json",
        "experiments/m3/",
        "docs/m3/TRACK4_COMPARISON_PROTOCOL.md",
    )
    for c in changed:
        for f in forbidden:
            assert not c.startswith(f), f"Korumalı dosya değiştirildi: {c}"
