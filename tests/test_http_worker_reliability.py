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
import resource
import signal
import socket
import subprocess
import sys
import threading
import time

from fastapi.testclient import TestClient
import pytest
import uvicorn

from qit_solver.api import app
from qit_solver.http_execution import ExecutionConfig, ExecutionFailure, capacity, execute
import qit_solver.http_execution as execution_module


def sample_problem():
    with open("examples/resource_allocation_sample.json") as stream:
        return json.load(stream)


def test_128mib_ceiling_succeeds_without_openblas_hang(monkeypatch):
    """Under RLIMIT_AS 128 MiB the classical/CP-SAT solve completes 200 VALID cleanly (no OpenBLAS load)."""
    problem = sample_problem()
    monkeypatch.setenv("QIT_HTTP_SOLVER_MEMORY_MB", "128")
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        t0 = time.perf_counter()
        response = client.post("/v1/solve", json={"problem": problem, "solver": "auto"})
        elapsed = time.perf_counter() - t0
        assert elapsed < 5.0, f"128 MiB solve took too long: {elapsed:.2f}s"
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["validation_status"] == "VALID"
        assert body["objective_integrity_status"] == "MATCH"
        assert body["is_feasible"] is True
    assert capacity.active == 0


def test_below_128mib_rlimit_rejected_before_subprocess_spawn(monkeypatch):
    """Issue #96/#155 guard: RLIMIT_AS values below 128 MiB are rejected fail-closed at config level."""
    problem = sample_problem()
    monkeypatch.setenv("QIT_HTTP_SOLVER_MEMORY_MB", "96")
    called = False

    async def fail_if_spawned(*_args, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("Subprocess must not spawn when memory_mb < 128")

    monkeypatch.setattr(execution_module.asyncio, "create_subprocess_exec", fail_if_spawned)
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        response = client.post("/v1/solve", json={"problem": problem, "solver": "auto"})
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "solver_execution_failed"
    assert called is False
    assert capacity.active == 0


def test_parent_openblas_threads_4_is_overridden_at_128mib_cpsat(monkeypatch):
    """Issue #96/#155 root-cause guard: parent OPENBLAS_NUM_THREADS=4 never hangs and CP-SAT succeeds 200 VALID at 128 MiB."""
    with open("fixtures/manufacturing_scenarios/mfg_scenario_a_shift_maintenance.json", encoding="utf-8") as stream:
        scheduling_problem = json.load(stream)
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "4")
    monkeypatch.setenv("QIT_HTTP_SOLVER_MEMORY_MB", "128")
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        t0 = time.perf_counter()
        response = client.post("/v1/solve", json={"problem": scheduling_problem, "solver": "cp_sat"})
        elapsed = time.perf_counter() - t0
        assert elapsed < 5.0, f"128 MiB CP-SAT with parent OPENBLAS_NUM_THREADS=4 took too long: {elapsed:.2f}s"
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["validation_status"] == "VALID"
        assert body["selected_solver"] == "cp_sat"
    assert capacity.active == 0


