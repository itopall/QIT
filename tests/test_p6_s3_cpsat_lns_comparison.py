"""
QIT P6/S3 — CP-SAT ve Adaptive LNS (Matched) Karşılaştırma Test Paketi.

Kapsam:
1. Gerçek HTTP API (/v1/solve) üzerinden n > 4 (n=6, 8, 10, 12) CRA problemlerinde
   CP-SAT ve Adaptive LNS karşılaştırması.
2. Deterministik maliyet, süre, fizibilite ve optimumluk kanıtı doğrulaması:
   - CP-SAT: PROVEN_OPTIMAL, VALID, VALIDATED_PROVEN_OPTIMAL
   - Adaptive LNS: NONE / NO_PROOF, VALID, VALIDATED_FEASIBLE_HEURISTIC (asla PROVEN_OPTIMAL değil)
3. Hata senaryoları (fail-closed):
   - PMS çizelgeleme problemi reddi (HTTP 422 UNSUPPORTED_CAPABILITY)
   - n <= 4 CRA problemi reddi (HTTP 422 UNSUPPORTED_CAPABILITY)
   - P2-A n <= 4 iş problemi reddi (HTTP 422 UNSUPPORTED_CAPABILITY)
4. UI ve API çözücü haritalama sözleşmesi (app.js, business_allocation.js, json_solve.js, index.html).
5. Ölçüm ve telemetri sözleşmesi: Bellek telemetrisi NOT_MEASURED beyanı.
6. P6/S3-b Bağımsız Doğrulama Sözleşmesi:
   - TestClient ile Gerçek Uvicorn HTTP sunucusu ölçümlerinin açık ayrımı.
   - TestClient ölçümlerinin gerçek ağ HTTP kanıtı olarak sunulmaması güvencesi.
   - HTTP gecikmesi, çözücü süresi ve bellek metrik kaynaklarının açık beyanı.
   - Canlı 127.0.0.1 tek worker Uvicorn üzerinde gerçek HTTP testi doğrulaması.
"""

from __future__ import annotations

import csv
import json
import urllib.error
import urllib.request
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from qit_solver.api import app
from qit_solver.constants import (
    ADAPTIVE_LNS_MATCHED_SOLVER_ID,
    ADAPTIVE_LNS_SOLVER_ID,
    CP_SAT_SOLVER_ID,
)
from scripts.run_p6_s3_cpsat_lns_comparison import (
    make_deterministic_cra_problem,
    make_pms_problem,
    make_small_negative_problem,
    start_isolated_uvicorn_server,
)


@pytest.fixture
def client():
    return TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)


@pytest.mark.parametrize("n_tasks", [6, 8, 10, 12])
def test_p6_s3_http_comparison_cra_instances(client: TestClient, n_tasks: int):
    """Test 1: n > 4 deterministik CRA problemlerinde CP-SAT ve Adaptive LNS HTTP API karşılaştırması."""
    problem = make_deterministic_cra_problem(num_tasks=n_tasks, seed=42)

    # 1. CP-SAT Çözümü
    cp_resp = client.post(
        "/v1/solve",
        json={
            "problem": problem,
            "solver": CP_SAT_SOLVER_ID,
            "include_evidence": True,
            "cp_sat": {"time_limit": 5.0, "random_seed": 42},
        },
    )
    assert cp_resp.status_code == 200, cp_resp.text
    cp_data = cp_resp.json()
    assert cp_data["validation_status"] == "VALID"
    assert cp_data["solver_status"] == "OPTIMAL"
    cp_ev = cp_data.get("evidence", {})
    assert cp_ev.get("proof_status") == "PROVEN_OPTIMAL"
    assert cp_ev.get("evidence_class") in ("VALIDATED_PROVEN_OPTIMAL", "VALIDATED_FEASIBLE_CP_SAT")
    assert cp_data["objective_value"] is not None

    # 2. Adaptive LNS Çözümü
    lns_resp = client.post(
        "/v1/solve",
        json={
            "problem": problem,
            "solver": ADAPTIVE_LNS_MATCHED_SOLVER_ID,
            "include_evidence": True,
            "adaptive_lns": {
                "budget": 100,
                "time_limit": 5.0,
                "mode": "adaptive_k4_k6",
                "policy": "high_cost_priority",
                "seed": 42,
            },
        },
    )
    assert lns_resp.status_code == 200, lns_resp.text
    lns_data = lns_resp.json()
    assert lns_data["validation_status"] == "VALID"
    assert lns_data["solver_status"] == "FEASIBLE"
    lns_ev = lns_data.get("evidence", {})
    # Anti-elevation kuralı: LNS ASLA PROVEN_OPTIMAL olamaz
    assert lns_ev.get("proof_status") != "PROVEN_OPTIMAL"
    assert lns_ev.get("proof_status") in ("NONE", "NO_PROOF")
    assert lns_ev.get("evidence_class") == "VALIDATED_FEASIBLE_HEURISTIC"
    assert lns_data["objective_value"] is not None

    # Her iki çözüm de fizibildir
    assert cp_data["objective_value"] <= lns_data["objective_value"] + 1e-6


