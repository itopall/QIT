"""
QIT P6/S4 — CP-SAT ve Adaptive LNS (Matched) Ölçek ve Zorluk Profili Test Paketi.

Kapsam:
1. Problem Jeneratörü Doğrulaması:
   - "balanced" ve "tight_constrained" zorluk profilleri.
   - Sıkı profil kapasite darboğazı: sum(capacities) == num_tasks.
   - Kısıtlı uygunluk: Her iş yalnızca 2 kaynağa atanabilir.
   - Dengeli profil: sum(capacities) >= 1.4 * num_tasks ve tam serbest uygunluk.
2. Deterministik Karşılaştırma Sözleşmesi:
   - Sabit tohum, aynı problem örnekleri, eşit süre bütçesi.
   - n=20, 40, 60, 80 katmanları.
3. Optimumluk ve Anti-Elevation Güvencesi:
   - CP-SAT optimal olduğunda PROVEN_OPTIMAL ve VALIDATED_PROVEN_OPTIMAL döner.
   - Adaptive LNS (Matched) optimal maliyeti bulsa dahi ASLA PROVEN_OPTIMAL olamaz (proof_status: NONE, VALIDATED_FEASIBLE_HEURISTIC).
4. Gerçek Ağ Ölçümü ve TestClient Ayrımı:
   - TestClient doğrudan ASGI bellek-içi simülasyondur; gerçek ağ kanıtı sayılmaz.
   - Gerçek HTTP ölçümü 127.0.0.1 tek Uvicorn worker üzerinden TCP soketi ile yapılır.
5. Fail-Closed Hata ve Sınır Koruması:
   - PMS çizelgeleme problemi reddi (HTTP 422 UNSUPPORTED_CAPABILITY).
   - n <= 4 küçük problem reddi (HTTP 422 UNSUPPORTED_CAPABILITY).
6. Artefakt Bütünlüğü:
   - JSON ve CSV raporlarının şeması, alanları ve NOT_MEASURED bellek kaydı.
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
from scripts.run_p6_s4_cpsat_lns_scale_comparison import (
    make_cra_scale_problem,
    make_negative_pms_problem,
    make_negative_small_cra_problem,
    start_isolated_uvicorn_server,
)


@pytest.fixture
def client():
    return TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)


@pytest.mark.parametrize("n_tasks", [20, 40, 60, 80])
def test_p6_s4_difficulty_profiles_structure(n_tasks: int):
    """Test 1: Zorluk profillerinin matematiksel ve yapısal özelliklerinin doğrulanması."""
    # 1. Dengeli Profil
    prob_b = make_cra_scale_problem(num_tasks=n_tasks, profile="balanced", seed=42)
    assert len(prob_b["tasks"]) == n_tasks
    total_cap_b = sum(prob_b["capacities"].values())
    assert total_cap_b >= int(n_tasks * 1.4), "Dengeli profilde toplam kapasite >= %140 olmalıdır."
    for t in prob_b["tasks"]:
        # Tam serbestlik: tüm kaynaklar + DROP
        assert len(prob_b["task_eligibility"][t]) == len(prob_b["resources"]) + 1

    # 2. Sıkı Kapasite & Kısıtlı Uygunluk Profili
    prob_t = make_cra_scale_problem(num_tasks=n_tasks, profile="tight_constrained", seed=42)
    assert len(prob_t["tasks"]) == n_tasks
    total_cap_t = sum(prob_t["capacities"].values())
    assert total_cap_t == n_tasks, "Sıkı profilde toplam kapasite tam olarak n olmalıdır (darboğaz)."
    for t in prob_t["tasks"]:
        # Kısıtlı uygunluk: yalnızca 2 kaynak + DROP
        elig = prob_t["task_eligibility"][t]
        res_elig = [r for r in elig if r != "DROP"]
        assert len(res_elig) == 2, "Sıkı profilde her iş yalnızca 2 kaynağa atanabilir olmalıdır."


@pytest.mark.parametrize("profile", ["balanced", "tight_constrained"])
def test_p6_s4_smoke_comparison_n20(client: TestClient, profile: str):
    """Test 2: n=20 üzerinde CP-SAT ve Adaptive LNS HTTP API duman karşılaştırması ve anti-elevation kontrolü."""
    problem = make_cra_scale_problem(num_tasks=20, profile=profile, seed=42)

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
    assert cp_data["solver_status"] in ("OPTIMAL", "FEASIBLE")
    if cp_data["solver_status"] == "OPTIMAL":
        assert cp_data["evidence"]["proof_status"] == "PROVEN_OPTIMAL"

    # 2. Adaptive LNS Çözümü
    lns_resp = client.post(
        "/v1/solve",
        json={
            "problem": problem,
            "solver": ADAPTIVE_LNS_MATCHED_SOLVER_ID,
            "include_evidence": True,
            "adaptive_lns": {
                "budget": 50,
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
    # Anti-elevation garantisi
    assert lns_data["evidence"]["proof_status"] != "PROVEN_OPTIMAL"
    assert lns_data["evidence"]["proof_status"] in ("NONE", "NO_PROOF")
    assert lns_data["evidence"]["evidence_class"] == "VALIDATED_FEASIBLE_HEURISTIC"


def test_p6_s4_negative_pms_rejection(client: TestClient):
    """Test 3: PMS çizelgeleme problemi Adaptive LNS ile istendiğinde 422 UNSUPPORTED_CAPABILITY dönmelidir."""
    pms_prob = make_negative_pms_problem()
    for s_id in (ADAPTIVE_LNS_SOLVER_ID, ADAPTIVE_LNS_MATCHED_SOLVER_ID):
        resp = client.post("/v1/solve", json={"problem": pms_prob, "solver": s_id})
        assert resp.status_code == 422
        body = resp.json()
        assert body["error"]["code"] == "UNSUPPORTED_CAPABILITY"


def test_p6_s4_negative_small_n_rejection(client: TestClient):
    """Test 4: n <= 4 CRA problemi Adaptive LNS ile istendiğinde 422 UNSUPPORTED_CAPABILITY dönmelidir."""
    small_prob = make_negative_small_cra_problem()
    for s_id in (ADAPTIVE_LNS_SOLVER_ID, ADAPTIVE_LNS_MATCHED_SOLVER_ID):
        resp = client.post("/v1/solve", json={"problem": small_prob, "solver": s_id})
        assert resp.status_code == 422
        body = resp.json()
        assert body["error"]["code"] == "UNSUPPORTED_CAPABILITY"


def test_p6_s4_artifact_integrity_and_not_measured_memory():
    """Test 5: P6/S4 JSON ve CSV rapor dosyalarının bütünlüğü ve NOT_MEASURED bellek kuralı."""
    repo_root = Path(__file__).resolve().parent.parent
    json_path = repo_root / "reports/p6_s4_cpsat_lns_scale_comparison.json"
    csv_path = repo_root / "reports/p6_s4_cpsat_lns_scale_comparison.csv"

    if not json_path.exists() or not csv_path.exists():
        pytest.skip("P6/S4 rapor artefaktları henüz üretilmedi (NOT_RUN).")

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["metadata"]["task"] == "P6/S4"
    assert data["metadata"]["scientific_boundaries"]["default_solver"] == "cp_sat"
    assert data["metadata"]["scientific_boundaries"]["quantum_status"] == "EXCLUDED_FROM_PILOT"
    assert data["metadata"]["scientific_boundaries"]["quantum_advantage_claimed"] is False
    assert data["metadata"]["scientific_boundaries"]["statistical_advantage_claimed"] is False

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


def test_p6_s4_real_uvicorn_live_network_call():
    """Test 6: Canlı Uvicorn HTTP sunucusuna gerçek TCP socket çağrısı."""
    repo_root = Path(__file__).resolve().parent.parent

    with start_isolated_uvicorn_server(host="127.0.0.1", worktree_root=repo_root) as base_url:
        if base_url is None:
            pytest.skip("Uvicorn sunucusu başlatılamadı (ortam kısıtı / NOT_RUN).")

        prob = make_cra_scale_problem(num_tasks=20, profile="balanced", seed=42)
        payload = json.dumps({
            "problem": prob,
            "solver": CP_SAT_SOLVER_ID,
            "include_evidence": True,
            "cp_sat": {"time_limit": 5.0, "random_seed": 42},
        }).encode("utf-8")

        req = urllib.request.Request(
            f"{base_url}/v1/solve",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert data["validation_status"] == "VALID"
            assert data["solver_status"] in ("OPTIMAL", "FEASIBLE")
