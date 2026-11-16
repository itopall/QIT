# tests/test_p5_s5a_decision_report.py
"""P5/S5-a Bilimsel Karar Raporu Doğrulama Test Paketi (Issue #166).

Bu test paketi; P5/S5-a karar raporunun, sayısal bulgularının, karar matrisinin,
ham veri tutarlılığının ve bilimsel feragat kurallarının deterministik olarak
doğrulanmasını sağlar. Canlı duvar saati veya stokastik süreç içermez; %100 kararlıdır.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_s5a_artifacts_existence_and_structure():
    """Rapor ve veri artefaktlarının mevcudiyeti ve temel yapısı doğrulanır."""
    doc_path = ROOT / "docs" / "p5" / "S5A_SCIENTIFIC_DECISION_REPORT.md"
    json_path = ROOT / "reports" / "p5_s5a_decision_report.json"
    md_path = ROOT / "reports" / "p5_s5a_decision_report.md"

    assert doc_path.exists(), f"Eksik: {doc_path}"
    assert json_path.exists(), f"Eksik: {json_path}"
    assert md_path.exists(), f"Eksik: {md_path}"

    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)

    assert data.get("schema_version") == "p5_s5a.v1"
    assert data.get("issue_tracked") == 166
    assert data.get("pilot_issue_tracked") == 66
    assert "decisions" in data
    assert "verified_numerical_findings" in data
    assert "warnings_evaluation" in data
    assert "unsupported_claims" in data
    assert "scientific_disclaimer" in data

    # WARN-01 16-qubit ilk adım aşımı riski nedeniyle tamamen RESOLVED sayılmaz
    warn_01 = data["warnings_evaluation"]["WARN-01"]
    assert warn_01["status"] != "RESOLVED"
    assert warn_01["status"] in ("PARTIALLY_RESOLVED", "MITIGATED")
    assert "16" in warn_01["note"]


def test_s5a_decision_matrix_and_roles():
    """Kullanım amaçlarına göre ayrıştırılmış karar matrisi doğrulanır."""
    json_path = ROOT / "reports" / "p5_s5a_decision_report.json"
    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)

    decisions = data["decisions"]

    # 1. Üretim Çizelgeleme Çekirdeği
    prod = decisions["operational_production_core"]
    assert prod["cp_sat"]["verdict"] == "GO"
    # CP-SAT GO kararı deneysel çözücü seçimidir; genel üretim dağıtım onayı değildir
    assert "dağıtım onayı değildir" in prod["cp_sat"]["role"] or "dağıtım onayı değildir" in prod["cp_sat"]["justification"]
    assert prod["adaptive_lns_matched"]["verdict"] == "CONDITIONAL_GO"
    assert prod["lns_qaoa"]["verdict"] == "NO_GO"

    # 2. Kontrollü Yerel Pilot
    pilot = decisions["controlled_local_pilot"]
    assert pilot["cp_sat"]["verdict"] == "GO"
    assert pilot["adaptive_lns_matched"]["verdict"] == "GO"
    assert pilot["lns_qaoa"]["verdict"] == "NO_GO"

    # 3. Kontrollü Yerel Ar-Ge Kıyaslama Platformu
    rd = decisions["controlled_local_rd_benchmarking"]
    assert rd["cp_sat"]["verdict"] == "GO"
    assert rd["adaptive_lns_matched"]["verdict"] == "GO"
    assert rd["lns_qaoa"]["verdict"] == "CONDITIONAL_GO"
    assert len(rd["lns_qaoa"]["conditions"]) >= 4


def test_s5a_numerical_consistency_with_s4g_raw_results():
    """S4-g 828 koşuluk ham deney sonuçlarıyla tam sayısal tutarlılık doğrulanır."""
    s4g_json_path = ROOT / "reports" / "p5_s4g_results.json"
    s5a_json_path = ROOT / "reports" / "p5_s5a_decision_report.json"

    assert s4g_json_path.exists()
    assert s5a_json_path.exists()

    with open(s4g_json_path, encoding="utf-8") as f:
        s4g = json.load(f)
    with open(s5a_json_path, encoding="utf-8") as f:
        s5a = json.load(f)

    findings = s5a["verified_numerical_findings"]

    # Koşu sayıları
    assert findings["total_runs"] == s4g["total_runs_analyzed"] == 828
    assert findings["primary_runs"] == s4g["primary_runs_analyzed"] == 720
    assert findings["timing_replicate_runs"] == s4g["timing_runs_analyzed"] == 108

    # Başarı ve doğrulama
    assert findings["valid_runs"] == 828
    assert findings["timeout_runs"] == 0
    assert findings["validation_rate"] == 1.0

    # CP-SAT metrikleri
    cp_telemetry = s4g["telemetry"]["cp_sat"]
    assert findings["cp_sat"]["total_runs"] == cp_telemetry["total_runs"] == 276
    assert findings["cp_sat"]["valid_runs"] == cp_telemetry["valid_runs"] == 276
    assert abs(findings["cp_sat"]["proven_optimal_rate"] - cp_telemetry["computational_cost"]["optimality_proven_rate"]) < 1e-4
    assert abs(findings["cp_sat"]["mean_optimality_gap"] - cp_telemetry["computational_cost"]["mean_optimality_gap"]) < 1e-3

    # LNS metrikleri
    lns_telemetry = s4g["telemetry"]["adaptive_lns_matched"]
    assert findings["adaptive_lns_matched"]["total_runs"] == lns_telemetry["total_runs"] == 276
    assert abs(findings["adaptive_lns_matched"]["mean_steps_executed"] - lns_telemetry["computational_cost"]["mean_steps_executed"]) < 1e-2
    assert abs(findings["adaptive_lns_matched"]["mean_improved_steps"] - lns_telemetry["computational_cost"]["mean_improved_steps"]) < 1e-2

    # QAOA metrikleri
    qaoa_telemetry = s4g["telemetry"]["lns_qaoa"]
    assert findings["lns_qaoa"]["total_runs"] == qaoa_telemetry["total_runs"] == 276
    assert abs(findings["lns_qaoa"]["mean_steps_executed"] - qaoa_telemetry["computational_cost"]["mean_steps_executed"]) < 1e-2
    assert abs(findings["lns_qaoa"]["mean_improved_steps"] - qaoa_telemetry["computational_cost"]["mean_improved_steps"]) < 1e-2

    # 18 Hücre istatistiği
    cells = s4g["cells_analysis"]
    assert len(cells) == 18
    worse = sum(1 for c in cells if c["verdict"] == "WORSE")
    inconclusive = sum(1 for c in cells if c["verdict"] == "INCONCLUSIVE")
    better = sum(1 for c in cells if c["verdict"] == "BETTER")
    assert worse == 17
    assert inconclusive == 1
    assert better == 0
    assert findings["statistical_comparisons"]["worse_count"] == 17
    assert findings["statistical_comparisons"]["inconclusive_count"] == 1


def test_s5a_numerical_consistency_with_s4m_audit():
    """S4-m son denetim verileriyle (qubit ölçeklemesi ve karşı örnekler) tutarlılık doğrulanır."""
    s4m_json_path = ROOT / "reports" / "p5_s4m_final_audit.json"
    s5a_json_path = ROOT / "reports" / "p5_s5a_decision_report.json"

    assert s4m_json_path.exists()
    assert s5a_json_path.exists()

    with open(s4m_json_path, encoding="utf-8") as f:
        s4m = json.load(f)
    with open(s5a_json_path, encoding="utf-8") as f:
        s5a = json.load(f)

    # Qubit ölçekleme verileri
    qb = {item["config_name"]: item["avg_duration_s"] for item in s4m["initial_step_and_qubit_audit"]["qubit_benchmarks"]}
    findings = s5a["verified_numerical_findings"]["qubit_scaling_benchmarks_s"]

    assert abs(findings["4_qubits"] - qb["4_qubits"]) < 1e-3
    assert abs(findings["6_qubits"] - qb["6_qubits"]) < 1e-3
    assert abs(findings["8_qubits"] - qb["8_qubits"]) < 1e-3
    assert abs(findings["12_qubits"] - qb["12_qubits"]) < 1e-3
    assert abs(findings["16_qubits_avg"] - qb["16_qubits"]) < 1e-3

    # Karşı örnek aşımları
    we = s4m["warnings_evaluation"]
    ce_overshoot = s5a["verified_numerical_findings"]["counter_examples_overshoot_s"]
    assert abs(ce_overshoot["slowdown_10x"] - we["max_counter_example_slowdown_overshoot_s"]) < 1e-3
    assert abs(ce_overshoot["complexity_spike"] - we["max_counter_example_spike_overshoot_s"]) < 1e-3


def test_s5a_scientific_disclaimer_and_no_claims():
    """Raporda kuantum avantajı, QPU veya üretim hazırlığı iddiası bulunmadığı doğrulanır."""
    doc_path = ROOT / "docs" / "p5" / "S5A_SCIENTIFIC_DECISION_REPORT.md"
    json_path = ROOT / "reports" / "p5_s5a_decision_report.json"

    with open(doc_path, encoding="utf-8") as f:
        doc_text = f.read()

    with open(json_path, encoding="utf-8") as f:
        json_data = json.load(f)

    # Feragatnameler mevcut olmalı
    assert "KUANTUM AVANTAJI" in doc_text
    assert "FİZİKSEL QPU" in doc_text
    assert "ÜRETİME HAZIRLIK İDDİASI KESİNLİKLE YOKTUR" in doc_text

    # Desteklenmeyen iddialar açıkça listelenmiş olmalı
    unsupported = json_data.get("unsupported_claims", [])
    assert len(unsupported) >= 4
    assert any("Kuantum avantajı" in c for c in unsupported)
    assert any("üretim hazırlığı" in c for c in unsupported)


def test_s5a_protected_files_intact_and_issues_open():
    """Geçmiş ham verilerin ve Track 4 protokolünün korunduğu doğrulanır."""
    raw_s4g = ROOT / "reports" / "p5_s4g_raw.jsonl"
    raw_s4d = ROOT / "reports" / "p5_s4d_raw.jsonl"
    track4 = ROOT / "docs" / "m3" / "TRACK4_COMPARISON_PROTOCOL.md"

    assert raw_s4g.exists()
    assert raw_s4d.exists()
    assert track4.exists()

    # 828 satır ham kayıt
    with open(raw_s4g, encoding="utf-8") as f:
        lines_s4g = sum(1 for _ in f)
    assert lines_s4g == 828

    with open(raw_s4d, encoding="utf-8") as f:
        lines_s4d = sum(1 for _ in f)
    assert lines_s4d == 828

    # Issue #166 ve #66 açık referansı
    json_path = ROOT / "reports" / "p5_s5a_decision_report.json"
    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)
    assert data["issue_tracked"] == 166
    assert data["pilot_issue_tracked"] == 66