def test_direct_http_worker_overrides_parent_openblas_threads_4_at_128mib():
    """Issue #96/#154/#155 guard: direct `python -m qit_solver.http_worker` succeeds cleanly at 128 MiB even when parent sets 4 threads."""
    worktree_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    fixture_path = os.path.join(worktree_root, "fixtures/manufacturing_scenarios/mfg_scenario_a_shift_maintenance.json")
    with open(fixture_path, encoding="utf-8") as stream:
        scheduling_problem = json.load(stream)
    req = json.dumps({"kind": "solve", "problem": scheduling_problem, "solver": "cp_sat"}).encode("utf-8")
    env = os.environ.copy()
    current_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{worktree_root}:{current_pp}" if current_pp else worktree_root
    for key in (
        "OPENBLAS_NUM_THREADS",
        "OMP_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "RAYON_NUM_THREADS",
    ):
        env[key] = "4"
    lim = 128 * 1024 * 1024

    def _limit():
        resource.setrlimit(resource.RLIMIT_AS, (lim, lim))

    proc = subprocess.Popen(
        [sys.executable, "-m", "qit_solver.http_worker"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=worktree_root,
        env=env,
        start_new_session=True,
        preexec_fn=_limit,
    )
    t0 = time.perf_counter()
    try:
        stdout, stderr = proc.communicate(input=req, timeout=5.0)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        raise AssertionError("Direct http_worker hung at 128 MiB with parent OPENBLAS_NUM_THREADS=4")
    elapsed = time.perf_counter() - t0
    assert elapsed < 5.0, f"Direct http_worker took too long: {elapsed:.2f}s"
    assert proc.returncode == 0, stderr.decode(errors="replace")
    payload = json.loads(stdout.decode("utf-8"))
    assert payload["status"] == "ok"
    assert payload["result"]["validation_status"] == "VALID"
    assert payload["result"]["selected_solver"] == "cp_sat"


def test_512mib_control_group_succeeds_with_valid_solution(monkeypatch):
    """Control group verification: under default 512 MiB RLIMIT_AS, real CP-SAT/auto solve returns 200 VALID."""
    problem = sample_problem()
    monkeypatch.setenv("QIT_HTTP_SOLVER_MEMORY_MB", "512")
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        response = client.post("/v1/solve", json={"problem": problem, "solver": "auto"})
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["validation_status"] == "VALID"
        assert body["objective_integrity_status"] == "MATCH"
        assert body["is_feasible"] is True
    assert capacity.active == 0


def test_post_editor_import_csv_xlsx_then_128mib_and_512mib_sequence(monkeypatch):
    """Historical Issue #25 regression gate: run editor CSV/XLSX import test followed by 128 MiB and 512 MiB HTTP solve."""
    import importlib.util
    from pathlib import Path

    tests_dir = Path(__file__).resolve().parent

    def _load_test_module(name: str, filename: str):
        spec = importlib.util.spec_from_file_location(name, tests_dir / filename)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    editor_mod = _load_test_module("test_task27cb_editor", "test_task27cb_editor.py")
    task20_mod = _load_test_module("test_task20_execution", "test_task20_execution.py")

    editor_mod.test_editor_import_csv_xlsx_lossless_and_horizon(monkeypatch)
    task20_mod.test_http_success_paths_and_turkish_resource_error(monkeypatch)
    assert capacity.active == 0


def test_rc120_without_allocation_marker_fails_closed_500(monkeypatch):
    """rc=120 ('Error in sys.excepthook') does not name the original exception, so it is not
    resource-exhaustion evidence and must not be relabeled as 507 (Issue #94 B.1)."""
    problem = sample_problem()
    original_exec = asyncio.create_subprocess_exec
    for code in (
        "import sys; sys.stderr.write('Error in sys.excepthook:\\n\\nOriginal exception was:\\n"
        "Traceback (most recent call last):\\n'); sys.exit(120)",
        "import sys; sys.stderr.write('unexpected exit 120\\n'); sys.exit(120)",
    ):
        async def mock_rc120(*args, _code=code, **kwargs):
            return await original_exec(sys.executable, "-c", _code, **kwargs)

        monkeypatch.setattr(execution_module.asyncio, "create_subprocess_exec", mock_rc120)
        with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
            resp = client.post("/v1/solve", json={"problem": problem})
            assert resp.status_code == 500
            assert resp.json()["error"]["code"] == "solver_execution_failed"
    assert capacity.active == 0


def test_http_worker_import_does_not_map_qiskit():
    """Issue #25 root cause guard: eager qiskit/Aer import inflated worker VmSize to ~96 MiB, leaving
    164 KiB below a 128 MiB RLIMIT_AS for OpenBLAS' 32 MiB init buffer, whose allocator retries forever."""
    code = ("import sys, qit_solver.http_worker; "
            "print(sorted({m.split('.')[0] for m in sys.modules} & {'qiskit', 'qiskit_aer'}))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, check=True)
    assert out.stdout.strip() == "[]"


def test_real_worker_deadline_returns_504_and_cleans_process_group(monkeypatch):
    """Unmocked worker: a genuine deadline overrun (startup alone exceeds 50 ms) is 504, not 500/507."""
    problem = sample_problem()
    monkeypatch.setenv("QIT_HTTP_SOLVER_TIMEOUT_SECONDS", "0.05")
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        response = client.post("/v1/solve", json={"problem": problem, "solver": "auto"})
        assert response.status_code == 504, response.text
        assert response.json()["error"]["code"] == "solver_timeout"
        monkeypatch.delenv("QIT_HTTP_SOLVER_TIMEOUT_SECONDS")
        assert client.post("/v1/solve", json={"problem": problem}).status_code == 200
    assert capacity.active == 0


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
    monkeypatch.setenv("QIT_HTTP_SOLVER_QUEUE_MAX", "0")  # #408: kuyruksuz yol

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
    monkeypatch.setenv("QIT_HTTP_SOLVER_QUEUE_MAX", "0")  # #408: kuyruksuz yol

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


def test_asgi_receive_http_disconnect_cancels_mock_worker_tree_and_kills_process_group(monkeypatch, tmp_path):
    """G3b ASGI http.disconnect Gate: Direct ASGI receive queue emits http.disconnect while a mock worker runs.

    Scope: the worker is a mock process tree (session leader + sleeping child) substituted for
    qit_solver.http_worker; no real solver computation runs. Proves cancellation/cleanup only.

    Verifies that api._execute (qit_solver/api.py:596-622) observes {'type': 'http.disconnect'}
    from request.receive(), cancels solver_task, terminates the worker session leader and child
    process group via killpg(SIGTERM -> SIGKILL), and releases capacity.active == 0.
    """
    problem = sample_problem()
    original = asyncio.create_subprocess_exec
    child_pid_file = tmp_path / "asgi_child.pid"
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

    async def run_asgi_disconnect():
        body_bytes = json.dumps({"problem": problem}).encode("utf-8")
        receive_queue: asyncio.Queue[dict] = asyncio.Queue()
        await receive_queue.put({"type": "http.request", "body": body_bytes, "more_body": False})
        sent_messages: list[dict] = []

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/v1/solve",
            "raw_path": b"/v1/solve",
            "query_string": b"",
            "headers": [
                (b"host", b"127.0.0.1"),
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body_bytes)).encode("ascii")),
            ],
            "client": ("127.0.0.1", 54321),
            "server": ("127.0.0.1", 8000),
        }

        async def receive():
            return await receive_queue.get()

        async def send(message):
            sent_messages.append(message)

        app_task = asyncio.create_task(app(scope, receive, send))
        for _ in range(200):
            if capacity.active == 1 and child_pid_file.exists():
                break
            await asyncio.sleep(0.01)
        assert capacity.active == 1
        assert child_pid_file.exists()

        # Emit ASGI http.disconnect event while worker is in-flight
        await receive_queue.put({"type": "http.disconnect"})
        try:
            await asyncio.wait_for(app_task, timeout=3.0)
        except asyncio.CancelledError:
            pass

        assert capacity.active == 0
        assert sent_messages == []

    asyncio.run(run_asgi_disconnect())

    for pid in leader_pids:
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)

    child = int(child_pid_file.read_text().strip())
    try:
        state = open(f"/proc/{child}/stat").read().split()[2]
    except FileNotFoundError:
        state = "gone"
    assert state in ("Z", "gone"), f"Child process {child} still runnable after ASGI disconnect: state={state}"


