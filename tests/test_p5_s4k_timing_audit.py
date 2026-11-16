"""QIT P5/S4-k: Bağımsız Süre Koruması Denetim Test Paketi (Issue #166).

Bu test paketi:
1. PR #186 HEAD SHA'sının (2260b4e847ad9f83979a6dfca54806d0c0c5080f) ve taban SHA'sının
   (579b0e3bcc89ad02c1e0e035d40b4633ae4f4b75) dondurulduğunu,
2. PR #186 döküman, rapor, betik ve test artefaktlarının bütünlüğünü,
3. conservative_step_guard mekanizmasının sınır durumlarını ve karşı örneklerini:
   - Karşı Örnek 1: initial_step_estimate=None iken dar bütçede kaçınılmaz ilk adım aşımını,
   - Karşı Örnek 2: Değişken adım süreleri ve komşuluk karmaşıklığı sıçramasında aşımı,
   - initial_step_estimate ile dar bütçenin ilk adımdan önce güvenli durdurulmasını,
   - safety_margin < 1.0 kırpmasını (clamping),
4. Deterministik QAOA karşılaştırmasında korumanın aşımı sıfıra indirdiğini,
5. Telemetri ayrımını (proc_wall == solve_seconds + startup_overhead_seconds),
6. Çözüm geçerliliğini (%100 VALID), tohum determinizmini ve 0 adım fallback incumbent korunumunu,
7. Bilimsel kararın (PASS_WITH_WARNINGS) ve WARN-01..03 uyarılarının doğruluğunu
otomatik olarak doğrular.
"""
from __future__ import annotations

import json
from pathlib import Path
import pytest

from scripts import audit_p5_s4k as audit_mod

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def audit_result():
    """Bağımsız denetim sonucunu modül düzeyinde çalıştırır."""
    return audit_mod.audit()


def test_audit_head_sha_and_base_sha(audit_result):
    """PR #186 HEAD SHA ve taban SHA sabitlemesi."""
    assert audit_result["pr_audited"] == 186
    assert audit_result["head_sha_audited"] == "2260b4e847ad9f83979a6dfca54806d0c0c5080f"
    assert audit_result["base_sha_audited"] == "579b0e3bcc89ad02c1e0e035d40b4633ae4f4b75"


def test_pr186_artifacts_and_files_integrity(audit_result):
    """PR #186 artefaktlarının varlığı ve veri tutarlılığı."""
    assert audit_result["verdicts"]["artifacts_integrity"] == "PASS"
    evidence = audit_result["evidence"]["artifacts_check"]
    assert evidence["json_runs"] == 8
    assert evidence["csv_runs"] == 8
    assert len(evidence["file_shas"]) == 6


def test_counter_example_1_initial_step_overshoot(audit_result):
    """Karşı Örnek 1: initial_step_estimate=None iken dar bütçede kaçınılmaz ilk adım aşımı."""
    ce1 = audit_result["evidence"]["edge_cases"]["counter_example_1_initial_step_overshoot"]
    assert ce1["is_overshoot_present"] is True
    assert ce1["budget_overshoot_seconds"] > 0.0
    assert ce1["steps_executed"] == 1
    assert ce1["stopped_by_wall_budget"] is True
    assert ce1["stopped_by_conservative_guard"] is False


def test_counter_example_2_step_complexity_spike(audit_result):
    """Karşı Örnek 2: Değişken adım süreleri ve komşuluk karmaşıklığı sıçraması."""
    ce2 = audit_result["evidence"]["edge_cases"]["counter_example_2_step_spike_overshoot"]
    assert ce2["is_overshoot_present"] is True
    assert ce2["budget_overshoot_seconds"] > 0.0
    assert ce2["steps_executed"] >= 2
    assert ce2["stopped_by_wall_budget"] is True
    assert ce2["stopped_by_conservative_guard"] is False


def test_initial_step_estimate_blocks_when_tight(audit_result):
    """initial_step_estimate tanımlandığında dar bütçe ilk adımdan önce güvenli durdurulur."""
    ec_est = audit_result["evidence"]["edge_cases"]["edge_case_initial_estimate_blocks"]
    assert ec_est["pass"] is True
    assert ec_est["steps"] == 0
    assert ec_est["stopped_by_conservative_guard"] is True
    assert ec_est["validation"] == "VALID"


def test_safety_margin_clamping_and_scaling(audit_result):
    """safety_margin sınır durumları ve kırpma davranışı."""
    sm = audit_result["evidence"]["edge_cases"]["safety_margin_clamping"]
    assert sm["pass"] is True
    assert sm["margin_2_0_steps"] <= sm["margin_0_5_steps"]


def test_deterministic_qaoa_guard_comparison(audit_result):
    """Deterministik QAOA kıyasında korumanın aşımı ortadan kaldırması."""
    assert audit_result["verdicts"]["deterministic_qaoa_guard_comparison"] == "PASS"
    dq = audit_result["evidence"]["deterministic_qaoa"]
    assert dq["no_guard"]["budget_overshoot_seconds"] > 0.02
    assert dq["with_guard"]["budget_overshoot_seconds"] <= 0.005
    assert dq["guard_stopped_early"] is True
    assert dq["validations_pass"] is True


def test_telemetry_separation_proc_wall_solve_seconds(audit_result):
    """proc_wall == solve_seconds + startup_overhead_seconds telemetri ayrımı."""
    assert audit_result["verdicts"]["telemetry_and_solver_separation"] == "PASS"
    tel = audit_result["evidence"]["telemetry"]
    assert tel["all_sums_pass"] is True
    assert tel["all_solutions_valid"] is True
    assert len(tel["details"]) == 8


def test_seed_determinism_and_fallback_validity(audit_result):
    """Tohum determinizmi, 0 adım fallback ve %100 VALID çözümler."""
    assert audit_result["verdicts"]["seed_determinism_and_fallback"] == "PASS"
    det = audit_result["evidence"]["determinism"]
    assert det["seed_match_decomposition"] is True
    assert det["seed_match_adaptive"] is True
    assert det["fallback_assignment_intact"] is True
    assert det["fallback_validation_status"] == "VALID"
    assert det["fallback_is_feasible"] is True


def test_audit_verdict_and_warnings(audit_result):
    """Nihai bilimsel karar (PASS_WITH_WARNINGS) ve WARN-01..04 uyarılarının varlığı."""
    assert audit_result["final_verdict"] == "PASS_WITH_WARNINGS"
    warnings = audit_result["warnings"]
    assert len(warnings) == 4
    warn_ids = [w["id"] for w in warnings]
    assert "WARN-01" in warn_ids
    assert "WARN-02" in warn_ids
    assert "WARN-03" in warn_ids
    assert "WARN-04" in warn_ids
    assert audit_result["max_observed_overshoot_in_pr186_guarded"] == 0.0
    assert audit_result["max_observed_overshoot_in_pr186_unguarded"] > 0.70
    assert audit_result["solution_validity_rate"] == 1.0
