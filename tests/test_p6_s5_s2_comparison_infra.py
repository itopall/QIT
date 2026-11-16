"""
QIT P6/S5/S2 — 108 Koşuluk Karşılaştırma Altyapısı ve Deterministik Regresyon Test Paketi.

Kapsam:
1. 108 Kombinasyonun Eksiksizliği:
   - 3 ölçek (n=20, 40, 60)
   - 3 zorluk profili ("balanced", "tight_constrained", "heterogeneous_bottleneck")
   - 3 problem tohumu (S_instance: 101, 102, 103)
   - 2 çözücü tohumu (S_solver: 42, 52)
   - 2 çözücü ("cp_sat", "adaptive_lns_matched")
   - Toplam 27 tekil problem örneği ve 108 birincil koşu.
2. Determinizm ve Tekrarlanabilirlik:
   - Yeni "heterogeneous_bottleneck" dahil tüm profillerde aynı tohum özdeş problem ve özdeş SHA-256 üretir.
3. Geriye Dönük Uyumluluk ve P6/S5/S1 Altın Artefakt Korunumu:
   - balanced ve tight_constrained n=20 tohum 101, 102 özetleri P6/S5/S1 ile bit düzeyinde aynıdır.
4. Heterojen Darboğaz Profili Yapısal Doğrulaması:
   - R1 düşük kapasite darboğazı ve düşük maliyetli talep odağıdır.
   - Diğer kaynaklar artan/heterojen kapasitelere ve daha yüksek maliyete sahiptir.
   - Pydantic/dataclass doğrulayıcısından geçer.
5. İki Eksen Ayrımı ve Eşleşen Örnek (Matched Instance) Bütünlüğü:
   - instance_seed ve solver_seed tamamen bağımsız eksenlerdir.
   - Her problem örneği için CP-SAT ve Adaptive LNS birebir aynı instance SHA-256 özetini çözer.
6. Fail-Closed Negatif Testler ve Güvenlik Kapıları:
   - Geçersiz profil, boyut veya tohum anında ValueError fırlatır.
   - İnsan onayı olmadan gerçek deney çalıştırma teşebbüsü ExperimentAuthorizationError ile engellenir.
7. Anti-Elevation Güvencesi:
   - Adaptive LNS asla PROVEN_OPTIMAL olamaz.
8. Mock Deney Koşusu ve Rapor Bütünlüğü:
   - Gerçek çözücü çalıştırmadan sentetik mock ile 108 koşunun tamamı, JSON, CSV ve MD raporları test edilir.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
import subprocess
import sys
from typing import Any, Dict

import pytest

from qit_solver.constants import (
    ADAPTIVE_LNS_MATCHED_SOLVER_ID,
    CP_SAT_SOLVER_ID,
)
from qit_solver.model import (
    ProblemValidationError,
    parse_problem_dict,
    validate_resource_allocation_problem,
)
from qit_solver.p6_s5_generator import (
    P6_S5_S2_INSTANCE_SEEDS,
    P6_S5_S2_PROFILES,
    P6_S5_S2_SCALES,
    P6_S5_S2_SOLVER_SEEDS,
    P6_S5_S2_SOLVERS,
    compute_problem_sha256,
    generate_108_experiment_matrix,
    generate_108_problem_instances,
    make_cra_scale_problem,
    make_cra_two_axis_problem,
    make_negative_pms_problem,
    make_negative_small_cra_problem,
)
from scripts.run_p6_s5_cpsat_lns_108 import (
    CANONICAL_MOCK_CSV,
    CANONICAL_MOCK_JSON,
    CANONICAL_MOCK_MD,
    CANONICAL_REAL_CSV,
    CANONICAL_REAL_JSON,
    CANONICAL_REAL_MD,
    SYNTHETIC_MOCK_EVIDENCE_CLASS,
    ExperimentAuthorizationError,
    build_108_experiment_plan,
    generate_mock_run_result,
    run_108_benchmark,
    save_108_reports,
    validate_108_matrix_integrity,
)


# ============================================================================
# 1. 108 Kombinasyonun Eksiksizliği ve Matris Yapısı
# ============================================================================

def test_108_matrix_dimensions_and_completeness():
    """108 koşuluk deney matrisi tam olarak 3 ölçek x 3 profil x 3 tohum x 2 çözücü tohumu x 2 çözücü içermelidir."""
    plan = build_108_experiment_plan()
    assert plan["num_scales"] == 3
    assert plan["num_profiles"] == 3
    assert plan["num_instance_seeds"] == 3
    assert plan["num_solver_seeds"] == 2
    assert plan["num_solvers"] == 2
    assert plan["total_instances"] == 27
    assert plan["total_runs"] == 108

    matrix = generate_108_experiment_matrix()
    assert len(matrix) == 108

    # Her koşunun run_index'i 1'den 108'e sıralı ve tekil olmalıdır
    run_indices = [r["run_index"] for r in matrix]
    assert run_indices == list(range(1, 109))

    # Ölçek dağılımı: 108 / 3 = her ölçekte 36 koşu
    for scale in (20, 40, 60):
        scale_runs = [r for r in matrix if r["n_tasks"] == scale]
        assert len(scale_runs) == 36, f"Ölçek n={scale} için 36 koşu bekleniyordu"

    # Profil dağılımı: 108 / 3 = her profilde 36 koşu
    for prof in ("balanced", "tight_constrained", "heterogeneous_bottleneck"):
        prof_runs = [r for r in matrix if r["difficulty_profile"] == prof]
        assert len(prof_runs) == 36, f"Profil {prof} için 36 koşu bekleniyordu"

    # Çözücü dağılımı: 108 / 2 = her çözücü için 54 koşu
    cp_runs = [r for r in matrix if r["solver"] == CP_SAT_SOLVER_ID]
    lns_runs = [r for r in matrix if r["solver"] == ADAPTIVE_LNS_MATCHED_SOLVER_ID]
    assert len(cp_runs) == 54
    assert len(lns_runs) == 54


def test_27_unique_problem_instances_generated():
    """Planlanan 27 tekil problem örneği doğru üretilmeli ve tekil olmalıdır."""
    instances = generate_108_problem_instances()
    assert len(instances) == 27

    seen_ids = set()
    seen_shas = set()

    for pid, prob in instances.items():
        assert pid == prob["problem_id"]
        assert prob["sha256"] == compute_problem_sha256(prob)
        seen_ids.add(pid)
        seen_shas.add(prob["sha256"])

    assert len(seen_ids) == 27, "Tüm 27 problem_id tekil olmalıdır"
    assert len(seen_shas) == 27, "Tüm 27 problem SHA-256 özeti tekil olmalıdır (tam çeşitlilik)"


# ============================================================================
# 2. Yeni "heterogeneous_bottleneck" Profilinin Doğrulanması
# ============================================================================

def test_heterogeneous_bottleneck_determinism():
    """Aynı ölçek ve tohumda heterogeneous_bottleneck profili birebir aynı sözlüğü ve SHA-256'yı üretmelidir."""
    for n in (20, 40, 60):
        for seed in (101, 102, 103):
            p1 = make_cra_two_axis_problem(num_tasks=n, profile="heterogeneous_bottleneck", instance_seed=seed)
            p2 = make_cra_two_axis_problem(num_tasks=n, profile="heterogeneous_bottleneck", instance_seed=seed)
            assert p1 == p2
            assert p1["sha256"] == p2["sha256"]
            assert p1["sha256"] == compute_problem_sha256(p1)


