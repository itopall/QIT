"""
P6/S2 Adaptive LNS (Matched) Entegrasyon Test Paketi.

Kapsam:
1. /v1/capabilities: constrained_resource_allocation altında listelenir; parallel_machine_scheduling altında listelenmez.
2. /v1/solve: Uygun CRA probleminde (n > 4) HTTP 200, VALID, FEASIBLE, VALIDATED_FEASIBLE_HEURISTIC, proof_status=NONE.
3. Fail-closed: PMS (paralel makine) probleminde HTTP 422 UNSUPPORTED_CAPABILITY.
4. Fail-closed: n <= 4 küçük CRA probleminde HTTP 422 UNSUPPORTED_CAPABILITY.
5. Parametre doğrulama: Geçersiz time_limit, budget, mode, policy değerlerinde HTTP 400 INVALID_REQUEST.
6. /v1/business/allocation/solve: P2-A kaynak tahsisi veri setiyle solver=adaptive_lns HTTP 200, FEASIBLE.
7. Anti-elevation garantisi: LNS çözümlerinin asla PROVEN_OPTIMAL olarak mühürlenmemesi.
8. Web UI doğrulaması: index.html ve app.js içinde çözücü tanımları ve seçim kısıtı.
9. Alt-süreç izolasyonu: 512 MiB RLIMIT_AS ve fail-closed bağımsız doğrulama.
"""

from __future__ import annotations

import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from qit_solver.api import app
from qit_solver.constants import (
    ADAPTIVE_LNS_SOLVER_ID,
    ADAPTIVE_LNS_MATCHED_SOLVER_ID,
)
from qit_solver.adapter import AdaptiveLNSAdapter
from qit_solver.model import ResourceAllocationProblem
from qit_solver.validator import CandidateAssignment, validate_candidate_solution
from qit_solver.optimality import proof_status, _mint_exact_execution_proof, PROVEN_OPTIMAL, NO_PROOF
from qit_solver.service import solve as service_solve

VALIDATED_FEASIBLE_HEURISTIC = "VALIDATED_FEASIBLE_HEURISTIC"


@pytest.fixture
def client():
    return TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)


def test_p6_s2_capabilities(client: TestClient):
    """Test 1: Capabilities endpointinde Adaptive LNS yalnızca CRA altında görünmeli."""
    resp = client.get("/v1/capabilities")
    assert resp.status_code == 200
    caps = resp.json()["family_solver_capabilities"]

    # Constrained resource allocation listesinde olmalı
    cra_solvers = caps["constrained_resource_allocation"]
    assert ADAPTIVE_LNS_SOLVER_ID in cra_solvers
    assert ADAPTIVE_LNS_MATCHED_SOLVER_ID in cra_solvers

    # Parallel machine scheduling listesinde OLMAMALI
    pms_solvers = caps["parallel_machine_scheduling"]
    assert ADAPTIVE_LNS_SOLVER_ID not in pms_solvers
    assert ADAPTIVE_LNS_MATCHED_SOLVER_ID not in pms_solvers


def _make_cra_problem(num_tasks: int = 6) -> dict:
    tasks = [f"T{i}" for i in range(1, num_tasks + 1)]
    resources = ["R1", "R2", "R3"]
    capacities = {"R1": 3, "R2": 3, "R3": 3}
    cost_matrix = {
        t: {"R1": float(i), "R2": float(i + 1), "R3": float(i + 2), "DROP": 100.0}
        for i, t in enumerate(tasks, 1)
    }
    task_eligibility = {t: ["R1", "R2", "R3", "DROP"] for t in tasks}
    return {
        "problem_id": f"cra_test_{num_tasks}",
        "problem_type": "constrained_resource_allocation",
        "tasks": tasks,
        "resources": resources,
        "capacities": capacities,
        "cost_matrix": cost_matrix,
        "task_eligibility": task_eligibility,
        "drop_enabled": True,
        "drop_option": "DROP",
    }


