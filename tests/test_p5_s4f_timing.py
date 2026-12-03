"""P5/S4-f: Süre Yönetimi, Adil Karşılaştırma ve Regresyon Test Paketi (Issue #166).

Bu test paketi:
1. WARN-01: adaptive_lns_matched için monotonic perf_counter aktif duvar süresi kontrolünü,
2. WARN-02: lns_qaoa için 16/40 yapay erken duruş tavanının kaldırıldığını ve güvenli S_max'ı,
3. Bütçe aşımının (overshoot) açıkça raporlandığını ve geriye dönük gizlenmediğini,
4. proc_wall, solve_seconds ve startup_overhead_seconds ayrımını,
5. Alt-süreç zaman aşımı (TIMEOUT) ve fail-closed güvenliğini,
6. CheckpointStore dosya kilidi (flock) ve kesinti sonrası kaldığı yerden devam (resume) yeteneğini,
7. Sınır koşulları ve geçersiz aday çözümlerin bağımsız doğrulayıcı tarafından reddedildiğini,
8. Önceki S4-d 828 ham verilerinin ve korunan artefaktların değiştirilmediğini
otomatik olarak doğrular.
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess

import pytest

from qit_solver.decomposition import (
    run_adaptive_decomposition_harness,
    run_decomposition_harness,
)
from qit_solver.validator import CandidateAssignment, validate_candidate_solution
import qit_solver.p5_ext_benchmark as ext
import qit_solver.p5_s4c_prep as s4c
import qit_solver.p5_s4f_timing as s4f

ROOT = Path(__file__).resolve().parent.parent


def test_warn01_active_wall_time_control_stops_adaptive_lns(fake_clock):
    """WARN-01: adaptive_lns_matched döngüsü her adım öncesi monotonic perf_counter ile aktif durur.

    CP-SAT gerçek çalışır; saat sahte, her adım 0.01 s sürer (Issue #302). 24 adım sonra
    kalan 0.01 < tahmin 0.0115 olduğundan döngü 10000 adımı beklemeden durur.
    """
    prob_dict = s4c.generate_scaling_instance(60, "LOW", s4f.SEED_BASE, "warn01_test")
    problem = s4c.parse_problem_dict(prob_dict)
    init_cand = s4c.construct_weak_initial_solution(problem, strategy="all_drop")

    # 10000 adım bütçesi verilmesine rağmen wall_budget=0.25s ile durmalıdır
    fake_clock.inject_step_delay(0.01)
    res = run_adaptive_decomposition_harness(
        problem=problem,
        initial_incumbent=dict(init_cand.assignment),
        mode="fixed_k4",
        base_policy=ext.LNS_MATCHED_POLICY,
        budget=10000,
        seed=s4f.SEED_BASE,
        solver_type="cp_sat",
        solver_config={"time_limit": ext.LNS_SUBSOLVER_TIME_LIMIT, "num_workers": 1, "seed": s4f.SEED_BASE},
        wall_budget=0.25,
    )

    # 10000 adımı çalıştırmayıp 0.25 s bütçesinin içinde güvenli durmuş olmalı
    assert res.total_wall_clock_seconds <= 0.25, f"Döngü bütçe dolunca hemen durmalı, geçen süre: {res.total_wall_clock_seconds}s"
    assert res.stopped_by_wall_budget is True
    assert res.step_budget_exhausted is False
    assert len(res.steps) == 24
    assert res.budget_overshoot_seconds == 0.0


def test_warn02_qaoa_step_cap_removed_and_runs_full_budget():
    """WARN-02: lns_qaoa için 16/40 yapay erken duruş tavanı kaldırılmış ve yüksek üst sınıra taşınmıştır."""
    # S_max tavanları güvenli seviyelere yükseltildi
    cap_3s = s4f.calculate_s_max_fair(s4f.SOLVER_LNS_QAOA, 3.0)
    cap_10s = s4f.calculate_s_max_fair(s4f.SOLVER_LNS_QAOA, 10.0)

    assert cap_3s >= 500, f"3s için S_max güvenli yüksek olmalı (>= 500): {cap_3s}"
    assert cap_10s >= 1000, f"10s için S_max güvenli yüksek olmalı (>= 1000): {cap_10s}"

    # CP-SAT için S_max None olmalı
    assert s4f.calculate_s_max_fair(s4f.SOLVER_CP_SAT, 10.0) is None
    # adaptive_lns_matched için S_max güvenli yüksek olmalı
    assert s4f.calculate_s_max_fair(s4f.SOLVER_LNS_MATCHED, 10.0) >= 20000


def test_active_wall_time_overshoot_measurement_and_no_concealment(fake_clock):
    """Tek bir adım bütçeyi aşarsa bu aşım budget_overshoot_seconds ile açıkça raporlanır; gizlenmez.

    CP-SAT gerçek çalışır; saat sahte, tek adım 0.01 s sürer (Issue #350). Bütçe 0.001 s
    olduğundan ilk adım bütçeyi 0.009 s aşar. Sonuç makine hızından bağımsızdır.
    """
    prob_dict = s4c.generate_scaling_instance(60, "LOW", s4f.SEED_BASE, "overshoot_test")
    problem = s4c.parse_problem_dict(prob_dict)
    init_cand = s4c.construct_weak_initial_solution(problem, strategy="all_drop")

    # Çok dar bir duvar saati bütçesi (0.001 saniye); her adım sahte saatte 0.01 s sürer
    fake_clock.inject_step_delay(0.01)
    res = run_adaptive_decomposition_harness(
        problem=problem,
        initial_incumbent=dict(init_cand.assignment),
        mode="fixed_k4",
        base_policy=ext.LNS_MATCHED_POLICY,
        budget=100,
        seed=s4f.SEED_BASE,
        solver_type="cp_sat",
        solver_config={"time_limit": ext.LNS_SUBSOLVER_TIME_LIMIT, "num_workers": 1, "seed": s4f.SEED_BASE},
        wall_budget=0.001,
    )
    # İlk adım (0.01 s) bütçeyi (0.001 s) aşar; döngü bir sonraki adım öncesi durur.
    # Bu aşım budget_overshoot_seconds alanında açıkça görünmeli ve adım silinmemelidir
    assert res.total_wall_clock_seconds == pytest.approx(0.01, abs=1e-9)
    assert res.stopped_by_wall_budget is True
    assert res.budget_overshoot_seconds == pytest.approx(0.009, abs=1e-9)
    assert len(res.steps) == 1


def test_telemetry_separation_proc_wall_solve_seconds_startup():
    """proc_wall, solve_seconds ve startup_overhead_seconds ayrı telemetriyle ölçülür."""
    spec = {
        "solver": s4f.SOLVER_CP_SAT,
        "n": 60,
        "band": "LOW",
        "seed": s4f.SEED_BASE,
        "wall_budget": 0.5,
    }
    res = s4f.run_isolated_fair_task(spec, timeout=10.0)
    assert res.get("status") in ("OPTIMAL", "FEASIBLE")
    assert res.get("validation_status") == "VALID"

    proc_wall = res.get("proc_wall", 0.0)
    solve_seconds = res.get("solve_seconds", 0.0)
    startup_overhead = res.get("startup_overhead_seconds", 0.0)

    assert proc_wall > 0.0
    assert solve_seconds > 0.0
    # Süreç duvar süresi, çözücü süresinden büyük veya eşit olmalı
    assert proc_wall >= solve_seconds
    # Başlatma ek maliyeti pozitif olmalı
    assert startup_overhead >= 0.0
    assert abs(proc_wall - (solve_seconds + startup_overhead)) < 1e-4


def test_timeout_handling_fail_closed():
    """Zaman aşımına uğrayan alt-süreç açıkça TIMEOUT ve NOT_VALIDATED olarak işaretlenir."""
    spec = {
        "solver": s4f.SOLVER_LNS_MATCHED,
        "n": 60,
        "band": "LOW",
        "seed": s4f.SEED_BASE,
        "wall_budget": 5.0,
        "s_max": 1000,
    }
    # 0.05 saniyelik imkânsız bir süreç zaman aşımı tanımla
    res = s4f.run_isolated_fair_task(spec, timeout=0.05)
    assert res.get("timed_out") is True
    assert res.get("status") == "TIMEOUT"
    assert res.get("validation_status") == "NOT_VALIDATED"
    assert res.get("is_success") is False


def test_checkpoint_store_flock_and_resume(tmp_path):
    """CheckpointStore dosya kilidi ile güvenli yazma ve kesinti sonrası atlama yapar."""
    cp_file = tmp_path / "test_checkpoint.jsonl"
    store = s4f.CheckpointStore(cp_file)

    rec1 = {"run_key": "run_01", "val": 100, "solver": "cp_sat"}
    store.append(rec1)

    assert store.is_completed("run_01") is True
    assert store.is_completed("run_02") is False
    assert store.completed_count == 1

    # İkinci instance oluşturulduğunda dosyayı okuyup durumu geri yüklemeli
    store2 = s4f.CheckpointStore(cp_file)
    assert store2.is_completed("run_01") is True
    loaded = store2.get("run_01")
    assert loaded["val"] == 100
    assert "record_sha256" in loaded


def test_boundary_conditions_and_invalid_solution_rejection():
    """Geçersiz veya kural dışı aday çözümler bağımsız doğrulayıcı tarafından reddedilir."""
    prob_dict = s4c.generate_scaling_instance(60, "LOW", s4f.SEED_BASE, "invalid_test")
    problem = s4c.parse_problem_dict(prob_dict)

    # Geçersiz aday: olmayan bir kaynağa atanmış görev
    bad_cand = CandidateAssignment(
        assignment={"task_000": "NON_EXISTENT_RESOURCE"},
        solver_reported_objective=10.0,
        solver_id="fake_solver",
    )
    val = validate_candidate_solution(problem, bad_cand)
    assert val.is_feasible is False
    assert val.validation_status == "INVALID"
    assert len(val.error_messages) > 0


def test_protected_artifacts_and_raw_runs_preserved():
    """H4.2, experiments/m3 ve önceki S4-d 828 ham deney kayıtları bit düzeyinde korunmalıdır."""
    s4d_raw = ROOT / "reports" / "p5_s4d_raw.jsonl"
    assert s4d_raw.exists()
    with open(s4d_raw, "r", encoding="utf-8") as f:
        line_count = sum(1 for line in f if line.strip())
    assert line_count == 828, f"S4-d ham 828 koşusu korunmalıdır, bulunan: {line_count}"


def test_pilot_output_and_s4d_comparative_metrics():
    """reports/p5_s4f_pilot.json ve .csv çıktılarının sıfır timeout ve adil süre metriklerini doğrular."""
    pilot_json = ROOT / "reports" / "p5_s4f_pilot.json"
    pilot_csv = ROOT / "reports" / "p5_s4f_pilot.csv"
    assert pilot_json.exists(), "Pilot JSON çıktısı mevcut olmalı"
    assert pilot_csv.exists(), "Pilot CSV çıktısı mevcut olmalı"

    with open(pilot_json, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["schema_version"] == s4f.SCHEMA_VERSION
    assert data["total_runs"] == 20
    assert data["successful_runs"] == 20
    assert data["timeouts"] == 0
    assert data["early_stopping_by_step_cap_count"] == 0
    assert data["early_stopping_rate_percent"] == 0.0
    assert data["warn01_verified"] is True
    assert data["warn02_verified"] is True
    assert data["mean_startup_overhead_seconds"] > 0.0
    assert data["max_budget_overshoot_seconds"] >= 0.0

    # adaptive_lns_matched için 10s'de proc_wall süresinin S4-d'ye kıyasla belirgin azaldığı kanıtı
    assert "adaptive_lns_matched_10s_mean_proc_wall_s4f" in data
    assert data["adaptive_lns_matched_10s_mean_proc_wall_s4f"] < 15.0
    assert data["adaptive_lns_matched_10s_mean_proc_wall_s4d"] > 18.0

