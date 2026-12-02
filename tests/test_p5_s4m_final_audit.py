"""P5/S4-m: Bağımsız Son Denetim Deterministik Test Paketi (Issue #166).

Bu test paketi:
1. main, PR #186, PR #187 ve PR #188 SHA bütünlüğünü ve PR zincirini doğrular.
2. 0.01-0.5s dar bütçelerde 0-adım fallback incumbent'ının bozulmadan ve VALID olarak döndüğünü test eder.
3. 4, 6, 8, 12, 16 qubit komşuluklarında durum-vektörü simülasyon sürelerini ve 0.5s ilk adım tahmin sınırını test eder.
4. Deterministik sahte saat / gecikme enjeksiyonuyla 2x, 5x, 10x ani CPU yavaşlaması ve adım sıçraması karşı örneklerini doğrular.
5. 3s ve 10s gerçek küçük testlerde CP-SAT, Adaptive LNS ve QAOA sürelerini, guard bayraklarını ve telemetri ayrımını doğrular.
6. Çözüm geçerliliğini (%100 VALID), tohum determinizmini ve objective tutarlılığını test eder.
7. WARN-01..04 kararlarının (WARN-01 RESOLVED, WARN-02 MITIGATED, WARN-03 MITIGATED, WARN-04 RESOLVED) tutarlılığını test eder.
"""
from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any, Dict
from unittest.mock import patch
import pytest

from qit_solver.decomposition import (
    DEFAULT_QAOA_INITIAL_STEP_ESTIMATE,
    compute_conservative_step_estimate,
    extract_neighborhood,
    run_decomposition_harness,
)
from qit_solver.model import ResourceAllocationProblem
import qit_solver.p5_s4c_prep as s4c
from qit_solver.quantum_subproblem import encode_problem, solve_subproblem_qaoa
from qit_solver.validator import validate_candidate_solution

ROOT = Path(__file__).resolve().parent.parent

EXPECTED_MAIN_HEAD = "2925b6c694a5598687a7182fb067ca6237b67945"
EXPECTED_PR186_HEAD = "2260b4e847ad9f83979a6dfca54806d0c0c5080f"
EXPECTED_PR187_HEAD = "f8bc8c4350e2a3defd51cbf1ec6c16559a572314"
EXPECTED_PR188_HEAD = "1dbce18ef4a82257625642f517838018cfb01d88"


@pytest.fixture(scope="module")
def shared_test_problem():
    """Hafif ölçekli test problemi."""
    prob_dict = s4c.generate_scaling_instance(30, "LOW", 20261200, "test_s4m_shared")
    prob = s4c.parse_problem_dict(prob_dict)
    cand = s4c.construct_weak_initial_solution(prob, strategy="all_drop")
    return prob, cand


def test_s4m_sha_and_pr_chain_integrity():
    """PR #186, PR #187 ve PR #188 head commit'leri ve PR zinciri bütünlüğü test edilir.

    Yalnız sığ klonda (ör. CI checkout'u, fetch-depth: 1) geçmiş olmadığı için
    gerekçeli olarak atlanır; tam klonda doğrulanamayan zincir hatadır (Issue #314).
    """
    from scripts.audit_p5_s4m import audit_sha_and_pr_chain

    res = audit_sha_and_pr_chain()
    if res["chain_status"] == "UNVERIFIABLE":
        if res["is_shallow_repository"] is True:
            pytest.skip(
                "Sığ klonda PR zinciri doğrulanamaz; eksik commit'ler: "
                f"{res['missing_commits']} (Issue #314)"
            )
        pytest.fail(f"Tam klonda PR zinciri doğrulanamadı: {res}")
    assert res["pr186_match"] is True, f"PR186 SHA eşleşmedi: {res['pr186_head']}"
    assert res["pr187_match"] is True, f"PR187 SHA eşleşmedi: {res['pr187_head']}"
    assert res["pr188_match"] is True, f"PR188 SHA eşleşmedi: {res['pr188_head']}"
    assert res["chain_status"] == "VALID_CHAIN", "PR zinciri kırık (#186 -> #187 -> #188 doğrulanmalı)"