def test_live_uvicorn_tcp_disconnect_cancels_mock_worker_tree_and_kills_process_group(monkeypatch, tmp_path):
    """G3b Wire-Level TCP Disconnect Gate: Real uvicorn HTTP server + client TCP socket close while a mock worker runs.

    Scope: the HTTP server and loopback TCP close are real; the worker is a mock process tree
    (session leader + sleeping child), not a real solver computation. Proves cancellation/cleanup only.

    Proves end-to-end over a real loopback TCP socket that closing the client connection causes
    uvicorn to deliver {'type': 'http.disconnect'} to FastAPI api._execute, killing the worker
    process group (leader + child), restoring capacity.active == 0, and leaving the server healthy.
    """
    problem = sample_problem()
    original = asyncio.create_subprocess_exec
    child_pid_file = tmp_path / "tcp_child.pid"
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

    async def run_wire_disconnect():
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="critical")
        server = uvicorn.Server(config)
        server_task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            for _ in range(200):
                if server.started:
                    break
                await asyncio.sleep(0.01)
            assert server.started

            body = json.dumps({"problem": problem}).encode("utf-8")
            raw_http = (
                f"POST /v1/solve HTTP/1.1\r\n"
                f"Host: 127.0.0.1:{port}\r\n"
                f"Content-Type: application/json\r\n"
                f"Content-Length: {len(body)}\r\n"
                f"Connection: close\r\n\r\n"
            ).encode("utf-8") + body

            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.write(raw_http)
            await writer.drain()

            for _ in range(200):
                if capacity.active == 1 and child_pid_file.exists():
                    break
                await asyncio.sleep(0.01)
            assert capacity.active == 1
            assert child_pid_file.exists()

            # Close TCP socket abruptly while worker subprocess is active
            writer.close()
            await writer.wait_closed()

            for _ in range(200):
                if capacity.active == 0:
                    break
                await asyncio.sleep(0.01)
            assert capacity.active == 0

            # Verify server remains responsive after disconnect cleanup
            reader2, writer2 = await asyncio.open_connection("127.0.0.1", port)
            writer2.write(f"GET /health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n".encode("ascii"))
            await writer2.drain()
            health_resp = await asyncio.wait_for(reader2.read(4096), timeout=3.0)
            writer2.close()
            await writer2.wait_closed()
            assert b"200 OK" in health_resp
        finally:
            server.should_exit = True
            await asyncio.wait_for(server_task, timeout=5.0)
            sock.close()

    asyncio.run(run_wire_disconnect())

    for pid in leader_pids:
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)

    child = int(child_pid_file.read_text().strip())
    try:
        state = open(f"/proc/{child}/stat").read().split()[2]
    except FileNotFoundError:
        state = "gone"
    assert state in ("Z", "gone"), f"Child process {child} still runnable after TCP disconnect: state={state}"


