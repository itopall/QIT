"""QIT P6/S1: Kontrollü Yerel Pilot Hazırlık Denetimi Deterministik Test Paketi."""

import json
from pathlib import Path
import pytest


REPO_ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = REPO_ROOT / "docs"
REPORTS_DIR = REPO_ROOT / "reports"


def test_p6_s1_artifacts_exist_and_valid():
    """P6/S1 denetim raporu ve JSON artefaktlarının varlığı ve yapısı doğrulanır."""
    report_md = DOCS_DIR / "reports" / "P6_S1_PILOT_READINESS_AUDIT_REPORT.md"
    summary_md = REPORTS_DIR / "p6_s1_pilot_readiness_audit.md"
    report_json = REPORTS_DIR / "p6_s1_pilot_readiness_audit.json"

    assert report_md.is_file(), f"Eksik dosya: {report_md}"
    assert summary_md.is_file(), f"Eksik dosya: {summary_md}"
    assert report_json.is_file(), f"Eksik dosya: {report_json}"

    with open(report_json, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["audit_version"] == "P6/S1.v1"
    assert data["overall_readiness_decision"] == "CONDITIONAL_GO"
    assert data["operational_scope"] == "controlled_local_pilot_only"
    assert data["production_deployment_ready"] is False
    assert data["quantum_advantage_claimed"] is False


def test_p6_s1_decision_matrix_and_statuses():
    """8 denetim boyutunun PASS / PARTIAL / FAIL / NOT_TESTED durumları ve karar doğrulanır."""
    with open(REPORTS_DIR / "p6_s1_pilot_readiness_audit.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    dims = data["dimensions"]
    assert set(dims.keys()) == {
        "api",
        "web_ui",
        "problem_ingestion",
        "solution_validation",
        "resource_and_time_limits",
        "error_handling",
        "audit_and_logs",
        "rollback_mechanism",
    }

    # Beklenen durumlar
    assert dims["api"]["status"] == "PARTIAL"
    assert dims["web_ui"]["status"] == "PARTIAL"
    assert dims["problem_ingestion"]["status"] == "PASS"
    assert dims["solution_validation"]["status"] == "PASS"
    assert dims["resource_and_time_limits"]["status"] == "PASS"
    assert dims["error_handling"]["status"] == "PASS"
    assert dims["audit_and_logs"]["status"] == "PARTIAL"
    assert dims["rollback_mechanism"]["status"] == "PARTIAL"

    # Hiçbir boyutta FAIL veya NOT_TESTED olmamalıdır
    for dim_name, dim_data in dims.items():
        assert dim_data["status"] in ("PASS", "PARTIAL"), f"{dim_name} geçersiz durum: {dim_data['status']}"
        assert len(dim_data["evidence_files"]) > 0, f"{dim_name} dosya kanıtı eksik"
        assert len(dim_data["test_proofs"]) > 0, f"{dim_name} test kanıtı eksik"


def test_p6_s1_solver_policy_alignment():
    """P5/S5-a kararına uygun olarak CP-SAT birincil, LNS alternatif, QAOA pilot dışı olmalıdır."""
    with open(REPORTS_DIR / "p6_s1_pilot_readiness_audit.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    roles = data["scientific_basis"]["solver_roles"]
    assert roles["cp_sat"]["role"] == "primary_solver"
    assert roles["cp_sat"]["scientific_decision"] == "GO"
    assert roles["cp_sat"]["pilot_status"] == "PASS"

    assert roles["adaptive_lns_matched"]["role"] == "alternative_heuristic_solver"
    assert "GO" in roles["adaptive_lns_matched"]["scientific_decision"]
    assert roles["adaptive_lns_matched"]["pilot_status"] == "PARTIAL"

    assert roles["cpu_statevector_qaoa"]["role"] == "excluded_from_pilot"
    assert "NO_GO" in roles["cpu_statevector_qaoa"]["scientific_decision"]
    assert roles["cpu_statevector_qaoa"]["pilot_status"] == "PASS"


def test_p6_s1_deficiencies_prioritization():
    """Kritik eksiklerin öncelik sırası doğrulanır."""
    with open(REPORTS_DIR / "p6_s1_pilot_readiness_audit.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    defs = data["prioritized_deficiencies"]
    assert len(defs) == 4
    priorities = [d["priority"] for d in defs]
    assert priorities == [1, 2, 3, 4]

    # En kritik eksik LNS entegrasyonu olmalı
    assert defs[0]["code"] == "DEF-01-LNS-INTEGRATION"
    assert defs[0]["severity"] == "HIGH"

    # İkinci eksik otomatik rollback scripti olmalı
    assert defs[1]["code"] == "DEF-02-AUTOMATED-ROLLBACK"
    assert defs[1]["severity"] == "MEDIUM"


def test_p6_s1_recommended_next_task():
    """Önerilen sonraki görevin P6/S2 ve kapsamının doğrulanması."""
    with open(REPORTS_DIR / "p6_s1_pilot_readiness_audit.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    next_task = data["recommended_next_task"]
    assert next_task["task_id"] == "P6/S2"
    assert "Adaptive LNS" in next_task["title"]
    assert len(next_task["scope"]) >= 3
    assert len(next_task["out_of_scope"]) >= 2


def test_p6_s1_protected_files_intact():
    """H4.2, experiments/m3 ve dondurulmuş geçmiş deney dosyalarının korunduğu doğrulanır."""
    m3_track4 = DOCS_DIR / "m3" / "TRACK4_COMPARISON_PROTOCOL.md"
    assert m3_track4.is_file(), "TRACK4_COMPARISON_PROTOCOL.md silinmiş veya taşınmış"

    h42_doc = DOCS_DIR / "m3" / "G_M3_4A_H42_DECISION_CLARIFICATION_01.md"
    assert h42_doc.is_file(), "H4.2 karar dokümanı eksik"

    # P5 ham deney dosyaları korunmalıdır
    p5_s4g_raw = REPORTS_DIR / "p5_s4g_raw.jsonl"
    if p5_s4g_raw.exists():
        assert p5_s4g_raw.stat().st_size > 0
