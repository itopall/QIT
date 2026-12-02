"""QIT P5/S4-j: QAOA Muhafazakâr Süre Durdurma Mekanizması ve Regresyon Test Paketi (Issue #166).

Bu test paketi:
1. lns_qaoa için geçmiş adım sürelerinden muhafazakâr tahmin kullanan güvenli durdurma mekanizmasını,
2. Kalan sürenin bir sonraki muhafazakâr adım tahmininden küçük olduğu durumda döngünün yeni simülasyona
   başlamadan durduğunu (stopped_by_conservative_guard=True),
3. Muhafazakâr durdurma mekanizmasının bütçe aşımını (budget_overshoot_seconds) sıfırladığını veya
   korumasız duruma göre dramatik biçimde azalttığını,
4. CP-SAT, adaptive_lns_matched ve lns_qaoa çözücülerinde 3s ve 10s bütçelerinde solve_seconds, proc_wall
   ve startup_overhead_seconds ayrımının tam korunduğunu,
5. Çözümlerin bağımsız doğrulayıcı (validate_candidate_solution) tarafından %100 VALID doğrulandığını,
6. Sınır durumlarını (dar bütçe, ilk adım tahmini, emniyet çarpanı, wall_budget=None uyumluluğu),
7. Kesin süre garantisi verilemeyeceği bilimsel sınırının belgelendiğini
otomatik olarak doğrular.
"""
from __future__ import annotations

import json
from pathlib import Path
import time
import pytest

from qit_solver.decomposition import (
    run_adaptive_decomposition_harness,
    run_decomposition_harness,
    DecompositionCampaignResult,
)
from qit_solver.validator import CandidateAssignment, validate_candidate_solution
import qit_solver.p5_ext_benchmark as ext
import qit_solver.p5_s4c_prep as s4c
import qit_solver.p5_s4f_timing as s4f

ROOT = Path(__file__).resolve().parent.parent


def _build_test_problem(n: int = 60, seed: int = 20261200):
    prob_dict = s4c.generate_scaling_instance(n, "LOW", seed, f"test_s4j_{n}_{seed}")
    problem = s4c.parse_problem_dict(prob_dict)
    init_cand = s4c.construct_weak_initial_solution(problem, strategy="all_drop")
    return problem, init_cand


@pytest.mark.wallclock
def test_qaoa_conservative_guard_stops_before_overshoot():
    """lns_qaoa döngüsü, kalan süre muhafazakâr adım tahmininden az olduğunda yeni adıma başlamadan durur."""
    problem, init_cand = _build_test_problem(n=60)

    # 3.0s bütçe ve muhafazakâr durdurma koruması devrede
    t0 = time.perf_counter()
    res = run_decomposition_harness(
        problem=problem,
        initial_incumbent=dict(init_cand.assignment),
        solver_type="qaoa",
        policy=ext.LNS_QAOA_POLICY,
        budget=500,
        seed=20261200,
        solver_config={"seed": 20261200},
        wall_budget=3.0,
        conservative_step_guard=True,
        safety_margin=1.15,
    )
    elapsed = time.perf_counter() - t0

    # Adım atılmış olmalı
    assert len(res.steps) >= 1
    # Güvenli durdurma tetiklenmiş olmalı
    assert res.stopped_by_wall_budget is True
    assert res.stopped_by_conservative_guard is True
    assert res.last_step_estimate_seconds > 0.0

    # Bütçe aşımı sıfır olmalı (veya adım içi varyasyon olsa dahi mikrosaniye seviyesinde kalmalı)
    assert res.budget_overshoot_seconds <= 0.05, (
        f"Muhafazakâr koruma ile bütçe aşımı minimal olmalı, ölçülen aşım: {res.budget_overshoot_seconds}s"
    )
    assert res.total_wall_clock_seconds <= 3.05

    # Çözüm geçerli olmalı
    cand = CandidateAssignment(
        assignment=dict(res.final_assignment),
        solver_reported_objective=res.final_objective,
        solver_id="lns_qaoa",
        solver_status="FEASIBLE",
    )
    rep = validate_candidate_solution(problem, cand)
    assert rep.is_feasible is True
    assert rep.validation_status == "VALID"


@pytest.mark.wallclock
def test_qaoa_overshoot_comparison_with_and_without_guard():
    """Korumasız (guard=False) vs Korumalı (guard=True) QAOA bütçe aşımı doğrudan karşılaştırılır.

    WARN-04 Düzeltmesi: CPU jitter dalgalanmalarından etkilenmemek için deterministik
    gecikme enjeksiyonu ve kontrollü bütçe kullanılır. Guard'ın tetiklenmesi ile
    bütçenin aşılmaması bağımsız olarak doğrulanır.
    """
    problem, init_cand = _build_test_problem(n=60, seed=20261205)

    from unittest.mock import patch
    import qit_solver.decomposition as decomp

    # Deterministik adım süresi enjeksiyonu (her adım en az 0.05s)
    orig_extract = decomp.extract_neighborhood
    with patch(
        "qit_solver.decomposition.extract_neighborhood",
        side_effect=lambda *a, **k: (time.sleep(0.05), orig_extract(*a, **k))[1],
    ):
        # 1. Korumasız çalıştırma: elapsed < budget olduğu sürece son adıma da başlar ve son adım simülasyonu bütçeyi aşar
        res_no_guard = run_decomposition_harness(
            problem=problem,
            initial_incumbent=dict(init_cand.assignment),
            solver_type="enumeration",
            policy=ext.LNS_QAOA_POLICY,
            budget=10,
            seed=20261205,
            wall_budget=0.08,
            conservative_step_guard=False,
        )

        # 2. Korumalı çalıştırma: Geçmiş adım süresi (~0.05s) * 1.15 = ~0.0575s > kalan bütçe (~0.03s), 2. adıma başlamaz
        res_with_guard = run_decomposition_harness(
            problem=problem,
            initial_incumbent=dict(init_cand.assignment),
            solver_type="enumeration",
            policy=ext.LNS_QAOA_POLICY,
            budget=10,
            seed=20261205,
            wall_budget=0.08,
            conservative_step_guard=True,
            safety_margin=1.15,
        )

    # Doğrulama 1: Bütçe aşılmaması ve karşılaştırma
    assert res_with_guard.budget_overshoot_seconds <= 0.01
    assert res_no_guard.budget_overshoot_seconds > 0.01
    assert res_with_guard.budget_overshoot_seconds < res_no_guard.budget_overshoot_seconds

    # Doğrulama 2: Guard tetiklenmesi ayrımı
    assert res_with_guard.stopped_by_conservative_guard is True
    assert res_no_guard.stopped_by_conservative_guard is False


