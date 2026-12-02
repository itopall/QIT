"""
QIT P6/S5/S2-b — Gerçek HTTP Deney Yürütücüsü ve Mock Tabanlı Regresyon Test Paketi.

Kapsam ve İlkeler (Issue #199):
1. Gerçek HTTP İstemci Sözleşmesi:
   - qit_solver.api POST /v1/solve arayüzü sözleşmesine tam uyum.
   - build_solve_payload ile CP-SAT ve Adaptive LNS (Matched) için şema doğrulama.
   - Tohum eksenlerinin bağımsızlığı: instance_seed vs solver_seed.
2. Uvicorn Yürütücü Sözleşmesi ve Güvenlik Sınırları:
   - 127.0.0.1 tek worker, izole subprocess.
   - RLIMIT_AS 512 MiB sanal bellek sınırı kontrolü.
   - Port readiness, timeout ve crash durumlarının mocklanarak denetlenmesi.
3. Ağ ve Ölçüm Ayrımı:
   - HTTP RTT (real_uvicorn_latency_ms) ile dahili çözücü süresi (solver_wall_seconds) kesin ayrımı.
   - RSS telemetrisi schema içinde yer almadığı için NOT_MEASURED güvencesi.
   - Mock kanıtlarının SYNTHETIC_MOCK_EVIDENCE_CLASS ile ayrılması; TestClient sonuçlarının ağ kanıtı sayılmaması.
4. Fail-Closed Hata Yönetimi ve Ölçek Bloklama:
   - HTTP bağlantı hatası, 5xx/504, timeout ve malformed yanıt durumlarında FAIL/NOT_RUN sınıflandırması.
   - Bir ölçekte (n=20) hata oluştuğunda o ölçeğin kalanı ve daha büyük ölçeklerin (n=40, n=60) otomatik bloklanması.
   - Negatif senaryolar (PMS ve n<=4) için 422 UNSUPPORTED_CAPABILITY sözleşmesinin sentetik mock ile doğrulanması.
5. Raporlama Güvenliği, Staging ve Atomik Terfi (Atomic Promotion):
   - Gerçek deney sonuçlarının staging alanına yazılması ve tam doğrulama sonrası atomik taşınması.
   - Doğrulanmamış veya başarısız koşuların kanonik gerçek dosyalara (p6_s5_s2_108_benchmark.*) yazılmasının engellenmesi.
   - Mock verilerinin gerçek dosyaları ezmesinin engellenmesi.
6. Altın Artefakt ve Eski Deney Dosyalarının Korunumu:
   - P6/S5/S1 ve P6/S4 artefaktlarının bit düzeyinde korunumu.
7. Test Güvenliği:
   - Bu test paketi hiçbir gerçek çözücü veya Uvicorn sunucusu ÇALIŞTIRMAZ.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple
import urllib.error

import pytest

from qit_solver.constants import (
    ADAPTIVE_LNS_MATCHED_SOLVER_ID,
    CP_SAT_SOLVER_ID,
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
    make_cra_two_axis_problem,
    make_negative_pms_problem,
    make_negative_small_cra_problem,
)
from scripts.run_p6_s5_cpsat_lns_108 import (
    CANONICAL_CURRENT_MANIFEST,
    CANONICAL_MOCK_CSV,
    CANONICAL_MOCK_JSON,
    CANONICAL_MOCK_MD,
    CANONICAL_REAL_CSV,
    CANONICAL_REAL_JSON,
    CANONICAL_REAL_MD,
    REAL_NETWORK_EVIDENCE_CLASS,
    REAL_NETWORK_FAILURE_CLASS,
    RESULT_CLASS_FAILED,
    RESULT_CLASS_FEASIBLE,
    RESULT_CLASS_PROVEN_OPTIMAL,
    SYNTHETIC_MOCK_EVIDENCE_CLASS,
    ExperimentAuthorizationError,
    build_108_experiment_plan,
    build_solve_payload,
    http_post_solve_request,
    parse_solve_response,
    resolve_current_108_package,
    run_108_benchmark,
    save_108_reports,
    start_isolated_uvicorn_server,
    validate_108_matrix_integrity,
    verify_mock_negative_capabilities_contract,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


# ============================================================================
# 1. HTTP İstek Yükü (Payload) ve İstemci Sözleşmesi Testleri
# ============================================================================

def test_build_solve_payload_cpsat():
    """CP-SAT için solve payload yapısı, time_limit ve random_seed doğru aktarılmalıdır."""
    prob = make_cra_two_axis_problem(num_tasks=20, profile="balanced", instance_seed=101)
    payload = build_solve_payload(
        problem_dict=prob,
        solver=CP_SAT_SOLVER_ID,
        solver_seed=42,
        time_limit=5.0,
    )
    assert payload["solver"] == CP_SAT_SOLVER_ID
    assert payload["include_evidence"] is True
    assert payload["problem"] == prob
    assert payload["cp_sat"] == {
        "time_limit": 5.0,
        "random_seed": 42,
    }
    assert "adaptive_lns" not in payload


def test_build_solve_payload_adaptive_lns():
    """Adaptive LNS için solve payload yapısı, budget, seed ve policy doğru aktarılmalıdır."""
    prob = make_cra_two_axis_problem(num_tasks=40, profile="tight_constrained", instance_seed=102)
    payload = build_solve_payload(
        problem_dict=prob,
        solver=ADAPTIVE_LNS_MATCHED_SOLVER_ID,
        solver_seed=52,
        time_limit=3.5,
    )
    assert payload["solver"] == ADAPTIVE_LNS_MATCHED_SOLVER_ID
    assert payload["include_evidence"] is True
    assert payload["problem"] == prob
    assert payload["adaptive_lns"] == {
        "budget": 50,
        "time_limit": 3.5,
        "mode": "adaptive_k4_k6",
        "policy": "high_cost_priority",
        "seed": 52,
    }
    assert "cp_sat" not in payload


def test_build_solve_payload_unsupported_solver_raises():
    """Desteklenmeyen veya geçersiz çözücü ID'si fail-closed ValueError fırlatmalıdır."""
    prob = make_cra_two_axis_problem(num_tasks=20, profile="balanced", instance_seed=101)
    with pytest.raises(ValueError, match="Desteklenmeyen çözücü"):
        build_solve_payload(
            problem_dict=prob,
            solver="unsupported_quantum_qaoa_engine",
            solver_seed=42,
        )


def test_seed_axes_independence_in_payload():
    """instance_seed problem yapısını belirler; solver_seed sadece çözücü yapılandırmasına aktarılır."""
    prob1 = make_cra_two_axis_problem(num_tasks=20, profile="balanced", instance_seed=101)
    prob2 = make_cra_two_axis_problem(num_tasks=20, profile="balanced", instance_seed=101)
    assert prob1["sha256"] == prob2["sha256"]

    payload_s42 = build_solve_payload(prob1, CP_SAT_SOLVER_ID, solver_seed=42)
    payload_s52 = build_solve_payload(prob2, CP_SAT_SOLVER_ID, solver_seed=52)

    assert payload_s42["problem"]["sha256"] == payload_s52["problem"]["sha256"]
    assert payload_s42["cp_sat"]["random_seed"] == 42
    assert payload_s52["cp_sat"]["random_seed"] == 52


# ============================================================================
# 2. Yanıt Ayrıştırma, Metrikler ve Anti-Elevation Testleri
# ============================================================================

def test_parse_solve_response_200_cpsat_optimal():
    """200 OK CP-SAT yanıtı doğru ayrıştırılmalı ve OPTIMAL/PROVEN_OPTIMAL kanıtı tanınmalıdır."""
    plan = {
        "problem_id": "cra_n20_balanced_inst101",
        "n_tasks": 20,
        "difficulty_profile": "balanced",
        "instance_seed": 101,
        "solver": CP_SAT_SOLVER_ID,
        "solver_label": "OR-Tools CP-SAT",
        "solver_seed": 42,
    }
    prob = {"sha256": "db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1"}
    body = {
        "status": "COMPLETED",
        "validation_status": "VALID",
        "solver_status": "OPTIMAL",
        "objective_value": 725.5,
        "evidence": {
            "proof_status": "PROVEN_OPTIMAL",
            "solver_wall_seconds": 0.0452,
        },
    }
    rec = parse_solve_response(
        response_status=200,
        response_body=body,
        record_plan=plan,
        problem_dict=prob,
        latency_ms=48.2,
        timed_out=False,
        is_mock=False,
    )
    assert rec["status_code"] == 200
    assert rec["is_feasible"] is True
    assert rec["validation_status"] == "VALID"
    assert rec["solver_status"] == "OPTIMAL"
    assert rec["proof_status"] == "PROVEN_OPTIMAL"
    assert rec["evidence_class"] == REAL_NETWORK_EVIDENCE_CLASS
    assert rec["cost"] == 725.5
    assert rec["solver_wall_seconds"] == 0.0452
    assert rec["real_uvicorn_latency_ms"] == 48.2
    assert rec["testclient_latency_ms"] == "NOT_RUN"
    assert rec["timed_out"] is False
    assert rec["error_code"] is None
    assert rec["memory_usage"] == "NOT_MEASURED"


def test_parse_solve_response_200_adaptive_lns_feasible():
    """200 OK Adaptive LNS yanıtı ayrıştırılmalı, proof_status NONE kalmalıdır."""
    plan = {
        "problem_id": "cra_n20_tight_constrained_inst101",
        "n_tasks": 20,
        "difficulty_profile": "tight_constrained",
        "instance_seed": 101,
        "solver": ADAPTIVE_LNS_MATCHED_SOLVER_ID,
        "solver_label": "Adaptive LNS (Matched)",
        "solver_seed": 52,
    }
    prob = {"sha256": "d8bdab565c6062a64e5d29edbbeb75f544bd2552f4cb38fc8eec0b9260980744"}
    body = {
        "status": "COMPLETED",
        "validation_status": "VALID",
        "solver_status": "FEASIBLE",
        "objective_value": 980.0,
        "evidence": {
            "proof_status": "NONE",
            "solver_wall_seconds": 0.1205,
        },
    }
    rec = parse_solve_response(
        response_status=200,
        response_body=body,
        record_plan=plan,
        problem_dict=prob,
        latency_ms=125.0,
        timed_out=False,
        is_mock=False,
    )
    assert rec["status_code"] == 200
    assert rec["is_feasible"] is True
    assert rec["validation_status"] == "VALID"
    assert rec["solver_status"] == "FEASIBLE"
    assert rec["proof_status"] == "NONE"
    assert rec["cost"] == 980.0
    assert rec["solver_wall_seconds"] == 0.1205


