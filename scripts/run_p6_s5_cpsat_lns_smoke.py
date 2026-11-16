#!/usr/bin/env python3
"""
QIT P6/S5/S1 — CP-SAT ve Adaptive LNS (Matched) İki Eksenli Problem Üreteci ve 8 Koşuluk Başlangıç Doğrulaması.

Kapsam ve Amaç:
1. İki Eksenli Tohumlama Protokolü:
   - Eksen 1: Problem Örneği Tohumu (S_instance; 101, 102). Problem matrislerini, maliyetleri,
     kapasiteleri ve uygunluk kısıtlarını deterministik olarak şekillendirir.
   - Eksen 2: Çözücü Tohumu (S_solver; 42). CP-SAT (random_seed) ve Adaptive LNS (seed) dahili
     arama rassallığını kontrol eder.
2. Eşleşen Örnek (Matched Instance) İlkesi:
   - Aynı (profile, instance_seed) çifti için tek bir problem örneği üretilir ve SHA-256 özeti dondurulur.
   - Hem CP-SAT hem de Adaptive LNS birebir aynı girdi örneğini çözer.
3. Deney Matrisi (8 Koşuluk Smoke Doğrulama):
   - Ölçek: n = 20
   - Zorluk Profilleri: "balanced", "tight_constrained" (2 profil)
   - Problem Tohumları: 101, 102 (2 bağımsız tohum)
   - Çözücüler: CP-SAT, Adaptive LNS (Matched) (2 çözücü)
   - Toplam: 1 x 2 x 2 x 2 = 8 kontrollü başlangıç koşusu.
4. Ağ ve Ölçüm Ayrımı & Güvenlik Korumaları:
   - Gerçek 127.0.0.1 tek worker Uvicorn HTTP istekleri (TCP loopback RTT) birincil kanıttır.
   - TestClient bellek-içi simülasyonu ayrı ölçülür (testclient_latency_ms) ve ağ kanıtı sayılmaz.
   - R-01, R-02 ve R-05 kanıt güvenceleri tam olarak korunur.
   - RLIMIT_AS 512 MiB sanal bellek sınırı ve 30s/120s zaman aşımı korunur.
5. Anti-Elevation Güvencesi:
   - Adaptive LNS asla PROVEN_OPTIMAL olarak ilan edilmez (proof_status: NONE).
   - CP-SAT varsayılan motor olarak kalır; QAOA pilot kapsamı dışındadır (NO_GO).
"""

from __future__ import annotations

import contextlib
import csv
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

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


@contextlib.contextmanager
def start_isolated_uvicorn_server(
    host: str = "127.0.0.1",
    worktree_root: Optional[Path] = None,
) -> Generator[Optional[str], None, None]:
    """
    127.0.0.1 üzerinde tek worker Uvicorn HTTP sunucusunu izole bir alt-süreçte başlatır.
    Gerçek TCP soketi üzerinden HTTP iletişimini sağlar.
    """
    if worktree_root is None:
        worktree_root = REPO_ROOT

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        port = s.getsockname()[1]

    env = os.environ.copy()
    env["PYTHONPATH"] = str(worktree_root) + ":" + env.get("PYTHONPATH", "")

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
        stderr=subprocess.DEVNULL,
        env=env,
    )

    base_url = f"http://{host}:{port}"
    ready = False
    try:
        for _ in range(60):
            time.sleep(0.1)
            try:
                with urllib.request.urlopen(f"{base_url}/health", timeout=1) as resp:
                    if resp.status == 200:
                        ready = True
                        break
            except Exception:
                pass

        if not ready:
            print(f"[UYARI] Uvicorn sunucusu {base_url} üzerinde hazır hale gelemedi (NOT_RUN).")
            yield None
        else:
            print(f"[OK] Gerçek Uvicorn HTTP sunucusu başlatıldı: {base_url} (tek worker, 127.0.0.1)")
            yield base_url
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


