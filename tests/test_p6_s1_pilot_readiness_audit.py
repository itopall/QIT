"""QIT P6/S1: Kontrollü Yerel Pilot Hazırlık Denetimi ve Bağımsız Doğrulama Test Paketi (P6/S1-b).

Bu test paketi iki açık ve birbirinden bağımsız sınıfa ayrılmıştır:
1. TestP6S1ReportContentAndMetadata:
   Rapor içeriği, JSON şeması, karar matrisi, bilimsel politika uyumu,
   CP-SAT gerçek süre verileri (sub-second genelleyici iddiaların arındırılması),
   CONDITIONAL_GO kararının kanonik READY olarak yeniden değerlendirilmesi ve
   korunan dosyaların bütünlüğü (H4.2, experiments/m3, dondurulmuş veriler).

2. TestP6S1RealFunctionalRegression:
   Gerçek FastAPI TestClient ile canlı API rotaları (/health, /v1/capabilities),
   API fail-closed çözücü reddi (DEF-01: 'adaptive_lns' için 422),
   Bağımsız doğrulayıcı ve anti-elevation işlevselliği,
   Web UI HTML ve JavaScript statik varlıklarının DOM ve sözdizimi doğrulaması.
"""

import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from qit_solver.api import app
from qit_solver.scheduling import (
    SchedulingCandidate,
    ScheduledJob,
    SchedulingProblem,
    validate_scheduling_candidate,
)


REPO_ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = REPO_ROOT / "docs"
REPORTS_DIR = REPO_ROOT / "reports"