def test_p6_s3_negative_unsupported_pms_rejection(client: TestClient):
    """Test 2: Çizelgeleme problemi (PMS) Adaptive LNS ile çağrıldığında 422 UNSUPPORTED_CAPABILITY dönmeli."""
    pms_prob = make_pms_problem()
    for s_id in (ADAPTIVE_LNS_SOLVER_ID, ADAPTIVE_LNS_MATCHED_SOLVER_ID):
        resp = client.post("/v1/solve", json={"problem": pms_prob, "solver": s_id})
        assert resp.status_code == 422, resp.text
        body = resp.json()
        assert body["error"]["code"] == "UNSUPPORTED_CAPABILITY"
        assert "parallel_machine_scheduling" in body["error"]["message"]


@pytest.mark.parametrize("n_tasks", [3, 4])
def test_p6_s3_negative_small_n_rejection(client: TestClient, n_tasks: int):
    """Test 3: n <= 4 CRA problemleri Adaptive LNS ile çağrıldığında 422 UNSUPPORTED_CAPABILITY dönmeli."""
    small_prob = make_small_negative_problem(n_tasks)
    resp = client.post("/v1/solve", json={"problem": small_prob, "solver": ADAPTIVE_LNS_SOLVER_ID})
    assert resp.status_code == 422, resp.text
    body = resp.json()
    assert body["error"]["code"] == "UNSUPPORTED_CAPABILITY"
    assert "k=4" in body["error"]["message"] or "task count" in body["error"]["message"]


def test_p6_s3_negative_business_p2a_small_n_rejection(client: TestClient):
    """Test 4: P2-A Kaynak Tahsisi n <= 4 durumunda solver=adaptive_lns 422 UNSUPPORTED_CAPABILITY dönmeli."""
    p2a_small_payload = {
        "data": {
            "resources": [{"resource_id": "res_1", "capacity": 5, "skills": "python", "min_workload": 0, "max_workload": 5}],
            "tasks": [
                {"task_id": f"task_{i}", "workload": 1, "required_skills": "python", "allow_drop": False, "eligible_resources": "res_1"}
                for i in range(1, 4)
            ],
            "costs": [{"task_id": f"task_{i}", "resource_id": "res_1", "cost": float(i)} for i in range(1, 4)],
            "metadata": {
                "schema_version": "QITBusinessIngestionV1",
                "problem_id": "p2a-small-test",
                "drop_enabled": False,
            },
        },
        "solver": ADAPTIVE_LNS_SOLVER_ID,
    }
    resp = client.post("/v1/business/allocation/solve", json=p2a_small_payload)
    assert resp.status_code == 422, resp.text
    err = resp.json()["error"]
    assert err["code"] == "UNSUPPORTED_CAPABILITY"
    assert "n_tasks > 4" in err["message"] or "k=4" in err["message"]


def test_p6_s3_ui_and_api_solver_contract():
    """Test 5: Web UI ve API dosyalarında çözücü tanımları ve seçim kuralları tam eşleşmeli."""
    repo_root = Path(__file__).resolve().parent.parent

    # index.html
    html_file = repo_root / "qit_solver/web/index.html"
    assert html_file.exists()
    html_content = html_file.read_text(encoding="utf-8")
    assert 'value="adaptive_lns"' in html_content
    assert 'value="cp_sat"' in html_content

    # app.js
    app_js = repo_root / "qit_solver/web/app.js"
    assert app_js.exists()
    app_content = app_js.read_text(encoding="utf-8")
    assert "updateLnsOption" in app_content
    assert "adaptive_lns" in app_content
    assert "adaptive_lns_matched" in app_content

    # business_allocation.js
    biz_js = repo_root / "qit_solver/web/business_allocation.js"
    assert biz_js.exists()
    biz_content = biz_js.read_text(encoding="utf-8")
    assert "updateP2ALnsOption" in biz_content
    assert "taskCount <= 4" in biz_content

    # json_solve.js
    json_js = repo_root / "qit_solver/web/json_solve.js"
    assert json_js.exists()
    json_content = json_js.read_text(encoding="utf-8")
    assert "updateJsonLnsOption" in json_content