def _http_post_json(
    url: str,
    payload: Dict[str, Any],
    timeout: float = 35.0,
) -> Tuple[int, Dict[str, Any], float, bool]:
    """Gerçek Uvicorn sunucusuna HTTP POST isteği gönderir ve istemci RTT gecikmesini ölçer."""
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
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            body = json.loads(resp.read().decode("utf-8"))
            return resp.status, body, elapsed_ms, False
    except urllib.error.HTTPError as e:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        try:
            body = json.loads(e.read().decode("utf-8"))
        except Exception:
            body = {"error": {"code": f"HTTP_{e.code}", "message": str(e)}}
        return e.code, body, elapsed_ms, False
    except urllib.error.URLError as e:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        timed_out = isinstance(e.reason, socket.timeout)
        body = {"error": {"code": "TIMEOUT" if timed_out else "CONNECTION_ERROR", "message": str(e.reason)}}
        return 504 if timed_out else 500, body, elapsed_ms, timed_out
    except Exception as e:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        body = {"error": {"code": "REQUEST_FAILED", "message": str(e)}}
        return 500, body, elapsed_ms, False


def run_generator_smoke(
    real_server_url: Optional[str] = None,
    test_client: Optional[TestClient] = None,
    num_tasks: int = 20,
    difficulty_profiles: Optional[List[str]] = None,
    instance_seeds: Optional[List[int]] = None,
    solver_seed: int = 42,
    time_limit: float = 5.0,
) -> Dict[str, Any]:
    """
    P6/S5/S1 iki eksenli üreteç ve 8 koşuluk smoke doğrulama deneyini yürütür.
    """
    if difficulty_profiles is None:
        difficulty_profiles = ["balanced", "tight_constrained"]
    if instance_seeds is None:
        instance_seeds = [101, 102]

    if test_client is None:
        test_client = TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)

    solvers = [
        (CP_SAT_SOLVER_ID, "CP-SAT"),
        (ADAPTIVE_LNS_MATCHED_SOLVER_ID, "Adaptive LNS (Matched)"),
    ]

    records: List[Dict[str, Any]] = []
    generated_instances: Dict[str, Dict[str, Any]] = {}

    print("\n" + "=" * 80)
    print("QIT P6/S5/S1 — İki Eksenli Problem Üreteci ve 8 Koşuluk Smoke Doğrulama")
    print(f"Ölçek: n={num_tasks} | Profiller: {difficulty_profiles} | Örnek Tohumları: {instance_seeds}")
    print(f"Çözücü Tohumu: {solver_seed} | Süre Bütçesi: {time_limit}s | RLIMIT_AS: 512 MiB")
    print("=" * 80)

    for prof in difficulty_profiles:
        for inst_seed in instance_seeds:
            problem = make_cra_two_axis_problem(
                num_tasks=num_tasks,
                profile=prof,
                instance_seed=inst_seed,
            )
            prob_id = problem["problem_id"]
            inst_sha256 = problem["sha256"]
            generated_instances[prob_id] = {
                "problem_id": prob_id,
                "n_tasks": num_tasks,
                "profile": prof,
                "instance_seed": inst_seed,
                "sha256": inst_sha256,
            }

            print(f"\n--- Örnek: {prob_id} (SHA-256: {inst_sha256[:12]}...) ---")

            for s_id, s_lbl in solvers:
                payload: Dict[str, Any] = {
                    "problem": problem,
                    "solver": s_id,
                    "include_evidence": True,
                }
                if s_id == CP_SAT_SOLVER_ID:
                    payload["cp_sat"] = {
                        "time_limit": time_limit,
                        "random_seed": solver_seed,
                    }
                else:
                    payload["adaptive_lns"] = {
                        "budget": 50,
                        "time_limit": time_limit,
                        "mode": "adaptive_k4_k6",
                        "policy": "high_cost_priority",
                        "seed": solver_seed,
                    }

                # 1. Gerçek Uvicorn HTTP Ölçümü (Birincil Ağ Kanıtı)
                real_latency_ms: Any = "NOT_RUN"
                real_status_code = None
                real_body: Dict[str, Any] = {}
                is_timeout = False

                if real_server_url:
                    url = f"{real_server_url}/v1/solve"
                    code, body, lat_ms, timed_out = _http_post_json(url, payload, timeout=time_limit + 10.0)
                    real_status_code = code
                    real_body = body
                    real_latency_ms = round(lat_ms, 2)
                    is_timeout = timed_out
                else:
                    real_body = {}
                    real_latency_ms = "NOT_RUN"

                # 2. TestClient Ölçümü (Bellek-içi simülasyon, ağ kanıtı değildir)
                t_tc_0 = time.perf_counter()
                tc_resp = test_client.post("/v1/solve", json=payload)
                tc_latency_ms = round((time.perf_counter() - t_tc_0) * 1000.0, 2)
                tc_body = tc_resp.json() if tc_resp.status_code == 200 else {}

                # Sonuçları ayrıştır (R-01 Düzeltmesi)
                if real_server_url:
                    primary_client = "Real Uvicorn HTTP (127.0.0.1)"
                    primary_latency = real_latency_ms
                    active_code = real_status_code
                    active_body = real_body

                    if active_code == 200:
                        val_status = active_body.get("validation_status", "UNKNOWN")
                        solver_status = active_body.get("solver_status", "UNKNOWN")
                        evidence = active_body.get("evidence", {}) or {}
                        proof_status = evidence.get("proof_status", "NONE")
                        evidence_class = evidence.get("evidence_class", "NONE")
                        cost = active_body.get("objective_value")
                        solver_wall_sec = evidence.get("solver_wall_seconds")
                        error_code = None
                    else:
                        val_status = active_body.get("validation_status", "ERROR")
                        solver_status = active_body.get("solver_status", "FAILED")
                        proof_status = "NONE"
                        evidence_class = "NONE"
                        cost = None
                        solver_wall_sec = None
                        error_code = active_body.get("error", {}).get("code", "TIMEOUT" if is_timeout else f"HTTP_{active_code}")
                else:
                    primary_client = "TestClient (in-memory simulation; NOT real network)"
                    primary_latency = tc_latency_ms
                    active_code = tc_resp.status_code
                    active_body = tc_body

                    if active_code == 200:
                        val_status = active_body.get("validation_status", "UNKNOWN")
                        solver_status = active_body.get("solver_status", "UNKNOWN")
                        evidence = active_body.get("evidence", {}) or {}
                        proof_status = evidence.get("proof_status", "NONE")
                        evidence_class = evidence.get("evidence_class", "NONE")
                        cost = active_body.get("objective_value")
                        solver_wall_sec = evidence.get("solver_wall_seconds")
                        error_code = None
                    else:
                        val_status = active_body.get("validation_status", "ERROR")
                        solver_status = active_body.get("solver_status", "FAILED")
                        proof_status = "NONE"
                        evidence_class = "NONE"
                        cost = None
                        solver_wall_sec = None
                        error_code = active_body.get("error", {}).get("code", f"HTTP_{active_code}")

                # Anti-elevation katı kontrolü
                if "lns" in s_id and proof_status == "PROVEN_OPTIMAL":
                    raise AssertionError(f"Anti-elevation ihlali: {s_lbl} PROVEN_OPTIMAL olarak işaretlenemez!")

                rec = {
                    "problem_id": prob_id,
                    "instance_seed": inst_seed,
                    "instance_sha256": inst_sha256,
                    "n_tasks": num_tasks,
                    "difficulty_profile": prof,
                    "solver": s_id,
                    "solver_label": s_lbl,
                    "solver_seed": solver_seed,
                    "status_code": active_code,
                    "is_feasible": (val_status == "VALID" and active_code == 200),
                    "validation_status": val_status,
                    "solver_status": solver_status,
                    "proof_status": proof_status,
                    "evidence_class": evidence_class,
                    "cost": cost,
                    "solver_wall_seconds": round(solver_wall_sec, 4) if solver_wall_sec is not None else None,
                    "http_latency_ms": primary_latency,
                    "real_uvicorn_latency_ms": real_latency_ms,
                    "testclient_latency_ms": tc_latency_ms,
                    "timed_out": is_timeout,
                    "error_code": error_code,
                    "memory_usage": "NOT_MEASURED",
                    "primary_measurement_client": primary_client,
                    "http_latency_source": "urllib.request client-side wall-clock RTT over 127.0.0.1 TCP socket" if real_server_url else "fastapi.testclient ASGI in-memory dispatch",
                    "solver_time_source": "evidence.solver_wall_seconds from isolated Linux subprocess",
                    "memory_source": "RLIMIT_AS 512 MiB enforced; HTTP response schema does not include RSS, marked NOT_MEASURED",
                }
                records.append(rec)

                real_lat_str = f"{real_latency_ms}ms" if isinstance(real_latency_ms, (int, float)) else str(real_latency_ms)
                print(
                    f"  [{prob_id:32s} | {s_lbl:24s}] "
                    f"Cost={str(cost):8s} | SolverTime={str(solver_wall_sec):7s}s | "
                    f"RealHTTP={real_lat_str:10s} | TC={tc_latency_ms:6.1f}ms | "
                    f"Feasible={val_status:5s} | Proof={proof_status:14s}"
                )

    # Negatif senaryolar (fail-closed denetimi)
    negative_tests = []
    print("\n--- Negatif Senaryolar Doğrulanıyor ---")
    neg_pms = make_negative_pms_problem()
    neg_small = make_negative_small_cra_problem()

    # Negatif 1: PMS problemi Adaptive LNS ile çağrıldığında 422 UNSUPPORTED_CAPABILITY
    if real_server_url:
        code, body, _, _ = _http_post_json(
            f"{real_server_url}/v1/solve",
            {"problem": neg_pms, "solver": ADAPTIVE_LNS_MATCHED_SOLVER_ID},
        )
        err_code = body.get("error", {}).get("code")
        pms_pass = (code == 422 and err_code == "UNSUPPORTED_CAPABILITY")
        status_str = "PASS" if pms_pass else "FAIL"
        actual_code_val = code
    else:
        actual_code_val = "NOT_RUN"
        err_code = None
        pms_pass = False
        status_str = "NOT_RUN (BLOCKED — Gerçek Uvicorn sunucusu mevcut değil)"

    negative_tests.append({
        "scenario": "PMS Çizelgeleme Problemi Adaptive LNS Ret",
        "expected_code": 422,
        "actual_code": actual_code_val,
        "error_code": err_code,
        "status": status_str,
        "passed": pms_pass,
    })
    print(f"  Negatif 1 (PMS Ret): {status_str} (HTTP {actual_code_val})")

    # Negatif 2: n=3 küçük CRA problemi Adaptive LNS ile çağrıldığında 422 UNSUPPORTED_CAPABILITY
    if real_server_url:
        code, body, _, _ = _http_post_json(
            f"{real_server_url}/v1/solve",
            {"problem": neg_small, "solver": ADAPTIVE_LNS_MATCHED_SOLVER_ID},
        )
        err_code = body.get("error", {}).get("code")
        small_pass = (code == 422 and err_code == "UNSUPPORTED_CAPABILITY")
        status_str = "PASS" if small_pass else "FAIL"
        actual_code_val = code
    else:
        actual_code_val = "NOT_RUN"
        err_code = None
        small_pass = False
        status_str = "NOT_RUN (BLOCKED — Gerçek Uvicorn sunucusu mevcut değil)"

    negative_tests.append({
        "scenario": "Küçük CRA (n=3 <= 4) Adaptive LNS Ret",
        "expected_code": 422,
        "actual_code": actual_code_val,
        "error_code": err_code,
        "status": status_str,
        "passed": small_pass,
    })
    print(f"  Negatif 2 (Küçük CRA Ret): {status_str} (HTTP {actual_code_val})")

    network_evidence_status = "VERIFIED_REAL_NETWORK_EVIDENCE" if real_server_url else "NO_REAL_NETWORK_EVIDENCE"
    primary_net_meas = (
        "Real Uvicorn HTTP (127.0.0.1, single worker, TCP loopback socket)"
        if real_server_url
        else "NO_REAL_NETWORK_EVIDENCE (TestClient in-memory simulation only; real Uvicorn server NOT_RUN / BLOCKED)"
    )

    return {
        "metadata": {
            "task": "P6/S5/S1",
            "title": "CP-SAT ve Adaptive LNS (Matched) İki Eksenli Problem Üreteci ve Smoke Doğrulaması",
            "generated_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
            "network_evidence_status": network_evidence_status,
            "environment": {
                "os": sys.platform,
                "python": sys.version.split()[0],
                "host": "127.0.0.1",
                "workers": 1,
                "rlimit_as_mib": 512,
                "default_timeout_sec": 30,
                "max_timeout_sec": 120,
                "max_subprocesses": 2,
            },
            "scientific_boundaries": {
                "default_solver": CP_SAT_SOLVER_ID,
                "quantum_status": "EXCLUDED_FROM_PILOT",
                "quantum_advantage_claimed": False,
                "statistical_advantage_claimed": False,
                "pilot_readiness": "LOCAL_PILOT_READY_ONLY",
                "production_deployment": "NO_GO",
            },
            "two_axis_methodology": {
                "axis_1_instance_seeds": instance_seeds,
                "axis_2_solver_seed": solver_seed,
                "description": (
                    "Eksen 1 (instance_seed): Problem matrislerini, maliyetleri ve kısıtları deterministik olarak "
                    "çeşitlendirir. Eksen 2 (solver_seed): Çözücülerin dahili arama sırasını kontrol eder. "
                    "Matched Instance ilkesi uyarınca her problem örneği dondurulur ve iki algoritma birebir "
                    "aynı girdi üzerinde test edilir."
                ),
                "matched_instances_verified": True,
            },
            "measurement_methodology": {
                "primary_network_measurement": primary_net_meas,
                "testclient_status": "Direct ASGI in-memory simulation (NOT presented as real network evidence)",
                "memory_telemetry": "NOT_MEASURED (enforced via Linux RLIMIT_AS 512 MiB, absent in response schema)",
            },
            "instances": generated_instances,
            "total_runs": len(records),
        },
        "records": records,
        "negative_tests": negative_tests,
    }


