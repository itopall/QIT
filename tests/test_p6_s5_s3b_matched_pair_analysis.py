"""
QIT P6/S5/S3-b — CP-SAT ve Adaptive LNS (Matched) Saf Eşleşmiş Çift Analiz Birim Testleri.

Güvenlik ve Kapsam Kuralları (Issue #222):
- Yalnız sentetik verilerle ağsız mock birim testleri çalıştırılır.
- Her testte socket.connect, socket.create_connection, urllib.request.urlopen ve
  subprocess.Popen engellenir.
- Gerçek çözücü, HTTP/Uvicorn, systemd, cgroup, benchmark veya 108 pilot ÇALIŞTIRILMAZ.
- Mevcut kanonik reports/ dosyalarına dokunulmaz.
"""

from __future__ import annotations

import ast
import copy
import json
import math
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
    EVIDENCE_ORIGIN_UNKNOWN,
    GOLDEN_CRA_N20_BALANCED_INST101_SHA256,
    PROVENANCE_VERIFICATION_DECLARED_UNVERIFIED,
    REAL_NETWORK_EVIDENCE_CLASS,
    RESULT_CLASS_FAILED,
    RESULT_CLASS_FEASIBLE,
    RESULT_CLASS_NOT_RUN,
    RESULT_CLASS_PROVEN_OPTIMAL,
    SYNTHETIC_MOCK_EVIDENCE_CLASS,
    analyze_matched_pairs,
)
from scripts.run_p6_s5_cpsat_lns_108 import run_108_benchmark

REPO_ROOT = Path(__file__).resolve().parent.parent
ANALYSIS_MODULE_PATH = REPO_ROOT / "scripts" / "p6_s5_matched_pair_analysis.py"


@pytest.fixture(autouse=True)
def _block_network_and_subprocess(monkeypatch):
    """Tüm testlerde ağ ve alt-süreç çağrılarını fail-closed engeller."""

    def _forbid(*args, **kwargs):
        raise AssertionError("P6/S5/S3-b birim testlerinde ağ veya subprocess çağrısı YASAKTIR!")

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
        "solver_label": "OR-Tools CP-SAT" if solver == CP_SAT_SOLVER_ID else "Adaptive LNS (Matched)",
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