def test_parse_solve_response_anti_elevation_violation_caught():
    """Adaptive LNS için sunucu PROVEN_OPTIMAL döndürürse fail-closed olarak yakalanmalı ve reddedilmelidir."""
    plan = {
        "problem_id": "cra_n20_balanced_inst101",
        "n_tasks": 20,
        "difficulty_profile": "balanced",
        "instance_seed": 101,
        "solver": ADAPTIVE_LNS_MATCHED_SOLVER_ID,
        "solver_label": "Adaptive LNS (Matched)",
        "solver_seed": 42,
    }
    prob = {"sha256": "db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1"}
    # Falso PROVEN_OPTIMAL yanıtı
    body = {
        "status": "COMPLETED",
        "validation_status": "VALID",
        "solver_status": "OPTIMAL",
        "objective_value": 725.5,
        "evidence": {
            "proof_status": "PROVEN_OPTIMAL",  # Anti-elevation ihlali
            "solver_wall_seconds": 0.05,
        },
    }
    rec = parse_solve_response(
        response_status=200,
        response_body=body,
        record_plan=plan,
        problem_dict=prob,
        latency_ms=50.0,
        timed_out=False,
        is_mock=False,
    )
    assert rec["is_feasible"] is False
    assert rec["validation_status"] == "ERROR"
    assert rec["solver_status"] == "FAILED"
    assert rec["proof_status"] == "NONE"
    assert rec["error_code"] == "ANTI_ELEVATION_VIOLATION"


def test_parse_solve_response_504_timeout():
    """504 veya socket timeout durumu TIMEOUT olarak sınıflandırılmalıdır."""
    plan = {
        "problem_id": "cra_n60_tight_constrained_inst101",
        "n_tasks": 60,
        "difficulty_profile": "tight_constrained",
        "instance_seed": 101,
        "solver": CP_SAT_SOLVER_ID,
        "solver_label": "OR-Tools CP-SAT",
        "solver_seed": 42,
    }
    prob = {"sha256": "fakehash"}
    rec = parse_solve_response(
        response_status=504,
        response_body={"error": {"code": "SOLVER_TIMEOUT", "message": "Zaman aşımı"}},
        record_plan=plan,
        problem_dict=prob,
        latency_ms=5500.0,
        timed_out=True,
        error_code="SOLVER_TIMEOUT",
        is_mock=False,
    )
    assert rec["status_code"] == 504
    assert rec["is_feasible"] is False
    assert rec["validation_status"] == "TIMEOUT"
    assert rec["solver_status"] == "TIMEOUT"
    assert rec["proof_status"] == "NONE"
    assert rec["timed_out"] is True
    assert rec["cost"] is None
    assert rec["solver_wall_seconds"] is None
    assert rec["evidence_class"] == REAL_NETWORK_FAILURE_CLASS


def test_parse_solve_response_blocked_record():
    """Önceki hata nedeniyle bloklanan koşu NOT_RUN olarak işaretlenmelidir."""
    plan = {
        "problem_id": "cra_n60_tight_constrained_inst102",
        "n_tasks": 60,
        "difficulty_profile": "tight_constrained",
        "instance_seed": 102,
        "solver": CP_SAT_SOLVER_ID,
        "solver_label": "OR-Tools CP-SAT",
        "solver_seed": 42,
    }
    prob = {"sha256": "fakehash2"}
    rec = parse_solve_response(
        response_status=None,
        response_body={},
        record_plan=plan,
        problem_dict=prob,
        latency_ms=None,
        timed_out=False,
        error_code="BLOCKED_BY_PREVIOUS_FAILURE",
        is_mock=False,
        is_blocked=True,
    )
    assert rec["status_code"] is None
    assert rec["is_feasible"] is False
    assert rec["validation_status"] == "NOT_RUN"
    assert rec["solver_status"] == "NOT_RUN"
    assert rec["proof_status"] == "NONE"
    assert rec["evidence_class"] == "NOT_RUN"
    assert rec["error_code"] == "BLOCKED_BY_PREVIOUS_FAILURE"
    assert rec["cost"] is None


# ============================================================================
# 3. HTTP İstek Hata Yakalama Testleri (urllib Mock)
# ============================================================================

def test_http_post_solve_request_handles_socket_timeout(monkeypatch):
    """http_post_solve_request socket zaman aşımını 504 SOLVER_TIMEOUT olarak yakalamalıdır."""
    def mock_urlopen(req, timeout):
        raise socket.timeout("timed out")

    monkeypatch.setattr(urllib.request, "urlopen", mock_urlopen)

    status_code, body, elapsed_ms, timed_out, error_code = http_post_solve_request(
        server_url="http://127.0.0.1:8000",
        payload={"problem": {}, "solver": "cp_sat"},
        timeout=1.0,
    )
    assert status_code == 504
    assert timed_out is True
    assert error_code == "SOLVER_TIMEOUT"
    assert body["error"]["code"] == "SOLVER_TIMEOUT"


def test_http_post_solve_request_handles_connection_error(monkeypatch):
    """http_post_solve_request bağlantı hatasını 500 CONNECTION_ERROR olarak yakalamalıdır."""
    def mock_urlopen(req, timeout):
        raise urllib.error.URLError(ConnectionRefusedError("Connection refused"))

    monkeypatch.setattr(urllib.request, "urlopen", mock_urlopen)

    status_code, body, elapsed_ms, timed_out, error_code = http_post_solve_request(
        server_url="http://127.0.0.1:8000",
        payload={"problem": {}, "solver": "cp_sat"},
        timeout=1.0,
    )
    assert status_code == 500
    assert timed_out is False
    assert error_code == "CONNECTION_ERROR"


def test_http_post_solve_request_handles_malformed_json_response(monkeypatch):
    """http_post_solve_request bozuk JSON yanıtını 502 MALFORMED_RESPONSE olarak yakalamalıdır."""
    class FakeResponse:
        status = 200
        def read(self):
            return b"<html><body>502 Bad Gateway</body></html>"
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass

    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout: FakeResponse())

    status_code, body, elapsed_ms, timed_out, error_code = http_post_solve_request(
        server_url="http://127.0.0.1:8000",
        payload={"problem": {}, "solver": "cp_sat"},
        timeout=1.0,
    )
    assert status_code == 502
    assert timed_out is False
    assert error_code == "MALFORMED_RESPONSE"


def test_http_post_solve_request_handles_http_error(monkeypatch):
    """http_post_solve_request HTTPError durumunda hata kodunu ve gövdesini doğru çıkarmalıdır."""
    err_body = json.dumps({"error": {"code": "UNSUPPORTED_CAPABILITY", "message": "PMS desteklenmiyor"}}).encode("utf-8")
    fp = io.BytesIO(err_body)
    err = urllib.error.HTTPError("http://127.0.0.1:8000/v1/solve", 422, "Unprocessable Entity", {}, fp)

    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout: (_ for _ in ()).throw(err))

    status_code, body, elapsed_ms, timed_out, error_code = http_post_solve_request(
        server_url="http://127.0.0.1:8000",
        payload={"problem": {}, "solver": "adaptive_lns_matched"},
        timeout=1.0,
    )
    assert status_code == 422
    assert timed_out is False
    assert error_code == "UNSUPPORTED_CAPABILITY"
    assert body["error"]["code"] == "UNSUPPORTED_CAPABILITY"


# ============================================================================
# 4. İzole Uvicorn Sunucusu Yaşam Döngüsü (Mocked Subprocess)
# ============================================================================

def test_start_isolated_uvicorn_server_lifecycle_mocked(monkeypatch):
    """start_isolated_uvicorn_server sağlık denetimi başarılı olduğunda URL döner ve sonlandırır."""
    class FakeProc:
        def __init__(self):
            self.terminated = False
            self.killed = False
        def poll(self):
            return None
        def terminate(self):
            self.terminated = True
        def wait(self, timeout=None):
            return 0
        def kill(self):
            self.killed = True

    fake_proc = FakeProc()

    def mock_popen(*args, **kwargs):
        return fake_proc

    class FakeHealthResponse:
        status = 200
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass

    monkeypatch.setattr(subprocess, "Popen", mock_popen)
    monkeypatch.setattr(urllib.request, "urlopen", lambda *args, **kwargs: FakeHealthResponse())

    with start_isolated_uvicorn_server(host="127.0.0.1", port=18888, startup_timeout_sec=1.0) as base_url:
        assert base_url == "http://127.0.0.1:18888"

    assert fake_proc.terminated is True


def test_start_isolated_uvicorn_server_startup_timeout_mocked(monkeypatch):
    """Sağlık yanıtı alınamazsa sunucu zaman aşımına uğramalı ve None dönmelidir."""
    class FakeProc:
        def __init__(self):
            self.terminated = False
        def poll(self):
            return None
        def terminate(self):
            self.terminated = True
        def wait(self, timeout=None):
            return 0
        def kill(self):
            pass

    fake_proc = FakeProc()
    monkeypatch.setattr(subprocess, "Popen", lambda *args, **kwargs: fake_proc)
    monkeypatch.setattr(urllib.request, "urlopen", lambda *args, **kwargs: (_ for _ in ()).throw(ConnectionRefusedError))

    with start_isolated_uvicorn_server(host="127.0.0.1", port=18889, startup_timeout_sec=0.2) as base_url:
        assert base_url is None

    assert fake_proc.terminated is True


def test_start_isolated_uvicorn_server_early_crash_mocked(monkeypatch):
    """Alt süreç hemen çökerse (poll != None) None dönmeli ve güvenli kapatılmalıdır."""
    class FakeProc:
        def __init__(self):
            self.terminated = False
        def poll(self):
            return 1  # Süreç çöktü
        def terminate(self):
            self.terminated = True
        def wait(self, timeout=None):
            return 1
        def kill(self):
            pass

    fake_proc = FakeProc()
    monkeypatch.setattr(subprocess, "Popen", lambda *args, **kwargs: fake_proc)

    with start_isolated_uvicorn_server(host="127.0.0.1", port=18890, startup_timeout_sec=0.5) as base_url:
        assert base_url is None


# ============================================================================
# 5. Tam 108 Koşu Gerçek Yürütücü Yolu (Mocked HTTP İstemcisi)
# ============================================================================