def test_p6_s3_evidence_and_memory_contract():
    """Test 6: P6/S3 JSON/CSV raporlarında bellek telemetrisinin NOT_MEASURED olduğunu doğrular."""
    repo_root = Path(__file__).resolve().parent.parent
    json_path = repo_root / "reports/p6_s3_cpsat_lns_comparison.json"
    csv_path = repo_root / "reports/p6_s3_cpsat_lns_comparison.csv"

    assert json_path.exists(), "P6/S3 JSON raporu mevcut olmalıdır."
    assert csv_path.exists(), "P6/S3 CSV raporu mevcut olmalıdır."

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["metadata"]["task"] == "P6/S3"
    assert data["metadata"]["default_solver"] == "cp_sat"
    assert data["metadata"]["quantum_status"] == "EXCLUDED_FROM_PILOT"

    for rec in data["records"]:
        assert rec["memory_usage"] == "NOT_MEASURED"
        assert rec["is_feasible"] is True
        if "lns" in rec["solver"]:
            assert rec["proof_status"] != "PROVEN_OPTIMAL"

    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    assert len(rows) == len(data["records"])
    for row in rows:
        assert row["memory_usage"] == "NOT_MEASURED"
        if "lns" in row["solver"]:
            assert row["proof_status"] != "PROVEN_OPTIMAL"


def test_p6_s3b_testclient_vs_real_uvicorn_distinction_contract():
    """Test 7 (P6/S3-b): TestClient ile Gerçek Uvicorn HTTP ayrımı ve metrik kaynakları sözleşmesi."""
    repo_root = Path(__file__).resolve().parent.parent
    json_path = repo_root / "reports/p6_s3_cpsat_lns_comparison.json"

    assert json_path.exists(), "P6/S3 JSON raporu mevcut olmalıdır."
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    meta = data["metadata"]
    # TestClient ayrımı beyanı
    assert "testclient_distinction" in meta
    assert "mock" in meta["testclient_distinction"].lower() or "asgi" in meta["testclient_distinction"].lower()
    assert "real network" in meta["testclient_distinction"].lower() or "gerçek ağ" in meta["testclient_distinction"].lower()

    # Metrik kaynakları
    metric_sources = meta.get("metric_sources", {})
    assert "http_latency_ms" in metric_sources
    assert "testclient_latency_ms" in metric_sources
    assert "solver_wall_seconds" in metric_sources
    assert "memory_usage" in metric_sources

    for rec in data["records"]:
        assert "real_uvicorn_latency_ms" in rec
        assert "testclient_latency_ms" in rec
        assert "http_latency_source" in rec
        assert "solver_time_source" in rec
        assert "memory_source" in rec


def test_p6_s3b_real_uvicorn_live_execution():
    """Test 8 (P6/S3-b): 127.0.0.1 üzerinde tek worker Uvicorn sunucusuna gerçek TCP HTTP isteği doğrulaması."""
    repo_root = Path(__file__).resolve().parent.parent

    with start_isolated_uvicorn_server(host="127.0.0.1", worktree_root=repo_root) as base_url:
        if base_url is None:
            pytest.skip("Uvicorn sunucusu başlatılamadı (ortam kısıtı / NOT_RUN).")

        # 1. CP-SAT Gerçek HTTP İsteği
        prob = make_deterministic_cra_problem(num_tasks=6, seed=42)
        cp_payload = json.dumps({
            "problem": prob,
            "solver": CP_SAT_SOLVER_ID,
            "include_evidence": True,
            "cp_sat": {"time_limit": 5.0, "random_seed": 42},
        }).encode("utf-8")

        req_cp = urllib.request.Request(
            f"{base_url}/v1/solve",
            data=cp_payload,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req_cp, timeout=10.0) as resp:
            assert resp.status == 200
            body_cp = json.loads(resp.read().decode("utf-8"))
            assert body_cp["validation_status"] == "VALID"
            assert body_cp["evidence"]["proof_status"] == "PROVEN_OPTIMAL"
            assert body_cp["objective_value"] == 72.0

        # 2. Adaptive LNS Gerçek HTTP İsteği
        lns_payload = json.dumps({
            "problem": prob,
            "solver": ADAPTIVE_LNS_MATCHED_SOLVER_ID,
            "include_evidence": True,
            "adaptive_lns": {
                "budget": 50,
                "time_limit": 5.0,
                "mode": "adaptive_k4_k6",
                "policy": "high_cost_priority",
                "seed": 42,
            },
        }).encode("utf-8")

        req_lns = urllib.request.Request(
            f"{base_url}/v1/solve",
            data=lns_payload,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req_lns, timeout=10.0) as resp:
            assert resp.status == 200
            body_lns = json.loads(resp.read().decode("utf-8"))
            assert body_lns["validation_status"] == "VALID"
            assert body_lns["evidence"]["proof_status"] != "PROVEN_OPTIMAL"
            assert body_lns["evidence"]["proof_status"] in ("NONE", "NO_PROOF")
            assert body_lns["objective_value"] == 72.0