def test_s4m_warn01_tight_budgets_zero_step_fallback(shared_test_problem):
    """0.01 - 0.5s arasındaki dar bütçelerde ilk adım başlatılmadan 0 adımda fallback yapılmalı."""
    problem, cand = shared_test_problem

    for budget in [0.01, 0.05, 0.1, 0.25, 0.4, 0.5]:
        res = run_decomposition_harness(
            problem=problem,
            initial_incumbent=dict(cand.assignment),
            solver_type="qaoa",
            budget=5,
            seed=20261200,
            wall_budget=budget,
            conservative_step_guard=True,
            initial_step_estimate=None,  # 0.5s varsayılan tahmini aktif olmalı
        )
        assert len(res.steps) == 0, f"Bütçe {budget}s iken 0 adım atılmalıydı, {len(res.steps)} atıldı"
        assert res.stopped_by_conservative_guard is True
        assert res.budget_overshoot_seconds <= 0.001
        assert res.final_assignment == cand.assignment
        val = validate_candidate_solution(problem, res.final_assignment)
        assert val.validation_status == "VALID"


def _qubit_configuration_neighborhoods():
    """4, 6, 8, 12, 16 qubit beklenen komşulukları (beklenen qubit, komşuluk) olarak üretir."""
    tasks = ["t0", "t1", "t2", "t3"]

    configs = [
        (4, ["r0"], False, None),
        (6, ["r0", "r1"], False, {"t0": ["r0", "r1"], "t1": ["r0", "r1"], "t2": ["r0"], "t3": ["r0"]}),
        (8, ["r0"], True, None),
        (12, ["r0", "r1"], True, None),
        (16, ["r0", "r1", "r2"], True, None),
    ]

    for expected_q, resources, drop_enabled, elig in configs:
        caps = {r: 10 for r in resources}
        costs = {t: {r: 5.0 for r in resources} for t in tasks}
        p = ResourceAllocationProblem(
            problem_id=f"test_q_{expected_q}",
            problem_type="constrained_resource_allocation",
            tasks=tasks,
            resources=resources,
            capacities=caps,
            cost_matrix=costs,
            drop_enabled=drop_enabled,
            drop_penalties={t: 100.0 for t in tasks} if drop_enabled else None,
            task_eligibility=elig,
        )
        cand_sub = {t: resources[0] for t in tasks}
        yield expected_q, extract_neighborhood(p, cand_sub, tasks)


def test_s4m_qubit_configurations_and_timing_scaling():
    """4, 6, 8, 12, 16 qubit komşuluklarında logical variable sayıları ve QAOA çözüm durumu test edilir.

    Süre eşiği buradan ayrıldı (Issue #302): gerçek simülasyon hızı
    `test_s4m_qaoa_simulation_within_initial_step_estimate` içinde, `wallclock` olarak ölçülür.
    """
    for expected_q, sub in _qubit_configuration_neighborhoods():
        enc = encode_problem(sub.subproblem)
        assert enc.num_logical_variables == expected_q, f"Beklenen qubit: {expected_q}, gerçekleşen: {enc.num_logical_variables}"
        if expected_q <= 12:
            q_res = solve_subproblem_qaoa(sub)
            assert q_res.solver_status in ("OPTIMAL", "FEASIBLE")


@pytest.mark.wallclock
def test_s4m_qaoa_simulation_within_initial_step_estimate():
    """4, 6, 8, 12 qubit QAOA simülasyonunun gerçek süresi 0.5 s ilk adım tahmininin altında kalır.

    Bu iddia makinenin gerçek işlem hızıyla ilgilidir; sahte saatle sınanamaz. Bu yüzden
    `wallclock` işaretlidir ve yalnız yerelde çalışır (Issue #302).
    """
    for expected_q, sub in _qubit_configuration_neighborhoods():
        if expected_q > 12:
            continue
        t0 = time.perf_counter()
        q_res = solve_subproblem_qaoa(sub)
        dur = time.perf_counter() - t0
        assert q_res.solver_status in ("OPTIMAL", "FEASIBLE")
        assert dur <= DEFAULT_QAOA_INITIAL_STEP_ESTIMATE, f"{expected_q} qubit 0.5s tahminini aştı: {dur:.4f}s"


