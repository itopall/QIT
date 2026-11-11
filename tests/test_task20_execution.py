"""Real process and HTTP acceptance for bounded solver execution."""
import asyncio
import json
import os
import signal
import sys
import time

from fastapi.testclient import TestClient
import pytest

from qit_solver.api import app
from qit_solver.http_execution import ExecutionFailure, capacity, execute
from qit_solver.http_worker import _verify
from qit_solver.model import parse_problem_dict
from qit_solver.service import solve
from qit_solver.exceptions import SolutionValidationError


def problem():
    with open("examples/resource_allocation_sample.json") as stream:
        return json.load(stream)


def test_http_success_paths_and_turkish_resource_error(monkeypatch):
    raw = problem()
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        for solver in ("exact_reference", "classical_heuristic", "compare"):
            response = client.post("/v1/solve", json={"problem": raw, "solver": solver})
            assert response.status_code == 200, response.text
            assert response.json()["validation_status"] == "VALID"
        for path in ("/v1/decision/solve", "/v1/decision/compare"):
            response = client.post(path, json={"problem": raw})
            assert response.status_code == 200, response.text
        response = client.post("/v1/decision/scenario", json={"problem": raw,
                               "operation": {"type": "capacity", "resource": raw["resources"][0], "capacity": 1}})
        assert response.status_code == 200, response.text
        monkeypatch.setenv("QIT_HTTP_SOLVER_MEMORY_MB", "128")
        # Classical/CP-SAT solves now run without OpenBLAS/NumPy/Pandas (~99 MiB virtual
        # address footprint), so 128 MiB RLIMIT_AS completes cleanly with 200 VALID.
        response_128 = client.post("/v1/solve", json={"problem": raw})
        assert response_128.status_code == 200, response_128.text
        assert response_128.json()["validation_status"] == "VALID"
        # Experimental quantum_local still requires Qiskit/SciPy/OpenBLAS (>128 MiB) and
        # therefore fails closed deterministically with HTTP 507 solver_resource_limit.
        response = client.post("/v1/solve", json={"problem": raw, "solver": "quantum_local"})
        assert response.status_code == 507, response.text
        assert response.json()["error"]["code"] == "solver_resource_limit"
        assert "bellek" in response.json()["error"]["message"]
        monkeypatch.delenv("QIT_HTTP_SOLVER_MEMORY_MB")
        assert client.post("/v1/solve", json={"problem": raw}).status_code == 200


def test_deterministic_proven_memory_limit_returns_507(monkeypatch):
    """Deterministic verification that proven memory exhaustion yields HTTP 507 with Turkish message."""
    raw = problem()
    import qit_solver.http_execution as execution
    original = asyncio.create_subprocess_exec

    async def worker_mem_err(*_args, **kwargs):
        code = "import sys; sys.stderr.write('MemoryError\\n'); sys.exit(1)"
        return await original(sys.executable, "-c", code, **kwargs)

    monkeypatch.setattr(execution.asyncio, "create_subprocess_exec", worker_mem_err)
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        response = client.post("/v1/solve", json={"problem": raw})
        assert response.status_code == 507
        assert response.json()["error"]["code"] == "solver_resource_limit"
        assert "bellek" in response.json()["error"]["message"]
        assert response.json()["error"]["details"]["status"] == "RESOURCE_LIMIT"


def test_deterministic_unexplained_crash_returns_500(monkeypatch):
    """Deterministic verification that unproven/unexplained crash fails closed to HTTP 500."""
    raw = problem()
    import qit_solver.http_execution as execution
    original = asyncio.create_subprocess_exec

    async def worker_crash(*_args, **kwargs):
        code = "import sys; sys.stderr.write('RuntimeError: internal crash\\n'); sys.exit(1)"
        return await original(sys.executable, "-c", code, **kwargs)

    monkeypatch.setattr(execution.asyncio, "create_subprocess_exec", worker_crash)
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        response = client.post("/v1/solve", json={"problem": raw})
        assert response.status_code == 500
        assert response.json()["error"]["code"] == "solver_execution_failed"
        assert response.json()["error"]["details"]["status"] == "SOLVER_ERROR"


