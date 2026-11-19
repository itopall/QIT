"""
QIT P6/S5/S3-c — CP-SAT ve Adaptive LNS (Matched) Türkçe Markdown Rapor Modülü Birim Testleri.

Güvenlik ve Kapsam Kuralları (Issue #224):
- Yalnız sentetik verilerle ağsız mock birim testleri çalıştırılır.
- Her testte socket.connect, socket.create_connection, urllib.request.urlopen ve
  subprocess.Popen engellenir.
- Gerçek çözücü, HTTP/Uvicorn, systemd, cgroup, benchmark veya 108 pilot ÇALIŞTIRILMAZ.
- Mevcut kanonik reports/ dosyalarına dokunulmaz.
"""

from __future__ import annotations

import ast
import copy
from pathlib import Path
import socket
import subprocess
from typing import Any, Dict, List
import urllib.request

import pytest

from scripts.p6_s5_matched_pair_analysis import (
    ADAPTIVE_LNS_MATCHED_SOLVER_ID,
    CP_SAT_SOLVER_ID,
    EVIDENCE_ORIGIN_REAL_NETWORK,
    EVIDENCE_ORIGIN_SYNTHETIC_ONLY,
    GOLDEN_CRA_N20_BALANCED_INST101_SHA256,
    REAL_NETWORK_EVIDENCE_CLASS,
    RESULT_CLASS_FEASIBLE,
    RESULT_CLASS_PROVEN_OPTIMAL,
    SYNTHETIC_MOCK_EVIDENCE_CLASS,
    analyze_matched_pairs,
)
from scripts.p6_s5_matched_pair_report import (
    NOT_MEASURED_LABEL,
    REPORT_VERSION,
    render_matched_pair_markdown_report,
)
from scripts.run_p6_s5_cpsat_lns_108 import run_108_benchmark

REPO_ROOT = Path(__file__).resolve().parent.parent
REPORT_MODULE_PATH = REPO_ROOT / "scripts" / "p6_s5_matched_pair_report.py"

FORBIDDEN_CLAIM_PHRASES = (
    "kanıtlanmış hızlanma",
    "istatistiksel anlamlılık",
    "kuantum üstünlüğü",
    "kuantum avantajı",
)


@pytest.fixture(autouse=True)
def _block_network_and_subprocess(monkeypatch):
    """Tüm testlerde ağ ve alt-süreç çağrılarını fail-closed engeller."""

    def _forbid(*args, **kwargs):
        raise AssertionError("P6/S5/S3-c birim testlerinde ağ veya subprocess çağrısı YASAKTIR!")

    monkeypatch.setattr(socket.socket, "connect", _forbid)
    monkeypatch.setattr(socket, "create_connection", _forbid)
    monkeypatch.setattr(urllib.request, "urlopen", _forbid)
    monkeypatch.setattr(subprocess, "Popen", _forbid)


def _make_record(
    *,
    problem_id: str = "cra_n20_balanced_inst101",
    instance_sha256: str = GOLDEN_CRA_N20_BALANCED_INST101_SHA256,
    n_tasks: int = 20,
    difficulty_profile: str = "balanced",
    instance_seed: int = 101,
    solver: str = CP_SAT_SOLVER_ID,
    solver_seed: int = 42,
    cost: Any = 500.0,
    solver_wall_seconds: Any = 0.05,
    status_code: int = 200,
    is_feasible: Any = True,
    validation_status: str = "VALID",
    solver_status: str = "OPTIMAL",
    proof_status: str = "PROVEN_OPTIMAL",
    result_class: str = RESULT_CLASS_PROVEN_OPTIMAL,
    evidence_class: str = SYNTHETIC_MOCK_EVIDENCE_CLASS,
    timed_out: bool = False,
) -> Dict[str, Any]:
    return {
        "problem_id": problem_id,
        "instance_seed": instance_seed,
        "instance_sha256": instance_sha256,
        "n_tasks": n_tasks,
        "difficulty_profile": difficulty_profile,
        "solver": solver,
        "solver_seed": solver_seed,
        "status_code": status_code,
        "is_feasible": is_feasible,
        "validation_status": validation_status,
        "solver_status": solver_status,
        "proof_status": proof_status,
        "result_class": result_class,
        "evidence_class": evidence_class,
        "cost": cost,
        "solver_wall_seconds": solver_wall_seconds,
        "timed_out": timed_out,
        "primary_measurement_client": "MOCK (deterministic synthetic unit test)",
        "http_latency_source": "synthetic mock dispatch",
        "solver_time_source": "synthetic deterministic wall-clock",
        "memory_source": "NOT_MEASURED (mock/synthetic mode)",
        "real_uvicorn_latency_ms": "NOT_RUN",
        "testclient_latency_ms": 55.0,
    }