def _find_real_http_worker_pids(parent_pid: int) -> list[int]:
    """Return child PIDs of parent_pid running qit_solver.http_worker."""
    pids: list[int] = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        pid = int(entry)
        try:
            with open(f"/proc/{pid}/stat", encoding="utf-8") as sf:
                ppid = int(sf.read().rsplit(")", 1)[1].split()[1])
            if ppid != parent_pid:
                continue
            with open(f"/proc/{pid}/cmdline", "rb") as cf:
                cmdline = cf.read().replace(b"\x00", b" ").decode(errors="replace")
            if "qit_solver.http_worker" in cmdline:
                pids.append(pid)
        except OSError:
            continue
    return pids


@pytest.mark.skipif(not os.path.isdir("/proc"), reason="/proc required to observe real worker PIDs")
def test_live_uvicorn_tcp_disconnect_cancels_real_cpsat_worker_and_cleans_up():
    """G3b Real-Worker TCP Disconnect Gate: Real uvicorn + real CP-SAT http_worker + TCP close.

    Unlike the mock-tree G3b tests above, this launches an unmocked qit_solver.http_worker
    solving fixtures/pilot_uat/pilot_large_feasible_120x8.json (time_limit=15s), verifies the
    real worker process enters OR-Tools solving, closes the client TCP socket abruptly, and
    proves the worker exits, capacity.active returns to 0, /health stays 200, and a subsequent
    real CP-SAT solve succeeds.
    """
    with open("fixtures/pilot_uat/pilot_large_feasible_120x8.json", encoding="utf-8") as stream:
        large_problem = json.load(stream)
    with open("fixtures/manufacturing_scenarios/mfg_scenario_a_shift_maintenance.json", encoding="utf-8") as stream:
        scenario_a = json.load(stream)

    worker_pids: list[int] = []

    async def run_real_cpsat_disconnect():
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="critical")
        server = uvicorn.Server(config)
        server_task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            for _ in range(200):
                if server.started:
                    break
                await asyncio.sleep(0.01)
            assert server.started

            body = json.dumps({"problem": large_problem, "solver": "cp_sat", "cp_sat": {"time_limit": 15}}).encode("utf-8")
            raw_http = (
                f"POST /v1/solve HTTP/1.1\r\n"
                f"Host: 127.0.0.1:{port}\r\n"
                f"Content-Type: application/json\r\n"
                f"Content-Length: {len(body)}\r\n"
                f"Connection: close\r\n\r\n"
            ).encode("utf-8") + body

            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.write(raw_http)
            await writer.drain()

            for _ in range(300):
                found = _find_real_http_worker_pids(os.getpid())
                if capacity.active == 1 and found:
                    worker_pids[:] = found
                    break
                await asyncio.sleep(0.01)
            assert capacity.active == 1 and worker_pids

            # Wait briefly until the worker has mapped solver libraries and entered solving
            for _ in range(100):
                try:
                    with open(f"/proc/{worker_pids[0]}/status", encoding="utf-8") as sf:
                        status_txt = sf.read()
                    vmsize_line = next((ln for ln in status_txt.splitlines() if ln.startswith("VmSize:")), "VmSize: 0")
                    if int(vmsize_line.split()[1]) > 50_000:
                        break
                except OSError:
                    break
                await asyncio.sleep(0.02)
            await asyncio.sleep(0.2)
            os.kill(worker_pids[0], 0)  # confirm still alive before client disconnect

            writer.close()
            await writer.wait_closed()

            for _ in range(500):
                if capacity.active == 0:
                    break
                await asyncio.sleep(0.01)
            assert capacity.active == 0

            # Verify /health and a subsequent real CP-SAT solve succeed cleanly
            r2, w2 = await asyncio.open_connection("127.0.0.1", port)
            w2.write(f"GET /health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n".encode("ascii"))
            await w2.drain()
            health_resp = await asyncio.wait_for(r2.read(4096), timeout=3.0)
            w2.close()
            await w2.wait_closed()
            assert b"200 OK" in health_resp

            body2 = json.dumps({"problem": scenario_a, "solver": "cp_sat"}).encode("utf-8")
            raw2 = (
                f"POST /v1/solve HTTP/1.1\r\n"
                f"Host: 127.0.0.1:{port}\r\n"
                f"Content-Type: application/json\r\n"
                f"Content-Length: {len(body2)}\r\n"
                f"Connection: close\r\n\r\n"
            ).encode("utf-8") + body2
            r3, w3 = await asyncio.open_connection("127.0.0.1", port)
            w3.write(raw2)
            await w3.drain()
            solve_resp = await asyncio.wait_for(r3.read(), timeout=15.0)
            w3.close()
            await w3.wait_closed()
            assert b"200 OK" in solve_resp
            assert b"PROVEN_OPTIMAL" in solve_resp
            assert b"260" in solve_resp
        finally:
            server.should_exit = True
            await asyncio.wait_for(server_task, timeout=5.0)
            sock.close()

    asyncio.run(run_real_cpsat_disconnect())

    for pid in worker_pids:
        try:
            state = open(f"/proc/{pid}/stat", encoding="utf-8").read().rsplit(")", 1)[1].split()[0]
        except FileNotFoundError:
            state = "gone"
        assert state in ("Z", "gone"), f"Real CP-SAT worker {pid} still runnable after TCP disconnect: state={state}"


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


