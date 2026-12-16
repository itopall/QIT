"""#489 (K4 S9): HTTP çözücü çocuğunun VmHWM değeri yanıtta ve solve olayında.

Kapsam: çocuğun ``/proc/self/status`` okuması, gerçek alt süreçle ``/v1/solve`` yanıtında
``metadata.child_vmhwm_kib`` ve aynı değerin olay satırında bulunması, ``scripts/run_k4_load.py``
``_summarize_body`` ile uçtan uca okuma, hata zarfında değerin korunması, zaman aşımında ``null``,
``decision_*`` yanıt gövdesinin değişmemesi ve eski (alansız) zarfla uyumluluk.
"""
from __future__ import annotations

import asyncio
import json
import logging
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import scripts.run_k4_load as rk
from qit_solver import api, observability
from qit_solver.http_execution import ExecutionConfig, ExecutionFailure, capacity, child_vmhwm_from_payload, execute
from qit_solver.http_worker import _read_vmhwm_kib

ROOT = Path(__file__).resolve().parents[1]
ALLOCATION = json.loads((ROOT / "examples/resource_allocation_sample.json").read_text())

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="HTTP çözücü yürütmesi yalnız Linux'ta")


class _Events(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines: list[str] = []

    def emit(self, record):
        self.lines.append(record.getMessage())

    def solves(self) -> list[dict]:
        return [r for r in map(json.loads, self.lines) if r["event"] == "solve"]


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setenv("QIT_IDENTITY_MODE", "off")
    for key in ("QIT_HTTP_SOLVER_TIMEOUT_SECONDS", "QIT_HTTP_SOLVER_MAX_TIMEOUT_SECONDS", "QIT_HTTP_SOLVER_MEMORY_MB"):
        monkeypatch.delenv(key, raising=False)
    yield
    assert capacity.active == 0


@pytest.fixture
def events():
    handler = _Events()
    observability._event_logger.addHandler(handler)
    yield handler
    observability._event_logger.removeHandler(handler)


@pytest.fixture
def client():
    return TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False)


def _memory_limit_kib() -> int:
    return ExecutionConfig.from_environment().memory_mb * 1024


# ------------------------------------------------------------------------------
# Çocuk tarafı okuma
# ------------------------------------------------------------------------------

def test_read_vmhwm_kib_parses_status_file(tmp_path):
    status = tmp_path / "status"
    status.write_text("Name:\tpython3\nVmPeak:\t  300000 kB\nVmHWM:\t   81234 kB\nVmRSS:\t   80000 kB\n")
    assert _read_vmhwm_kib(str(status)) == 81234


@pytest.mark.parametrize("text", ["Name:\tpython3\n", "VmHWM:\t abc kB\n", "VmHWM:\n", "VmHWM:\t 0 kB\n"])
def test_read_vmhwm_kib_returns_none_when_unreadable(tmp_path, text):
    status = tmp_path / "status"
    status.write_text(text)
    assert _read_vmhwm_kib(str(status)) is None
    assert _read_vmhwm_kib(str(tmp_path / "missing")) is None


def test_read_vmhwm_kib_swallows_memory_error(monkeypatch):
    import builtins

    def no_memory(*_args, **_kwargs):
        raise MemoryError

    monkeypatch.setattr(builtins, "open", no_memory)
    assert _read_vmhwm_kib() is None


def test_read_vmhwm_kib_reads_own_process():
    value = _read_vmhwm_kib()
    assert type(value) is int and value > 0


@pytest.mark.parametrize("payload, expected", [
    ({"status": "ok", "result": {}, "child_vmhwm_kib": 90000}, 90000),
    ({"status": "ok", "result": {}}, None),  # eski çocuk zarfı: alan yok
    ({"status": "ok", "result": {}, "child_vmhwm_kib": None}, None),
    ({"status": "ok", "result": {}, "child_vmhwm_kib": True}, None),
    ({"status": "ok", "result": {}, "child_vmhwm_kib": -5}, None),
    ({"status": "ok", "result": {}, "child_vmhwm_kib": 1.5}, None),
])
def test_child_vmhwm_from_payload_accepts_only_positive_int(payload, expected):
    assert child_vmhwm_from_payload(payload) == expected


