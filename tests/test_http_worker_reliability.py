"""Production reliability, error mapping, concurrency, and pilot gate acceptance tests.

Validates:
1. HTTP solve endpoint to subprocess executor to worker to CP-SAT error contracts.
2. 128 MiB virtual memory ceiling behavior (fail-closed, memory exhaustion vs crash vs timeout).
3. Concurrency capacity limits (QIT_HTTP_SOLVER_MAX_ACTIVE=2 immediately rejects with 503).
4. Cancellation and orphan process cleanup (killpg SIGTERM -> SIGKILL).
5. Fast recovery and slot leak immunity.
6. Error response sanitization (no internal path or traceback leaks).
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import os
import signal
import sys
import threading
import time

from fastapi.testclient import TestClient
import pytest

from qit_solver.api import app
from qit_solver.http_execution import ExecutionConfig, ExecutionFailure, capacity, execute
import qit_solver.http_execution as execution_module


def sample_problem():
    with open("examples/resource_allocation_sample.json") as stream:
        return json.load(stream)


def test_128mib_ceiling_fails_closed_without_corrupt_solution(monkeypatch):
    """Verify that under RLIMIT_AS 128 MiB, solver execution fails closed to 500 or 507.

    504 (timeout) is reserved strictly for deadline expiration. Under 128 MiB, the
    environment fails closed promptly with 507 (resource_limit) or 500 (execution_failed).
    """
    problem = sample_problem()
    monkeypatch.setenv("QIT_HTTP_SOLVER_MEMORY_MB", "128")
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        response = client.post("/v1/solve", json={"problem": problem, "solver": "auto"})
        assert response.status_code in (500, 507), f"Expected fail-closed 500 or 507, got: {response.status_code}"
        body = response.json()
        assert "error" in body
        assert body["error"]["code"] in ("solver_execution_failed", "solver_resource_limit")
        assert "result" not in body or body["result"] is None


def test_deterministic_507_on_explicit_memory_error(monkeypatch):
    """Deterministic validation: when worker emits MemoryError, API produces HTTP 507 solver_resource_limit."""
    problem = sample_problem()
    original_exec = asyncio.create_subprocess_exec

    async def mock_exec(*args, **kwargs):
        code = "import sys; sys.stderr.write('MemoryError: out of memory\\n'); sys.exit(1)"
        return await original_exec(sys.executable, "-c", code, **kwargs)

    monkeypatch.setattr(execution_module.asyncio, "create_subprocess_exec", mock_exec)
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        response = client.post("/v1/solve", json={"problem": problem})
        assert response.status_code == 507
        data = response.json()
        assert data["error"]["code"] == "solver_resource_limit"
        assert "bellek" in data["error"]["message"]
        assert data["error"]["details"]["status"] == "RESOURCE_LIMIT"


def test_deterministic_500_on_unexplained_worker_abort(monkeypatch):
    """Deterministic validation: unclassified worker abort fails closed to HTTP 500 solver_execution_failed."""
    problem = sample_problem()
    original_exec = asyncio.create_subprocess_exec

    async def mock_exec(*args, **kwargs):
        code = "import sys; sys.exit(1)"
        return await original_exec(sys.executable, "-c", code, **kwargs)

    monkeypatch.setattr(execution_module.asyncio, "create_subprocess_exec", mock_exec)
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        response = client.post("/v1/solve", json={"problem": problem})
        assert response.status_code == 500
        data = response.json()
        assert data["error"]["code"] == "solver_execution_failed"
        assert data["error"]["details"]["status"] == "SOLVER_ERROR"


def test_deterministic_504_on_worker_timeout(monkeypatch):
    """Deterministic validation: supervisor-initiated timeout deadline produces HTTP 504 solver_timeout."""
    problem = sample_problem()
    original_exec = asyncio.create_subprocess_exec

    async def mock_exec(*args, **kwargs):
        code = "import time; time.sleep(10)"
        return await original_exec(sys.executable, "-c", code, **kwargs)

    monkeypatch.setattr(execution_module.asyncio, "create_subprocess_exec", mock_exec)
    monkeypatch.setenv("QIT_HTTP_SOLVER_TIMEOUT_SECONDS", "0.2")
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        t0 = time.time()
        response = client.post("/v1/solve", json={"problem": problem})
        elapsed = time.time() - t0
        assert elapsed < 3.0
        assert response.status_code == 504
        data = response.json()
        assert data["error"]["code"] == "solver_timeout"
        assert "süre" in data["error"]["message"]
        assert data["error"]["details"]["status"] == "TIMEOUT"


def test_concurrency_gate_active_capacity_returns_503(monkeypatch):
    """Deterministic validation: when 2 solver workers are active, the 3rd request receives instant 503."""
    problem = sample_problem()
    monkeypatch.setenv("QIT_HTTP_SOLVER_MAX_ACTIVE", "2")

    assert capacity.acquire(2) is True
    assert capacity.acquire(2) is True
    try:
        with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
            response = client.post("/v1/solve", json={"problem": problem})
            assert response.status_code == 503
            data = response.json()
            assert data["error"]["code"] == "solver_busy"
            assert "kapasite" in data["error"]["message"].lower() or "dolu" in data["error"]["message"].lower()
    finally:
        capacity.release()
        capacity.release()
    assert capacity.active == 0


def test_concurrency_gate_two_mock_workers_third_503_and_cleanup(monkeypatch):
    """G2 Concurrency Gate: Validates QIT_HTTP_SOLVER_MAX_ACTIVE=2 concurrency bounding.

    Two active mock workers fill the capacity slots. A simultaneous 3rd HTTP request
    is immediately rejected with 503 solver_busy. When active workers finish, all slots
    are cleanly released (capacity.active == 0).
    Note: This validates HTTP capacity gating and teardown; real solver execution and validation
    are verified independently in tests/test_task20_execution.py.
    """
    problem = sample_problem()
    original_exec = asyncio.create_subprocess_exec
    started_count = 0
    started_lock = threading.Lock()
    both_started = threading.Event()

    valid_payload = json.dumps({
        "status": "ok",
        "result": {
            "validation_status": "VALID",
            "selected_solver": "exact_reference",
            "assignment": {},
            "objective_value": 0,
        },
    })

    async def mock_exec(*args, **kwargs):
        nonlocal started_count
        with started_lock:
            started_count += 1
            if started_count >= 2:
                both_started.set()
        code = f"import time, sys; time.sleep(0.4); sys.stdout.write({json.dumps(valid_payload)}); sys.exit(0)"
        return await original_exec(sys.executable, "-c", code, **kwargs)

    monkeypatch.setattr(execution_module.asyncio, "create_subprocess_exec", mock_exec)
    monkeypatch.setenv("QIT_HTTP_SOLVER_MAX_ACTIVE", "2")

    def call_solve():
        with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
            return client.post("/v1/solve", json={"problem": problem})

    with ThreadPoolExecutor(max_workers=3) as pool:
        future1 = pool.submit(call_solve)
        future2 = pool.submit(call_solve)

        assert both_started.wait(timeout=3.0), "Workers failed to start concurrently"

        # 3rd request must immediately receive 503 solver_busy
        resp3 = call_solve()
        assert resp3.status_code == 503
        assert resp3.json()["error"]["code"] == "solver_busy"

        resp1 = future1.result()
        resp2 = future2.result()
        assert resp1.status_code == 200
        assert resp2.status_code == 200
        assert resp1.json()["validation_status"] == "VALID"
        assert resp2.json()["validation_status"] == "VALID"

    assert capacity.active == 0


def test_executor_task_cancellation_and_process_group_cleanup(monkeypatch, tmp_path):
    """G3/G4 Executor Cancellation Gate: Validates async task cancellation and process group killpg cleanup.

    Cancelling an in-flight execute() task triggers _stop() which kills the entire
    process group (session leader + child processes) via SIGTERM then SIGKILL.
    Ensures leader is terminated, child is no longer runnable (terminated or brief zombie),
    and capacity slot is immediately released (capacity.active == 0).
    Note: Tests the supervisor cancellation and process-group teardown; ASGI http.disconnect
    wire-level simulation is classified as NOT_RUN.
    """
    problem = sample_problem()
    original = asyncio.create_subprocess_exec
    child_pid_file = tmp_path / "child.pid"
    leader_pids = []
    script = (
        "import os, subprocess, sys, time; "
        "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)']); "
        "open(sys.argv[1], 'w').write(str(p.pid)); "
        "time.sleep(20)"
    )

    async def launch(*_args, **kwargs):
        process = await original(sys.executable, "-c", script, str(child_pid_file), **kwargs)
        leader_pids.append(process.pid)
        return process

    monkeypatch.setattr(execution_module.asyncio, "create_subprocess_exec", launch)

    async def run_cancellation_scenario():
        assert capacity.active == 0
        task = asyncio.create_task(execute("solve", problem))
        for _ in range(100):
            if capacity.active == 1 and child_pid_file.exists():
                break
            await asyncio.sleep(0.01)
        assert capacity.active == 1
        assert child_pid_file.exists()
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        assert capacity.active == 0

    asyncio.run(run_cancellation_scenario())

    # Verify both session leader and grandchild/child process are terminated
    for pid in leader_pids:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            continue
        assert False, f"Leader process {pid} survived cancellation"

    child = int(child_pid_file.read_text().strip())
    try:
        state = open(f"/proc/{child}/stat").read().split()[2]
    except FileNotFoundError:
        state = "gone"
    assert state in ("Z", "gone"), f"Child process {child} still runnable: state={state}"


def test_error_response_sanitization_no_internal_traceback_leak(monkeypatch):
    """G8 Gate: Worker stderr details, traceback, and host paths are never leaked to client."""
    problem = sample_problem()
    original_exec = asyncio.create_subprocess_exec

    async def mock_exec(*args, **kwargs):
        code = (
            "import sys\n"
            "sys.stderr.write('Traceback (most recent call last):\\n')\n"
            "sys.stderr.write('  File \"/home/vest/QIT/internal_secret.py\", line 42\\n')\n"
            "sys.stderr.write('RuntimeError: secret DB connection failed\\n')\n"
            "sys.exit(1)\n"
        )
        return await original_exec(sys.executable, "-c", code, **kwargs)

    monkeypatch.setattr(execution_module.asyncio, "create_subprocess_exec", mock_exec)
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        response = client.post("/v1/solve", json={"problem": problem})
        assert response.status_code == 500
        body = response.json()
        assert body["error"]["code"] == "solver_execution_failed"
        # Verify sanitization
        text = json.dumps(body)
        assert "internal_secret.py" not in text
        assert "/home/vest" not in text
        assert "secret DB" not in text
        assert "Traceback" not in text


def test_recovery_after_failure_releases_capacity_slot(monkeypatch):
    """Ensure that failed requests immediately release capacity slots and subsequent requests succeed."""
    problem = sample_problem()
    original_exec = asyncio.create_subprocess_exec

    fail_once = True

    async def mock_exec(*args, **kwargs):
        nonlocal fail_once
        if fail_once:
            fail_once = False
            code = "import sys; sys.exit(1)"
            return await original_exec(sys.executable, "-c", code, **kwargs)
        return await original_exec(*args, **kwargs)

    monkeypatch.setattr(execution_module.asyncio, "create_subprocess_exec", mock_exec)
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        # First request crashes
        res1 = client.post("/v1/solve", json={"problem": problem})
        assert res1.status_code == 500
        assert capacity.active == 0

        # Second request must succeed normally
        res2 = client.post("/v1/solve", json={"problem": problem, "solver": "exact_reference"})
        assert res2.status_code == 200
        assert res2.json()["validation_status"] == "VALID"
        assert capacity.active == 0


def test_health_check_endpoint():
    """Verify GET /health is alive and non-blocking."""
    with TestClient(app, base_url="http://127.0.0.1") as client:
        res = client.get("/health")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"