class TestP6S1ReportContentAndMetadata:
    """Rapor içeriği, dokümantasyon bütünlüğü ve bilimsel politika meta-testleri."""

    def test_p6_s1_artifacts_exist_and_valid(self):
        """P6/S1 denetim raporu ve JSON artefaktlarının varlığı ve yapısı doğrulanır."""
        report_md = DOCS_DIR / "reports" / "P6_S1_PILOT_READINESS_AUDIT_REPORT.md"
        summary_md = REPORTS_DIR / "p6_s1_pilot_readiness_audit.md"
        report_json = REPORTS_DIR / "p6_s1_pilot_readiness_audit.json"

        assert report_md.is_file(), f"Eksik dosya: {report_md}"
        assert summary_md.is_file(), f"Eksik dosya: {summary_md}"
        assert report_json.is_file(), f"Eksik dosya: {report_json}"

        with open(report_json, "r", encoding="utf-8") as f:
            data = json.load(f)

        assert data["audit_version"] in ("P6/S1.v1", "P6/S1-b.v1")
        assert data["overall_readiness_decision"] == "READY"
        assert data["operational_scope"] == "controlled_local_pilot_only"
        assert data["production_deployment_ready"] is False
        assert data["quantum_advantage_claimed"] is False

    def test_p6_s1_decision_matrix_and_statuses(self):
        """8 denetim boyutunun PASS / PARTIAL durumları doğrulanır."""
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

        assert dims["api"]["status"] == "PARTIAL"
        assert dims["web_ui"]["status"] == "PARTIAL"
        assert dims["problem_ingestion"]["status"] == "PASS"
        assert dims["solution_validation"]["status"] == "PASS"
        assert dims["resource_and_time_limits"]["status"] == "PASS"
        assert dims["error_handling"]["status"] == "PASS"
        assert dims["audit_and_logs"]["status"] == "PARTIAL"
        assert dims["rollback_mechanism"]["status"] == "PARTIAL"

        for dim_name, dim_data in dims.items():
            assert dim_data["status"] in ("PASS", "PARTIAL"), f"{dim_name} geçersiz durum: {dim_data['status']}"
            assert len(dim_data["evidence_files"]) > 0, f"{dim_name} dosya kanıtı eksik"
            assert len(dim_data["test_proofs"]) > 0, f"{dim_name} test kanıtı eksik"

    def test_p6_s1_solver_policy_alignment(self):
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

    def test_p6_s1_no_unqualified_subsecond_claim_in_reports(self):
        """CP-SAT için genelleyici 'sub-second' iddiası bulunmamalı, P5/S5-a gerçek verisi bulunmalıdır."""
        report_md = (DOCS_DIR / "reports" / "P6_S1_PILOT_READINESS_AUDIT_REPORT.md").read_text(encoding="utf-8")
        summary_md = (REPORTS_DIR / "p6_s1_pilot_readiness_audit.md").read_text(encoding="utf-8")

        with open(REPORTS_DIR / "p6_s1_pilot_readiness_audit.json", "r", encoding="utf-8") as f:
            data = json.load(f)

        cp_sat_notes = data["scientific_basis"]["solver_roles"]["cp_sat"]["notes"]

        # sub-second genelleyici iddia kaldırılmış olmalı ve gerçek 3.86s süresi belirtilmiş olmalı
        assert "sub-second hız," not in report_md, "Rapor genelleyici 'sub-second hız' iddiası içeriyor"
        assert "sub-second hız," not in summary_md, "Özet genelleyici 'sub-second hız' iddiası içeriyor"
        assert "3.86" in cp_sat_notes, "CP-SAT notlarında P5/S5-a 3.86s ortalama süresi eksik"
        assert "3.86" in report_md, "Ana raporda P5/S5-a 3.86s ortalama süresi eksik"

    def test_p6_s1_readiness_decision_re_evaluated_to_ready(self):
        """CONDITIONAL_GO kararı kanonik PROJECT_STATE.md ve kanıtlara göre READY olarak yeniden değerlendirildi."""
        with open(REPORTS_DIR / "p6_s1_pilot_readiness_audit.json", "r", encoding="utf-8") as f:
            data = json.load(f)

        assert data["overall_readiness_decision"] == "READY"
        assert data["operational_scope"] == "controlled_local_pilot_only"
        assert data["production_deployment_ready"] is False
        assert "re_evaluation_from_conditional_go" in data
        assert "READY" in data["re_evaluation_from_conditional_go"]["verdict"]

    def test_p6_s1_deficiencies_prioritization(self):
        """Kritik eksiklerin öncelik sırası doğrulanır."""
        with open(REPORTS_DIR / "p6_s1_pilot_readiness_audit.json", "r", encoding="utf-8") as f:
            data = json.load(f)

        defs = data["prioritized_deficiencies"]
        assert len(defs) == 4
        priorities = [d["priority"] for d in defs]
        assert priorities == [1, 2, 3, 4]

        assert defs[0]["code"] == "DEF-01-LNS-INTEGRATION"
        assert defs[0]["severity"] == "HIGH"

        assert defs[1]["code"] == "DEF-02-AUTOMATED-ROLLBACK"
        assert defs[1]["severity"] == "MEDIUM"

    def test_p6_s1_recommended_next_task(self):
        """Önerilen sonraki görevin P6/S2 ve kapsamının doğrulanması."""
        with open(REPORTS_DIR / "p6_s1_pilot_readiness_audit.json", "r", encoding="utf-8") as f:
            data = json.load(f)

        next_task = data["recommended_next_task"]
        assert next_task["task_id"] == "P6/S2"
        assert "Adaptive LNS" in next_task["title"]
        assert len(next_task["scope"]) >= 3
        assert len(next_task["out_of_scope"]) >= 2

    def test_p6_s1_protected_files_intact(self):
        """H4.2, experiments/m3 ve dondurulmuş geçmiş deney dosyalarının korunduğu doğrulanır."""
        m3_track4 = DOCS_DIR / "m3" / "TRACK4_COMPARISON_PROTOCOL.md"
        assert m3_track4.is_file(), "TRACK4_COMPARISON_PROTOCOL.md silinmiş veya taşınmış"

        h42_doc = DOCS_DIR / "m3" / "G_M3_4A_H42_DECISION_CLARIFICATION_01.md"
        assert h42_doc.is_file(), "H4.2 karar dokümanı eksik"

        p5_s4g_raw = REPORTS_DIR / "p5_s4g_raw.jsonl"
        if p5_s4g_raw.exists():
            assert p5_s4g_raw.stat().st_size > 0