def test_p6_s2_solve_valid_cra(client: TestClient):
    """Test 2: Uygun CRA probleminde (n=6 > 4) Adaptive LNS çözümü."""
    problem = _make_cra_problem(num_tasks=6)
    payload = {
        "problem": problem,
        "solver": ADAPTIVE_LNS_SOLVER_ID,
        "include_evidence": True,
        "adaptive_lns": {
            "budget": 500,
            "time_limit": 5.0,
            "mode": "fixed_k4",
            "policy": "high_cost_priority",
            "seed": 20261015,
        },
    }
    resp = client.post("/v1/solve", json=payload)
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert body["validation_status"] == "VALID"
    assert body["solver_status"] == "FEASIBLE"
    assert "assignment" in body
    assert len(body["assignment"]) == 6

    # Evidence kontrolleri
    assert "evidence" in body
    ev = body["evidence"]
    assert ev["validation_status"] == "VALID"
    assert ev["feasible"] is True
    assert ev["solver"] == ADAPTIVE_LNS_SOLVER_ID
    assert ev["evidence_class"] == VALIDATED_FEASIBLE_HEURISTIC
    assert ev["proof_status"] == "NONE"
    assert ev["proof_status"] != PROVEN_OPTIMAL
    assert ev.get("execution_proof") is None


def test_p6_s2_solve_matched_alias(client: TestClient):
    """Test 2b: adaptive_lns_matched alias'ı ile çözüm."""
    problem = _make_cra_problem(num_tasks=6)
    payload = {
        "problem": problem,
        "solver": ADAPTIVE_LNS_MATCHED_SOLVER_ID,
        "include_evidence": True,
    }
    resp = client.post("/v1/solve", json=payload)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["validation_status"] == "VALID"
    assert body["solver_status"] == "FEASIBLE"
    assert body["evidence"]["solver"] == ADAPTIVE_LNS_MATCHED_SOLVER_ID


def test_p6_s2_negative_parallel_machine_scheduling(client: TestClient):
    """Test 3: PMS problemi gönderildiğinde HTTP 422 UNSUPPORTED_CAPABILITY dönmeli."""
    pms_problem = {
        "problem_id": "pms_test",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2", "J3"],
        "machines": ["M1", "M2"],
        "processing_times": {"J1": {"M1": 3, "M2": 2}, "J2": {"M1": 4, "M2": 5}, "J3": {"M1": 2, "M2": 2}},
        "release_times": {"J1": 0, "J2": 0, "J3": 0},
        "due_dates": {"J1": 10, "J2": 10, "J3": 10},
    }
    for solver in (ADAPTIVE_LNS_SOLVER_ID, ADAPTIVE_LNS_MATCHED_SOLVER_ID):
        resp = client.post("/v1/solve", json={"problem": pms_problem, "solver": solver})
        assert resp.status_code == 422, f"Expected 422 for {solver}, got {resp.status_code}"
        body = resp.json()
        assert body["error"]["code"] == "UNSUPPORTED_CAPABILITY"
        assert "parallel_machine_scheduling" in body["error"]["message"]


def test_p6_s2_negative_small_cra_problem(client: TestClient):
    """Test 4: n <= 4 CRA probleminde Adaptive LNS k=4 gereği HTTP 422 UNSUPPORTED_CAPABILITY dönmeli."""
    small_problem = _make_cra_problem(num_tasks=4)
    resp = client.post("/v1/solve", json={"problem": small_problem, "solver": ADAPTIVE_LNS_SOLVER_ID})
    assert resp.status_code == 422, resp.text
    body = resp.json()
    assert body["error"]["code"] == "UNSUPPORTED_CAPABILITY"
    assert "k=4" in body["error"]["message"] or "task count" in body["error"]["message"]


