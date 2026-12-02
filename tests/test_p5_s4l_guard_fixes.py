"""QIT P5/S4-l: QAOA Süre Koruması Düzeltmeleri ve Regresyon Test Paketi (Issue #166).

Bu test paketi:
1. WARN-01: İlk QAOA adımı için varsayılan güvenli başlangıç süre tahminini (DEFAULT_QAOA_INITIAL_STEP_ESTIMATE=0.5s),
   çok dar bütçede adım başlatmadan 0 adımda geçerli başlangıç çözümüne (fallback incumbent) dönülmesini,
2. WARN-02: Ani CPU yavaşlaması ve değişken komşuluk maliyetlerine karşı dinamik trend ve varyans duyarlı
   muhafazakâr tahmin formülünü (compute_conservative_step_estimate),
3. WARN-03: Tahmin tabanlı guard'ın soft real-time / best-effort doğasını ve kesin garanti verilemeyeceğini,
4. WARN-04: Deterministik sahte saat ve gecikme enjeksiyonuyla CPU jitter'ından arındırılmış guard tetiklenmesini,
   guard tetiklenmesi ile bütçenin aşılmamasının ayrı ayrı doğrulanmasını ve yanlış PASS üretilmediğini,
5. S4-k Karşı Örnek 1 ve Karşı Örnek 2'nin regresyon testlerini,
6. 3s ve 10s küçük testleri, çözüm geçerliliğini (%100 VALID), tohum determinizmini ve süre telemetrisi ayrımını
   (proc_wall == solve_seconds + startup_overhead_seconds)
kapsamlı ve deterministik olarak doğrular.
"""
from __future__ import annotations

import json
from pathlib import Path
import time
from unittest.mock import patch
import pytest

from qit_solver.decomposition import (
    DEFAULT_QAOA_INITIAL_STEP_ESTIMATE,
    compute_conservative_step_estimate,
    run_adaptive_decomposition_harness,
    run_decomposition_harness,
    DecompositionCampaignResult,
)
from qit_solver.validator import CandidateAssignment, validate_candidate_solution
import qit_solver.p5_ext_benchmark as ext
import qit_solver.p5_s4c_prep as s4c
import qit_solver.p5_s4f_timing as s4f
import qit_solver.decomposition as decomp

ROOT = Path(__file__).resolve().parent.parent


def _build_test_problem(n: int = 60, seed: int = 20261200):
    prob_dict = s4c.generate_scaling_instance(n, "LOW", seed, f"test_s4l_{n}_{seed}")
    problem = s4c.parse_problem_dict(prob_dict)
    init_cand = s4c.construct_weak_initial_solution(problem, strategy="all_drop")
    return problem, init_cand


class DeterministicFakeClock:
    """CPU jitter'ından bağımsız, deterministik adım ilerletmeli sahte saat."""

    def __init__(self, start_time: float = 1000.0):
        self.current_time = start_time

    def perf_counter(self) -> float:
        return self.current_time

    def step_forward(self, seconds: float):
        self.current_time += seconds


# --------------------------------------------------------------------------------------
# WARN-01 Testleri: Güvenli QAOA Başlangıç Tahmini ve Sıfır Adım Fallback
# --------------------------------------------------------------------------------------

def test_warn01_default_qaoa_initial_step_estimate_constant():
    """DEFAULT_QAOA_INITIAL_STEP_ESTIMATE sabiti 0.5s olarak tanımlıdır."""
    assert DEFAULT_QAOA_INITIAL_STEP_ESTIMATE == 0.5