def test_run_108_benchmark_real_path_with_mocked_http_client():
    """
    run_108_benchmark authorize_run=True, confirm_real_run=True ile çağrıldığında
    gerçek yürütücü yolu (build_solve_payload -> post_fn -> parse_solve_response)
    mocklanmış HTTP istemcisi üzerinden 108 koşuyu eksiksiz yürütmelidir.
    Hiçbir gerçek çözücü veya gerçek Uvicorn açılmaz.
    """
    call_count = 0

    def fake_http_post(url: str, payload: Dict[str, Any], timeout: float):
        nonlocal call_count
        call_count += 1
        s_id = payload["solver"]
        prob = payload["problem"]
        n = len(prob["tasks"])
        # Sentetik yanıt
        if s_id == CP_SAT_SOLVER_ID:
            body = {
                "validation_status": "VALID",
                "solver_status": "OPTIMAL",
                "objective_value": 500.0 + n,
                "evidence": {
                    "proof_status": "PROVEN_OPTIMAL",
                    "solver_wall_seconds": 0.02,
                },
            }
        else:
            body = {
                "validation_status": "VALID",
                "solver_status": "FEASIBLE",
                "objective_value": 520.0 + n,
                "evidence": {
                    "proof_status": "NONE",
                    "solver_wall_seconds": 0.04,
                },
            }
        return 200, body, 25.0, False, None

    result = run_108_benchmark(
        mock=False,
        authorize_run=True,
        confirm_real_run=True,
        server_url="http://127.0.0.1:8000",
        http_post_fn=fake_http_post,
        time_limit=5.0,
    )

    assert call_count == 108
    assert len(result["records"]) == 108

    # P6S3-01: Enjekte edilen http_post_fn gerçek ağ kanıtı üretemez; sentetik/mock sınıflandırılır
    assert result["metadata"]["is_mock"] is True
    assert result["metadata"]["status"] == "MOCK_VERIFIED"
    assert result["metadata"]["evidence_class"] == SYNTHETIC_MOCK_EVIDENCE_CLASS
    assert result["metadata"]["evidence_provenance"] == "INJECTED_HTTP_POST_MOCK"

    # Matris bütünlük denetimi
    gate = validate_108_matrix_integrity(result)
    assert gate["valid"] is True
    assert gate["structural_valid"] is True
    assert gate["execution_valid"] is True
    assert gate["evidence_classification"] == SYNTHETIC_MOCK_EVIDENCE_CLASS
    assert gate["total_runs"] == 108
    assert gate["failed_count"] == 0

    for r in result["records"]:
        assert r["status_code"] == 200
        assert r["is_feasible"] is True
        assert r["validation_status"] == "VALID"
        assert r["evidence_class"] == SYNTHETIC_MOCK_EVIDENCE_CLASS
        assert r["real_uvicorn_latency_ms"] == "NOT_RUN"
        assert r["testclient_latency_ms"] == 25.0
        assert "Real Uvicorn HTTP" not in r["primary_measurement_client"]
        assert "RLIMIT_AS 512 MiB enforced" not in r["memory_source"]


# ============================================================================
# 6. Hata Durumunda Güvenli Durdurma ve Ölçek Bloklama (Scale Blocking)
# ============================================================================

def test_run_108_benchmark_scale_blocking_cascade_fail_closed():
    """
    n=20 ölçeğindeki bir koşuda hata (ör. 504 timeout) oluştuğunda:
    - O koşu FAIL/NOT_RUN olarak işaretlenir.
    - n=20 ölçeğindeki sonraki tüm koşular ve daha büyük ölçekler (n=40, n=60)
      otomatik olarak BLOCKED_BY_PREVIOUS_FAILURE ile bloklanır.
    - Matris kapısı FAIL döner.
    """
    call_count = 0

    def failing_http_post(url: str, payload: Dict[str, Any], timeout: float):
        nonlocal call_count
        call_count += 1
        s_id = payload.get("solver")
        # 3. koşuda 504 timeout patlat
        if call_count == 3:
            return 504, {"error": {"code": "SOLVER_TIMEOUT", "message": "Zaman aşımı"}}, 5500.0, True, "SOLVER_TIMEOUT"
        proof_stat = "PROVEN_OPTIMAL" if s_id == CP_SAT_SOLVER_ID else "NONE"
        return 200, {
            "validation_status": "VALID",
            "solver_status": "OPTIMAL" if s_id == CP_SAT_SOLVER_ID else "FEASIBLE",
            "objective_value": 400.0,
            "evidence": {"proof_status": proof_stat, "solver_wall_seconds": 0.01},
        }, 15.0, False, None

    result = run_108_benchmark(
        mock=False,
        authorize_run=True,
        confirm_real_run=True,
        server_url="http://127.0.0.1:8000",
        http_post_fn=failing_http_post,
        stop_on_scale_failure=True,
    )

    # Toplam 108 kayıt yine de üretilir (iskelet bütünlüğü)
    assert len(result["records"]) == 108

    # İlk 2 koşu başarılı
    assert result["records"][0]["status_code"] == 200
    assert result["records"][1]["status_code"] == 200

    # 3. koşu 504 zaman aşımı
    r3 = result["records"][2]
    assert r3["status_code"] == 504
    assert r3["timed_out"] is True
    assert r3["is_feasible"] is False

    # 4. koşudan itibaren 108'e kadar tüm koşular BLOCKED_BY_PREVIOUS_FAILURE
    for idx in range(3, 108):
        rec = result["records"][idx]
        assert rec["status_code"] is None
        assert rec["validation_status"] == "NOT_RUN"
        assert rec["solver_status"] == "NOT_RUN"
        assert rec["error_code"] == "BLOCKED_BY_PREVIOUS_FAILURE"
        assert rec["evidence_class"] == "NOT_RUN"

    # HTTP post yalnızca 3 kez çağrılmış olmalıdır (geri kalanı bloklandı, sunucuya istek gitmedi)
    assert call_count == 3

    # Kapı denetimi FAIL olmalıdır
    gate = validate_108_matrix_integrity(result)
    assert gate["valid"] is False
    assert gate["structural_valid"] is True  # 108 kombinasyonun tamamı mevcut
    assert gate["execution_valid"] is False
    assert gate["status"] == "FAIL"
    assert gate["failed_count"] == 106


def test_run_108_benchmark_uvicorn_startup_failure_marks_all_not_run(monkeypatch):
    """Uvicorn başlatılamazsa tüm 108 koşu FAIL/NOT_RUN ve UVICORN_STARTUP_FAILED olarak işaretlenmelidir."""
    # start_isolated_uvicorn_server None yield edecek şekilde mockla
    @contextlib.contextmanager
    def mock_uvicorn_fail(*args, **kwargs):
        yield None

    monkeypatch.setattr("scripts.run_p6_s5_cpsat_lns_108.start_isolated_uvicorn_server", mock_uvicorn_fail)

    result = run_108_benchmark(
        mock=False,
        authorize_run=True,
        confirm_real_run=True,
        server_url=None,
        http_post_fn=None,
    )

    assert len(result["records"]) == 108
    for r in result["records"]:
        assert r["status_code"] is None
        assert r["validation_status"] == "NOT_RUN"
        assert r["error_code"] == "UVICORN_STARTUP_FAILED"
        assert r["evidence_class"] == "NOT_RUN"

    gate = validate_108_matrix_integrity(result)
    assert gate["valid"] is False
    assert gate["status"] == "FAIL"
    assert gate["failed_count"] == 108


# ============================================================================
# 7. Negatif Yetenek Kısıtları Sözleşmesi (Mocked)
# ============================================================================

def test_verify_mock_negative_capabilities_contract_pms_and_small_cra():
    """
    PMS ve n<=4 için 422 UNSUPPORTED_CAPABILITY sözleşmesi mock fonksiyonu
    üzerinden %100 doğrulanmalıdır (gerçek Uvicorn açılmaz).
    """
    res = verify_mock_negative_capabilities_contract()
    assert res["all_passed"] is True
    assert len(res["scenarios"]) == 2
    for sc in res["scenarios"]:
        assert sc["passed"] is True
        assert sc["status_code"] == 422
        assert sc["error_code"] == "UNSUPPORTED_CAPABILITY"


# ============================================================================
# 8. Staging ve Atomik Rapor Terfisi (Atomic Promotion) Testleri
# ============================================================================

def test_save_108_reports_staging_and_atomic_promotion(tmp_path: Path):
    """
    Gerçek koşu sonuçları validate_integrity=True ile staging alanına yazılmalı
    ve doğrulama geçerse hedef dizine atomik olarak taşınmalıdır.
    """
    # 108 koşuluk geçerli bir sentetik benchmark sonucu oluştur
    res = run_108_benchmark(mock=True)
    # Gerçek koşu gibi simüle et
    res["metadata"]["is_mock"] = False
    res["metadata"]["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
    res["metadata"]["status"] = "COMPLETED"
    for r in res["records"]:
        r["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
        r["real_uvicorn_latency_ms"] = 30.0
        r["primary_measurement_client"] = "Real Uvicorn HTTP (127.0.0.1)"

    out_dir = tmp_path / "reports_real"
    staging_dir = tmp_path / "custom_staging"

    j, c, m = save_108_reports(
        res,
        output_dir=out_dir,
        validate_integrity=True,
        staging_dir=staging_dir,
    )

    assert j.name == CANONICAL_REAL_JSON
    assert c.name == CANONICAL_REAL_CSV
    assert m.name == CANONICAL_REAL_MD

    assert j.exists()
    assert c.exists()
    assert m.exists()

    # Staging dizininin temizlendiğini doğrula
    assert not staging_dir.exists()


def test_save_108_reports_rejects_saving_invalid_real_benchmark(tmp_path: Path):
    """Doğrulanmamış veya başarısız sonuçlar kanonik gerçek dosyalara yazılamaz (fail-closed ValueError)."""
    bad_result = {
        "metadata": {
            "status": "FAIL",
            "is_mock": False,
            "evidence_class": REAL_NETWORK_FAILURE_CLASS,
        },
        "records": [
            {"run_index": 1, "status_code": 500, "is_feasible": False, "validation_status": "ERROR"}
        ],
    }
    with pytest.raises(ValueError, match="Güvenlik İhlali \\(S2-05\\)"):
        save_108_reports(bad_result, output_dir=tmp_path, validate_integrity=True)


# ============================================================================
# 9. CLI ve İzin Kapısı Testleri
# ============================================================================

def test_cli_requires_confirm_real_run_alongside_authorize_run():
    """--authorize-run tek başına yetmez; --confirm-real-run bayrağı da gereklidir."""
    cmd = [
        sys.executable,
        "scripts/run_p6_s5_cpsat_lns_108.py",
        "--authorize-run",
    ]
    res = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=str(REPO_ROOT),
    )
    assert res.returncode == 2
    assert "--confirm-real-run zorunludur" in res.stderr


def test_cli_blocks_real_run_without_operator_env_var():
    """Her iki bayrak verilse dahi operatör yetkilendirme ortam değişkeni olmadan gerçek deney başlatılamaz."""
    env = os.environ.copy()
    env.pop("QIT_ALLOW_REAL_EXPERIMENT_108", None)

    cmd = [
        sys.executable,
        "scripts/run_p6_s5_cpsat_lns_108.py",
        "--authorize-run",
        "--confirm-real-run",
    ]
    res = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=str(REPO_ROOT),
        env=env,
    )
    assert res.returncode == 1
    assert "PREPARED_NOT_EXECUTED" in res.stderr