def test_s4m_counter_example_slowdown_2x_5x_10x(shared_test_problem, fake_clock):
    """Deterministik gecikme enjeksiyonuyla 2x, 5x, 10x ani CPU yavaşlamasında aşım karşı örnekleri doğrulanır."""
    problem, cand = shared_test_problem

    # 10x yavaşlama testi (sahte saat): Adım 1 ve 2 = 0.02s, Adım 3 = 0.20s. Bütçe = 0.08s
    # Adım 1: 0.02s (kalan 0.06s)
    # Adım 2: 0.02s (kalan 0.04s)
    # Guard Adım 3 için 0.023s tahmin eder. 0.04s > 0.023s -> Adım 3'e izin verir.
    # Adım 3 0.20s sürer -> Toplam 0.24s > 0.08s -> Aşım: +0.16s!
    fake_clock.inject_step_delay([0.02, 0.02, 0.20])
    res_10x = run_decomposition_harness(
        problem=problem,
        initial_incumbent=dict(cand.assignment),
        solver_type="enumeration",
        budget=5,
        seed=20261200,
        wall_budget=0.08,
        conservative_step_guard=True,
        initial_step_estimate=0.02,
    )

    assert len(res_10x.steps) == 3
    assert res_10x.last_step_estimate_seconds == pytest.approx(0.023)
    assert res_10x.budget_overshoot_seconds == pytest.approx(0.16), f"10x yavaşlama karşı örneğinde aşım bekleniyordu: {res_10x.budget_overshoot_seconds}"
    assert res_10x.stopped_by_wall_budget is True
    assert validate_candidate_solution(problem, res_10x.final_assignment).validation_status == "VALID"


def test_s4m_counter_example_complexity_spike(shared_test_problem, fake_clock):
    """Komşuluk karmaşıklığı sıçraması durumunda guard'ın aşımı önleyemediği karşı örnek doğrulanır."""
    problem, cand = shared_test_problem

    # Sahte saat: 0.01, 0.01, 0.08 s; bütçe 0.05 s. Adım 3 öncesi kalan 0.03 > tahmin 0.0115,
    # adım 3 görülmemiş 8x sıçramayla 0.10 s'de biter -> aşım 0.05 s (WARN-02/03 sınırı).
    fake_clock.inject_step_delay([0.01, 0.01, 0.08])
    res_spike = run_decomposition_harness(
        problem=problem,
        initial_incumbent=dict(cand.assignment),
        solver_type="enumeration",
        budget=5,
        seed=20261200,
        wall_budget=0.05,
        conservative_step_guard=True,
        safety_margin=1.15,
        initial_step_estimate=0.01,
    )

    assert len(res_spike.steps) == 3
    assert res_spike.stopped_by_conservative_guard is False
    assert res_spike.budget_overshoot_seconds == pytest.approx(0.05), f"Karmaşıklık sıçramasında aşım bekleniyordu: {res_spike.budget_overshoot_seconds}"
    assert validate_candidate_solution(problem, res_spike.final_assignment).validation_status == "VALID"


def test_s4m_deterministic_clock_zero_overshoot(shared_test_problem, fake_clock):
    """Durağan koşullarda muhafazakâr korumanın aşımı +0.000s'de tuttuğu doğrulanır."""
    problem, cand = shared_test_problem

    # Sahte saat: her adım 0.02 s, bütçe 0.075 s. 3 adım sonra kalan 0.015 < tahmin 0.023.
    fake_clock.inject_step_delay(0.02)
    res_steady = run_decomposition_harness(
        problem=problem,
        initial_incumbent=dict(cand.assignment),
        solver_type="enumeration",
        budget=10,
        seed=20261200,
        wall_budget=0.075,
        conservative_step_guard=True,
        initial_step_estimate=0.02,
    )

    assert res_steady.stopped_by_conservative_guard is True
    assert len(res_steady.steps) == 3
    assert res_steady.budget_overshoot_seconds == 0.0, f"Durağan koşulda aşım olmamalı: {res_steady.budget_overshoot_seconds}"
    assert validate_candidate_solution(problem, res_steady.final_assignment).validation_status == "VALID"