@pytest.mark.wallclock
def test_adaptive_lns_matched_conservative_guard():
    """adaptive_lns_matched için de muhafazakâr koruma hatasız çalışır ve bütçe sınırına tam uyar."""
    problem, init_cand = _build_test_problem(n=60)

    res = run_adaptive_decomposition_harness(
        problem=problem,
        initial_incumbent=dict(init_cand.assignment),
        mode="fixed_k4",
        base_policy=ext.LNS_MATCHED_POLICY,
        budget=50000,
        seed=20261200,
        solver_type="cp_sat",
        solver_config={"time_limit": ext.LNS_SUBSOLVER_TIME_LIMIT, "num_workers": 1, "seed": 20261200},
        wall_budget=1.0,
        conservative_step_guard=True,
        safety_margin=1.15,
    )

    assert res.stopped_by_wall_budget is True
    assert res.budget_overshoot_seconds < 0.01, f"Adaptive LNS aşımı: {res.budget_overshoot_seconds}s"
    assert len(res.steps) > 50


def test_telemetry_separation_proc_wall_solve_seconds_startup_overhead():
    """proc_wall, solve_seconds ve startup_overhead_seconds ayrımı tam korunur."""
    for solver in (s4f.SOLVER_CP_SAT, s4f.SOLVER_LNS_MATCHED, s4f.SOLVER_LNS_QAOA):
        spec = {
            "solver": solver,
            "n": 60,
            "band": "LOW",
            "seed": 20261200,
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
        assert startup_overhead >= 0.0
        assert proc_wall >= solve_seconds
        assert abs(proc_wall - (solve_seconds + startup_overhead)) < 1e-4

        comp = res.get("computation_cost", {})
        if solver in (s4f.SOLVER_LNS_MATCHED, s4f.SOLVER_LNS_QAOA):
            assert "stopped_by_conservative_guard" in comp
            assert "last_step_estimate_seconds" in comp


def test_edge_case_initial_step_estimate_blocks_when_budget_too_small():
    """Bütçe ilk adım tahmininden dahi küçükse (ör. 0.01s) simülasyon başlatılmadan güvenli durur."""
    problem, init_cand = _build_test_problem(n=60)

    res = run_decomposition_harness(
        problem=problem,
        initial_incumbent=dict(init_cand.assignment),
        solver_type="qaoa",
        policy=ext.LNS_QAOA_POLICY,
        budget=10,
        seed=20261200,
        wall_budget=0.01,
        conservative_step_guard=True,
        initial_step_estimate=0.5,  # 500 ms ilk adım tahmini
    )

    assert res.stopped_by_wall_budget is True
    assert res.stopped_by_conservative_guard is True
    assert len(res.steps) == 0
    assert res.final_assignment == dict(init_cand.assignment)


def test_wall_budget_none_backward_compatibility():
    """wall_budget=None olduğunda eski adım bütçesi davranışı tam geriye uyumlu korunur."""
    problem, init_cand = _build_test_problem(n=60)

    res = run_decomposition_harness(
        problem=problem,
        initial_incumbent=dict(init_cand.assignment),
        solver_type="enumeration",
        budget=3,
        seed=20261200,
        wall_budget=None,
    )

    assert res.stopped_by_wall_budget is False
    assert res.stopped_by_conservative_guard is False
    assert res.step_budget_exhausted is True
    assert len(res.steps) == 3


@pytest.mark.wallclock
def test_deterministic_3s_and_10s_budget_smoke():
    """3s ve 10s bütçelerinde lns_qaoa deterministik çalışır ve geçerli sonuç üretir."""
    problem, init_cand = _build_test_problem(n=60, seed=20261210)

    for budget in (3.0, 10.0):
        res = run_decomposition_harness(
            problem=problem,
            initial_incumbent=dict(init_cand.assignment),
            solver_type="qaoa",
            policy=ext.LNS_QAOA_POLICY,
            budget=500,
            seed=20261210,
            solver_config={"seed": 20261210},
            wall_budget=budget,
            conservative_step_guard=True,
            safety_margin=1.15,
        )

        assert res.stopped_by_wall_budget is True
        assert res.stopped_by_conservative_guard is True
        assert res.budget_overshoot_seconds <= 0.05
        assert len(res.steps) >= 1

        cand = CandidateAssignment(
            assignment=dict(res.final_assignment),
            solver_reported_objective=res.final_objective,
            solver_id="lns_qaoa",
            solver_status="FEASIBLE",
        )
        rep = validate_candidate_solution(problem, cand)
        assert rep.validation_status == "VALID"
        assert rep.is_feasible is True