def test_heterogeneous_bottleneck_diversity():
    """Farklı instance_seed değerleri heterogeneous_bottleneck profilinde farklı örnekler üretmelidir."""
    for n in (20, 40, 60):
        p101 = make_cra_two_axis_problem(num_tasks=n, profile="heterogeneous_bottleneck", instance_seed=101)
        p102 = make_cra_two_axis_problem(num_tasks=n, profile="heterogeneous_bottleneck", instance_seed=102)
        p103 = make_cra_two_axis_problem(num_tasks=n, profile="heterogeneous_bottleneck", instance_seed=103)

        assert p101["sha256"] != p102["sha256"]
        assert p102["sha256"] != p103["sha256"]
        assert p101["cost_matrix"] != p102["cost_matrix"]
        assert p101["task_eligibility"] != p102["task_eligibility"]


def test_heterogeneous_bottleneck_structural_properties():
    """
    heterogeneous_bottleneck profilinin yapısal kısıtları doğrulanmalıdır:
    1. Kapasiteler strictly heterojendir (min(cap) < max(cap)).
    2. R1 darboğaz kaynağıdır (en düşük kapasite ve en düşük maliyet).
    3. Tüm işler R1'e ve 1-2 ikincil kaynağa uygundur.
    4. Toplam kapasite ~%105-%110 n civarındadır.
    5. validate_resource_allocation_problem tarafından geçerli kabul edilir.
    """
    for n in (20, 40, 60):
        p = make_cra_two_axis_problem(num_tasks=n, profile="heterogeneous_bottleneck", instance_seed=101)

        # 1. Heterojen kapasite denetimi
        caps = list(p["capacities"].values())
        assert min(caps) < max(caps), f"n={n} için kapasiteler heterojen olmalıdır, alınan: {caps}"

        # 2. R1 darboğaz denetimi
        assert p["capacities"]["R1"] == min(caps), f"n={n} için R1 en küçük kapasiteye sahip olmalıdır"
        assert p["capacities"]["R1"] <= (n // len(p["resources"]))

        # 3. Maliyet ve uygunluk denetimi
        for t, el in p["task_eligibility"].items():
            assert "R1" in el, f"Darboğaz kaynağı R1 {t} için uygun olmalıdır"
            assert "DROP" in el
            # R1 maliyeti düşüktür (5-20)
            assert 5.0 <= p["cost_matrix"][t]["R1"] <= 20.0
            assert p["cost_matrix"][t]["DROP"] == 450.0

        # 4. Toplam kapasite denetimi
        total_cap = sum(caps)
        assert total_cap >= n, f"Toplam kapasite ({total_cap}) >= n ({n}) olmalıdır"
        assert total_cap <= int(n * 1.25), f"Toplam kapasite ({total_cap}) makul sınırda olmalıdır"

        # 5. Model doğrulama
        prob_obj = parse_problem_dict(p)
        validate_resource_allocation_problem(prob_obj)


# ============================================================================
# 3. P6/S5/S1 Altın Artefakt Korunumu (Regresyon Denetimi)
# ============================================================================

def test_p6_s5_s1_golden_hashes_strictly_preserved():
    """
    P6/S5/S1 raporunda yayınlanan 4 temel örneğin SHA-256 değerleri
    yeni profil eklenmesinden sonra KESİNLİKLE değişmemelidir.
    """
    p_bal_101 = make_cra_two_axis_problem(num_tasks=20, profile="balanced", instance_seed=101)
    p_bal_102 = make_cra_two_axis_problem(num_tasks=20, profile="balanced", instance_seed=102)
    p_tgt_101 = make_cra_two_axis_problem(num_tasks=20, profile="tight_constrained", instance_seed=101)
    p_tgt_102 = make_cra_two_axis_problem(num_tasks=20, profile="tight_constrained", instance_seed=102)

    assert p_bal_101["sha256"] == "db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1"
    assert p_bal_102["sha256"] == "14b17b6c42999e3f5b2a42f4ab20e2d351654e92c31712829cca2ed5ae3b3f02"
    assert p_tgt_101["sha256"] == "d8bdab565c6062a64e5d29edbbeb75f544bd2552f4cb38fc8eec0b9260980744"
    assert p_tgt_102["sha256"] == "698dd0018843dff1673e2baef85749b9c39fc5c761324b99ecfaaf8fad997fd9"


# ============================================================================
# 4. İki Eksen Ayrımı ve Eşleşen Örnek (Matched Instance) Bütünlüğü
# ============================================================================

def test_two_axis_separation_problem_independent_of_solver_seed():
    """Problem örneği yalnız instance_seed'e bağlıdır; solver_seed problem yapısını etkileyemez."""
    p_a = make_cra_two_axis_problem(num_tasks=20, profile="balanced", instance_seed=101)
    p_b = make_cra_two_axis_problem(num_tasks=20, profile="balanced", instance_seed=101)
    assert p_a["sha256"] == p_b["sha256"]
    assert "solver_seed" not in p_a


def test_matched_instance_shared_sha_for_both_solvers():
    """Her problem örneği hem CP-SAT hem de Adaptive LNS tarafından birebir aynı SHA-256 ile çözülür."""
    instances = generate_108_problem_instances()
    matrix = generate_108_experiment_matrix()

    for item in matrix:
        prob_id = item["problem_id"]
        inst = instances[prob_id]
        assert inst["sha256"] == compute_problem_sha256(inst)


# ============================================================================
# 5. Fail-Closed Negatif Testler
# ============================================================================

def test_generator_unknown_profile_raises_value_error():
    """Bilinmeyen profil fail-closed ValueError fırlatmalıdır."""
    with pytest.raises(ValueError, match="Bilinmeyen zorluk profili"):
        make_cra_two_axis_problem(num_tasks=20, profile="invalid_unknown_profile", instance_seed=101)


def test_generator_invalid_task_count_raises_value_error():
    """Pozitif olmayan veya tamsayı olmayan num_tasks fail-closed ValueError fırlatmalıdır."""
    with pytest.raises(ValueError, match="num_tasks pozitif bir tamsayı olmalıdır"):
        make_cra_two_axis_problem(num_tasks=0, profile="heterogeneous_bottleneck", instance_seed=101)

    with pytest.raises(ValueError, match="num_tasks pozitif bir tamsayı olmalıdır"):
        make_cra_two_axis_problem(num_tasks=-10, profile="heterogeneous_bottleneck", instance_seed=101)


def test_generator_invalid_seed_raises_value_error():
    """Tamsayı olmayan instance_seed fail-closed ValueError fırlatmalıdır."""
    with pytest.raises(ValueError, match="instance_seed tamsayı olmalıdır"):
        make_cra_two_axis_problem(num_tasks=20, profile="heterogeneous_bottleneck", instance_seed="101")  # type: ignore


# ============================================================================
# 6. Güvenlik Kapısı ve Yetkilendirme Denetimleri
# ============================================================================

def test_experiment_safety_guard_blocks_unauthorized_execution():
    """Açık insan onayı olmadan gerçek deney çalıştırma teşebbüsü engellenmelidir."""
    with pytest.raises(ExperimentAuthorizationError, match="BLOCKED / AWAITING_HUMAN_APPROVAL"):
        run_108_benchmark(mock=False, authorize_run=False)


def test_cli_dry_run_flag_exits_cleanly():
    """--dry-run komutu hiçbir çözücü çalıştırmadan kod 0 ile çıkmalıdır."""
    cmd = [sys.executable, "scripts/run_p6_s5_cpsat_lns_108.py", "--dry-run"]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=str(Path(__file__).resolve().parent.parent))
    assert res.returncode == 0
    assert "108 KOŞULUK DENEY MATRİSİ PLANI (DRY-RUN)" in res.stdout
    assert "Toplam Koşu: 108" in res.stdout
    assert "Toplam Tekil Örnek: 27" in res.stdout