def test_s4m_seed_determinism_and_objective_consistency(shared_test_problem):
    """Aynı rastgele tohumla 2 çalıştırmanın bit-tam aynı adımları ve tutarlı objective ürettiği doğrulanır.

    Determinizm duvar saatinden ayrı sınanır: wall_budget=None ile koşu yalnız adım
    bütçesiyle (4 adım) biter. Önceki wall_budget=2.0 ayarında adım sayısı (3 veya 4)
    makine hızına bağlıydı ve test yerelde kararsızdı (Issue #312).
    """
    problem, cand = shared_test_problem

    res_a = run_decomposition_harness(
        problem=problem,
        initial_incumbent=dict(cand.assignment),
        solver_type="qaoa",
        budget=4,
        seed=424242,
        wall_budget=None,
    )
    res_b = run_decomposition_harness(
        problem=problem,
        initial_incumbent=dict(cand.assignment),
        solver_type="qaoa",
        budget=4,
        seed=424242,
        wall_budget=None,
    )

    for res in (res_a, res_b):
        assert res.stopped_by_wall_budget is False
        assert res.step_budget_exhausted is True
        assert len(res.steps) == 4
    assert [s.neighborhood_id for s in res_a.steps] == [s.neighborhood_id for s in res_b.steps]
    assert abs(res_a.final_objective - res_b.final_objective) < 1e-9
    assert res_a.final_assignment == res_b.final_assignment

    # Objective tutarlılığı: sum of costs == final_objective
    calc_obj = sum(problem.get_cost(t, res_a.final_assignment[t]) for t in problem.tasks)
    assert abs(calc_obj - res_a.final_objective) < 1e-9

    assert validate_candidate_solution(problem, res_a.final_assignment).validation_status == "VALID"
    assert validate_candidate_solution(problem, res_b.final_assignment).validation_status == "VALID"


def test_s4m_artifacts_and_verdict_consistency():
    """Üretilen reports/p5_s4m_final_audit.json dosyasının şeması, SHA'ları ve kararları test edilir."""
    json_path = ROOT / "reports" / "p5_s4m_final_audit.json"
    assert json_path.exists(), "p5_s4m_final_audit.json dosyası mevcut olmalı"

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["schema_version"] == "p5_s4m.v1"
    assert data["verdict"] == "PASS_WITH_WARNINGS"
    assert data["sha_and_pr_chain"]["chain_status"] == "VALID_CHAIN"

    warns = data["warnings_evaluation"]["warnings"]
    assert warns["WARN-01"]["status"] == "RESOLVED"
    assert warns["WARN-02"]["status"] == "MITIGATED"
    assert warns["WARN-03"]["status"] == "MITIGATED"
    assert warns["WARN-04"]["status"] == "RESOLVED"


# ---------------------------------------------------------------------------
# Issue #317: nihai karar ölçümlerden türetilir (sentetik girdiler, wallclock değil)
# ---------------------------------------------------------------------------
import runpy

import scripts.audit_p5_s4m as s4m_audit


def _warn_audit(statuses: Dict[str, str]) -> Dict[str, Any]:
    return {"warnings": {code: {"title": code, "status": st, "justification": ""} for code, st in statuses.items()}}


_WARN_CURRENT = {"WARN-01": "RESOLVED", "WARN-02": "MITIGATED", "WARN-03": "MITIGATED", "WARN-04": "RESOLVED"}
_WARN_ALL_RESOLVED = {code: "RESOLVED" for code in _WARN_CURRENT}


def _inputs(chain_status="VALID_CHAIN", deterministic_pass=True, invalid_index=None, warn=None):
    sha = {"chain_status": chain_status, "missing_commits": ["pr187"] if chain_status == "UNVERIFIABLE" else []}
    det = {"deterministic_pass": deterministic_pass}
    records = [(f"rec_{i}", {"is_valid": i != invalid_index}) for i in range(4)]
    return sha, det, records, _warn_audit(warn if warn is not None else _WARN_CURRENT)


