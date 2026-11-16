"""P5/S4-i: Bağımsız Bilimsel Denetim Regresyon ve Doğrulama Testleri (Issue #166).

Bu test paketi:
1. PR #184 HEAD SHA'sının (515edc0e11e9ce91e8d5161d151e44592a8a68eb) dondurulduğunu ve
   manifest/matrix/design/track4 SHA-256 bütünlüğünü,
2. 828 ham JSONL satırı, CSV ve JSON dosyaları arasındaki tam veri tutarlılığını (0 mükerrer, 0 eksik),
3. 828 koşunun tamamının VALID (%100) olduğunu ve 0 timeout kaydedildiğini,
4. S4-d'deki 6 timeout'un S4-h'de FEASIBLE ve VALID olarak eksiksiz kurtarıldığını,
5. 18 hücre istatistiğinin (medyan, IQR, p95, bootstrap %95 GA, Wilcoxon, Holm, BH) bağımsız yeniden hesaplanmasını,
6. Süre tasarrufunun (%27.5 net tasarruf, 5699.0s vs 7857.1s) ve oturum duvar süresinin (95.26 dk) doğruluğunu,
7. RLIMIT_AS 512 MiB bellek tavanı, startup overhead'i ve tek iş parçacığı izolasyonunu,
8. lns_qaoa tek adım atomik bütçe aşımının (<0.893s) ve nedensel aşırı kesinlik uyarısının (WARN) kaydedildiğini,
9. Nihai bilimsel kararın (PASS_WITH_WARNINGS) ve sıfır kuantum avantajı taahhüdünün korunduğunu
otomatik olarak doğrular.
"""
from __future__ import annotations

import json
from pathlib import Path
import pytest

from scripts import audit_p5_s4i as audit_mod

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def audit_data():
    """Bağımsız denetim sonucunu modül düzeyinde çalıştırıp önbelleğe alır."""
    return audit_mod.audit()


def test_manifest_and_head_sha_integrity(audit_data):
    """PR #184 HEAD SHA sabitlemesi ve dondurulmuş manifest/matrix/design SHA-256 bütünlüğü."""
    assert audit_data["head_sha_audited"] == "515edc0e11e9ce91e8d5161d151e44592a8a68eb"
    assert audit_data["pr_audited"] == 184
    evidence = audit_data["evidence"]["manifest_integrity"]
    assert audit_data["verdicts"]["manifest_integrity"] == "PASS"
    assert evidence["manifest_sha_matches"] is True
    assert evidence["matrix_sha_matches"] is True
    assert evidence["design_sha_matches"] is True
    assert evidence["track4_protocol_preserved"] is True
    assert evidence["total_manifest_runs"] == 828


def test_raw_data_and_counts(audit_data):
    """828 koşunun ham JSONL, CSV ve JSON çıktıları arasında 1-e-1 tutarlılığı (0 timeout, %100 VALID)."""
    evidence = audit_data["evidence"]["raw_data_and_counts"]
    assert audit_data["verdicts"]["raw_data_and_counts"] == "PASS"
    assert evidence["raw_lines"] == 828
    assert evidence["csv_rows"] == 828
    assert evidence["unique_keys"] == 828
    assert evidence["duplicate_raw_keys"] == 0
    assert evidence["order_matches_manifest"] is True
    assert evidence["csv_matches_raw"] is True
    assert evidence["primary_runs"] == 720
    assert evidence["timing_replicate_runs"] == 108
    assert evidence["solvers_count"] == {"cp_sat": 276, "adaptive_lns_matched": 276, "lns_qaoa": 276}
    assert evidence["valid_count"] == 828
    assert evidence["invalid_count"] == 0
    assert evidence["timeout_count"] == 0
    assert evidence["success_count"] == 828


def test_s4d_paired_and_timeout_recovery(audit_data):
    """S4-d'deki 6 timeout koşusunun tamamının S4-h'de kurtarılması ve eksik veri sıfırlığı."""
    evidence = audit_data["evidence"]["s4d_paired_and_timeout_recovery"]
    assert audit_data["verdicts"]["s4d_paired_and_timeout_recovery"] == "PASS"
    assert evidence["s4d_timeout_count"] == 6
    assert evidence["s4h_timeout_count"] == 0
    assert evidence["all_6_recovered"] is True
    assert len(evidence["recovered_details"]) == 6
    for item in evidence["recovered_details"]:
        assert item["recovered"] is True
        assert item["s4g_validation"] == "VALID"
        assert item["s4g_status"] in ("OPTIMAL", "FEASIBLE")
        assert item["s4g_objective"] is not None
    assert evidence["s4h_missing_data_count"] == 0


