#!/usr/bin/env python3
"""
QIT P6/S5/S2 — CP-SAT ve Adaptive LNS (Matched) 108 Koşuluk Karşılaştırma Altyapısı.

Kapsam ve İlkeler:
1. İki Eksenli Tohumlama Protokolü:
   - Eksen 1: Problem Örneği Tohumu (S_instance; 101, 102, 103). Problem matrislerini, maliyetleri,
     kapasiteleri ve uygunluk kısıtlarını deterministik olarak şekillendirir.
   - Eksen 2: Çözücü Tohumu (S_solver; 42, 52). CP-SAT (random_seed) ve Adaptive LNS (seed) dahili
     arama rassallığını kontrol eder.
2. Eşleşen Örnek (Matched Instance) İlkesi:
   - Her (ölçek, profil, instance_seed) üçlüsü için tek bir problem örneği üretilir ve SHA-256 özeti dondurulur.
   - Toplam 3 ölçek * 3 profil * 3 instance_seed = 27 tekil problem örneği.
   - Hem CP-SAT hem de Adaptive LNS birebir aynı girdi örneğini ve SHA-256 özetini çözer.
3. Deney Matrisi (108 Koşu):
   - Ölçekler: n = 20, 40, 60 (3 ölçek)
   - Zorluk Profilleri: "balanced", "tight_constrained", "heterogeneous_bottleneck" (3 profil)
   - Problem Tohumları: 101, 102, 103 (3 tohum)
   - Çözücü Tohumları: 42, 52 (2 tohum)
   - Çözücüler: CP-SAT, Adaptive LNS (Matched) (2 çözücü)
   - Toplam: 3 * 3 * 3 * 2 * 2 = 108 planlanan koşu.
4. Güvenlik ve Yetkilendirme Kapısı:
   - 108 koşuluk deney BLOCKED / AWAITING_HUMAN_APPROVAL durumundadır.
   - Mock ve dry-run dışındaki gerçek çalıştırma insan onayı ve --authorize-run bayrağı gerektirir.
   - Testler gerçek çözücü çalıştırmaz; sentetik ve mock mekanizmalarını kullanır.
   - Anti-elevation katı kuralı: Adaptive LNS asla PROVEN_OPTIMAL olamaz.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import hashlib
from importlib import metadata as importlib_metadata
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from typing import Any, Callable, Dict, Generator, List, Optional, Tuple
import urllib.error
import urllib.request

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qit_solver.constants import (
    ADAPTIVE_LNS_MATCHED_SOLVER_ID,
    CP_SAT_SOLVER_ID,
)
from qit_solver.smoke_resource_guard import (
    SmokeResourceGuardError,
    validate_server_execution_guard,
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

# S2-01 & S2B-05: Kanonik Gerçek vs Sentetik Mock Dosya Adları, Manifest ve Kanıt Sınıfı Sabitleri
CANONICAL_REAL_JSON = "p6_s5_s2_108_benchmark.json"
CANONICAL_REAL_CSV = "p6_s5_s2_108_benchmark.csv"
CANONICAL_REAL_MD = "p6_s5_s2_108_benchmark.md"
CANONICAL_REAL_FILENAMES = (CANONICAL_REAL_JSON, CANONICAL_REAL_CSV, CANONICAL_REAL_MD)

CANONICAL_CURRENT_MANIFEST = "current_108_manifest.json"

# #197 B1: Başarısız / kısmi gerçek koşu paketleri kanonik dosyalardan ayrı, değiştirilemez dizinde tutulur.
FAILED_RUNS_DIRNAME = "failed_runs"
FAILURE_PACKAGE_JSON = "p6_s5_s2_108_failure.json"
FAILURE_PACKAGE_CSV = "p6_s5_s2_108_failure.csv"
FAILURE_PACKAGE_MD = "p6_s5_s2_108_failure.md"

# #197 B3: Gerçek koşuda çözücü sırası çözücü tohumuna göre dengelenir.
EXECUTION_ORDER_PLAN = "PLAN_ORDER_CPSAT_FIRST"
EXECUTION_ORDER_COUNTERBALANCED = "COUNTERBALANCED_BY_SOLVER_SEED"

# #197 B4: Uvicorn başlangıç tanılamasında okunacak en fazla stderr baytı.
STARTUP_STDERR_TAIL_BYTES = 2048

RUN_ID_REGEX = re.compile(r"^[A-Za-z0-9_-]+$")

CANONICAL_MOCK_JSON = "p6_s5_s2_108_benchmark_mock.json"
CANONICAL_MOCK_CSV = "p6_s5_s2_108_benchmark_mock.csv"
CANONICAL_MOCK_MD = "p6_s5_s2_108_benchmark_mock.md"
CANONICAL_MOCK_FILENAMES = (CANONICAL_MOCK_JSON, CANONICAL_MOCK_CSV, CANONICAL_MOCK_MD)

SYNTHETIC_MOCK_EVIDENCE_CLASS = "SYNTHETIC_MOCK / NO_REAL_NETWORK_EVIDENCE"
REAL_NETWORK_EVIDENCE_CLASS = "REAL_NETWORK_EVIDENCE"
REAL_NETWORK_FAILURE_CLASS = "REAL_NETWORK_FAILURE"

# Sonuç kalite sınıfları (evidence_class alanını bozmadan optimum/olurlu ayrımını taşır)
RESULT_CLASS_PROVEN_OPTIMAL = "PROVEN_OPTIMAL_RESULT"
RESULT_CLASS_FEASIBLE = "FEASIBLE_RESULT"
RESULT_CLASS_FAILED = "FAILED_RESULT"
RESULT_CLASS_NOT_RUN = "NOT_RUN"


def _is_finite_number(value: Any) -> bool:
    """Değerin bool olmayan sonlu bir int/float sayısal değer olduğunu doğrular."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_valid_wall_seconds(value: Any) -> bool:
    """Çözücü duvar saati süresinin bool olmayan, sonlu ve negatif olmayan sayı olduğunu doğrular."""
    return _is_finite_number(value) and value >= 0


def _classify_solver_outcome(
    solver_id: Any,
    solver_status: Any,
    proof_status: Any,
) -> Tuple[bool, str, Optional[str]]:
    """
    Çözücü, solver_status ve proof_status üçlüsünü fail-closed olarak sınıflandırır.

    Kurallar (Issue #220 / S2C-01):
    - Adaptive LNS:
      * proof_status == "PROVEN_OPTIMAL" -> ANTI_ELEVATION_VIOLATION (FAIL)
      * solver_status == "FEASIBLE" ve proof_status == "NONE" -> FEASIBLE_RESULT (PASS)
      * Diğer tüm kombinasyonlar -> FAIL
    - CP-SAT:
      * solver_status == "OPTIMAL" ve proof_status == "PROVEN_OPTIMAL" -> PROVEN_OPTIMAL_RESULT (PASS)
      * solver_status == "FEASIBLE" ve proof_status == "NONE" -> FEASIBLE_RESULT (PASS; optimum kanıtı DEĞİL)
      * OPTIMAL + NONE, FEASIBLE + PROVEN_OPTIMAL veya geçersiz proof_status -> INVALID_PROOF_STATUS (FAIL)
      * Diğer solver_status değerleri -> FAIL
    """
    solver_str = str(solver_id)
    if "lns" in solver_str or solver_id == ADAPTIVE_LNS_MATCHED_SOLVER_ID:
        if proof_status == "PROVEN_OPTIMAL":
            return False, RESULT_CLASS_FAILED, "ANTI_ELEVATION_VIOLATION"
        if solver_status == "FEASIBLE" and proof_status == "NONE":
            return True, RESULT_CLASS_FEASIBLE, None
        if proof_status != "NONE":
            return False, RESULT_CLASS_FAILED, "INVALID_PROOF_STATUS"
        return False, RESULT_CLASS_FAILED, f"INVALID_STATUS_{solver_status}"

    if solver_id == CP_SAT_SOLVER_ID:
        if solver_status == "OPTIMAL" and proof_status == "PROVEN_OPTIMAL":
            return True, RESULT_CLASS_PROVEN_OPTIMAL, None
        if solver_status == "FEASIBLE" and proof_status == "NONE":
            return True, RESULT_CLASS_FEASIBLE, None
        if solver_status in ("OPTIMAL", "FEASIBLE"):
            return False, RESULT_CLASS_FAILED, "INVALID_PROOF_STATUS"
        return False, RESULT_CLASS_FAILED, f"INVALID_STATUS_{solver_status}"

    return False, RESULT_CLASS_FAILED, "UNSUPPORTED_SOLVER"


class ExperimentAuthorizationError(PermissionError):
    """108 koşuluk deney açık insan onayı olmadan çalıştırılamaz."""
    pass


def build_108_experiment_plan(
    scales: Tuple[int, ...] = P6_S5_S2_SCALES,
    profiles: Tuple[str, ...] = P6_S5_S2_PROFILES,
    instance_seeds: Tuple[int, ...] = P6_S5_S2_INSTANCE_SEEDS,
    solver_seeds: Tuple[int, ...] = P6_S5_S2_SOLVER_SEEDS,
    solvers: Tuple[Tuple[str, str], ...] = P6_S5_S2_SOLVERS,
) -> Dict[str, Any]:
    """108 koşuluk deney planını ve 27 problem örneğinin metaverilerini oluşturur."""
    instances: Dict[str, Dict[str, Any]] = {}
    for n in scales:
        for prof in profiles:
            for s_inst in instance_seeds:
                prob = make_cra_two_axis_problem(num_tasks=n, profile=prof, instance_seed=s_inst)
                prob_id = prob["problem_id"]
                instances[prob_id] = {
                    "problem_id": prob_id,
                    "n_tasks": n,
                    "profile": prof,
                    "instance_seed": s_inst,
                    "sha256": prob["sha256"],
                    "problem_dict": prob,
                }

    matrix: List[Dict[str, Any]] = []
    run_idx = 1
    for n in scales:
        for prof in profiles:
            for s_inst in instance_seeds:
                prob_id = f"cra_n{n:02d}_{prof}_inst{s_inst}"
                for s_solver in solver_seeds:
                    for s_id, s_lbl in solvers:
                        matrix.append({
                            "run_index": run_idx,
                            "problem_id": prob_id,
                            "n_tasks": n,
                            "difficulty_profile": prof,
                            "instance_seed": s_inst,
                            "solver": s_id,
                            "solver_label": s_lbl,
                            "solver_seed": s_solver,
                        })
                        run_idx += 1

    return {
        "num_scales": len(scales),
        "num_profiles": len(profiles),
        "num_instance_seeds": len(instance_seeds),
        "num_solver_seeds": len(solver_seeds),
        "num_solvers": len(solvers),
        "total_instances": len(instances),
        "total_runs": len(matrix),
        "instances": instances,
        "matrix": matrix,
    }