def test_worker_envelope_carries_vmhwm_outside_result():
    """Gerçek çocuk: zarfta ``child_vmhwm_kib`` var; sonuç gövdesine çocuk tarafında eklenmez."""
    request = {"kind": "solve", "problem": ALLOCATION, "solver": "auto", "evidence": False}
    done = subprocess.run([sys.executable, "-m", "qit_solver.http_worker"], input=json.dumps(request),
                          capture_output=True, text=True, cwd=ROOT, timeout=60, check=True)
    envelope = json.loads(done.stdout)
    assert envelope["status"] == "ok"
    assert type(envelope["child_vmhwm_kib"]) is int and envelope["child_vmhwm_kib"] > 0
    assert "child_vmhwm_kib" not in (envelope["result"].get("metadata") or {})


# ------------------------------------------------------------------------------
# Gerçek alt süreçle HTTP yolu
# ------------------------------------------------------------------------------

def test_real_solve_response_and_event_carry_child_vmhwm(client, events):
    response = client.post("/v1/solve", json={"problem": ALLOCATION})
    assert response.status_code == 200, response.text
    value = response.json()["metadata"]["child_vmhwm_kib"]
    # RLIMIT_AS (sanal adres) tavanının altında kalan, sıfırdan büyük bir yerleşik bellek tepesi.
    assert type(value) is int and 0 < value < _memory_limit_kib()
    record = events.solves()[0]
    assert record["outcome"] == "ok" and record["child_vmhwm_kib"] == value

    # Uçtan uca: yük istemcisinin ayrıştırıcısı aynı gövdeden aynı değeri okur.
    summary = rk._summarize_body(response.content)
    assert summary["child_vmhwm_kib"] == value
    assert summary["result_status"] == "VALID" and summary["error_code"] is None


def test_real_solve_intake_response_carries_child_vmhwm(client):
    response = client.post("/v1/solve-intake", json={"problem": ALLOCATION})
    assert response.status_code == 200, response.text
    value = response.json()["metadata"]["child_vmhwm_kib"]
    assert type(value) is int and value > 0
    assert rk._summarize_body(response.content)["child_vmhwm_kib"] == value


def test_decision_response_body_unchanged_but_event_has_vmhwm(client, events):
    response = client.post("/v1/decision/solve", json={"problem": ALLOCATION})
    assert response.status_code == 200, response.text
    body = response.json()
    assert "metadata" not in body or "child_vmhwm_kib" not in body["metadata"]
    record = events.solves()[0]
    assert record["kind"] == "decision_solve"
    assert type(record["child_vmhwm_kib"]) is int and record["child_vmhwm_kib"] > 0


def test_timeout_leaves_child_vmhwm_null(monkeypatch, client, events):
    # Çocuk içe aktarma bitmeden öldürülür: değer bildirilmez.
    monkeypatch.setenv("QIT_HTTP_SOLVER_TIMEOUT_SECONDS", "0.05")
    response = client.post("/v1/solve", json={"problem": ALLOCATION})
    assert response.status_code == 504, response.text
    record = events.solves()[0]
    assert record["outcome"] == "timeout" and record["child_vmhwm_kib"] is None
    assert rk._summarize_body(response.content)["child_vmhwm_kib"] is None


def test_error_envelope_keeps_vmhwm_in_report():
    """Çocuk hata zarfı döndürdüğünde (çökme değil) değer olay için korunur."""
    report: dict = {}
    with pytest.raises(ExecutionFailure) as failure:
        asyncio.run(execute("solve", {"problem_type": "not_a_type"}, report=report))
    assert failure.value.kind == "invalid_problem"
    assert type(report["child_vmhwm_kib"]) is int and report["child_vmhwm_kib"] > 0


def test_spawn_crash_leaves_report_null(monkeypatch):
    async def broken(*_args, **_kwargs):
        raise OSError("spawn failed")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", broken)
    report: dict = {"child_vmhwm_kib": 123}
    with pytest.raises(ExecutionFailure) as failure:
        asyncio.run(execute("solve", ALLOCATION, report=report))
    assert failure.value.kind == "crash" and report["child_vmhwm_kib"] is None