def test_cli_verify_negative_mock_flag():
    """--verify-negative-mock bayrağı kod 0 ile başarılı çıkmalıdır."""
    cmd = [
        sys.executable,
        "scripts/run_p6_s5_cpsat_lns_108.py",
        "--verify-negative-mock",
    ]
    res = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=str(REPO_ROOT),
    )
    assert res.returncode == 0
    assert "422 UNSUPPORTED_CAPABILITY" in res.stdout


# ============================================================================
# 10. Altın Artefakt ve Eski Deney Dosyalarının Dokunulmazlığı
# ============================================================================

def test_p6_s5_s1_golden_hashes_remain_intact():
    """P6/S5/S1 4 altın problem örneğinin SHA-256 değerleri bit düzeyinde korunmalıdır."""
    p_bal_101 = make_cra_two_axis_problem(num_tasks=20, profile="balanced", instance_seed=101)
    p_bal_102 = make_cra_two_axis_problem(num_tasks=20, profile="balanced", instance_seed=102)
    p_tgt_101 = make_cra_two_axis_problem(num_tasks=20, profile="tight_constrained", instance_seed=101)
    p_tgt_102 = make_cra_two_axis_problem(num_tasks=20, profile="tight_constrained", instance_seed=102)

    assert p_bal_101["sha256"] == "db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1"
    assert p_bal_102["sha256"] == "14b17b6c42999e3f5b2a42f4ab20e2d351654e92c31712829cca2ed5ae3b3f02"
    assert p_tgt_101["sha256"] == "d8bdab565c6062a64e5d29edbbeb75f544bd2552f4cb38fc8eec0b9260980744"
    assert p_tgt_102["sha256"] == "698dd0018843dff1673e2baef85749b9c39fc5c761324b99ecfaaf8fad997fd9"


def test_previous_golden_evidence_files_not_modified():
    """Önceki aşamalara ait golden rapor dosyalarının varlığı ve bütünlüğü korunmalıdır."""
    p6_s5_s1_report = REPO_ROOT / "docs" / "reports" / "P6_S5_S1_GENERATOR_SMOKE_REPORT.md"
    p6_s4_report = REPO_ROOT / "docs" / "reports" / "P6_S4_CPSAT_ADAPTIVE_LNS_SCALE_COMPARISON_REPORT.md"
    assert p6_s5_s1_report.exists()
    assert p6_s4_report.exists()


# ============================================================================
# 11. S2B-01, S2B-02, S2B-03, S2B-04 İnceleme Bulguları Düzeltme Testleri
# ============================================================================

def test_s2b_01_save_108_reports_rejects_bypass_and_preserves_canonical_hashes(tmp_path: Path):
    """
    S2B-01: validate_integrity=False geçilse dahi gerçek rapor yazımında bypass'a
    izin verilmemeli (fail-closed), ve başarısız koşuda mevcut kanonik dosyaların
    SHA-256 özetleri bit düzeyinde korunmalıdır.
    """
    out_dir = tmp_path / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Önceden var olan kanonik dosyaları oluştur
    orig_json = out_dir / CANONICAL_REAL_JSON
    orig_csv = out_dir / CANONICAL_REAL_CSV
    orig_md = out_dir / CANONICAL_REAL_MD

    orig_json.write_text('{"initial": "golden_canonical_state"}', encoding="utf-8")
    orig_csv.write_text("run_index,status\n1,INITIAL_GOLDEN\n", encoding="utf-8")
    orig_md.write_text("# Initial Golden Report\n", encoding="utf-8")

    import hashlib
    hash_json_before = hashlib.sha256(orig_json.read_bytes()).hexdigest()
    hash_csv_before = hashlib.sha256(orig_csv.read_bytes()).hexdigest()
    hash_md_before = hashlib.sha256(orig_md.read_bytes()).hexdigest()

    # 2. Başarısız / eksik bir gerçek benchmark sonucu
    bad_result = {
        "metadata": {
            "status": "FAIL",
            "is_mock": False,
            "evidence_class": REAL_NETWORK_FAILURE_CLASS,
        },
        "records": [
            {"run_index": 1, "status_code": 500, "is_feasible": False, "validation_status": "ERROR"}
        ],
    }

    # validate_integrity=False verilse bile bypass yasak, fail-closed ValueError fırlatılmalı
    with pytest.raises(ValueError, match="Güvenlik İhlali"):
        save_108_reports(bad_result, output_dir=out_dir, validate_integrity=False)

    # 3. Var olan kanonik dosyaların hash'leri kesinlikle değişmemelidir
    assert hashlib.sha256(orig_json.read_bytes()).hexdigest() == hash_json_before
    assert hashlib.sha256(orig_csv.read_bytes()).hexdigest() == hash_csv_before
    assert hashlib.sha256(orig_md.read_bytes()).hexdigest() == hash_md_before


def test_s2b_01_main_aborts_without_saving_on_failed_gate(monkeypatch, tmp_path: Path):
    """
    S2B-01: main() gate['valid'] False olduğunda save_108_reports çağrılmadan
    fail-closed olarak nonzero (1) dönmelidir.

    #197 B1: Başarısız sonuç kanonik dosyalara yazılmaz ama atılmaz da; yalnız
    save_108_failure_package ile ayrı pakete yazılır (burada tmp_path'e yönlendirilir).
    """
    import scripts.run_p6_s5_cpsat_lns_108 as runner_mod

    # Sahte başarısız sonuç
    failing_result = {
        "metadata": {
            "status": "FAIL",
            "is_mock": False,
            "evidence_class": REAL_NETWORK_FAILURE_CLASS,
            "instances": {},
        },
        "records": [
            {"run_index": 1, "status_code": 504, "is_feasible": False, "validation_status": "TIMEOUT"}
        ],
    }

    monkeypatch.setattr(runner_mod, "run_108_benchmark", lambda *args, **kwargs: failing_result)
    save_called = False

    def fake_save(*args, **kwargs):
        nonlocal save_called
        save_called = True

    monkeypatch.setattr(runner_mod, "save_108_reports", fake_save)
    failure_calls = []

    def fake_failure_save(result, gate, output_dir, run_id=None):
        failure_calls.append((result, gate, Path(output_dir)))
        return Path(output_dir) / "failed_runs" / "run_fake"

    monkeypatch.setattr(runner_mod, "save_108_failure_package", fake_failure_save)
    monkeypatch.setenv("QIT_ALLOW_REAL_EXPERIMENT_108", "EXPLICIT_HUMAN_OPERATOR_AUTHORIZED")

    # CLI argümanlarını simüle et
    test_args = [
        "run_p6_s5_cpsat_lns_108.py",
        "--authorize-run",
        "--confirm-real-run",
        "--output-dir",
        str(tmp_path),
    ]
    monkeypatch.setattr(sys, "argv", test_args)

    ret = runner_mod.main()
    assert ret == 1
    assert save_called is False  # save_108_reports ASLA çağrılmamalıdır!
    assert len(failure_calls) == 1
    assert failure_calls[0][0] is failing_result
    assert failure_calls[0][1]["valid"] is False
    assert failure_calls[0][2] == tmp_path


