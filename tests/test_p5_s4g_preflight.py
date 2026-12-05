"""P5/S4-g: Otomatik Ön Kontrol ve Doğrulama Test Paketi (Issue #166).

Bu test paketi:
1. S4-g manifest ve design dosyalarının dondurulmuş SHA-256 bütünlüğünü doğrular.
2. S4-c ile 1-e-1 problem, seed, bütçe, algoritma ve sıralama korunumunu denetler.
3. Düzeltilmiş süre yönetimi (S_max: 50000, 500, 1000) ve eski 16/40 tavanlarının kaldırıldığını test eder.
4. CheckpointStore flock dosya kilidi ve kesinti/resume mekanizmasını sınar.
5. RLIMIT_AS 512 MiB ve tek thread çevre değişkenlerini test eder.
6. Zayıf ortak başlangıç çözümü (all_drop) ve bağımsız doğrulayıcıyı kontrol eder.
7. Alt-süreçte adil süre yönetiminin (wall_budget, proc_wall, solve_seconds ayrımı) çalıştığını doğrular.
8. Deterministik tekrarlanabilirliği ve hafif smoke testini denetler.
9. İstatistik analiz fonksiyonlarının bütünlüğünü kontrol eder.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from qit_solver import p5_ext_benchmark as ext
from qit_solver import p5_s4c_prep as s4c
from qit_solver import p5_s4f_timing as s4f
from qit_solver import p5_s4g_experiment as s4g


MANIFEST_PATH = Path("reports/p5_s4g_manifest.json")
DESIGN_PATH = Path("reports/p5_s4g_design.json")
PREFLIGHT_PATH = Path("reports/p5_s4g_preflight.json")


def test_s4g_manifest_and_design_frozen_hashes():
    """Manifest ve design dosyalarının dondurulmuş SHA-256 değerleriyle eşleştiğini doğrular."""
    res = s4g.verify_frozen_artifacts(MANIFEST_PATH, DESIGN_PATH)
    assert res["status"] == "PASS"
    assert res["all_passed"] is True
    assert res["manifest_sha256"] == s4g.FROZEN_MANIFEST_SHA256
    assert res["matrix_sha256"] == s4g.FROZEN_MATRIX_SHA256
    assert res["design_sha256"] == s4g.FROZEN_DESIGN_SHA256


def test_s4g_manifest_preserves_s4c_problems_and_matching():
    """S4-g manifestinin S4-c deneyindeki tüm problem, seed ve sıralama eşleşmelerini birebir koruduğunu doğrular."""
    with open("reports/p5_s4c_manifest.json", "r", encoding="utf-8") as f:
        s4c_m = json.load(f)
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        s4g_m = json.load(f)

    assert len(s4g_m["runs"]) == 828
    assert len(s4c_m["runs"]) == 828

    # Her koşunun run_key, instance_id, n, band, seed, solver, budget_name, wall_budget,
    # replicate_index, is_timing_replicate ve execution_order değerleri birebir eşleşmeli
    for r_c, r_g in zip(s4c_m["runs"], s4g_m["runs"]):
        assert r_c["run_key"] == r_g["run_key"]
        assert r_c["instance_id"] == r_g["instance_id"]
        assert r_c["n"] == r_g["n"]
        assert r_c["band"] == r_g["band"]
        assert r_c["seed"] == r_g["seed"]
        assert r_c["solver"] == r_g["solver"]
        assert r_c["budget_name"] == r_g["budget_name"]
        assert r_c["wall_budget"] == r_g["wall_budget"]
        assert r_c["replicate_index"] == r_g["replicate_index"]
        assert r_c["is_timing_replicate"] == r_g["is_timing_replicate"]
        assert r_c["execution_order"] == r_g["execution_order"]

    # 120 tekil problem
    unique_problems = set(r["instance_id"] for r in s4g_m["runs"])
    assert len(unique_problems) == 120


def test_s4g_fair_s_max_values_and_absence_of_old_caps():
    """S4-g manifestinde güvenli yüksek S_max değerlerinin tanımlandığını ve eski kısıtların olmadığını doğrular."""
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        m = json.load(f)

    for r in m["runs"]:
        solver = r["solver"]
        wb = float(r["wall_budget"])
        s_max = r.get("s_max")

        if solver == s4g.SOLVER_CP_SAT:
            assert s_max is None
        elif solver == s4g.SOLVER_LNS_MATCHED:
            assert s_max == s4f.SAFE_S_MAX_MATCHED == 50000
            assert s_max not in (7000, 22000)
        elif solver == s4g.SOLVER_LNS_QAOA:
            if wb <= 3.0:
                assert s_max == s4f.SAFE_S_MAX_QAOA_3S == 500
                assert s_max != 16
            else:
                assert s_max == s4f.SAFE_S_MAX_QAOA_10S == 1000
                assert s_max != 40


def test_s4g_checkpoint_flock_and_resume(tmp_path):
    """CheckpointStore fcntl dosya kilidini, hash eklemeyi ve mükerrer önleme mekanizmasını test eder."""
    chk_file = tmp_path / "test_chk.jsonl"
    store = s4g.CheckpointStore(chk_file)

    rec1 = {"run_key": "k1", "solver": "cp_sat", "is_success": True, "objective": 10.0}
    store.append(rec1)
    assert store.is_completed("k1")
    assert store.completed_count == 1

    # İkinci oturum simülasyonu
    store2 = s4g.CheckpointStore(chk_file)
    assert store2.is_completed("k1")
    assert not store2.is_completed("k2")

    pending = store2.pending([{"run_key": "k1"}, {"run_key": "k2"}, {"run_key": "k3"}])
    assert len(pending) == 2
    assert [p["run_key"] for p in pending] == ["k2", "k3"]

    loaded_rec1 = store2.get("k1")
    assert loaded_rec1 is not None
    assert "record_sha256" in loaded_rec1


def test_s4g_rlimit_512_and_thread_isolation():
    """Alt-süreçte RLIMIT_AS 512 MiB uygulanmasını ve tek worker/thread çevre değişkenlerini test eder."""
    assert ext.THREAD_ENV.get("OPENBLAS_NUM_THREADS") == "1"
    assert ext.THREAD_ENV.get("OMP_NUM_THREADS") == "1"

    probe = s4g.run_isolated_fair_task(
        {"solver": s4g.SOLVER_CP_SAT, "n": 60, "band": "LOW", "seed": 20261200, "wall_budget": 0.5},
        timeout=10.0,
    )
    assert probe.get("rlimit_applied_mb") == 512
    assert probe.get("is_success") is True
    assert probe.get("status") in ("OPTIMAL", "FEASIBLE")


def test_s4g_weak_initial_solution_and_validator():
    """Zayıf ortak başlangıç çözümü all_drop'un iki LNS kolu için özdeş olduğunu ve validatörü test eder."""
    p_matched = s4g.run_isolated_fair_task(
        {"solver": s4g.SOLVER_LNS_MATCHED, "n": 60, "band": "LOW", "seed": 20261200, "wall_budget": 0.5, "s_max": 50000},
        timeout=10.0,
    )
    p_qaoa = s4g.run_isolated_fair_task(
        {"solver": s4g.SOLVER_LNS_QAOA, "n": 60, "band": "LOW", "seed": 20261200, "wall_budget": 0.5, "s_max": 500},
        timeout=10.0,
    )
    assert p_matched.get("initial_assignment_sha256") == p_qaoa.get("initial_assignment_sha256")
    assert p_matched.get("initial_objective") == p_qaoa.get("initial_objective")
    assert p_matched.get("validation_status") == "VALID"
    assert p_qaoa.get("validation_status") == "VALID"