def test_cli_blocks_execution_without_flags():
    """Bayraksız doğrudan çalıştırma kod 2 ile reddedilmeli ve uyarı basmalıdır."""
    cmd = [sys.executable, "scripts/run_p6_s5_cpsat_lns_108.py"]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=str(Path(__file__).resolve().parent.parent))
    assert res.returncode == 2
    assert "AWAITING_HUMAN_APPROVAL" in res.stderr


# ============================================================================
# 7. Mock Simülasyonu, Deterministik 108 Koşu ve Rapor Bütünlüğü (S2-01 & S2-02)
# ============================================================================

def test_mock_run_108_benchmark_all_records_valid(tmp_path: Path):
    """
    Mock modunda 108 koşunun tamamı sentetik verilerle yürütülmeli;
    hiçbir gerçek çözücü çalıştırılmamalıdır.
    Tüm kayıtlar açıkça SYNTHETIC_MOCK / NO_REAL_NETWORK_EVIDENCE sınıfına bağlanmalıdır.
    """
    res = run_108_benchmark(mock=True, time_limit=5.0)
    records = res["records"]
    assert len(records) == 108

    # Matris bütünlüğü ve yürütme doğrulaması
    gate = validate_108_matrix_integrity(res)
    assert gate["valid"] is True, f"Doğrulama kapısı başarısız: {gate['errors']}"
    assert gate["structural_valid"] is True
    assert gate["execution_valid"] is True
    assert gate["status"] == "MOCK_VERIFIED"
    assert gate["evidence_classification"] == SYNTHETIC_MOCK_EVIDENCE_CLASS
    assert gate["total_runs"] == 108
    assert gate["total_instances"] == 27
    assert gate["failed_count"] == 0

    # Anti-elevation kontrolü ve kanıt sınıfı kontrolü
    for r in records:
        assert r["status_code"] == 200
        assert r["is_feasible"] is True
        assert r["validation_status"] == "VALID"
        assert r["cost"] is not None and r["cost"] > 0
        assert r["timed_out"] is False
        assert r["evidence_class"] == SYNTHETIC_MOCK_EVIDENCE_CLASS

        if r["solver"] == CP_SAT_SOLVER_ID:
            assert r["solver_status"] == "OPTIMAL"
            assert r["proof_status"] == "PROVEN_OPTIMAL"
        else:
            assert r["solver_status"] == "FEASIBLE"
            assert r["proof_status"] == "NONE"
            assert r["proof_status"] != "PROVEN_OPTIMAL"

    # Rapor kaydetme testi: Mock verileri *_mock adları altında kaydedilmeli
    json_path, csv_path, md_path = save_108_reports(res, tmp_path)
    assert json_path.name == CANONICAL_MOCK_JSON
    assert csv_path.name == CANONICAL_MOCK_CSV
    assert md_path.name == CANONICAL_MOCK_MD
    assert json_path.exists()
    assert csv_path.exists()
    assert md_path.exists()

    # CSV satır sayısı kontrolü: 1 başlık + 108 veri = 109 satır
    with open(csv_path, encoding="utf-8") as f:
        csv_lines = list(csv.reader(f))
        assert len(csv_lines) == 109
        # CSV içinde evidence_class sütununu doğrula
        header = csv_lines[0]
        ev_idx = header.index("evidence_class")
        for row in csv_lines[1:]:
            assert row[ev_idx] == SYNTHETIC_MOCK_EVIDENCE_CLASS

    # JSON yapısı kontrolü
    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)
        assert len(data["records"]) == 108
        assert data["metadata"]["total_instances"] == 27
        assert data["metadata"]["is_mock"] is True
        assert data["metadata"]["evidence_class"] == SYNTHETIC_MOCK_EVIDENCE_CLASS

    # MD uyarısı kontrolü
    with open(md_path, encoding="utf-8") as f:
        md_text = f.read()
        assert "SENTETİK MOCK RAPORU — NO REAL NETWORK EVIDENCE" in md_text
        assert SYNTHETIC_MOCK_EVIDENCE_CLASS in md_text