def _make_single_pair_analysis(
    cpsat_overrides: Dict[str, Any] | None = None,
    lns_overrides: Dict[str, Any] | None = None,
    metadata_overrides: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    cpsat_rec = _make_record(
        solver=CP_SAT_SOLVER_ID,
        cost=500.0,
        solver_wall_seconds=0.05,
        solver_status="OPTIMAL",
        proof_status="PROVEN_OPTIMAL",
        result_class=RESULT_CLASS_PROVEN_OPTIMAL,
    )
    if cpsat_overrides:
        cpsat_rec.update(cpsat_overrides)

    lns_rec = _make_record(
        solver=ADAPTIVE_LNS_MATCHED_SOLVER_ID,
        cost=525.0,
        solver_wall_seconds=0.10,
        solver_status="FEASIBLE",
        proof_status="NONE",
        result_class=RESULT_CLASS_FEASIBLE,
    )
    if lns_overrides:
        lns_rec.update(lns_overrides)

    metadata: Dict[str, Any] = {
        "is_mock": True,
        "status": "MOCK_VERIFIED",
        "evidence_class": SYNTHETIC_MOCK_EVIDENCE_CLASS,
        "evidence_provenance": "SYNTHETIC_MOCK",
        "solver_seeds": [42],
        "instances": {
            "cra_n20_balanced_inst101": {
                "problem_id": "cra_n20_balanced_inst101",
                "n_tasks": 20,
                "profile": "balanced",
                "instance_seed": 101,
                "sha256": GOLDEN_CRA_N20_BALANCED_INST101_SHA256,
            }
        },
    }
    if metadata_overrides:
        metadata.update(metadata_overrides)

    return analyze_matched_pairs({"metadata": metadata, "records": [cpsat_rec, lns_rec]})


def _assert_no_forbidden_claim_language(markdown: str) -> None:
    lowered = markdown.lower()
    for phrase in FORBIDDEN_CLAIM_PHRASES:
        assert phrase not in lowered, f"Yasaklı bilimsel iddia ifadesi tespit edildi: {phrase}"


# ============================================================================
# 1. Statik Saflık (Purity) ve Yan Etki Yokluğu Denetimi
# ============================================================================

def test_report_module_is_strictly_pure_without_io_network_subprocess_or_solver_imports():
    """
    Rapor modülü dosya I/O, ağ, subprocess, çözücü importu veya CLI giriş noktası
    içermemelidir.
    """
    source = REPORT_MODULE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)

    forbidden_imports = {
        "os",
        "sys",
        "pathlib",
        "io",
        "socket",
        "urllib",
        "http",
        "subprocess",
        "shutil",
        "argparse",
        "ortools",
        "qit_solver",
        "fastapi",
        "uvicorn",
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_pkg = alias.name.split(".")[0]
                assert root_pkg not in forbidden_imports, f"Yasaklı import tespit edildi: {alias.name}"
        elif isinstance(node, ast.ImportFrom) and node.module:
            root_pkg = node.module.split(".")[0]
            assert root_pkg not in forbidden_imports, f"Yasaklı from-import tespit edildi: {node.module}"
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id != "open", "Saf rapor modülü open() çağıramaz!"

    assert '__name__ == "__main__"' not in source
    assert "__name__ == '__main__'" not in source


# ============================================================================
# 2. 54 Sentetik Eşleşmiş Çift Raporu, Tablo Yapısı ve Determinizm
# ============================================================================

def test_synthetic_54_matched_pairs_markdown_report_and_determinism():
    """
    54 sentetik eşleşmiş çiftin raporu üst uyarıyı, kapsam/kalite/katman tablolarını
    içermeli; 54 satırlık uzun çift listesi ve ham SHA-256 basmamalı; deterministik olmalıdır.
    """
    mock_result = run_108_benchmark(mock=True)
    analysis = analyze_matched_pairs(mock_result)

    md = render_matched_pair_markdown_report(analysis)
    assert isinstance(md, str) and len(md) > 0
    _assert_no_forbidden_claim_language(md)

    # Üst uyarı ve sürüm
    assert "SENTETİK / GERÇEK DENEY DEĞİL" in md
    assert REPORT_VERSION in md
    assert "`SYNTHETIC_ONLY`" in md
    assert "`DECLARED_UNVERIFIED`" in md

    # Kapsam sayıları
    assert "| Toplam Kayıt (`total_records`) | 108 |" in md
    assert "| Beklenen Çift (`expected_pair_count`) | 54 |" in md
    assert "| Geçerli Eşleşmiş Çift (`valid_matched_pair_count`) | 54 |" in md
    assert "| Eksik Çift (`incomplete_pair_count`) | 0 |" in md
    assert "| Başarısız / Dışlanan Çift (`failed_pair_count`) | 0 |" in md
    assert "| Bozuk Yapılı Kayıt (`malformed_record_count`) | 0 |" in md

    # 9 katman satırı (3 ölçek x 3 profil)
    strata_rows = [
        line for line in md.splitlines()
        if line.startswith("| 20 |") or line.startswith("| 40 |") or line.startswith("| 60 |")
    ]
    assert len(strata_rows) == 9

    # 54 satırlık uzun matched_pairs listesi veya ham problem_id/SHA basılmaz
    assert "cra_n20_balanced_inst101" not in md
    assert GOLDEN_CRA_N20_BALANCED_INST101_SHA256 not in md

    # Sıralama determinizmi: strata_summary ters çevrilse dahi birebir aynı çıktı
    shuffled = copy.deepcopy(analysis)
    shuffled["strata_summary"] = list(reversed(shuffled["strata_summary"]))
    md_shuffled = render_matched_pair_markdown_report(shuffled)
    assert md == md_shuffled


# ============================================================================
# 3. CP-SAT FEASIBLE_RESULT Optimum Sayılmaz (Anti-Elevation Ayrımı)
# ============================================================================

def test_cpsat_feasible_result_is_never_presented_as_proven_optimal():
    """
    INJECTED_HTTP_POST_MOCK ile CP-SAT FEASIBLE_RESULT (n=60, 18 çift) ve
    PROVEN_OPTIMAL_RESULT (n=20/40, 36 çift) ayrımı raporda açıkça korunmalıdır.
    """

    def _mixed_injected_post(url: str, payload: Dict[str, Any], timeout: float):
        solver = payload["solver"]
        n_tasks = len(payload["problem"]["tasks"])
        if solver == CP_SAT_SOLVER_ID:
            if n_tasks == 60:
                return 200, {
                    "validation_status": "VALID",
                    "solver_status": "FEASIBLE",
                    "objective_value": 2100.0,
                    "evidence": {"proof_status": "NONE", "solver_wall_seconds": 5.0},
                }, 5050.0, False, None
            return 200, {
                "validation_status": "VALID",
                "solver_status": "OPTIMAL",
                "objective_value": float(n_tasks * 30),
                "evidence": {"proof_status": "PROVEN_OPTIMAL", "solver_wall_seconds": 0.05},
            }, 60.0, False, None
        return 200, {
            "validation_status": "VALID",
            "solver_status": "FEASIBLE",
            "objective_value": float(n_tasks * 32),
            "evidence": {"proof_status": "NONE", "solver_wall_seconds": 0.12},
        }, 130.0, False, None

    res = run_108_benchmark(
        mock=False,
        authorize_run=True,
        confirm_real_run=True,
        http_post_fn=_mixed_injected_post,
    )
    analysis = analyze_matched_pairs(res)
    md = render_matched_pair_markdown_report(analysis)
    _assert_no_forbidden_claim_language(md)

    assert "SENTETİK / GERÇEK DENEY DEĞİL" in md
    assert "| CP-SAT Kanıtlı Optimum (`PROVEN_OPTIMAL_RESULT`) | 36 |" in md
    assert "INSTANCE_ONLY" in md
    assert "| CP-SAT Yalnız Olurlu (`FEASIBLE_RESULT`, `proof_status=NONE`) | 18 |" in md
    assert "Optimal olduğu kanıtlanmamıştır; optimum referansı değildir." in md
    assert "Optimal **değildir**" not in md
    assert "optimal değildir" not in md.lower()
    # n=60 katmanlarında 0 kanıtlı / 6 yalnız olurlu ve negatif maliyet delta (-180.0000) görünür
    n60_rows = [line for line in md.splitlines() if line.startswith("| 60 |")]
    assert len(n60_rows) == 3
    for row in n60_rows:
        assert "| 0 / 6 |" in row
        assert "-180.0000" in row


# ============================================================================
# 4. Eksik ve Başarısız Eşleşmeler Açıkça Raporlanır (Yol/Ham Kanıt Yok)
# ============================================================================

def test_missing_and_failed_pairs_reasons_table_without_path_or_raw_evidence_leak():
    """
    Eksik ve başarısız çift gerekçeleri sayısal olarak gösterilmeli; kişisel/sistem yolu
    veya ham kanıt detayları sızdırılmamalıdır.
    """
    cpsat_only = _make_record(
        solver=CP_SAT_SOLVER_ID,
        solver_seed=42,
        cost=500.0,
        solver_wall_seconds=0.05,
    )
    bad_lns = _make_record(
        problem_id="cra_n20_balanced_inst102",
        instance_sha256="b" * 64,
        solver=ADAPTIVE_LNS_MATCHED_SOLVER_ID,
        solver_seed=42,
        proof_status="PROVEN_OPTIMAL",
        result_class=RESULT_CLASS_PROVEN_OPTIMAL,
    )
    payload = {
        "metadata": {
            "is_mock": True,
            "status": "MOCK_VERIFIED",
            "evidence_class": SYNTHETIC_MOCK_EVIDENCE_CLASS,
            "evidence_provenance": "SYNTHETIC_MOCK",
            "solver_seeds": [42, 52],
            "instances": {
                "cra_n20_balanced_inst101": {
                    "problem_id": "cra_n20_balanced_inst101",
                    "n_tasks": 20,
                    "profile": "balanced",
                    "instance_seed": 101,
                    "sha256": GOLDEN_CRA_N20_BALANCED_INST101_SHA256,
                }
            },
        },
        "records": [cpsat_only, bad_lns],
    }
    analysis = analyze_matched_pairs(payload)
    md = render_matched_pair_markdown_report(analysis)
    _assert_no_forbidden_claim_language(md)

    assert "| Eksik Çift (`incomplete_pair_count`) | 2 |" in md
    assert "| Başarısız / Dışlanan Çift (`failed_pair_count`) | 1 |" in md
    assert "| `MISSING_LNS_RECORD` | 1 |" in md
    assert "| `MISSING_BOTH_RECORDS` | 1 |" in md
    assert "| `ANTI_ELEVATION_VIOLATION` | 1 |" in md
    assert "cra_n20_balanced_inst102" not in md
    assert ("b" * 64) not in md


# ============================================================================
# 5. Boş Veri ve Null Ölçümler (0'a Dönüştürmeme Garantisi)
# ============================================================================

def test_empty_records_and_null_measurements_never_coerced_to_zero():
    """
    Boş kayıt listesi veya null ölçümler ÖLÇÜLMEDİ / MEVCUT DEĞİL olarak yazılmalı,
    asla 0 veya 0.00% olarak gösterilmemelidir.
    """
    empty_analysis = analyze_matched_pairs({
        "metadata": {
            "is_mock": True,
            "status": "MOCK_VERIFIED",
            "evidence_class": SYNTHETIC_MOCK_EVIDENCE_CLASS,
            "evidence_provenance": "SYNTHETIC_MOCK",
        },
        "records": [],
    })
    md_empty = render_matched_pair_markdown_report(empty_analysis)
    _assert_no_forbidden_claim_language(md_empty)

    assert f"| Beklenen Çift (`expected_pair_count`) | {NOT_MEASURED_LABEL} |" in md_empty
    assert f"| Medyan Maliyet Delta (`LNS - CP-SAT`) | {NOT_MEASURED_LABEL} |" in md_empty
    assert f"| CP-SAT Süre Medyanı (sn) | {NOT_MEASURED_LABEL} |" in md_empty
    assert f"| Adaptive LNS Süre Medyanı (sn) | {NOT_MEASURED_LABEL} |" in md_empty
    assert f"| Medyan Süre Farkı (`LNS - CP-SAT`, sn) | {NOT_MEASURED_LABEL} |" in md_empty
    assert f"Kayıtlı ölçek/profil katmanı bulunmamaktadır ({NOT_MEASURED_LABEL})." in md_empty

    # Sıfır referans maliyetli tek çift: relative_cost_diff_pct None -> ÖLÇÜLMEDİ / MEVCUT DEĞİL
    zero_ref_analysis = _make_single_pair_analysis(
        cpsat_overrides={"cost": 0.0},
        lns_overrides={"cost": 15.0},
    )
    md_zero = render_matched_pair_markdown_report(zero_ref_analysis)
    assert "| Medyan Maliyet Delta (`LNS - CP-SAT`) | 15.0000 |" in md_zero
    assert f"| Medyan Göreli Maliyet Farkı (%) | {NOT_MEASURED_LABEL} (tanımlı çift: 0) |" in md_zero


# ============================================================================
# 6. Provenance: Sahte Gerçek Kanıt ve DECLARED_UNVERIFIED Beyanı
# ============================================================================

def test_declared_real_network_shows_declared_unverified_warning():
    """
    Gerçek ağ metaverisi beyan edilmiş girdi dahi DECLARED_UNVERIFIED / BAĞIMSIZ DOĞRULANMADI
    uyarısı ile sunulmalı, bağımsız doğrulama 'Hayır' görünmelidir.
    """
    real_rec_ovr = {
        "evidence_class": REAL_NETWORK_EVIDENCE_CLASS,
        "primary_measurement_client": "Real Uvicorn HTTP (127.0.0.1)",
        "http_latency_source": "urllib",
        "solver_time_source": "subprocess",
        "memory_source": "RLIMIT_AS 512 MiB",
        "real_uvicorn_latency_ms": 48.0,
        "testclient_latency_ms": "NOT_RUN",
    }
    real_meta_ovr = {
        "is_mock": False,
        "status": "COMPLETED",
        "evidence_class": REAL_NETWORK_EVIDENCE_CLASS,
        "evidence_provenance": "REAL_UVICORN_HTTP",
    }
    analysis = _make_single_pair_analysis(
        cpsat_overrides=real_rec_ovr,
        lns_overrides=real_rec_ovr,
        metadata_overrides=real_meta_ovr,
    )
    assert analysis["evidence_origin"] == EVIDENCE_ORIGIN_REAL_NETWORK

    md = render_matched_pair_markdown_report(analysis)
    _assert_no_forbidden_claim_language(md)
    assert "DECLARED_UNVERIFIED / BAĞIMSIZ DOĞRULANMADI" in md
    assert "| Bağımsız Dış Doğrulama | Hayır (`False`) |" in md


def test_fake_evidence_elevation_in_analysis_renders_synthetic_warning_and_tampered_real_fails_closed():
    """
    Analiz tarafından yakalanan sahte kanıt yükseltme SYNTHETIC_ONLY uyarısı üretmeli;
    raporlayıcıya kurcalanarak verilen sahte gerçek kanıt ise fail-closed reddedilmelidir.
    """
    # A. analyze_matched_pairs'in yakaladığı sahte yükseltme -> SYNTHETIC_ONLY + uyarı
    elev_analysis = _make_single_pair_analysis(
        cpsat_overrides={"evidence_class": REAL_NETWORK_EVIDENCE_CLASS},
        lns_overrides={"evidence_class": REAL_NETWORK_EVIDENCE_CLASS},
        metadata_overrides={
            "is_mock": True,
            "status": "COMPLETED",
            "evidence_class": REAL_NETWORK_EVIDENCE_CLASS,
            "evidence_provenance": "SYNTHETIC_MOCK",
        },
    )
    md = render_matched_pair_markdown_report(elev_analysis)
    assert "SENTETİK / GERÇEK DENEY DEĞİL" in md
    assert "Kanıt Yükseltme Uyarısı" in md
    assert "Evet (" in md

    # B. Raporlayıcıya kurcalanarak sahte gerçek kanıt geçirilmesi -> fail-closed ValueError
    base = _make_single_pair_analysis()

    tamper_cases: List[Dict[str, Any]] = []

    t1 = copy.deepcopy(base)
    t1["provenance"]["real_network_evidence_present"] = True
    tamper_cases.append(t1)

    t2 = copy.deepcopy(base)
    t2["provenance"]["independent_external_verification"] = True
    tamper_cases.append(t2)

    t3 = copy.deepcopy(base)
    t3["evidence_origin_verification_status"] = "VERIFIED"
    tamper_cases.append(t3)

    t4 = copy.deepcopy(base)
    t4["evidence_origin"] = EVIDENCE_ORIGIN_REAL_NETWORK
    t4["provenance"]["evidence_origin"] = EVIDENCE_ORIGIN_REAL_NETWORK
    t4["overall_summary"]["evidence_origin"] = EVIDENCE_ORIGIN_REAL_NETWORK
    t4["strata_summary"][0]["evidence_origin"] = EVIDENCE_ORIGIN_REAL_NETWORK
    t4["provenance"]["raw_is_mock"] = True
    tamper_cases.append(t4)

    t5 = copy.deepcopy(base)
    t5["evidence_origin"] = EVIDENCE_ORIGIN_REAL_NETWORK
    t5["provenance"]["evidence_origin"] = EVIDENCE_ORIGIN_REAL_NETWORK
    t5["overall_summary"]["evidence_origin"] = EVIDENCE_ORIGIN_REAL_NETWORK
    t5["strata_summary"][0]["evidence_origin"] = EVIDENCE_ORIGIN_REAL_NETWORK
    t5["provenance"]["raw_is_mock"] = False
    t5["provenance"]["raw_evidence_provenance"] = "INJECTED_HTTP_POST_MOCK"
    tamper_cases.append(t5)

    t6 = copy.deepcopy(base)
    t6["overall_summary"]["evidence_origin"] = EVIDENCE_ORIGIN_REAL_NETWORK
    tamper_cases.append(t6)

    for tampered in tamper_cases:
        with pytest.raises(ValueError):
            render_matched_pair_markdown_report(tampered)


# ============================================================================
# 7. Bozuk scientific_claims_guard Fail-Closed Reddi
# ============================================================================

@pytest.mark.parametrize(
    "mutator",
    [
        lambda a: a.pop("scientific_claims_guard"),
        lambda a: a.__setitem__("scientific_claims_guard", "not-a-dict"),
        lambda a: a["scientific_claims_guard"].pop("real_performance_inference_allowed"),
        lambda a: a["scientific_claims_guard"].pop("definitive_performance_conclusion_allowed"),
        lambda a: a["scientific_claims_guard"].pop("performance_superiority_inference_allowed"),
        lambda a: a["scientific_claims_guard"].__setitem__("real_performance_inference_allowed", True),
        lambda a: a["scientific_claims_guard"].__setitem__("definitive_performance_conclusion_allowed", 0),
        lambda a: a["scientific_claims_guard"].__setitem__("performance_superiority_inference_allowed", None),
        lambda a: a["scientific_claims_guard"].__setitem__("proven_speedup_claimed", True),
        lambda a: a["scientific_claims_guard"].__setitem__("statistical_significance_claimed", True),
        lambda a: a["scientific_claims_guard"].__setitem__("quantum_advantage_claimed", True),
        lambda a: a["scientific_claims_guard"].__setitem__("analysis_scope", "INFERENTIAL_CONCLUSION"),
    ],
)
def test_broken_scientific_claims_guard_fails_closed(mutator):
    """Eksik veya bozuk scientific_claims_guard fail-closed ValueError vermelidir."""
    analysis = _make_single_pair_analysis()
    mutator(analysis)
    with pytest.raises(ValueError):
        render_matched_pair_markdown_report(analysis)


# ============================================================================
# 8. Markdown Enjeksiyonu, Uzun Alan Sınırı ve Yol Sızıntısı Koruması
# ============================================================================

def test_markdown_injection_and_long_field_truncation_and_path_redaction():
    """
    Profil adı veya gerekçe kodunda Markdown tablo/başlık/HTML enjeksiyonu, çok uzun metin
    veya dosya yolu varsa güvenli biçimde kaçışlanmalı/sınırlandırılmalı/redakte edilmelidir.
    """
    analysis = _make_single_pair_analysis()
    malicious_profile = (
        "tight|fake_col|\n# SAHTE BASLIK\n<script>alert(1)</script> "
        + ("X" * 100)
    )
    analysis["strata_summary"][0]["difficulty_profile"] = malicious_profile
    analysis["coverage"]["failure_reason_counts"] = {
        "/home/vest/QIT/secret_file.json": 2,
        "C:\\Users\\admin\\raw.txt": 1,
        "INVALID_COST": 3,
    }

    md = render_matched_pair_markdown_report(analysis)
    _assert_no_forbidden_claim_language(md)

    # Yeni başlık enjeksiyonu oluşmamalı
    assert "\n# SAHTE BASLIK" not in md
    # Ham HTML etiketi oluşmamalı
    assert "<script>" not in md
    # Kişisel/sistem yolları rapora sızmamalı
    assert "/home/vest" not in md
    assert "secret_file.json" not in md
    assert "C:\\Users" not in md
    assert "| `TANIMSIZ_GEREKCE_KODU` | 3 |" in md
    assert "| `INVALID_COST` | 3 |" in md

    # Katman tablosunda pipe sayısı bozulmamış (10 adet kaçışsız '|' = 9 sütun)
    n20_rows = [line for line in md.splitlines() if line.startswith("| 20 |")]
    assert len(n20_rows) == 1
    unescaped_pipes = n20_rows[0].replace("\\|", "").count("|")
    assert unescaped_pipes == 10
    assert "\\|" in n20_rows[0]
    assert "..." in n20_rows[0]


# ============================================================================
# 9. NaN / Inf / Negatif / Bool Sayı Sınırları (Fail-Closed)
# ============================================================================

@pytest.mark.parametrize(
    "mutator",
    [
        lambda a: a["overall_summary"].__setitem__("median_cost_delta", float("nan")),
        lambda a: a["overall_summary"].__setitem__("median_cost_delta", float("inf")),
        lambda a: a["overall_summary"].__setitem__("median_cost_delta", float("-inf")),
        lambda a: a["overall_summary"].__setitem__("median_cost_delta", True),
        lambda a: a["overall_summary"].__setitem__("median_cost_delta", False),
        lambda a: a["overall_summary"]["cpsat_wall_seconds_summary"].__setitem__("median", float("nan")),
        lambda a: a["overall_summary"]["cpsat_wall_seconds_summary"].__setitem__("median", -0.01),
        lambda a: a["overall_summary"]["lns_wall_seconds_summary"].__setitem__("max", True),
        lambda a: a["coverage"].__setitem__("total_records", -1),
        lambda a: a["coverage"].__setitem__("valid_matched_pair_count", True),
        lambda a: a["coverage"].__setitem__("failed_pair_count", 1.5),
        lambda a: a["strata_summary"][0].__setitem__("n_tasks", -20),
        lambda a: a["strata_summary"][0].__setitem__("median_cost_delta", float("nan")),
        lambda a: a["coverage"].__setitem__("cpsat_proven_optimal_pair_count", 5),
    ],
)
def test_nan_inf_bool_and_invalid_negative_numbers_fail_closed(mutator):
    """NaN, Inf, bool ve geçersiz negatif/tutarsız sayısal değerler fail-closed reddedilmelidir."""
    analysis = _make_single_pair_analysis()
    mutator(analysis)
    with pytest.raises(ValueError):
        render_matched_pair_markdown_report(analysis)


def test_non_mapping_top_level_input_raises_type_error():
    """Sözlük dışı üst düzey girdi TypeError ile reddedilmelidir."""
    with pytest.raises(TypeError):
        render_matched_pair_markdown_report("not-a-dict")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        render_matched_pair_markdown_report(None)  # type: ignore[arg-type]


# ============================================================================
# 10. P6S3C-01: Rapor Kapsam, Çözüm Kalitesi ve Katman Sayaçları Tutarlılığı
# ============================================================================

@pytest.mark.parametrize(
    "case_name,mutator",
    [
        (
            "coverage_opt_plus_feas_less_than_valid_54",
            lambda a: (
                a["coverage"].__setitem__("cpsat_proven_optimal_pair_count", 1),
                a["coverage"].__setitem__("cpsat_feasible_unproven_pair_count", 0),
            ),
        ),
        (
            "coverage_opt_plus_feas_greater_than_valid_54",
            lambda a: (
                a["coverage"].__setitem__("cpsat_proven_optimal_pair_count", 54),
                a["coverage"].__setitem__("cpsat_feasible_unproven_pair_count", 1),
            ),
        ),
        (
            "overall_valid_mismatch_coverage_valid_54",
            lambda a: a["overall_summary"].__setitem__("valid_matched_pair_count", 1),
        ),
        (
            "matched_pairs_truncated_mismatch_valid_54",
            lambda a: a.__setitem__("matched_pairs", a["matched_pairs"][:1]),
        ),
        (
            "matched_pairs_empty_list_mismatch_valid_54",
            lambda a: a.__setitem__("matched_pairs", []),
        ),
        (
            "observed_pair_key_count_mismatch",
            lambda a: a["coverage"].__setitem__("observed_pair_key_count", 53),
        ),
        (
            "strata_valid_sum_less_than_coverage",
            lambda a: a["strata_summary"][0].__setitem__("valid_pair_count", 5),
        ),
        (
            "strata_valid_sum_greater_than_coverage",
            lambda a: (
                a["strata_summary"][0].__setitem__("valid_pair_count", 7),
                a["strata_summary"][0].__setitem__("cpsat_proven_optimal_pair_count", 7),
                a["strata_summary"][0]["cpsat_wall_seconds_summary"].__setitem__("count", 7),
                a["strata_summary"][0]["lns_wall_seconds_summary"].__setitem__("count", 7),
            ),
        ),
        (
            "strata_empty_while_valid_pairs_exist",
            lambda a: a.__setitem__("strata_summary", []),
        ),
        (
            "strata_opt_plus_feas_less_than_stratum_valid",
            lambda a: a["strata_summary"][0].__setitem__("cpsat_proven_optimal_pair_count", 1),
        ),
        (
            "strata_opt_plus_feas_greater_than_stratum_valid",
            lambda a: a["strata_summary"][0].__setitem__("cpsat_feasible_unproven_pair_count", 1),
        ),
        (
            "strata_opt_feas_totals_mismatch_coverage",
            lambda a: (
                a["strata_summary"][0].__setitem__("cpsat_proven_optimal_pair_count", 5),
                a["strata_summary"][0].__setitem__("cpsat_feasible_unproven_pair_count", 1),
            ),
        ),
        (
            "overall_defined_relative_count_mismatch_strata",
            lambda a: a["overall_summary"].__setitem__("defined_relative_cost_diff_count", 53),
        ),
        (
            "overall_wall_summary_count_mismatch",
            lambda a: a["overall_summary"]["cpsat_wall_seconds_summary"].__setitem__("count", 10),
        ),
        (
            "stratum_wall_summary_count_mismatch",
            lambda a: a["strata_summary"][0]["lns_wall_seconds_summary"].__setitem__("count", 2),
        ),
    ],
)
def test_inconsistent_report_counts_fail_closed(case_name, mutator):
    """
    P6S3C-01: Kapsam, çözüm kalitesi, genel özet, matched_pairs ve katman sayaçları
    arasındaki her türlü tutarsızlık (küçük toplam dahil) fail-closed ValueError vermelidir.
    """
    mock_result = run_108_benchmark(mock=True)
    analysis = analyze_matched_pairs(mock_result)
    mutator(analysis)
    with pytest.raises(ValueError):
        render_matched_pair_markdown_report(analysis)


def test_missing_optional_fields_preserve_not_measured_semantics_without_false_rejection():
    """
    P6S3C-01: Boş/eksik (None) sayaçlar ve isteğe bağlı matched_pairs yokluğu
    mevcut ÖLÇÜLMEDİ / MEVCUT DEĞİL semantiğini koruyarak kabul edilmelidir.
    """
    analysis = _make_single_pair_analysis()
    analysis.pop("matched_pairs")
    analysis["coverage"]["cpsat_feasible_unproven_pair_count"] = None
    analysis["coverage"]["observed_pair_key_count"] = None

    md = render_matched_pair_markdown_report(analysis)
    assert f"| Gözlemlenen Çift Anahtarı (`observed_pair_key_count`) | {NOT_MEASURED_LABEL} |" in md
    assert (
        f"| CP-SAT Yalnız Olurlu (`FEASIBLE_RESULT`, `proof_status=NONE`) | {NOT_MEASURED_LABEL} |"
        in md
    )


# ============================================================================
# 11. P6S3C-02: CP-SAT FEASIBLE Bilimsel Açıklaması Negatif Denetimi
# ============================================================================

def test_cpsat_feasible_description_states_unproven_not_non_optimal():
    """
    P6S3C-02: CP-SAT FEASIBLE sonucu 'optimal değildir' diye kesin nitelendirilmemeli;
    'Optimal olduğu kanıtlanmamıştır; optimum referansı değildir.' ifadesini kullanmalıdır.
    """
    feasible_analysis = _make_single_pair_analysis(
        cpsat_overrides={
            "solver_status": "FEASIBLE",
            "proof_status": "NONE",
            "result_class": RESULT_CLASS_FEASIBLE,
        }
    )
    md = render_matched_pair_markdown_report(feasible_analysis)
    _assert_no_forbidden_claim_language(md)

    assert "Optimal olduğu kanıtlanmamıştır; optimum referansı değildir." in md
    assert "Optimal **değildir**" not in md
    assert "optimal değildir" not in md.lower()
    assert "Yalnız ilgili tekil problem örneği (`INSTANCE_ONLY`) için geçerlidir" in md

    source = REPORT_MODULE_PATH.read_text(encoding="utf-8")
    assert "optimal değildir" not in source.lower()
    assert "optimal **değildir**" not in source.lower()
