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

import contextlib
import csv
import hashlib
import json
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient

from qit_solver.api import app
from qit_solver.constants import (
    ADAPTIVE_LNS_MATCHED_SOLVER_ID,
    ADAPTIVE_LNS_SOLVER_ID,
    CP_SAT_SOLVER_ID,
)
from scripts.run_p6_s4_cpsat_lns_scale_comparison import (
    main,
    make_cra_scale_problem,
    make_negative_pms_problem,
    make_negative_small_cra_problem,
    run_scale_comparison,
    save_scale_reports,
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


def test_p6_s4_repeat_seeds_and_matched_seed_verification():
    """Test 7: Tekrarların seed=52 ve seed=62 kullandığını ve CP-SAT ile LNS eşleşen tekrarlarında aynı seed kullanıldığını doğrula."""
    repo_root = Path(__file__).resolve().parent.parent
    json_path = repo_root / "reports/p6_s4_cpsat_lns_scale_comparison.json"
    csv_path = repo_root / "reports/p6_s4_cpsat_lns_scale_comparison.csv"

    if not json_path.exists() or not csv_path.exists():
        pytest.skip("P6/S4 rapor artefaktları henüz üretilmedi.")

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    records = data["records"]
    assert len(records) == 32

    # Grup bazında eşleştirme: (n_tasks, difficulty_profile, repeat) -> {solver: record}
    groups: dict = {}
    for r in records:
        key = (r["n_tasks"], r["difficulty_profile"], r["repeat"])
        groups.setdefault(key, {})[r["solver"]] = r

        # Tekrar bazında beklenen seed kontrolü: repeat 1 -> seed=52, repeat 2 -> seed=62
        if r["repeat"] == 1:
            assert r["seed"] == 52, f"Repeat #1 seed=52 olmalıdır, alınan: {r['seed']}"
        elif r["repeat"] == 2:
            assert r["seed"] == 62, f"Repeat #2 seed=62 olmalıdır, alınan: {r['seed']}"
        else:
            pytest.fail(f"Beklenmeyen repeat index: {r['repeat']}")

    # Eşleşen tekrarlarda CP-SAT ve Adaptive LNS'nin aynı seed'e sahip olduğunu doğrula
    assert len(groups) == 16  # 4 boyut x 2 profil x 2 tekrar
    for (n, prof, rep), solver_map in groups.items():
        assert "cp_sat" in solver_map, f"Eksik cp_sat kaydı: n={n}, prof={prof}, rep={rep}"
        assert "adaptive_lns_matched" in solver_map, f"Eksik adaptive_lns_matched kaydı: n={n}, prof={prof}, rep={rep}"
        cp_rec = solver_map["cp_sat"]
        lns_rec = solver_map["adaptive_lns_matched"]

        # Eşleşen seed doğrulaması
        assert cp_rec["seed"] == lns_rec["seed"], (
            f"Eşleşen tekrarda seed uyuşmazlığı: CP-SAT={cp_rec['seed']} != LNS={lns_rec['seed']} (n={n}, prof={prof}, rep={rep})"
        )
        # Eşleşen problem örneği doğrulaması
        assert cp_rec["problem_id"] == lns_rec["problem_id"], (
            f"Eşleşen tekrarda problem_id uyuşmazlığı: {cp_rec['problem_id']} != {lns_rec['problem_id']}"
        )


def test_p6_s4_solver_time_limit_distinct_from_network_timeout():
    """Test 8: Çözücü süre sınırına ulaşıp geçerli çözüm üretmesini HTTP/network timeout veya çökmeden açıkça ayır."""
    repo_root = Path(__file__).resolve().parent.parent
    json_path = repo_root / "reports/p6_s4_cpsat_lns_scale_comparison.json"

    if not json_path.exists():
        pytest.skip("P6/S4 JSON artefaktı bulunamadı.")

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # n=80 tight_constrained CP-SAT kayıtlarını incele
    n80_tight_cpsat = [
        r for r in data["records"]
        if r["n_tasks"] == 80 and r["difficulty_profile"] == "tight_constrained" and r["solver"] == "cp_sat"
    ]
    assert len(n80_tight_cpsat) == 2, "n=80 tight CP-SAT için 2 tekrar bulunmalıdır."

    for r in n80_tight_cpsat:
        # Çözücü 5.0s dahili sınırına ulaştı (solver_wall_seconds ~5.06-5.09s)
        assert r["solver_wall_seconds"] is not None and r["solver_wall_seconds"] >= 5.0
        # Çözüm geçerli ve fizibil (HTTP 200, VALID, FEASIBLE)
        assert r["status_code"] == 200
        assert r["validation_status"] == "VALID"
        assert r["is_feasible"] is True
        assert r["solver_status"] == "FEASIBLE"
        assert r["proof_status"] == "NONE"  # Süre sınırında optimumluk kanıtlanamadı (anti-elevation)

        # Ağ / HTTP zaman aşımı veya çökme olmadığını açıkça doğrula
        assert r["timed_out"] is False, "Çözücü süre sınırı tamamlama ağ timeout (timed_out=True) sayılmaz."
        assert r["error_code"] is None, "Geçerli çözüm üreten koşuda hata kodu bulunmamalıdır."


def test_p6_s4_n80_tight_matched_instances_and_costs():
    """Test 9: n=80 sıkı profilde maliyet 2223.0 (223) ve 2605.0 (605) sonuçlarının eşleşen problem örneklerinden geldiğini doğrula."""
    repo_root = Path(__file__).resolve().parent.parent
    json_path = repo_root / "reports/p6_s4_cpsat_lns_scale_comparison.json"

    if not json_path.exists():
        pytest.skip("P6/S4 JSON artefaktı bulunamadı.")

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    n80_tight = [
        r for r in data["records"]
        if r["n_tasks"] == 80 and r["difficulty_profile"] == "tight_constrained"
    ]
    assert len(n80_tight) == 4  # 2 çözücü x 2 tekrar

    # Hepsinin aynı problem örneğinden (cra_n80_tight_constrained_s42) geldiğini doğrula
    expected_prob_id = "cra_n80_tight_constrained_s42"
    for r in n80_tight:
        assert r["problem_id"] == expected_prob_id, f"problem_id eşleşmedi: {r['problem_id']}"

    # CP-SAT maliyeti 2223.0 (kısaltma 223), LNS maliyeti 2605.0 (kısaltma 605)
    cp_records = [r for r in n80_tight if r["solver"] == "cp_sat"]
    lns_records = [r for r in n80_tight if r["solver"] == "adaptive_lns_matched"]

    for r in cp_records:
        assert r["cost"] == 2223.0, f"CP-SAT n=80 tight maliyeti 2223.0 olmalıdır: {r['cost']}"
    for r in lns_records:
        assert r["cost"] == 2605.0, f"LNS n=80 tight maliyeti 2605.0 olmalıdır: {r['cost']}"


def test_p6_s4_r01_real_http_504_failure_isolation(client: TestClient):
    """Test 10 (R-01): Gerçek HTTP 504 timeout durumunda TestClient verilerinin ödünç alınmadığını doğrula."""
    mock_failure = (504, {"error": {"code": "TIMEOUT", "message": "Gateway Timeout"}}, 15000.0, True)

    with patch("scripts.run_p6_s4_cpsat_lns_scale_comparison._http_post_json", return_value=mock_failure):
        data = run_scale_comparison(
            test_client=client,
            real_server_url="http://127.0.0.1:9999",
            scale_tiers=[20],
        )

    records = data["records"]
    assert len(records) > 0, "En az bir kayıt üretilmelidir."

    for r in records:
        assert r["status_code"] == 504
        assert r["is_feasible"] is False, "HTTP 504 hatasında is_feasible asla True olamaz (R-01)."
        assert r["validation_status"] != "VALID", "HTTP 504 hatasında validation_status VALID olamaz (R-01)."
        assert r["cost"] is None, "HTTP 504 hatasında TestClient maliyeti ödünç alınamaz."
        assert r["proof_status"] == "NONE", "HTTP 504 hatasında proof_status NONE olmalıdır."
        assert r["solver_wall_seconds"] is None, "HTTP 504 hatasında solver_wall_seconds None olmalıdır."
        assert r["timed_out"] is True
        assert r["error_code"] == "TIMEOUT"
        # TestClient simülasyonu çalışmış olsa dahi gecikmesi ayrı tutulur, birincil sonucu ezmez
        assert isinstance(r["testclient_latency_ms"], float)
        assert r["primary_measurement_client"] == "Real Uvicorn HTTP (127.0.0.1)"


def test_p6_s4_r01_real_http_500_failure_isolation(client: TestClient):
    """Test 11 (R-01): Gerçek HTTP 500 hatasında TestClient verilerinin ödünç alınmadığını doğrula."""
    mock_failure = (500, {"error": {"code": "SOLVER_FAILED", "message": "Subprocess crash"}}, 250.0, False)

    with patch("scripts.run_p6_s4_cpsat_lns_scale_comparison._http_post_json", return_value=mock_failure):
        data = run_scale_comparison(
            test_client=client,
            real_server_url="http://127.0.0.1:9999",
            scale_tiers=[20],
        )

    records = data["records"]
    assert len(records) > 0

    for r in records:
        assert r["status_code"] == 500
        assert r["is_feasible"] is False, "HTTP 500 hatasında is_feasible asla True olamaz (R-01)."
        assert r["validation_status"] != "VALID"
        assert r["cost"] is None
        assert r["proof_status"] == "NONE"
        assert r["solver_wall_seconds"] is None
        assert r["error_code"] == "SOLVER_FAILED"


def test_p6_s4_r02_server_absent_negative_tests_not_run(client: TestClient):
    """Test 12 (R-02): Gerçek Uvicorn sunucusu yokken negatif testlerin sahte PASS üretmediğini, NOT_RUN/BLOCKED döndüğünü doğrula."""
    data = run_scale_comparison(
        test_client=client,
        real_server_url=None,
        scale_tiers=[20],
    )

    neg_tests = data["negative_tests"]
    assert len(neg_tests) == 2, "2 negatif senaryo bulunmalıdır."

    for nt in neg_tests:
        assert nt["passed"] is False, f"Sunucu yokken {nt['scenario']} sahte PASS üretmemelidir (R-02)."
        assert nt["actual_code"] == "NOT_RUN", f"Sunucu yokken actual_code NOT_RUN olmalıdır, alınan: {nt['actual_code']}"
        assert "NOT_RUN" in nt["status"], f"Status NOT_RUN içermelidir: {nt['status']}"
        assert "BLOCKED" in nt["status"], f"Status BLOCKED içermelidir: {nt['status']}"


def test_p6_s4_r03_instance_multiplicity_and_dual_execution_separation():
    """Test 13 (R-03): 8 temel yapılandırmayı, 32 birincil ağ + 32 bellek-içi simülasyon ayrımını doğrula."""
    repo_root = Path(__file__).resolve().parent.parent
    json_path = repo_root / "reports/p6_s4_cpsat_lns_scale_comparison.json"

    if not json_path.exists():
        pytest.skip("P6/S4 JSON artefaktı bulunamadı.")

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    records = data["records"]
    assert len(records) == 32

    # 1. 8 temel problem yapılandırması kontrolü: 4 boyut x 2 profil
    unique_configs = {(r["n_tasks"], r["difficulty_profile"]) for r in records}
    assert len(unique_configs) == 8, f"Tam olarak 8 temel yapılandırma olmalıdır, bulunan: {len(unique_configs)}"
    expected_configs = {
        (20, "balanced"), (20, "tight_constrained"),
        (40, "balanced"), (40, "tight_constrained"),
        (60, "balanced"), (60, "tight_constrained"),
        (80, "balanced"), (80, "tight_constrained"),
    }
    assert unique_configs == expected_configs

    # Her yapılandırma için tam olarak 4 koşu (2 çözücü x 2 tohum)
    for cfg in expected_configs:
        cfg_records = [r for r in records if (r["n_tasks"], r["difficulty_profile"]) == cfg]
        assert len(cfg_records) == 4, f"{cfg} için tam olarak 4 koşu olmalıdır, bulunan: {len(cfg_records)}"

    # 2. Çift yürütme ayrımı: real_uvicorn_latency_ms ve testclient_latency_ms birbirinden ayrı ölçümlerdir
    for r in records:
        assert isinstance(r["real_uvicorn_latency_ms"], (int, float))
        assert isinstance(r["testclient_latency_ms"], (int, float))
        assert r["real_uvicorn_latency_ms"] > 0
        assert r["testclient_latency_ms"] > 0
        assert r["primary_measurement_client"] == "Real Uvicorn HTTP (127.0.0.1)"
        # TestClient simülasyonu ile gerçek Uvicorn soket RTT süresi özdeş değildir
        assert r["real_uvicorn_latency_ms"] != r["testclient_latency_ms"]

    # 3. Metadata alanlarının varlığı
    meta = data["metadata"]
    assert "instance_structure" in meta
    assert meta["instance_structure"]["unique_configurations"] == 8
    assert "execution_separation" in meta
    assert "statistical_limitation" in meta


def test_p6_s4_r05_main_server_failure_fail_closed_and_artifact_protection():
    """Test 14 (R-05): Uvicorn sunucusu başlatılamadığında main()'in fail-closed durduğunu ve artefaktları koruduğunu doğrula."""
    repo_root = Path(__file__).resolve().parent.parent
    reports_dir = repo_root / "reports"
    canonical_files = [
        reports_dir / "p6_s4_cpsat_lns_scale_comparison.json",
        reports_dir / "p6_s4_cpsat_lns_scale_comparison.csv",
        reports_dir / "p6_s4_cpsat_lns_scale_comparison.md",
    ]

    # Çalıştırma öncesi dosya SHA256 özetlerini kaydet
    hashes_before = {}
    for fpath in canonical_files:
        if fpath.exists():
            hashes_before[str(fpath)] = hashlib.sha256(fpath.read_bytes()).hexdigest()

    @contextlib.contextmanager
    def mock_failed_server(*args, **kwargs):
        yield None

    with patch("scripts.run_p6_s4_cpsat_lns_scale_comparison.start_isolated_uvicorn_server", side_effect=mock_failed_server):
        with patch("scripts.run_p6_s4_cpsat_lns_scale_comparison.run_scale_comparison") as mock_run:
            exit_code = main()

    # 1. Fail-closed: main() 1 ile çıkmalı, run_scale_comparison çağrılmamalıdır
    assert exit_code == 1, f"Sunucu başlatılamadığında main() exit code 1 döndürmelidir, alınan: {exit_code}"
    mock_run.assert_not_called()

    # 2. Artefakt koruması: Kanonik rapor dosyaları kesinlikle değiştirilmemelidir
    for fpath in canonical_files:
        if str(fpath) in hashes_before:
            assert fpath.exists(), f"Kanonik dosya silinmiş olamaz: {fpath}"
            hash_after = hashlib.sha256(fpath.read_bytes()).hexdigest()
            assert hash_after == hashes_before[str(fpath)], (
                f"Kanonik dosya {fpath.name} başarısız sunucu koşusunda değiştirildi (R-05 ihlali)!"
            )


def test_p6_s4_r05_save_scale_reports_blocks_no_real_network_evidence(client: TestClient, tmp_path):
    """Test 15 (R-05): save_scale_reports'un gerçek ağ kanıtı olmayan verileri kanonik rapora yazmayı engellediğini doğrula."""
    data = run_scale_comparison(
        test_client=client,
        real_server_url=None,
        scale_tiers=[20],
    )

    # 1. Metadata ve ağ durumu denetimi
    assert data["metadata"]["network_evidence_status"] == "NO_REAL_NETWORK_EVIDENCE"
    assert "NO_REAL_NETWORK_EVIDENCE" in data["metadata"]["measurement_methodology"]["primary_network_measurement"]
    assert "0 gerçek Uvicorn HTTP koşusu" in data["metadata"]["execution_separation"]["primary_runs"]

    # 2. force_non_network=False iken fail-closed engelleme
    target_dir = tmp_path / "reports_test"
    with pytest.raises(RuntimeError, match="Kanonik raporların üzerine yazılması engellendi"):
        save_scale_reports(data, target_dir)

    # Dosya oluşturulmamalıdır
    assert not target_dir.exists() or len(list(target_dir.iterdir())) == 0

    # 3. force_non_network=True ile kontrollü TestClient çıktısı
    save_scale_reports(data, target_dir, force_non_network=True)
    out_json = target_dir / "p6_s4_cpsat_lns_scale_comparison.json"
    out_md = target_dir / "p6_s4_cpsat_lns_scale_comparison.md"
    assert out_json.exists()
    assert out_md.exists()

    with open(out_json, "r", encoding="utf-8") as f:
        saved_json = json.load(f)
    assert saved_json["metadata"]["network_evidence_status"] == "NO_REAL_NETWORK_EVIDENCE"

    saved_md = out_md.read_text(encoding="utf-8")
    assert "NO_REAL_NETWORK_EVIDENCE" in saved_md
    assert "gerçek ağ ölçümü iddiası YOKTUR" in saved_md


def test_p6_s4_r05_canonical_artifacts_verified_network_evidence_metadata():
    """Test 16 (R-05): Kanonik artefaktların VERIFIED_REAL_NETWORK_EVIDENCE statüsünü taşıdığını doğrula."""
    repo_root = Path(__file__).resolve().parent.parent
    json_path = repo_root / "reports/p6_s4_cpsat_lns_scale_comparison.json"
    md_path = repo_root / "reports/p6_s4_cpsat_lns_scale_comparison.md"

    if not json_path.exists() or not md_path.exists():
        pytest.skip("Kanonik rapor artefaktları bulunamadı.")

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["metadata"].get("network_evidence_status") == "VERIFIED_REAL_NETWORK_EVIDENCE"
    md_text = md_path.read_text(encoding="utf-8")
    assert "VERIFIED_REAL_NETWORK_EVIDENCE" in md_text