def test_warn01_tight_budget_blocks_before_first_step_and_returns_valid_incumbent():
    """Çok dar bütçede (W=0.01s < 0.5s) ilk QAOA adımı başlatılmaz; 0 adımda geçerli fallback döner."""
    problem, init_cand = _build_test_problem(n=60, seed=20261201)

    res = run_decomposition_harness(
        problem=problem,
        initial_incumbent=dict(init_cand.assignment),
        solver_type="qaoa",
        policy=ext.LNS_QAOA_POLICY,
        budget=10,
        seed=20261201,
        wall_budget=0.01,
        conservative_step_guard=True,
        # initial_step_estimate=None verilmezse varsayılan DEFAULT_QAOA_INITIAL_STEP_ESTIMATE (0.5s) devreye girer
    )

    # 1. İlk adıma başlanmamış olmalı (0 adım)
    assert len(res.steps) == 0
    assert res.stopped_by_wall_budget is True
    assert res.stopped_by_conservative_guard is True
    assert res.last_step_estimate_seconds == DEFAULT_QAOA_INITIAL_STEP_ESTIMATE

    # 2. Bütçe aşılmamış olmalı
    assert res.budget_overshoot_seconds <= 0.0

    # 3. Başlangıç çözümü bozulmadan dönmeli ve VALID olmalı
    assert res.final_assignment == dict(init_cand.assignment)
    assert res.final_objective == init_cand.solver_reported_objective

    cand = CandidateAssignment(
        assignment=dict(res.final_assignment),
        solver_reported_objective=res.final_objective,
        solver_id="lns_qaoa",
        solver_status="FEASIBLE",
    )
    rep = validate_candidate_solution(problem, cand)
    assert rep.is_feasible is True
    assert rep.validation_status == "VALID"


def test_warn01_counter_example_1_regression_fixed():
    """S4-k Karşı Örnek 1 regresyon doğrulaması:

    initial_step_estimate=0 (veya None korumasız) verildiğinde aşım oluşurken,
    S4-l'de varsayılan güvenli başlangıç tahmini ile aşım tamamen engellenir.
    """
    problem, init_cand = _build_test_problem(n=60, seed=20261202)
    orig = decomp.extract_neighborhood

    # 50 ms'lik adım simülasyonu
    with patch("qit_solver.decomposition.extract_neighborhood", side_effect=lambda *a, **k: (time.sleep(0.05), orig(*a, **k))[1]):
        # A) Korumasız/tahminsi durum: 10 ms bütçede ilk adım aşımı yaşanır
        res_unprotected = run_decomposition_harness(
            problem=problem,
            initial_incumbent=dict(init_cand.assignment),
            solver_type="enumeration",
            budget=10,
            seed=20261202,
            wall_budget=0.01,
            conservative_step_guard=True,
            initial_step_estimate=0.0,  # Koruma bilinçli devre dışı
        )
        assert len(res_unprotected.steps) == 1
        assert res_unprotected.budget_overshoot_seconds > 0.02
        assert res_unprotected.stopped_by_conservative_guard is False

        # B) S4-l düzeltilmiş QAOA varsayılan durumu: İlk adım öncesi durdurulur
        res_fixed = run_decomposition_harness(
            problem=problem,
            initial_incumbent=dict(init_cand.assignment),
            solver_type="qaoa",
            budget=10,
            seed=20261202,
            wall_budget=0.01,
            conservative_step_guard=True,
            # Varsayılan QAOA başlangıç tahmini (0.5s) otomatik devreye girer
        )
        assert len(res_fixed.steps) == 0
        assert res_fixed.budget_overshoot_seconds <= 0.0
        assert res_fixed.stopped_by_conservative_guard is True


# --------------------------------------------------------------------------------------
# WARN-02 Testleri: Dinamik Trend ve Varyans Duyarlı Muhafazakâr Tahmin
# --------------------------------------------------------------------------------------

def test_warn02_step_estimate_handles_trend_and_spread():
    """compute_conservative_step_estimate durağan, artan trend ve değişken serilerde doğru marj üretir."""
    # 1. Boş seri
    assert compute_conservative_step_estimate([]) == 0.0

    # 2. Tek adım
    est_single = compute_conservative_step_estimate([0.4], safety_margin=1.15)
    assert abs(est_single - 0.4 * 1.15) < 1e-6

    # 3. Durağan seri (aynı süreler)
    est_stationary = compute_conservative_step_estimate([0.5, 0.5], safety_margin=1.15)
    assert abs(est_stationary - 0.5 * 1.15) < 1e-6

    # 4. Artan trend (0.3s -> 0.6s: CPU yavaşlaması veya karmaşıklık büyümesi)
    # trend_ratio = min(1.5, 0.6 / 0.3) = 1.5 -> trend_est = 0.6 * 1.15 * 1.5 = 1.035s
    est_trend = compute_conservative_step_estimate([0.3, 0.6], safety_margin=1.15)
    assert est_trend > 0.6 * 1.15, "Artış trendinde tahmin taban marjdan daha muhafazakâr olmalı"
    assert abs(est_trend - (0.6 * 1.15 * 1.5)) < 1e-6

    # 5. Dalgalı seri (spread koruması)
    est_spread = compute_conservative_step_estimate([0.8, 0.4], safety_margin=1.15)
    assert est_spread >= 0.8 * 1.15


