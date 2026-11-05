#!/usr/bin/env python3
"""Offline, reproducible memory limit and VSS measurement harness for P4/S3.

Measures:
1. Baseline Python process VSS (VmSize from /proc/self/status).
2. Post-import VSS when loading qit_solver.http_worker and dependencies.
3. Subprocess behavior across virtual memory limits (RLIMIT_AS: 128 to 512 MiB), repeated N times.
4. HTTP API behavior via FastAPI TestClient at each memory limit.

Saves structured evidence to JSON and CSV.
"""
from __future__ import annotations

import csv
import json
import os
import platform
import resource
import subprocess
import sys
import time

# Ensure repository root is on sys.path
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

try:
    import ortools
    ortools_version = getattr(ortools, "__version__", "unknown")
except Exception:
    ortools_version = "unavailable"


def measure_vss() -> dict[str, int]:
    """Measure baseline VSS and post-import VSS using isolated subprocesses."""
    code = """
import sys
with open('/proc/self/status') as f:
    for line in f:
        if line.startswith('VmSize:'):
            sys.stdout.write('BASELINE:' + line.split()[1] + '\\n')
import qit_solver.http_worker
with open('/proc/self/status') as f:
    for line in f:
        if line.startswith('VmSize:'):
            sys.stdout.write('POST_IMPORT:' + line.split()[1] + '\\n')
"""
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    res = {}
    for line in p.stdout.strip().splitlines():
        if line.startswith("BASELINE:"):
            res["baseline_vmsize_kb"] = int(line.split(":")[1])
        elif line.startswith("POST_IMPORT:"):
            res["post_import_vmsize_kb"] = int(line.split(":")[1])
    return res


def run_subprocess_trial(mem_mb: int, env: dict[str, str], request_bytes: bytes) -> dict:
    limit_bytes = mem_mb * 1024 * 1024

    def preexec(lim=limit_bytes):
        resource.setrlimit(resource.RLIMIT_AS, (lim, lim))

    t0 = time.perf_counter()
    p = subprocess.Popen(
        [sys.executable, "-m", "qit_solver.http_worker"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        preexec_fn=preexec,
        env=env,
        start_new_session=True,
    )
    try:
        stdout, stderr = p.communicate(input=request_bytes, timeout=10.0)
        elapsed = round(time.perf_counter() - t0, 4)
        rc = p.returncode
        first_err = ""
        for line in stderr.decode(errors="replace").splitlines():
            line = line.strip()
            if line:
                first_err = line
                if "MemoryError" in line or "failed to map" in line or "Traceback" in line:
                    break
        first_out = stdout.decode(errors="replace").strip()[:100]
        return {
            "returncode": rc,
            "elapsed_seconds": elapsed,
            "stderr_sample": first_err[:80],
            "stdout_sample": first_out,
            "timeout": False,
        }
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()
        elapsed = round(time.perf_counter() - t0, 4)
        return {
            "returncode": -9,
            "elapsed_seconds": elapsed,
            "stderr_sample": "TIMEOUT",
            "stdout_sample": "",
            "timeout": True,
        }


def run_http_trial(mem_mb: int, problem: dict) -> dict:
    from fastapi.testclient import TestClient
    from qit_solver.api import app

    old_mem = os.environ.get("QIT_HTTP_SOLVER_MEMORY_MB")
    os.environ["QIT_HTTP_SOLVER_MEMORY_MB"] = str(mem_mb)
    try:
        with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
            t0 = time.perf_counter()
            resp = client.post("/v1/solve", json={"problem": problem, "solver": "auto"})
            elapsed = round(time.perf_counter() - t0, 4)
            data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
            err_code = data.get("error", {}).get("code")
            validation_status = data.get("validation_status") or data.get("result", {}).get("validation_status")
            return {
                "http_status": resp.status_code,
                "elapsed_seconds": elapsed,
                "error_code": err_code,
                "validation_status": validation_status,
            }
    finally:
        if old_mem is not None:
            os.environ["QIT_HTTP_SOLVER_MEMORY_MB"] = old_mem
        else:
            os.environ.pop("QIT_HTTP_SOLVER_MEMORY_MB", None)


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    example_path = os.path.join(root, "examples", "resource_allocation_sample.json")
    with open(example_path) as f:
        problem = json.load(f)

    request_bytes = json.dumps({
        "kind": "solve",
        "problem": problem,
        "solver": "auto",
        "operation": None,
        "quantum": None,
        "cp_sat": None,
        "evidence": False,
    }).encode()

    env = os.environ.copy()
    current_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{root}:{current_pp}" if current_pp else root
    env.update(
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        NUMEXPR_NUM_THREADS="1",
        RAYON_NUM_THREADS="1",
        MALLOC_ARENA_MAX="2",
    )

    vss = measure_vss()
    mem_levels = [128, 140, 160, 200, 256, 384, 512]
    repetitions = 3

    trials = []
    print(f"Platform: {platform.platform()}, Python: {platform.python_version()}, OR-Tools: {ortools_version}")
    print(f"Baseline VSS: {vss['baseline_vmsize_kb']} kB, Post-Import VSS: {vss['post_import_vmsize_kb']} kB")

    for mem in mem_levels:
        for rep in range(1, repetitions + 1):
            sub_res = run_subprocess_trial(mem, env, request_bytes)
            http_res = run_http_trial(mem, problem)
            trial = {
                "memory_limit_mb": mem,
                "repetition": rep,
                "subprocess_rc": sub_res["returncode"],
                "subprocess_elapsed": sub_res["elapsed_seconds"],
                "subprocess_stderr": sub_res["stderr_sample"],
                "subprocess_stdout": sub_res["stdout_sample"][:40],
                "http_status": http_res["http_status"],
                "http_elapsed": http_res["elapsed_seconds"],
                "http_error_code": http_res["error_code"],
                "http_validation": http_res["validation_status"],
            }
            trials.append(trial)
            print(f"MEM {mem:3d} MB (rep {rep}): sub_rc={trial['subprocess_rc']:3d}, "
                  f"http_status={trial['http_status']}, err={trial['http_error_code']}")

    metadata = {
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "ortools_version": ortools_version,
        "baseline_vmsize_kb": vss["baseline_vmsize_kb"],
        "post_import_vmsize_kb": vss["post_import_vmsize_kb"],
        "repetitions": repetitions,
        "tested_levels_mb": mem_levels,
    }

    evidence = {
        "metadata": metadata,
        "trials": trials,
    }

    reports_dir = os.path.join(root, "reports")
    os.makedirs(reports_dir, exist_ok=True)
    json_path = os.path.join(reports_dir, "p4_s3_memory_limits_evidence.json")
    csv_path = os.path.join(reports_dir, "p4_s3_memory_limits_evidence.csv")

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(evidence, f, indent=2)

    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        fieldnames = [
            "memory_limit_mb",
            "repetition",
            "subprocess_rc",
            "subprocess_elapsed",
            "subprocess_stderr",
            "subprocess_stdout",
            "http_status",
            "http_elapsed",
            "http_error_code",
            "http_validation",
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(trials)

    print(f"Evidence written to {json_path} and {csv_path}")


if __name__ == "__main__":
    main()