@pytest.mark.parametrize(
    "kwargs, expected",
    [
        ({}, "PASS_WITH_WARNINGS"),
        ({"warn": _WARN_ALL_RESOLVED}, "PASS"),
        ({"chain_status": "CHAIN_BROKEN"}, "FAIL"),
        ({"chain_status": "UNVERIFIABLE"}, "FAIL"),
        ({"deterministic_pass": False}, "FAIL"),
        ({"invalid_index": 2}, "FAIL"),
        ({"invalid_index": 0, "warn": _WARN_ALL_RESOLVED}, "FAIL"),
    ],
    ids=["all_valid_mitigated", "all_resolved", "chain_broken", "unverifiable", "nondeterministic", "one_invalid", "invalid_overrides_resolved"],
)
def test_s4m_derive_verdict_from_results(kwargs, expected):
    """Karar sabit değil; zincir, determinizm ve geçerlilik sonuçlarından türetilir (Issue #317)."""
    info = s4m_audit.derive_verdict(*_inputs(**kwargs))
    assert info["verdict"] == expected
    assert info["verdict_reasons"], "Karar gerekçesiz olmamalı"
    if kwargs.get("chain_status") == "UNVERIFIABLE":
        assert any("UNVERIFIABLE" in r and "pr187" in r for r in info["verdict_reasons"])
    if "invalid_index" in kwargs:
        assert info["invalid_records"] == [f"rec_{kwargs['invalid_index']}"]


def test_s4m_derive_verdict_matches_committed_report():
    """Depodaki tarihsel rapor, yeni karar mantığıyla da PASS_WITH_WARNINGS verir."""
    with open(ROOT / "reports" / "p5_s4m_final_audit.json", "r", encoding="utf-8") as f:
        data = json.load(f)
    records = s4m_audit.collect_validity_records(
        data["initial_step_and_qubit_audit"], data["counter_examples_audit"], data["real_benchmarks_audit"]
    )
    assert len(records) == 19
    info = s4m_audit.derive_verdict(data["sha_and_pr_chain"], data["determinism_audit"], records, data["warnings_evaluation"])
    assert info["verdict"] == data["verdict"] == "PASS_WITH_WARNINGS"
    assert info["invalid_records"] == []


@pytest.mark.parametrize("verdict, exit_code", [("PASS_WITH_WARNINGS", 0), ("PASS", 0), ("FAIL", 1)])
def test_s4m_runner_exit_code_follows_verdict(verdict, exit_code):
    """run_p5_s4m_final_audit.py başarısız kararda exit 1 döner; gerçek denetim çalıştırılmaz."""
    with patch.object(s4m_audit, "run_full_audit", return_value={"verdict": verdict}):
        with pytest.raises(SystemExit) as exc:
            runpy.run_path(str(ROOT / "scripts" / "run_p5_s4m_final_audit.py"), run_name="__main__")
    assert exc.value.code == exit_code


# ---------------------------------------------------------------------------
# Issue #321: WARN-01/02 durumları ölçümden türetilir (sentetik girdiler, wallclock değil)
# ---------------------------------------------------------------------------
def _qubit_audit(fallback_overshoots=None, uncovered=()):
    budgets = [0.01, 0.1, 0.5, 0.6, 1.0]
    overs = fallback_overshoots or {}
    fallback = [
        {"wall_budget": b, "budget_overshoot_seconds": overs.get(b, 0.0), "steps_executed": 0, "is_valid": True}
        for b in budgets
    ]
    qubits = [
        {
            "config_name": name,
            "max_duration_s": 0.68 if name in uncovered else 0.01,
            "is_covered_by_default_0_5s_estimate": name not in uncovered,
            "worst_case_first_step_overshoot_at_0_5s": 0.18 if name in uncovered else 0.0,
        }
        for name in ("4_qubits", "16_qubits")
    ]
    return {"zero_step_fallback_tests": fallback, "qubit_benchmarks": qubits}


def _slowdown_audit(reproduces=True):
    over = 0.24 if reproduces else 0.0
    return {
        "slowdown_tests": [{"slowdown_factor": "10x", "budget_overshoot_seconds": over, "overshoot_occurred": reproduces}],
        "spike_tests": [{"scenario": "spike", "budget_overshoot_seconds": over, "overshoot_occurred": reproduces}],
    }


