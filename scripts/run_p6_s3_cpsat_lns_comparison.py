#!/usr/bin/env python3
"""
QIT P6/S3 — CP-SAT ve Adaptive LNS (Matched) HTTP API Karşılaştırması.

P6/S3-b Bağımsız Doğrulama Güncellemesi:
1. TestClient (bellek-içi ASGI simülasyonu) ile Gerçek Uvicorn HTTP Sunucusu
   (127.0.0.1 tek worker, gerçek TCP loopback soketi) ölçümleri açıkça ayrılmıştır.
2. TestClient ölçümleri gerçek ağ HTTP kanıtı olarak sunulmaz; gerçek ağ HTTP
   kanıtı yalnızca 127.0.0.1 üzerinde tek worker olarak çalışan Uvicorn sunucusuna
   yapılan gerçek HTTP istekleri ile toplanır.
3. Metrik kaynakları açıkça tanımlanmıştır:
   - HTTP Gecikmesi: Gerçek TCP loopback soket RTT'si (bağlantı + istek + yanıt)
     ve TestClient bellek-içi ASGI aktarım süresi ayrı ayrı raporlanır.
   - Çözücü Süresi: İzole Linux alt-süreci (512 MiB RLIMIT_AS) içinde ölçülen ve
     HTTP yanıtındaki kanıt gövdesinde (evidence.solver_wall_seconds) dönen süre.
   - Bellek Kullanımı: Linux RLIMIT_AS 512 MiB sanal adres tavanı ile sınırlandırılmıştır;
     HTTP yanıt şemasında dinamik RSS telemetrisi yer almadığından NOT_MEASURED olarak işaretlenir.
4. Deney büyüklüğü: 24 koşu (n ∈ {6, 8, 10, 12}, 3 tekrar, 2 çözücü, seed=42).
   828 koşuluk deney yapılmaz, H4.2 ve geçmiş verilere dokunulmaz.
"""

from __future__ import annotations

import contextlib
import csv
import json
import os
import random
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Tuple

from fastapi.testclient import TestClient

from qit_solver.api import app
from qit_solver.constants import (
    ADAPTIVE_LNS_MATCHED_SOLVER_ID,
    ADAPTIVE_LNS_SOLVER_ID,
    CP_SAT_SOLVER_ID,
)