def test_s4g_fair_timing_wiring_in_subprocess():
    """Alt-süreç yürütücüsünde duvar süresi kontrolünün ve ayrıştırılmış telemetrinin çalıştığını doğrular."""
    # Matched LNS testi: 0.5s bütçede wall_budget dolunca durmalı
    res_lns = s4g.run_isolated_fair_task(
        {"solver": s4g.SOLVER_LNS_MATCHED, "n": 60, "band": "LOW", "seed": 20261200, "wall_budget": 0.5, "s_max": 50000},
        timeout=10.0,
    )
    assert res_lns.get("stopped_by_wall_budget") is True
    assert res_lns.get("solve_seconds", 0.0) <= 0.65
    assert res_lns.get("proc_wall") >= res_lns.get("solve_seconds")
    assert "budget_overshoot_seconds" in res_lns
    assert "startup_overhead_seconds" in res_lns

    # QAOA LNS testi: s_max=500 olmalı, 16 adımda erken durmamalı
    res_qaoa = s4g.run_isolated_fair_task(
        {"solver": s4g.SOLVER_LNS_QAOA, "n": 60, "band": "LOW", "seed": 20261200, "wall_budget": 0.5, "s_max": 500},
        timeout=10.0,
    )
    assert res_qaoa.get("s_max_configured") == 500
    assert res_qaoa.get("early_stopping_by_step_cap") is False


