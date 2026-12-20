"""#381 / threat model T-10: worker subprocesses must not inherit service secrets."""
from __future__ import annotations

import asyncio
import subprocess
import sys

import pytest

from qit_solver import http_execution
from qit_solver.business import p2a_ingestion, production_v2_execution
from qit_solver.subprocess_env import child_environment

FAKE_KEY = "sk-test-not-a-real-key"


def test_allowlist_keeps_runtime_and_qit_settings_but_drops_secrets():
    source = {
        "PATH": "/usr/bin", "HOME": "/home/qit", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8",
        "PYTHONPATH": "/opt/qit", "QIT_HTTP_SOLVER_MEMORY_MB": "512", "QIT_TASK20_MARKERS": "/tmp/m",
        "ANTHROPIC_API_KEY": FAKE_KEY, "GH_TOKEN": "x", "AWS_SECRET_ACCESS_KEY": "x",
        "QIT_SESSION_KEY": "x", "QIT_API_TOKEN": "x", "QIT_ADMIN_PASSWORD": "x", "LD_PRELOAD": "/evil.so",
    }
    env = child_environment({"OMP_NUM_THREADS": "1"}, source=source)
    assert env == {
        "PATH": "/usr/bin", "HOME": "/home/qit", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8",
        "PYTHONPATH": "/opt/qit", "QIT_HTTP_SOLVER_MEMORY_MB": "512", "QIT_TASK20_MARKERS": "/tmp/m",
        "OMP_NUM_THREADS": "1",
    }


def test_real_child_process_does_not_see_anthropic_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_KEY)
    out = subprocess.run([sys.executable, "-c", "import os; print(os.environ.get('ANTHROPIC_API_KEY', 'ABSENT'))"],
                         env=child_environment(), capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "ABSENT"


class _Captured(Exception):
    pass


@pytest.fixture
def captured_env(monkeypatch):
    seen: list[dict] = []

    async def fake_exec(*args, env=None, **kwargs):
        seen.append(dict(env))
        raise _Captured

    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_KEY)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    return seen


def _run(coro):
    try:
        asyncio.run(coro)
    except Exception:
        pass


@pytest.mark.skipif(sys.platform != "linux", reason="HTTP solver execution is Linux-only")
def test_http_solver_worker_env_has_no_anthropic_key(captured_env):
    _run(http_execution.execute("solve", {}))
    assert len(captured_env) == 1
    env = captured_env[0]
    assert "ANTHROPIC_API_KEY" not in env
    assert env["OPENBLAS_NUM_THREADS"] == "1" and env["MALLOC_ARENA_MAX"] == "2"
    assert env["PYTHONPATH"]


def test_production_v2_import_worker_env_has_no_anthropic_key(captured_env):
    _run(production_v2_execution.import_isolated({"jobs": ("jobs.csv", b"a,b\n")}))
    assert len(captured_env) == 1
    assert "ANTHROPIC_API_KEY" not in captured_env[0]
    assert captured_env[0]["OPENBLAS_NUM_THREADS"] == "1"


def test_p2a_ingestion_worker_env_has_no_anthropic_key(captured_env):
    _run(p2a_ingestion.ingest_p2a_isolated({"jobs": ("jobs.csv", b"a,b\n")}))
    assert len(captured_env) == 1
    assert "ANTHROPIC_API_KEY" not in captured_env[0]
    assert captured_env[0]["OMP_NUM_THREADS"] == "1"