def make_deterministic_cra_problem(num_tasks: int, seed: int = 42) -> Dict[str, Any]:
    """n > 4 deterministik kısıtlı kaynak atama problemi oluşturur."""
    rng = random.Random(seed + num_tasks * 100)
    tasks = [f"T{i:02d}" for i in range(1, num_tasks + 1)]
    # Kaynak sayısı: n=6 -> 3, n=8 -> 3, n=10 -> 4, n=12 -> 4
    num_resources = 3 if num_tasks <= 8 else 4
    resources = [f"R{j}" for j in range(1, num_resources + 1)]

    # Kapasiteler: ortalama n / num_resources civarında
    cap_per_res = (num_tasks // num_resources) + 1
    capacities = {r: cap_per_res for r in resources}

    cost_matrix: Dict[str, Dict[str, float]] = {}
    task_eligibility: Dict[str, List[str]] = {}

    for i, t in enumerate(tasks, start=1):
        task_costs: Dict[str, float] = {}
        for r_idx, r in enumerate(resources, start=1):
            base_cost = float((i * 7 + r_idx * 11) % 43 + 5)
            task_costs[r] = base_cost
        task_costs["DROP"] = 250.0  # drop cezası yüksek tutulur
        cost_matrix[t] = task_costs
        task_eligibility[t] = list(resources) + ["DROP"]

    return {
        "problem_id": f"cra_n{num_tasks:02d}_s{seed}",
        "problem_type": "constrained_resource_allocation",
        "tasks": tasks,
        "resources": resources,
        "capacities": capacities,
        "cost_matrix": cost_matrix,
        "task_eligibility": task_eligibility,
        "drop_enabled": True,
        "drop_option": "DROP",
    }


def make_small_negative_problem(num_tasks: int) -> Dict[str, Any]:
    """n <= 4 için fail-closed test problemi."""
    tasks = [f"T{i}" for i in range(1, num_tasks + 1)]
    resources = ["R1", "R2"]
    capacities = {"R1": 2, "R2": 2}
    cost_matrix = {t: {"R1": 10.0, "R2": 15.0, "DROP": 100.0} for t in tasks}
    task_eligibility = {t: ["R1", "R2", "DROP"] for t in tasks}
    return {
        "problem_id": f"cra_small_n{num_tasks}",
        "problem_type": "constrained_resource_allocation",
        "tasks": tasks,
        "resources": resources,
        "capacities": capacities,
        "cost_matrix": cost_matrix,
        "task_eligibility": task_eligibility,
        "drop_enabled": True,
        "drop_option": "DROP",
    }


def make_pms_problem() -> Dict[str, Any]:
    """Adaptive LNS için desteklenmeyen paralel makine çizelgeleme problemi."""
    return {
        "problem_id": "pms_test_p6_s3",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2", "J3", "J4", "J5", "J6"],
        "machines": ["M1", "M2"],
        "processing_times": {
            "J1": {"M1": 3, "M2": 4},
            "J2": {"M1": 2, "M2": 3},
            "J3": {"M1": 4, "M2": 2},
            "J4": {"M1": 5, "M2": 4},
            "J5": {"M1": 3, "M2": 3},
            "J6": {"M1": 2, "M2": 5},
        },
        "release_times": {"J1": 0, "J2": 0, "J3": 0, "J4": 0, "J5": 0, "J6": 0},
        "due_dates": {"J1": 10, "J2": 10, "J3": 10, "J4": 10, "J5": 10, "J6": 10},
    }


@contextlib.contextmanager
def start_isolated_uvicorn_server(
    host: str = "127.0.0.1",
    worktree_root: Optional[Path] = None,
) -> Generator[Optional[str], None, None]:
    """
    127.0.0.1 üzerinde tek worker Uvicorn HTTP sunucusunu izole bir alt-süreçte başlatır.
    Gerçek TCP soketi üzerinden HTTP iletişimini sağlar.
    Başarısızlık durumunda None döner (NOT_RUN tespiti için).
    """
    if worktree_root is None:
        worktree_root = Path(__file__).resolve().parent.parent

    # Boş bir yerel port seç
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
        # Sunucunun ayağa kalkmasını bekle (azami 6 saniye)
        for _ in range(60):
            time.sleep(0.1)
            try:
                with urllib.request.urlopen(f"{base_url}/docs", timeout=1) as resp:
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
                proc.wait(timeout=5)
            print(f"[OK] Uvicorn HTTP sunucusu ({base_url}) temiz bir şekilde sonlandırıldı.")


def _http_post_json(url: str, payload: Dict[str, Any], timeout: float = 10.0) -> Tuple[int, Dict[str, Any], float]:
    """Gerçek ağ soketi (127.0.0.1) üzerinden HTTP POST isteği gönderir ve RTT gecikmesini ölçer."""
    data_bytes = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data_bytes,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            t1 = time.perf_counter()
            body = json.loads(resp.read().decode("utf-8"))
            return resp.status, body, (t1 - t0) * 1000.0
    except urllib.error.HTTPError as err:
        t1 = time.perf_counter()
        try:
            body = json.loads(err.read().decode("utf-8"))
        except Exception:
            body = {"error": {"message": str(err)}}
        return err.code, body, (t1 - t0) * 1000.0


def run_comparison(
    test_client: TestClient,
    real_server_url: Optional[str] = None,
) -> Dict[str, Any]:
    """
    24 koşuluk küçük deterministik CP-SAT ve Adaptive LNS karşılaştırmasını yürütür.
    TestClient ile Gerçek Uvicorn ölçümlerini açıkça ayırır.
    """
    problem_sizes = [6, 8, 10, 12]
    repeats = 3
    fixed_seed = 42

    records: List[Dict[str, Any]] = []

    solvers = [
        (CP_SAT_SOLVER_ID, "cp_sat"),
        (ADAPTIVE_LNS_MATCHED_SOLVER_ID, "adaptive_lns_matched"),
    ]

    print("\n=== QIT P6/S3-b CP-SAT vs Adaptive LNS Karşılaştırması Başlatılıyor ===")
    print(f"Gerçek Uvicorn Durumu: {'AKTİF (' + real_server_url + ')' if real_server_url else 'NOT_RUN'}")
    print("TestClient Durumu: AKTİF (Bellek-içi ASGI simülasyonu — gerçek ağ kanıtı değildir)")

    for n in problem_sizes:
        problem = make_deterministic_cra_problem(num_tasks=n, seed=fixed_seed)
        for solver_id, solver_label in solvers:
            for rep in range(1, repeats + 1):
                payload: Dict[str, Any] = {
                    "problem": problem,
                    "solver": solver_id,
                    "include_evidence": True,
                }
                if solver_id == CP_SAT_SOLVER_ID:
                    payload["cp_sat"] = {
                        "time_limit": 5.0,
                        "random_seed": fixed_seed,
                    }
                else:
                    payload["adaptive_lns"] = {
                        "budget": 200,
                        "time_limit": 5.0,
                        "mode": "adaptive_k4_k6",
                        "policy": "high_cost_priority",
                        "seed": fixed_seed,
                    }

                # 1. TestClient ile bellek-içi ASGI ölçümü
                tc_t0 = time.perf_counter()
                tc_resp = test_client.post("/v1/solve", json=payload)
                tc_t1 = time.perf_counter()
                tc_latency_ms = round((tc_t1 - tc_t0) * 1000.0, 2)
                assert tc_resp.status_code == 200, f"TestClient HTTP Hatası {tc_resp.status_code}: {tc_resp.text}"

                # 2. Gerçek Uvicorn HTTP sunucusu ölçümü (varsa)
                if real_server_url:
                    real_status, real_data, real_latency_ms = _http_post_json(
                        f"{real_server_url}/v1/solve", payload=payload, timeout=10.0
                    )
                    assert real_status == 200, f"Gerçek Uvicorn Hatası {real_status}: {real_data}"
                    resp_data = real_data
                    effective_latency_ms = round(real_latency_ms, 2)
                    real_uvicorn_latency_val: Optional[float] = round(real_latency_ms, 2)
                    primary_client = "real_uvicorn_network_http"
                else:
                    resp_data = tc_resp.json()
                    effective_latency_ms = tc_latency_ms
                    real_uvicorn_latency_val = None
                    primary_client = "testclient_asgi_mock"

                evidence = resp_data.get("evidence", {})
                cost = resp_data.get("objective_value")
                validation_status = resp_data.get("validation_status")
                solver_status = resp_data.get("solver_status")
                evidence_class = evidence.get("evidence_class", resp_data.get("evidence_class"))
                proof_status = evidence.get("proof_status", resp_data.get("proof_status"))
                solver_wall_seconds = evidence.get("solver_wall_seconds")

                # Anti-elevation kuralı: LNS ASLA PROVEN_OPTIMAL ilan edilemez
                if solver_id in (ADAPTIVE_LNS_SOLVER_ID, ADAPTIVE_LNS_MATCHED_SOLVER_ID):
                    assert proof_status != "PROVEN_OPTIMAL", "Anti-elevation ihlali: LNS PROVEN_OPTIMAL olamaz!"
                    assert proof_status in ("NONE", "NO_PROOF"), f"Beklenmeyen LNS proof_status: {proof_status}"

                row = {
                    "problem_id": problem["problem_id"],
                    "n_tasks": n,
                    "solver": solver_id,
                    "solver_label": solver_label,
                    "repeat": rep,
                    "status_code": 200,
                    "validation_status": validation_status,
                    "is_feasible": (validation_status == "VALID"),
                    "solver_status": solver_status,
                    "proof_status": proof_status,
                    "evidence_class": evidence_class,
                    "cost": cost,
                    "solver_wall_seconds": solver_wall_seconds,
                    "http_latency_ms": effective_latency_ms,
                    "real_uvicorn_latency_ms": real_uvicorn_latency_val if real_uvicorn_latency_val is not None else "NOT_RUN",
                    "testclient_latency_ms": tc_latency_ms,
                    "memory_usage": "NOT_MEASURED",
                    "seed": fixed_seed,
                    "primary_measurement_client": primary_client,
                    "http_latency_source": "real_uvicorn_tcp_socket_127.0.0.1" if real_server_url else "testclient_inprocess_asgi",
                    "solver_time_source": "subprocess_evidence_solver_wall_seconds",
                    "memory_source": "linux_subprocess_rlimit_as_512mib_schema_not_measured",
                }
                records.append(row)
                real_lat_str = f"{real_uvicorn_latency_val:.1f}ms" if real_uvicorn_latency_val is not None else "NOT_RUN"
                print(
                    f"[{solver_label:20s}] n={n:2d} rep={rep} | Cost: {cost:.1f} | "
                    f"Solver: {solver_wall_seconds:.4f}s | Real HTTP: {real_lat_str} | "
                    f"TestClient: {tc_latency_ms:.1f}ms | Proof: {proof_status:14s}"
                )

    # Negatif / Ret Senaryoları (Fail-Closed)
    print("\n=== Hata ve Kısıt Ret Senaryoları Test Ediliyor ===")
    negative_tests: List[Dict[str, Any]] = []

    def _extract_err_code(body: Dict[str, Any]) -> str:
        if isinstance(body, dict):
            if "error" in body and isinstance(body["error"], dict):
                return body["error"].get("code", "")
            return body.get("code", "")
        return ""

    # 1. Parallel machine scheduling reddi
    pms_payload = {
        "problem": make_pms_problem(),
        "solver": ADAPTIVE_LNS_SOLVER_ID,
    }
    if real_server_url:
        st, b, _ = _http_post_json(f"{real_server_url}/v1/solve", pms_payload)
    else:
        tc_r = test_client.post("/v1/solve", json=pms_payload)
        st, b = tc_r.status_code, tc_r.json()
    err_pms = _extract_err_code(b)
    pass_pms = (st == 422 and err_pms == "UNSUPPORTED_CAPABILITY")
    negative_tests.append({
        "scenario": "PMS with Adaptive LNS rejected",
        "status_code": st,
        "error_code": err_pms,
        "passed": pass_pms,
    })
    print(f"PMS reddi (HTTP 422): {'PASS' if pass_pms else 'FAIL'} (status: {st}, code: {err_pms})")

    # 2. n=3 küçük problem reddi
    n3_payload = {
        "problem": make_small_negative_problem(3),
        "solver": ADAPTIVE_LNS_SOLVER_ID,
    }
    if real_server_url:
        st, b, _ = _http_post_json(f"{real_server_url}/v1/solve", n3_payload)
    else:
        tc_r = test_client.post("/v1/solve", json=n3_payload)
        st, b = tc_r.status_code, tc_r.json()
    err_n3 = _extract_err_code(b)
    pass_n3 = (st == 422 and err_n3 == "UNSUPPORTED_CAPABILITY")
    negative_tests.append({
        "scenario": "CRA n=3 with Adaptive LNS rejected",
        "status_code": st,
        "error_code": err_n3,
        "passed": pass_n3,
    })
    print(f"CRA n=3 reddi (HTTP 422): {'PASS' if pass_n3 else 'FAIL'} (status: {st}, code: {err_n3})")

    # 3. n=4 küçük problem reddi
    n4_payload = {
        "problem": make_small_negative_problem(4),
        "solver": ADAPTIVE_LNS_SOLVER_ID,
    }
    if real_server_url:
        st, b, _ = _http_post_json(f"{real_server_url}/v1/solve", n4_payload)
    else:
        tc_r = test_client.post("/v1/solve", json=n4_payload)
        st, b = tc_r.status_code, tc_r.json()
    err_n4 = _extract_err_code(b)
    pass_n4 = (st == 422 and err_n4 == "UNSUPPORTED_CAPABILITY")
    negative_tests.append({
        "scenario": "CRA n=4 with Adaptive LNS rejected",
        "status_code": st,
        "error_code": err_n4,
        "passed": pass_n4,
    })
    print(f"CRA n=4 reddi (HTTP 422): {'PASS' if pass_n4 else 'FAIL'} (status: {st}, code: {err_n4})")

    # 4. P2-A Kaynak Tahsisi n <= 4 reddi
    p2a_small_payload = {
        "data": {
            "resources": [{"resource_id": "res_1", "capacity": 5, "skills": "python", "min_workload": 0, "max_workload": 5}],
            "tasks": [
                {"task_id": f"task_{i}", "workload": 1, "required_skills": "python", "allow_drop": False, "eligible_resources": "res_1"}
                for i in range(1, 4)
            ],
            "costs": [{"task_id": f"task_{i}", "resource_id": "res_1", "cost": float(i)} for i in range(1, 4)],
            "metadata": {
                "schema_version": "QITBusinessIngestionV1",
                "problem_id": "p2a-small-test",
                "drop_enabled": False,
            },
        },
        "solver": ADAPTIVE_LNS_SOLVER_ID,
    }
    if real_server_url:
        st, b, _ = _http_post_json(f"{real_server_url}/v1/business/allocation/solve", p2a_small_payload)
    else:
        tc_r = test_client.post("/v1/business/allocation/solve", json=p2a_small_payload)
        st, b = tc_r.status_code, tc_r.json()
    err_p2a = _extract_err_code(b)
    pass_p2a = (st == 422 and err_p2a == "UNSUPPORTED_CAPABILITY")
    negative_tests.append({
        "scenario": "P2-A n<=4 with Adaptive LNS rejected",
        "status_code": st,
        "error_code": err_p2a,
        "passed": pass_p2a,
    })
    print(f"P2-A n<=4 reddi (HTTP 422): {'PASS' if pass_p2a else 'FAIL'} (status: {st}, code: {err_p2a})")

    # 5. UI dosya ve seçenek uyum kontrolü
    repo_root = Path(__file__).resolve().parent.parent
    ui_files = [
        repo_root / "qit_solver/web/index.html",
        repo_root / "qit_solver/web/app.js",
        repo_root / "qit_solver/web/business_allocation.js",
        repo_root / "qit_solver/web/json_solve.js",
    ]
    ui_checks: Dict[str, bool] = {}
    for ui_f in ui_files:
        exists = ui_f.exists()
        content = ui_f.read_text(encoding="utf-8") if exists else ""
        has_lns = "adaptive_lns" in content
        ui_checks[ui_f.name] = (exists and has_lns)
        print(f"UI Sözleşme Denetimi [{ui_f.name}]: {'PASS' if (exists and has_lns) else 'FAIL'}")

    return {
        "metadata": {
            "task": "P6/S3",
            "phase": "P6/S3-b Independent Verification",
            "description": "CP-SAT vs Adaptive LNS (Matched) Real Uvicorn HTTP & TestClient Comparison",
            "base_url": real_server_url if real_server_url else "http://127.0.0.1 (TestClient ASGI)",
            "real_uvicorn_status": "RUN_SUCCESS" if real_server_url else "NOT_RUN",
            "testclient_status": "RUN_SUCCESS",
            "testclient_distinction": "TestClient is an in-process ASGI mock client without socket layer; real network HTTP evidence is provided via single-worker Uvicorn on 127.0.0.1.",
            "metric_sources": {
                "http_latency_ms": "Real loopback TCP round-trip latency measured via urllib.request on 127.0.0.1",
                "testclient_latency_ms": "In-process ASGI call dispatch duration via FastAPI TestClient",
                "solver_wall_seconds": "Execution time inside isolated Linux subprocess reported via evidence.solver_wall_seconds",
                "memory_usage": "Enforced by Linux RLIMIT_AS 512 MiB virtual address space; not exposed in HTTP response schema (NOT_MEASURED)",
            },
            "concurrency_limit": "2 active subprocesses",
            "rlimit_as": "512 MiB",
            "default_solver": "cp_sat",
            "quantum_status": "EXCLUDED_FROM_PILOT",
            "total_runs": len(records),
            "generated_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        },
        "records": records,
        "negative_tests": negative_tests,
        "ui_contract_checks": ui_checks,
    }


def save_reports(data: Dict[str, Any], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    json_path = output_dir / "p6_s3_cpsat_lns_comparison.json"
    csv_path = output_dir / "p6_s3_cpsat_lns_comparison.csv"
    md_path = output_dir / "p6_s3_cpsat_lns_comparison.md"

    # JSON Kaydı
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"\n[OK] JSON raporu kaydedildi: {json_path}")

    # CSV Kaydı
    records = data["records"]
    fieldnames = [
        "problem_id",
        "n_tasks",
        "solver",
        "solver_label",
        "repeat",
        "status_code",
        "validation_status",
        "is_feasible",
        "solver_status",
        "proof_status",
        "evidence_class",
        "cost",
        "solver_wall_seconds",
        "http_latency_ms",
        "real_uvicorn_latency_ms",
        "testclient_latency_ms",
        "memory_usage",
        "seed",
        "primary_measurement_client",
        "http_latency_source",
        "solver_time_source",
        "memory_source",
    ]
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in records:
            writer.writerow(r)
    print(f"[OK] CSV raporu kaydedildi: {csv_path}")

    # Kısa Markdown Özeti
    lines = [
        "# P6/S3 CP-SAT vs Adaptive LNS (Matched) HTTP API Karşılaştırma Raporu (P6/S3-b)",
        "",
        "- **Görev:** P6/S3-b — CP-SAT ve Adaptive LNS Yöntemlerinin Gerçek Uvicorn HTTP Sunucusu ve TestClient Üzerinden Bağımsız Doğrulanması",
        f"- **Oluşturulma Tarihi:** {data['metadata']['generated_at']}",
        f"- **Gerçek Uvicorn Durumu:** `{data['metadata']['real_uvicorn_status']}` ({data['metadata']['base_url']})",
        "- **TestClient Ayrımı:** TestClient bellek-içi ASGI simülasyonudur; gerçek ağ HTTP kanıtı olarak sunulmaz. Gerçek ağ HTTP kanıtı 127.0.0.1 üzerinde tek worker Uvicorn sunucusu üzerinden alınmıştır.",
        "- **Ortam Kısıtları:** `127.0.0.1`, tek Uvicorn worker, 512 MiB `RLIMIT_AS`, azami 2 eşzamanlı alt-süreç.",
        r"- **Problem Ailesi:** `constrained_resource_allocation` ($n > 4$, $n \in \{6, 8, 10, 12\}$).",
        "- **Kapsam Sınırı:** CP-SAT varsayılan motor olarak korunmuştur. QAOA pilot kapsamı dışındadır (`NO_GO`). Kuantum avantajı iddiası yoktur.",
        "",
        "## 1. Karşılaştırma Özeti Tablosu (24 Koşu)",
        "",
        "| Problem ($n$) | Çözücü | Tekrar | Maliyet | Çözücü Süresi (s) | Gerçek Uvicorn Gecikmesi (ms) | TestClient Gecikmesi (ms) | Fizibilite | Kanıt Durumu (Proof) | Bellek |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in records:
        real_lat_fmt = f"{r['real_uvicorn_latency_ms']:.1f}ms" if isinstance(r['real_uvicorn_latency_ms'], (int, float)) else str(r['real_uvicorn_latency_ms'])
        lines.append(
            f"| n={r['n_tasks']} | {r['solver_label']} | #{r['repeat']} | {r['cost']:.1f} | "
            f"{r['solver_wall_seconds']:.4f}s | {real_lat_fmt} | {r['testclient_latency_ms']:.1f}ms | "
            f"{'VALID' if r['is_feasible'] else 'INVALID'} | {r['proof_status']} | {r['memory_usage']} |"
        )

    lines.extend([
        "",
        "## 2. Metrik Kaynakları ve Ayrımı",
        "",
        "- **Gerçek HTTP Gecikmesi (`real_uvicorn_latency_ms`):** `127.0.0.1` üzerindeki gerçek Uvicorn tek worker sürecine TCP loopback soketi üzerinden yapılan gerçek HTTP isteklerinin istemci tarafı wall-clock RTT süresidir.",
        "- **TestClient Gecikmesi (`testclient_latency_ms`):** `fastapi.testclient.TestClient` bellek-içi ASGI aktarım süresidir; soket ve ağ katmanı içermez, gerçek ağ kanıtı olarak değerlendirilmez.",
        "- **Çözücü Süresi (`solver_wall_seconds`):** İzole Linux alt-süreci içinde çözücü motorunun net çalışma süresidir (`evidence.solver_wall_seconds`).",
        "- **Bellek Kullanımı (`memory_usage`):** `NOT_MEASURED`. Sistem seviyesinde Linux `RLIMIT_AS 512 MiB` tavanı uygulanmaktadır; HTTP yanıt şemasında dinamik RSS yer almamaktadır.",
        "",
        "## 3. Hata ve Kısıt Ret Senaryoları (Negatif Testler)",
        "",
        "| Senaryo | Beklenen Kod | Gerçekleşen Kod | Durum |",
        "|---|---|---|---|",
    ])
    for nt in data["negative_tests"]:
        lines.append(f"| {nt['scenario']} | 422 | {nt['status_code']} ({nt['error_code']}) | {'PASS' if nt['passed'] else 'FAIL'} |")

    lines.extend([
        "",
        "## 4. Web UI Sözleşme Denetimi",
        "",
        "| Arayüz Dosyası | `adaptive_lns` Entegrasyonu | Durum |",
        "|---|---|---|",
    ])
    for f_name, passed in data["ui_contract_checks"].items():
        lines.append(f"| `{f_name}` | {'Mevcut' if passed else 'Eksik'} | {'PASS' if passed else 'FAIL'} |")

    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"[OK] Markdown raporu kaydedildi: {md_path}")


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    client = TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)

    with start_isolated_uvicorn_server(host="127.0.0.1", worktree_root=repo_root) as real_server_url:
        data = run_comparison(test_client=client, real_server_url=real_server_url)

    reports_dir = repo_root / "reports"
    save_reports(data, reports_dir)


if __name__ == "__main__":
    main()