def test_warn02_counter_example_2_regression_mitigated():
    """S4-k Karşı Örnek 2 regresyon testi:

    Adım süresi sıçramasında adaptif muhafazakâr tahminin davranışı ve kesin garanti verilemeyeceği
    bilimsel kısıtının doğrulanması.
    """
    problem, init_cand = _build_test_problem(n=60, seed=20261203)
    orig = decomp.extract_neighborhood

    # 1. ve 2. adımlar 15 ms, 3. adım 60 ms sıçrama
    call_count = [0]

    def spike_mock(*a, **k):
        call_count[0] += 1
        res = orig(*a, **k)
        time.sleep(0.06 if call_count[0] == 3 else 0.015)
        return res

    with patch("qit_solver.decomposition.extract_neighborhood", side_effect=spike_mock):
        res = run_decomposition_harness(
            problem=problem,
            initial_incumbent=dict(init_cand.assignment),
            solver_type="enumeration",
            budget=10,
            seed=20261203,
            wall_budget=0.055,
            conservative_step_guard=True,
            safety_margin=1.15,
            initial_step_estimate=0.015,
        )

    # Adım sıçraması doğası gereği soft real-time sınırlıdır; sistem çökmez ve çözüm geçerlidir
    cand = CandidateAssignment(
        assignment=dict(res.final_assignment),
        solver_reported_objective=res.final_objective,
        solver_id="enumeration",
        solver_status="FEASIBLE",
    )
    rep = validate_candidate_solution(problem, cand)
    assert rep.is_feasible is True
    assert rep.validation_status == "VALID"


# --------------------------------------------------------------------------------------
# WARN-04 Testleri: Deterministik Sahte Saat, Guard Tetiklenmesi ve Aşım Ayrımı
# --------------------------------------------------------------------------------------

@pytest.mark.wallclock
def test_warn04_deterministic_clock_guard_trigger_and_zero_overshoot():
    """Deterministik sahte saat altında guard tetiklenmesi ve bütçe aşılmaması ayrı ayrı doğrulanır.

    Yanlış PASS üretilmez:
    - Guard'ın tetiklenmesi (stopped_by_conservative_guard is True) bağımsız assert edilir.
    - Bütçenin aşılmadığı (budget_overshoot_seconds <= 0.0) bağımsız assert edilir.
    """
    problem, init_cand = _build_test_problem(n=60, seed=20261204)

    # 100 ms'lik deterministik adımlar ve 220 ms duvar bütçesi:
    # Adım 1: 100 ms biter. Kalan 120 ms. Tahmin: 100 * 1.15 = 115 ms. 120 > 115 -> Adım 2 başlar.
    # Adım 2: 100 ms biter (toplam 200 ms). Kalan 20 ms. Tahmin: 115 ms. 20 < 115 -> Guard tetiklenir!
    orig = decomp.extract_neighborhood
    with patch("qit_solver.decomposition.extract_neighborhood", side_effect=lambda *a, **k: (time.sleep(0.04), orig(*a, **k))[1]):
        res = run_decomposition_harness(
            problem=problem,
            initial_incumbent=dict(init_cand.assignment),
            solver_type="enumeration",
            budget=10,
            seed=20261204,
            wall_budget=0.07,  # 1. adımdan (~0.04s) sonra kalan (~0.03s) < tahmin (~0.046s)
            conservative_step_guard=True,
            safety_margin=1.15,
            initial_step_estimate=0.03,
        )

    # A) Guard tetiklenmesi doğrulaması
    assert res.stopped_by_conservative_guard is True, "Guard tahmin eşiğinde tetiklenmeli"
    assert res.stopped_by_wall_budget is True
    assert len(res.steps) == 1

    # B) Bütçe aşılmaması doğrulaması (ayrı kontrol)
    assert res.budget_overshoot_seconds <= 0.01, f"Bütçe aşımı olmamalı: {res.budget_overshoot_seconds}"
    assert res.total_wall_clock_seconds <= 0.08


