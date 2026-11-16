"""
QIT P6/S5/S1 — İki Eksenli Problem Üreteci, Doğrulayıcı ve 8 Koşuluk Smoke Test Paketi.

Kapsam:
1. Determinizm: Aynı instance_seed aynı problem matrislerini ve aynı SHA-256 özetini üretir.
2. Çeşitlilik: Farklı instance_seed değerleri gerçekten farklı problem örnekleri oluşturur.
3. Zorluk Profili Doğrulaması: balanced (bol kapasite, tam serbestlik) ve tight_constrained (darboğaz, 2 kaynak kısıtı).
4. Fail-Closed Negatif Testler: Bilinmeyen profil, geçersiz boyut/tohum, PMS ve küçük CRA reddi.
5. Eşleşen Örnek (Matched Instance) Doğrulaması: CP-SAT ve Adaptive LNS birebir aynı girdiyi çözer.
6. Anti-Elevation Güvencesi: Adaptive LNS asla PROVEN_OPTIMAL olamaz.
7. 8 Koşuluk Karşılaştırma ve Sonuç Bütünlüğü.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict

import pytest
from fastapi.testclient import TestClient

from qit_solver.api import app
from qit_solver.constants import (
    ADAPTIVE_LNS_MATCHED_SOLVER_ID,
    CP_SAT_SOLVER_ID,
)
from qit_solver.p6_s5_generator import (
    compute_problem_sha256,
    make_cra_scale_problem,
    make_cra_two_axis_problem,
    make_negative_pms_problem,
    make_negative_small_cra_problem,
)
from scripts.run_p6_s5_cpsat_lns_smoke import (
    run_generator_smoke,
    save_smoke_reports,
)


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)


# ============================================================================
# 1. Determinizm ve Tekrarlanabilirlik Testleri
# ============================================================================

def test_generator_determinism_identical_sha256():
    """Aynı problem tohumu birebir aynı sözlüğü ve aynı SHA-256 özetini üretmelidir."""
    p1 = make_cra_two_axis_problem(num_tasks=20, profile="balanced", instance_seed=101)
    p2 = make_cra_two_axis_problem(num_tasks=20, profile="balanced", instance_seed=101)

    assert p1 == p2, "Aynı tohumla üretilen problem sözlükleri özdeş olmalıdır"
    assert p1["sha256"] == p2["sha256"], "SHA-256 özeti özdeş olmalıdır"
    assert p1["sha256"] == compute_problem_sha256(p1), "Hesaplanan SHA-256 uyuşmalıdır"

    # tight_constrained için de determinizm
    pt1 = make_cra_two_axis_problem(num_tasks=20, profile="tight_constrained", instance_seed=102)
    pt2 = make_cra_two_axis_problem(num_tasks=20, profile="tight_constrained", instance_seed=102)
    assert pt1 == pt2
    assert pt1["sha256"] == pt2["sha256"]


def test_generator_scale_problem_alias_determinism():
    """make_cra_scale_problem takma ad fonksiyonu deterministik olmalıdır."""
    p1 = make_cra_scale_problem(num_tasks=20, profile="balanced", instance_seed=101)
    p2 = make_cra_scale_problem(num_tasks=20, profile="balanced", seed=101)
    assert p1 == p2
    assert p1["sha256"] == p2["sha256"]


# ============================================================================
# 2. Farklı Örnek Çeşitlilik Testleri
# ============================================================================

def test_generator_diversity_different_seeds_produce_different_problems():
    """Farklı instance_seed değerleri gerçekten farklı problem örnekleri üretmelidir."""
    p101 = make_cra_two_axis_problem(num_tasks=20, profile="balanced", instance_seed=101)
    p102 = make_cra_two_axis_problem(num_tasks=20, profile="balanced", instance_seed=102)

    assert p101["sha256"] != p102["sha256"], "Farklı tohumlar farklı SHA-256 üretmelidir"
    assert p101["problem_id"] != p102["problem_id"], "Problem ID'leri farklı olmalıdır"
    assert p101["cost_matrix"] != p102["cost_matrix"], "Maliyet matrisleri farklı olmalıdır"

    pt101 = make_cra_two_axis_problem(num_tasks=20, profile="tight_constrained", instance_seed=101)
    pt102 = make_cra_two_axis_problem(num_tasks=20, profile="tight_constrained", instance_seed=102)

    assert pt101["sha256"] != pt102["sha256"]
    assert pt101["cost_matrix"] != pt102["cost_matrix"]
    assert pt101["task_eligibility"] != pt102["task_eligibility"], (
        "Sıkı profilde farklı tohumlar farklı uygun kaynak eşleşmeleri üretmelidir"
    )


# ============================================================================
# 3. Zorluk Profili Doğrulaması
# ============================================================================

def test_difficulty_profile_balanced_structure():
    """Balanced profili bol kapasite, tam uygunluk ve 250.0 DROP maliyeti sağlamalıdır."""
    p = make_cra_two_axis_problem(num_tasks=20, profile="balanced", instance_seed=101)
    assert p["problem_type"] == "constrained_resource_allocation"
    assert len(p["tasks"]) == 20
    assert len(p["resources"]) == 4

    total_cap = sum(p["capacities"].values())
    assert total_cap >= int(20 * 1.4), f"Toplam kapasite ({total_cap}) >= 1.4*n olmalıdır"

    for t, el in p["task_eligibility"].items():
        assert set(el) == set(p["resources"] + ["DROP"]), "Tüm işler tüm kaynaklara ve DROP'a uygun olmalıdır"
        assert p["cost_matrix"][t]["DROP"] == 250.0


def test_difficulty_profile_tight_constrained_structure():
    """Tight_constrained profili tam darboğaz (sum=n), 2 kaynak kısıtı ve 500.0 DROP sağlamalıdır."""
    p = make_cra_two_axis_problem(num_tasks=20, profile="tight_constrained", instance_seed=101)
    assert len(p["tasks"]) == 20
    assert len(p["resources"]) == 4

    total_cap = sum(p["capacities"].values())
    assert total_cap == 20, f"Sıkı profilde toplam kapasite ({total_cap}) tam olarak n=20 olmalıdır"

    for t, el in p["task_eligibility"].items():
        res_cands = [r for r in el if r != "DROP"]
        assert len(res_cands) == 2, f"{t} için uygun kaynak sayısı 2 olmalıdır, alınan: {res_cands}"
        assert "DROP" in el
        assert p["cost_matrix"][t]["DROP"] == 500.0


# ============================================================================
# 4. Fail-Closed Negatif Testler
# ============================================================================

def test_generator_invalid_profile_raises_value_error():
    """Bilinmeyen profil fail-closed olarak ValueError fırlatmalıdır."""
    with pytest.raises(ValueError, match="Bilinmeyen zorluk profili"):
        make_cra_two_axis_problem(num_tasks=20, profile="unknown_profile", instance_seed=101)


def test_generator_invalid_task_count_raises_value_error():
    """Negatif veya sıfır num_tasks fail-closed olarak ValueError fırlatmalıdır."""
    with pytest.raises(ValueError, match="num_tasks pozitif bir tamsayı olmalıdır"):
        make_cra_two_axis_problem(num_tasks=0, profile="balanced", instance_seed=101)

    with pytest.raises(ValueError, match="num_tasks pozitif bir tamsayı olmalıdır"):
        make_cra_two_axis_problem(num_tasks=-5, profile="balanced", instance_seed=101)


def test_generator_invalid_seed_raises_value_error():
    """Tamsayı olmayan instance_seed fail-closed olarak ValueError fırlatmalıdır."""
    with pytest.raises(ValueError, match="instance_seed tamsayı olmalıdır"):
        make_cra_two_axis_problem(num_tasks=20, profile="balanced", instance_seed="101")  # type: ignore


def test_negative_pms_rejection_via_api(client: TestClient):
    """PMS problemi Adaptive LNS ile çağrıldığında 422 UNSUPPORTED_CAPABILITY dönmelidir."""
    neg_pms = make_negative_pms_problem()
    resp = client.post("/v1/solve", json={"problem": neg_pms, "solver": ADAPTIVE_LNS_MATCHED_SOLVER_ID})
    assert resp.status_code == 422
    body = resp.json()
    assert body.get("error", {}).get("code") == "UNSUPPORTED_CAPABILITY"


def test_negative_small_cra_rejection_via_api(client: TestClient):
    """n=3 küçük CRA problemi Adaptive LNS ile çağrıldığında 422 UNSUPPORTED_CAPABILITY dönmelidir."""
    neg_small = make_negative_small_cra_problem()
    resp = client.post("/v1/solve", json={"problem": neg_small, "solver": ADAPTIVE_LNS_MATCHED_SOLVER_ID})
    assert resp.status_code == 422
    body = resp.json()
    assert body.get("error", {}).get("code") == "UNSUPPORTED_CAPABILITY"


# ============================================================================
# 5. Eşleşen Problem (Matched Instance) ve İki Eksen Doğrulaması
# ============================================================================

def test_matched_instance_shared_problem_sha(client: TestClient):
    """Her problem örneğinde CP-SAT ve Adaptive LNS birebir aynı SHA-256 özetini çözer."""
    prob = make_cra_two_axis_problem(num_tasks=20, profile="balanced", instance_seed=101)
    sha_orig = prob["sha256"]

    payload_cp = {
        "problem": prob,
        "solver": CP_SAT_SOLVER_ID,
        "cp_sat": {"time_limit": 5.0, "random_seed": 42},
        "include_evidence": True,
    }
    payload_lns = {
        "problem": prob,
        "solver": ADAPTIVE_LNS_MATCHED_SOLVER_ID,
        "adaptive_lns": {"budget": 50, "time_limit": 5.0, "seed": 42},
        "include_evidence": True,
    }

    resp_cp = client.post("/v1/solve", json=payload_cp)
    resp_lns = client.post("/v1/solve", json=payload_lns)

    assert resp_cp.status_code == 200
    assert resp_lns.status_code == 200

    data_cp = resp_cp.json()
    data_lns = resp_lns.json()

    assert data_cp["validation_status"] == "VALID"
    assert data_lns["validation_status"] == "VALID"
    assert data_cp["problem_id"] == data_lns["problem_id"] == prob["problem_id"]
    assert sha_orig == prob["sha256"]


# ============================================================================
# 6. Anti-Elevation Güvencesi
# ============================================================================

def test_anti_elevation_adaptive_lns_never_proven_optimal(client: TestClient):
    """Adaptive LNS kanıt durumu asla PROVEN_OPTIMAL olamaz (proof_status: NONE)."""
    for prof in ["balanced", "tight_constrained"]:
        prob = make_cra_two_axis_problem(num_tasks=20, profile=prof, instance_seed=101)
        payload = {
            "problem": prob,
            "solver": ADAPTIVE_LNS_MATCHED_SOLVER_ID,
            "adaptive_lns": {"budget": 50, "time_limit": 5.0, "seed": 42},
            "include_evidence": True,
        }
        resp = client.post("/v1/solve", json=payload)
        assert resp.status_code == 200
        data = resp.json()
        assert data["solver_status"] == "FEASIBLE"
        assert data.get("evidence", {}).get("proof_status") == "NONE"
        assert data.get("evidence", {}).get("proof_status") != "PROVEN_OPTIMAL"


# ============================================================================
# 7. 8 Koşuluk Smoke Doğrulama Koşusu ve Rapor Bütünlüğü
# ============================================================================

def test_run_generator_smoke_8_runs(client: TestClient, tmp_path: Path):
    """8 koşuluk smoke deneyi %100 VALID ve 0 hatayla tamamlanmalıdır."""
    result = run_generator_smoke(
        real_server_url=None,  # TestClient simülasyonu
        test_client=client,
        num_tasks=20,
        difficulty_profiles=["balanced", "tight_constrained"],
        instance_seeds=[101, 102],
        solver_seed=42,
        time_limit=5.0,
    )

    records = result["records"]
    assert len(records) == 8, f"Tam olarak 8 koşu bulunmalıdır, alınan: {len(records)}"

    # 4 problem örneği * 2 çözücü
    instances = result["metadata"]["instances"]
    assert len(instances) == 4

    for r in records:
        assert r["status_code"] == 200, f"{r['problem_id']} başarısız oldu: HTTP {r['status_code']}"
        assert r["validation_status"] == "VALID"
        assert r["is_feasible"] is True
        assert r["cost"] is not None and r["cost"] > 0
        assert r["timed_out"] is False
        assert r["error_code"] is None
        assert r["memory_usage"] == "NOT_MEASURED"

        if r["solver"] == CP_SAT_SOLVER_ID:
            assert r["solver_status"] == "OPTIMAL"
            assert r["proof_status"] == "PROVEN_OPTIMAL"
        else:
            assert r["solver_status"] == "FEASIBLE"
            assert r["proof_status"] == "NONE"

    # Rapor kaydı testi (force_non_network=True çünkü TestClient)
    save_smoke_reports(result, tmp_path, force_non_network=True)
    assert (tmp_path / "p6_s5_s1_generator_smoke.json").exists()
    assert (tmp_path / "p6_s5_s1_generator_smoke.csv").exists()
    assert (tmp_path / "p6_s5_s1_generator_smoke.md").exists()