def _make_pair_payload(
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

    return {
        "metadata": metadata,
        "records": [cpsat_rec, lns_rec],
    }


# ============================================================================
# 1. Statik Saflık (Purity) ve Yan Etki Yokluğu Denetimi
# ============================================================================

def test_analysis_module_is_strictly_pure_without_io_network_subprocess_or_solver_imports():
    """
    Analiz modülü dosya I/O, ağ, subprocess, çözücü importu veya CLI giriş noktası
    içermemelidir.
    """
    source = ANALYSIS_MODULE_PATH.read_text(encoding="utf-8")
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
            assert node.func.id != "open", "Saf analiz modülü open() çağıramaz!"

    assert '__name__ == "__main__"' not in source
    assert "__name__ == '__main__'" not in source


# ============================================================================
# 2. Tam 54 Sentetik Eşleşmiş Çift ve Kanıt Kökeni Testleri
# ============================================================================

def test_synthetic_54_matched_pairs_full_matrix_content_and_provenance():
    """
    108 koşuluk sentetik mock matristen 54 geçerli eşleşmiş çift üretilmeli,
    9 ölçek/profil katmanı, altın SHA-256 ve SYNTHETIC_ONLY kökeni doğrulanmalıdır.
    """
    mock_result = run_108_benchmark(mock=True)
    report = analyze_matched_pairs(mock_result)

    # Kesin JSON serileştirilebilirlik (NaN/Inf yok)
    serialized = json.dumps(report, allow_nan=False)
    assert isinstance(serialized, str) and len(serialized) > 0

    # Kanıt kökeni her yerde SYNTHETIC_ONLY
    assert report["evidence_origin"] == EVIDENCE_ORIGIN_SYNTHETIC_ONLY
    assert report["provenance"]["evidence_origin"] == EVIDENCE_ORIGIN_SYNTHETIC_ONLY
    assert report["provenance"]["real_network_evidence_present"] is False
    assert report["provenance"]["fake_evidence_elevation_detected"] is False
    assert report["overall_summary"]["evidence_origin"] == EVIDENCE_ORIGIN_SYNTHETIC_ONLY

    # Kapsam ve eşleşme sayıları
    cov = report["coverage"]
    assert cov["total_records"] == 108
    assert cov["malformed_record_count"] == 0
    assert cov["expected_pair_count"] == 54
    assert cov["observed_pair_key_count"] == 54
    assert cov["valid_matched_pair_count"] == 54
    assert cov["incomplete_pair_count"] == 0
    assert cov["failed_pair_count"] == 0
    assert cov["cpsat_proven_optimal_pair_count"] == 54
    assert cov["cpsat_feasible_unproven_pair_count"] == 0
    assert cov["failure_reason_counts"] == {}
    assert report["excluded_or_failed_pairs"] == []

    # 3 ölçek x 3 profil = 9 katman, her birinde 6 çift (3 instance_seed x 2 solver_seed)
    assert len(report["strata_summary"]) == 9
    for stratum in report["strata_summary"]:
        assert stratum["record_count"] == 12
        assert stratum["observed_pair_count"] == 6
        assert stratum["valid_pair_count"] == 6
        assert stratum["incomplete_pair_count"] == 0
        assert stratum["failed_pair_count"] == 0
        assert stratum["evidence_origin"] == EVIDENCE_ORIGIN_SYNTHETIC_ONLY
        assert stratum["median_cost_delta"] is not None
        assert stratum["median_cost_delta"] > 0
        assert stratum["cpsat_wall_seconds_summary"]["count"] == 6
        assert stratum["lns_wall_seconds_summary"]["count"] == 6
        assert stratum["wall_seconds_delta_summary"]["count"] == 6

    # Altın problem örneği SHA-256 doğrulaması ve içerik temelli çift hesabı
    golden_pairs = [
        p for p in report["matched_pairs"]
        if p["problem_id"] == "cra_n20_balanced_inst101"
    ]
    assert len(golden_pairs) == 2
    for p in golden_pairs:
        assert p["instance_sha256"] == GOLDEN_CRA_N20_BALANCED_INST101_SHA256
        assert p["evidence_origin"] == EVIDENCE_ORIGIN_SYNTHETIC_ONLY
        assert p["cost_delta"] == pytest.approx(p["lns_cost"] - p["cpsat_cost"], rel=1e-6)
        assert p["relative_cost_diff_status"] == "DEFINED"
        assert p["relative_cost_diff_pct"] == pytest.approx(
            ((p["lns_cost"] - p["cpsat_cost"]) / p["cpsat_cost"]) * 100.0,
            rel=1e-4,
        )
        assert p["wall_seconds_delta"] == pytest.approx(
            p["lns_wall_seconds"] - p["cpsat_wall_seconds"], rel=1e-6
        )
        assert p["is_optimality_reference"] is True
        assert p["optimality_reference_status"] == "INSTANCE_PROVEN_OPTIMAL_REFERENCE"
        assert p["proof_scope"] == "INSTANCE_ONLY"

    # Bilimsel iddia muhafızı
    guard = report["scientific_claims_guard"]
    assert guard["statistical_significance_claimed"] is False
    assert guard["confidence_intervals_computed"] is False
    assert guard["proven_speedup_claimed"] is False
    assert guard["quantum_advantage_claimed"] is False
    assert guard["general_optimality_claimed"] is False
    assert guard["real_performance_inference_allowed"] is False
    assert guard["definitive_performance_conclusion_allowed"] is False


def test_injected_http_post_mock_and_mixed_cpsat_feasible_vs_proven_optimal():
    """
    INJECTED_HTTP_POST_MOCK her yerde SYNTHETIC_ONLY etiketlenmeli;
    CP-SAT FEASIBLE/NONE çiftleri asla optimalite referansı veya optimum gap
    tabanı olarak sunulmamalıdır.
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
    assert res["metadata"]["evidence_provenance"] == "INJECTED_HTTP_POST_MOCK"

    report = analyze_matched_pairs(res)
    assert report["evidence_origin"] == EVIDENCE_ORIGIN_SYNTHETIC_ONLY
    assert report["provenance"]["raw_evidence_provenance"] == "INJECTED_HTTP_POST_MOCK"
    assert report["provenance"]["real_network_evidence_present"] is False
    assert report["scientific_claims_guard"]["real_performance_inference_allowed"] is False

    cov = report["coverage"]
    assert cov["valid_matched_pair_count"] == 54
    assert cov["cpsat_proven_optimal_pair_count"] == 36
    assert cov["cpsat_feasible_unproven_pair_count"] == 18

    n60_pairs = [p for p in report["matched_pairs"] if p["n_tasks"] == 60]
    assert len(n60_pairs) == 18
    for p in n60_pairs:
        assert p["cpsat_result_class"] == RESULT_CLASS_FEASIBLE
        assert p["cpsat_proof_status"] == "NONE"
        assert p["is_optimality_reference"] is False
        assert p["optimality_reference_status"] == "UNPROVEN_FEASIBLE_COMPARISON_ONLY"
        assert p["proof_scope"] == "NONE"
        assert p["optimality_gap_to_cpsat"] is None
        assert p["optimality_gap_pct"] is None
        assert p["optimality_gap_status"] == "NOT_APPLICABLE_CPSAT_NOT_PROVEN_OPTIMAL"
        # n=60: lns_cost = 1920.0 < cpsat_cost = 2100.0 -> FEASIBLE CP-SAT olduğu için çelişki DEĞİL
        assert p["cost_delta"] == pytest.approx(-180.0)
        assert p["lower_cost_solver"] == ADAPTIVE_LNS_MATCHED_SOLVER_ID
        assert p["evidence_origin"] == EVIDENCE_ORIGIN_SYNTHETIC_ONLY


# ============================================================================
# 3. Eksik Çift, Yanlış SHA ve Tekrarlı (Duplicate) Anahtar Testleri
# ============================================================================

def test_missing_partner_and_missing_both_records_reported_explicitly():
    """Eksik LNS, eksik CP-SAT ve her iki kaydı eksik beklenen çiftler sessizce atılmamalıdır."""
    payload = _make_pair_payload(
        metadata_overrides={
            "solver_seeds": [42, 52],
        }
    )
    # Seed 42'den LNS kaydını kaldır; seed 52'nin her iki kaydı da tamamen eksik
    payload["records"] = [payload["records"][0]]

    report = analyze_matched_pairs(payload)
    cov = report["coverage"]
    assert cov["valid_matched_pair_count"] == 0
    assert cov["incomplete_pair_count"] == 2
    assert cov["failed_pair_count"] == 0
    assert cov["failure_reason_counts"]["MISSING_LNS_RECORD"] == 1
    assert cov["failure_reason_counts"]["MISSING_BOTH_RECORDS"] == 1
    assert report["scientific_claims_guard"]["definitive_performance_conclusion_allowed"] is False


def test_wrong_sha_against_metadata_and_cross_record_sha_mismatch():
    """SHA uyuşmazlığı hem metaveriye karşı hem kayıtlar arası tespit edilmelidir."""
    # Senaryo A: LNS kaydının SHA'sı metaveri ve CP-SAT ile uyuşmuyor
    payload = _make_pair_payload(
        lns_overrides={"instance_sha256": "0" * 64},
    )
    report = analyze_matched_pairs(payload)
    cov = report["coverage"]
    assert cov["valid_matched_pair_count"] == 0
    assert cov["failed_pair_count"] == 2
    assert cov["failure_reason_counts"]["SHA_MISMATCH"] >= 1

    # Senaryo B: metadata.instances olmadan aynı problem_id farklı SHA ile geliyor
    payload_no_meta_inst = _make_pair_payload(
        lns_overrides={"instance_sha256": "f" * 64},
        metadata_overrides={"instances": {}},
    )
    report_b = analyze_matched_pairs(payload_no_meta_inst)
    assert report_b["coverage"]["valid_matched_pair_count"] == 0
    assert report_b["coverage"]["failure_reason_counts"]["SHA_MISMATCH"] == 2


def test_duplicate_solver_key_rejected_not_silently_overwritten():
    """Aynı (problem_id, instance_sha256, solver_seed, solver) çift kaydı reddedilmelidir."""
    payload = _make_pair_payload()
    dup_cpsat = copy.deepcopy(payload["records"][0])
    dup_cpsat["cost"] = 499.0
    payload["records"].append(dup_cpsat)

    report = analyze_matched_pairs(payload)
    cov = report["coverage"]
    assert cov["valid_matched_pair_count"] == 0
    assert cov["failed_pair_count"] == 1
    assert cov["failure_reason_counts"]["DUPLICATE_SOLVER_RECORD"] == 1
    assert report["excluded_or_failed_pairs"][0]["pair_status"] == "FAILED"


# ============================================================================
# 4. Maliyet Sıfırı, Negatif Maliyet ve NaN/Inf/Bool Reddi Testleri
# ============================================================================

def test_zero_and_negative_reference_cost_disable_relative_diff():
    """cpsat_cost == 0 veya < 0 iken göreli fark tanımsız (None) kalmalı, sıfıra bölünmemelidir."""
    payload_zero = _make_pair_payload(
        cpsat_overrides={"cost": 0.0},
        lns_overrides={"cost": 15.0},
    )
    report_zero = analyze_matched_pairs(payload_zero)
    assert report_zero["coverage"]["valid_matched_pair_count"] == 1
    pair_z = report_zero["matched_pairs"][0]
    assert pair_z["cost_delta"] == pytest.approx(15.0)
    assert pair_z["relative_cost_diff"] is None
    assert pair_z["relative_cost_diff_pct"] is None
    assert pair_z["relative_cost_diff_status"] == "UNDEFINED_ZERO_REFERENCE"
    assert pair_z["optimality_gap_to_cpsat"] == pytest.approx(15.0)
    assert pair_z["optimality_gap_pct"] is None
    assert report_zero["overall_summary"]["median_relative_cost_diff_pct"] is None
    assert report_zero["overall_summary"]["defined_relative_cost_diff_count"] == 0

    payload_neg = _make_pair_payload(
        cpsat_overrides={"cost": -10.0, "solver_status": "FEASIBLE", "proof_status": "NONE", "result_class": RESULT_CLASS_FEASIBLE},
        lns_overrides={"cost": -5.0},
    )
    report_neg = analyze_matched_pairs(payload_neg)
    assert report_neg["coverage"]["valid_matched_pair_count"] == 1
    pair_n = report_neg["matched_pairs"][0]
    assert pair_n["cost_delta"] == pytest.approx(5.0)
    assert pair_n["relative_cost_diff"] is None
    assert pair_n["relative_cost_diff_status"] == "UNDEFINED_NEGATIVE_REFERENCE"


@pytest.mark.parametrize(
    "field,bad_value,expected_reason",
    [
        ("cost", float("nan"), "INVALID_COST"),
        ("cost", float("inf"), "INVALID_COST"),
        ("cost", float("-inf"), "INVALID_COST"),
        ("cost", True, "INVALID_COST"),
        ("cost", False, "INVALID_COST"),
        ("cost", None, "INVALID_COST"),
        ("solver_wall_seconds", float("nan"), "INVALID_WALL_SECONDS"),
        ("solver_wall_seconds", float("inf"), "INVALID_WALL_SECONDS"),
        ("solver_wall_seconds", -0.001, "INVALID_WALL_SECONDS"),
        ("solver_wall_seconds", True, "INVALID_WALL_SECONDS"),
    ],
)
def test_non_finite_bool_or_negative_numeric_values_rejected_fail_closed(
    field, bad_value, expected_reason
):
    """NaN, Inf, bool veya negatif süre değerleri fail-closed reddedilmelidir."""
    payload = _make_pair_payload(lns_overrides={field: bad_value})
    report = analyze_matched_pairs(payload)

    assert report["coverage"]["valid_matched_pair_count"] == 0
    assert report["coverage"]["failed_pair_count"] == 1
    assert expected_reason in report["coverage"]["failure_reason_counts"]
    # Çıktıda NaN/Inf sızıntısı olmamalıdır
    json.dumps(report, allow_nan=False)


# ============================================================================
# 5. Validasyon Hatası, FAILED_RESULT/NOT_RUN, Anti-Elevation ve Çelişki Testleri
# ============================================================================

@pytest.mark.parametrize(
    "lns_overrides,expected_reason",
    [
        ({"validation_status": "INVALID"}, "NON_VALID_VALIDATION_STATUS"),
        ({"status_code": 504, "timed_out": True, "is_feasible": False, "validation_status": "TIMEOUT", "result_class": RESULT_CLASS_FAILED}, "FAILED_OR_NOT_RUN_RESULT_CLASS"),
        ({"status_code": None, "is_feasible": False, "validation_status": "NOT_RUN", "solver_status": "NOT_RUN", "result_class": RESULT_CLASS_NOT_RUN}, "FAILED_OR_NOT_RUN_RESULT_CLASS"),
        ({"proof_status": "PROVEN_OPTIMAL"}, "ANTI_ELEVATION_VIOLATION"),
        ({"result_class": RESULT_CLASS_PROVEN_OPTIMAL}, "ANTI_ELEVATION_VIOLATION"),
    ],
)
def test_validation_failure_failed_not_run_and_anti_elevation_rejected(
    lns_overrides, expected_reason
):
    """VALID dışı doğrulama, FAILED_RESULT/NOT_RUN ve LNS anti-elevation reddedilmelidir."""
    payload = _make_pair_payload(lns_overrides=lns_overrides)
    report = analyze_matched_pairs(payload)
    assert report["coverage"]["valid_matched_pair_count"] == 0
    assert report["coverage"]["failed_pair_count"] == 1
    assert expected_reason in report["coverage"]["failure_reason_counts"]


def test_cpsat_invalid_proof_status_and_optimality_contradiction_rejected():
    """CP-SAT OPTIMAL+NONE veya PROVEN_OPTIMAL iken LNS'nin daha düşük maliyeti fail-closed reddedilir."""
    payload_bad_proof = _make_pair_payload(
        cpsat_overrides={"solver_status": "OPTIMAL", "proof_status": "NONE"},
    )
    report_bad = analyze_matched_pairs(payload_bad_proof)
    assert report_bad["coverage"]["valid_matched_pair_count"] == 0
    assert "INVALID_PROOF_OR_STATUS" in report_bad["coverage"]["failure_reason_counts"]

    # CP-SAT PROVEN_OPTIMAL iken LNS'nin daha düşük maliyet bildirmesi matematiksel çelişkidir
    payload_contradiction = _make_pair_payload(
        cpsat_overrides={"cost": 500.0, "solver_status": "OPTIMAL", "proof_status": "PROVEN_OPTIMAL", "result_class": RESULT_CLASS_PROVEN_OPTIMAL},
        lns_overrides={"cost": 450.0},
    )
    report_contra = analyze_matched_pairs(payload_contradiction)
    assert report_contra["coverage"]["valid_matched_pair_count"] == 0
    assert report_contra["coverage"]["failed_pair_count"] == 1
    assert report_contra["coverage"]["failure_reason_counts"]["OPTIMALITY_CONTRADICTION"] == 1


# ============================================================================
# 6. Fake-Evidence-Elevation (Sahte Kanıt Yükseltme) Negatif Testleri
# ============================================================================

@pytest.mark.parametrize(
    "meta_overrides,rec_overrides",
    [
        (
            {
                "is_mock": True,
                "status": "COMPLETED",
                "evidence_class": REAL_NETWORK_EVIDENCE_CLASS,
                "evidence_provenance": "SYNTHETIC_MOCK",
            },
            {"evidence_class": REAL_NETWORK_EVIDENCE_CLASS},
        ),
        (
            {
                "is_mock": False,
                "status": "COMPLETED",
                "evidence_class": REAL_NETWORK_EVIDENCE_CLASS,
                "evidence_provenance": "INJECTED_HTTP_POST_MOCK",
            },
            {"evidence_class": REAL_NETWORK_EVIDENCE_CLASS},
        ),
        (
            {
                "is_mock": False,
                "status": "COMPLETED",
                "evidence_class": REAL_NETWORK_EVIDENCE_CLASS,
                "evidence_provenance": "REAL_UVICORN_HTTP",
            },
            {
                "evidence_class": "SYNTHETIC_MOCK_EVIDENCE",
                "primary_measurement_client": "Real Uvicorn HTTP (127.0.0.1)",
                "http_latency_source": "urllib",
                "solver_time_source": "subprocess",
                "memory_source": "RLIMIT_AS 512 MiB",
                "testclient_latency_ms": "NOT_RUN",
            },
        ),
        (
            {
                "is_mock": False,
                "status": "COMPLETED",
                "evidence_class": REAL_NETWORK_EVIDENCE_CLASS,
                "evidence_provenance": "REAL_UVICORN_HTTP",
            },
            {
                "evidence_class": REAL_NETWORK_EVIDENCE_CLASS,
                "primary_measurement_client": "Real Uvicorn HTTP (127.0.0.1)",
                "http_latency_source": "urllib",
                "solver_time_source": "subprocess",
                "memory_source": "RLIMIT_AS 512 MiB",
                "testclient_latency_ms": 42.5,
            },
        ),
    ],
)
def test_fake_evidence_elevation_downgraded_to_synthetic_only(meta_overrides, rec_overrides):
    """
    Sahte kanıt yükseltme girişimleri asla REAL_NETWORK_EVIDENCE görünemez;
    her yerde SYNTHETIC_ONLY olarak etiketlenir ve ihlal kaydedilir.
    """
    payload = _make_pair_payload(
        cpsat_overrides=rec_overrides,
        lns_overrides=rec_overrides,
        metadata_overrides=meta_overrides,
    )
    report = analyze_matched_pairs(payload)

    assert report["evidence_origin"] == EVIDENCE_ORIGIN_SYNTHETIC_ONLY
    assert report["evidence_origin"] != REAL_NETWORK_EVIDENCE_CLASS
    assert report["provenance"]["evidence_origin"] == EVIDENCE_ORIGIN_SYNTHETIC_ONLY
    assert report["provenance"]["fake_evidence_elevation_detected"] is True
    assert report["provenance"]["real_network_evidence_present"] is False
    assert len(report["provenance"]["provenance_violations"]) >= 1
    assert report["scientific_claims_guard"]["real_performance_inference_allowed"] is False
    for pair in report["matched_pairs"]:
        assert pair["evidence_origin"] == EVIDENCE_ORIGIN_SYNTHETIC_ONLY
    for stratum in report["strata_summary"]:
        assert stratum["evidence_origin"] == EVIDENCE_ORIGIN_SYNTHETIC_ONLY


def test_unknown_provenance_fails_closed_without_real_inference():
    """Kanıt kökeni eksik/belirsiz girdi asla REAL_NETWORK_EVIDENCE sayılmamalıdır."""
    payload = _make_pair_payload(
        cpsat_overrides={
            "evidence_class": "UNKNOWN",
            "primary_measurement_client": "unknown",
            "http_latency_source": "unknown",
            "solver_time_source": "unknown",
            "memory_source": "unknown",
            "testclient_latency_ms": "NOT_RUN",
        },
        lns_overrides={
            "evidence_class": "UNKNOWN",
            "primary_measurement_client": "unknown",
            "http_latency_source": "unknown",
            "solver_time_source": "unknown",
            "memory_source": "unknown",
            "testclient_latency_ms": "NOT_RUN",
        },
        metadata_overrides={
            "is_mock": None,
            "status": "UNKNOWN",
            "evidence_class": "UNKNOWN",
            "evidence_provenance": "UNKNOWN",
        },
    )
    report = analyze_matched_pairs(payload)
    assert report["evidence_origin"] == EVIDENCE_ORIGIN_UNKNOWN
    assert report["provenance"]["real_network_evidence_present"] is False
    assert report["scientific_claims_guard"]["real_performance_inference_allowed"] is False


# ============================================================================
# 7. JSON Dizesi Girdisi ve Hatalı Üst Düzey Girdi Testleri
# ============================================================================

def test_json_string_input_supported_in_memory():
    """Önceden bellekte bulunan JSON dizesi dosya I/O olmadan doğrudan analiz edilebilmelidir."""
    payload = _make_pair_payload()
    raw_json = json.dumps(payload)
    report = analyze_matched_pairs(raw_json)
    assert report["coverage"]["valid_matched_pair_count"] == 1
    assert report["evidence_origin"] == EVIDENCE_ORIGIN_SYNTHETIC_ONLY
    assert report["matched_pairs"][0]["cost_delta"] == pytest.approx(25.0)


def test_invalid_top_level_inputs_fail_closed():
    """Dict/JSON dışı veya records listesi olmayan girdiler fail-closed hata vermelidir."""
    with pytest.raises(TypeError):
        analyze_matched_pairs(12345)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        analyze_matched_pairs("[1, 2, 3]")
    with pytest.raises(ValueError):
        analyze_matched_pairs({"metadata": {}, "records": "not-a-list"})


# ============================================================================
# 8. P6S3B-01 / P6S3B-02 / P6S3B-03 Ağsız Negatif Testler
# ============================================================================

def _declared_real_record_overrides() -> Dict[str, Any]:
    """Gerçek ağ beyanı içeren (ancak bağımsız doğrulanmamış) sentetik kayıt alanları."""
    return {
        "evidence_class": REAL_NETWORK_EVIDENCE_CLASS,
        "primary_measurement_client": "Real Uvicorn HTTP (127.0.0.1)",
        "http_latency_source": "urllib",
        "solver_time_source": "subprocess",
        "memory_source": "RLIMIT_AS 512 MiB",
        "real_uvicorn_latency_ms": 48.0,
        "testclient_latency_ms": "NOT_RUN",
    }


def _declared_real_metadata_overrides() -> Dict[str, Any]:
    """Gerçek ağ beyanı içeren (ancak bağımsız doğrulanmamış) sentetik metaveri alanları."""
    return {
        "is_mock": False,
        "status": "COMPLETED",
        "evidence_class": REAL_NETWORK_EVIDENCE_CLASS,
        "evidence_provenance": "REAL_UVICORN_HTTP",
    }


def test_declared_real_network_single_pair_never_allows_definitive_performance_inference():
    """
    P6S3B-01 & P6S3B-03: Gerçek ağ metaveri beyanı + eksiksiz tek çift dahi
    kesin performans çıkarımı izni veremez; REAL_NETWORK_EVIDENCE etiketi
    DECLARED_UNVERIFIED olarak raporlanır ve bağımsız doğrulama sayılmaz.
    """
    rec_ovr = _declared_real_record_overrides()
    payload = _make_pair_payload(
        cpsat_overrides=rec_ovr,
        lns_overrides=rec_ovr,
        metadata_overrides=_declared_real_metadata_overrides(),
    )

    report = analyze_matched_pairs(payload)
    assert report["coverage"]["valid_matched_pair_count"] == 1
    assert report["coverage"]["failed_pair_count"] == 0
    assert report["coverage"]["incomplete_pair_count"] == 0

    # Ham köken gözlemi ayrı raporlanır, bağımsız doğrulama veya çıkarım izni değildir
    assert report["evidence_origin"] == EVIDENCE_ORIGIN_REAL_NETWORK
    assert report["evidence_origin_verification_status"] == PROVENANCE_VERIFICATION_DECLARED_UNVERIFIED
    prov = report["provenance"]
    assert prov["evidence_origin"] == EVIDENCE_ORIGIN_REAL_NETWORK
    assert prov["evidence_origin_verification_status"] == PROVENANCE_VERIFICATION_DECLARED_UNVERIFIED
    assert prov["independent_external_verification"] is False
    assert prov["declared_real_network_metadata_present"] is True
    assert prov["real_network_evidence_present"] is False
    assert "DECLARED_UNVERIFIED" in prov["provenance_verification_note"]

    # Kesin performans üstünlüğü / gerçek çıkarım koşulsuz False
    guard = report["scientific_claims_guard"]
    assert guard["analysis_scope"] == "DESCRIPTIVE_SUMMARY_ONLY"
    assert guard["real_performance_inference_allowed"] is False
    assert guard["definitive_performance_conclusion_allowed"] is False
    assert guard["performance_superiority_inference_allowed"] is False
    assert guard["evidence_origin_independent_verification"] is False
    assert guard["evidence_origin_verification_status"] == PROVENANCE_VERIFICATION_DECLARED_UNVERIFIED
    obs = guard["raw_provenance_observation"]
    assert obs["evidence_origin"] == EVIDENCE_ORIGIN_REAL_NETWORK
    assert obs["declared_real_network_metadata_present"] is True
    assert obs["all_observed_pairs_valid_without_exclusion"] is True
    assert obs["verification_status"] == PROVENANCE_VERIFICATION_DECLARED_UNVERIFIED


def test_declared_real_network_54_pairs_never_allows_definitive_performance_inference():
    """
    P6S3B-01 & P6S3B-03: Gerçek ağ metaveri beyanına sahip eksiksiz 54 çift dahi
    istatistiksel anlamlılık, genelleme veya kesin performans çıkarımı izni veremez.
    """
    payload = copy.deepcopy(run_108_benchmark(mock=True))
    payload["metadata"].update(_declared_real_metadata_overrides())
    rec_ovr = _declared_real_record_overrides()
    for rec in payload["records"]:
        rec.update(rec_ovr)

    report = analyze_matched_pairs(payload)
    assert report["coverage"]["valid_matched_pair_count"] == 54
    assert report["coverage"]["failed_pair_count"] == 0
    assert report["coverage"]["incomplete_pair_count"] == 0

    assert report["evidence_origin"] == EVIDENCE_ORIGIN_REAL_NETWORK
    assert report["evidence_origin_verification_status"] == PROVENANCE_VERIFICATION_DECLARED_UNVERIFIED
    assert report["provenance"]["independent_external_verification"] is False
    assert report["provenance"]["declared_real_network_metadata_present"] is True
    assert report["provenance"]["real_network_evidence_present"] is False

    guard = report["scientific_claims_guard"]
    assert guard["real_performance_inference_allowed"] is False
    assert guard["definitive_performance_conclusion_allowed"] is False
    assert guard["performance_superiority_inference_allowed"] is False
    assert guard["statistical_significance_claimed"] is False
    assert guard["proven_speedup_claimed"] is False
    assert guard["general_optimality_claimed"] is False
    assert guard["evidence_origin_independent_verification"] is False


def test_instance_metadata_mismatch_between_records_fails_closed_without_stratum_assignment():
    """
    P6S3B-02: Aynı (problem_id, instance_sha256, solver_seed) anahtarına sahip CP-SAT ve LNS
    kayıtları farklı n_tasks/difficulty_profile taşıyorsa INSTANCE_METADATA_MISMATCH ile FAIL
    sayılmalı ve hiçbir katmana yanlış atama yapılmamalıdır.
    """
    payload = _make_pair_payload(
        cpsat_overrides={"n_tasks": 20, "difficulty_profile": "balanced", "instance_seed": 101},
        lns_overrides={"n_tasks": 60, "difficulty_profile": "tight_constrained", "instance_seed": 101},
    )

    report = analyze_matched_pairs(payload)
    cov = report["coverage"]
    assert cov["valid_matched_pair_count"] == 0
    assert cov["failed_pair_count"] == 1
    assert cov["incomplete_pair_count"] == 0
    assert cov["failure_reason_counts"]["INSTANCE_METADATA_MISMATCH"] == 1
    assert report["matched_pairs"] == []
    assert report["strata_summary"] == []

    failed_entry = report["excluded_or_failed_pairs"][0]
    assert failed_entry["pair_status"] == "FAILED"
    assert "INSTANCE_METADATA_MISMATCH" in failed_entry["reasons"]
    assert failed_entry["n_tasks"] is None
    assert failed_entry["difficulty_profile"] is None
    assert failed_entry["instance_seed"] is None
    assert failed_entry["stratum_assigned"] is False
    assert set(failed_entry["metadata_mismatch_details"]["mismatched_fields"]) == {
        "difficulty_profile",
        "n_tasks",
    }


def test_instance_metadata_mismatch_against_metadata_instances_fails_closed():
    """
    P6S3B-02: İki çözücü kaydı kendi içinde aynı olsa bile metadata.instances[problem_id]
    ile çelişiyorsa INSTANCE_METADATA_MISMATCH ile FAIL sayılır ve katmana atanmaz.
    """
    payload = _make_pair_payload(
        cpsat_overrides={"n_tasks": 60, "difficulty_profile": "tight_constrained", "instance_seed": 101},
        lns_overrides={"n_tasks": 60, "difficulty_profile": "tight_constrained", "instance_seed": 101},
    )

    report = analyze_matched_pairs(payload)
    cov = report["coverage"]
    assert cov["valid_matched_pair_count"] == 0
    assert cov["failed_pair_count"] == 1
    assert cov["failure_reason_counts"]["INSTANCE_METADATA_MISMATCH"] == 1
    assert report["strata_summary"] == []
    assert report["excluded_or_failed_pairs"][0]["stratum_assigned"] is False


def test_instance_seed_mismatch_fails_closed_without_stratum_assignment():
    """
    P6S3B-02: Ölçek ve profil aynı olsa bile instance_seed uyuşmazlığı
    INSTANCE_METADATA_MISMATCH ile FAIL sayılmalı ve katmana atanmamalıdır.
    """
    payload = _make_pair_payload(
        cpsat_overrides={"instance_seed": 101},
        lns_overrides={"instance_seed": 202},
    )

    report = analyze_matched_pairs(payload)
    cov = report["coverage"]
    assert cov["valid_matched_pair_count"] == 0
    assert cov["failed_pair_count"] == 1
    assert cov["failure_reason_counts"]["INSTANCE_METADATA_MISMATCH"] == 1
    assert report["strata_summary"] == []
    failed_entry = report["excluded_or_failed_pairs"][0]
    assert failed_entry["stratum_assigned"] is False
    assert failed_entry["metadata_mismatch_details"]["mismatched_fields"] == ["instance_seed"]


def test_instance_metadata_mismatch_does_not_pollute_valid_strata():
    """
    P6S3B-02: Geçerli bir çiftin yanında uyuşmaz bir çift bulunduğunda, uyuşmaz çiftin
    kayıtları ne geçerli (20, balanced) katmanına ne de sahte (60, tight_constrained)
    katmanına eklenmelidir.
    """
    payload = _make_pair_payload(
        metadata_overrides={"solver_seeds": [42, 52]},
    )
    bad_cpsat = copy.deepcopy(payload["records"][0])
    bad_cpsat["solver_seed"] = 52
    bad_lns = copy.deepcopy(payload["records"][1])
    bad_lns["solver_seed"] = 52
    bad_lns["n_tasks"] = 60
    bad_lns["difficulty_profile"] = "tight_constrained"
    payload["records"].extend([bad_cpsat, bad_lns])

    report = analyze_matched_pairs(payload)
    cov = report["coverage"]
    assert cov["valid_matched_pair_count"] == 1
    assert cov["failed_pair_count"] == 1
    assert cov["failure_reason_counts"]["INSTANCE_METADATA_MISMATCH"] == 1

    # Yalnızca (20, balanced) katmanı bulunmalı ve yalnızca geçerli çiftin 2 kaydını içermelidir
    assert len(report["strata_summary"]) == 1
    stratum = report["strata_summary"][0]
    assert stratum["n_tasks"] == 20
    assert stratum["difficulty_profile"] == "balanced"
    assert stratum["record_count"] == 2
    assert stratum["observed_pair_count"] == 1
    assert stratum["valid_pair_count"] == 1
    assert stratum["failed_pair_count"] == 0