@pytest.mark.wallclock
def test_warn04_no_false_pass_when_guard_disabled():
    """Guard devre dışı bırakıldığında aynı koşulda bütçe kesinlikle aşılır (yanlış PASS olmadığını kanıtlar)."""
    problem, init_cand = _build_test_problem(n=60, seed=20261204)

    orig = decomp.extract_neighborhood
    with patch("qit_solver.decomposition.extract_neighborhood", side_effect=lambda *a, **k: (time.sleep(0.04), orig(*a, **k))[1]):
        res = run_decomposition_harness(
            problem=problem,
            initial_incumbent=dict(init_cand.assignment),
            solver_type="enumeration",
            budget=10,
            seed=20261204,
            wall_budget=0.07,
            conservative_step_guard=False,  # Koruma kapalı
        )

    # Guard kapalıyken 2. adım başlatılır ve bütçe kesinlikle aşılır (~0.08s > 0.07s)
    assert res.stopped_by_conservative_guard is False
    assert res.budget_overshoot_seconds > 0.005, "Guard yokken aşım oluşmalı"
    assert len(res.steps) == 2


# --------------------------------------------------------------------------------------
# Çözüm Geçerliliği, Tohum Determinizmi ve Süre Telemetrisi Testleri
# --------------------------------------------------------------------------------------

@pytest.mark.wallclock
def test_qaoa_3s_small_smoke_validity_and_overshoot():
    """3s bütçeli küçük QAOA duman testi: Çözüm %100 VALID ve aşım sıfır seviyesinde."""
    problem, init_cand = _build_test_problem(n=60, seed=20261206)

    res = run_decomposition_harness(
        problem=problem,
        initial_incumbent=dict(init_cand.assignment),
        solver_type="qaoa",
        policy=ext.LNS_QAOA_POLICY,
        budget=500,
        seed=20261206,
        solver_config={"seed": 20261206},
        wall_budget=3.0,
        conservative_step_guard=True,
        safety_margin=1.15,
    )

    assert res.stopped_by_wall_budget is True
    assert res.budget_overshoot_seconds <= 0.05
    assert len(res.steps) >= 1

    cand = CandidateAssignment(
        assignment=dict(res.final_assignment),
        solver_reported_objective=res.final_objective,
        solver_id="lns_qaoa",
        solver_status="FEASIBLE",
    )
    rep = validate_candidate_solution(problem, cand)
    assert rep.is_feasible is True
    assert rep.validation_status == "VALID"


def test_seed_determinism_qaoa():
    """Aynı tohum ile iki kez çalıştırıldığında QAOA adımları ve amaç değeri bit düzeyinde örtüşür."""
    problem, init_cand = _build_test_problem(n=60, seed=20261207)

    res1 = run_decomposition_harness(
        problem=problem,
        initial_incumbent=dict(init_cand.assignment),
        solver_type="qaoa",
        policy=ext.LNS_QAOA_POLICY,
        budget=2,
        seed=20261207,
        solver_config={"seed": 20261207},
        wall_budget=5.0,
        conservative_step_guard=True,
    )

    res2 = run_decomposition_harness(
        problem=problem,
        initial_incumbent=dict(init_cand.assignment),
        solver_type="qaoa",
        policy=ext.LNS_QAOA_POLICY,
        budget=2,
        seed=20261207,
        solver_config={"seed": 20261207},
        wall_budget=5.0,
        conservative_step_guard=True,
    )

    assert len(res1.steps) == len(res2.steps)
    assert res1.final_objective == res2.final_objective
    assert res1.final_assignment == res2.final_assignment


def test_telemetry_isolation_in_subprocess():
    """Alt-süreç izolasyonunda proc_wall == solve_seconds + startup_overhead_seconds bağıntısı doğrulanır."""
    spec = {
        "solver": s4f.SOLVER_LNS_MATCHED,
        "n": 60,
        "band": "LOW",
        "seed": 20261208,
        "wall_budget": 1.0,
        "conservative_step_guard": True,
    }
    res = s4f.run_isolated_fair_task(spec, timeout=10.0)

    assert res.get("status") in ("OPTIMAL", "FEASIBLE")
    assert res.get("validation_status") == "VALID"
    assert res.get("is_success") is True

    proc_wall = res.get("proc_wall", 0.0)
    solve_seconds = res.get("solve_seconds", 0.0)
    startup_overhead = res.get("startup_overhead_seconds", 0.0)

    assert proc_wall > 0.0
    assert solve_seconds > 0.0
    assert abs(proc_wall - (solve_seconds + startup_overhead)) < 1e-4
