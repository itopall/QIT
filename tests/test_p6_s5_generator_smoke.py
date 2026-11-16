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
import hashlib
import json
from pathlib import Path
import re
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
    main as smoke_main,
    run_generator_smoke,
    save_smoke_reports,
    validate_smoke_acceptance_gate,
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


# ============================================================================
# 8. S1-01 Regresyon Testi: 4/4 Doc-JSON-CSV-MD SHA-256 Provenans ve Bütünlüğü
# ============================================================================

def test_four_way_sha256_provenance_and_integrity():
    """
    S1-01 Doğrulaması:
    compute_problem_sha256 ile üretilen problem özetleri;
    1) reports/p6_s5_s1_generator_smoke.json
    2) reports/p6_s5_s1_generator_smoke.csv
    3) reports/p6_s5_s1_generator_smoke.md
    4) docs/reports/P6_S5_S1_GENERATOR_SMOKE_REPORT.md
    dosyalarındaki değerlerle 4/4 tam ve deterministik eşitlik sağlamalıdır.
    """
    repo_root = Path(__file__).resolve().parent.parent
    json_path = repo_root / "reports" / "p6_s5_s1_generator_smoke.json"
    csv_path = repo_root / "reports" / "p6_s5_s1_generator_smoke.csv"
    md_path = repo_root / "reports" / "p6_s5_s1_generator_smoke.md"
    doc_path = repo_root / "docs" / "reports" / "P6_S5_S1_GENERATOR_SMOKE_REPORT.md"

    assert json_path.exists(), "JSON raporu mevcut olmalıdır"
    assert csv_path.exists(), "CSV raporu mevcut olmalıdır"
    assert md_path.exists(), "MD raporu mevcut olmalıdır"
    assert doc_path.exists(), "Dokümantasyon raporu mevcut olmalıdır"

    with open(json_path, "r", encoding="utf-8") as f:
        json_data = json.load(f)

    with open(csv_path, "r", encoding="utf-8") as f:
        csv_rows = list(csv.DictReader(f))

    with open(md_path, "r", encoding="utf-8") as f:
        md_content = f.read()

    with open(doc_path, "r", encoding="utf-8") as f:
        doc_content = f.read()

    expected_instances = [
        ("cra_n20_balanced_inst101", "balanced", 101),
        ("cra_n20_balanced_inst102", "balanced", 102),
        ("cra_n20_tight_constrained_inst101", "tight_constrained", 101),
        ("cra_n20_tight_constrained_inst102", "tight_constrained", 102),
    ]

    for prob_id, prof, seed in expected_instances:
        # Kanonik üreteç çıktısı
        prob = make_cra_two_axis_problem(num_tasks=20, profile=prof, instance_seed=seed)
        computed_sha = compute_problem_sha256(prob)
        assert prob["sha256"] == computed_sha
        assert prob["problem_id"] == prob_id

        # 1. JSON raporu kontrolü
        json_inst_sha = json_data["metadata"]["instances"][prob_id]["sha256"]
        assert json_inst_sha == computed_sha, f"JSON metadata SHA uyuşmazlığı ({prob_id})"

        json_rec_shas = [r["instance_sha256"] for r in json_data["records"] if r["problem_id"] == prob_id]
        assert len(json_rec_shas) == 2, f"Her problem için 2 çözücü kaydı olmalı ({prob_id})"
        assert all(s == computed_sha for s in json_rec_shas), f"JSON record SHA uyuşmazlığı ({prob_id})"

        # 2. CSV raporu kontrolü
        csv_rec_shas = [r["instance_sha256"] for r in csv_rows if r["problem_id"] == prob_id]
        assert len(csv_rec_shas) == 2
        assert all(s == computed_sha for s in csv_rec_shas), f"CSV SHA uyuşmazlığı ({prob_id})"

        # 3. reports/*.md raporu kontrolü
        md_pattern = rf"\|\s*`{prob_id}`\s*\|\s*`{prof}`\s*\|\s*`{seed}`\s*\|\s*`([a-f0-9]{{64}})`\s*\|"
        md_match = re.search(md_pattern, md_content)
        assert md_match is not None, f"MD raporunda {prob_id} tablosu bulunamadı"
        assert md_match.group(1) == computed_sha, f"MD SHA uyuşmazlığı ({prob_id})"

        # 4. docs/reports/*.md raporu kontrolü
        doc_pattern = rf"\|\s*`{prob_id}`\s*\|\s*{prof}\s*\|\s*{seed}\s*\|\s*`([a-f0-9]{{64}})`\s*\|"
        doc_match = re.search(doc_pattern, doc_content)
        assert doc_match is not None, f"Dokümantasyon raporunda {prob_id} tablosu bulunamadı"
        assert doc_match.group(1) == computed_sha, f"Dokümantasyon SHA uyuşmazlığı ({prob_id})"