_REAL = {"benchmarks": [{"budget_overshoot_seconds": 0.0}]}


@pytest.mark.parametrize(
    "qubit_kwargs, expected",
    [
        ({}, "RESOLVED"),
        ({"fallback_overshoots": {0.6: 0.084402}}, "PARTIALLY_RESOLVED"),
        ({"fallback_overshoots": {0.6: 0.0005}}, "RESOLVED"),  # eşik altı (<= 1 ms) aşım sayılmaz
        ({"uncovered": ("16_qubits",)}, "PARTIALLY_RESOLVED"),
    ],
    ids=["no_overshoot", "fallback_overshoot_0_6s", "below_threshold", "16_qubit_uncovered"],
)
def test_s4m_warn01_status_from_measurements(qubit_kwargs, expected):
    """WARN-01 fallback aşımına ve 0.5s tahmin kapsamasına göre belirlenir (Issue #321)."""
    w = s4m_audit.evaluate_warnings(_qubit_audit(**qubit_kwargs), _slowdown_audit(), _REAL)
    warn01 = w["warnings"]["WARN-01"]
    assert warn01["status"] == expected
    assert warn01["basis"] == "measured"
    if "fallback_overshoots" in qubit_kwargs and expected != "RESOLVED":
        assert "W=0.6s" in warn01["justification"] and "+0.0844s" in warn01["justification"]
    if "uncovered" in qubit_kwargs:
        assert "16_qubits" in warn01["justification"]


@pytest.mark.parametrize("reproduces, expected", [(True, "MITIGATED"), (False, "OPEN")])
def test_s4m_warn02_status_from_counter_examples(reproduces, expected):
    """WARN-02, karşı örnek aşımı yeniden üretmezse OPEN olur (Issue #321)."""
    w = s4m_audit.evaluate_warnings(_qubit_audit(), _slowdown_audit(reproduces), _REAL)
    assert w["warnings"]["WARN-02"]["status"] == expected
    assert w["warnings"]["WARN-02"]["basis"] == "measured"


def test_s4m_warn03_warn04_basis_and_fallback_field():
    """WARN-03/04 ölçülmeyen durumlar olarak işaretlenir; fallback aşımı rapora girer."""
    w = s4m_audit.evaluate_warnings(_qubit_audit({0.6: 0.084402}), _slowdown_audit(), _REAL)
    assert w["warnings"]["WARN-03"]["status"] == "MITIGATED"
    assert w["warnings"]["WARN-03"]["basis"] == "design"
    assert w["warnings"]["WARN-04"]["status"] == "RESOLVED"
    assert w["warnings"]["WARN-04"]["basis"] == "external"
    assert "27/27" not in w["warnings"]["WARN-04"]["justification"]
    assert w["max_fallback_budget_overshoot_s"] == pytest.approx(0.084402)
    assert w["overshoot_threshold_s"] == pytest.approx(0.001)


def test_s4m_warnings_from_committed_report_data():
    """Tarihsel rapor verisiyle WARN-01 PARTIALLY_RESOLVED, nihai karar PASS_WITH_WARNINGS (Issue #321)."""
    with open(ROOT / "reports" / "p5_s4m_final_audit.json", "r", encoding="utf-8") as f:
        data = json.load(f)
    q, s, r = data["initial_step_and_qubit_audit"], data["counter_examples_audit"], data["real_benchmarks_audit"]
    w = s4m_audit.evaluate_warnings(q, s, r)
    statuses = {code: info["status"] for code, info in w["warnings"].items()}
    assert statuses == {
        "WARN-01": "PARTIALLY_RESOLVED",
        "WARN-02": "MITIGATED",
        "WARN-03": "MITIGATED",
        "WARN-04": "RESOLVED",
    }
    assert w["max_fallback_budget_overshoot_s"] == pytest.approx(0.084402)
    records = s4m_audit.collect_validity_records(q, s, r)
    info = s4m_audit.derive_verdict(data["sha_and_pr_chain"], data["determinism_audit"], records, w)
    assert info["verdict"] == "PASS_WITH_WARNINGS"
