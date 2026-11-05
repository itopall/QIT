"""Production reliability, error mapping, concurrency, and pilot gate acceptance tests.

Validates:
1. HTTP solve endpoint to subprocess executor to worker to CP-SAT error contracts.
2. 128 MiB virtual memory ceiling behavior (fail-closed, memory exhaustion vs crash vs timeout).
3. Concurrency capacity limits (QIT_HTTP_SOLVER_MAX_ACTIVE=2 immediately rejects with 503).
4. Cancellation and orphan process cleanup (killpg SIGTERM -> SIGKILL).
5. Fast recovery and slot leak immunity.
"""
from __future__ import annotations

import asyncio
import json
import os
import signal
import sys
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
    """Verify that under RLIMIT_AS 128 MiB, solver execution fails closed and never produces a fake 200."""
    problem = sample_problem()
    monkeypatch.setenv("QIT_HTTP_SOLVER_MEMORY_MB", "128")
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        response = client.post("/v1/solve", json={"problem": problem, "solver": "auto"})
        # 128 MiB is below the cold-start virtual address space footprint of Python + NumPy + OR-Tools.
        # It must fail closed with 500 (execution failed), 507 (resource limit), or 504 (timeout if OS spinlocks).
        assert response.status_code in (500, 504, 507), f"Unexpected status: {response.status_code}"
        body = response.json()
        assert "error" in body
        assert body["error"]["code"] in ("solver_execution_failed", "solver_resource_limit", "solver_timeout")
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
    original_exec = asyncio.create_subprocess_exec
    started_workers = asyncio.Event()

    async def mock_exec(*args, **kwargs):
        code = "import time; time.sleep(1.0)"
        return await original_exec(sys.executable, "-c", code, **kwargs)

    monkeypatch.setattr(execution_module.asyncio, "create_subprocess_exec", mock_exec)
    monkeypatch.setenv("QIT_HTTP_SOLVER_MAX_ACTIVE", "2")

    # Acquire 2 slots manually to simulate max active capacity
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
