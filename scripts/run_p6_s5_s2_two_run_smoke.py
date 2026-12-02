#!/usr/bin/env python3
"""
QIT P6/S5/S2-d — İzole iki koşuluk HTTP smoke yürütücüsü (yalnız kod + mock test, NO_RUN).

Durum: PREPARED_NOT_EXECUTED / AWAITING_EXPLICIT_SMALL_SMOKE_APPROVAL.
Bu modül bir çalıştırma izni DEĞİLDİR. Varsayılan davranış hiçbir ağ/çözücü/süreç başlatmaz;
`--help`, `--dry-run` ve `--mock` ağ ya da çözücü açmaz. Gerçek koşu, 108 izin bayraklarından
tamamen ayrı üçlü onayı (ortam değişkeni + iki CLI bayrağı) gerektirir.

Sabit çift (Plan: docs/reports/P6_S5_S2C_TWO_RUN_HTTP_SMOKE_PLAN.md §2, §3.1, §4 G0–G8):
  n=20, balanced, instance_seed=101, solver_seed=42, golden SHA-256 db9d6844...;
  1) cp_sat  2) adaptive_lns_matched. İkiden fazla istek, yeniden deneme, ek profil/n/tohum YOK.

Bu modül `run_108_benchmark`'ı çağırmaz; 108 matrisine, 108 kanonik raporlarına ve
`current_108_manifest.json` işaretçisine yazmaz. Yalnız `reports/smoke/` altına yazar.

Dayanıklılık notu: `os.replace` ile crash-safe GÖRÜNÜRLÜK sağlanır (yarım pointer görünmez);
kodda `fsync` yoktur, bu yüzden güç kaybı (power-loss) dayanıklılığı İDDİA EDİLMEZ.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import hashlib
import io
import json
import math
import os
import re
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, Generator, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qit_solver.constants import ADAPTIVE_LNS_MATCHED_SOLVER_ID, CP_SAT_SOLVER_ID
from qit_solver.p6_s5_generator import compute_problem_sha256, make_cra_two_axis_problem
from qit_solver.smoke_cgroup_adapter import (
    SmokeCgroupAtomicIsolationError,
    SmokeCgroupExecutionBlockedError,
    SmokeCgroupTeardownError,
)
from qit_solver.smoke_resource_guard import (
    SmokeResourceGuardError,
    validate_server_execution_guard,
)

# --- Sabit çift (G5, G8) -----------------------------------------------------
SMOKE_N_TASKS = 20
SMOKE_PROFILE = "balanced"
SMOKE_INSTANCE_SEED = 101
SMOKE_SOLVER_SEED = 42
SMOKE_PROBLEM_ID = "cra_n20_balanced_inst101"
GOLDEN_PROBLEM_SHA256 = "db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1"
SMOKE_SOLVER_ORDER: Tuple[str, str] = (CP_SAT_SOLVER_ID, ADAPTIVE_LNS_MATCHED_SOLVER_ID)
MAX_REQUESTS = 2
TIME_LIMIT_SEC = 5.0
SOCKET_TIMEOUT_MARGIN_SEC = 10.0  # socket zaman aşımı = bütçe + pay (G4)
RLIMIT_AS_BYTES = 512 * 1024 * 1024

# --- Durum / kanıt sabitleri -------------------------------------------------
STATUS_PREPARED = "PREPARED_NOT_EXECUTED / AWAITING_EXPLICIT_SMALL_SMOKE_APPROVAL"
REAL_EVIDENCE = "REAL_NETWORK_EVIDENCE"
REAL_FAILURE = "REAL_NETWORK_FAILURE"
MOCK_EVIDENCE = "SYNTHETIC_MOCK / NO_REAL_NETWORK_EVIDENCE"
BLOCKED_CODE = "BLOCKED_BY_PREVIOUS_FAILURE"

# --- Smoke'a özgü izin kapısı (G0) -------------------------------------------
SMOKE_ENV_VAR = "QIT_ALLOW_REAL_SMOKE_P6_S5_S2D"
SMOKE_ENV_VALUE = "I_HAVE_EXPLICIT_HUMAN_APPROVAL_FOR_2_RUN_SMOKE"
# 108 bayrakları smoke izni yerine geçmez:
LEGACY_108_ENV_PREFIX = "QIT_ALLOW_REAL_EXPERIMENT"

# --- Rapor yalıtımı ----------------------------------------------------------
SMOKE_REPORT_DIR = REPO_ROOT / "reports" / "smoke" / "p6_s5_s2d"
# Yazım kökü: çıktı dizini bunun GERÇEK ALT dizini olmalı (kökün kendisi kabul edilmez).
FROZEN_SMOKE_SUBDIRS = {"p6_s5_s2_108", "p6_s5_s1", "p6_s4", "h4_2", "m3"}
SMOKE_POINTER = "current_smoke_manifest.json"
SMOKE_MOCK_POINTER = "current_smoke_manifest_mock.json"
RUNS_SUBDIR = "runs"
SMOKE_FILE_STEM = "p6_s5_s2d_two_run_smoke"
SMOKE_EXTS = (".json", ".csv", ".md")
PACKAGE_MANIFEST = "manifest.json"
RUN_ID_REGEX = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
SHA_REGEX = re.compile(r"^[0-9a-f]{64}$")
GIT_SHA_REGEX = re.compile(r"^[0-9a-f]{40}$")
FORBIDDEN_108_NAMES = {
    "current_108_manifest.json",
    "p6_s5_s2_108_benchmark.json",
    "p6_s5_s2_108_benchmark.csv",
    "p6_s5_s2_108_benchmark.md",
    "p6_s5_s2_108_benchmark_mock.json",
    "p6_s5_s2_108_benchmark_mock.csv",
    "p6_s5_s2_108_benchmark_mock.md",
}

HttpPostFn = Callable[[str, Dict[str, Any], float], Tuple[int, Dict[str, Any], float, bool, Optional[str]]]


class SmokeAuthorizationError(PermissionError):
    """Smoke için açık, ayrı insan onayı yok (G0)."""


class SmokeGateError(SmokeResourceGuardError, RuntimeError):
    """Ön-kapı (G1–G8) ihlali; hiçbir istek gönderilmedi."""


class SmokePackageError(ValueError):
    """Smoke paket okuyucusu fail-closed hatası."""


# =============================================================================
# G0 — İzin kapısı
# =============================================================================
def check_smoke_authorization(
    authorize_smoke: bool,
    confirm_smoke_run: bool,
    env: Optional[Dict[str, str]] = None,
) -> None:
    """Üçlü onay: ortam değişkeni (tam değer) + --authorize-smoke + --confirm-smoke-run.

    108 izin bayrakları/ortam değişkenleri (QIT_ALLOW_REAL_EXPERIMENT_*) smoke izni yerine geçmez.
    """
    env = os.environ if env is None else env
    if env.get(SMOKE_ENV_VAR) != SMOKE_ENV_VALUE or not authorize_smoke or not confirm_smoke_run:
        raise SmokeAuthorizationError(
            "P6/S5/S2-d iki koşuluk smoke PREPARED_NOT_EXECUTED / "
            "AWAITING_EXPLICIT_SMALL_SMOKE_APPROVAL durumundadır. Gerçek koşu için ayrı insan onayı, "
            f"{SMOKE_ENV_VAR} ortam değişkeni, --authorize-smoke ve --confirm-smoke-run gerekir. "
            "108 koşu izinleri bu kapıyı açmaz. Ajanlar gerçek koşuyu başlatamaz."
        )


# =============================================================================
# Plan / payload (G5, G8)
# =============================================================================
def build_smoke_problem() -> Dict[str, Any]:
    problem = make_cra_two_axis_problem(
        num_tasks=SMOKE_N_TASKS, profile=SMOKE_PROFILE, instance_seed=SMOKE_INSTANCE_SEED
    )
    if problem.get("problem_id") != SMOKE_PROBLEM_ID:
        raise SmokeGateError(f"G5: problem_id beklenenden farklı: {problem.get('problem_id')}")
    if problem.get("sha256") != GOLDEN_PROBLEM_SHA256 or compute_problem_sha256(problem) != GOLDEN_PROBLEM_SHA256:
        raise SmokeGateError("G5: problem SHA-256 golden değerle eşleşmiyor; koşu başlamaz.")
    return problem


def build_smoke_plan() -> List[Dict[str, Any]]:
    """Sabit, tam 2 koşuluk plan (CP-SAT ilk, Adaptive LNS ikinci)."""
    labels = {CP_SAT_SOLVER_ID: "CP-SAT", ADAPTIVE_LNS_MATCHED_SOLVER_ID: "Adaptive LNS (Matched)"}
    return [
        {
            "run_index": i,
            "problem_id": SMOKE_PROBLEM_ID,
            "n_tasks": SMOKE_N_TASKS,
            "difficulty_profile": SMOKE_PROFILE,
            "instance_seed": SMOKE_INSTANCE_SEED,
            "solver": sid,
            "solver_label": labels[sid],
            "solver_seed": SMOKE_SOLVER_SEED,
            "problem_sha256": GOLDEN_PROBLEM_SHA256,
        }
        for i, sid in enumerate(SMOKE_SOLVER_ORDER, start=1)
    ]


def build_smoke_payload(problem: Dict[str, Any], solver: str) -> Dict[str, Any]:
    if solver not in SMOKE_SOLVER_ORDER:
        raise SmokeGateError(f"G8: smoke yalnız {SMOKE_SOLVER_ORDER} çözücülerine izin verir: {solver}")
    payload: Dict[str, Any] = {"problem": problem, "solver": solver, "include_evidence": True}
    if solver == CP_SAT_SOLVER_ID:
        payload["cp_sat"] = {"time_limit": TIME_LIMIT_SEC, "random_seed": SMOKE_SOLVER_SEED}
    else:
        payload["adaptive_lns"] = {
            "budget": 50,
            "time_limit": TIME_LIMIT_SEC,
            "mode": "adaptive_k4_k6",
            "policy": "high_cost_priority",
            "seed": SMOKE_SOLVER_SEED,
        }
    return payload


def _validate_payload(payload: Dict[str, Any], solver: str, golden_bytes: bytes) -> None:
    """İstek göndermeden önce: aynı problem baytları/SHA, sabit tohum ve bütçe (G5/G8)."""
    prob = payload.get("problem", {})
    if json.dumps(prob, sort_keys=True).encode() != golden_bytes or prob.get("sha256") != GOLDEN_PROBLEM_SHA256:
        raise SmokeGateError("G5: istek problemi golden baytlarla/SHA ile aynı değil.")
    if payload.get("solver") != solver:
        raise SmokeGateError("G8: istek çözücüsü plandan farklı.")
    cfg = payload.get("cp_sat") if solver == CP_SAT_SOLVER_ID else payload.get("adaptive_lns")
    seed = (cfg or {}).get("random_seed" if solver == CP_SAT_SOLVER_ID else "seed")
    if seed != SMOKE_SOLVER_SEED or (cfg or {}).get("time_limit") != TIME_LIMIT_SEC:
        raise SmokeGateError("G4/G8: solver_seed veya zaman bütçesi sabit değerlerden farklı.")


# =============================================================================
# Sınıflandırma (Plan §3.1) — 108 parse_solve_response kullanılmaz
# =============================================================================
_MEMORY_MARKERS = ("MEMORY", "OOM", "MEMORYERROR", "RLIMIT")


def classify_response(
    solver: str,
    status: Optional[int],
    body: Dict[str, Any],
    timed_out: bool,
    error_code: Optional[str],
) -> Tuple[str, str, Dict[str, Any]]:
    """Dönüş: (sonuç PASS|FAIL, sınıf, çıkarılan alanlar). Her belirsizlik FAIL (fail-closed)."""
    info: Dict[str, Any] = {"cost": None, "solver_wall_seconds": None,
                            "solver_status": "FAILED", "proof_status": "NONE", "validation_status": "ERROR"}
    body = body if isinstance(body, dict) else {}
    err_obj = body.get("error")
    code = error_code or (err_obj.get("code") if isinstance(err_obj, dict) else None) or ""
    if timed_out or status == 504 or code == "SOLVER_TIMEOUT":
        info.update(solver_status="TIMEOUT", validation_status="TIMEOUT")
        return "FAIL", "TIMEOUT", info
    if any(m in str(code).upper() for m in _MEMORY_MARKERS) or status in (137, -9):
        return "FAIL", "MEMORY_PRESSURE", info
    if code == "MALFORMED_RESPONSE":
        return "FAIL", "MALFORMED_RESPONSE", info
    if code == "CONNECTION_ERROR" or status is None:
        return "FAIL", "SERVER_CRASH_OR_CONNECTION_ERROR", info
    if status == 422:
        return "FAIL", "HTTP_422", info
    if status is not None and status >= 500:
        return "FAIL", f"HTTP_{status}", info
    if status != 200:
        return "FAIL", f"HTTP_{status}", info

    val = body.get("validation_status")
    sol = body.get("solver_status")
    ev = body.get("evidence")
    ev = ev if isinstance(ev, dict) else {}
    proof = ev.get("proof_status", "NONE")
    cost = body.get("objective_value")
    wall = ev.get("solver_wall_seconds")
    info.update(solver_status=sol, proof_status=proof, validation_status=val)
    if isinstance(cost, bool) or not isinstance(cost, (int, float)):
        info["cost"] = None
        return "FAIL", ("INVALID_RESULT" if val != "VALID" else "MISSING_OR_INVALID_COST"), info
    if not math.isfinite(cost):  # NaN/Inf maliyet PASS sayılamaz
        info["cost"] = None
        return "FAIL", "MISSING_OR_INVALID_COST", info
    info["cost"] = cost
    wall_ok = (isinstance(wall, (int, float)) and not isinstance(wall, bool)
               and math.isfinite(wall) and wall >= 0)
    if wall_ok:
        info["solver_wall_seconds"] = round(float(wall), 4)
    if val != "VALID":
        return "FAIL", "INVALID_RESULT", info
    if not wall_ok:  # solver_wall_seconds sonlu ve >= 0 olmalı; eksik/negatif/NaN -> FAIL
        return "FAIL", "MISSING_OR_INVALID_SOLVER_WALL", info
    if solver == ADAPTIVE_LNS_MATCHED_SOLVER_ID:
        if proof == "PROVEN_OPTIMAL":
            info.update(proof_status="NONE", solver_status="FAILED", validation_status="ERROR")
            return "FAIL", "ANTI_ELEVATION_VIOLATION", info
        if sol == "FEASIBLE" and proof == "NONE":
            return "PASS", "FEASIBLE_RESULT", info
        return "FAIL", "INVALID_RESULT", info
    # CP-SAT (§3.1 tablosu)
    if sol == "OPTIMAL" and proof == "PROVEN_OPTIMAL":
        return "PASS", "PROVEN_OPTIMAL_RESULT", info
    if sol == "FEASIBLE" and proof == "NONE":
        return "PASS", "FEASIBLE_RESULT", info  # optimum kanıtı DEĞİL
    if (sol == "OPTIMAL" and proof != "PROVEN_OPTIMAL") or (sol == "FEASIBLE" and proof == "PROVEN_OPTIMAL"):
        return "FAIL", "INCONSISTENT_PROOF", info
    return "FAIL", "INVALID_RESULT", info


def _make_record(plan_item: Dict[str, Any], result: str, cls: str, info: Dict[str, Any],
                 status: Optional[int], latency_ms: Optional[float], timed_out: bool,
                 is_mock: bool, error_code: Optional[str],
                 startup_diagnostics: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if is_mock:
        ev_class = MOCK_EVIDENCE
    else:
        ev_class = REAL_EVIDENCE if result == "PASS" else REAL_FAILURE
    lat = round(latency_ms, 2) if latency_ms is not None else None
    rec = {
        **{k: plan_item[k] for k in ("run_index", "problem_id", "n_tasks", "difficulty_profile",
                                     "instance_seed", "solver", "solver_label", "solver_seed")},
        "instance_sha256": plan_item["problem_sha256"],
        "smoke_result": result,
        "result_class": cls,
        "status_code": status,
        "validation_status": info["validation_status"],
        "solver_status": info["solver_status"],
        "proof_status": info["proof_status"],
        "cost": info["cost"],
        "optimality_proven": bool(cls == "PROVEN_OPTIMAL_RESULT"),
        "solver_wall_seconds": info["solver_wall_seconds"],
        "real_uvicorn_latency_ms": lat if (not is_mock and lat is not None) else "NOT_RUN",
        "mock_dispatch_latency_ms": lat if is_mock else "NOT_RUN",
        "timed_out": timed_out,
        "error_code": error_code if result == "FAIL" else None,
        "evidence_class": ev_class,
        "memory_usage": "NOT_MEASURED",
        "memory_source": "RLIMIT_AS 512 MiB sınır; RSS ölçülmez, NOT_MEASURED",
    }
    if startup_diagnostics is not None:
        rec["startup_diagnostics"] = startup_diagnostics
    return rec


def _blocked_record(plan_item: Dict[str, Any], is_mock: bool) -> Dict[str, Any]:
    info = {"cost": None, "solver_wall_seconds": None, "solver_status": "NOT_RUN",
            "proof_status": "NONE", "validation_status": "NOT_RUN"}
    rec = _make_record(plan_item, "NOT_RUN", BLOCKED_CODE, info, None, None, False, is_mock, BLOCKED_CODE)
    rec["error_code"] = BLOCKED_CODE
    rec["evidence_class"] = "NOT_RUN"
    rec["real_uvicorn_latency_ms"] = "NOT_RUN"
    rec["mock_dispatch_latency_ms"] = "NOT_RUN"
    return rec


# =============================================================================
# Yürütme
# =============================================================================
class _RequestBudget:
    """İkiden fazla /v1/solve isteğini yapısal olarak engeller (yeniden deneme yok)."""

    def __init__(self, post_fn: HttpPostFn):
        self._post = post_fn
        self.count = 0

    def __call__(self, url: str, payload: Dict[str, Any], timeout: float):
        if self.count >= MAX_REQUESTS:
            raise SmokeGateError(f"G8: en fazla {MAX_REQUESTS} istek; yeniden deneme/ek koşu yasak.")
        self.count += 1
        return self._post(url, payload, timeout)


def check_clean_git_tree(
    runner: Optional[Callable[[], str]] = None,
    expected_head_sha: Optional[str] = None,
    head_runner: Optional[Callable[[], str]] = None,
) -> str:
    """G1: temiz git ağacı VE beklenen HEAD SHA (yalnız gerçek yolda). Çözümlenen HEAD SHA'yı döndürür.

    Temiz ağaç tek başına yeterli değildir; `expected_head_sha` (40 hex) zorunludur ve HEAD ile
    birebir eşleşmelidir.
    """
    if not isinstance(expected_head_sha, str) or not GIT_SHA_REGEX.match(expected_head_sha):
        raise SmokeGateError("G1: gerçek koşu için 40 haneli beklenen HEAD SHA (--expected-head-sha) zorunludur.")
    out = runner() if runner else subprocess.run(
        ["git", "status", "--porcelain"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout
    if out.strip():
        raise SmokeGateError("G1: git çalışma ağacı temiz değil; koşu başlamaz.")
    head = (head_runner() if head_runner else subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout).strip()
    if not GIT_SHA_REGEX.match(head) or head != expected_head_sha:
        raise SmokeGateError("G1: git HEAD SHA beklenen değerle eşleşmiyor; koşu başlamaz.")
    return head


# Gerçek-ağ kanıtı yetkilendirmesi: yalnız varsayılan (r108) sunucu/HTTP taşıyıcısıyla yürütülen
# gerçek koşunun sonuç özeti burada kayıtlıdır. Enjekte/sahte taşıyıcı sonuçları kayıt dışı kalır
# ve gerçek kanıta terfi ettirilemez (save_smoke_reports doğrular).
_ATTESTED_REAL_DIGESTS: set = set()


def _result_digest(result: Dict[str, Any]) -> str:
    body = {k: v for k, v in result.items() if k != "run_id"}
    return _sha(json.dumps(body, sort_keys=True, ensure_ascii=False).encode())


LAST_STARTUP_DIAGNOSTICS: Dict[str, Any] = {}


@contextlib.contextmanager
def start_isolated_smoke_uvicorn_server(
    host: str = "127.0.0.1",
    port: Optional[int] = None,
    worktree_root: Optional[Path] = None,
    startup_timeout_sec: float = 6.0,
    rlimit_as_bytes: int = RLIMIT_AS_BYTES,
    tcp_probe_fn: Optional[Callable[[str, int, float], bool]] = None,
    diagnostics_collector: Optional[Dict[str, Any]] = None,
    worker_memory_mb: Optional[int] = None,
    cgroup_adapter: Optional[Any] = None,
) -> Generator[Optional[str], None, None]:
    """127.0.0.1 üzerinde tek worker Uvicorn sunucusunu HTTP /health çağırmadan başlatır.

    Güvenlik ve İki-Koşuluk İstek Bütçesi Sözleşmesi (G2, G3, G4, G8):
    - localhost literal 127.0.0.1 zorunlu; dış ağ veya alternatif host adresleri fail-closed reddedilir.
    - G3 (#205, pilot modeli): RLIMIT_AS 512 MiB sanal bellek tavanı çözücü worker alt-sürecine
      uygulanır (`qit_solver/http_execution.py`, `QIT_HTTP_SOLVER_MEMORY_MB`). Uvicorn sürecinin
      kendisine RLIMIT_AS uygulanmaz: OR-Tools import'u ~944 MiB sanal adres alanı ister ve 512 MiB
      altında sunucu başlayamaz (ilk smoke `SERVER_STARTUP_FAILED`). Bu, P6/S1 ve P6/S4 gerçek HTTP
      koşularının ve kontrollü yerel pilotun kullandığı yapılandırmadır. `rlimit_as_bytes` worker
      sınırıdır; 512 MiB dışındaki her değer Popen öncesinde fail-closed reddedilir.
    - Hazır olma kontrolü (readiness) YALNIZCA TCP bağlanabilirlik testi (socket.create_connection)
      ile yapılır. HTTP GET /health veya başka bir HTTP isteği KESİNLİKLE GÖNDERİLMEZ (çözüm öncesi HTTP istek sayısı = 0).
    - ÖNEMLİ KISITLAMA: TCP readiness yalnız soketin dinlediğini (port bağlanabilirliğini) gösterir;
      API /v1/solve uç noktasının mantıksal sağlığını veya çözücü yanıt verebilirliğini kanıtlamaz.
      API işlevsel sağlığı ilk gerçek solve isteğiyle sınanır; Koşu 1 başarısız olursa G7 kuralı uyarınca
      Koşu 2 kesinlikle gönderilmez ve süreç fail-closed durdurulur.
    - Başlangıç tanılaması: stderr DEVNULL yerine sınırlandırılmış geçici arabelleğe yönlendirilir;
      çökme, zaman aşımı veya bellek yetersizliği durumunda exit_code ve stderr_tail kaydedilir.
    - Çıkışta veya hatada terminate -> wait(3.0s) -> kill temizliği garanti edilir.
    """
    global LAST_STARTUP_DIAGNOSTICS
    initial_diag = {
        "exit_code": None,
        "ready": False,
        "timed_out": False,
        "early_crash": False,
        "startup_elapsed_sec": 0.0,
        "stderr_tail": "",
    }
    LAST_STARTUP_DIAGNOSTICS.clear()
    LAST_STARTUP_DIAGNOSTICS.update(initial_diag)
    if diagnostics_collector is not None:
        diagnostics_collector.clear()
        diagnostics_collector.update(initial_diag)

    if host != "127.0.0.1":
        raise SmokeGateError(
            f"G2 fail-closed: Smoke sunucusu güvenlik gereği yalnız literal '127.0.0.1' loopback adresiyle "
            f"çalıştırılabilir; dış ağ veya alternatif host '{host}' reddedildi."
        )

    # S2I-01 / S2-j fail-closed: Ortak bellek kapısı doğrulayıcısı (tek kanonik kontrol)
    try:
        validate_server_execution_guard(rlimit_as_bytes, worker_memory_mb)
    except SmokeResourceGuardError as exc:
        raise SmokeGateError(f"S2I-01 fail-closed: {exc}") from exc

    if cgroup_adapter is not None:
        # S2J-06 fail-closed: Gerçek sunucu başlatma yolunda (production Popen)
        # cgroup adaptörü kullanımı kesin olarak engellenmiştir.
        # Sahte simülasyon / mock backend verilse dahi gerçek bir alt-sürecin
        # cgroup korumasız başlatılmasına izin verilmez (fail-closed).
        raise SmokeCgroupExecutionBlockedError(
            "Cgroup adaptörü bu aşamada yalnızca bağımsız modelleme ve simülasyon "
            "amaçlıdır; gerçek sunucu başlatma yolunda (start_isolated_smoke_uvicorn_server) "
            "kullanılması engellenmiştir (fail-closed S2J-06). Gerçek cgroup izolasyonu için "
            "pre-exec atomik yerleştirme (örn. systemd-run --user --scope) onaylanana kadar "
            "sunucu başlatma yoluna cgroup adaptörü bağlanamaz."
        )

    cgroup_setup_done = False
    proc = None
    stderr_file = None
    ready = False
    early_crash = False
    start_time = time.monotonic()
    deadline = start_time + startup_timeout_sec

    def _default_probe(h: str, p: int, to: float) -> bool:
        try:
            with socket.create_connection((h, p), timeout=to):
                return True
        except Exception:
            return False

    probe = tcp_probe_fn or _default_probe

    def _collect_diagnostics(is_ready: bool, is_crashed: bool):
        exit_code = proc.poll() if proc is not None else None
        stderr_tail = ""
        if stderr_file is not None:
            try:
                # S2G-02: stderr'in tamamını RAM'e yüklemek yerine dosya sonundan en fazla 2048 byte okunur
                stderr_file.seek(0, os.SEEK_END)
                size = stderr_file.tell()
                offset = max(0, size - 2048)
                stderr_file.seek(offset)
                raw_bytes = stderr_file.read(2048)
                stderr_tail = raw_bytes.decode("utf-8", errors="replace").strip()
            except Exception:
                stderr_tail = ""
        elapsed = round(time.monotonic() - start_time, 3)
        collected = {
            "exit_code": exit_code,
            "ready": is_ready,
            "timed_out": bool(not is_ready and not is_crashed),
            "early_crash": is_crashed,
            "startup_elapsed_sec": elapsed,
            "stderr_tail": stderr_tail,
        }
        LAST_STARTUP_DIAGNOSTICS.update(collected)
        if diagnostics_collector is not None:
            diagnostics_collector.update(collected)

    try:
        # S2J-03: Kurulumdan itibaren tüm akış dış try/finally altındadır
        if cgroup_adapter is not None:
            cgroup_adapter.setup()
            cgroup_setup_done = True

        if worktree_root is None:
            worktree_root = REPO_ROOT

        if port is None:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind((host, 0))
                port = s.getsockname()[1]

        env = os.environ.copy()
        env["PYTHONPATH"] = str(worktree_root) + ":" + env.get("PYTHONPATH", "")
        # G3: worker sınırı yukarıdaki ortak kapıda 512 MiB olarak doğrulandı; miras alınan ortam
        # değerinden bağımsız olarak açıkça yazılır. Uvicorn'a preexec RLIMIT_AS uygulanmaz.
        worker_mem = worker_memory_mb if worker_memory_mb is not None else (rlimit_as_bytes // (1024 * 1024))
        env["QIT_HTTP_SOLVER_MEMORY_MB"] = str(worker_mem)
        env["QIT_HTTP_SOLVER_MAX_ACTIVE"] = "1"

        try:
            stderr_file = tempfile.TemporaryFile(mode="w+b")
        except Exception:
            stderr_file = None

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
                stderr=stderr_file if stderr_file is not None else subprocess.DEVNULL,
                env=env,
                start_new_session=True,
            )
        except Exception as exc:
            sys.stderr.write(f"[FAIL-CLOSED] Uvicorn alt-süreci başlatılamadı: {exc}\n")
            early_crash = True
            err_diag = {"early_crash": True, "stderr_tail": str(exc)}
            LAST_STARTUP_DIAGNOSTICS.update(err_diag)
            if diagnostics_collector is not None:
                diagnostics_collector.update(err_diag)
            yield None
            return

        if cgroup_adapter is not None:
            try:
                cgroup_adapter.attach_pid(proc.pid)
            except Exception as exc:
                sys.stderr.write(f"[FAIL-CLOSED] PID cgroup'a eklenemedi: {exc}\n")
                early_crash = True
                err_diag = {"early_crash": True, "stderr_tail": f"cgroup_attach_failed: {exc}"}
                LAST_STARTUP_DIAGNOSTICS.update(err_diag)
                if diagnostics_collector is not None:
                    diagnostics_collector.update(err_diag)
                yield None
                return

        base_url = f"http://{host}:{port}"

        while time.monotonic() < deadline:
            if proc.poll() is not None:
                early_crash = True
                break
            if probe(host, port, 0.2):
                ready = True
                break
            time.sleep(0.05)

        _collect_diagnostics(is_ready=ready, is_crashed=early_crash)
        if not ready:
            yield None
        else:
            yield base_url
    finally:
        # S2I-02: Süreç grubu temizliği (killpg)
        if proc is not None:
            # Aşama 1: SIGTERM
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            except Exception:
                if proc.poll() is None:
                    try:
                        proc.terminate()
                    except Exception:
                        pass

            try:
                proc.wait(timeout=3.0)
            except (subprocess.TimeoutExpired, Exception):
                pass

            # Aşama 2: SIGKILL (Lider erken çıksa bile grupta kalan süreçler için denenir)
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            except Exception:
                if proc.poll() is None:
                    try:
                        proc.kill()
                    except Exception:
                        pass

            try:
                proc.wait(timeout=2.0)
            except Exception:
                pass

            _collect_diagnostics(is_ready=ready, is_crashed=early_crash)

        if stderr_file is not None:
            try:
                stderr_file.close()
            except Exception:
                pass

        # S2J-01 & S2J-03: Yaprak cgroup temizliği (hata gizlenmez)
        if cgroup_adapter is not None and cgroup_setup_done:
            try:
                cgroup_adapter.teardown()
            except SmokeCgroupTeardownError as td_err:
                td_diag = {"cgroup_teardown_error": str(td_err)}
                LAST_STARTUP_DIAGNOSTICS.update(td_diag)
                if diagnostics_collector is not None:
                    diagnostics_collector.update(td_diag)
                raise


_CANONICAL_SMOKE_UVICORN_SERVER = start_isolated_smoke_uvicorn_server
from scripts import run_p6_s5_cpsat_lns_108 as _r108_module
_CANONICAL_R108_HTTP_POST = getattr(_r108_module, "http_post_solve_request", None)


def _transport_is_trusted(server_ctx_factory: Any, http_post_fn: Any) -> bool:
    """Taşıyıcı, smoke'un kendi TCP-readiness sunucusu ve r108'in HTTP post fonksiyonu mu? (Sahte/enjekte -> False.)

    S2F-01: @contextlib.contextmanager dekoratörü nedeniyle `start_isolated_smoke_uvicorn_server` fonksiyonunun
    `__code__.co_filename` özniteliği stdlib `contextlib.py` dosyasına işaret eder; asıl fonksiyon kodu
    `__wrapped__.__code__` içinde yer alır. Bu fonksiyon decorator-safe inceleme yaparak:
    1. server_ctx_factory ve http_post_fn None olmalıdır (dışarıdan callable enjeksiyonu yasaktır).
    2. Modüldeki callable başlangıçta saklanan kanonik nesne (`_CANONICAL_SMOKE_UVICORN_SERVER`) ile özdeş olmalıdır.
    3. `__wrapped__` nesnesi mevcut, bu modülde tanımlı, `co_name == 'start_isolated_smoke_uvicorn_server'` ve
       co_filename bu dosyanın tam yolu ile eşleşmelidir.
    4. r108.http_post_solve_request kanonik nesne (`_CANONICAL_R108_HTTP_POST`) ile özdeş, r108 modülünde tanımlı ve
       r108 dosya yoluyla tam eşleşmelidir.
    Herhangi bir tahrifat, sahte `__wrapped__` veya monkeypatch girişiminde fail-closed `False` döner.
    """
    if server_ctx_factory is not None or http_post_fn is not None:
        return False

    current_module = sys.modules.get(__name__)
    if current_module is None:
        return False

    srv = getattr(current_module, "start_isolated_smoke_uvicorn_server", None)
    post = getattr(_r108_module, "http_post_solve_request", None)
    this_file = getattr(current_module, "__file__", None)
    r108_file = getattr(_r108_module, "__file__", None)

    if srv is None or post is None or this_file is None or r108_file is None:
        return False

    if srv is not _CANONICAL_SMOKE_UVICORN_SERVER:
        return False
    if post is not _CANONICAL_R108_HTTP_POST:
        return False

    wrapped_srv = getattr(srv, "__wrapped__", None)
    if wrapped_srv is None:
        return False

    if getattr(wrapped_srv, "__module__", None) != __name__:
        return False
    srv_code = getattr(wrapped_srv, "__code__", None)
    if srv_code is None or getattr(srv_code, "co_name", None) != "start_isolated_smoke_uvicorn_server":
        return False
    try:
        if Path(srv_code.co_filename).resolve() != Path(this_file).resolve():
            return False
    except Exception:
        return False

    if getattr(post, "__module__", None) != _r108_module.__name__:
        return False
    post_code = getattr(post, "__code__", None)
    if post_code is None or getattr(post_code, "co_name", None) != "http_post_solve_request":
        return False
    try:
        if Path(post_code.co_filename).resolve() != Path(r108_file).resolve():
            return False
    except Exception:
        return False

    return True


def generate_run_id() -> str:
    """Çakışmaya karşı güvenli otomatik run_id (UTC zaman + 64-bit rastgele)."""
    return f"smoke-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}-{secrets.token_hex(4)}"


def _optimum_claim(records: List[Dict[str, Any]]) -> str:
    """Optimum iddiasını kayıtlardan türetir (#328).

    Yalnız VALID, PROVEN_OPTIMAL_RESULT ve optimality_proven=True kayıt optimum sayılır;
    iddia bu tek örnekle sınırlıdır (INSTANCE_ONLY). FEASIBLE ve proof_status=NONE sonuçlar
    optimum sayılmaz.
    """
    proven = [r for r in records
              if r.get("result_class") == "PROVEN_OPTIMAL_RESULT"
              and r.get("optimality_proven") is True
              and r.get("validation_status") == "VALID"]
    if not proven:
        return "none (kanıtlanmış optimum yok; FEASIBLE ve proof_status=NONE sonuçlar optimum sayılmaz)"
    parts = ", ".join(f"{r['solver']} PROVEN_OPTIMAL cost={r['cost']}" for r in proven)
    return (f"{parts} (INSTANCE_ONLY: yalnız {SMOKE_PROBLEM_ID}; "
            "FEASIBLE ve proof_status=NONE sonuçlar optimum sayılmaz)")


def _result_envelope(records: List[Dict[str, Any]], is_mock: bool, requests_sent: int, run_id: Optional[str],
                     git_head_sha: Optional[str] = None, network_provenance: str = "NONE") -> Dict[str, Any]:
    ok = len(records) == 2 and all(r["smoke_result"] == "PASS" for r in records)
    if is_mock:
        ev, status = MOCK_EVIDENCE, "MOCK_PASS" if ok else "MOCK_FAIL"
    else:
        ev, status = (REAL_EVIDENCE, "PASS") if ok else (REAL_FAILURE, "FAIL")
    return {
        "schema": "p6_s5_s2d_two_run_smoke/v1",
        "run_id": run_id,
        "status": status,
        "evidence_class": ev,
        "state_label": STATUS_PREPARED if is_mock else "EXECUTED_AWAITING_HUMAN_REVIEW",
        "requests_sent": requests_sent,
        "max_requests": MAX_REQUESTS,
        "git_head_sha": git_head_sha,
        "network_provenance": network_provenance,
        "problem_id": SMOKE_PROBLEM_ID,
        "problem_sha256": GOLDEN_PROBLEM_SHA256,
        "optimum_claim": _optimum_claim(records),
        "records": records,
        "agent_test_label": "AGENT_REPORTED / CI_UNVERIFIED",
    }


def run_two_run_smoke(
    mock: bool = False,
    authorize_smoke: bool = False,
    confirm_smoke_run: bool = False,
    env: Optional[Dict[str, str]] = None,
    run_id: Optional[str] = None,
    server_ctx_factory: Optional[Callable[[], Any]] = None,
    http_post_fn: Optional[HttpPostFn] = None,
    git_status_runner: Optional[Callable[[], str]] = None,
    expected_head_sha: Optional[str] = None,
    git_head_runner: Optional[Callable[[], str]] = None,
) -> Dict[str, Any]:
    """İki koşuluk smoke. mock=True hiçbir ağ/çözücü/süreç açmaz (http_post_fn zorunlu mock)."""
    if not mock:
        check_smoke_authorization(authorize_smoke, confirm_smoke_run, env)  # G0
        head_sha = check_clean_git_tree(git_status_runner, expected_head_sha, git_head_runner)  # G1

    problem = build_smoke_problem()  # G5
    golden_bytes = json.dumps(problem, sort_keys=True).encode()
    plan = build_smoke_plan()
    if len(plan) != MAX_REQUESTS:
        raise SmokeGateError("G8: plan tam 2 koşu olmalı.")

    if mock:
        if http_post_fn is None:
            http_post_fn = mock_http_post
        post = _RequestBudget(http_post_fn)
        records = _execute(plan, problem, golden_bytes, "http://mock.invalid", post, True)
        return _result_envelope(records, True, post.count, run_id)

    # Gerçek yol — yalnız yukarıdaki üçlü onaydan sonra erişilir.
    # S2G-03: Her çalıştırma başında tanılama durumu sıfırlanır ve yerel toplayıcı kullanılır
    global LAST_STARTUP_DIAGNOSTICS
    LAST_STARTUP_DIAGNOSTICS.clear()
    local_diagnostics: Dict[str, Any] = {}

    trusted = _transport_is_trusted(server_ctx_factory, http_post_fn)
    if server_ctx_factory is None or http_post_fn is None:
        from scripts import run_p6_s5_cpsat_lns_108 as r108  # yalnız HTTP post yardımcısı; run_108_benchmark ÇAĞRILMAZ

        server_ctx_factory = server_ctx_factory or (
            lambda: start_isolated_smoke_uvicorn_server(
                host="127.0.0.1",
                rlimit_as_bytes=RLIMIT_AS_BYTES,
                startup_timeout_sec=6.0,
                diagnostics_collector=local_diagnostics,
            )
        )
        http_post_fn = http_post_fn or r108.http_post_solve_request
    post = _RequestBudget(http_post_fn)
    with server_ctx_factory() as base_url:
        if not base_url:
            if local_diagnostics:
                diag = dict(local_diagnostics)
                diag["run_id"] = run_id
                diag["diagnostics_source"] = "CANONICAL_UVICORN_SUBPROCESS"
            elif LAST_STARTUP_DIAGNOSTICS:
                diag = dict(LAST_STARTUP_DIAGNOSTICS)
                diag["run_id"] = run_id
                diag["diagnostics_source"] = "CUSTOM_SMOKE_UVICORN_FACTORY"
            else:
                diag = {
                    "exit_code": None,
                    "ready": False,
                    "timed_out": False,
                    "early_crash": False,
                    "startup_elapsed_sec": 0.0,
                    "stderr_tail": "",
                    "run_id": run_id,
                    "diagnostics_source": "EXTERNAL_OR_INJECTED_FACTORY_NO_DIAGNOSTICS",
                }
            rec1 = _make_record(plan[0], "FAIL", "SERVER_STARTUP_FAILED",
                                {"cost": None, "solver_wall_seconds": None, "solver_status": "FAILED",
                                 "proof_status": "NONE", "validation_status": "ERROR"},
                                None, None, False, False, "SERVER_STARTUP_FAILED",
                                startup_diagnostics=diag)
            records = [rec1, _blocked_record(plan[1], False)]
        else:
            if not str(base_url).startswith("http://127.0.0.1:"):
                raise SmokeGateError("G2: yalnız 127.0.0.1 loopback.")
            records = _execute(plan, problem, golden_bytes, base_url, post, False)
    if not trusted:
        # Enjekte/sahte taşıyıcı: kod yolu sınanır ama GERÇEK AĞ KANITI DEĞİLDİR -> mock etiketi.
        records = [{**r, "evidence_class": MOCK_EVIDENCE if r["evidence_class"] != "NOT_RUN" else "NOT_RUN",
                    "mock_dispatch_latency_ms": r["real_uvicorn_latency_ms"],
                    "real_uvicorn_latency_ms": "NOT_RUN"} for r in records]
        return _result_envelope(records, True, post.count, run_id, head_sha, "INJECTED_TRANSPORT_NOT_REAL_NETWORK")
    result = _result_envelope(records, False, post.count, run_id, head_sha, "ACTUAL_SOCKET_DEFAULT_TRANSPORT")
    _ATTESTED_REAL_DIGESTS.add(_result_digest(result))
    return result


def _execute(plan, problem, golden_bytes, base_url, post, is_mock) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    failed = False
    for item in plan:
        if failed:
            records.append(_blocked_record(item, is_mock))  # G7
            continue
        payload = build_smoke_payload(problem, item["solver"])
        _validate_payload(payload, item["solver"], golden_bytes)
        try:
            status, body, ms, timed_out, err = post(base_url, payload, TIME_LIMIT_SEC + SOCKET_TIMEOUT_MARGIN_SEC)
        except SmokeGateError:
            raise
        except Exception as exc:  # bilinmeyen istemci hatası -> fail-closed
            status, body, ms, timed_out, err = None, {}, None, False, f"CONNECTION_ERROR:{type(exc).__name__}"
        result, cls, info = classify_response(item["solver"], status, body, timed_out, err)
        if result == "PASS" and not (isinstance(ms, (int, float)) and not isinstance(ms, bool)
                                     and math.isfinite(ms) and ms >= 0):
            result, cls = "FAIL", "INVALID_LATENCY"  # RTT sonlu ve >= 0 olmalı
        records.append(_make_record(item, result, cls, info, status, ms, timed_out, is_mock, err or cls))
        failed = result != "PASS"
    return records


# =============================================================================
# Deterministik mock (ağ yok, çözücü yok)
# =============================================================================
def mock_http_post(url: str, payload: Dict[str, Any], timeout: float):
    """Sentetik yanıt; hiçbir soket açmaz."""
    if payload["solver"] == CP_SAT_SOLVER_ID:
        body = {"validation_status": "VALID", "solver_status": "OPTIMAL", "objective_value": 201.0,
                "evidence": {"proof_status": "PROVEN_OPTIMAL", "solver_wall_seconds": 0.5}}
    else:
        body = {"validation_status": "VALID", "solver_status": "FEASIBLE", "objective_value": 201.0,
                "evidence": {"proof_status": "NONE", "solver_wall_seconds": 0.4}}
    return 200, body, 1.0, False, None


# =============================================================================
# Rapor yazımı (yalıtılmış) ve okuyucu
# =============================================================================
def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _render_csv(records: List[Dict[str, Any]]) -> str:
    buf = io.StringIO()
    cols = list(records[0].keys())
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
    w.writeheader()
    for r in records:
        w.writerow(r)
    return buf.getvalue()


def _render_md(result: Dict[str, Any]) -> str:
    lines = [f"# P6/S5/S2-d İki Koşuluk Smoke — {result['status']}", "",
             f"- run_id: `{result['run_id']}`", f"- evidence_class: `{result['evidence_class']}`",
             f"- requests_sent: {result['requests_sent']}/{result['max_requests']}",
             f"- optimum_claim: {result['optimum_claim']}", "",
             "| # | solver | sonuç | sınıf | cost | proof | RTT ms | solver s |", "|---|---|---|---|---|---|---|---|"]
    for r in result["records"]:
        rtt = r["real_uvicorn_latency_ms"] if r["real_uvicorn_latency_ms"] != "NOT_RUN" else r["mock_dispatch_latency_ms"]
        lines.append(f"| {r['run_index']} | {r['solver']} | {r['smoke_result']} | {r['result_class']} | "
                     f"{r['cost']} | {r['proof_status']} | {rtt} | {r['solver_wall_seconds']} |")
    lines += ["", "RSS: NOT_MEASURED. Güç kaybı dayanıklılığı (fsync) iddia edilmez.", ""]
    return "\n".join(lines)


def _smoke_root() -> Path:
    return (REPO_ROOT / "reports" / "smoke").resolve()


def _guard_output_dir(output_dir: Path) -> Path:
    """Çıktı dizini (REPO/reports/smoke) kökünün GERÇEK alt dizini olmalı.

    Kökün kendisi, `..` ile kaçış, symlink, dış dizin (/tmp/smoke, experiments/m3/smoke) ve frozen
    alt dizinler reddedilir.
    """
    raw = Path(output_dir)
    out = raw.resolve()
    root = _smoke_root()
    if os.path.abspath(raw) != str(out):  # symlink / '..' bileşeni var
        raise SmokeGateError("Smoke çıktı dizini symlink veya '..' içeremez.")
    if out == root or not out.is_relative_to(root):
        raise SmokeGateError(f"Smoke raporları yalnız {root} altındaki gerçek bir alt dizine yazılabilir.")
    if out.relative_to(root).parts[0] in FROZEN_SMOKE_SUBDIRS:
        raise SmokeGateError("Frozen smoke/golden dizinlerine yazılamaz.")
    return out


def _verify_evidence_integrity(result: Dict[str, Any]) -> None:
    """Etiket ile gerçeklik tutarlılığı: sahte/mock sonuç gerçek-ağ kanıtına terfi ettirilemez."""
    ev, status = result.get("evidence_class"), result.get("status")
    records = result.get("records") or []
    if ev == MOCK_EVIDENCE:
        if status not in ("MOCK_PASS", "MOCK_FAIL") or any(
                r.get("evidence_class") not in (MOCK_EVIDENCE, "NOT_RUN") for r in records):
            raise SmokeGateError("Mock sonuç etiketleri tutarsız; kaydedilmedi.")
        return
    if ev not in (REAL_EVIDENCE, REAL_FAILURE) or status not in ("PASS", "FAIL"):
        raise SmokeGateError("Bilinmeyen evidence_class/status; kaydedilmedi.")
    if _result_digest(result) not in _ATTESTED_REAL_DIGESTS or \
            result.get("network_provenance") != "ACTUAL_SOCKET_DEFAULT_TRANSPORT":
        raise SmokeGateError("Gerçek-ağ kanıtı yetkili (actual-socket) yürütme bağlamından gelmiyor; "
                             "mock/enjekte sonuç gerçek kanıt olarak kaydedilemez.")


def save_smoke_reports(result: Dict[str, Any], output_dir: Path = SMOKE_REPORT_DIR,
                       run_id: Optional[str] = None) -> Dict[str, Any]:
    """Immutable run paketi + SHA-256 manifest yazar; yalnız PASS ve gerçek kanıtta pointer günceller."""
    run_id = run_id or result.get("run_id")
    if not run_id or not RUN_ID_REGEX.match(run_id):
        raise SmokeGateError("Geçersiz run_id.")
    out = _guard_output_dir(output_dir)
    _verify_evidence_integrity(result)
    result = {**result, "run_id": run_id}
    is_mock = result["evidence_class"] == MOCK_EVIDENCE
    run_dir = out / RUNS_SUBDIR / run_id
    run_dir.parent.mkdir(parents=True, exist_ok=True)
    try:
        run_dir.mkdir(exist_ok=False)  # run_id çakışması -> FileExistsError (immutable)
    except FileExistsError as exc:
        raise SmokeGateError(f"run_id zaten kullanılmış (immutable): {run_id}") from exc

    contents = {
        f"{SMOKE_FILE_STEM}{SMOKE_EXTS[0]}": (json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode(),
        f"{SMOKE_FILE_STEM}{SMOKE_EXTS[1]}": _render_csv(result["records"]).encode(),
        f"{SMOKE_FILE_STEM}{SMOKE_EXTS[2]}": _render_md(result).encode(),
    }
    files_meta: Dict[str, Dict[str, Any]] = {}
    for name, data in contents.items():
        assert name not in FORBIDDEN_108_NAMES
        (run_dir / name).write_bytes(data)
        files_meta[name] = {"sha256": _sha(data), "size_bytes": len(data)}
    manifest = {"run_id": run_id, "status": result["status"], "evidence_class": result["evidence_class"],
                "files": files_meta}
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (run_dir / PACKAGE_MANIFEST).write_bytes(manifest_bytes)

    pointer_written = False
    if result["status"] in ("PASS", "MOCK_PASS"):  # başarısızlıkta pointer güncellenmez
        pointer = {"run_id": run_id, "run_dir_rel": f"{RUNS_SUBDIR}/{run_id}", "status": result["status"],
                   "evidence_class": result["evidence_class"], "manifest_sha256": _sha(manifest_bytes),
                   "files": {n: {"filename": n, "sha256": m["sha256"], "size_bytes": m["size_bytes"]}
                             for n, m in files_meta.items()}}
        pname = SMOKE_MOCK_POINTER if is_mock else SMOKE_POINTER
        tmp = out / f".{pname}.{run_id}.tmp"
        tmp.write_text(json.dumps(pointer, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, out / pname)  # crash-safe görünürlük; fsync yok -> power-loss iddiası yok
        pointer_written = True
    return {"run_dir": run_dir, "manifest_sha256": _sha(manifest_bytes), "pointer_written": pointer_written}


def resolve_smoke_package(output_dir: Path = SMOKE_REPORT_DIR, allow_mock: bool = False) -> Dict[str, Any]:
    """Smoke'a özgü okuyucu (108 okuyucusundan bağımsız). Her eksik/uyumsuzluk fail-closed."""
    out = Path(output_dir)
    pname = SMOKE_MOCK_POINTER if allow_mock else SMOKE_POINTER
    ppath = out / pname
    if not ppath.exists():
        raise FileNotFoundError(f"Smoke işaretçisi bulunamadı: {ppath}")
    pointer = json.loads(ppath.read_text(encoding="utf-8"))
    rid = pointer.get("run_id")
    rel = pointer.get("run_dir_rel")
    if not rid or not RUN_ID_REGEX.match(str(rid)) or rel != f"{RUNS_SUBDIR}/{rid}":
        raise SmokePackageError("Geçersiz run_id/run_dir_rel.")
    run_dir = out / rel
    mpath = run_dir / PACKAGE_MANIFEST
    if not mpath.exists():
        raise FileNotFoundError(f"manifest.json yok: {mpath}")
    expected = pointer.get("manifest_sha256")
    if not isinstance(expected, str) or not SHA_REGEX.match(expected):
        raise SmokePackageError("manifest_sha256 zorunludur (eksik/boş/geçersiz).")
    mbytes = mpath.read_bytes()
    if _sha(mbytes) != expected:
        raise SmokePackageError("manifest.json SHA-256 uyumsuz.")
    manifest = json.loads(mbytes.decode("utf-8"))
    for k in ("run_id", "status", "evidence_class"):
        if manifest.get(k) != pointer.get(k):
            raise SmokePackageError(f"İşaretçi/manifest {k} uyumsuz.")
    ev = pointer.get("evidence_class")
    if ev == MOCK_EVIDENCE and not allow_mock:
        raise SmokePackageError("Mock kaynak gerçek kanıt olarak kabul edilmez.")
    if not allow_mock and ev != REAL_EVIDENCE:
        raise SmokePackageError(f"Gerçek yol yalnız {REAL_EVIDENCE} kabul eder: {ev}")
    pfiles = pointer.get("files") or {}
    mfiles = manifest.get("files") or {}
    if len(pfiles) != 3 or sorted(Path(n).suffix for n in pfiles) != sorted(SMOKE_EXTS) or set(pfiles) != set(mfiles):
        raise SmokePackageError("Tam olarak 3 dosya (.json/.csv/.md) gerekir.")
    actual = sorted(p.name for p in run_dir.iterdir())
    if actual != sorted(list(pfiles) + [PACKAGE_MANIFEST]):
        raise SmokePackageError(f"Run dizininde eksik/fazla dosya: {actual}")
    paths = {}
    for name, meta in pfiles.items():
        data = (run_dir / name).read_bytes()
        if len(data) != meta.get("size_bytes") or len(data) != mfiles[name].get("size_bytes"):
            raise SmokePackageError(f"Boyut uyumsuz: {name}")
        if _sha(data) != meta.get("sha256") or meta.get("sha256") != mfiles[name].get("sha256"):
            raise SmokePackageError(f"SHA-256 uyumsuz: {name}")
        paths[name] = run_dir / name
    return {"pointer": pointer, "manifest": manifest, "run_dir": run_dir, "verified_files": paths}


def check_rlimit_feasibility(
    rlimit_bytes: int = RLIMIT_AS_BYTES,
    timeout_sec: float = 3.0,
    worktree_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Ağsız/çözücüsüz tanılama: Verilen RLIMIT_AS sınırında OR-Tools / qit_solver.api import fizibilitesini ölçer.

    DİKKAT (S2G-01 / S2G-04):
    - Bu fonksiyon gerçek yeni bir Python alt-süreci (subprocess.Popen) başlatır ve preexec_fn
      ile RLIMIT_AS sınırını uygulayarak qit_solver.api (OR-Tools modülleri) içe aktarımını dener.
    - HTTP sunucusu açmaz ve optimizasyon çözücüsü ÇALIŞTIRMAZ; ancak gerçek alt-süreç ve
      C++ kütüphane dinamik yüklemesi yürütür. Bu adım, yalnız rapor okumaya yetki veren talimatlardan
      kesinlikle ayrı tutulmalıdır.
    - İSPAT KAPSAMI SINIRLIDIR (S2G-04): Bu tanılama yalnızca modül yükleme (import) aşamasının
      fizibilitesini doğrular. Çözücü çalıştırma, gerçek bellek/CPU tüketimi ve sistem kararlılığı
      bu fonksiyonun kapsamı dışındadır. 512 MiB sanal bellek tavanının yükseltilmesi ayrı bir insan
      kararı ve operasyonel onay gerektirir.
    """
    root = worktree_root or REPO_ROOT
    env = os.environ.copy()
    env["PYTHONPATH"] = str(root) + ":" + env.get("PYTHONPATH", "")

    def _set():
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (rlimit_bytes, rlimit_bytes))

    cmd = [
        sys.executable,
        "-c",
        "import sys; import qit_solver.api; print('IMPORT_OK')",
    ]
    t0 = time.monotonic()
    timed_out = False
    exit_code = None
    stderr_tail = ""
    stdout_text = ""
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            preexec_fn=_set,
        )
        try:
            out, err = proc.communicate(timeout=timeout_sec)
            exit_code = proc.returncode
            stdout_text = out.decode("utf-8", errors="replace").strip()
            stderr_tail = err.decode("utf-8", errors="replace")[-1024:].strip()
        except subprocess.TimeoutExpired:
            timed_out = True
            proc.kill()
            out, err = proc.communicate()
            exit_code = proc.returncode
            stderr_tail = err.decode("utf-8", errors="replace")[-1024:].strip()
    except Exception as exc:
        stderr_tail = str(exc)

    elapsed = round(time.monotonic() - t0, 3)
    feasible = bool(exit_code == 0 and "IMPORT_OK" in stdout_text and not timed_out)
    return {
        "rlimit_as_bytes": rlimit_bytes,
        "rlimit_as_mib": round(rlimit_bytes / (1024 * 1024), 2),
        "feasible": feasible,
        "timed_out": timed_out,
        "exit_code": exit_code,
        "elapsed_sec": elapsed,
        "stderr_tail": stderr_tail,
        "diagnostic_summary": "FEASIBLE" if feasible else (
            "TIMEOUT_ALLOCATOR_SPIN" if timed_out else f"IMPORT_FAILED_EXIT_{exit_code}"
        ),
        "proof_scope": "MODULE_IMPORT_FEASIBILITY_ONLY_NO_SOLVE_NO_LOAD",
        "scope_limitation": (
            "Yalnızca modül içe aktarma aşamasını ölçer; çözücü çalıştırma ve sistem stabilitesi "
            "bu ölçümün kapsamı dışındadır. 512 MiB sanal bellek tavanının yükseltilmesi ayrı insan kararı gerektirir."
        ),
        "virtual_memory_ceiling_status": "512_MIB_UNCHANGED",
    }


# =============================================================================
# CLI
# =============================================================================
def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="P6/S5/S2-d iki koşuluk smoke yürütücüsü. Varsayılan: PREPARED_NOT_EXECUTED; "
                    "--help/--dry-run/--mock ağ veya çözücü başlatmaz.")
    ap.add_argument("--dry-run", action="store_true", help="Planı yazdır; hiçbir şey çalıştırma.")
    ap.add_argument(
        "--diagnose-rlimit",
        action="store_true",
        help="Ağsız ve çözücüsüz RLIMIT_AS import fizibilitesini gerçek alt-süreçle dener "
             "(HTTP ve çözücü çalıştırmaz; ancak gerçek alt-süreç ve OR-Tools C++ importu başlatır; "
             "çalıştırmak için --confirm-subprocess-diagnostic onayı zorunludur).",
    )
    ap.add_argument(
        "--confirm-subprocess-diagnostic",
        action="store_true",
        help="Gerçek alt-süreç ve import tanılamasının çalıştırılması için açık operatör onayı (S2G-01).",
    )
    ap.add_argument("--mock", action="store_true", help="Sentetik, ağsız çalıştırma.")
    ap.add_argument("--authorize-smoke", action="store_true", help="Ayrı insan onayı bayrağı 1/2.")
    ap.add_argument("--confirm-smoke-run", action="store_true", help="Ayrı insan onayı bayrağı 2/2.")
    ap.add_argument("--run-id", default=None,
                    help="Gerçek koşuda verilmezse çakışmasız otomatik üretilir; kanıt kaydı ZORUNLUDUR.")
    ap.add_argument("--expected-head-sha", default=None, help="Gerçek koşu için zorunlu 40 haneli git HEAD SHA (G1).")
    ap.add_argument("--output-dir", default=str(SMOKE_REPORT_DIR))
    args = ap.parse_args(argv)

    if args.dry_run:
        print(json.dumps({"status": STATUS_PREPARED, "plan": build_smoke_plan(),
                          "gates": "G0-G8", "executed": False}, indent=2))
        return 0
    if args.diagnose_rlimit:
        if not args.confirm_subprocess_diagnostic:
            print(
                "[BLOCKED] S2G-01 fail-closed: --diagnose-rlimit gerçek yeni bir Python alt-süreci "
                "başlatır ve OR-Tools modüllerini RLIMIT_AS altında yükler. Bu salt statik/mock bir kontrol değildir. "
                "Çalıştırmak için açık onay bayrağı '--confirm-subprocess-diagnostic' zorunludur.",
                file=sys.stderr,
            )
            return 2
        diag = check_rlimit_feasibility()
        print(json.dumps(diag, indent=2))
        return 0
    real = not args.mock
    run_id = args.run_id
    out_dir = Path(args.output_dir)
    try:
        if real:
            # Kanıt kaydı zorunlu: yetki kontrolünden sonra, HİÇBİR istekten ÖNCE run_id ve çıktı dizini doğrulanır.
            check_smoke_authorization(args.authorize_smoke, args.confirm_smoke_run)
            run_id = run_id or generate_run_id()
            if not RUN_ID_REGEX.match(run_id):
                raise SmokeGateError("Geçersiz run_id.")
            guarded = _guard_output_dir(out_dir)
            if (guarded / RUNS_SUBDIR / run_id).exists():
                raise SmokeGateError(f"run_id zaten kullanılmış (immutable): {run_id}")
        result = run_two_run_smoke(mock=args.mock, authorize_smoke=args.authorize_smoke,
                                   confirm_smoke_run=args.confirm_smoke_run, run_id=run_id,
                                   expected_head_sha=args.expected_head_sha)
    except SmokeAuthorizationError as exc:
        print(f"[BLOCKED] {exc}", file=sys.stderr)
        return 2
    except SmokeGateError as exc:
        print(f"[GATE FAIL] {exc}", file=sys.stderr)
        return 3
    if real or run_id:
        try:
            save_smoke_reports(result, out_dir, run_id)
        except (SmokeGateError, OSError) as exc:  # kanıt kaydı başarısızsa sessiz başarı YOK
            print(f"[EVIDENCE NOT SAVED] {exc}", file=sys.stderr)
            return 4
    print(json.dumps({"status": result["status"], "requests_sent": result["requests_sent"], "run_id": run_id}))
    return 0 if result["status"] in ("PASS", "MOCK_PASS") else 1


if __name__ == "__main__":
    sys.exit(main())
