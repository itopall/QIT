"""Repeatable, bounded, real loopback HTTP load and resource audit.

Run: python3 tests/task21_load.py
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from collections import Counter
import json
import os
import platform
import signal
import socket
import statistics
import subprocess
import sys
import tempfile
import time

import httpx


ROOT = Path(__file__).resolve().parents[1]
SUPPORT = ROOT / "tests/support/task21_sitecustomize"
PAYLOAD = {"problem": json.loads((ROOT / "examples/resource_allocation_sample.json").read_text()),
           "solver": "exact_reference"}
TOTAL_BUDGET = 150
TIMEOUT = 1.5


def wait_for(predicate, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def process_state(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().split()[2]
    except FileNotFoundError:
        return "gone"


def rss_kib(pid):
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1])
    except FileNotFoundError:
        pass
    return None


def marker_pids(markers):
    return [int(p.name) for p in markers.iterdir() if p.name.isdigit()]


def all_marker_pids(markers):
    return [int(p.name.rsplit("-", 1)[-1]) for p in markers.iterdir()]


def address_limit_bytes(pid):
    try:
        line = next(x for x in Path(f"/proc/{pid}/limits").read_text().splitlines()
                    if x.startswith("Max address space"))
        return int(line.split()[-3])
    except (OSError, StopIteration, ValueError):
        return None


def cleared(pids):
    return wait_for(lambda: all(process_state(p) == "gone" for p in pids), 3)


def direct_children(parent):
    children = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            fields = (entry / "status").read_text().splitlines()
            ppid = int(next(line.split()[1] for line in fields if line.startswith("PPid:")))
            if ppid == parent:
                children.append(int(entry.name))
        except (OSError, StopIteration, ValueError):
            continue
    return children


def request(base, payload=PAYLOAD):
    start = time.monotonic()
    try:
        response = httpx.post(base + "/v1/solve", json=payload, timeout=5)
        body = response.json()
        return {"http": response.status_code, "code": body.get("error", {}).get("code"),
                "validation": body.get("validation_status"),
                "seconds": round(time.monotonic() - start, 4)}
    except Exception as exc:
        return {"http": None, "code": type(exc).__name__, "validation": None,
                "seconds": round(time.monotonic() - start, 4)}


@contextmanager
def server(workers=1):
    with tempfile.TemporaryDirectory(prefix="qit-task21-") as temp:
        root = Path(temp)
        mode, release, markers = root / "mode", root / "release", root / "markers"
        mode.write_text("normal")
        markers.mkdir()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "QIT_RUN_ANTHROPIC_LIVE")}
        env.update(PYTHONPATH=str(SUPPORT) + os.pathsep + str(ROOT), QIT_TASK21_MODE_FILE=str(mode),
                   QIT_TASK21_RELEASE=str(release), QIT_TASK21_MARKERS=str(markers),
                   QIT_HTTP_SOLVER_TIMEOUT_SECONDS=str(TIMEOUT), QIT_HTTP_SOLVER_MAX_ACTIVE="2")
        cmd = [sys.executable, "-m", "uvicorn", "qit_solver.api:app", "--host", "127.0.0.1",
               "--port", str(port), "--workers", str(workers), "--log-level", "error"]
        proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=True)
        base = f"http://127.0.0.1:{port}"
        try:
            if not wait_for(lambda: health(base), 8):
                raise RuntimeError("local Uvicorn did not become healthy")
            yield base, mode, release, markers, proc
        finally:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait(timeout=5)


def health(base):
    try:
        return httpx.get(base + "/health", timeout=0.4).status_code == 200
    except httpx.RequestError:
        return False


def scenario(base, mode, release, markers, count):
    for marker in markers.iterdir():
        marker.unlink()
    release.unlink(missing_ok=True)
    mode.write_text("barrier")
    with ThreadPoolExecutor(max_workers=count) as pool:
        futures = [pool.submit(request, base) for _ in range(count)]
        admitted = min(count, 2)
        started = wait_for(lambda: len(marker_pids(markers)) == admitted, 5)
        # Let all excess requests reach admission while the two slots are held.
        if count > 2:
            wait_for(lambda: sum(f.done() for f in futures) >= count - 2, 3)
        active = [p for p in marker_pids(markers) if process_state(p) not in ("gone", "Z")]
        live_health = health(base)
        release.touch()
        rows = [f.result(timeout=7) for f in futures]
    pids = marker_pids(markers)
    cleaned = cleared(pids)
    mode.write_text("normal")
    recovery = request(base)
    latencies = [r["seconds"] for r in rows]
    return {"requests": count, "started_expected": started, "observed_active": len(active),
            "statuses": dict(Counter(str(r["http"]) for r in rows)),
            "success_valid": sum(r["http"] == 200 and r["validation"] == "VALID" for r in rows),
            "busy": sum(r["http"] == 503 and r["code"] == "solver_busy" for r in rows),
            "timeout": sum(r["http"] == 504 for r in rows),
            "error": sum(r["http"] not in (200, 503, 504) for r in rows),
            "latency_seconds": {"min": min(latencies), "median": round(statistics.median(latencies), 4),
                                "max": max(latencies)}, "health_during_load": live_health,
            "processes_cleaned": cleaned, "recovery": recovery, "requests_detail": rows}


def fault(base, mode, release, markers, name):
    for marker in markers.iterdir():
        marker.unlink()
    release.unlink(missing_ok=True)
    mode.write_text(name)
    if name == "tree":
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(request, base)
            observed = wait_for(lambda: len(list(markers.iterdir())) == 3, 3)
            tree = [{"pid": pid, "rlimit_as_bytes": address_limit_bytes(pid), "rss_kib": rss_kib(pid)}
                    for pid in all_marker_pids(markers)] if observed else []
            result = future.result(timeout=5)
    else:
        tree = []
        result = request(base)
    pids = all_marker_pids(markers)
    cleanup = cleared(pids)
    mode.write_text("normal")
    return {"result": result, "pids": pids, "tree_at_runtime": tree, "processes_cleaned": cleanup,
            "health": health(base), "recovery": request(base)}


def cgroup_status():
    path = Path("/sys/fs/cgroup")
    try:
        controllers = (path / "cgroup.controllers").read_text().split()
        relative = Path("/proc/self/cgroup").read_text().strip().split("::", 1)[1].lstrip("/")
        own = path / relative
        return {"v2": True, "memory_controller": "memory" in controllers,
                "own_cgroup": str(own), "writable_child_cgroup": os.access(own, os.W_OK) and
                os.access(own / "cgroup.subtree_control", os.W_OK),
                "status": "AVAILABLE" if "memory" in controllers and os.access(own, os.W_OK) and
                os.access(own / "cgroup.subtree_control", os.W_OK) else "UNAVAILABLE"}
    except (OSError, IndexError):
        return {"v2": False, "status": "UNAVAILABLE"}


def client_disconnect(base, mode, release, markers):
    for marker in markers.iterdir():
        marker.unlink()
    release.unlink(missing_ok=True)
    mode.write_text("barrier")
    host, port = base.removeprefix("http://").split(":")
    body = json.dumps(PAYLOAD).encode()
    sock = socket.create_connection((host, int(port)), timeout=2)
    sock.sendall(b"POST /v1/solve HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\nContent-Length: " +
                 str(len(body)).encode() + b"\r\nConnection: close\r\n\r\n" + body)
    started = wait_for(lambda: len(marker_pids(markers)) == 1, 3)
    pids = marker_pids(markers)
    sock.close()
    cleaned = cleared(pids)
    mode.write_text("normal")
    return {"started": started, "pids": pids, "cleaned_after_disconnect": cleaned,
            "health": health(base), "recovery": request(base)}


def failure_isolation(base, mode, release, markers):
    for marker in markers.iterdir():
        marker.unlink()
    release.unlink(missing_ok=True)
    mode.write_text("barrier")
    with ThreadPoolExecutor(max_workers=1) as pool:
        survivor = pool.submit(request, base)
        started = wait_for(lambda: len(marker_pids(markers)) == 1, 3)
        pid = marker_pids(markers)[0] if started else None
        mode.write_text("crash")
        failed = request(base)
        survivor_alive_after_crash = pid is not None and process_state(pid) not in ("gone", "Z")
        release.touch()
        completed = survivor.result(timeout=5)
    cleaned = cleared(all_marker_pids(markers))
    mode.write_text("normal")
    return {"barrier_started": started, "failure": failed, "other_process_survived": survivor_alive_after_crash,
            "other_result": completed, "cleaned": cleaned, "recovery": request(base)}


def multi_worker_probe():
    with server(workers=2) as (base, mode, release, markers, _):
        mode.write_text("barrier")
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = [pool.submit(request, base) for _ in range(8)]
            wait_for(lambda: len(marker_pids(markers)) >= 4 or sum(f.done() for f in futures) >= 4, 3)
            active = len(marker_pids(markers))
            live_health = health(base)
            release.touch()
            rows = [f.result(timeout=7) for f in futures]
        return {"workers": 2, "requests": 8, "statuses": dict(Counter(str(r["http"]) for r in rows)),
                "marked_active": active, "health": live_health,
                "cleaned": cleared(marker_pids(markers)), "details": rows}


def main():
    started = time.monotonic()
    data = {"config": {"concurrency": [1, 2, 3, 5, 10], "sequential": 100,
                       "timeout_seconds": TIMEOUT, "total_budget_seconds": TOTAL_BUDGET,
                       "max_active_per_worker": 2, "workers_primary": 1,
                       "fixture": "examples/resource_allocation_sample.json; exact_reference"},
            "environment": {"platform": platform.platform(), "python": platform.python_version(),
                            "uvicorn": subprocess.check_output([sys.executable, "-m", "uvicorn", "--version"],
                                                               text=True).strip()},
            "cgroup_v2": cgroup_status()}
    with server() as (base, mode, release, markers, proc):
        data["load"] = [scenario(base, mode, release, markers, n) for n in (1, 2, 3, 5, 10)]
        data["faults"] = {name: fault(base, mode, release, markers, name) for name in ("timeout", "crash", "tree")}
        data["client_disconnect"] = client_disconnect(base, mode, release, markers)
        data["failure_isolation"] = failure_isolation(base, mode, release, markers)
        bad = request(base, {"problem": {"invalid": True}})
        data["invalid_request"] = {"result": bad, "recovery": request(base)}
        memory = [{"after": 0, "rss_kib": rss_kib(proc.pid)}]
        rows = []
        for i in range(1, 101):
            if time.monotonic() - started > TOTAL_BUDGET:
                raise RuntimeError("total time budget exhausted")
            rows.append(request(base))
            if i % 25 == 0:
                memory.append({"after": i, "rss_kib": rss_kib(proc.pid)})
        data["sequential"] = {"count": len(rows), "statuses": dict(Counter(str(r["http"]) for r in rows)),
                              "all_valid": all(r["http"] == 200 and r["validation"] == "VALID" for r in rows),
                              "latency_median": round(statistics.median(r["seconds"] for r in rows), 4),
                              "latency_max": max(r["seconds"] for r in rows), "memory": memory,
                              "health": health(base), "direct_solver_children_after_100": direct_children(proc.pid),
                              "recovery": request(base),
                              "details": rows}
    data["multi_worker"] = multi_worker_probe()
    data["elapsed_seconds"] = round(time.monotonic() - started, 2)
    out = ROOT / "reports"
    (out / "task21_load_results.json").write_text(json.dumps(data, indent=2) + "\n")
    lines = ["# Task 21 load summary", "", f"Environment: {data['environment']['platform']}; Python {data['environment']['python']}; {data['environment']['uvicorn']}.",
             f"Primary server: one Uvicorn worker; max two solver processes; {TIMEOUT}s deadline; {data['elapsed_seconds']}s campaign.",
             "", "| Requests | 200 VALID | 503 busy | 504 timeout | Error | Active peak | Median s | Max s | Health | Cleaned |",
             "|---:|---:|---:|---:|---:|---:|---:|---:|---|---|"]
    for r in data["load"]:
        lines.append(f"| {r['requests']} | {r['success_valid']} | {r['busy']} | {r['timeout']} | {r['error']} | {r['observed_active']} | {r['latency_seconds']['median']} | {r['latency_seconds']['max']} | {r['health_during_load']} | {r['processes_cleaned']} |")
    seq = data["sequential"]
    lines += ["", f"Sequential: {seq['count']} requests; statuses {seq['statuses']}; all VALID: {seq['all_valid']}; median {seq['latency_median']}s, max {seq['latency_max']}s; health {seq['health']}; direct solver children afterward {seq['direct_solver_children_after_100']}.",
              f"Server parent RSS KiB at 0/25/50/75/100: {[v['rss_kib'] for v in seq['memory']]}. This samples the Uvicorn process, not child peaks.",
              "", f"Fault results: { {k: (v['result']['http'], v['recovery']['http'], v['processes_cleaned']) for k,v in data['faults'].items()} }.",
              f"cgroup v2: {data['cgroup_v2']['status']}; {data['cgroup_v2']}.",
              f"Client disconnect: {data['client_disconnect']}.",
              f"Concurrent crash isolation: {data['failure_isolation']}.",
              f"Two worker probe: {data['multi_worker']['statuses']}; marked active {data['multi_worker']['marked_active']}. Each worker has its own capacity counter.",
              "", "Raw per-request records and process evidence: `reports/task21_load_results.json`."]
    (out / "task21_load_summary.md").write_text("\n".join(lines) + "\n")
    assert [(r["success_valid"], r["busy"], r["timeout"], r["error"]) for r in data["load"]] == [
        (1, 0, 0, 0), (2, 0, 0, 0), (2, 1, 0, 0), (2, 3, 0, 0), (2, 8, 0, 0)]
    assert all(r["health_during_load"] and r["processes_cleaned"] and
               r["recovery"]["http"] == 200 for r in data["load"])
    assert seq["all_valid"] and seq["count"] == 100 and seq["health"] and seq["recovery"]["http"] == 200
    assert not seq["direct_solver_children_after_100"]
    assert data["faults"]["timeout"]["result"]["http"] == 504
    assert data["faults"]["crash"]["result"]["http"] == 500
    assert data["faults"]["tree"]["result"]["http"] == 504
    assert data["invalid_request"]["result"]["http"] == 400
    assert data["invalid_request"]["recovery"]["http"] == 200
    assert all(v["processes_cleaned"] and v["recovery"]["http"] == 200 for v in data["faults"].values())
    assert data["client_disconnect"]["cleaned_after_disconnect"] and data["client_disconnect"]["recovery"]["http"] == 200
    assert data["failure_isolation"]["other_process_survived"] and data["failure_isolation"]["other_result"]["http"] == 200
    assert data["elapsed_seconds"] <= TOTAL_BUDGET
    print(json.dumps({"elapsed": data["elapsed_seconds"], "load": [(r["requests"], r["statuses"]) for r in data["load"]],
                      "sequential": seq["statuses"], "faults": {k: v["result"]["http"] for k,v in data["faults"].items()}}))


if __name__ == "__main__":
    main()