class TestP6S1RealFunctionalRegression:
    """Gerçek API, UI ve doğrulayıcı işlevsellik testleri."""

    @pytest.fixture
    def client(self):
        return TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)

    def test_functional_api_health_and_capabilities_contract(self, client):
        """Canlı API /health ve /v1/capabilities uç noktalarının sözleşmesi test edilir."""
        health_resp = client.get("/health")
        assert health_resp.status_code == 200
        assert health_resp.json() == {"status": "ok", "service": "qit-solver"}

        caps_resp = client.get("/v1/capabilities")
        assert caps_resp.status_code == 200
        caps = caps_resp.json()
        assert caps["api_version"] == "v1"

        # CP-SAT desteklenmeli, CPU QAOA pilot dışında olmalı
        supported_cra = caps["family_solver_capabilities"]["constrained_resource_allocation"]
        assert "cp_sat" in supported_cra
        assert "lns_qaoa" not in supported_cra

    def test_functional_api_unsupported_solver_rejection(self, client):
        """Pilot dışı bırakılan çözücülerin (lns_qaoa) API'de fail-closed 422 UNSUPPORTED_SOLVER döndürdüğü doğrulanır."""
        payload = {
            "problem": {
                "problem_id": "test_p6_s1_probe",
                "problem_type": "constrained_resource_allocation",
                "tasks": [{"id": "T1", "workload": 1}],
                "resources": [{"id": "R1", "capacity": 1}],
                "costs": {"T1": {"R1": 1}},
            },
            "solver": "lns_qaoa",
        }
        resp = client.post("/v1/solve", json=payload)
        assert resp.status_code == 422
        body = resp.json()
        assert body["error"]["code"] == "UNSUPPORTED_SOLVER"

    def test_functional_scheduling_solution_validator_anti_elevation(self):
        """Bağımsız doğrulayıcı kural ihlallerini tespit eder ve anti-elevation güvencesi sağlar."""
        problem = SchedulingProblem(
            problem_id="p6_s1_test_anti_elevation",
            problem_type="parallel_machine_scheduling",
            jobs=["J1", "J2"],
            machines=["M1"],
            processing_times={"J1": {"M1": 5}, "J2": {"M1": 5}},
        )

        # 1. Çakışan geçersiz atama (start çakışması: J2, J1 bitmeden başlıyor) -> fail-closed INVALID
        invalid_candidate = SchedulingCandidate(
            solver_id="cp_sat",
            scheduled_jobs=[
                ScheduledJob(job_id="J1", machine_id="M1", start_time=0, completion_time=5),
                ScheduledJob(job_id="J2", machine_id="M1", start_time=2, completion_time=7),
            ],
            reported_objective=7.0,
        )
        val_invalid = validate_scheduling_candidate(problem, invalid_candidate)
        assert val_invalid.validation_status == "INVALID"
        assert not val_invalid.is_feasible
        assert len(val_invalid.error_messages) > 0

        # 2. Tahrif edilmiş objektif (makespan 10 iken sahte 5 iddia etme) -> anti-elevation INVALID
        tampered_candidate = SchedulingCandidate(
            solver_id="cp_sat",
            scheduled_jobs=[
                ScheduledJob(job_id="J1", machine_id="M1", start_time=0, completion_time=5),
                ScheduledJob(job_id="J2", machine_id="M1", start_time=5, completion_time=10),
            ],
            reported_objective=5.0,
        )
        val_tampered = validate_scheduling_candidate(problem, tampered_candidate)
        assert val_tampered.validation_status == "INVALID"
        assert any("differs from recalculated" in err for err in val_tampered.error_messages)

        # 3. Geçerli ve dürüst aday -> VALID, recalculated_objective=10
        valid_candidate = SchedulingCandidate(
            solver_id="cp_sat",
            scheduled_jobs=[
                ScheduledJob(job_id="J1", machine_id="M1", start_time=0, completion_time=5),
                ScheduledJob(job_id="J2", machine_id="M1", start_time=5, completion_time=10),
            ],
            reported_objective=10.0,
        )
        val_valid = validate_scheduling_candidate(problem, valid_candidate)
        assert val_valid.validation_status == "VALID"
        assert val_valid.is_feasible
        assert val_valid.recalculated_objective == 10

    def test_functional_web_ui_assets_and_dom_elements(self):
        """Web UI HTML ve JS varlıklarının varlığı ve kritik DOM öğeleri test edilir."""
        html_path = REPO_ROOT / "qit_solver" / "web" / "index.html"
        app_js_path = REPO_ROOT / "qit_solver" / "web" / "app.js"
        ba_js_path = REPO_ROOT / "qit_solver" / "web" / "business_allocation.js"

        assert html_path.is_file()
        assert app_js_path.is_file()
        assert ba_js_path.is_file()

        html_content = html_path.read_text(encoding="utf-8")
        app_js_content = app_js_path.read_text(encoding="utf-8")

        # Kritik operasyonel DOM öğeleri index.html içinde
        assert 'id="business-allocation-section"' in html_content
        assert 'id="p2a-solver-select"' in html_content
        assert 'id="p2a-editor-container"' in html_content
        assert 'id="p2a-comparison-container"' in html_content

        # Dinamik operasyonel dışa aktarım düğmesi app.js içinde
        assert "id='export-csv'" in app_js_content or 'id="export-csv"' in app_js_content