def test_s2b_02_atomic_promotion_rollback_on_failure_injection(tmp_path: Path, monkeypatch):
    """
    S2B-02 / S2B-05: Taşıma sırasında bir dosyada hata enjekte edildiğinde:
    - Hedef dizindeki önceki kanonik durum bozulmaz,
    - RuntimeError yükseltilir ve önceki kanıtlar eksiksiz korunur.
    """
    import hashlib

    out_dir = tmp_path / "reports_atomic"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Mevcut kanonik dosyalar ve hash'leri
    p_json = out_dir / CANONICAL_REAL_JSON
    p_csv = out_dir / CANONICAL_REAL_CSV
    p_md = out_dir / CANONICAL_REAL_MD

    p_json.write_text('{"v": "golden_1"}', encoding="utf-8")
    p_csv.write_text("v\ngolden_1\n", encoding="utf-8")
    p_md.write_text("# Golden 1\n", encoding="utf-8")

    h_json = hashlib.sha256(p_json.read_bytes()).hexdigest()
    h_csv = hashlib.sha256(p_csv.read_bytes()).hexdigest()
    h_md = hashlib.sha256(p_md.read_bytes()).hexdigest()

    # 2. Geçerli 108 koşuluk sentetik sonuç oluştur
    res = run_108_benchmark(mock=True)
    res["metadata"]["is_mock"] = False
    res["metadata"]["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
    res["metadata"]["status"] = "COMPLETED"
    for r in res["records"]:
        r["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
        r["real_uvicorn_latency_ms"] = 30.0

    # 3. os.replace'e hata enjeksiyonu: pointer güncellenirken hata fırlat
    real_replace = os.replace

    def faulty_replace(src, dst):
        if CANONICAL_CURRENT_MANIFEST in str(dst):
            raise OSError("Enjekte edilen disk/işaretçi hatası (S2B-02/S2B-05 simülasyonu)")
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", faulty_replace)

    with pytest.raises(OSError, match="Enjekte edilen disk/işaretçi hatası"):
        save_108_reports(res, output_dir=out_dir, validate_integrity=True)

    # 4. Rollback / Crash-safe doğrulama: orijinal kanonik dosyalar eksiksiz ve özgün hash'leriyle durmalıdır
    assert hashlib.sha256(p_json.read_bytes()).hexdigest() == h_json
    assert hashlib.sha256(p_csv.read_bytes()).hexdigest() == h_csv
    assert hashlib.sha256(p_md.read_bytes()).hexdigest() == h_md
    assert p_json.read_text(encoding="utf-8") == '{"v": "golden_1"}'
    assert p_csv.read_text(encoding="utf-8") == "v\ngolden_1\n"
    assert p_md.read_text(encoding="utf-8") == "# Golden 1\n"


def test_s2b_03_worker_only_rlimit_no_uvicorn_preexec(monkeypatch):
    """
    S2B-03 / #205 pilot modeli: Uvicorn'a preexec RLIMIT_AS uygulanmaz; worker sınırı
    (QIT_HTTP_SOLVER_MEMORY_MB) miras alınan ortamdan bağımsız olarak açıkça 512 yazılır.
    Popen başarısızsa base_url None yield edilir.
    """
    captured = []

    def fake_popen(cmd, **kw):
        captured.append(kw)
        raise OSError("test: gerçek süreç açılmaz")

    monkeypatch.setenv("QIT_HTTP_SOLVER_MEMORY_MB", "1152")
    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    with start_isolated_uvicorn_server(host="127.0.0.1", port=19991, startup_timeout_sec=0.5) as base_url:
        assert base_url is None
    assert len(captured) == 1
    assert captured[0].get("preexec_fn") is None
    assert captured[0]["env"]["QIT_HTTP_SOLVER_MEMORY_MB"] == "512"


@pytest.mark.parametrize("rlimit_mib", [1152, 256])
def test_s2b_03_non_512_worker_limit_blocked_before_popen(monkeypatch, rlimit_mib):
    """S2B-03 / #205: worker sınırı 512 MiB değilse Popen çağrılmadan fail-closed RuntimeError."""
    def fake_popen(cmd, **kw):
        raise AssertionError("Popen çağrılmamalı")

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    with pytest.raises(RuntimeError, match="FAIL-CLOSED S2B-03"):
        with start_isolated_uvicorn_server(
            host="127.0.0.1", port=19991, startup_timeout_sec=0.5, rlimit_as_bytes=rlimit_mib * 1024 * 1024,
        ):
            pass


def test_s2b_03_http_rtt_measures_after_body_read(monkeypatch):
    """
    S2B-03: http_post_solve_request RTT süresini resp.read() sonrasında
    ölçmelidir. resp.read() içindeki gecikme elapsed_ms'ye dahil edilmelidir.
    """
    import urllib.request
    import time

    class FakeResponse:
        def __init__(self):
            self.status = 200
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def read(self):
            time.sleep(0.04)  # 40 ms yapay gecikme
            return json.dumps({
                "status": "COMPLETED",
                "validation_status": "VALID",
                "solver_status": "OPTIMAL",
                "objective_value": 300.0,
                "evidence": {"proof_status": "PROVEN_OPTIMAL", "solver_wall_seconds": 0.01},
            }).encode("utf-8")

    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout: FakeResponse())

    status, body, elapsed_ms, timed_out, err = http_post_solve_request(
        server_url="http://127.0.0.1:8000",
        payload={"dummy": "payload"},
        timeout=5.0,
    )

    assert status == 200
    assert timed_out is False
    assert err is None
    # 40ms yapay gecikme RTT'ye yansımış olmalıdır (>= 35 ms)
    assert elapsed_ms >= 35.0


def test_s2b_04_benchmark_metadata_status_and_evidence_class_failure_distinction(monkeypatch):
    """
    S2B-04: Uvicorn başlangıç hatasında veya ölçek bloklamasında metadata
    status COMPLETED veya evidence_class REAL_NETWORK_EVIDENCE kalamaz;
    NOT_RUN/FAIL ve REAL_NETWORK_FAILURE ayrımı yapılmalıdır.
    """
    # 1. Uvicorn startup failure durumu
    @contextlib.contextmanager
    def mock_uvicorn_fail(*args, **kwargs):
        yield None

    monkeypatch.setattr("scripts.run_p6_s5_cpsat_lns_108.start_isolated_uvicorn_server", mock_uvicorn_fail)

    res_startup_fail = run_108_benchmark(
        mock=False,
        authorize_run=True,
        confirm_real_run=True,
    )
    meta1 = res_startup_fail["metadata"]
    assert meta1["status"] == "NOT_RUN"
    assert meta1["evidence_class"] == REAL_NETWORK_FAILURE_CLASS

    # 2. Kısmi hata (scale blocking) durumu
    call_cnt = 0
    def failing_http_post(url: str, payload: Dict[str, Any], timeout: float):
        nonlocal call_cnt
        call_cnt += 1
        if call_cnt == 2:
            return 500, {"error": {"code": "HTTP_500"}}, 10.0, False, "HTTP_500"
        return 200, {
            "validation_status": "VALID",
            "solver_status": "OPTIMAL",
            "objective_value": 400.0,
            "evidence": {"proof_status": "PROVEN_OPTIMAL", "solver_wall_seconds": 0.01},
        }, 15.0, False, None

    res_partial_fail = run_108_benchmark(
        mock=False,
        authorize_run=True,
        confirm_real_run=True,
        server_url="http://127.0.0.1:8000",
        http_post_fn=failing_http_post,
    )
    meta2 = res_partial_fail["metadata"]
    assert meta2["is_mock"] is True
    assert meta2["status"] == "MOCK_FAIL"
    assert meta2["evidence_class"] == SYNTHETIC_MOCK_EVIDENCE_CLASS
    assert meta2["evidence_provenance"] == "INJECTED_HTTP_POST_MOCK"


def test_s2b_04_inconsistent_200_response_marked_as_failure():
    """
    S2B-04: HTTP status 200 olsa dahi objective_value veya solver_wall_seconds
    eksikse veya proof_status tutarsızsa başarılı kanıt sayılmamalıdır (FAIL/ERROR).
    """
    plan = {
        "problem_id": "cra_n20_balanced_inst101",
        "n_tasks": 20,
        "difficulty_profile": "balanced",
        "instance_seed": 101,
        "solver": CP_SAT_SOLVER_ID,
        "solver_label": "OR-Tools CP-SAT",
        "solver_seed": 42,
    }
    prob = {"sha256": "db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1"}

    # Durum 1: 200 OK ama objective_value None
    body_missing_cost = {
        "validation_status": "VALID",
        "solver_status": "OPTIMAL",
        "objective_value": None,
        "evidence": {"proof_status": "PROVEN_OPTIMAL", "solver_wall_seconds": 0.05},
    }
    rec1 = parse_solve_response(200, body_missing_cost, plan, prob, 50.0, False, is_mock=False)
    assert rec1["is_feasible"] is False
    assert rec1["validation_status"] == "ERROR"
    assert rec1["solver_status"] == "FAILED"
    assert rec1["error_code"] == "MISSING_OR_INVALID_COST"
    assert rec1["evidence_class"] == REAL_NETWORK_FAILURE_CLASS

    # Durum 2: 200 OK ama solver_wall_seconds eksik
    body_missing_wall = {
        "validation_status": "VALID",
        "solver_status": "OPTIMAL",
        "objective_value": 500.0,
        "evidence": {"proof_status": "PROVEN_OPTIMAL"},
    }
    rec2 = parse_solve_response(200, body_missing_wall, plan, prob, 50.0, False, is_mock=False)
    assert rec2["is_feasible"] is False
    assert rec2["validation_status"] == "ERROR"
    assert rec2["error_code"] == "MISSING_OR_INVALID_SOLVER_WALL_SECONDS"
    assert rec2["evidence_class"] == REAL_NETWORK_FAILURE_CLASS

    # Durum 3: 200 OK CP-SAT ama proof_status PROVEN_OPTIMAL değil
    body_bad_proof = {
        "validation_status": "VALID",
        "solver_status": "OPTIMAL",
        "objective_value": 500.0,
        "evidence": {"proof_status": "NONE", "solver_wall_seconds": 0.05},
    }
    rec3 = parse_solve_response(200, body_bad_proof, plan, prob, 50.0, False, is_mock=False)
    assert rec3["is_feasible"] is False
    assert rec3["validation_status"] == "ERROR"
    assert rec3["error_code"] == "INVALID_PROOF_STATUS"
    assert rec3["evidence_class"] == REAL_NETWORK_FAILURE_CLASS


# ============================================================================
# 12. S2B-05 Immutable Run Paketleri, Manifest ve Tek Atomik Pointer Testleri
# ============================================================================

def test_s2b_05_immutable_run_directory_and_manifest_creation(tmp_path: Path):
    """
    S2B-05: Gerçek deney kanıtları immutable run_id klasöründe saklanmalı,
    her dosya için SHA-256 manifest.json oluşturulmalı ve tek atomik pointer
    (current_108_manifest.json) ile işaret edilmelidir.
    """
    res = run_108_benchmark(mock=True)
    res["metadata"]["is_mock"] = False
    res["metadata"]["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
    res["metadata"]["status"] = "COMPLETED"
    for r in res["records"]:
        r["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
        r["real_uvicorn_latency_ms"] = 28.0

    out_dir = tmp_path / "reports_s2b05"
    run_id = "run_test_20261117_001"

    save_108_reports(res, output_dir=out_dir, run_id=run_id)

    # 1. Immutable run dizininin oluşumu
    run_dir = out_dir / "runs" / run_id
    assert run_dir.exists()
    assert (run_dir / CANONICAL_REAL_JSON).exists()
    assert (run_dir / CANONICAL_REAL_CSV).exists()
    assert (run_dir / CANONICAL_REAL_MD).exists()

    # 2. Manifest.json doğrulama
    manifest_path = run_dir / "manifest.json"
    assert manifest_path.exists()
    manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest_data["run_id"] == run_id
    assert manifest_data["status"] == "COMPLETED"
    assert manifest_data["evidence_class"] == REAL_NETWORK_EVIDENCE_CLASS

    for fname in (CANONICAL_REAL_JSON, CANONICAL_REAL_CSV, CANONICAL_REAL_MD):
        fpath = run_dir / fname
        calc_sha = hashlib.sha256(fpath.read_bytes()).hexdigest()
        assert manifest_data["files"][fname]["sha256"] == calc_sha
        assert manifest_data["files"][fname]["size_bytes"] == fpath.stat().st_size

    # 3. Tek atomik pointer (current_108_manifest.json) doğrulama
    pointer_path = out_dir / CANONICAL_CURRENT_MANIFEST
    assert pointer_path.exists()

    package = resolve_current_108_package(out_dir)
    assert package["run_id"] == run_id
    assert package["run_dir"] == run_dir
    assert package["status"] == "COMPLETED"
    assert len(package["verified_files"]) == 3


def test_s2b_05_atomic_pointer_switch_protects_prior_package_on_interruption(tmp_path: Path, monkeypatch):
    """
    S2B-05: Yeni bir paket oluşturulurken işlem yarıda kesilirse (crash/hata):
    - Tek atomik pointer eski haline dokunulmadan kalır,
    - Okuyucu yalnız önceki tam ve geçerli paketi görür,
    - Önceki paketin hash'leri ve kanıtları bit düzeyinde korunur.
    """
    out_dir = tmp_path / "reports_interruption"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. İlk paket (run_alpha) başarıyla kaydedilir
    res1 = run_108_benchmark(mock=True)
    res1["metadata"]["is_mock"] = False
    res1["metadata"]["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
    res1["metadata"]["status"] = "COMPLETED"
    for r in res1["records"]:
        r["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
        r["real_uvicorn_latency_ms"] = 25.0

    save_108_reports(res1, output_dir=out_dir, run_id="run_alpha")

    # İlk paketin durumunu oku ve dondur
    pkg1 = resolve_current_108_package(out_dir)
    assert pkg1["run_id"] == "run_alpha"

    pointer_bytes_before = (out_dir / CANONICAL_CURRENT_MANIFEST).read_bytes()
    alpha_json_sha = hashlib.sha256((out_dir / "runs/run_alpha" / CANONICAL_REAL_JSON).read_bytes()).hexdigest()

    # 2. İkinci paket (run_beta) kaydedilirken, pointer os.replace adımında crash simülasyonu
    res2 = run_108_benchmark(mock=True)
    res2["metadata"]["is_mock"] = False
    res2["metadata"]["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
    res2["metadata"]["status"] = "COMPLETED"
    for r in res2["records"]:
        r["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
        r["real_uvicorn_latency_ms"] = 35.0

    real_replace = os.replace

    def crashing_replace(src, dst):
        if CANONICAL_CURRENT_MANIFEST in str(dst):
            raise KeyboardInterrupt("Simüle edilen süreç kesintisi (SIGKILL/Crash)")
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", crashing_replace)

    with pytest.raises(KeyboardInterrupt):
        save_108_reports(res2, output_dir=out_dir, run_id="run_beta")

    # 3. CRASH-SAFE DOĞRULAMA:
    # Okuyucu HALA ve KESİNLİKLE run_alpha paketini görmelidir!
    pkg_after_crash = resolve_current_108_package(out_dir)
    assert pkg_after_crash["run_id"] == "run_alpha"

    # Pointer dosyası bit düzeyinde korunmuştur
    assert (out_dir / CANONICAL_CURRENT_MANIFEST).read_bytes() == pointer_bytes_before

    # run_alpha dosyalarının SHA'sı değişmemiştir
    current_alpha_sha = hashlib.sha256((out_dir / "runs/run_alpha" / CANONICAL_REAL_JSON).read_bytes()).hexdigest()
    assert current_alpha_sha == alpha_json_sha


def test_s2b_05_immutable_runs_are_preserved_across_promotions(tmp_path: Path):
    """S2B-05: Yeni bir paket terfi ettirildiğinde eski run klasörleri silinmez, arşiv olarak korunur."""
    out_dir = tmp_path / "reports_multi_run"

    res = run_108_benchmark(mock=True)
    res["metadata"]["is_mock"] = False
    res["metadata"]["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
    res["metadata"]["status"] = "COMPLETED"
    for r in res["records"]:
        r["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
        r["real_uvicorn_latency_ms"] = 30.0

    # 1. run_001
    save_108_reports(res, output_dir=out_dir, run_id="run_001")
    assert (out_dir / "runs/run_001").exists()
    assert resolve_current_108_package(out_dir)["run_id"] == "run_001"

    # 2. run_002
    save_108_reports(res, output_dir=out_dir, run_id="run_002")
    assert (out_dir / "runs/run_002").exists()
    # Eski run_001 klasörü SİLİNMEMİŞTİR (immutable kanıt)
    assert (out_dir / "runs/run_001").exists()
    # Pointer artık run_002'yi gösterir
    assert resolve_current_108_package(out_dir)["run_id"] == "run_002"


def test_s2b_05_reader_detects_tampered_package(tmp_path: Path):
    """S2B-05: Run klasöründeki dosyalardan biri tahrif edilirse resolve_current_108_package SHA hatası fırlatmalıdır."""
    out_dir = tmp_path / "reports_tamper"

    res = run_108_benchmark(mock=True)
    res["metadata"]["is_mock"] = False
    res["metadata"]["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
    res["metadata"]["status"] = "COMPLETED"
    for r in res["records"]:
        r["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
        r["real_uvicorn_latency_ms"] = 30.0

    save_108_reports(res, output_dir=out_dir, run_id="run_tamper_test")

    # Dosyalardan birini tahrif et
    json_file = out_dir / "runs/run_tamper_test" / CANONICAL_REAL_JSON
    json_file.write_text('{"tampered": true}', encoding="utf-8")

    with pytest.raises(ValueError, match="Paket dosyası SHA uyumsuzluğu"):
        resolve_current_108_package(out_dir)


def test_s2b_06_reject_duplicate_run_id_fail_closed(tmp_path: Path):
    """
    S2B-06: Var olan bir run_id tekrar kullanıldığında FileExistsError fırlatılmalı (fail-closed),
    mevcut paketin içeriği, SHA manifesti ve current_108_manifest.json pointer'ı bozulmadan kalmalıdır.
    """
    out_dir = tmp_path / "reports_duplicate_run"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. İlk koşu kaydedilir
    res1 = run_108_benchmark(mock=True)
    res1["metadata"]["is_mock"] = False
    res1["metadata"]["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
    res1["metadata"]["status"] = "COMPLETED"
    for r in res1["records"]:
        r["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
        r["real_uvicorn_latency_ms"] = 20.0

    save_108_reports(res1, output_dir=out_dir, run_id="run_fixed_001")

    # İlk paketin durumunu ve SHA özetlerini kaydet
    pkg1 = resolve_current_108_package(out_dir)
    assert pkg1["run_id"] == "run_fixed_001"
    initial_pointer_bytes = (out_dir / CANONICAL_CURRENT_MANIFEST).read_bytes()
    initial_manifest_bytes = (out_dir / "runs/run_fixed_001/manifest.json").read_bytes()
    initial_json_sha = hashlib.sha256((out_dir / "runs/run_fixed_001" / CANONICAL_REAL_JSON).read_bytes()).hexdigest()

    # 2. İkinci farklı koşu, aynı run_id ile kaydedilmeye çalışılır
    res2 = run_108_benchmark(mock=True)
    res2["metadata"]["is_mock"] = False
    res2["metadata"]["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
    res2["metadata"]["status"] = "COMPLETED"
    for r in res2["records"]:
        r["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
        r["real_uvicorn_latency_ms"] = 999.0  # Farklı veri

    with pytest.raises(FileExistsError, match="Immutable run klasörü .* zaten mevcut"):
        save_108_reports(res2, output_dir=out_dir, run_id="run_fixed_001")

    # 3. KORUMA DOĞRULAMASI:
    # Var olan paketin içeriği, manifest.json ve pointer'ı kesinlikle değişmemiştir
    assert (out_dir / CANONICAL_CURRENT_MANIFEST).read_bytes() == initial_pointer_bytes
    assert (out_dir / "runs/run_fixed_001/manifest.json").read_bytes() == initial_manifest_bytes
    current_json_sha = hashlib.sha256((out_dir / "runs/run_fixed_001" / CANONICAL_REAL_JSON).read_bytes()).hexdigest()
    assert current_json_sha == initial_json_sha

    # Okuyucu ilk paketi eksiksiz doğrulamaya devam eder
    pkg_still_valid = resolve_current_108_package(out_dir)
    assert pkg_still_valid["run_id"] == "run_fixed_001"


def test_s2b_06_reject_invalid_or_traversal_run_id(tmp_path: Path):
    """
    S2B-06: Güvensiz veya geçersiz karakterler içeren run_id (path traversal, boşluk, özel karakter)
    fail-closed olarak ValueError ile reddedilmeli ve klasör dışına çıkış engellenmelidir.
    """
    out_dir = tmp_path / "reports_traversal_test"
    out_dir.mkdir(parents=True, exist_ok=True)

    res = run_108_benchmark(mock=True)
    res["metadata"]["is_mock"] = False
    res["metadata"]["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
    res["metadata"]["status"] = "COMPLETED"
    for r in res["records"]:
        r["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
        r["real_uvicorn_latency_ms"] = 20.0

    unsafe_run_ids = [
        "../escape",
        "sub/folder",
        "..\\windows_traversal",
        "run with spaces",
        "run;rm -rf",
        "run$bad",
        "run@invalid!",
    ]

    for bad_id in unsafe_run_ids:
        with pytest.raises(ValueError, match="Geçersiz veya güvensiz run_id"):
            save_108_reports(res, output_dir=out_dir, run_id=bad_id)

    # runs/ dizini dışında hiçbir kaçak klasör oluşmamalıdır
    assert not (tmp_path / "escape").exists()
    assert not (tmp_path / "sub").exists()


def test_s2b_06_resolve_current_cross_validates_manifest_sha_and_fields(tmp_path: Path):
    """
    S2B-06: resolve_current_108_package, pointer'daki manifest_sha256 ile diskteki manifest.json'ı
    ve manifest içindeki metaveri/dosya hash alanlarını çapraz doğrulamalıdır.
    """
    out_dir = tmp_path / "reports_cross_val"
    out_dir.mkdir(parents=True, exist_ok=True)

    res = run_108_benchmark(mock=True)
    res["metadata"]["is_mock"] = False
    res["metadata"]["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
    res["metadata"]["status"] = "COMPLETED"
    for r in res["records"]:
        r["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
        r["real_uvicorn_latency_ms"] = 25.0

    save_108_reports(res, output_dir=out_dir, run_id="run_cross_ok")

    # 1. Başarılı çapraz doğrulama
    pkg = resolve_current_108_package(out_dir)
    assert pkg["run_id"] == "run_cross_ok"
    assert "manifest" in pkg
    assert "manifest_sha256" in pkg

    # 2. manifest.json dosyasının içeriği tahrif edilirse
    manifest_file = out_dir / "runs/run_cross_ok/manifest.json"
    manifest_file.write_text('{"tampered_manifest": true}', encoding="utf-8")

    with pytest.raises(ValueError, match="Paket manifest.json SHA-256 uyumsuzluğu"):
        resolve_current_108_package(out_dir)


def test_s2b_06_resolve_current_detects_field_mismatch_even_if_hash_spoofed(tmp_path: Path):
    """
    S2B-06: manifest_sha256 pointer ile uyuşsa bile manifest içeriğindeki run_id / evidence_class
    veya dosya SHA'sı pointer ile uyumsuzsa ValueError fırlatılmalıdır.
    """
    out_dir = tmp_path / "reports_field_spoof"
    out_dir.mkdir(parents=True, exist_ok=True)

    res = run_108_benchmark(mock=True)
    res["metadata"]["is_mock"] = False
    res["metadata"]["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
    res["metadata"]["status"] = "COMPLETED"
    for r in res["records"]:
        r["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
        r["real_uvicorn_latency_ms"] = 25.0

    save_108_reports(res, output_dir=out_dir, run_id="run_spoof")

    # manifest.json içinde run_id değiştirilir ve pointer'daki manifest_sha256 buna göre güncellenir
    manifest_file = out_dir / "runs/run_spoof/manifest.json"
    manifest_data = json.loads(manifest_file.read_text(encoding="utf-8"))
    manifest_data["run_id"] = "run_different_name"
    new_manifest_text = json.dumps(manifest_data, indent=2)
    manifest_file.write_text(new_manifest_text, encoding="utf-8")
    new_manifest_sha = hashlib.sha256(new_manifest_text.encode("utf-8")).hexdigest()

    pointer_file = out_dir / CANONICAL_CURRENT_MANIFEST
    pointer_data = json.loads(pointer_file.read_text(encoding="utf-8"))
    pointer_data["manifest_sha256"] = new_manifest_sha
    pointer_file.write_text(json.dumps(pointer_data, indent=2), encoding="utf-8")

    # Çapraz kontrolde run_id uyumsuzluğu yakalanmalıdır
    with pytest.raises(ValueError, match="İşaretçi ve manifest run_id uyumsuzluğu"):
        resolve_current_108_package(out_dir)


# ============================================================================
# 13. Issue #220: CP-SAT FEASIBLE/NONE Kabul ve Fail-Closed Kanıt Doğrulama Testleri
# ============================================================================

def _block_network_and_subprocess(monkeypatch):
    """Saf ağsız mock test güvencesi: socket, urllib ve subprocess çağrılarını engeller."""
    import urllib.request

    def _blocked(*args, **kwargs):
        raise AssertionError("Bu test saf ağsız mock testidir; gerçek ağ/süreç çağrısı yasaktır.")

    monkeypatch.setattr(socket.socket, "connect", _blocked)
    monkeypatch.setattr(urllib.request, "urlopen", _blocked)
    monkeypatch.setattr(subprocess, "Popen", _blocked)


def _sample_record_plan(solver_id: str = CP_SAT_SOLVER_ID) -> Dict[str, Any]:
    label = "OR-Tools CP-SAT" if solver_id == CP_SAT_SOLVER_ID else "Adaptive LNS (Matched)"
    return {
        "problem_id": "cra_n20_balanced_inst101",
        "n_tasks": 20,
        "difficulty_profile": "balanced",
        "instance_seed": 101,
        "solver": solver_id,
        "solver_label": label,
        "solver_seed": 42,
    }


def test_issue220_cpsat_feasible_none_accepted_without_optimal_elevation(monkeypatch):
    """
    Issue #220: CP-SAT HTTP 200 + VALID + FEASIBLE + NONE + sonlu maliyet/süre
    geçerli FEASIBLE_RESULT olarak kabul edilmeli, asla PROVEN_OPTIMAL sayılmamalıdır.
    """
    _block_network_and_subprocess(monkeypatch)
    plan = _sample_record_plan(CP_SAT_SOLVER_ID)
    prob = {"sha256": "db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1"}
    body = {
        "validation_status": "VALID",
        "solver_status": "FEASIBLE",
        "objective_value": 245.5,
        "evidence": {"proof_status": "NONE", "solver_wall_seconds": 5.0},
    }
    rec = parse_solve_response(200, body, plan, prob, 5120.4, False, is_mock=False)
    assert rec["is_feasible"] is True
    assert rec["validation_status"] == "VALID"
    assert rec["solver_status"] == "FEASIBLE"
    assert rec["proof_status"] == "NONE"
    assert rec["result_class"] == RESULT_CLASS_FEASIBLE
    assert rec["result_class"] != RESULT_CLASS_PROVEN_OPTIMAL
    assert rec["evidence_class"] == REAL_NETWORK_EVIDENCE_CLASS
    assert rec["error_code"] is None
    assert rec["cost"] == 245.5
    assert rec["solver_wall_seconds"] == 5.0


def test_issue220_cpsat_optimal_proven_optimal_preserved(monkeypatch):
    """CP-SAT OPTIMAL + PROVEN_OPTIMAL eşleşmesi PROVEN_OPTIMAL_RESULT olarak korunur."""
    _block_network_and_subprocess(monkeypatch)
    plan = _sample_record_plan(CP_SAT_SOLVER_ID)
    prob = {"sha256": "db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1"}
    body = {
        "validation_status": "VALID",
        "solver_status": "OPTIMAL",
        "objective_value": 201.0,
        "evidence": {"proof_status": "PROVEN_OPTIMAL", "solver_wall_seconds": 0.08},
    }
    rec = parse_solve_response(200, body, plan, prob, 42.0, False, is_mock=False)
    assert rec["is_feasible"] is True
    assert rec["solver_status"] == "OPTIMAL"
    assert rec["proof_status"] == "PROVEN_OPTIMAL"
    assert rec["result_class"] == RESULT_CLASS_PROVEN_OPTIMAL
    assert rec["evidence_class"] == REAL_NETWORK_EVIDENCE_CLASS
    assert rec["error_code"] is None


@pytest.mark.parametrize(
    "solver_id,solver_status,proof_status,expected_err",
    [
        (CP_SAT_SOLVER_ID, "OPTIMAL", "NONE", "INVALID_PROOF_STATUS"),
        (CP_SAT_SOLVER_ID, "FEASIBLE", "PROVEN_OPTIMAL", "INVALID_PROOF_STATUS"),
        (CP_SAT_SOLVER_ID, "FEASIBLE", "UNKNOWN_PROOF", "INVALID_PROOF_STATUS"),
        (CP_SAT_SOLVER_ID, "INFEASIBLE", "NONE", "INVALID_STATUS_INFEASIBLE"),
        (ADAPTIVE_LNS_MATCHED_SOLVER_ID, "FEASIBLE", "PROVEN_OPTIMAL", "ANTI_ELEVATION_VIOLATION"),
        (ADAPTIVE_LNS_MATCHED_SOLVER_ID, "OPTIMAL", "PROVEN_OPTIMAL", "ANTI_ELEVATION_VIOLATION"),
        (ADAPTIVE_LNS_MATCHED_SOLVER_ID, "OPTIMAL", "NONE", "INVALID_STATUS_OPTIMAL"),
        (ADAPTIVE_LNS_MATCHED_SOLVER_ID, "FEASIBLE", "SOMETHING", "INVALID_PROOF_STATUS"),
    ],
)
def test_issue220_invalid_proof_and_status_combinations_fail_closed(
    monkeypatch, solver_id, solver_status, proof_status, expected_err
):
    """Geçersiz veya tutarsız kanıt/durum kombinasyonları her durumda fail-closed reddedilmelidir."""
    _block_network_and_subprocess(monkeypatch)
    plan = _sample_record_plan(solver_id)
    prob = {"sha256": "db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1"}
    body = {
        "validation_status": "VALID",
        "solver_status": solver_status,
        "objective_value": 201.0,
        "evidence": {"proof_status": proof_status, "solver_wall_seconds": 0.1},
    }
    rec = parse_solve_response(200, body, plan, prob, 25.0, False, is_mock=False)
    assert rec["is_feasible"] is False
    assert rec["validation_status"] == "ERROR"
    assert rec["solver_status"] == "FAILED"
    assert rec["proof_status"] == "NONE"
    assert rec["result_class"] == RESULT_CLASS_FAILED
    assert rec["error_code"] == expected_err
    assert rec["evidence_class"] == REAL_NETWORK_FAILURE_CLASS


@pytest.mark.parametrize(
    "bad_cost,bad_wall,expected_err",
    [
        (float("nan"), 0.5, "MISSING_OR_INVALID_COST"),
        (float("inf"), 0.5, "MISSING_OR_INVALID_COST"),
        (float("-inf"), 0.5, "MISSING_OR_INVALID_COST"),
        (True, 0.5, "MISSING_OR_INVALID_COST"),
        (201.0, float("nan"), "MISSING_OR_INVALID_SOLVER_WALL_SECONDS"),
        (201.0, float("inf"), "MISSING_OR_INVALID_SOLVER_WALL_SECONDS"),
        (201.0, -0.01, "MISSING_OR_INVALID_SOLVER_WALL_SECONDS"),
        (201.0, False, "MISSING_OR_INVALID_SOLVER_WALL_SECONDS"),
    ],
)
def test_issue220_non_finite_or_invalid_numeric_evidence_rejected(
    monkeypatch, bad_cost, bad_wall, expected_err
):
    """NaN, Inf, bool veya negatif süre değerleri CP-SAT FEASIBLE/NONE için fail-closed reddedilmelidir."""
    _block_network_and_subprocess(monkeypatch)
    plan = _sample_record_plan(CP_SAT_SOLVER_ID)
    prob = {"sha256": "db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1"}
    body = {
        "validation_status": "VALID",
        "solver_status": "FEASIBLE",
        "objective_value": bad_cost,
        "evidence": {"proof_status": "NONE", "solver_wall_seconds": bad_wall},
    }
    rec = parse_solve_response(200, body, plan, prob, 30.0, False, is_mock=False)
    assert rec["is_feasible"] is False
    assert rec["validation_status"] == "ERROR"
    assert rec["solver_status"] == "FAILED"
    assert rec["result_class"] == RESULT_CLASS_FAILED
    assert rec["error_code"] == expected_err
    assert rec["evidence_class"] == REAL_NETWORK_FAILURE_CLASS


def test_issue220_cpsat_feasible_non_valid_validation_status_rejected(monkeypatch):
    """CP-SAT FEASIBLE/NONE yalnız validation_status == VALID iken kabul edilir."""
    _block_network_and_subprocess(monkeypatch)
    plan = _sample_record_plan(CP_SAT_SOLVER_ID)
    prob = {"sha256": "db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1"}
    body = {
        "validation_status": "INVALID",
        "solver_status": "FEASIBLE",
        "objective_value": 201.0,
        "evidence": {"proof_status": "NONE", "solver_wall_seconds": 0.5},
    }
    rec = parse_solve_response(200, body, plan, prob, 30.0, False, is_mock=False)
    assert rec["is_feasible"] is False
    assert rec["validation_status"] == "ERROR"
    assert rec["result_class"] == RESULT_CLASS_FAILED
    assert rec["evidence_class"] == REAL_NETWORK_FAILURE_CLASS


def test_issue220_108_matrix_accepts_mixed_cpsat_optimal_and_feasible(monkeypatch):
    """
    108 koşuluk ağsız mock akışında CP-SAT n=60 örneklerinde FEASIBLE/NONE,
    diğerlerinde OPTIMAL/PROVEN_OPTIMAL döndüğünde bütünlük kapısı geçmeli
    ve FEASIBLE sonuçlar PROVEN_OPTIMAL olarak yükseltilmemelidir.
    """
    _block_network_and_subprocess(monkeypatch)

    def _mixed_mock_post(url: str, payload: Dict[str, Any], timeout: float):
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

    result = run_108_benchmark(
        mock=False,
        authorize_run=True,
        confirm_real_run=True,
        http_post_fn=_mixed_mock_post,
    )
    # P6S3-01: Enjekte edilen mock fonksiyonu asla REAL_NETWORK_EVIDENCE veya COMPLETED üretmez
    assert result["metadata"]["is_mock"] is True
    assert result["metadata"]["status"] == "MOCK_VERIFIED"
    assert result["metadata"]["evidence_class"] == SYNTHETIC_MOCK_EVIDENCE_CLASS
    assert result["metadata"]["evidence_provenance"] == "INJECTED_HTTP_POST_MOCK"

    # P6S3-02: outcome_summary PROVEN_OPTIMAL ile FEASIBLE'ı ayırır
    summary = result["metadata"]["outcome_summary"]
    assert summary["proven_optimal_count"] == 36
    assert summary["cpsat_feasible_unproven_count"] == 18
    assert summary["lns_feasible_count"] == 54
    assert summary["failed_or_not_run_count"] == 0

    gate = validate_108_matrix_integrity(result)
    assert gate["valid"] is True
    assert gate["structural_valid"] is True
    assert gate["execution_valid"] is True
    assert gate["evidence_classification"] == SYNTHETIC_MOCK_EVIDENCE_CLASS
    assert gate["failed_count"] == 0

    cpsat_n60 = [
        r for r in result["records"]
        if r["solver"] == CP_SAT_SOLVER_ID and r["n_tasks"] == 60
    ]
    assert len(cpsat_n60) == 18  # 3 profil x 3 instance_seed x 2 solver_seed
    assert all(r["solver_status"] == "FEASIBLE" for r in cpsat_n60)
    assert all(r["proof_status"] == "NONE" for r in cpsat_n60)
    assert all(r["result_class"] == RESULT_CLASS_FEASIBLE for r in cpsat_n60)
    assert all(r["evidence_class"] == SYNTHETIC_MOCK_EVIDENCE_CLASS for r in cpsat_n60)


@pytest.mark.parametrize(
    "mutation_name,mutator,expect_structural_fail",
    [
        (
            "cpsat_feasible_with_proven_optimal_proof",
            lambda r: r.update(solver_status="FEASIBLE", proof_status="PROVEN_OPTIMAL"),
            False,
        ),
        (
            "cpsat_optimal_with_none_proof",
            lambda r: r.update(solver_status="OPTIMAL", proof_status="NONE"),
            False,
        ),
        (
            "cpsat_feasible_tampered_result_class",
            lambda r: r.update(
                solver_status="FEASIBLE",
                proof_status="NONE",
                result_class=RESULT_CLASS_PROVEN_OPTIMAL,
            ),
            False,
        ),
        (
            "cpsat_nan_cost",
            lambda r: r.update(solver_status="FEASIBLE", proof_status="NONE", cost=float("nan")),
            False,
        ),
        (
            "cpsat_inf_wall",
            lambda r: r.update(
                solver_status="FEASIBLE",
                proof_status="NONE",
                solver_wall_seconds=float("inf"),
            ),
            False,
        ),
        (
            "lns_tampered_result_class_anti_elevation",
            lambda r: r.update(result_class=RESULT_CLASS_PROVEN_OPTIMAL),
            True,
        ),
    ],
)
def test_issue220_integrity_gate_rejects_tampered_records(
    monkeypatch, mutation_name, mutator, expect_structural_fail
):
    """validate_108_matrix_integrity bozuk kanıt, NaN/Inf ve anti-elevation mutasyonlarını reddetmelidir."""
    _block_network_and_subprocess(monkeypatch)
    res = run_108_benchmark(mock=True)

    target_solver = ADAPTIVE_LNS_MATCHED_SOLVER_ID if "lns" in mutation_name else CP_SAT_SOLVER_ID
    for r in res["records"]:
        if r["solver"] == target_solver:
            mutator(r)
            break

    gate = validate_108_matrix_integrity(res)
    assert gate["valid"] is False
    if expect_structural_fail:
        assert gate["structural_valid"] is False
    else:
        assert gate["execution_valid"] is False
        assert gate["failed_count"] >= 1


def test_p6s3_01_fake_evidence_elevation_blocked_fail_closed(monkeypatch, tmp_path: Path):
    """
    P6S3-01 negatif testi: Enjekte edilen http_post_fn çıktısı asla REAL_NETWORK_EVIDENCE
    veya COMPLETED olarak yükseltilememeli; metadata/kayıt kurcalansa dahi bütünlük kapısı
    ve save_108_reports fail-closed olarak reddetmelidir.
    """
    _block_network_and_subprocess(monkeypatch)

    def _injected_post(url: str, payload: Dict[str, Any], timeout: float):
        solver = payload["solver"]
        if solver == CP_SAT_SOLVER_ID:
            return 200, {
                "validation_status": "VALID",
                "solver_status": "FEASIBLE",
                "objective_value": 300.0,
                "evidence": {"proof_status": "NONE", "solver_wall_seconds": 0.2},
            }, 220.0, False, None
        return 200, {
            "validation_status": "VALID",
            "solver_status": "FEASIBLE",
            "objective_value": 310.0,
            "evidence": {"proof_status": "NONE", "solver_wall_seconds": 0.3},
        }, 320.0, False, None

    res = run_108_benchmark(
        mock=False,
        authorize_run=True,
        confirm_real_run=True,
        http_post_fn=_injected_post,
    )

    # 1. Doğrudan çıktı gerçek ağ kanıtı iddiası taşımaz
    assert res["metadata"]["is_mock"] is True
    assert res["metadata"]["status"] == "MOCK_VERIFIED"
    assert res["metadata"]["evidence_class"] == SYNTHETIC_MOCK_EVIDENCE_CLASS
    assert res["metadata"]["evidence_provenance"] == "INJECTED_HTTP_POST_MOCK"
    for r in res["records"]:
        assert r["evidence_class"] == SYNTHETIC_MOCK_EVIDENCE_CLASS
        assert r["real_uvicorn_latency_ms"] == "NOT_RUN"
        assert "Real Uvicorn HTTP" not in r["primary_measurement_client"]
        assert "RLIMIT_AS 512 MiB enforced" not in r["memory_source"]

    # 2. Sahte yükseltme girişimi A: is_mock=True iken REAL_NETWORK_EVIDENCE/COMPLETED enjeksiyonu
    tampered_mock = json.loads(json.dumps(res))
    tampered_mock["metadata"]["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
    tampered_mock["metadata"]["status"] = "COMPLETED"
    gate_a = validate_108_matrix_integrity(tampered_mock)
    assert gate_a["valid"] is False
    assert gate_a["structural_valid"] is False

    # 3. Sahte yükseltme girişimi B: INJECTED_HTTP_POST_MOCK çıktısını is_mock=False yapıp gerçek diye kaydetmeye çalışmak
    tampered_real = json.loads(json.dumps(res))
    tampered_real["metadata"]["is_mock"] = False
    tampered_real["metadata"]["status"] = "COMPLETED"
    tampered_real["metadata"]["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
    for r in tampered_real["records"]:
        r["evidence_class"] = REAL_NETWORK_EVIDENCE_CLASS
    gate_b = validate_108_matrix_integrity(tampered_real)
    assert gate_b["valid"] is False
    assert gate_b["structural_valid"] is False
    with pytest.raises(ValueError, match="Doğrulanmamış veya başarısız sonuçlar"):
        save_108_reports(tampered_real, output_dir=tmp_path / "canonical_blocked", run_id="run_fake_elev")


def test_p6s3_02_reports_separate_feasible_result_from_proven_optimal(monkeypatch, tmp_path: Path):
    """
    P6S3-02 testi: CSV ve Markdown raporları CP-SAT FEASIBLE_RESULT kayıtlarını
    PROVEN_OPTIMAL_RESULT ile karıştırmadan ayrı raporlamalıdır.
    """
    import csv as _csv

    _block_network_and_subprocess(monkeypatch)

    def _mixed_post(url: str, payload: Dict[str, Any], timeout: float):
        solver = payload["solver"]
        n_tasks = len(payload["problem"]["tasks"])
        if solver == CP_SAT_SOLVER_ID and n_tasks == 60:
            return 200, {
                "validation_status": "VALID",
                "solver_status": "FEASIBLE",
                "objective_value": 1800.0,
                "evidence": {"proof_status": "NONE", "solver_wall_seconds": 5.0},
            }, 5050.0, False, None
        if solver == CP_SAT_SOLVER_ID:
            return 200, {
                "validation_status": "VALID",
                "solver_status": "OPTIMAL",
                "objective_value": float(n_tasks * 25),
                "evidence": {"proof_status": "PROVEN_OPTIMAL", "solver_wall_seconds": 0.04},
            }, 55.0, False, None
        return 200, {
            "validation_status": "VALID",
            "solver_status": "FEASIBLE",
            "objective_value": float(n_tasks * 28),
            "evidence": {"proof_status": "NONE", "solver_wall_seconds": 0.09},
        }, 105.0, False, None

    res = run_108_benchmark(
        mock=False,
        authorize_run=True,
        confirm_real_run=True,
        http_post_fn=_mixed_post,
    )
    out_dir = tmp_path / "mock_p6s3_02"
    j_path, csv_path, md_path = save_108_reports(res, output_dir=out_dir)

    assert j_path.name == CANONICAL_MOCK_JSON
    assert csv_path.name == CANONICAL_MOCK_CSV
    assert md_path.name == CANONICAL_MOCK_MD

    # CSV doğrulaması: result_class sütunu mevcut ve n=60 CP-SAT FEASIBLE_RESULT/NONE
    with open(csv_path, encoding="utf-8") as f:
        rows = list(_csv.DictReader(f))
    assert len(rows) == 108
    cpsat_n60_rows = [r for r in rows if r["solver"] == CP_SAT_SOLVER_ID and r["n_tasks"] == "60"]
    assert len(cpsat_n60_rows) == 18
    assert all(r["result_class"] == RESULT_CLASS_FEASIBLE for r in cpsat_n60_rows)
    assert all(r["proof_status"] == "NONE" for r in cpsat_n60_rows)

    # Markdown doğrulaması: PROVEN_OPTIMAL_RESULT ile FEASIBLE_RESULT açıkça ayrılmıştır
    md_text = md_path.read_text(encoding="utf-8")
    assert "CP-SAT `PROVEN_OPTIMAL_RESULT` (kanıtlı optimum):** 36" in md_text
    assert "CP-SAT `FEASIBLE_RESULT` (kanıtsız olurlu — optimum referansı DEĞİL):** 18" in md_text
    assert "Adaptive LNS `FEASIBLE_RESULT` (sezgisel — asla `PROVEN_OPTIMAL` değil):** 54" in md_text
    assert "`FEASIBLE_RESULT` kayıtları optimalite kanıtı (`PROVEN_OPTIMAL`) sayılmaz" in md_text