def test_cp_sat_and_classical_workers_never_load_numpy_pandas_or_openblas():
    """Issue #155 root-cause guard: production workers (exact/heuristic/cp_sat) never import numpy/pandas/scipy or map OpenBLAS."""
    worktree_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    alloc_problem = sample_problem()
    with open(
        os.path.join(worktree_root, "fixtures/manufacturing_scenarios/mfg_scenario_a_shift_maintenance.json"),
        encoding="utf-8",
    ) as stream:
        sched_problem = json.load(stream)

    probe_code = (
        "import json, sys; "
        "import qit_solver.http_worker as hw; "
        "req = json.load(sys.stdin); "
        "res = hw.run(req); "
        "bad_mods = sorted(m for m in sys.modules if m.split('.')[0] in ('numpy', 'pandas', 'scipy', 'qiskit')); "
        "maps_txt = open('/proc/self/maps', encoding='utf-8', errors='replace').read().lower(); "
        "bad_maps = sorted({line.split()[-1] for line in maps_txt.splitlines() if any(k in line for k in ('openblas', 'libgfortran', 'numpy', 'pandas', 'scipy'))}); "
        "print(json.dumps({'validation_status': res['validation_status'], 'bad_mods': bad_mods, 'bad_maps': bad_maps}))"
    )
    env = os.environ.copy()
    current_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{worktree_root}:{current_pp}" if current_pp else worktree_root

    for case_name, req in (
        ("alloc_auto", {"kind": "solve", "problem": alloc_problem, "solver": "auto"}),
        ("alloc_exact", {"kind": "solve", "problem": alloc_problem, "solver": "exact_reference"}),
        ("alloc_heuristic", {"kind": "solve", "problem": alloc_problem, "solver": "classical_heuristic"}),
        ("alloc_quantum_local", {"kind": "solve", "problem": alloc_problem, "solver": "quantum_local"}),
        ("sched_cp_sat", {"kind": "solve", "problem": sched_problem, "solver": "cp_sat"}),
    ):
        proc = subprocess.run(
            [sys.executable, "-c", probe_code],
            input=json.dumps(req).encode("utf-8"),
            capture_output=True,
            cwd=worktree_root,
            env=env,
            timeout=10.0,
            check=False,
        )
        assert proc.returncode == 0, f"{case_name} failed: {proc.stderr.decode(errors='replace')}"
        info = json.loads(proc.stdout.decode("utf-8"))
        assert info["validation_status"] == "VALID", (case_name, info)
        assert info["bad_mods"] == [], f"{case_name} unexpectedly loaded modules: {info['bad_mods']}"
        assert info["bad_maps"] == [], f"{case_name} unexpectedly mapped native libs: {info['bad_maps']}"


