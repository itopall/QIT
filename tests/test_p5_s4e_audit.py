"""P5/S4-e: Bağımsız Bilimsel Denetim Birim ve Doğrulama Testleri (Issue #166).

Bu test paketi:
1. Manifest ve SHA-256 dondurulmuş bütünlüğünü,
2. Ham JSONL, CSV ve JSON dosyaları arasındaki 828 koşuluk veri tutarlılığını,
3. 822 geçerli ve 6 timeout sonucunun ITT, complete-case ve worst-case duyarlılığını,
4. İstatistiksel yeniden hesaplamanın ve çoklu hipotez düzeltmelerinin doğruluğunu,
5. cost_at_wall bütçe dışlama ve S_max davranışını,
6. Çözücülerin ortak başlangıç çözümü ve alt-çözücü adım oranı ayrıştırmasını,
7. RLIMIT_AS 512 MiB, bağımsız doğrulayıcı ve güvenlik sınırlarını
otomatik olarak doğrular.
"""
from __future__ import annotations

import json
from pathlib import Path
import pytest

from scripts import audit_p5_s4e as audit_mod

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def audit_data():
    """Bağımsız denetim sonucunu modül düzeyinde çalıştırıp önbelleğe alır."""
    return audit_mod.audit()


def test_manifest_and_sha_integrity(audit_data):
    """Manifest, matrix, design ve Track 4 protokol SHA-256 bütünlüğünün doğrulanması."""
    evidence = audit_data["evidence"]["manifest_integrity"]
    assert audit_data["verdicts"]["manifest_integrity"] == "PASS"
    assert evidence["manifest_sha_matches"] is True
    assert evidence["matrix_sha_matches"] is True
    assert evidence["design_sha_matches"] is True
    assert evidence["track4_protocol_preserved"] is True
    assert evidence["total_manifest_runs"] == 828


def test_raw_jsonl_csv_json_consistency(audit_data):
    """828 koşunun ham JSONL, CSV ve JSON çıktıları arasında 1-e-1 tutarlılığı."""
    evidence = audit_data["evidence"]["raw_vs_csv_consistency"]
    assert audit_data["verdicts"]["raw_vs_csv_consistency"] == "PASS"
    assert evidence["raw_lines"] == 828
    assert evidence["csv_rows"] == 828
    assert evidence["duplicate_raw_keys"] == 0
    assert evidence["order_matches_manifest"] is True
    assert evidence["csv_matches_raw"] is True
    assert evidence["reported_total_analyzed"] == 828
    assert evidence["reported_primary_analyzed"] == 720
    assert evidence["reported_timing_analyzed"] == 108


def test_failures_distribution_and_sensitivity_robustness(audit_data):
    """822 geçerli sonuç, 6 timeout ve ITT / CC / Worst-case duyarlılık analizi."""
    evidence = audit_data["evidence"]["timeout_and_sensitivity"]
    assert audit_data["verdicts"]["timeout_and_sensitivity"] == "PASS"
    assert evidence["success_count"] == 822
    assert evidence["timeout_count"] == 6
    assert evidence["other_error_count"] == 0
    assert evidence["timeouts_by_solver"]["adaptive_lns_matched"] == 5
    assert evidence["timeouts_by_solver"]["lns_qaoa"] == 1
    assert "cp_sat" not in evidence["timeouts_by_solver"]
    assert evidence["all_sensitivity_robust"] is True
    assert evidence["sensitivity_comparisons_count"] == 18


def test_statistical_recalculation_matches_reported(audit_data):
    """120 bağımsız problem üzerinden eşleşik farklar, Wilcoxon, Holm ve BH düzeltmeleri."""
    evidence = audit_data["evidence"]["statistical_recalculation"]
    assert audit_data["verdicts"]["statistical_recalculation"] == "PASS"
    assert evidence["cells_match"] is True
    assert evidence["wilson_match"] is True
    assert evidence["timing_match"] is True
    assert len(evidence["mismatches"]) == 0


def test_cost_at_wall_and_step_cap_behavior(audit_data):
    """cost_at_wall'ın bütçe aşımını kesin dışlaması ve S_max analizi."""
    evidence = audit_data["evidence"]["timing_and_budget_fairness"]
    assert audit_data["verdicts"]["timing_and_budget_fairness"] == "WARN"
    assert evidence["cost_at_wall_never_exceeds_budget"] is True
    assert evidence["adaptive_capped_by_smax"] == 0
    # Bilimsel uyarıların kaydedilmiş olduğunu doğrula
    assert len(audit_data["warnings"]) >= 2


def test_algorithmic_decomposition_initial_solution_and_steps(audit_data):
    """Ortak zayıf başlangıç çözümü eşleşmesi ve alt-çözücü adım oranı analizi."""
    evidence = audit_data["evidence"]["algorithmic_decomposition"]
    assert audit_data["verdicts"]["algorithmic_decomposition"] == "PASS"
    assert evidence["both_success_pairs"] == 235
    assert evidence["initial_sha_matched_pairs"] == 235
    assert evidence["initial_obj_matched_pairs"] == 235
    assert evidence["same_initial_ratio_on_success_pairs"] == 1.0
    assert evidence["step_ratio_adaptive_to_qaoa"] > 100.0


def test_security_rlimit_and_independent_validator(audit_data):
    """512 MiB RLIMIT_AS, bağımsız doğrulayıcı ve güvenlik sınırları."""
    evidence = audit_data["evidence"]["security_and_validator"]
    assert audit_data["verdicts"]["security_and_validator"] == "PASS"
    assert evidence["preflight_all_passed"] is True
    assert evidence["rlimit_512_applied"] is True
    assert evidence["single_worker_single_thread"] is True
    assert evidence["checkpoint_resume_verified"] is True
    assert evidence["independent_validator_verified"] is True
    assert evidence["raw_runs_validated_valid"] == 822
    assert evidence["raw_runs_validated_invalid"] == 0
    assert evidence["raw_runs_timeout_unknown_validation"] == 6


def test_final_decision_and_no_claims(audit_data):
    """Nihai karar ve feragat beyanlarının doğrulanması."""
    assert audit_data["final_verdict"] == "PASS_WITH_WARNINGS"
    assert audit_data["no_quantum_advantage_confirmed"] is True
    assert audit_data["no_production_readiness_confirmed"] is True
    assert audit_data["lns_qaoa_is_cpu_simulator"] is True
    assert len(audit_data["recommendations"]) == 3