# ============================================================================
# 9. S1-02 Regresyon Testi: R-05 Fail-Closed Sunucu Başlatılamama ve Koruma
# ============================================================================

def test_runner_main_fail_closed_when_server_fails_to_start(monkeypatch):
    """
    S1-02 Doğrulaması:
    Uvicorn sunucusu başlatılamadığında (server_url=None), main() fail-closed olarak
    nonzero (1) dönmeli, deney çalıştırılmamalı ve mevcut kanonik dosyalar korunmalıdır.
    """
    repo_root = Path(__file__).resolve().parent.parent
    reports_dir = repo_root / "reports"
    canonical_files = [
        reports_dir / "p6_s5_s1_generator_smoke.json",
        reports_dir / "p6_s5_s1_generator_smoke.csv",
        reports_dir / "p6_s5_s1_generator_smoke.md",
    ]

    def _file_hash(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()

    hashes_before = {p: _file_hash(p) for p in canonical_files}

    import contextlib

    @contextlib.contextmanager
    def mock_server_fail(*args, **kwargs):
        yield None

    monkeypatch.setattr("scripts.run_p6_s5_cpsat_lns_smoke.start_isolated_uvicorn_server", mock_server_fail)

    exit_code = smoke_main()
    assert exit_code == 1, "Sunucu başlatılamadığında main() fail-closed nonzero (1) dönmelidir"

    hashes_after = {p: _file_hash(p) for p in canonical_files}
    for p in canonical_files:
        assert hashes_before[p] == hashes_after[p], f"{p.name} kanonik dosyası korunmalı, değiştirilmemelidir (R-05)"


def test_save_smoke_reports_fail_closed_without_force_flag(tmp_path: Path):
    """
    S1-02 Doğrulaması:
    Ağ kanıtı içermeyen (NO_REAL_NETWORK_EVIDENCE) veriler force_non_network=True
    olmaksızın save_smoke_reports'a verildiğinde RuntimeError fırlatılmalıdır.
    """
    data = {
        "metadata": {
            "network_evidence_status": "NO_REAL_NETWORK_EVIDENCE",
        },
        "records": [],
    }
    with pytest.raises(RuntimeError, match="Kanonik raporların üzerine yazılması engellendi"):
        save_smoke_reports(data, tmp_path, force_non_network=False)


# ============================================================================
# 10. S1-03 Regresyon Testleri: Başarı Kapısı ve Hata Yolları
# ============================================================================

def test_acceptance_gate_validates_canonical_smoke_data():
    """Kanonik smoke veri seti kabul kapısından hatasız geçmelidir."""
    repo_root = Path(__file__).resolve().parent.parent
    json_path = repo_root / "reports" / "p6_s5_s1_generator_smoke.json"
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    is_valid, errors = validate_smoke_acceptance_gate(data)
    assert is_valid is True, f"Kanonik veriler kabul kapısını geçmelidir, hatalar: {errors}"
    assert len(errors) == 0


def test_acceptance_gate_fail_closed_on_http_error():
    """HTTP 500 veya validation ERROR durumunda kabul kapısı fail-closed ret vermelidir."""
    repo_root = Path(__file__).resolve().parent.parent
    json_path = repo_root / "reports" / "p6_s5_s1_generator_smoke.json"
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # 1 kaydı HTTP 500 / ERROR yap
    data["records"][0]["status_code"] = 500
    data["records"][0]["validation_status"] = "ERROR"
    data["records"][0]["is_feasible"] = False

    is_valid, errors = validate_smoke_acceptance_gate(data)
    assert is_valid is False
    assert any("HTTP status_code != 200" in e for e in errors)


def test_acceptance_gate_fail_closed_on_negative_test_failure():
    """Negatif testler FAIL olduğunda kabul kapısı fail-closed ret vermelidir."""
    repo_root = Path(__file__).resolve().parent.parent
    json_path = repo_root / "reports" / "p6_s5_s1_generator_smoke.json"
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    data["negative_tests"][0]["passed"] = False
    data["negative_tests"][0]["status"] = "FAIL"

    is_valid, errors = validate_smoke_acceptance_gate(data)
    assert is_valid is False
    assert any("Negatif test başarısız" in e for e in errors)


def test_acceptance_gate_fail_closed_on_anti_elevation_violation():
    """LNS PROVEN_OPTIMAL olarak yükseltilmeye çalışılırsa kabul kapısı fail-closed ret vermelidir."""
    repo_root = Path(__file__).resolve().parent.parent
    json_path = repo_root / "reports" / "p6_s5_s1_generator_smoke.json"
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Bir LNS kaydını PROVEN_OPTIMAL yap
    for r in data["records"]:
        if "lns" in r["solver"]:
            r["proof_status"] = "PROVEN_OPTIMAL"
            break

    is_valid, errors = validate_smoke_acceptance_gate(data)
    assert is_valid is False
    assert any("Anti-elevation ihlali" in e for e in errors)


def test_runner_main_fail_closed_on_gate_rejection(monkeypatch):
    """Kabul kapısı başarısız olduğunda main() 1 dönmeli ve kanonik dosyalar korunmalıdır."""
    repo_root = Path(__file__).resolve().parent.parent
    reports_dir = repo_root / "reports"
    canonical_files = [
        reports_dir / "p6_s5_s1_generator_smoke.json",
        reports_dir / "p6_s5_s1_generator_smoke.csv",
        reports_dir / "p6_s5_s1_generator_smoke.md",
    ]

    def _file_hash(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()

    hashes_before = {p: _file_hash(p) for p in canonical_files}

    import contextlib

    @contextlib.contextmanager
    def mock_server_ok(*args, **kwargs):
        yield "http://127.0.0.1:9999"

    def mock_run_corrupt(*args, **kwargs):
        return {
            "metadata": {"network_evidence_status": "VERIFIED_REAL_NETWORK_EVIDENCE"},
            "records": [{"problem_id": "test", "status_code": 500, "validation_status": "ERROR"}],
            "negative_tests": [],
        }

    monkeypatch.setattr("scripts.run_p6_s5_cpsat_lns_smoke.start_isolated_uvicorn_server", mock_server_ok)
    monkeypatch.setattr("scripts.run_p6_s5_cpsat_lns_smoke.run_generator_smoke", mock_run_corrupt)

    exit_code = smoke_main()
    assert exit_code == 1, "Kabul kapısı başarısızlığında main() 1 dönmelidir"

    hashes_after = {p: _file_hash(p) for p in canonical_files}
    for p in canonical_files:
        assert hashes_before[p] == hashes_after[p], f"{p.name} dosyası başarısız koşuda korunmalıdır"


# ============================================================================
# 11. S1-04 ve S1-05 Regresyon Testleri
# ============================================================================

def test_save_smoke_reports_rejects_non_network_into_canonical_dir():
    """
    S1-04 Doğrulaması:
    Kanonik reports dizinine force_non_network=True verilse dahi gerçek ağ kanıtı
    içermeyen veriler yazılamamalı, fail-closed RuntimeError fırlatılmalıdır.
    """
    repo_root = Path(__file__).resolve().parent.parent
    canonical_reports_dir = repo_root / "reports"

    non_network_data = {
        "metadata": {
            "network_evidence_status": "NO_REAL_NETWORK_EVIDENCE",
        },
        "records": [],
    }

    with pytest.raises(RuntimeError, match="Kanonik 'reports' dizinine gerçek ağ kanıtı içermeyen"):
        save_smoke_reports(non_network_data, canonical_reports_dir, force_non_network=True)


def test_acceptance_gate_rejects_duplicate_or_missing_matrix_combinations():
    """
    S1-05 Doğrulaması:
    8 koşunun her biri benzersiz (difficulty_profile, instance_seed, solver)
    bileşimine sahip olmalıdır; mükerrer veya eksik kombinasyonda kabul kapısı ret vermelidir.
    """
    repo_root = Path(__file__).resolve().parent.parent
    json_path = repo_root / "reports" / "p6_s5_s1_generator_smoke.json"
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # İlk kaydı son kaydın yerine kopyalayarak mükerrerlik ve eksiklik oluştur
    data["records"][-1] = dict(data["records"][0])

    is_valid, errors = validate_smoke_acceptance_gate(data)
    assert is_valid is False
    assert any("Mükerrer matris koşusu" in e for e in errors)
    assert any("Eksik matris kombinasyonları" in e for e in errors)


def test_acceptance_gate_rejects_negative_test_wrong_actual_code():
    """
    S1-05 Doğrulaması:
    Negatif test passed=True olarak işaretlense dahi actual_code 422 değilse kabul kapısı ret vermelidir.
    """
    repo_root = Path(__file__).resolve().parent.parent
    json_path = repo_root / "reports" / "p6_s5_s1_generator_smoke.json"
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # passed=True ancak actual_code=200
    data["negative_tests"][0]["actual_code"] = 200
    data["negative_tests"][0]["passed"] = True

    is_valid, errors = validate_smoke_acceptance_gate(data)
    assert is_valid is False
    assert any("gerçekleşen HTTP kodu 422 olmalıdır" in e for e in errors)


def test_acceptance_gate_rejects_negative_test_wrong_error_code():
    """
    S1-05 Doğrulaması:
    Negatif test error_code UNSUPPORTED_CAPABILITY değilse kabul kapısı ret vermelidir.
    """
    repo_root = Path(__file__).resolve().parent.parent
    json_path = repo_root / "reports" / "p6_s5_s1_generator_smoke.json"
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    data["negative_tests"][0]["error_code"] = "INTERNAL_SERVER_ERROR"

    is_valid, errors = validate_smoke_acceptance_gate(data)
    assert is_valid is False
    assert any("UNSUPPORTED_CAPABILITY" in e for e in errors)


def test_acceptance_gate_rejects_duplicate_or_missing_negative_scenarios():
    """
    S1-05 Doğrulaması:
    Negatif testler tam 2 ayrı senaryo (PMS ve küçük CRA) içermelidir; senaryo kopyası kabul edilmez.
    """
    repo_root = Path(__file__).resolve().parent.parent
    json_path = repo_root / "reports" / "p6_s5_s1_generator_smoke.json"
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # İkinci senaryoyu da PMS yap (küçük CRA eksik)
    data["negative_tests"][1]["scenario"] = "PMS Çizelgeleme Problemi Adaptive LNS Ret"

    is_valid, errors = validate_smoke_acceptance_gate(data)
    assert is_valid is False
    assert any("Mükerrer PMS" in e or "küçük CRA ret negatif senaryosu eksik" in e for e in errors)


def test_acceptance_gate_rejects_wrong_negative_scenario_count():
    """
    S1-05 Doğrulaması:
    Negatif senaryo sayısı 2'den farklıysa kabul kapısı ret vermelidir.
    """
    repo_root = Path(__file__).resolve().parent.parent
    json_path = repo_root / "reports" / "p6_s5_s1_generator_smoke.json"
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    data["negative_tests"] = data["negative_tests"][:1]

    is_valid, errors = validate_smoke_acceptance_gate(data)
    assert is_valid is False
    assert any("Beklenen tam 2 negatif senaryo" in e for e in errors)