def save_smoke_reports(
    data: Dict[str, Any],
    output_dir: Path,
    force_non_network: bool = False,
) -> None:
    """
    Raporları JSON, CSV ve Markdown olarak diske yazar.

    R-05 Artefakt Koruması ve Kanonik Dizin Güvencesi (S1-04):
    1. Kanonik reports dizinine (REPO_ROOT / 'reports') gerçek ağ kanıtı içermeyen
       (network_evidence_status != 'VERIFIED_REAL_NETWORK_EVIDENCE') verilerin yazılması,
       force_non_network bayrağı verilmiş olsa dahi KESİNLİKLE YASAKTIR.
    2. Kanonik olmayan dizinlerde (ör. geçici test dizini tmp_path), ağ kanıtı içermeyen
       verilerin yazılabilmesi için açıkça force_non_network=True belirtilmelidir.
    """
    evidence_status = data.get("metadata", {}).get("network_evidence_status")
    canonical_reports_dir = (REPO_ROOT / "reports").resolve()
    target_dir = output_dir.resolve()

    if evidence_status != "VERIFIED_REAL_NETWORK_EVIDENCE":
        if target_dir == canonical_reports_dir:
            raise RuntimeError(
                "Kanonik 'reports' dizinine gerçek ağ kanıtı içermeyen (NO_REAL_NETWORK_EVIDENCE) verilerin "
                "yazılması engellendi: force_non_network bayrağı dahi kanonik artefaktları ezemez (R-05 / S1-04)."
            )
        if not force_non_network:
            raise RuntimeError(
                "Kanonik raporların üzerine yazılması engellendi: Veriler gerçek ağ kanıtı içermiyor "
                "(NO_REAL_NETWORK_EVIDENCE). TestClient-only çıktısı almak için açıkça force_non_network=True belirtilmelidir."
            )

    output_dir.mkdir(parents=True, exist_ok=True)
    records = data.get("records", [])

    # 1. JSON Raporu
    json_path = output_dir / "p6_s5_s1_generator_smoke.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"[KAYDEDİLDİ] JSON Raporu: {json_path}")

    # 2. CSV Raporu
    csv_path = output_dir / "p6_s5_s1_generator_smoke.csv"
    if records:
        fieldnames = list(records[0].keys())
        with open(csv_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in records:
                writer.writerow(r)
        print(f"[KAYDEDİLDİ] CSV Raporu: {csv_path}")

    # 3. Markdown Özeti
    md_path = output_dir / "p6_s5_s1_generator_smoke.md"
    md_lines = [
        "# QIT P6/S5/S1 — İki Eksenli Problem Üreteci ve 8 Koşuluk Smoke Doğrulama Raporu",
        "",
        f"- **Oluşturulma Tarihi:** {data.get('metadata', {}).get('generated_at')}",
        f"- **Ağ Kanıtı:** {evidence_status}",
        f"- **Varsayılan Motor:** `{CP_SAT_SOLVER_ID}` (OR-Tools CP-SAT)",
        "- **Kuantum Durumu:** `EXCLUDED_FROM_PILOT` (QAOA pilot dışı, kuantum avantajı yok)",
        "- **Üretim Dağıtımı:** `NO_GO`",
        "",
        "## 1. Problem Örnekleri (Matched Instances)",
        "",
        "| Problem ID | Profil | Instance Seed | SHA-256 Digest |",
        "|---|---|---|---|",
    ]
    for inst in data.get("metadata", {}).get("instances", {}).values():
        md_lines.append(f"| `{inst['problem_id']}` | `{inst['profile']}` | `{inst['instance_seed']}` | `{inst['sha256']}` |")

    md_lines.extend([
        "",
        "## 2. 8 Koşuluk Karşılaştırma Matrisi",
        "",
        "| Problem ID | Profil | Çözücü | Seed (Inst/Solv) | Maliyet | Çözücü Süresi (s) | Gerçek HTTP (ms) | TestClient (ms) | Fizibilite | Kanıt Durumu |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ])
    for r in records:
        cost_str = f"{r['cost']:.1f}" if isinstance(r['cost'], (int, float)) else str(r['cost'])
        time_str = f"{r['solver_wall_seconds']:.4f}" if isinstance(r['solver_wall_seconds'], (int, float)) else "—"
        net_str = f"{r['real_uvicorn_latency_ms']:.2f}" if isinstance(r['real_uvicorn_latency_ms'], (int, float)) else str(r['real_uvicorn_latency_ms'])
        tc_str = f"{r['testclient_latency_ms']:.2f}" if isinstance(r['testclient_latency_ms'], (int, float)) else str(r['testclient_latency_ms'])
        md_lines.append(
            f"| `{r['problem_id']}` | {r['difficulty_profile']} | {r['solver_label']} | "
            f"{r['instance_seed']}/{r['solver_seed']} | **{cost_str}** | {time_str} | "
            f"{net_str} | {tc_str} | `{r['validation_status']}` | `{r['proof_status']}` |"
        )

    md_lines.extend([
        "",
        "## 3. Negatif Fail-Closed Testleri",
        "",
        "| Senaryo | Beklenen HTTP | Gerçek HTTP | Hata Kodu | Durum |",
        "|---|---|---|---|---|",
    ])
    for neg in data.get("negative_tests", []):
        md_lines.append(f"| {neg['scenario']} | {neg['expected_code']} | {neg['actual_code']} | `{neg['error_code']}` | **{neg['status']}** |")

    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")
    print(f"[KAYDEDİLDİ] Markdown Raporu: {md_path}")


def validate_smoke_acceptance_gate(data: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """
    P6/S5/S1 sonuçlarının kabul kapısını doğrular (S1-03, S1-05).

    Kabul Ölçütleri:
    1. Gerçek Ağ Kanıtı: network_evidence_status == "VERIFIED_REAL_NETWORK_EVIDENCE"
    2. Tam ve Benzersiz Koşu Matrisi (S1-05): 2 zorluk profili x 2 tohum x 2 çözücü = 8 benzersiz koşu
    3. 8/8 VALID ve Fizibilite: status_code == 200, validation_status == "VALID", is_feasible is True
    4. Sıfır Çökme / Hata: timed_out is False, error_code is None, cost is not None
    5. Anti-Elevation Güvencesi: LNS proof_status == "NONE" (asla PROVEN_OPTIMAL olamaz)
    6. CP-SAT Doğrulaması: solver_status == "OPTIMAL", proof_status == "PROVEN_OPTIMAL"
    7. Negatif Senaryolar (S1-05): Tam 2 ayrı senaryo (PMS ve küçük CRA), beklenen/gerçekleşen 422,
       error_code=="UNSUPPORTED_CAPABILITY", status=="PASS", passed==True
    """
    errors: List[str] = []
    metadata = data.get("metadata", {})
    records = data.get("records", [])
    negative_tests = data.get("negative_tests", [])

    # 1. Gerçek Ağ Kanıtı (R-01, R-02, R-05)
    net_status = metadata.get("network_evidence_status")
    if net_status != "VERIFIED_REAL_NETWORK_EVIDENCE":
        errors.append(f"Ağ kanıtı eksik veya geçersiz: {net_status}")

    # 2. Koşu Sayısı ve Benzersiz Matris Kombinasyonları (S1-05)
    expected_combinations = {
        ("balanced", 101, CP_SAT_SOLVER_ID),
        ("balanced", 101, ADAPTIVE_LNS_MATCHED_SOLVER_ID),
        ("balanced", 102, CP_SAT_SOLVER_ID),
        ("balanced", 102, ADAPTIVE_LNS_MATCHED_SOLVER_ID),
        ("tight_constrained", 101, CP_SAT_SOLVER_ID),
        ("tight_constrained", 101, ADAPTIVE_LNS_MATCHED_SOLVER_ID),
        ("tight_constrained", 102, CP_SAT_SOLVER_ID),
        ("tight_constrained", 102, ADAPTIVE_LNS_MATCHED_SOLVER_ID),
    }

    seen_combinations = set()
    for r in records:
        combo = (r.get("difficulty_profile"), r.get("instance_seed"), r.get("solver"))
        if combo in seen_combinations:
            errors.append(f"Mükerrer matris koşusu tespit edildi: {combo}")
        seen_combinations.add(combo)

    if len(records) != 8:
        errors.append(f"Beklenen 8 koşu, gerçekleşen: {len(records)}")
    if seen_combinations != expected_combinations:
        missing = expected_combinations - seen_combinations
        extra = seen_combinations - expected_combinations
        if missing:
            errors.append(f"Eksik matris kombinasyonları: {missing}")
        if extra:
            errors.append(f"Beklenmeyen matris kombinasyonları: {extra}")

    # 3. Koşu Ayrıntıları (8/8 VALID, 0 crash)
    for r in records:
        prob = r.get("problem_id", "UNKNOWN")
        solv = r.get("solver_label", "UNKNOWN")
        prefix = f"[{prob} | {solv}]"

        if r.get("status_code") != 200:
            errors.append(f"{prefix} HTTP status_code != 200: {r.get('status_code')}")
        if r.get("validation_status") != "VALID":
            errors.append(f"{prefix} validation_status != VALID: {r.get('validation_status')}")
        if not r.get("is_feasible"):
            errors.append(f"{prefix} is_feasible != True")
        if r.get("cost") is None or not isinstance(r.get("cost"), (int, float)) or r.get("cost") <= 0:
            errors.append(f"{prefix} maliyet geçersiz veya boş: {r.get('cost')}")
        if r.get("timed_out"):
            errors.append(f"{prefix} zaman aşımı oluştu (timed_out=True)")
        if r.get("error_code") is not None:
            errors.append(f"{prefix} hata kodu mevcut: {r.get('error_code')}")

        s_id = r.get("solver", "")
        if "lns" in s_id:
            if r.get("proof_status") == "PROVEN_OPTIMAL":
                errors.append(f"{prefix} Anti-elevation ihlali: LNS PROVEN_OPTIMAL olamaz")
            if r.get("proof_status") != "NONE":
                errors.append(f"{prefix} LNS proof_status NONE olmalıdır, alınan: {r.get('proof_status')}")
        elif s_id == CP_SAT_SOLVER_ID:
            if r.get("solver_status") != "OPTIMAL":
                errors.append(f"{prefix} CP-SAT solver_status != OPTIMAL: {r.get('solver_status')}")
            if r.get("proof_status") != "PROVEN_OPTIMAL":
                errors.append(f"{prefix} CP-SAT proof_status != PROVEN_OPTIMAL: {r.get('proof_status')}")

    # 4. Negatif Testler (S1-05: Tam 2 ayrı senaryo, 422 UNSUPPORTED_CAPABILITY ve PASS doğrulaması)
    if len(negative_tests) != 2:
        errors.append(f"Beklenen tam 2 negatif senaryo, bulunan: {len(negative_tests)}")

    pms_found = False
    small_cra_found = False

    for neg in negative_tests:
        scen = neg.get("scenario", "UNKNOWN")
        passed = neg.get("passed")
        actual_code = neg.get("actual_code")
        expected_code = neg.get("expected_code")
        error_code = neg.get("error_code")
        status = neg.get("status")

        is_pms = "PMS" in scen
        is_small = "Küçük CRA" in scen or "n=3" in scen or "small" in scen.lower()

        if is_pms:
            if pms_found:
                errors.append(f"Mükerrer PMS negatif senaryosu: {scen}")
            pms_found = True
        elif is_small:
            if small_cra_found:
                errors.append(f"Mükerrer küçük CRA negatif senaryosu: {scen}")
            small_cra_found = True
        else:
            errors.append(f"Bilinmeyen negatif senaryo: {scen}")

        if not passed or status != "PASS":
            errors.append(f"Negatif test başarısız: {scen} (passed={passed}, status={status})")
        if expected_code != 422:
            errors.append(f"{scen} beklenen HTTP kodu 422 olmalıdır, alınan: {expected_code}")
        if actual_code != 422:
            errors.append(f"{scen} gerçekleşen HTTP kodu 422 olmalıdır, alınan: {actual_code}")
        if error_code != "UNSUPPORTED_CAPABILITY":
            errors.append(f"{scen} hata kodu UNSUPPORTED_CAPABILITY olmalıdır, alınan: {error_code}")

    if not pms_found:
        errors.append("Zorunlu PMS ret negatif senaryosu eksik")
    if not small_cra_found:
        errors.append("Zorunlu küçük CRA ret negatif senaryosu eksik")

    return (len(errors) == 0, errors)


def main() -> int:
    reports_dir = REPO_ROOT / "reports"
    print("=" * 80)
    print("QIT P6/S5/S1 Başlatılıyor...")
    print("=" * 80)

    with start_isolated_uvicorn_server() as server_url:
        if not server_url:
            print("[HATA / FAIL_CLOSED] Gerçek Uvicorn HTTP sunucusu başlatılamadı.")
            print("[KORUMA] Mevcut kanonik ağ kanıtlarının üzerine yazılması engellendi (NOT_RUN / R-05).")
            return 1

        data = run_generator_smoke(
            real_server_url=server_url,
            num_tasks=20,
            difficulty_profiles=["balanced", "tight_constrained"],
            instance_seeds=[101, 102],
            solver_seed=42,
            time_limit=5.0,
        )

        is_valid, validation_errors = validate_smoke_acceptance_gate(data)
        if not is_valid:
            print("\n[HATA / FAIL_CLOSED / NO_GO] P6/S5/S1 kabul kriterleri sağlanamadı:")
            for err in validation_errors:
                print(f"  - {err}")
            print("[KORUMA] Başarısız koşu verileri kanonik rapor dosyalarına yazılmadı (R-05).")
            return 1

        save_smoke_reports(data, reports_dir, force_non_network=False)

    print("\n[TAMAMLANDI] P6/S5/S1 smoke ve başlangıç doğrulama koşusu başarıyla bitti (8/8 VALID, PASS).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