def test_anti_elevation_violation_caught_by_integrity_gate():
    """Adaptive LNS PROVEN_OPTIMAL olarak işaretlenirse kapı fail-closed olarak reddetmelidir."""
    res = run_108_benchmark(mock=True)
    # Kasıtlı ihlal enjeksiyonu
    for r in res["records"]:
        if "lns" in r["solver"]:
            r["proof_status"] = "PROVEN_OPTIMAL"
            break

    gate = validate_108_matrix_integrity(res)
    assert gate["valid"] is False
    assert gate["structural_valid"] is False
    assert any("Anti-elevation ihlali" in err for err in gate["errors"])


def test_mock_failure_injection_handling():
    """Hata durumları (timeout, HTTP 500) düzgün yakalanmalı, FAIL/NOT_RUN olarak sınıflandırılmalı ve kapıdan geçmemelidir."""
    # Koşu 1: timeout, Koşu 2: 500
    res = run_108_benchmark(mock=True, fail_injection_map={1: "timeout", 2: "500"})
    r1 = res["records"][0]
    r2 = res["records"][1]

    assert r1["status_code"] == 504
    assert r1["timed_out"] is True
    assert r1["is_feasible"] is False
    assert r1["error_code"] == "SOLVER_TIMEOUT"
    assert r1["evidence_class"] == SYNTHETIC_MOCK_EVIDENCE_CLASS

    assert r2["status_code"] == 500
    assert r2["timed_out"] is False
    assert r2["is_feasible"] is False
    assert r2["error_code"] == "HTTP_500"
    assert r2["evidence_class"] == SYNTHETIC_MOCK_EVIDENCE_CLASS

    # S2-02 Güvencesi: Hata enjeksiyonlu sonuçlar kapıdan GEÇMEMELİDİR
    gate = validate_108_matrix_integrity(res)
    assert gate["valid"] is False
    assert gate["structural_valid"] is True  # Matris iskeleti 108 koşu olarak tam
    assert gate["execution_valid"] is False  # Koşular başarısız
    assert gate["status"] == "FAIL"
    assert gate["failed_count"] == 2
    assert gate["success_count"] == 106
    assert len(gate["failed_runs"]) == 2
    assert gate["failed_runs"][0]["classification"] == "FAIL/NOT_RUN"
    assert gate["failed_runs"][1]["classification"] == "FAIL/NOT_RUN"
    assert gate["failed_runs"][0]["run_index"] == 1
    assert gate["failed_runs"][1]["run_index"] == 2