def test_18_statistical_cells_recalculation(audit_data):
    """18 hücre istatistiğinin bağımsız doğrulanması ve hükümlerin korunması."""
    evidence = audit_data["evidence"]["statistical_cells_recalculation"]
    assert audit_data["verdicts"]["statistical_cells_recalculation"] == "PASS"
    assert evidence["total_cells"] == 18
    assert evidence["cells_bit_exact_match"] is True
    assert len(evidence["mismatches"]) == 0
    summary = evidence["verdicts_summary"]
    assert summary["WORSE"] == 17
    assert summary["INCONCLUSIVE"] == 1
    assert summary["BETTER"] == 0


def test_timing_savings_and_session_duration(audit_data):
    """%27.5 net süre tasarrufu ve 95.26 dakika gerçek oturum süresi doğrulaması."""
    evidence = audit_data["evidence"]["timing_and_savings"]
    assert audit_data["verdicts"]["timing_and_savings"] == "PASS"
    assert abs(evidence["new_proc_wall_sum"] - 5699.0) < 1.0
    assert abs(evidence["old_proc_wall_sum"] - 7857.1) < 1.0
    assert abs(evidence["net_savings_pct"] - 27.5) < 0.2
    assert abs(evidence["session_wall_minutes"] - 95.26) < 0.05
    assert evidence["session_wall_seconds"] == 5716.0
    # Oturum süresi ile alt-süreç proc_wall toplamı arasındaki farkın (orchestrator payı) pozitif olduğunu doğrula
    assert evidence["orchestrator_overhead_seconds"] > 0.0


def test_budget_compliance_overhead_and_rlimit(audit_data):
    """Aktif çözücü bütçesi, startup overhead ve RLIMIT_AS 512 MiB sanal bellek tavanı."""
    evidence = audit_data["evidence"]["budget_and_resource_compliance"]
    assert audit_data["verdicts"]["budget_and_resource_compliance"] == "WARN"
    assert evidence["rlimit_applied_all_512"] is True
    assert evidence["peak_rss_mb"] < 100.0  # RSS ~88.7 MB
    assert evidence["peak_vmpeak_mb"] < 350.0  # VmPeak ~334.9 MB
    assert evidence["headroom_512_mb"] > 170.0
    assert evidence["mean_startup_overhead_overall"] < 1.5


def test_atomic_step_overshoot_warning(audit_data):
    """lns_qaoa tek adım atomik simülasyon aşımının (<0.893s) denetlenmesi ve uyarılması."""
    evidence = audit_data["evidence"]["budget_and_resource_compliance"]
    assert evidence["max_qaoa_step_overshoot_seconds"] > 0.5
    assert evidence["max_qaoa_step_overshoot_seconds"] < 1.0
    assert evidence["adaptive_lns_max_overshoot_seconds"] < 0.01  # LNS overshoot < 6ms


def test_scientific_claims_and_causal_evaluation(audit_data):
    """Bilimsel iddiaların kanıt düzeyleri: CP-SAT PASS, kuantum avantajı yokluğu PASS, nedensellik WARN."""
    evidence = audit_data["evidence"]["scientific_claims"]
    assert audit_data["verdicts"]["scientific_claims"] == "WARN"
    assert evidence["cp_sat_superiority"]["verdict"] == "PASS"
    assert evidence["no_quantum_advantage"]["verdict"] == "PASS"
    assert evidence["computational_asymmetry_causality"]["verdict"] == "WARN"


def test_final_audit_verdict_and_recommendations(audit_data):
    """Nihai denetim kararı PASS_WITH_WARNINGS ve öneriler paketi."""
    assert audit_data["final_verdict"] == "PASS_WITH_WARNINGS"
    assert audit_data["no_quantum_advantage_confirmed"] is True
    assert audit_data["no_production_readiness_confirmed"] is True
    assert audit_data["lns_qaoa_is_cpu_simulator"] is True
    assert audit_data["data_integrity_verified"] is True
    assert audit_data["reproducibility_verified"] is True
    assert len(audit_data["warnings"]) == 3
    assert len(audit_data["recommendations"]) == 3


def test_warnings_resolution_in_report(audit_data):
    """S4-h raporundaki WARN-01, WARN-02 ve WARN-03 düzeltmelerinin ve raporlamasının doğrulanması."""
    res = audit_data.get("warnings_resolution", {})
    assert res.get("all_resolved_or_reported") is True
    assert res["warn_01"]["status"] == "RESOLVED"
    assert res["warn_01"]["verified_in_report"] is True
    assert res["warn_02"]["status"] == "REPORTED"
    assert res["warn_02"]["verified_in_report"] is True
    assert res["warn_03"]["status"] == "RESOLVED"
    assert res["warn_03"]["verified_in_report"] is True