def test_real_timeout_group_cleanup_capacity_cancel_and_event_loop(monkeypatch, tmp_path):
    import qit_solver.http_execution as execution
    original = asyncio.create_subprocess_exec
    child_pid = tmp_path / "child.pid"
    leader_pids = []
    script = ("import os,subprocess,sys,time; "
              "p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(20)']); "
              "open(sys.argv[1],'w').write(str(p.pid)); time.sleep(20)")

    async def launch(*_args, **kwargs):
        process = await original(sys.executable, "-c", script, str(child_pid), **kwargs)
        leader_pids.append(process.pid)
        return process

    monkeypatch.setattr(execution.asyncio, "create_subprocess_exec", launch)
    monkeypatch.setenv("QIT_HTTP_SOLVER_TIMEOUT_SECONDS", "0.5")
    monkeypatch.setenv("QIT_HTTP_SOLVER_MAX_ACTIVE", "2")

    async def exercise():
        first = asyncio.create_task(execute("solve", problem()))
        second = asyncio.create_task(execute("solve", problem()))
        for _ in range(100):
            if capacity.active == 2 and child_pid.exists():
                break
            await asyncio.sleep(0.005)
        assert capacity.active == 2
        assert (await asyncio.wait_for(asyncio.sleep(0.01), 0.1)) is None
        try:
            await execute("solve", problem())
        except ExecutionFailure as exc:
            assert exc.kind == "busy"
        else:
            assert False, "third process was admitted"
        second.cancel()
        try:
            await second
        except asyncio.CancelledError:
            pass
        try:
            await first
        except ExecutionFailure as exc:
            assert exc.kind == "timeout"
        else:
            assert False, "worker did not time out"
        assert capacity.active == 0
        try:
            await execute("solve", problem())
        except ExecutionFailure as exc:
            assert exc.kind == "timeout"  # a later request starts and gets its own budget
        assert capacity.active == 0

    asyncio.run(exercise())
    for pid in leader_pids:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            continue
        assert False, f"worker {pid} survived"
    # A killed group may leave a briefly unreaped zombie in the container; it
    # must never remain runnable.
    child = int(child_pid.read_text())
    try:
        state = open(f"/proc/{child}/stat").read().split()[2]
    except FileNotFoundError:
        state = "gone"
    assert state in ("Z", "gone")


def test_real_crash_is_safe_and_releases_slot(monkeypatch):
    import qit_solver.http_execution as execution
    original = asyncio.create_subprocess_exec

    async def crash(*_args, **kwargs):
        return await original(sys.executable, "-c", "import os;os._exit(7)", **kwargs)

    monkeypatch.setattr(execution.asyncio, "create_subprocess_exec", crash)

    async def exercise():
        try:
            await execute("solve", problem())
        except ExecutionFailure as exc:
            assert exc.kind == "crash"
        assert capacity.active == 0

    asyncio.run(exercise())


@pytest.mark.parametrize("exit_signal", [signal.SIGKILL, signal.SIGSEGV])
def test_unexplained_signal_is_not_a_memory_limit(monkeypatch, exit_signal):
    import qit_solver.http_execution as execution
    original = asyncio.create_subprocess_exec

    async def signaled(*_args, **kwargs):
        code = ("import os,resource,signal; "
                "resource.setrlimit(resource.RLIMIT_CORE,(0,0)); "
                f"os.kill(os.getpid(),{int(exit_signal)})")
        return await original(sys.executable, "-c", code, **kwargs)

    monkeypatch.setattr(execution.asyncio, "create_subprocess_exec", signaled)

    async def exercise():
        with pytest.raises(ExecutionFailure) as failure:
            await execute("solve", problem())
        assert failure.value.kind == "crash"
        assert capacity.active == 0

    asyncio.run(exercise())


@pytest.mark.parametrize("stderr_msg,expected_kind", [
    ("OSError: [Errno 12] Cannot allocate memory", "resource_limit"),
    ("terminate called after throwing an instance of 'std::bad_alloc'", "resource_limit"),
    ("RuntimeError: unexpected internal failure", "crash"),
    ("OSError: [Errno 2] No such file or directory", "crash"),
])
def test_explicit_memory_exhaustion_vs_non_memory_stderr_classification(monkeypatch, stderr_msg, expected_kind):
    import qit_solver.http_execution as execution
    original = asyncio.create_subprocess_exec

    async def worker_stderr(*_args, **kwargs):
        code = f"import sys; sys.stderr.write({stderr_msg!r} + '\\n'); sys.exit(1)"
        return await original(sys.executable, "-c", code, **kwargs)

    monkeypatch.setattr(execution.asyncio, "create_subprocess_exec", worker_stderr)

    async def exercise():
        with pytest.raises(ExecutionFailure) as failure:
            await execute("solve", problem())
        assert failure.value.kind == expected_kind
        assert capacity.active == 0

    asyncio.run(exercise())


def test_independent_validator_rejects_corrupt_result():
    canonical = parse_problem_dict(problem())
    data = solve(canonical, solver_id="exact_reference").to_dict()
    data["objective_value"] += 1
    with pytest.raises(SolutionValidationError):
        _verify(canonical, data)


def test_http_solver_error_contract(monkeypatch):
    import qit_solver.api as api
    failure = ["timeout"]

    async def fail(kind, problem, **kwargs):
        raise ExecutionFailure(failure[0])

    monkeypatch.setattr(api, "execute", fail)
    expected = {
        "timeout": (504, "solver_timeout", "süre"),
        "busy": (503, "solver_busy", "kapasitesi"),
        "resource_limit": (507, "solver_resource_limit", "bellek"),
        "validation_failed": (422, "solver_validation_failed", "doğrulamadan"),
        "crash": (500, "solver_execution_failed", "tamamlanamadı"),
    }
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        for failure[0], (status, code, word) in expected.items():
            response = client.post("/v1/solve", json={"problem": problem()})
            assert response.status_code == status
            error = response.json()["error"]
            assert error["code"] == code and word in error["message"]
            assert error["details"].get("status") == {
                "timeout": "TIMEOUT", "resource_limit": "RESOURCE_LIMIT",
                "validation_failed": "VALIDATION_FAILED", "crash": "SOLVER_ERROR"}.get(failure[0])
            assert "Traceback" not in response.text and "/home/" not in response.text