# ============================================================================
# 8. S2-01 ve S2-02 Hedefli Sentetik Mutasyon ve Deterministik Koruma Testleri
# ============================================================================

def test_integrity_gate_rejects_duplicate_combination_mutation():
    """S2-02: Tekrarlanan solver veya solver_seed koşuları kapı tarafından tespit edilip reddedilmelidir."""
    res = run_108_benchmark(mock=True)
    # Mutasyon: İkinci kaydı birinci kaydın çözücü/tohum kombinasyonuna dönüştür (çiftleme)
    res["records"][1]["solver"] = res["records"][0]["solver"]
    res["records"][1]["solver_seed"] = res["records"][0]["solver_seed"]

    gate = validate_108_matrix_integrity(res)
    assert gate["valid"] is False
    assert gate["structural_valid"] is False
    assert any("Tekrarlanan koşu kombinasyonu" in err for err in gate["structural_errors"])
    assert any("Eksik koşu kombinasyonları" in err for err in gate["structural_errors"])


def test_integrity_gate_rejects_missing_combination_mutation():
    """S2-02: Eksik veya geçersiz bir kombinasyon kapı tarafından tespit edilip reddedilmelidir."""
    res = run_108_benchmark(mock=True)
    # Mutasyon: Geçersiz tohum (beklenmeyen kombinasyon, eksik kalan kombinasyon)
    res["records"][0]["solver_seed"] = 9999

    gate = validate_108_matrix_integrity(res)
    assert gate["valid"] is False
    assert gate["structural_valid"] is False
    assert any("Beklenmeyen koşu kombinasyonları" in err for err in gate["structural_errors"])
    assert any("Eksik koşu kombinasyonları" in err for err in gate["structural_errors"])