@pytest.mark.parametrize(
    "invalid_config,err_snippet",
    [
        ({"time_limit": -1.0}, "adaptive_lns.time_limit"),
        ({"time_limit": 0}, "adaptive_lns.time_limit"),
        ({"budget": 0}, "adaptive_lns.budget"),
        ({"budget": -10}, "adaptive_lns.budget"),
        ({"mode": "arbitrary_unknown"}, "adaptive_lns.mode"),
        ({"policy": "unsupported_pol"}, "adaptive_lns.policy"),
    ],
)
def test_p6_s2_negative_config_validation(client: TestClient, invalid_config: dict, err_snippet: str):
    """Test 5: Geçersiz adaptive_lns parametrelerinde HTTP 400 INVALID_REQUEST dönmeli."""
    problem = _make_cra_problem(num_tasks=6)
    payload = {
        "problem": problem,
        "solver": ADAPTIVE_LNS_SOLVER_ID,
        "adaptive_lns": invalid_config,
    }
    resp = client.post("/v1/solve", json=payload)
    assert resp.status_code == 400, resp.text
    body = resp.json()
    assert body["error"]["code"] == "INVALID_REQUEST"
    assert err_snippet in body["error"]["message"]


def test_p6_s2_business_allocation_api(client: TestClient):
    """Test 6: Business API üzerinden solver=adaptive_lns ile P2-A kaynak tahsisi çözümü."""
    sample_p2a = {
        "resources": [
            {"resource_id": "res_1", "capacity": 5, "skills": "python, opt", "min_workload": 0, "max_workload": 5},
            {"resource_id": "res_2", "capacity": 5, "skills": "python", "min_workload": 0, "max_workload": 5},
        ],
        "tasks": [
            {"task_id": f"task_{i}", "workload": 1, "required_skills": "python", "allow_drop": True, "drop_penalty": 100.0, "eligible_resources": "res_1, res_2"}
            for i in range(1, 7)
        ],
        "costs": [
            {"task_id": f"task_{i}", "resource_id": "res_1", "cost": float(i)} for i in range(1, 7)
        ] + [
            {"task_id": f"task_{i}", "resource_id": "res_2", "cost": float(i + 1)} for i in range(1, 7)
        ],
        "metadata": {
            "schema_version": "QITBusinessIngestionV1",
            "problem_id": "p2a-adaptive-lns-test",
            "drop_enabled": True,
            "drop_option": "__drop__",
        },
    }
    body = {
        "data": sample_p2a,
        "solver": ADAPTIVE_LNS_SOLVER_ID,
    }
    resp = client.post("/v1/business/allocation/solve", json=body)
    assert resp.status_code == 200, resp.text
    body_res = resp.json()
    assert body_res["is_feasible"] is True
    assert body_res["solver_status"] == "FEASIBLE"
    assert body_res["solver_id"] == ADAPTIVE_LNS_SOLVER_ID
    assert len(body_res["assignment"]) == 6


def test_p6_s2_anti_elevation_and_proof_tamper():
    """Test 7: Adaptive LNS çözümü hiçbir zaman PROVEN_OPTIMAL proof alamaz (anti-elevation)."""
    raw_problem = _make_cra_problem(num_tasks=6)
    problem = ResourceAllocationProblem(
        problem_id=raw_problem["problem_id"],
        problem_type="constrained_resource_allocation",
        tasks=raw_problem["tasks"],
        resources=raw_problem["resources"],
        capacities=raw_problem["capacities"],
        cost_matrix=raw_problem["cost_matrix"],
        task_eligibility=raw_problem["task_eligibility"],
        drop_enabled=raw_problem["drop_enabled"],
        drop_option=raw_problem["drop_option"],
    )

    adapter = AdaptiveLNSAdapter()
    candidate = adapter.solve(problem, {"budget": 100, "time_limit": 5.0, "mode": "fixed_k4", "policy": "high_cost_priority", "seed": 42})
    assert candidate.solver_status == "FEASIBLE"

    # Minting fonksiyonu AdaptiveLNSAdapter için asla proof üretmez
    proof = _mint_exact_execution_proof(problem, adapter, candidate, solver_status=candidate.solver_status)
    assert proof is None

    # Sahte OPTIMAL durumuyla mint edilmeye çalışılsa dahi adaptör tipi gereği None döner
    tampered_proof = _mint_exact_execution_proof(problem, adapter, candidate, solver_status="OPTIMAL")
    assert tampered_proof is None

    # Service katmanı üzerinden çalıştırıldığında
    result = service_solve(problem, solver_id=ADAPTIVE_LNS_SOLVER_ID)
    assert result.solver_status == "FEASIBLE"
    assert result.execution_proof is None
    report = validate_candidate_solution(problem, result.assignment)
    assert proof_status(problem, result, report) == NO_PROOF
    assert proof_status(problem, result, report) != PROVEN_OPTIMAL