def generate_mock_run_result(
    record_plan: Dict[str, Any],
    problem_dict: Dict[str, Any],
    time_limit: float = 5.0,
    fail_injection: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Deterministik sentetik mock sonucu üretir (gerçek çözücü çalıştırmaz).
    Regresyon testleri ve kuru çalışma kontrolleri için kullanılır.
    """
    prob_id = record_plan["problem_id"]
    n_tasks = record_plan["n_tasks"]
    prof = record_plan["difficulty_profile"]
    inst_seed = record_plan["instance_seed"]
    s_id = record_plan["solver"]
    s_lbl = record_plan["solver_label"]
    s_seed = record_plan["solver_seed"]
    inst_sha256 = problem_dict["sha256"]

    if fail_injection == "timeout":
        return {
            "problem_id": prob_id,
            "instance_seed": inst_seed,
            "instance_sha256": inst_sha256,
            "n_tasks": n_tasks,
            "difficulty_profile": prof,
            "solver": s_id,
            "solver_label": s_lbl,
            "solver_seed": s_seed,
            "status_code": 504,
            "is_feasible": False,
            "validation_status": "TIMEOUT",
            "solver_status": "TIMEOUT",
            "proof_status": "NONE",
            "result_class": RESULT_CLASS_FAILED,
            "evidence_class": SYNTHETIC_MOCK_EVIDENCE_CLASS,
            "cost": None,
            "solver_wall_seconds": time_limit,
            "http_latency_ms": (time_limit + 0.5) * 1000.0,
            "real_uvicorn_latency_ms": "NOT_RUN",
            "testclient_latency_ms": (time_limit + 0.5) * 1000.0,
            "timed_out": True,
            "error_code": "SOLVER_TIMEOUT",
            "memory_usage": "NOT_MEASURED",
            "primary_measurement_client": "MOCK (synthetic failure injection; no real solver run)",
            "http_latency_source": "synthetic mock dispatch",
            "solver_time_source": "synthetic mock wall-clock",
            "memory_source": "RLIMIT_AS 512 MiB enforced; marked NOT_MEASURED in mock mode",
        }

    if fail_injection == "500":
        return {
            "problem_id": prob_id,
            "instance_seed": inst_seed,
            "instance_sha256": inst_sha256,
            "n_tasks": n_tasks,
            "difficulty_profile": prof,
            "solver": s_id,
            "solver_label": s_lbl,
            "solver_seed": s_seed,
            "status_code": 500,
            "is_feasible": False,
            "validation_status": "ERROR",
            "solver_status": "FAILED",
            "proof_status": "NONE",
            "result_class": RESULT_CLASS_FAILED,
            "evidence_class": SYNTHETIC_MOCK_EVIDENCE_CLASS,
            "cost": None,
            "solver_wall_seconds": None,
            "http_latency_ms": 10.0,
            "real_uvicorn_latency_ms": "NOT_RUN",
            "testclient_latency_ms": 10.0,
            "timed_out": False,
            "error_code": "HTTP_500",
            "memory_usage": "NOT_MEASURED",
            "primary_measurement_client": "MOCK (synthetic failure injection; no real solver run)",
            "http_latency_source": "synthetic mock dispatch",
            "solver_time_source": "synthetic mock wall-clock",
            "memory_source": "RLIMIT_AS 512 MiB enforced; marked NOT_MEASURED in mock mode",
        }

    # Sentetik gerçekçi maliyet ve süre üretimi
    base_cost = n_tasks * 35.0 + (inst_seed % 10) * 12.0
    if prof == "tight_constrained":
        base_cost *= 1.35
    elif prof == "heterogeneous_bottleneck":
        base_cost *= 1.15

    if s_id == CP_SAT_SOLVER_ID:
        cost = round(base_cost, 2)
        solver_status = "OPTIMAL"
        proof_status = "PROVEN_OPTIMAL"
        result_class = RESULT_CLASS_PROVEN_OPTIMAL
        wall_sec = round(0.01 + (n_tasks / 100.0) * 0.05, 4)
    else:
        # LNS: Sezgisel çözüm (optimumdan biraz daha yüksek maliyet, PROVEN_OPTIMAL ASLA olamaz)
        cost = round(base_cost * 1.03 + (s_seed % 5), 2)
        solver_status = "FEASIBLE"
        proof_status = "NONE"
        result_class = RESULT_CLASS_FEASIBLE
        wall_sec = round(0.02 + (n_tasks / 100.0) * 0.08, 4)

    return {
        "problem_id": prob_id,
        "instance_seed": inst_seed,
        "instance_sha256": inst_sha256,
        "n_tasks": n_tasks,
        "difficulty_profile": prof,
        "solver": s_id,
        "solver_label": s_lbl,
        "solver_seed": s_seed,
        "status_code": 200,
        "is_feasible": True,
        "validation_status": "VALID",
        "solver_status": solver_status,
        "proof_status": proof_status,
        "result_class": result_class,
        "evidence_class": SYNTHETIC_MOCK_EVIDENCE_CLASS,
        "cost": cost,
        "solver_wall_seconds": wall_sec,
        "http_latency_ms": round(wall_sec * 1000.0 + 5.0, 2),
        "real_uvicorn_latency_ms": "NOT_RUN",
        "testclient_latency_ms": round(wall_sec * 1000.0 + 5.0, 2),
        "timed_out": False,
        "error_code": None,
        "memory_usage": "NOT_MEASURED",
        "primary_measurement_client": "MOCK (deterministic synthetic harness; no real solver run)",
        "http_latency_source": "synthetic mock dispatch",
        "solver_time_source": "synthetic deterministic wall-clock",
        "memory_source": "RLIMIT_AS 512 MiB enforced; marked NOT_MEASURED in mock mode",
    }


def build_solve_payload(
    problem_dict: Dict[str, Any],
    solver: str,
    solver_seed: int,
    time_limit: float = 5.0,
) -> Dict[str, Any]:
    """
    qit_solver.api POST /v1/solve uç noktası için istek yükünü (payload) oluşturur.
    İstemci sözleşmesini qit_solver.api arayüzünden türetir.
    """
    if solver not in (CP_SAT_SOLVER_ID, ADAPTIVE_LNS_MATCHED_SOLVER_ID):
        raise ValueError(f"Desteklenmeyen çözücü: {solver}")

    payload: Dict[str, Any] = {
        "problem": problem_dict,
        "solver": solver,
        "include_evidence": True,
    }
    if solver == CP_SAT_SOLVER_ID:
        payload["cp_sat"] = {
            "time_limit": time_limit,
            "random_seed": solver_seed,
        }
    elif solver == ADAPTIVE_LNS_MATCHED_SOLVER_ID:
        payload["adaptive_lns"] = {
            "budget": 50,
            "time_limit": time_limit,
            "mode": "adaptive_k4_k6",
            "policy": "high_cost_priority",
            "seed": solver_seed,
        }
    return payload


@contextlib.contextmanager
def start_isolated_uvicorn_server(
    host: str = "127.0.0.1",
    port: Optional[int] = None,
    worktree_root: Optional[Path] = None,
    startup_timeout_sec: float = 6.0,
    rlimit_as_bytes: int = 512 * 1024 * 1024,
    diagnostics_collector: Optional[Dict[str, Any]] = None,
) -> Generator[Optional[str], None, None]:
    """
    127.0.0.1 üzerinde tek worker Uvicorn HTTP sunucusunu izole bir alt-süreçte başlatır.

    Güvenlik ve Yürütücü Sözleşmesi (S2B-03, #205 pilot modeli):
    - localhost 127.0.0.1, tek worker, izole subprocess.
    - RLIMIT_AS 512 MiB sanal bellek tavanı çözücü worker alt-sürecine uygulanır
      (`qit_solver/http_execution.py`, `QIT_HTTP_SOLVER_MEMORY_MB`); değer miras alınan ortamdan
      bağımsız olarak açıkça 512 yazılır. Uvicorn sürecine RLIMIT_AS uygulanmaz: OR-Tools import'u
      ~944 MiB sanal adres alanı ister ve 512 MiB altında sunucu başlayamaz. Bu, P6/S1 ve P6/S4
      gerçek HTTP koşularının ve kontrollü yerel pilotun yapılandırmasıdır.
    - `rlimit_as_bytes` worker sınırıdır; ortak bellek kapısı (`validate_server_execution_guard`)
      512 MiB dışındaki her değeri Popen öncesinde fail-closed reddeder.
    - Port readiness (/health) denetimi, startup timeout ve crash tespiti.
    - İşlem bitiminde veya hata anında fail-closed güvenli sonlandırma (terminate -> kill).
    - #197 B4: Uvicorn stderr'i DEVNULL yerine geçici dosyaya yazılır. Açılış sonucu (`ready`,
      `early_crash`, `timed_out`, `exit_code`, `startup_elapsed_sec`) ve stderr'in yalnız son
      2048 baytı `diagnostics_collector` sözlüğüne yazılır; dosyanın tamamı belleğe okunmaz.
    """
    try:
        validate_server_execution_guard(rlimit_as_bytes, None)
    except SmokeResourceGuardError as exc:
        raise RuntimeError(f"[FAIL-CLOSED S2B-03] {exc}") from exc

    diag: Dict[str, Any] = diagnostics_collector if diagnostics_collector is not None else {}
    diag.clear()
    diag.update(
        {
            "ready": False,
            "early_crash": False,
            "timed_out": False,
            "exit_code": None,
            "startup_elapsed_sec": 0.0,
            "stderr_tail": "",
        }
    )

    if worktree_root is None:
        worktree_root = REPO_ROOT

    if port is None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind((host, 0))
            port = s.getsockname()[1]

    env = os.environ.copy()
    env["PYTHONPATH"] = str(worktree_root) + ":" + env.get("PYTHONPATH", "")
    env["QIT_HTTP_SOLVER_MEMORY_MB"] = str(rlimit_as_bytes // (1024 * 1024))

    stderr_file = tempfile.TemporaryFile()
    start_time = time.monotonic()

    def _stderr_tail() -> str:
        try:
            stderr_file.flush()
            stderr_file.seek(0, os.SEEK_END)
            size = stderr_file.tell()
            stderr_file.seek(max(0, size - STARTUP_STDERR_TAIL_BYTES))
            raw = stderr_file.read(STARTUP_STDERR_TAIL_BYTES)
            return raw.decode("utf-8", errors="replace").strip()
        except Exception:
            return ""

    try:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "qit_solver.api:app",
                "--host",
                host,
                "--port",
                str(port),
                "--workers",
                "1",
                "--log-level",
                "warning",
            ],
            stdout=subprocess.DEVNULL,
            stderr=stderr_file,
            env=env,
        )
    except Exception as exc:
        sys.stderr.write(f"[FAIL-CLOSED] Uvicorn alt-süreci başlatılamadı: {exc}\n")
        diag["popen_error"] = f"{type(exc).__name__}: {exc}"
        stderr_file.close()
        yield None
        return

    base_url = f"http://{host}:{port}"
    ready = False
    early_crash = False
    deadline = start_time + startup_timeout_sec

    try:
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                # Alt süreç erken çöktü
                early_crash = True
                break
            try:
                with urllib.request.urlopen(f"{base_url}/health", timeout=0.5) as resp:
                    if resp.status == 200:
                        ready = True
                        break
            except Exception:
                pass
            time.sleep(0.1)

        diag.update(
            {
                "ready": ready,
                "early_crash": early_crash,
                "timed_out": bool(not ready and not early_crash),
                "exit_code": proc.poll(),
                "startup_elapsed_sec": round(time.monotonic() - start_time, 3),
                "stderr_tail": "" if ready else _stderr_tail(),
            }
        )

        if not ready:
            yield None
        else:
            yield base_url
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        # Koşu süresince sunucunun yazdığı son uyarılar da (en fazla 2048 bayt) kayda geçer.
        diag["stderr_tail_at_shutdown"] = _stderr_tail()
        try:
            stderr_file.close()
        except Exception:
            pass


def http_post_solve_request(
    server_url: str,
    payload: Dict[str, Any],
    timeout: float = 35.0,
) -> Tuple[int, Dict[str, Any], float, bool, Optional[str]]:
    """
    Gerçek Uvicorn sunucusuna HTTP POST /v1/solve isteği gönderir ve istemci RTT gecikmesini ölçer.

    Güvenlik ve Ölçüm Kuralı (S2B-03):
    - RTT ölçümü resp.read() ile yanıt gövdesinin tamamı okunduktan sonra sonlandırılır.
    - Tüm yanıtın aktarım süresi ağ RTT'sine dahil edilir.

    Dönüş:
    (status_code, body, elapsed_ms, timed_out, error_code)
    """
    url = f"{server_url.rstrip('/')}/v1/solve"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "Host": "127.0.0.1"},
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw_bytes = resp.read()
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            try:
                body = json.loads(raw_bytes.decode("utf-8"))
            except Exception:
                return 502, {"error": {"code": "MALFORMED_RESPONSE", "message": "Geçersiz JSON yanıtı"}}, elapsed_ms, False, "MALFORMED_RESPONSE"
            return resp.status, body, elapsed_ms, False, None
    except urllib.error.HTTPError as e:
        try:
            raw_err = e.read()
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            body = json.loads(raw_err.decode("utf-8"))
        except Exception:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            body = {"error": {"code": f"HTTP_{e.code}", "message": str(e)}}
        err_code = body.get("error", {}).get("code") or f"HTTP_{e.code}"
        return e.code, body, elapsed_ms, False, err_code
    except urllib.error.URLError as e:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        timed_out = isinstance(e.reason, socket.timeout) or "timed out" in str(e.reason).lower()
        err_code = "SOLVER_TIMEOUT" if timed_out else "CONNECTION_ERROR"
        body = {"error": {"code": err_code, "message": str(e.reason)}}
        return 504 if timed_out else 500, body, elapsed_ms, timed_out, err_code
    except (socket.timeout, TimeoutError):
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return 504, {"error": {"code": "SOLVER_TIMEOUT", "message": "Socket zaman aşımı"}}, elapsed_ms, True, "SOLVER_TIMEOUT"
    except Exception as e:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return 500, {"error": {"code": "REQUEST_FAILED", "message": str(e)}}, elapsed_ms, False, "REQUEST_FAILED"


def parse_solve_response(
    response_status: Optional[int],
    response_body: Dict[str, Any],
    record_plan: Dict[str, Any],
    problem_dict: Dict[str, Any],
    latency_ms: Optional[float],
    timed_out: bool,
    error_code: Optional[str] = None,
    is_mock: bool = False,
    is_blocked: bool = False,
) -> Dict[str, Any]:
    """
    /v1/solve HTTP yanıtını ayrıştırır ve kanonik kayıt sözlüğünü üretir.

    Güvenlik ve Ayrım Kuralı (S2B-04):
    - Anti-elevation: LNS asla PROVEN_OPTIMAL olamaz.
    - Tutarlılık: status_code == 200 gelse dahi maliyet, çözücü süresi veya proof_status
      alanları eksik veya tutarsızsa başarılı kanıt sayılmaz (FAIL/NOT_RUN, REAL_NETWORK_FAILURE).
    """
    prob_id = record_plan["problem_id"]
    n_tasks = record_plan["n_tasks"]
    prof = record_plan["difficulty_profile"]
    inst_seed = record_plan["instance_seed"]
    s_id = record_plan["solver"]
    s_lbl = record_plan["solver_label"]
    s_seed = record_plan["solver_seed"]
    inst_sha256 = problem_dict["sha256"]

    if is_blocked:
        return {
            "problem_id": prob_id,
            "instance_seed": inst_seed,
            "instance_sha256": inst_sha256,
            "n_tasks": n_tasks,
            "difficulty_profile": prof,
            "solver": s_id,
            "solver_label": s_lbl,
            "solver_seed": s_seed,
            "status_code": None,
            "is_feasible": False,
            "validation_status": "NOT_RUN",
            "solver_status": "NOT_RUN",
            "proof_status": "NONE",
            "result_class": RESULT_CLASS_NOT_RUN,
            "evidence_class": "NOT_RUN",
            "cost": None,
            "solver_wall_seconds": None,
            "http_latency_ms": None,
            "real_uvicorn_latency_ms": "NOT_RUN",
            "testclient_latency_ms": "NOT_RUN",
            "timed_out": False,
            "error_code": error_code or "BLOCKED_BY_PREVIOUS_FAILURE",
            "memory_usage": "NOT_MEASURED",
            "primary_measurement_client": "NOT_RUN (blocked by previous failure)",
            "http_latency_source": "none (blocked execution)",
            "solver_time_source": "none (blocked execution)",
            "memory_source": (
                "NOT_MEASURED (mock/synthetic mode; no isolated subprocess)"
                if is_mock
                else "RLIMIT_AS 512 MiB enforced; marked NOT_MEASURED"
            ),
        }

    if response_status == 200:
        raw_val_status = response_body.get("validation_status", "UNKNOWN")
        raw_sol_status = response_body.get("solver_status", "UNKNOWN")
        evidence = response_body.get("evidence", {})
        if not isinstance(evidence, dict):
            evidence = {}
        raw_proof_status = evidence.get("proof_status", "NONE")
        raw_cost = response_body.get("objective_value")
        raw_wall = evidence.get("solver_wall_seconds")

        valid_cost = _is_finite_number(raw_cost)
        valid_wall = _is_valid_wall_seconds(raw_wall)

        # Anti-elevation kontrolü: LNS asla PROVEN_OPTIMAL olamaz
        if ("lns" in str(s_id) or s_id == ADAPTIVE_LNS_MATCHED_SOLVER_ID) and raw_proof_status == "PROVEN_OPTIMAL":
            val_status = "ERROR"
            sol_status = "FAILED"
            proof_status = "NONE"
            result_class = RESULT_CLASS_FAILED
            error_code = "ANTI_ELEVATION_VIOLATION"
            is_feas = False
            cost = raw_cost if valid_cost else None
            sec_round = round(float(raw_wall), 4) if valid_wall else None
        else:
            # S2B-04 & Issue #220: HTTP 200 + VALID + sonlu maliyet/süre + tutarlı solver/proof eşleşmesi zorunlu
            valid_val = raw_val_status == "VALID"
            combo_ok, combo_result_class, combo_err = _classify_solver_outcome(
                s_id, raw_sol_status, raw_proof_status
            )

            if not (valid_cost and valid_wall and valid_val and combo_ok):
                val_status = "ERROR"
                sol_status = "FAILED"
                proof_status = "NONE"
                result_class = RESULT_CLASS_FAILED
                is_feas = False
                cost = raw_cost if valid_cost else None
                sec_round = round(float(raw_wall), 4) if valid_wall else None
                if not error_code:
                    if not valid_cost:
                        error_code = "MISSING_OR_INVALID_COST"
                    elif not valid_wall:
                        error_code = "MISSING_OR_INVALID_SOLVER_WALL_SECONDS"
                    elif not valid_val:
                        error_code = f"INVALID_STATUS_{raw_val_status}_{raw_sol_status}"
                    else:
                        error_code = combo_err or f"INVALID_STATUS_{raw_val_status}_{raw_sol_status}"
            else:
                val_status = raw_val_status
                sol_status = raw_sol_status
                proof_status = raw_proof_status
                result_class = combo_result_class
                is_feas = True
                cost = raw_cost
                sec_round = round(float(raw_wall), 4)

        ev_class = SYNTHETIC_MOCK_EVIDENCE_CLASS if is_mock else (REAL_NETWORK_EVIDENCE_CLASS if is_feas else REAL_NETWORK_FAILURE_CLASS)
    else:
        val_status = "TIMEOUT" if timed_out else "ERROR"
        sol_status = "TIMEOUT" if timed_out else "FAILED"
        proof_status = "NONE"
        result_class = RESULT_CLASS_FAILED
        cost = None
        solver_wall_sec = None
        sec_round = None
        is_feas = False
        ev_class = SYNTHETIC_MOCK_EVIDENCE_CLASS if is_mock else REAL_NETWORK_FAILURE_CLASS
        if not error_code:
            error_code = response_body.get("error", {}).get("code") or (
                "SOLVER_TIMEOUT" if timed_out else f"HTTP_{response_status}"
            )

    client_desc = (
        "MOCK (deterministic synthetic harness; no real solver run)"
        if is_mock
        else "Real Uvicorn HTTP (127.0.0.1)"
    )
    http_source_desc = (
        "synthetic mock dispatch"
        if is_mock
        else "urllib.request client-side wall-clock RTT over 127.0.0.1 TCP socket"
    )
    solver_source_desc = (
        "synthetic deterministic wall-clock"
        if is_mock
        else "evidence.solver_wall_seconds from isolated Linux subprocess"
    )
    memory_source_desc = (
        "NOT_MEASURED (mock/synthetic mode; no isolated subprocess)"
        if is_mock
        else "RLIMIT_AS 512 MiB enforced; HTTP response schema does not include RSS, marked NOT_MEASURED"
    )

    return {
        "problem_id": prob_id,
        "instance_seed": inst_seed,
        "instance_sha256": inst_sha256,
        "n_tasks": n_tasks,
        "difficulty_profile": prof,
        "solver": s_id,
        "solver_label": s_lbl,
        "solver_seed": s_seed,
        "status_code": response_status,
        "is_feasible": is_feas,
        "validation_status": val_status,
        "solver_status": sol_status,
        "proof_status": proof_status,
        "result_class": result_class,
        "evidence_class": ev_class,
        "cost": cost,
        "solver_wall_seconds": sec_round,
        "http_latency_ms": round(latency_ms, 2) if latency_ms is not None else None,
        "real_uvicorn_latency_ms": round(latency_ms, 2) if (not is_mock and latency_ms is not None) else "NOT_RUN",
        "testclient_latency_ms": round(latency_ms, 2) if is_mock else "NOT_RUN",
        "timed_out": timed_out,
        "error_code": error_code,
        "memory_usage": "NOT_MEASURED",
        "primary_measurement_client": client_desc,
        "http_latency_source": http_source_desc,
        "solver_time_source": solver_source_desc,
        "memory_source": memory_source_desc,
    }


def verify_mock_negative_capabilities_contract(
    mock_post_fn: Optional[Callable[[Dict[str, Any]], Tuple[int, Dict[str, Any]]]] = None,
) -> Dict[str, Any]:
    """
    Negatif senaryolar (PMS problemi ve n<=4 küçük CRA) için 422 UNSUPPORTED_CAPABILITY sözleşmesini
    yalnız sentetik/mock mekanizmasıyla test eder (gerçek HTTP/Uvicorn ÇALIŞTIRILMAZ).
    """
    neg_pms = make_negative_pms_problem()
    neg_small = make_negative_small_cra_problem()

    def _default_mock_post(payload: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
        prob = payload.get("problem", {})
        ptype = prob.get("problem_type")
        tasks = prob.get("tasks", [])
        if ptype != "constrained_resource_allocation":
            return 422, {"error": {"code": "UNSUPPORTED_CAPABILITY", "message": "Yalnız constrained_resource_allocation desteklenir"}}
        if len(tasks) <= 4:
            return 422, {"error": {"code": "UNSUPPORTED_CAPABILITY", "message": "Adaptive LNS için n > 4 gereklidir"}}
        return 200, {"validation_status": "VALID", "solver_status": "FEASIBLE"}

    post_fn = mock_post_fn or _default_mock_post

    # 1. Negatif PMS
    p1 = {"problem": neg_pms, "solver": ADAPTIVE_LNS_MATCHED_SOLVER_ID}
    c1, b1 = post_fn(p1)
    pass1 = (c1 == 422 and b1.get("error", {}).get("code") == "UNSUPPORTED_CAPABILITY")

    # 2. Negatif n <= 4
    p2 = {"problem": neg_small, "solver": ADAPTIVE_LNS_MATCHED_SOLVER_ID}
    c2, b2 = post_fn(p2)
    pass2 = (c2 == 422 and b2.get("error", {}).get("code") == "UNSUPPORTED_CAPABILITY")

    return {
        "all_passed": pass1 and pass2,
        "scenarios": [
            {
                "name": "PMS_parallel_machine_scheduling_adaptive_lns",
                "status_code": c1,
                "error_code": b1.get("error", {}).get("code"),
                "passed": pass1,
            },
            {
                "name": "Small_CRA_n_le_4_adaptive_lns",
                "status_code": c2,
                "error_code": b2.get("error", {}).get("code"),
                "passed": pass2,
            },
        ],
    }


PROVENANCE_PACKAGES = ("ortools", "fastapi", "uvicorn", "pydantic", "numpy")


def _read_first_matching_line(path: str, prefix: str) -> Optional[str]:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith(prefix):
                    return line.split(":", 1)[1].strip()
    except OSError:
        return None
    return None


def collect_run_provenance(repo_root: Optional[Path] = None) -> Dict[str, Any]:
    """#197 B2: Gerçek koşunun kod, ortam ve donanım kökenini toplar.

    Ağ erişimi yapmaz; yalnız yerel git, `importlib.metadata`, `platform` ve `/proc` okur.
    Okunamayan her alan tahmin edilmez, `"UNKNOWN"` olarak kaydedilir.
    """
    root = repo_root or REPO_ROOT

    def _git(*args: str) -> Optional[str]:
        try:
            res = subprocess.run(
                ["git", "-C", str(root), *args],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return res.stdout.strip() if res.returncode == 0 else None

    head = _git("rev-parse", "HEAD")
    porcelain = _git("status", "--porcelain")

    packages: Dict[str, str] = {}
    for name in PROVENANCE_PACKAGES:
        try:
            packages[name] = importlib_metadata.version(name)
        except importlib_metadata.PackageNotFoundError:
            packages[name] = "NOT_INSTALLED"
        except Exception:
            packages[name] = "UNKNOWN"

    mem_kb = _read_first_matching_line("/proc/meminfo", "MemTotal")
    mem_total_mib: Any = "UNKNOWN"
    if mem_kb:
        try:
            mem_total_mib = int(mem_kb.split()[0]) // 1024
        except (ValueError, IndexError):
            mem_total_mib = "UNKNOWN"

    return {
        "git_head_sha": head or "UNKNOWN",
        "git_worktree_clean": (porcelain == "") if porcelain is not None else "UNKNOWN",
        "git_dirty_paths": (len(porcelain.splitlines()) if porcelain else 0) if porcelain is not None else "UNKNOWN",
        "python_version": platform.python_version(),
        "python_executable": sys.executable,
        "packages": packages,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_model": _read_first_matching_line("/proc/cpuinfo", "model name") or "UNKNOWN",
        "cpu_count_logical": os.cpu_count() or "UNKNOWN",
        "mem_total_mib": mem_total_mib,
        "started_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def build_execution_order(
    matrix: List[Dict[str, Any]],
    counterbalance: bool,
    solver_seeds: Tuple[int, ...] = P6_S5_S2_SOLVER_SEEDS,
) -> List[int]:
    """#197 B3: Matristeki koşuların yürütme sırasını (0 tabanlı matris indeksleri) döndürür.

    - counterbalance=False: plan sırası (her eşleşmede CP-SAT önce).
    - counterbalance=True: aynı (problem_id, solver_seed) grubundaki iki çözücü, çözücü tohumunun
      `solver_seeds` içindeki sırası tek ise ters çevrilir (ör. 42 → CP-SAT önce, 52 → LNS önce).
      Ölçek sırası korunur; bu yüzden ölçek durdurma kuralı değişmez. `run_index` plan indeksidir
      ve değişmez; yürütme konumu kayıtlarda ayrıca `execution_position` olarak tutulur.
    """
    order = list(range(len(matrix)))
    if not counterbalance:
        return order

    seed_rank = {s: i for i, s in enumerate(solver_seeds)}
    result: List[int] = []
    i = 0
    while i < len(matrix):
        key = (matrix[i]["problem_id"], matrix[i]["solver_seed"])
        j = i
        while j < len(matrix) and (matrix[j]["problem_id"], matrix[j]["solver_seed"]) == key:
            j += 1
        group = list(range(i, j))
        if seed_rank.get(matrix[i]["solver_seed"], 0) % 2 == 1:
            group.reverse()
        result.extend(group)
        i = j
    return result


def run_108_benchmark(
    mock: bool = False,
    authorize_run: bool = False,
    confirm_real_run: bool = False,
    time_limit: float = 5.0,
    server_url: Optional[str] = None,
    http_post_fn: Optional[Callable[[str, Dict[str, Any], float], Tuple[int, Dict[str, Any], float, bool, Optional[str]]]] = None,
    fail_injection_map: Optional[Dict[int, str]] = None,
    stop_on_scale_failure: bool = True,
    progress_callback: Optional[Callable[[int, int, Dict[str, Any]], None]] = None,
    counterbalance_order: bool = False,
    provenance_fn: Optional[Callable[[], Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    108 koşuluk deney matrisini çalıştırır.

    Güvenlik Kuralı:
    mock=False ve (authorize_run=False veya confirm_real_run=False) ise yürütme kesinlikle
    reddedilir (ExperimentAuthorizationError).
    """
    if not mock and (not authorize_run or not confirm_real_run):
        raise ExperimentAuthorizationError(
            "P6/S5/S2 108 koşuluk deney BLOCKED / AWAITING_HUMAN_APPROVAL durumundadır.\n"
            "Ajanlar gerçek deneyi otomatik olarak çalıştıramaz.\n"
            "Gerçek çalıştırma için insanın açık onayı, --authorize-run ve --confirm-real-run bayrakları zorunludur.\n"
            "Kod altyapısı ve test doğrulaması için --mock veya --dry-run kullanın."
        )

    plan = build_108_experiment_plan()
    matrix = plan["matrix"]
    instances = plan["instances"]
    total_runs = len(matrix)

    records: List[Dict[str, Any]] = []
    # P6S3-01: Enjekte edilen http_post_fn gerçek ağ/Uvicorn kanıtı üretmez; sentetik/mock sınıflandırılır.
    is_injected_http = (not mock) and (http_post_fn is not None)
    is_synthetic_run = bool(mock or is_injected_http)
    evidence_provenance = (
        "SYNTHETIC_MOCK"
        if mock
        else ("INJECTED_HTTP_POST_MOCK" if is_injected_http else "REAL_UVICORN_HTTP")
    )

    # #197 B2: Yürütme yolunda kod/ortam/donanım kökeni koşu başında toplanır (mock çıktısı değişmez).
    provenance: Optional[Dict[str, Any]] = None
    if not mock:
        try:
            provenance = (provenance_fn or collect_run_provenance)()
        except Exception as exc:  # köken toplanamazsa koşu durmaz ama hata kayda geçer
            provenance = {"collection_error": f"{type(exc).__name__}: {exc}"}

    # #197 B3: Yürütme sırası (plan sırası veya çözücü tohumuna göre dengelenmiş)
    use_counterbalance = bool(counterbalance_order and not mock)
    execution_order = build_execution_order(matrix, use_counterbalance)
    # #197 B4: Bu çağrı sunucuyu kendisi başlattıysa açılış tanılaması
    server_startup: Optional[Dict[str, Any]] = None

    if mock:
        for idx, item in enumerate(matrix, start=1):
            prob_id = item["problem_id"]
            prob_entry = instances[prob_id]
            problem_dict = prob_entry["problem_dict"]
            fail_inj = fail_injection_map.get(idx) if fail_injection_map else None

            rec = generate_mock_run_result(
                record_plan=item,
                problem_dict=problem_dict,
                time_limit=time_limit,
                fail_injection=fail_inj,
            )
            rec["run_index"] = idx
            records.append(rec)
            if progress_callback:
                progress_callback(idx, total_runs, rec)
    else:
        # Yürütme yolu (gerçek HTTP Uvicorn veya enjekte edilen sentetik http_post_fn)
        post_fn = http_post_fn or http_post_solve_request

        if server_url is None and http_post_fn is None:
            server_startup = {}
            server_cm = start_isolated_uvicorn_server(diagnostics_collector=server_startup)
        else:
            @contextlib.contextmanager
            def _dummy_server_cm():
                yield server_url or "http://127.0.0.1:8000"
            server_cm = _dummy_server_cm()

        with server_cm as active_url:
            if active_url is None:
                # Sunucu başlatılamadı: Tüm 108 koşuyu FAIL/NOT_RUN olarak işaretle (fail-closed)
                for idx, item in enumerate(matrix, start=1):
                    prob_id = item["problem_id"]
                    prob_entry = instances[prob_id]
                    rec = parse_solve_response(
                        response_status=None,
                        response_body={},
                        record_plan=item,
                        problem_dict=prob_entry["problem_dict"],
                        latency_ms=None,
                        timed_out=False,
                        error_code="UVICORN_STARTUP_FAILED",
                        is_mock=is_synthetic_run,
                        is_blocked=True,
                    )
                    rec["run_index"] = idx
                    rec["execution_position"] = None
                    records.append(rec)
                    if progress_callback:
                        progress_callback(idx, total_runs, rec)
            else:
                scale_blocked = False
                blocked_at_scale: Optional[int] = None

                for pos, matrix_idx in enumerate(execution_order, start=1):
                    item = matrix[matrix_idx]
                    idx = matrix_idx + 1
                    prob_id = item["problem_id"]
                    prob_entry = instances[prob_id]
                    problem_dict = prob_entry["problem_dict"]
                    n_tasks = item["n_tasks"]

                    if stop_on_scale_failure and scale_blocked and (blocked_at_scale is not None and n_tasks >= blocked_at_scale):
                        rec = parse_solve_response(
                            response_status=None,
                            response_body={},
                            record_plan=item,
                            problem_dict=problem_dict,
                            latency_ms=None,
                            timed_out=False,
                            error_code="BLOCKED_BY_PREVIOUS_FAILURE",
                            is_mock=is_synthetic_run,
                            is_blocked=True,
                        )
                    else:
                        payload = build_solve_payload(
                            problem_dict=problem_dict,
                            solver=item["solver"],
                            solver_seed=item["solver_seed"],
                            time_limit=time_limit,
                        )
                        status_code, body, lat_ms, timed_out, err_code = post_fn(
                            active_url,
                            payload,
                            timeout=time_limit + 10.0,
                        )
                        rec = parse_solve_response(
                            response_status=status_code,
                            response_body=body,
                            record_plan=item,
                            problem_dict=problem_dict,
                            latency_ms=lat_ms,
                            timed_out=timed_out,
                            error_code=err_code,
                            is_mock=is_synthetic_run,
                        )
                        if not rec["is_feasible"] or rec["validation_status"] != "VALID" or rec["status_code"] != 200:
                            if stop_on_scale_failure and not scale_blocked:
                                scale_blocked = True
                                blocked_at_scale = n_tasks

                    rec["run_index"] = idx
                    rec["execution_position"] = pos
                    records.append(rec)
                    if progress_callback:
                        progress_callback(pos, total_runs, rec)

        # #197 B3: Kayıtlar her zaman plan sırasıyla (run_index) raporlanır; yürütme konumu alanda kalır.
        records.sort(key=lambda r: r["run_index"])

    # S2B-04 & P6S3-01: Gerçek ağ vs sentetik/enjekte yürütme durumuna göre statü ve kanıt sınıfı ayrımı
    if is_synthetic_run:
        has_failure = any(not r.get("is_feasible") or r.get("validation_status") != "VALID" for r in records)
        meta_status = "MOCK_FAIL" if has_failure else "MOCK_VERIFIED"
        ev_class = SYNTHETIC_MOCK_EVIDENCE_CLASS
    else:
        all_not_run = all(r.get("validation_status") == "NOT_RUN" for r in records)
        all_success = all(
            r.get("status_code") == 200
            and r.get("is_feasible") is True
            and r.get("validation_status") == "VALID"
            and _is_finite_number(r.get("cost"))
            and _is_valid_wall_seconds(r.get("solver_wall_seconds"))
            and _classify_solver_outcome(
                r.get("solver"), r.get("solver_status"), r.get("proof_status")
            )[0]
            for r in records
        )
        if all_not_run:
            meta_status = "NOT_RUN"
            ev_class = REAL_NETWORK_FAILURE_CLASS
        elif all_success:
            meta_status = "COMPLETED"
            ev_class = REAL_NETWORK_EVIDENCE_CLASS
        else:
            meta_status = "FAIL"
            ev_class = REAL_NETWORK_FAILURE_CLASS

    # P6S3-02: Tamamlanma statüsü (COMPLETED/MOCK_VERIFIED) ile optimalite kanıtını (PROVEN_OPTIMAL vs FEASIBLE) ayır
    outcome_summary = {
        "proven_optimal_count": sum(
            1 for r in records if r.get("result_class") == RESULT_CLASS_PROVEN_OPTIMAL
        ),
        "cpsat_feasible_unproven_count": sum(
            1
            for r in records
            if r.get("solver") == CP_SAT_SOLVER_ID and r.get("result_class") == RESULT_CLASS_FEASIBLE
        ),
        "lns_feasible_count": sum(
            1
            for r in records
            if r.get("solver") == ADAPTIVE_LNS_MATCHED_SOLVER_ID
            and r.get("result_class") == RESULT_CLASS_FEASIBLE
        ),
        "failed_or_not_run_count": sum(
            1
            for r in records
            if r.get("result_class") not in (RESULT_CLASS_PROVEN_OPTIMAL, RESULT_CLASS_FEASIBLE)
        ),
    }

    run_metadata_extra: Dict[str, Any] = {}
    if not mock:
        if provenance is not None:
            provenance = dict(provenance)
            provenance["finished_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        run_metadata_extra = {
            "execution_order": EXECUTION_ORDER_COUNTERBALANCED if use_counterbalance else EXECUTION_ORDER_PLAN,
            "provenance": provenance,
            "server_startup": server_startup if server_startup is not None else "NOT_APPLICABLE_EXTERNAL_OR_INJECTED",
        }

    return {
        "metadata": {
            **run_metadata_extra,
            "experiment_id": "P6_S5_S2_CPSAT_ADAPTIVE_LNS_108_RUNS",
            "protocol": "P6/S5/S2 Controlled Scale Benchmark",
            "status": meta_status,
            "evidence_class": ev_class,
            "evidence_provenance": evidence_provenance,
            "outcome_summary": outcome_summary,
            "scales": list(P6_S5_S2_SCALES),
            "difficulty_profiles": list(P6_S5_S2_PROFILES),
            "instance_seeds": list(P6_S5_S2_INSTANCE_SEEDS),
            "solver_seeds": list(P6_S5_S2_SOLVER_SEEDS),
            "solvers": [s[0] for s in P6_S5_S2_SOLVERS],
            "total_instances": len(instances),
            "total_runs": len(records),
            "time_limit_sec": time_limit,
            "memory_limit": "512 MiB RLIMIT_AS",
            "is_mock": is_synthetic_run,
            "instances": {
                k: {
                    "problem_id": v["problem_id"],
                    "n_tasks": v["n_tasks"],
                    "profile": v["profile"],
                    "instance_seed": v["instance_seed"],
                    "sha256": v["sha256"],
                }
                for k, v in instances.items()
            },
        },
        "records": records,
    }


def validate_108_matrix_integrity(
    benchmark_result: Dict[str, Any],
    require_execution_success: bool = True,
) -> Dict[str, Any]:
    """
    108 koşuluk deney sonuçlarının eksiksizlik, determinizm, anti-elevation ve
    yürütme başarısı güvencelerini denetler (S2-02).

    İskelet Bütünlüğü (MOCK_VERIFIED):
    - 108 koşunun tamamının mevcudiyeti.
    - 27 tekil problem örneğinin metaveride bulunması.
    - Beklenen 108 tekil (n, profil, instance_seed, solver_seed, solver) kombinasyonunun
      eksiksiz ve tekrarsız olması.
    - Her kaydın instance SHA-256 özetinin metadata ile ve kanonik üreteçle birebir eşleşmesi.
    - Anti-elevation kontrolü (Adaptive LNS asla PROVEN_OPTIMAL olamaz).

    Yürütme Başarısı (GERÇEK_DENEY_BAŞARI):
    - status_code == 200, is_feasible is True, validation_status == "VALID",
      timed_out is False, solver_status in ("OPTIMAL", "FEASIBLE").
    - Hata enjeksiyonları veya başarısız koşular açıkça FAIL/NOT_RUN olarak sınıflandırılır.
    """
    records = benchmark_result.get("records", [])
    metadata = benchmark_result.get("metadata", {})
    is_mock = metadata.get("is_mock", False)

    structural_errors: List[str] = []
    execution_errors: List[str] = []
    failed_runs: List[Dict[str, Any]] = []

    # 1. Koşu sayısı denetimi
    if len(records) != 108:
        structural_errors.append(f"Beklenen 108 koşu, bulunan: {len(records)}")

    # 2. Tekil örnek sayısı denetimi
    instances = metadata.get("instances", {})
    if len(instances) != 27:
        structural_errors.append(f"Beklenen 27 tekil problem örneği, bulunan: {len(instances)}")

    # 3. 108 benzersiz kombinasyonun eksiksizliği ve tekrarsızlığı
    expected_combinations = set()
    for n in P6_S5_S2_SCALES:
        for prof in P6_S5_S2_PROFILES:
            for s_inst in P6_S5_S2_INSTANCE_SEEDS:
                for s_solver in P6_S5_S2_SOLVER_SEEDS:
                    for s_id, _ in P6_S5_S2_SOLVERS:
                        expected_combinations.add((n, prof, s_inst, s_solver, s_id))

    seen_combinations = set()
    duplicate_combinations = set()

    for r in records:
        combo = (
            r.get("n_tasks"),
            r.get("difficulty_profile"),
            r.get("instance_seed"),
            r.get("solver_seed"),
            r.get("solver"),
        )
        if combo in seen_combinations:
            duplicate_combinations.add(combo)
        seen_combinations.add(combo)

    if duplicate_combinations:
        structural_errors.append(
            f"Tekrarlanan koşu kombinasyonu tespit edildi ({len(duplicate_combinations)} adet): {list(duplicate_combinations)[:3]}"
        )

    missing_combos = expected_combinations - seen_combinations
    if missing_combos:
        structural_errors.append(
            f"Eksik koşu kombinasyonları ({len(missing_combos)} adet): {list(missing_combos)[:3]}"
        )

    unexpected_combos = seen_combinations - expected_combinations
    if unexpected_combos:
        structural_errors.append(
            f"Beklenmeyen koşu kombinasyonları ({len(unexpected_combos)} adet): {list(unexpected_combos)[:3]}"
        )

    # 4. Metaveri ve Kanonik SHA-256 Eşitliği
    for pid, inst_meta in instances.items():
        n = inst_meta.get("n_tasks")
        prof = inst_meta.get("profile")
        s_inst = inst_meta.get("instance_seed")
        meta_sha = inst_meta.get("sha256")
        try:
            canon_prob = make_cra_two_axis_problem(num_tasks=n, profile=prof, instance_seed=s_inst)
            if canon_prob["sha256"] != meta_sha:
                structural_errors.append(
                    f"Metadata SHA uyumsuzluğu! {pid}: metadata={meta_sha} != kanonik={canon_prob['sha256']}"
                )
        except Exception as ex:
            structural_errors.append(f"Kanonik problem doğrulama hatası {pid}: {ex}")

    # 5. Koşu düzeyinde SHA ve Anti-elevation kontrolleri
    sha_by_instance: Dict[str, str] = {}
    runs_by_instance: Dict[str, List[Dict[str, Any]]] = {}

    for r in records:
        pid = r.get("problem_id")
        sha = r.get("instance_sha256")
        run_idx = r.get("run_index")

        if pid not in instances:
            structural_errors.append(f"Koşu {run_idx}: Problem {pid} metadata içinde bulunamadı.")
        elif instances[pid].get("sha256") != sha:
            structural_errors.append(
                f"Koşu {run_idx}: Record SHA-256 ile metadata SHA-256 eşleşmiyor ({pid}): {sha} != {instances[pid].get('sha256')}"
            )

        if pid not in sha_by_instance:
            sha_by_instance[pid] = sha
        elif sha_by_instance[pid] != sha:
            structural_errors.append(f"Problem {pid} için koşular arası SHA-256 uyumsuzluğu: {sha} != {sha_by_instance[pid]}")

        runs_by_instance.setdefault(pid, []).append(r)

        # Anti-elevation kontrolü: LNS asla PROVEN_OPTIMAL veya PROVEN_OPTIMAL_RESULT olamaz
        if "lns" in str(r.get("solver")) and (
            r.get("proof_status") == "PROVEN_OPTIMAL"
            or r.get("result_class") == RESULT_CLASS_PROVEN_OPTIMAL
        ):
            structural_errors.append(
                f"Anti-elevation ihlali! Koşu {run_idx}: {r.get('solver_label')} PROVEN_OPTIMAL olamaz."
            )

        # 6. Yürütme Başarısı ve Hata Sınıflandırması
        is_fail = False
        fail_reasons: List[str] = []

        if r.get("status_code") != 200:
            is_fail = True
            fail_reasons.append(f"status_code={r.get('status_code')}")
        if r.get("timed_out") is True:
            is_fail = True
            fail_reasons.append("timed_out=True")
        if r.get("is_feasible") is not True:
            is_fail = True
            fail_reasons.append(f"is_feasible={r.get('is_feasible')}")
        if r.get("validation_status") != "VALID":
            is_fail = True
            fail_reasons.append(f"validation_status={r.get('validation_status')}")
        if not _is_finite_number(r.get("cost")):
            is_fail = True
            fail_reasons.append("cost is None, non-finite, or invalid")
        if not _is_valid_wall_seconds(r.get("solver_wall_seconds")):
            is_fail = True
            fail_reasons.append("solver_wall_seconds is None, negative, non-finite, or invalid")

        combo_ok, expected_result_class, combo_err = _classify_solver_outcome(
            r.get("solver"), r.get("solver_status"), r.get("proof_status")
        )
        if not combo_ok:
            is_fail = True
            fail_reasons.append(
                f"solver/proof mismatch ({combo_err}): solver={r.get('solver')}, "
                f"solver_status={r.get('solver_status')}, proof_status={r.get('proof_status')}"
            )
        elif "result_class" in r and r.get("result_class") != expected_result_class:
            is_fail = True
            fail_reasons.append(
                f"result_class={r.get('result_class')} != {expected_result_class}"
            )

        if is_fail:
            failed_runs.append({
                "run_index": run_idx,
                "problem_id": pid,
                "solver": r.get("solver"),
                "solver_seed": r.get("solver_seed"),
                "status_code": r.get("status_code"),
                "validation_status": r.get("validation_status"),
                "solver_status": r.get("solver_status"),
                "error_code": r.get("error_code") or "EXECUTION_FAILURE",
                "timed_out": r.get("timed_out", False),
                "classification": "FAIL/NOT_RUN",
                "reasons": fail_reasons,
            })
            execution_errors.append(
                f"Koşu {run_idx} ({pid}, {r.get('solver')}): {', '.join(fail_reasons)}"
            )

    for pid, p_runs in runs_by_instance.items():
        if len(p_runs) != 4:
            structural_errors.append(f"Problem {pid} için beklenen 4 koşu (2 tohum x 2 çözücü), bulunan: {len(p_runs)}")

    # S2B-04 & P6S3-01: Metadata evidence_class, evidence_provenance ve status tutarlılık denetimi
    if is_mock:
        if metadata.get("evidence_class") == REAL_NETWORK_EVIDENCE_CLASS:
            structural_errors.append(
                f"P6S3-01 sahte kanıt yükseltme ihlali: is_mock=True iken metadata "
                f"evidence_class={REAL_NETWORK_EVIDENCE_CLASS} olamaz!"
            )
        if metadata.get("status") == "COMPLETED":
            structural_errors.append(
                "P6S3-01 sahte kanıt yükseltme ihlali: is_mock=True iken metadata status=COMPLETED olamaz!"
            )
        if any(r.get("evidence_class") == REAL_NETWORK_EVIDENCE_CLASS for r in records):
            structural_errors.append(
                f"P6S3-01 sahte kanıt yükseltme ihlali: is_mock=True iken kayıtlarda "
                f"evidence_class={REAL_NETWORK_EVIDENCE_CLASS} bulunamaz!"
            )
    else:
        if metadata.get("evidence_provenance") == "INJECTED_HTTP_POST_MOCK":
            structural_errors.append(
                "P6S3-01 sahte kanıt yükseltme ihlali: INJECTED_HTTP_POST_MOCK kaynağı "
                "gerçek ağ kanıtı (is_mock=False) olarak sınıflandırılamaz!"
            )
        if any(r.get("evidence_class") == SYNTHETIC_MOCK_EVIDENCE_CLASS for r in records):
            structural_errors.append(
                f"P6S3-01 sahte kanıt yükseltme ihlali: is_mock=False iken kayıtlarda "
                f"evidence_class={SYNTHETIC_MOCK_EVIDENCE_CLASS} bulunamaz!"
            )
        if failed_runs:
            if metadata.get("evidence_class") == REAL_NETWORK_EVIDENCE_CLASS:
                structural_errors.append(
                    f"Tutarsız kanıt sınıfı: {len(failed_runs)} başarısız koşu varken metadata "
                    f"evidence_class={REAL_NETWORK_EVIDENCE_CLASS} olamaz!"
                )
            if metadata.get("status") == "COMPLETED":
                structural_errors.append(
                    f"Tutarsız durum: {len(failed_runs)} başarısız koşu varken metadata status=COMPLETED olamaz!"
                )

    # Genel Hatalar ve Statü Belirleme
    if require_execution_success:
        all_errors = structural_errors + execution_errors
    else:
        all_errors = structural_errors

    structural_valid = len(structural_errors) == 0
    execution_valid = len(failed_runs) == 0
    overall_valid = len(all_errors) == 0

    if not structural_valid:
        verdict_status = "INVALID_STRUCTURE"
    elif not execution_valid:
        verdict_status = "FAIL"
    else:
        verdict_status = "MOCK_VERIFIED" if is_mock else "COMPLETED"

    ev_class_verdict = (
        SYNTHETIC_MOCK_EVIDENCE_CLASS
        if is_mock
        else (REAL_NETWORK_EVIDENCE_CLASS if execution_valid else REAL_NETWORK_FAILURE_CLASS)
    )

    return {
        "valid": overall_valid,
        "structural_valid": structural_valid,
        "execution_valid": execution_valid,
        "status": verdict_status,
        "evidence_classification": ev_class_verdict,
        "total_runs": len(records),
        "total_instances": len(instances),
        "success_count": len(records) - len(failed_runs),
        "failed_count": len(failed_runs),
        "failed_runs": failed_runs,
        "errors": all_errors,
        "structural_errors": structural_errors,
        "execution_errors": execution_errors,
    }


def save_108_reports(
    benchmark_result: Dict[str, Any],
    output_dir: Path,
    allow_mock_overwrite_real: bool = False,
    validate_integrity: bool = True,
    staging_dir: Optional[Path] = None,
    run_id: Optional[str] = None,
) -> Tuple[Path, Path, Path]:
    """
    Sonuçları JSON, CSV ve Markdown formatlarında kaydeder.

    Güvenlik, Doğrulama, İki Katmanlı Atomik Terfi ve Tekil Tahsis Kuralı (S2B-01, S2B-02, S2B-05 & S2B-06):
    - Sentetik mock verileri (*is_mock=True*) daima *_mock.{json,csv,md} adları altında kaydedilir.
    - Hiçbir mock çağrısı gerçek kanonik deney dosyalarını (p6_s5_s2_108_benchmark.{json,csv,md}) ezemez (fail-closed ValueError).
    - Gerçek deney sonuçları (*is_mock=False*) için validate_integrity zorunludur; geçilemez kapıdır.
      Doğrulanmamış veya başarısız sonuçların kanonik dosyalara yazılması fail-closed ValueError ile engellenir.
      Ayrıca gerçek veri için metadata.status == "COMPLETED" ve metadata.evidence_class == REAL_NETWORK_EVIDENCE_CLASS şarttır.
    - S2B-05/S2B-06 Değiştirilemez (Immutable) Run Paketleri ve Tekil Tahsis:
      * Her gerçek deney çıktısı tekil bir run_id altında immutable klasörde (output_dir / "runs" / f"run_{run_id}")
        3 dosya ve SHA-256 manifest.json olarak saklanır.
      * Güvenli run_id sözleşmesi: Yalnızca [A-Za-z0-9_-] karakterlerine izin verilir (path traversal engellenmiştir).
      * Tekil tahsis garantisi: run_dir kesinlikle exist_ok=False ile oluşturulur. Mevcut bir run_id tekrar
        verildiğinde FileExistsError fırlatılır; var olan paketin içeriği, SHA manifesti ve işaretçi kesinlikle bozulmaz.
    - Atomik Görünürlük (Crash-Safe Visibility) vs Güç Kaybına Dayanıklılık (Power-Loss Durability):
      * os.replace sistem çağrısı POSIX seviyesinde atomik isim değiştirme garantisi (atomic visibility) sağlar.
        İşlem yarıda kesilirse okuyucu eski geçerli paketi görmeye devam eder.
      * Ancak bu mekanizma tek başına donanımsal güç kesintisine (power-loss durability) veya disk write-barrier
        garantisine denk değildir; tam kalıcılık için dosya sistemi seviyesinde fsync/donanım desteği gerekir.
      * Legacy uyumluluğu için kök dizindeki 3 kanonik dosya da atomik os.replace ile eşitlenir,
        ancak yetkili tek atomik gerçeklik kaynağı current_108_manifest.json ve immutable run klasörüdür.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    metadata = benchmark_result.get("metadata", {})
    is_mock = metadata.get("is_mock", False)

    if is_mock:
        json_name = CANONICAL_MOCK_JSON
        csv_name = CANONICAL_MOCK_CSV
        md_name = CANONICAL_MOCK_MD

        # Kanonik gerçek dosya koruması
        canonical_conflicts = [
            output_dir / f for f in CANONICAL_REAL_FILENAMES if (output_dir / f).exists()
        ]
        if canonical_conflicts and not allow_mock_overwrite_real:
            raise ValueError(
                f"Güvenlik İhlali (S2-01): Sentetik mock verileri kanonik gerçek deney dosyalarının "
                f"bulunduğu dizine yazılarak gerçek kanıtları ezemez!\n"
                f"Çakışan gerçek kanıtlar: {[c.name for c in canonical_conflicts]}\n"
                f"Mock verilerini ayrı bir dizinde (örn. reports/mock/) saklayın."
            )
        target_dir = output_dir
    else:
        # S2B-01: Gerçek kanonik yazım güvenlik denetimi ZORUNLU (bypass edilemez)
        gate = validate_108_matrix_integrity(benchmark_result)
        if not gate["valid"]:
            raise ValueError(
                f"Güvenlik İhlali (S2-05): Doğrulanmamış veya başarısız sonuçlar kanonik gerçek "
                f"deney dosyalarına ({CANONICAL_REAL_JSON}) yazılamaz!\n"
                f"Doğrulama Hataları: {gate['errors']}"
            )
        if metadata.get("status") != "COMPLETED" or metadata.get("evidence_class") != REAL_NETWORK_EVIDENCE_CLASS:
            raise ValueError(
                f"Güvenlik İhlali (S2-05): Gerçek kanonik dosyalar yalnızca COMPLETED ve "
                f"{REAL_NETWORK_EVIDENCE_CLASS} durumundaki doğrulanmış koşular için yazılabilir! "
                f"Mevcut durum: status={metadata.get('status')}, evidence_class={metadata.get('evidence_class')}"
            )

        # S2B-06: Güvenli ve doğrulanmış run_id
        if not run_id:
            run_id = f"run_{int(time.time() * 1000)}_{os.getpid()}"
        else:
            if not RUN_ID_REGEX.fullmatch(run_id):
                raise ValueError(
                    f"Güvenlik İhlali (S2B-06): Geçersiz veya güvensiz run_id '{run_id}'. "
                    f"Yalnızca [A-Za-z0-9_-] karakterlerine izin verilir (path traversal engellenmiştir)."
                )
            if not run_id.startswith("run_"):
                run_id = f"run_{run_id}"

        # S2B-05 & S2B-06: Immutable kanıt dizini ve tekil tahsis (exist_ok=False)
        runs_dir = output_dir / "runs"
        runs_dir.mkdir(parents=True, exist_ok=True)
        run_dir = runs_dir / run_id

        try:
            run_dir.mkdir(parents=False, exist_ok=False)
        except FileExistsError as exc:
            raise FileExistsError(
                f"Güvenlik İhlali (S2B-06): Immutable run klasörü '{run_id}' zaten mevcut! "
                f"Var olan deney kanıtlarının üzerine yazılamaz (fail-closed). "
                f"Lütfen yeni ve benzersiz bir run_id kullanın."
            ) from exc

        if staging_dir:
            staging_dir.mkdir(parents=True, exist_ok=True)
            target_dir = staging_dir
        else:
            target_dir = run_dir

        json_name = CANONICAL_REAL_JSON
        csv_name = CANONICAL_REAL_CSV
        md_name = CANONICAL_REAL_MD

    json_path = target_dir / json_name
    csv_path = target_dir / csv_name
    md_path = target_dir / md_name

    # 1. JSON
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(benchmark_result, f, indent=2, ensure_ascii=False)

    # 2. CSV
    records = benchmark_result.get("records", [])
    if records:
        fieldnames = list(records[0].keys())
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in records:
                writer.writerow(r)

    # 3. MD
    with open(md_path, "w", encoding="utf-8") as f:
        if is_mock:
            f.write("# QIT P6/S5/S2 — 108 Koşuluk Sentetik Mock Simülasyon Raporu\n\n")
            f.write("> [!WARNING] SENTETİK MOCK RAPORU — NO REAL NETWORK EVIDENCE\n")
            f.write("> Bu dosyadaki tüm sonuçlar deterministik sentetik mock üreteci tarafından simüle edilmiştir.\n")
            f.write("> Gerçek çözücü, gerçek HTTP çağrısı veya ağ benchmark'ı ÇALIŞTIRILMAMIŞTIR.\n")
            f.write("> Bu dosya kanonik gerçek deney sonucu yerine geçemez.\n\n")
        else:
            f.write("# QIT P6/S5/S2 — 108 Koşuluk Karşılaştırma Raporu\n\n")

        f.write(f"- **Durum:** {metadata.get('status')}\n")
        f.write(f"- **Kanıt Sınıfı:** {metadata.get('evidence_class', 'UNKNOWN')}\n")
        f.write(f"- **Kanıt Kaynağı (Provenance):** {metadata.get('evidence_provenance', 'UNKNOWN')}\n")
        f.write(f"- **Toplam Koşu:** {len(records)}\n")
        f.write(f"- **Tekil Örnek Sayısı:** {metadata.get('total_instances')}\n")
        f.write(f"- **Ölçekler:** {metadata.get('scales')}\n")
        f.write(f"- **Profiller:** {metadata.get('difficulty_profiles')}\n")
        f.write(f"- **Problem Tohumları:** {metadata.get('instance_seeds')}\n")
        f.write(f"- **Çözücü Tohumları:** {metadata.get('solver_seeds')}\n\n")

        # P6S3-02: Tamamlanma statüsü ile optimalite kanıtı ayrımı
        proven_opt_cnt = sum(1 for r in records if r.get("result_class") == RESULT_CLASS_PROVEN_OPTIMAL)
        cpsat_feas_cnt = sum(
            1
            for r in records
            if r.get("solver") == CP_SAT_SOLVER_ID and r.get("result_class") == RESULT_CLASS_FEASIBLE
        )
        lns_feas_cnt = sum(
            1
            for r in records
            if r.get("solver") == ADAPTIVE_LNS_MATCHED_SOLVER_ID
            and r.get("result_class") == RESULT_CLASS_FEASIBLE
        )
        failed_cnt = len(records) - (proven_opt_cnt + cpsat_feas_cnt + lns_feas_cnt)
        f.write("## Sonuç Kalite Sınıflandırması (Optimalite Kanıtı Ayrımı)\n\n")
        f.write(f"- **CP-SAT `PROVEN_OPTIMAL_RESULT` (kanıtlı optimum):** {proven_opt_cnt}\n")
        f.write(f"- **CP-SAT `FEASIBLE_RESULT` (kanıtsız olurlu — optimum referansı DEĞİL):** {cpsat_feas_cnt}\n")
        f.write(f"- **Adaptive LNS `FEASIBLE_RESULT` (sezgisel — asla `PROVEN_OPTIMAL` değil):** {lns_feas_cnt}\n")
        f.write(f"- **Başarısız / Çalıştırılmadı (`FAILED_RESULT` / `NOT_RUN`):** {failed_cnt}\n")
        f.write(
            "- **Not:** `status=COMPLETED` veya `MOCK_VERIFIED` tüm koşuların geçerli tamamlandığını belirtir; "
            "`FEASIBLE_RESULT` kayıtları optimalite kanıtı (`PROVEN_OPTIMAL`) sayılmaz ve ayrı raporlanır.\n\n"
        )

        f.write("## Örnek Özeti\n\n")
        f.write("| Problem ID | Ölçek | Profil | Tohum | SHA-256 (ilk 12) |\n")
        f.write("|---|---|---|---|---|\n")
        for inst in metadata.get("instances", {}).values():
            f.write(f"| `{inst['problem_id']}` | {inst['n_tasks']} | {inst['profile']} | {inst['instance_seed']} | `{inst['sha256'][:12]}...` |\n")

    if not is_mock:
        # Eğer harici staging kullanıldıysa dosyaları run_dir içine taşı ve staging'i temizle
        if staging_dir and target_dir != run_dir:
            for fname in (json_name, csv_name, md_name):
                shutil.move(str(target_dir / fname), str(run_dir / fname))
            try:
                staging_dir.rmdir()
            except Exception:
                shutil.rmtree(staging_dir, ignore_errors=True)
            target_dir = run_dir
            json_path = run_dir / json_name
            csv_path = run_dir / csv_name
            md_path = run_dir / md_name

        # S2B-05: Dosyaların SHA-256 özetleri ve manifest.json oluşturma
        sha_json = hashlib.sha256(json_path.read_bytes()).hexdigest()
        sha_csv = hashlib.sha256(csv_path.read_bytes()).hexdigest()
        sha_md = hashlib.sha256(md_path.read_bytes()).hexdigest()

        manifest_data = {
            "run_id": run_id,
            "created_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "status": metadata.get("status"),
            "evidence_class": metadata.get("evidence_class"),
            "total_runs": len(records),
            "files": {
                CANONICAL_REAL_JSON: {
                    "sha256": sha_json,
                    "size_bytes": json_path.stat().st_size,
                },
                CANONICAL_REAL_CSV: {
                    "sha256": sha_csv,
                    "size_bytes": csv_path.stat().st_size,
                },
                CANONICAL_REAL_MD: {
                    "sha256": sha_md,
                    "size_bytes": md_path.stat().st_size,
                },
            },
        }

        run_manifest_path = target_dir / "manifest.json"
        with open(run_manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest_data, f, indent=2, ensure_ascii=False)

        manifest_sha256 = hashlib.sha256(run_manifest_path.read_bytes()).hexdigest()

        # S2B-05: Tek Atomik Pointer Terfisi (os.replace ile CURRENT_MANIFEST güncellemesi)
        pointer_data = {
            "run_id": run_id,
            "promoted_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "run_dir_rel": f"runs/{run_id}",
            "manifest_sha256": manifest_sha256,
            "evidence_class": metadata.get("evidence_class"),
            "status": metadata.get("status"),
            "files": {
                "json": {"filename": CANONICAL_REAL_JSON, "sha256": sha_json, "path": f"runs/{run_id}/{CANONICAL_REAL_JSON}"},
                "csv": {"filename": CANONICAL_REAL_CSV, "sha256": sha_csv, "path": f"runs/{run_id}/{CANONICAL_REAL_CSV}"},
                "md": {"filename": CANONICAL_REAL_MD, "sha256": sha_md, "path": f"runs/{run_id}/{CANONICAL_REAL_MD}"},
            },
        }

        # Aynı filesystem üzerinde geçici pointer dosyası
        tmp_pointer_path = output_dir / f".tmp_pointer_{run_id}.json"
        with open(tmp_pointer_path, "w", encoding="utf-8") as f:
            json.dump(pointer_data, f, indent=2, ensure_ascii=False)

        # Tek atomik replace syscall (Authoritative Switch)
        canonical_manifest_path = output_dir / CANONICAL_CURRENT_MANIFEST
        os.replace(str(tmp_pointer_path), str(canonical_manifest_path))

        # Legacy kök dosyaları eşitleme (atomik os.replace ile)
        final_json = output_dir / json_name
        final_csv = output_dir / csv_name
        final_md = output_dir / md_name

        for src, dst in [(json_path, final_json), (csv_path, final_csv), (md_path, final_md)]:
            tmp_root = output_dir / f".tmp_{src.name}_{run_id}"
            shutil.copy2(str(src), str(tmp_root))
            os.replace(str(tmp_root), str(dst))

        return final_json, final_csv, final_md

    return json_path, csv_path, md_path


def save_108_failure_package(
    benchmark_result: Dict[str, Any],
    gate: Dict[str, Any],
    output_dir: Path,
    run_id: Optional[str] = None,
) -> Path:
    """#197 B1: Bütünlük kapısından geçemeyen gerçek koşu sonucunu kayıt altına alır.

    Kanonik gerçek dosyalar yalnız `COMPLETED / REAL_NETWORK_EVIDENCE` paketlerini taşır
    (`save_108_reports`). Başarısız, kısmi veya bloklanmış bir koşu ise ön kayıtlı protokol
    (`docs/reports/P6_S5_S2_108_RUN_PROTOCOL.md` §4) gereği raporlanmalıdır; bu fonksiyon onu
    kanonik dosyalardan ayrı tutar:

    - Yalnız gerçek (is_mock=False) sonuç kabul edilir; mock sonuç ValueError ile reddedilir.
    - Paket `output_dir / failed_runs / run_<id>` altında exist_ok=False ile oluşturulur
      (değiştirilemez; aynı run_id ikinci kez FileExistsError verir).
    - Kanonik dosyalara, `current_108_manifest.json` işaretçisine ve `runs/` dizinine dokunulmaz.
    - JSON, bütünlük kapısı kararını (`integrity_gate`) da taşır; 108 kaydın hiçbiri atılmaz.
    - manifest.json üç dosyanın SHA-256 ve boyutunu içerir.
    """
    metadata = benchmark_result.get("metadata", {})
    if metadata.get("is_mock", False):
        raise ValueError(
            "Güvenlik İhlali (#197 B1): Başarısızlık paketi yalnız gerçek koşular içindir; "
            "mock sonuçlar failed_runs dizinine yazılamaz."
        )

    if not run_id:
        run_id = f"run_{int(time.time() * 1000)}_{os.getpid()}"
    else:
        if not RUN_ID_REGEX.fullmatch(run_id):
            raise ValueError(
                f"Güvenlik İhlali (S2B-06): Geçersiz veya güvensiz run_id '{run_id}'. "
                f"Yalnızca [A-Za-z0-9_-] karakterlerine izin verilir (path traversal engellenmiştir)."
            )
        if not run_id.startswith("run_"):
            run_id = f"run_{run_id}"

    failed_root = output_dir / FAILED_RUNS_DIRNAME
    failed_root.mkdir(parents=True, exist_ok=True)
    run_dir = failed_root / run_id
    try:
        run_dir.mkdir(parents=False, exist_ok=False)
    except FileExistsError as exc:
        raise FileExistsError(
            f"Güvenlik İhlali (#197 B1): Başarısızlık paketi '{run_id}' zaten mevcut; "
            f"üzerine yazılamaz (fail-closed)."
        ) from exc

    records = benchmark_result.get("records", [])
    payload = dict(benchmark_result)
    payload["integrity_gate"] = gate

    json_path = run_dir / FAILURE_PACKAGE_JSON
    csv_path = run_dir / FAILURE_PACKAGE_CSV
    md_path = run_dir / FAILURE_PACKAGE_MD

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False, default=str)

    fieldnames: List[str] = []
    for r in records:
        for k in r.keys():
            if k not in fieldnames:
                fieldnames.append(k)
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, restval="")
        writer.writeheader()
        for r in records:
            writer.writerow(r)

    status_counts: Dict[str, int] = {}
    for r in records:
        key = str(r.get("error_code") or r.get("validation_status") or "UNKNOWN")
        status_counts[key] = status_counts.get(key, 0) + 1

    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# QIT P6/S5/S2 — 108 Koşuluk Deney: Başarısız / Kısmi Koşu Paketi\n\n")
        f.write("> [!WARNING] Bu paket kanonik sonuç DEĞİLDİR. Bütünlük kapısından geçemeyen gerçek koşu,\n")
        f.write("> ön kayıtlı protokol §4 gereği atılmadan burada saklanır.\n\n")
        f.write(f"- **run_id:** `{run_id}`\n")
        f.write(f"- **Meta durum:** {metadata.get('status')}\n")
        f.write(f"- **Kanıt sınıfı:** {metadata.get('evidence_class', 'UNKNOWN')}\n")
        f.write(f"- **Kapı kararı:** {gate.get('status')}\n")
        f.write(f"- **Toplam kayıt:** {len(records)}\n")
        f.write(f"- **Başarılı / başarısız:** {gate.get('success_count')} / {gate.get('failed_count')}\n\n")
        f.write("## Kayıt durumu dağılımı\n\n")
        f.write("| Durum | Sayı |\n|---|---|\n")
        for key in sorted(status_counts):
            f.write(f"| `{key}` | {status_counts[key]} |\n")
        f.write("\n## Kapı hataları\n\n")
        for err in gate.get("errors", []):
            f.write(f"- {err}\n")

    files = {}
    for p in (json_path, csv_path, md_path):
        files[p.name] = {
            "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
            "size_bytes": p.stat().st_size,
        }
    manifest = {
        "run_id": run_id,
        "package_kind": "FAILED_OR_PARTIAL_REAL_RUN",
        "created_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "status": metadata.get("status"),
        "evidence_class": metadata.get("evidence_class"),
        "gate_status": gate.get("status"),
        "total_runs": len(records),
        "files": files,
    }
    with open(run_dir / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    return run_dir


def resolve_current_108_package(output_dir: Path) -> Dict[str, Any]:
    """
    S2B-05 & S2B-06: Tek atomik pointer dosyasını (current_108_manifest.json) okur,
    ilgili immutable run dizinindeki dosyaların ve paket manifest.json'ın SHA-256
    özetlerini doğrular, alanları çapraz denetler ve kanonik kanıt paketini döndürür.
    Pointer yoksa, manifest eksikse veya bütünlük bozulmuşsa ValueError / FileNotFoundError fırlatır.
    """
    manifest_path = output_dir / CANONICAL_CURRENT_MANIFEST
    if not manifest_path.exists():
        raise FileNotFoundError(f"Kanonik işaretçi bulunamadı: {manifest_path}")

    with open(manifest_path, "r", encoding="utf-8") as f:
        pointer = json.load(f)

    run_dir_rel = pointer.get("run_dir_rel")
    if not run_dir_rel:
        raise ValueError("Geçersiz işaretçi: run_dir_rel alanı eksik")

    run_dir = output_dir / run_dir_rel
    if not run_dir.exists():
        raise FileNotFoundError(f"İşaret edilen run klasörü bulunamadı: {run_dir}")

    # S2B-06: Paket manifest.json dosyası ve SHA-256 çapraz doğrulaması
    package_manifest_path = run_dir / "manifest.json"
    if not package_manifest_path.exists():
        raise FileNotFoundError(f"Paket manifest.json dosyası bulunamadı: {package_manifest_path}")

    actual_manifest_sha = hashlib.sha256(package_manifest_path.read_bytes()).hexdigest()
    expected_manifest_sha = pointer.get("manifest_sha256")
    if expected_manifest_sha and actual_manifest_sha != expected_manifest_sha:
        raise ValueError(
            f"Paket manifest.json SHA-256 uyumsuzluğu: "
            f"gerçek={actual_manifest_sha} != beklenen={expected_manifest_sha}"
        )

    with open(package_manifest_path, "r", encoding="utf-8") as f:
        package_manifest = json.load(f)

    # S2B-06: Pointer ve manifest.json metaveri çapraz tutarlılık denetimi
    if package_manifest.get("run_id") != pointer.get("run_id"):
        raise ValueError(
            f"İşaretçi ve manifest run_id uyumsuzluğu: "
            f"manifest={package_manifest.get('run_id')} != pointer={pointer.get('run_id')}"
        )
    if package_manifest.get("evidence_class") != pointer.get("evidence_class"):
        raise ValueError(
            f"İşaretçi ve manifest evidence_class uyumsuzluğu: "
            f"manifest={package_manifest.get('evidence_class')} != pointer={pointer.get('evidence_class')}"
        )
    if package_manifest.get("status") != pointer.get("status"):
        raise ValueError(
            f"İşaretçi ve manifest status uyumsuzluğu: "
            f"manifest={package_manifest.get('status')} != pointer={pointer.get('status')}"
        )

    # Dosya özetlerini doğrula
    files_meta = pointer.get("files", {})
    manifest_files = package_manifest.get("files", {})
    verified_paths = {}

    for key, fmeta in files_meta.items():
        fname = fmeta.get("filename")
        expected_sha = fmeta.get("sha256")
        target_file = run_dir / fname
        if not target_file.exists():
            raise FileNotFoundError(f"Paket dosyası eksik: {target_file}")

        # Manifest.json içindeki dosya kaydıyla çapraz karşılaştırma
        if fname in manifest_files:
            m_sha = manifest_files[fname].get("sha256")
            if m_sha != expected_sha:
                raise ValueError(
                    f"İşaretçi ve manifest dosya SHA uyumsuzluğu ({fname}): "
                    f"manifest={m_sha} != pointer={expected_sha}"
                )

        actual_sha = hashlib.sha256(target_file.read_bytes()).hexdigest()
        if actual_sha != expected_sha:
            raise ValueError(f"Paket dosyası SHA uyumsuzluğu ({fname}): {actual_sha} != {expected_sha}")
        verified_paths[key] = target_file

    return {
        "pointer": pointer,
        "manifest": package_manifest,
        "manifest_sha256": actual_manifest_sha,
        "run_id": pointer.get("run_id"),
        "run_dir": run_dir,
        "status": pointer.get("status"),
        "evidence_class": pointer.get("evidence_class"),
        "verified_files": verified_paths,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="QIT P6/S5/S2 108 Koşuluk Deney Altyapısı")
    parser.add_argument("--dry-run", action="store_true", help="Yalnız matris ve örnekleri listele, çözme")
    parser.add_argument("--mock", action="store_true", help="Sentetik mock çözücü sonuçlarıyla 108 koşuyu simüle et")
    parser.add_argument("--authorize-run", action="store_true", help="Gerçek deney çalıştırma izni (yalnız insan onayı)")
    parser.add_argument("--confirm-real-run", action="store_true", help="Gerçek deney çalıştırma teyidi (yalnız insan onayı)")
    parser.add_argument("--verify-negative-mock", action="store_true", help="Negatif yetenek kısıtları mock sözleşmesini test et")
    parser.add_argument("--output-dir", type=str, default=None, help="Rapor çıktı dizini (mock için varsayılan reports/mock, gerçek için reports)")
    parser.add_argument("--time-limit", type=float, default=5.0, help="Çözücü süre limiti (saniye)")

    args = parser.parse_args()

    if args.dry_run:
        plan = build_108_experiment_plan()
        print("=" * 80)
        print("QIT P6/S5/S2 — 108 KOŞULUK DENEY MATRİSİ PLANI (DRY-RUN)")
        print("=" * 80)
        print(f"Ölçekler: {list(P6_S5_S2_SCALES)}")
        print(f"Profiller: {list(P6_S5_S2_PROFILES)}")
        print(f"Problem Tohumları (S_instance): {list(P6_S5_S2_INSTANCE_SEEDS)}")
        print(f"Çözücü Tohumları (S_solver): {list(P6_S5_S2_SOLVER_SEEDS)}")
        print(f"Çözücüler: {[s[1] for s in P6_S5_S2_SOLVERS]}")
        print(f"Toplam Tekil Örnek: {plan['total_instances']}")
        print(f"Toplam Koşu: {plan['total_runs']}")
        print("-" * 80)
        print("27 Tekil Problem Örneği:")
        for pid, pdata in plan["instances"].items():
            print(f"  {pid:45s} | SHA: {pdata['sha256'][:16]}... | n={pdata['n_tasks']} | {pdata['profile']}")
        print("-" * 80)
        print("[OK] Kuru çalışma başarıyla tamamlandı. Hiçbir çözücü çalıştırılmadı.")
        return 0

    if args.verify_negative_mock:
        print("[MOCK] Negatif yetenek kısıtları sözleşmesi doğrulanıyor (gerçek HTTP çalıştırılmaz)...")
        res_neg = verify_mock_negative_capabilities_contract()
        if res_neg["all_passed"]:
            print("[OK] Negatif senaryolar (PMS ret ve n<=4 ret) sözleşmesi %100 PASS (422 UNSUPPORTED_CAPABILITY).")
            return 0
        else:
            print(f"[HATA] Negatif sözleşme başarısız: {res_neg}", file=sys.stderr)
            return 1

    if args.mock:
        print("[MOCK] 108 koşuluk deney sentetik mock verilerle simüle ediliyor...")
        result = run_108_benchmark(mock=True, time_limit=args.time_limit)
        gate = validate_108_matrix_integrity(result)
        if not gate["valid"]:
            print(f"[HATA] Matris doğrulama başarısız: {gate['errors']}", file=sys.stderr)
            return 1

        out_dir = Path(args.output_dir) if args.output_dir else (REPO_ROOT / "reports" / "mock")
        save_108_reports(result, out_dir)
        print(f"[OK] 108 koşu mock simülasyonu başarıyla tamamlandı ve raporlar kaydedildi: {out_dir}")
        return 0

    if not args.authorize_run or not args.confirm_real_run:
        print(
            "[HATA] P6/S5/S2 108 koşuluk deney BLOCKED / AWAITING_HUMAN_APPROVAL durumundadır.\n"
            "Gerçek deney çalıştırma yetkisi bulunmamaktadır.\n"
            "--authorize-run bayrağının varlığı tek başına yetki belgesi sayılmaz; insan onayı ve --confirm-real-run zorunludur.\n"
            "Kullanım:\n"
            "  python3 scripts/run_p6_s5_cpsat_lns_108.py --dry-run\n"
            "  python3 scripts/run_p6_s5_cpsat_lns_108.py --mock\n",
            file=sys.stderr,
        )
        return 2

    # İki bayrak verilmiş olsa dahi ortam değişkeni veya ayrı insan yürütme oturumu kontrolü
    if os.environ.get("QIT_ALLOW_REAL_EXPERIMENT_108") != "EXPLICIT_HUMAN_OPERATOR_AUTHORIZED":
        print(
            "[HATA] Gerçek 108 koşuluk deney çalıştırma insan açık onayı sonrasına ertelenmiştir "
            "(BLOCKED / PREPARED_NOT_EXECUTED).\n"
            "Bu PR yalnızca kod ve mock test hazırlığı içindir.",
            file=sys.stderr,
        )
        return 1

    print("[BİLGİ] İnsan onayı doğrulandı, gerçek deney başlatılıyor...", file=sys.stderr)
    result = run_108_benchmark(
        mock=False,
        authorize_run=args.authorize_run,
        confirm_real_run=args.confirm_real_run,
        time_limit=args.time_limit,
        counterbalance_order=True,
    )
    out_dir = Path(args.output_dir) if args.output_dir else (REPO_ROOT / "reports")
    gate = validate_108_matrix_integrity(result)
    if not gate["valid"]:
        print(f"[HATA] S2B-01: Deney matrisi bütünlük kapısından geçemedi: {gate['errors']}", file=sys.stderr)
        print("[GÜVENLİK] Kanonik raporların üzerine yazılmadı; mevcut kanıt hash'leri korundu.", file=sys.stderr)
        # #197 B1: Başarısız / kısmi koşu atılmaz; kanonik dosyalardan ayrı paket olarak saklanır.
        try:
            failed_dir = save_108_failure_package(result, gate, out_dir)
            print(f"[KAYIT] Başarısız / kısmi koşu paketi: {failed_dir}", file=sys.stderr)
        except Exception as exc:  # kayıt hatası da görünür olmalı, sessizce yutulmaz
            print(f"[HATA] #197 B1: Başarısızlık paketi yazılamadı: {exc}", file=sys.stderr)
        return 1

    save_108_reports(result, out_dir, validate_integrity=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