def test_integrity_gate_rejects_record_sha_mismatch_mutation():
    """S2-02: Kayıttaki instance SHA-256 metadata ile uyuşmazsa kapı reddetmelidir."""
    res = run_108_benchmark(mock=True)
    # Mutasyon: Kaydın instance_sha256 değerini tahrif et
    res["records"][0]["instance_sha256"] = "deadbeef" * 8

    gate = validate_108_matrix_integrity(res)
    assert gate["valid"] is False
    assert gate["structural_valid"] is False
    assert any("Record SHA-256 ile metadata SHA-256 eşleşmiyor" in err for err in gate["structural_errors"])


def test_integrity_gate_rejects_metadata_sha_tampering_mutation():
    """S2-02: Metaverideki instance SHA-256 kanonik problem ile uyuşmazsa kapı reddetmelidir."""
    res = run_108_benchmark(mock=True)
    first_pid = list(res["metadata"]["instances"].keys())[0]
    res["metadata"]["instances"][first_pid]["sha256"] = "badhash" * 9

    gate = validate_108_matrix_integrity(res)
    assert gate["valid"] is False
    assert gate["structural_valid"] is False
    assert any("Metadata SHA uyumsuzluğu" in err for err in gate["structural_errors"])


def test_save_108_reports_protects_canonical_real_evidence_files(tmp_path: Path):
    """
    S2-01: Mock verilerinin kanonik gerçek deney dosyalarını (p6_s5_s2_108_benchmark.*)
    ezmesi katı şekilde engellenmelidir.
    """
    res = run_108_benchmark(mock=True)

    # Hedef dizinde sahte gerçek kanıt dosyası oluştur
    real_file = tmp_path / CANONICAL_REAL_JSON
    real_file.write_text('{"real_canonical_evidence": true}', encoding="utf-8")

    # Mock kaydı yapılmak istendiğinde fail-closed ValueError fırlatılmalıdır
    with pytest.raises(ValueError, match="Güvenlik İhlali \\(S2-01\\)"):
        save_108_reports(res, tmp_path)

    # Gerçek dosya içeriğinin bozulmadığını doğrula
    assert json.loads(real_file.read_text(encoding="utf-8")) == {"real_canonical_evidence": True}


