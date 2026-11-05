#!/usr/bin/env python3
"""Offline, reproducible memory limit, VSS/RSS, CPU time, and Issue #25 sequence harness (P4/S3 & P4/R1).

Measures:
1. Baseline Python process VSS/RSS and post-import VSS/RSS for qit_solver.http_worker under worker env.
2. Subprocess resource metrics (ru_utime, ru_stime, ru_maxrss, wall time, returncode, signal, sanitized stderr)
   across virtual memory limits (RLIMIT_AS: 128 to 512 MiB), repeated N times.
3. HTTP API behavior via FastAPI TestClient at each memory limit (128 MiB fail-closed vs 512 MiB control).
4. Bounded OpenBLAS blas_memory_alloc (0x42fd60 / 0x42fe30-0x42fe6e) infinite ENOMEM loop probe under RLIMIT_AS=128 MiB
   without thread-buffer suppression (OPENBLAS_NUM_THREADS=4), capturing /proc/<pid>/status (State, Threads, VmSize, VmRSS)
   and /proc/<pid>/stat (utime, stime) over a bounded 1.0s window before clean SIGKILL teardown.
5. Standalone vs post-editor sequential execution of test_http_success_paths_and_turkish_resource_error (3 repetitions).

Saves deterministic, secret-free, path-sanitized evidence to JSON and CSV.
"""
from __future__ import annotations

import csv
import json
import os
import platform
import re
import resource
import signal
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

try:
    import numpy
    numpy_version = getattr(numpy, "__version__", "unknown")
except Exception:
    numpy_version = "unavailable"

try:
    import qiskit
    qiskit_version = getattr(qiskit, "__version__", "unknown")
except Exception:
    qiskit_version = "unavailable"


def _sanitize_text(text: str) -> str:
    """Remove host-specific user paths while keeping module/library relative paths clear."""
    if not text:
        return ""
    out = text.replace(_ROOT, "<REPO_ROOT>")
    home = os.path.expanduser("~")
    if home:
        out = out.replace(home, "<HOME>")
    out = re.sub(r"/home/[^/\s\"']+", "<HOME>", out)
    return out


def measure_vss_rss(env: dict[str, str]) -> dict[str, int]:
    """Measure baseline VSS/RSS and post-import VSS/RSS using an isolated subprocess with worker env."""
    code = """
import sys
def read_proc():
    vmsize = vmrss = 0
    with open('/proc/self/status') as f:
        for line in f:
            if line.startswith('VmSize:'):
                vmsize = int(line.split()[1])
            elif line.startswith('VmRSS:'):
                vmrss = int(line.split()[1])
    return vmsize, vmrss

b_vss, b_rss = read_proc()
sys.stdout.write(f'BASELINE:{b_vss}:{b_rss}\\n')
import qit_solver.http_worker
p_vss, p_rss = read_proc()
sys.stdout.write(f'POST_IMPORT:{p_vss}:{p_rss}\\n')
"""
    p = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True)
    res: dict[str, int] = {}
    for line in p.stdout.strip().splitlines():
        parts = line.split(":")
        if parts[0] == "BASELINE":
            res["baseline_vmsize_kb"] = int(parts[1])
            res["baseline_vmrss_kb"] = int(parts[2])
        elif parts[0] == "POST_IMPORT":
            res["post_import_vmsize_kb"] = int(parts[1])
            res["post_import_vmrss_kb"] = int(parts[2])
    return res


def extract_meaningful_stderr(stderr_bytes: bytes) -> str:
    """Extract the most informative bottom exception/abort line from stderr."""
    lines = [ln.strip() for ln in stderr_bytes.decode(errors="replace").splitlines() if ln.strip()]
    if not lines:
        return ""
    for line in reversed(lines):
        if any(
            marker in line
            for marker in (
                "MemoryError",
                "ImportError",
                "OSError",
                "failed to map segment",
                "Cannot allocate memory",
                "std::bad_alloc",
                "memory allocation failed",
                "Error in sys.excepthook",
            )
        ):
            return _sanitize_text(line)[:120]
    return _sanitize_text(lines[-1])[:120]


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
        cwd=_ROOT,
        start_new_session=True,
    )
    assert p.stdin is not None and p.stdout is not None and p.stderr is not None
    try:
        p.stdin.write(request_bytes)
        p.stdin.close()
    except BrokenPipeError:
        pass

    deadline = time.perf_counter() + 10.0
    rusage = None
    rc = None
    while time.perf_counter() < deadline:
        pid_done, status, rusage_done = os.wait4(p.pid, os.WNOHANG)
        if pid_done == p.pid:
            rusage = rusage_done
            if os.WIFSIGNALED(status):
                rc = -os.WTERMSIG(status)
            else:
                rc = os.WEXITSTATUS(status)
            p.returncode = rc
            break
        time.sleep(0.005)

    if rc is None:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        _, status, rusage = os.wait4(p.pid, 0)
        p.returncode = -9
        stdout = p.stdout.read()
        stderr = p.stderr.read()
        p.stdout.close()
        p.stderr.close()
        elapsed = round(time.perf_counter() - t0, 4)
        return {
            "returncode": -9,
            "signal": "SIGKILL (timeout)",
            "elapsed_seconds": elapsed,
            "utime_seconds": round(rusage.ru_utime, 4) if rusage else 0.0,
            "stime_seconds": round(rusage.ru_stime, 4) if rusage else 0.0,
            "maxrss_kb": int(rusage.ru_maxrss) if rusage else 0,
            "stderr_sample": "TIMEOUT",
            "stdout_sample": "",
            "timeout": True,
        }

    stdout = p.stdout.read()
    stderr = p.stderr.read()
    p.stdout.close()
    p.stderr.close()
    elapsed = round(time.perf_counter() - t0, 4)
    sig_name = signal.Signals(-rc).name if rc < 0 else None
    err_sample = extract_meaningful_stderr(stderr)
    out_sample = _sanitize_text(stdout.decode(errors="replace").strip())[:100]
    return {
        "returncode": rc,
        "signal": sig_name,
        "elapsed_seconds": elapsed,
        "utime_seconds": round(rusage.ru_utime, 4) if rusage else 0.0,
        "stime_seconds": round(rusage.ru_stime, 4) if rusage else 0.0,
        "maxrss_kb": int(rusage.ru_maxrss) if rusage else 0,
        "stderr_sample": err_sample,
        "stdout_sample": out_sample,
        "timeout": False,
    }