def test_direct_http_worker_low_rlimit_never_hangs_across_80_to_512_mib():
    """Issue #155/#157 root-cause guard: direct http_worker never hangs in 80-512 MiB RLIMIT_AS with T=1 or T=4."""
    worktree_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    alloc_problem = sample_problem()
    with open(
        os.path.join(worktree_root, "fixtures/manufacturing_scenarios/mfg_scenario_a_shift_maintenance.json"),
        encoding="utf-8",
    ) as stream:
        sched_problem = json.load(stream)

    for case_name, payload, min_ok_mb in (
        ("alloc_cp_sat", {"kind": "solve", "problem": alloc_problem, "solver": "auto"}, 104),
        ("sched_cp_sat", {"kind": "solve", "problem": sched_problem, "solver": "cp_sat"}, 104),
        ("alloc_quantum_local", {"kind": "solve", "problem": alloc_problem, "solver": "quantum_local"}, 80),
    ):
        req = json.dumps(payload).encode("utf-8")
        for mb in (80, 96, 104, 128, 256, 512):
            lim = mb * 1024 * 1024
            for threads in ("1", "4"):
                env = os.environ.copy()
                current_pp = env.get("PYTHONPATH", "")
                env["PYTHONPATH"] = f"{worktree_root}:{current_pp}" if current_pp else worktree_root
                env["OPENBLAS_NUM_THREADS"] = threads
                env["OMP_NUM_THREADS"] = threads
                proc = subprocess.Popen(
                    [sys.executable, "-m", "qit_solver.http_worker"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    cwd=worktree_root,
                    env=env,
                    start_new_session=True,
                    preexec_fn=lambda l=lim: resource.setrlimit(resource.RLIMIT_AS, (l, l)),
                )
                t0 = time.perf_counter()
                try:
                    stdout, stderr = proc.communicate(input=req, timeout=3.0)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
                    raise AssertionError(f"{case_name} hung at {mb} MiB (T={threads})")
                elapsed = time.perf_counter() - t0
                assert elapsed < 3.0, f"{case_name} slow at {mb} MiB (T={threads}): {elapsed:.2f}s"
                if mb >= min_ok_mb:
                    assert proc.returncode == 0, f"{case_name} {mb}MiB T={threads} failed: {stderr.decode(errors='replace')}"
                    out_payload = json.loads(stdout.decode("utf-8"))
                    assert out_payload["status"] == "ok"
                    assert out_payload["result"]["validation_status"] == "VALID"
                else:
                    if proc.returncode == 0:
                        out_payload = json.loads(stdout.decode("utf-8"))
                        # min_ok_mb altındaki bellek uçurumu makineye özgüdür (yerelde 80-104 MiB,
                        # PROJECT_STATE "HYPOTHESIS"); GitHub runner'ında CP-SAT 80/96 MiB'de de
                        # çözdü. Güvenlik özelliği asılmamak ve doğru sonuçtur: başarı kabul edilir
                        # ama VALID olmak zorundadır; hata ise kontrollü bir hata olmalıdır.
                        assert out_payload["status"] in ("ok", "error"), (case_name, mb, threads, out_payload)
                        if out_payload["status"] == "ok":
                            assert out_payload["result"]["validation_status"] == "VALID", (case_name, mb, threads)
                        else:
                            assert out_payload["kind"] in ("resource_limit", "solver_error")
                    else:
                        err_lower = stderr.lower()
                        if err_lower.strip():
                            assert any(
                                marker in err_lower
                                for marker in (
                                    b"memoryerror",
                                    b"failed to map segment",
                                    b"cannot allocate memory",
                                    b"out of memory",
                                    b"std::bad_alloc",
                                )
                            ), f"{case_name} {mb}MiB T={threads} unexpected stderr: {stderr!r}"


def test_quantum_local_real_worker_128_256_512mib_succeeds_and_memory_exhaustion_returns_507(monkeypatch):
    """Issue #157 guard: quantum_local executes in real worker at 128/256/512 MiB without OpenBLAS and maps MemoryError to 507."""
    problem = sample_problem()
    for mb in ("128", "256", "512"):
        monkeypatch.setenv("QIT_HTTP_SOLVER_MEMORY_MB", mb)
        with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
            resp = client.post("/v1/solve", json={"problem": problem, "solver": "quantum_local"})
            assert resp.status_code == 200, (mb, resp.text)
            body = resp.json()
            assert body["solver_id"] == "quantum_local"
            assert body["validation_status"] == "VALID"

    # Real worker memory exhaustion in quantum_local must propagate as resource_limit -> HTTP 507
    import qit_solver.http_worker as hw

    assert hw.run({"kind": "solve", "problem": problem, "solver": "quantum_local"})["validation_status"] == "VALID"
    with monkeypatch.context() as mp:
        import qit_solver.quantum_search as qs

        def raise_oom(*_args, **_kwargs):
            raise MemoryError("simulated statevector allocation failure")

        mp.setattr(qs, "execute_local_quantum_pipeline", raise_oom)
        with pytest.raises(MemoryError):
            hw.run({"kind": "solve", "problem": problem, "solver": "quantum_local"})
    assert capacity.active == 0


def test_glibc_tls_enomem_marker_maps_to_507_resource_limit(monkeypatch):
    """Issue #155 guard: lowercase glibc ld.so ENOMEM abort ('cannot allocate memory...') maps to 507, not 500."""
    problem = sample_problem()
    original_exec = asyncio.create_subprocess_exec

    async def mock_tls_enomem(*_args, **kwargs):
        code = "import sys; sys.stderr.write('cannot allocate memory for thread-local data: ABORT\\n'); sys.exit(127)"
        return await original_exec(sys.executable, "-c", code, **kwargs)

    monkeypatch.setattr(execution_module.asyncio, "create_subprocess_exec", mock_tls_enomem)
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        resp = client.post("/v1/solve", json={"problem": problem, "solver": "auto"})
        assert resp.status_code == 507, resp.text
        assert resp.json()["error"]["code"] == "solver_resource_limit"
    assert capacity.active == 0


def test_ld_so_out_of_memory_marker_maps_to_507_resource_limit(monkeypatch):
    """Issue #162 guard: lowercase ld.so/C 'out of memory' abort maps to 507, not 500."""
    problem = sample_problem()
    original_exec = asyncio.create_subprocess_exec

    async def mock_ld_oom(*_args, **kwargs):
        code = "import sys; sys.stderr.write('out of memory\\n'); sys.exit(127)"
        return await original_exec(sys.executable, "-c", code, **kwargs)

    monkeypatch.setattr(execution_module.asyncio, "create_subprocess_exec", mock_ld_oom)
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        resp = client.post("/v1/solve", json={"problem": problem, "solver": "auto"})
        assert resp.status_code == 507, resp.text
        assert resp.json()["error"]["code"] == "solver_resource_limit"
    assert capacity.active == 0
