"""P5/S4-c testleri: 828 koşuluk ana deney hazırlığı, manifest, S_max kaldırılması, telemetry ve koruma."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from qit_solver import p5_s4c_prep as p
from qit_solver.model import parse_problem_dict
from qit_solver.scaling_generator import generate_scaling_instance
from qit_solver.validator import validate_candidate_solution

ROOT = Path(__file__).resolve().parent.parent


def test_manifest_structure_and_counts():
    """828 koşuluk deterministik manifestin yapısı ve sayıları."""
    m = p.build_manifest()
    assert m["counts"]["total_runs"] == 828
    assert m["counts"]["primary_runs"] == 720
    assert m["counts"]["timing_replicates"] == 108
    assert m["counts"]["instances"] == 120

    runs = m["runs"]
    assert len(runs) == 828
    run_keys = [r["run_key"] for r in runs]
    assert len(set(run_keys)) == 828, "Tüm run_key'ler tekil olmalıdır"

    # Yürütme sıralaması 1..828 olmalıdır
    orders = [r["execution_order"] for r in runs]
    assert orders == list(range(1, 829))

    # SHA doğrulamaları
    assert len(m["manifest_sha256"]) == 64
    assert len(m["matrix_sha256"]) == 64
    assert m["matrix_sha256"] == p._sha(run_keys)

    # Çözücü başına koşu sayıları
    solver_counts = m["counts"]["runs_per_solver"]
    for solv in (p.SOLVER_CP_SAT, p.SOLVER_LNS_MATCHED, p.SOLVER_LNS_QAOA):
        assert solver_counts[solv] == 240 + 36 == 276


def test_design_spec_counts_and_anti_claims():
    """Tasarım belirtiminde kuantum üstünlüğü veya üretime hazırlık iddiası bulunamaz."""
    des = p.build_design()
    assert des["counts"]["total_runs"] == 828
    assert set(des["statistics"]["verdicts"]) == {"NOT_WORSE", "WORSE", "INCONCLUSIVE"}
    assert "simülatör" in des["no_claims"] and "QPU yok" in des["no_claims"]
    for v in des["statistics"]["verdicts"]:
        assert "advantage" not in v.lower()
    for f in des["statistics"]["forbidden_verdicts"]:
        assert f in ("quantum advantage", "quantum supremacy", "production ready")
    assert len(des["design_sha256"]) == 64


def test_seed_list_formula_and_no_peeking():
    """Seed dizisi katı matematiksel formüle dayanır ve el ile seçilemez."""
    seeds = p.seed_list(40)
    assert len(seeds) == 40
    assert len(set(seeds)) == 40
    for i, s in enumerate(seeds):
        assert s == p.SEED_BASE + p.SEED_STEP * i


def test_adaptive_lns_matched_step_cap_removed_and_sufficient():
    """Klasik adaptive_lns_matched kolundaki 200 adım sınırı kaldırılmıştır ve S_max yeterlidir."""
    s_matched_3s = p.calculate_s_max(p.SOLVER_LNS_MATCHED, 3.0)
    s_matched_10s = p.calculate_s_max(p.SOLVER_LNS_MATCHED, 10.0)
    assert s_matched_3s >= 5000, f"3s bütçesi için S_max >= 5000 olmalı: {s_matched_3s}"
    assert s_matched_10s >= 20000, f"10s bütçesi için S_max >= 20000 olmalı: {s_matched_10s}"
    assert s_matched_3s != 200, "Pilotun 200 adımlık yapay sınırı kaldırılmış olmalıdır"

    s_qaoa_3s = p.calculate_s_max(p.SOLVER_LNS_QAOA, 3.0)
    s_qaoa_10s = p.calculate_s_max(p.SOLVER_LNS_QAOA, 10.0)
    assert s_qaoa_3s >= 15
    assert s_qaoa_10s >= 35

    assert p.calculate_s_max(p.SOLVER_CP_SAT, 3.0) is None


def test_verify_step_cap_not_stopping_early_logic():
    """verify_step_cap_not_stopping_early mantığı adım kapağının erken durdurup durdurmadığını tespit eder."""
    # Senaryo 1: Adım kapağı erken durdurdu (toplam süre 0.2s < 3.0s, aşan adım yok)
    trace_early = [
        {"step_wall": 0.05, "objective_after": 90.0},
        {"step_wall": 0.05, "objective_after": 85.0},
    ]
    check1 = p.verify_step_cap_not_stopping_early(trace_early, wall_budget=3.0)
    assert check1["stopped_by_wall_clock"] is False
    assert check1["overshoot_excluded_steps"] == 0

    # Senaryo 2: Duvar saati bütçesi dolduruldu ve aşan adım dışlandı
    trace_sufficient = [
        {"step_wall": 1.0, "objective_after": 90.0},
        {"step_wall": 1.5, "objective_after": 80.0},
        {"step_wall": 1.0, "objective_after": 70.0},  # 3.5s > 3.0s
    ]
    check2 = p.verify_step_cap_not_stopping_early(trace_sufficient, wall_budget=3.0)
    assert check2["stopped_by_wall_clock"] is True
    assert check2["overshoot_excluded_steps"] == 1
    assert check2["steps_within_budget"] == 2


def test_weak_initial_solution_valid_deterministic_all_tiers():
    """all_drop başlangıç çözümü tüm katmanlarda VALID ve deterministiktir."""
    for tier in p.TIERS:
        n = tier["n"]
        p_dict = generate_scaling_instance(n, "LOW", p.SEED_BASE, f"test_weak_{n}")
        prob = parse_problem_dict(p_dict)

        cand = p.construct_weak_initial_solution(prob, strategy="all_drop")
        assert cand.solver_status == "FEASIBLE"
        assert all(opt == prob.drop_option for opt in cand.assignment.values())

        val = validate_candidate_solution(prob, cand)
        assert val.validation_status == "VALID"
        assert val.is_feasible and val.is_structurally_valid
        assert val.recalculated_objective == cand.solver_reported_objective


def test_common_neighborhood_prefix_between_branches():
    """İki LNS kolu aynı all_drop başlangıcı altında ilk komşuluk ve önek uyumunu korur."""
    prob_dict = generate_scaling_instance(60, "LOW", p.SEED_BASE, "test_prefix")
    prob = parse_problem_dict(prob_dict)
    init_cand = p.construct_weak_initial_solution(prob, strategy="all_drop")

    from qit_solver.decomposition import select_neighborhoods
    matched_neighs = select_neighborhoods(prob, init_cand.assignment, policy="high_cost_priority", budget=10, seed=p.SEED_BASE)
    qaoa_neighs = select_neighborhoods(prob, init_cand.assignment, policy="high_cost_priority", budget=10, seed=p.SEED_BASE)

    agr = p.prefix_agreement(matched_neighs, qaoa_neighs)
    assert agr["first_equal"] is True
    assert agr["common_prefix"] == 10
    assert agr["step_equal_rate"] == 1.0


def test_cost_at_wall_and_budget_overshoot_exclusion():
    """cost_at_wall anytime okuması bütçeyi aşan adımı kesinlikle eler."""
    trace = [
        {"step_wall": 1.2, "objective_after": 500.0},
        {"step_wall": 1.2, "objective_after": 450.0},
        {"step_wall": 1.2, "objective_after": 400.0},  # kümülatif 3.6s > 3.0s
    ]
    cost_3s, steps_3s, time_3s = p.cost_at_wall(trace, initial_objective=600.0, init_wall=0.1, budget=3.0)
    # init=0.1 + 1.2 + 1.2 = 2.5s <= 3.0s. 3. adım 3.7s > 3.0s olduğundan elenmeli!
    assert cost_3s == 450.0
    assert steps_3s == 2
    assert time_3s == pytest.approx(2.5)

    cost_10s, steps_10s, time_10s = p.cost_at_wall(trace, initial_objective=600.0, init_wall=0.1, budget=10.0)
    assert cost_10s == 400.0
    assert steps_10s == 3
    assert time_10s == pytest.approx(3.7)


def test_checkpoint_store_atomic_lock_and_resume(tmp_path):
    """CheckpointStore tekil anahtarlama, dosya kilidi ve resume yeteneklerini doğrular."""
    store_file = tmp_path / "checkpoint.jsonl"
    store = p.CheckpointStore(store_file)

    rec1 = {"run_key": "k1", "data": "abc"}
    rec2 = {"run_key": "k2", "data": "def"}

    store.append(rec1)
    store.append(rec2)
    assert store.completed_count == 2
    assert store.is_completed("k1")
    assert store.is_completed("k2")
    assert not store.is_completed("k3")

    # Yeniden yükleme
    store_reloaded = p.CheckpointStore(store_file)
    assert store_reloaded.completed_count == 2
    rec = store_reloaded.get("k1")
    assert rec["data"] == "abc"
    assert "record_sha256" in rec

    # Pending denetimi
    all_runs = [{"run_key": "k1"}, {"run_key": "k2"}, {"run_key": "k3"}]
    pend = store_reloaded.pending(all_runs)
    assert len(pend) == 1
    assert pend[0]["run_key"] == "k3"


def test_format_solver_telemetry_report():
    """Çözücüler için gerçek süre ve hesaplama maliyetleri ayrı raporlanır."""
    records = [
        {
            "solver": p.SOLVER_CP_SAT,
            "validation_status": "VALID",
            "solve_seconds": 1.2,
            "proc_wall": 1.5,
            "status": "OPTIMAL",
            "optimality_gap": 0.0,
            "best_bound": 100.0,
        },
        {
            "solver": p.SOLVER_LNS_MATCHED,
            "validation_status": "VALID",
            "solve_seconds": 4.5,
            "proc_wall": 4.8,
            "cost_at_wall": {"used_time": 2.95, "cost": 120.0},
            "steps_executed": 3500,
            "improved_steps": 120,
            "step_cap_check": {"stopped_by_wall_clock": True},
        },
        {
            "solver": p.SOLVER_LNS_QAOA,
            "validation_status": "VALID",
            "solve_seconds": 3.8,
            "proc_wall": 4.0,
            "cost_at_wall": {"used_time": 2.85, "cost": 125.0},
            "steps_executed": 11,
            "improved_steps": 8,
        },
    ]

    rep = p.format_solver_telemetry_report(records)
    assert p.SOLVER_CP_SAT in rep
    assert p.SOLVER_LNS_MATCHED in rep
    assert p.SOLVER_LNS_QAOA in rep

    cp = rep[p.SOLVER_CP_SAT]
    assert cp["wall_time"]["solve_seconds_mean"] == 1.2
    assert cp["computational_cost"]["mean_optimality_gap"] == 0.0
    assert cp["computational_cost"]["subsolver_type"] == "cp_sat_native"

    matched = rep[p.SOLVER_LNS_MATCHED]
    assert matched["wall_time"]["used_time_mean"] == 2.95
    assert matched["computational_cost"]["mean_steps_executed"] == 3500.0
    assert matched["computational_cost"]["step_cap_not_stopping_early"] is True

    qaoa = rep[p.SOLVER_LNS_QAOA]
    assert qaoa["wall_time"]["used_time_mean"] == 2.85
    assert qaoa["computational_cost"]["mean_steps_executed"] == 11.0
    assert "simülasyon" in qaoa["computational_cost"]["note"]


def test_live_adaptive_lns_matched_step_cap_not_stopping_early():
    """Canlı alt-süreçte adaptive_lns_matched kolunun adım kapağıyla değil duvar bütçesiyle durduğu kanıtlanır."""
    res = p.run_isolated_task({
        "solver": p.SOLVER_LNS_MATCHED,
        "n": 60,
        "band": "LOW",
        "seed": p.SEED_BASE,
        "wall_budget": 1.0,
        "s_max": 2000,
    }, timeout=10.0)
    assert res.get("status") == "FEASIBLE"
    assert res.get("validation_status") == "VALID"
    cap = res.get("step_cap_check", {})
    assert cap.get("stopped_by_wall_clock") is True
    assert cap.get("overshoot_excluded_steps", 0) > 0
    assert cap.get("used_time") <= 1.0


def test_main_experiment_safeguard_raises():
    """828 koşuluk ana deneyin izinsiz başlatılması RuntimeError fırlatır."""
    with pytest.raises(RuntimeError, match="KESİNLİKLE ÇALIŞTIRILAMAZ"):
        p.run_main_experiment()


def test_protected_artifacts_untouched():
    """H4.2, experiments/m3, S3-c ve S4-a/b ham verileri değiştirilemez."""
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
        "reports/p5_s4a_feasibility.json",
        "reports/p5_s4b_pilot.json",
        "experiments/m3/",
        "docs/m3/TRACK4_COMPARISON_PROTOCOL.md",
    )
    for c in changed:
        for f in forbidden:
            assert not c.startswith(f), f"Korumalı dosya değiştirildi: {c}"