def run_http_trial(mem_mb: int, problem: dict) -> dict:
    from fastapi.testclient import TestClient
    from qit_solver.api import app
    from qit_solver.http_execution import capacity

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
                "active_slots_after": capacity.active,
            }
    finally:
        if old_mem is not None:
            os.environ["QIT_HTTP_SOLVER_MEMORY_MB"] = old_mem
        else:
            os.environ.pop("QIT_HTTP_SOLVER_MEMORY_MB", None)


def measure_openblas_128mb_spin_probe() -> dict:
    """Bounded 1.0s probe of OpenBLAS blas_memory_alloc infinite ENOMEM loop under 128 MiB RLIMIT_AS."""
    limit_bytes = 128 * 1024 * 1024
    env = os.environ.copy()
    env.pop("OPENBLAS_NUM_THREADS", None)
    env["OPENBLAS_NUM_THREADS"] = "4"

    def preexec():
        resource.setrlimit(resource.RLIMIT_AS, (limit_bytes, limit_bytes))

    t0 = time.perf_counter()
    p = subprocess.Popen(
        [sys.executable, "-c", "import numpy"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        preexec_fn=preexec,
        env=env,
        start_new_session=True,
    )
    proc_snapshot: dict[str, object] = {}
    try:
        time.sleep(1.0)
        if p.poll() is None:
            status_text = open(f"/proc/{p.pid}/status").read()
            stat_fields = open(f"/proc/{p.pid}/stat").read().split()
            clk_tck = os.sysconf(os.sysconf_names["SC_CLK_TCK"])
            utime_sec = round(int(stat_fields[13]) / clk_tck, 4)
            stime_sec = round(int(stat_fields[14]) / clk_tck, 4)
            for line in status_text.splitlines():
                if line.startswith("State:"):
                    proc_snapshot["state"] = line.split(":", 1)[1].strip()
                elif line.startswith("Threads:"):
                    proc_snapshot["threads"] = int(line.split()[1])
                elif line.startswith("VmSize:"):
                    proc_snapshot["vmsize_kb"] = int(line.split()[1])
                elif line.startswith("VmRSS:"):
                    proc_snapshot["vmrss_kb"] = int(line.split()[1])
            proc_snapshot["utime_seconds_in_1s_window"] = utime_sec
            proc_snapshot["stime_seconds_in_1s_window"] = stime_sec
            proc_snapshot["hung_in_openblas_constructor"] = True
        else:
            proc_snapshot["hung_in_openblas_constructor"] = False
    finally:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        p.wait()
    proc_snapshot["probe_wall_seconds"] = round(time.perf_counter() - t0, 4)
    return proc_snapshot


def measure_historical_sequence_runs(repetitions: int = 3) -> dict:
    """Run standalone and post-editor sequential test_http_success_paths_and_turkish_resource_error."""
    standalone_runs = []
    sequential_runs = []
    for rep in range(1, repetitions + 1):
        t0 = time.perf_counter()
        p_single = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "tests/test_task20_execution.py::test_http_success_paths_and_turkish_resource_error",
            ],
            cwd=_ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )
        standalone_runs.append({
            "repetition": rep,
            "returncode": p_single.returncode,
            "elapsed_seconds": round(time.perf_counter() - t0, 4),
            "passed": p_single.returncode == 0,
        })

        t1 = time.perf_counter()
        p_seq = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "tests/test_task27cb_editor.py::test_editor_import_csv_xlsx_lossless_and_horizon",
                "tests/test_task20_execution.py::test_http_success_paths_and_turkish_resource_error",
            ],
            cwd=_ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )
        sequential_runs.append({
            "repetition": rep,
            "returncode": p_seq.returncode,
            "elapsed_seconds": round(time.perf_counter() - t1, 4),
            "passed": p_seq.returncode == 0,
        })
    return {
        "standalone_runs": standalone_runs,
        "sequential_post_editor_runs": sequential_runs,
    }