def test_s4g_cp_sat_deterministic_when_optimum_proven():
    """CP-SAT, optimumu kanıtlanan küçük örnekte iki koşuda aynı sonucu verir (süreden bağımsız).

    Mühürlü ön kontrolün determinizm kapısı n=60 örneğini 0.5 s bütçeyle koşar; o boyutta
    optimum bu sürede kanıtlanamadığı için sonuç makine hızına bağlıdır (Issue #389). Burada
    n=20 örneği, optimumu kanıtlamaya yetecek geniş bir bütçeyle koşulur; sonuç süre sınırına
    değil modele bağlıdır, bu yüzden test `wallclock` işaretli değildir ve hızlı pakette kalır.
    """
    task = {"solver": s4g.SOLVER_CP_SAT, "n": 20, "band": "LOW", "seed": 20261200, "wall_budget": 20.0}
    probe1 = s4g.run_isolated_fair_task(dict(task), timeout=30.0)
    probe2 = s4g.run_isolated_fair_task(dict(task), timeout=30.0)

    for probe in (probe1, probe2):
        assert probe.get("is_success") is True
        assert probe.get("status") == "OPTIMAL"
        assert probe.get("optimality_gap") == 0.0
        assert probe.get("stopped_by_wall_budget") is False
    assert probe1.get("objective") == probe2.get("objective")
    assert probe1.get("best_bound") == probe2.get("best_bound")
    assert probe1.get("initial_assignment_sha256") == probe2.get("initial_assignment_sha256")


@pytest.mark.wallclock
def test_s4g_preflight_checks_and_smoke_pass():
    """run_preflight_checks ve run_smoke_test fonksiyonlarının tüm kapılardan PASS aldığını doğrular.

    Mühürlü ön kontrol, 0.5 s `wall_budget` ile koşan CP-SAT determinizm kapısını ve süre
    eşiklerini (`solve_seconds`) içerir; sonuç makinenin o anki hızına bağlıdır. Bu yüzden
    `wallclock` işaretlidir: CI'da `-m "not wallclock"` ile hariç kalır, yerelde çalışır
    (Issue #389, #302 yaklaşımı). Süreden bağımsız determinizm
    `test_s4g_cp_sat_deterministic_when_optimum_proven` içinde doğrulanır.
    """
    pref = s4g.run_preflight_checks(MANIFEST_PATH, DESIGN_PATH, Path("reports"))
    failed_gates = [k for k, v in pref["gates"].items() if not v]
    assert pref["decision"] == "PASS", f"Failed gates: {failed_gates}, details: {pref['details']}"
    assert pref["all_passed"] is True
    assert all(pref["gates"].values())

    smoke = s4g.run_smoke_test(Path("reports"))
    assert smoke["status"] == "PASS"
    assert smoke["all_valid"] is True
    assert len(smoke["results"]) == 3


def test_s4g_resource_estimation():
    """828 koşuluk ana deney için süre ve kaynak ihtiyacı tahmininin geçerli değerler ürettiğini doğrular."""
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        m = json.load(f)
    est = s4g.estimate_experiment_resources(m)
    assert est["total_runs"] == 828
    assert 1.0 <= est["estimated_proc_wall_hours"] <= 2.2
    assert est["estimated_time_savings_pct"] > 20.0  # S4-d'ye kıyasla en az %20 tasarruf
    assert "RLIMIT_AS 512 MiB" in est["memory_requirement_per_process"]