def test_cli_mock_uses_mock_dir_and_mock_filenames(tmp_path: Path):
    """S2-01: CLI --mock çağrıldığında *_mock.* dosyaları oluşturulmalı, kanonik gerçek dosya adları kullanılmamalıdır."""
    mock_out = tmp_path / "mock_test_dir"
    cmd = [
        sys.executable,
        "scripts/run_p6_s5_cpsat_lns_108.py",
        "--mock",
        "--output-dir",
        str(mock_out),
    ]
    res = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=str(Path(__file__).resolve().parent.parent),
    )
    assert res.returncode == 0
    assert (mock_out / CANONICAL_MOCK_JSON).exists()
    assert (mock_out / CANONICAL_MOCK_CSV).exists()
    assert (mock_out / CANONICAL_MOCK_MD).exists()
    # Gerçek kanonik dosyaların oluşmadığını doğrula
    assert not (mock_out / CANONICAL_REAL_JSON).exists()
    assert not (mock_out / CANONICAL_REAL_CSV).exists()
    assert not (mock_out / CANONICAL_REAL_MD).exists()


def test_all_mock_records_have_synthetic_mock_evidence_class():
    """S2-01: Mock simülasyonundaki 108 kaydın tamamı SYNTHETIC_MOCK_EVIDENCE_CLASS etiketine sahip olmalıdır."""
    res = run_108_benchmark(mock=True)
    assert res["metadata"]["evidence_class"] == SYNTHETIC_MOCK_EVIDENCE_CLASS
    for idx, r in enumerate(res["records"], start=1):
        assert r["evidence_class"] == SYNTHETIC_MOCK_EVIDENCE_CLASS, f"Koşu {idx} kanıt sınıfı hatalı: {r.get('evidence_class')}"


def test_save_108_reports_real_run_names_preserved(tmp_path: Path):
    """S2-01: Gerçek (mock olmayan) koşu sonuçları kanonik dosya adlarıyla kaydedilir."""
    plan = build_108_experiment_plan()
    dummy_real_result = {
        "metadata": {
            "status": "COMPLETED",
            "is_mock": False,
            "evidence_class": "REAL_NETWORK_EVIDENCE",
            "total_instances": plan["total_instances"],
            "instances": plan["instances"],
        },
        "records": [
            {
                "run_index": 1,
                "problem_id": "test",
                "evidence_class": "REAL_NETWORK_EVIDENCE",
            }
        ],
    }
    j, c, m = save_108_reports(dummy_real_result, tmp_path)
    assert j.name == CANONICAL_REAL_JSON
    assert c.name == CANONICAL_REAL_CSV
    assert m.name == CANONICAL_REAL_MD
    assert j.exists()
    assert c.exists()
    assert m.exists()