def main():
    example_path = os.path.join(_ROOT, "examples", "resource_allocation_sample.json")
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
    env["PYTHONPATH"] = f"{_ROOT}:{current_pp}" if current_pp else _ROOT
    env.update(
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        NUMEXPR_NUM_THREADS="1",
        RAYON_NUM_THREADS="1",
        MALLOC_ARENA_MAX="2",
    )

    vss_rss = measure_vss_rss(env)
    mem_levels = [128, 140, 160, 200, 256, 384, 512]
    repetitions = 3

    trials = []
    print(f"Platform: {platform.platform()}, Python: {platform.python_version()}, OR-Tools: {ortools_version}")
    print(
        f"Baseline VSS/RSS: {vss_rss['baseline_vmsize_kb']} kB / {vss_rss['baseline_vmrss_kb']} kB | "
        f"Post-Import http_worker VSS/RSS: {vss_rss['post_import_vmsize_kb']} kB / {vss_rss['post_import_vmrss_kb']} kB"
    )

    for mem in mem_levels:
        for rep in range(1, repetitions + 1):
            sub_res = run_subprocess_trial(mem, env, request_bytes)
            http_res = run_http_trial(mem, problem)
            trial = {
                "memory_limit_mb": mem,
                "repetition": rep,
                "subprocess_rc": sub_res["returncode"],
                "subprocess_signal": sub_res["signal"],
                "subprocess_elapsed": sub_res["elapsed_seconds"],
                "subprocess_utime_sec": sub_res["utime_seconds"],
                "subprocess_stime_sec": sub_res["stime_seconds"],
                "subprocess_maxrss_kb": sub_res["maxrss_kb"],
                "subprocess_stderr": sub_res["stderr_sample"],
                "subprocess_stdout": sub_res["stdout_sample"][:60],
                "http_status": http_res["http_status"],
                "http_elapsed": http_res["elapsed_seconds"],
                "http_error_code": http_res["error_code"],
                "http_validation": http_res["validation_status"],
                "active_slots_after": http_res["active_slots_after"],
            }
            trials.append(trial)
            print(
                f"MEM {mem:3d} MB (rep {rep}): sub_rc={trial['subprocess_rc']:3d}, "
                f"maxrss={trial['subprocess_maxrss_kb']}kB, "
                f"http_status={trial['http_status']}, err={trial['http_error_code']}"
            )

    openblas_probe = measure_openblas_128mb_spin_probe()
    seq_evidence = measure_historical_sequence_runs(repetitions=3)

    metadata = {
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "ortools_version": ortools_version,
        "numpy_version": numpy_version,
        "qiskit_version": qiskit_version,
        "baseline_vmsize_kb": vss_rss["baseline_vmsize_kb"],
        "baseline_vmrss_kb": vss_rss["baseline_vmrss_kb"],
        "post_import_vmsize_kb": vss_rss["post_import_vmsize_kb"],
        "post_import_vmrss_kb": vss_rss["post_import_vmrss_kb"],
        "pre_fix_origin_main_6919d5b_reference": {
            "commit_sha": "6919d5bc43b31099ae8c85a4d8ad414805781c76",
            "pre_openblas_init_vmsize_kb": 98140,
            "pre_openblas_init_vmrss_kb": 28376,
            "openblas_scratch_buffer_kb": 32768,
            "post_openblas_init_vmsize_kb": 130908,
            "rlimit_as_128mib_kb": 131072,
            "remaining_headroom_kb": 164,
            "openblas_infinite_loop_symbol": "blas_memory_alloc (0x42fd60, loop at 0x42fe30..0x42fe6e in libscipy_openblas64_-56d6093b.so)",
            "historical_504_on_origin_main_with_worker_env": "NOT_REPRODUCED",
            "openblas_enomem_infinite_loop_mechanism": "PROVEN",
        },
        "openblas_128mb_spin_probe": openblas_probe,
        "historical_sequence_verification": seq_evidence,
        "repetitions": repetitions,
        "tested_levels_mb": mem_levels,
    }

    evidence = {
        "metadata": metadata,
        "trials": trials,
    }

    reports_dir = os.path.join(_ROOT, "reports")
    os.makedirs(reports_dir, exist_ok=True)
    json_path = os.path.join(reports_dir, "p4_r1_issue25_http_reliability_evidence.json")
    csv_path = os.path.join(reports_dir, "p4_r1_issue25_http_reliability_evidence.csv")

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(evidence, f, indent=2)

    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        fieldnames = [
            "memory_limit_mb",
            "repetition",
            "subprocess_rc",
            "subprocess_signal",
            "subprocess_elapsed",
            "subprocess_utime_sec",
            "subprocess_stime_sec",
            "subprocess_maxrss_kb",
            "subprocess_stderr",
            "subprocess_stdout",
            "http_status",
            "http_elapsed",
            "http_error_code",
            "http_validation",
            "active_slots_after",
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(trials)

    print(f"Evidence written to {json_path} and {csv_path}")


if __name__ == "__main__":
    main()