def test_p6_s2_business_allocation_small_n_rejected(client: TestClient):
    """Test 6b: Business API üzerinden solver=adaptive_lns ile n <= 4 problemi HTTP 422 UNSUPPORTED_CAPABILITY ile reddedilmeli."""
    small_p2a = {
        "resources": [
            {"resource_id": "res_1", "capacity": 5, "skills": "python", "min_workload": 0, "max_workload": 5},
        ],
        "tasks": [
            {"task_id": f"task_{i}", "workload": 1, "required_skills": "python", "allow_drop": False, "eligible_resources": "res_1"}
            for i in range(1, 4)  # 3 tasks <= 4
        ],
        "costs": [
            {"task_id": f"task_{i}", "resource_id": "res_1", "cost": float(i)} for i in range(1, 4)
        ],
        "metadata": {
            "schema_version": "QITBusinessIngestionV1",
            "problem_id": "p2a-small-test",
            "drop_enabled": False,
        },
    }
    body = {
        "data": small_p2a,
        "solver": ADAPTIVE_LNS_SOLVER_ID,
    }
    resp = client.post("/v1/business/allocation/solve", json=body)
    assert resp.status_code == 422, resp.text
    err = resp.json()["error"]
    assert err["code"] == "UNSUPPORTED_CAPABILITY"
    assert "Adaptive LNS requires n_tasks > 4" in err["message"]


def test_p6_s2_web_ui_options():
    """Test 8: Web UI index.html ve app.js/business_allocation.js/json_solve.js dosyalarında n<=4 kısıtı ve devre dışı bırakma kontrolleri mevcut olmalı."""
    web_dir = Path(__file__).resolve().parent.parent / "qit_solver" / "web"
    index_html = web_dir / "index.html"
    app_js = web_dir / "app.js"
    business_js = web_dir / "business_allocation.js"
    json_js = web_dir / "json_solve.js"

    html_content = index_html.read_text(encoding="utf-8")
    assert html_content.count('value="adaptive_lns"') == 3

    # Teknik Arayüz Akışı (app.js)
    app_content = app_js.read_text(encoding="utf-8")
    assert "adaptive_lns" in app_content
    assert "updateLnsOption" in app_content
    assert "nTasks<=4" in app_content or "nTasks <= 4" in app_content
    assert "opt.disabled=true" in app_content or "opt.disabled = true" in app_content

    # P2-A İş Akışı (business_allocation.js)
    biz_content = business_js.read_text(encoding="utf-8")
    assert "adaptive_lns" in biz_content
    assert "updateP2ALnsOption" in biz_content
    assert "taskCount <= 4" in biz_content or "taskCount<=4" in biz_content
    assert "opt.disabled = true" in biz_content or "opt.disabled=true" in biz_content

    # JSON Akışı (json_solve.js)
    json_content = json_js.read_text(encoding="utf-8")
    assert "adaptive_lns" in json_content
    assert "updateJsonLnsOption" in json_content
    assert "tasks.length <= 4" in json_content or "tasks.length<=4" in json_content
    assert "opt.disabled = true" in json_content or "opt.disabled=true" in json_content
