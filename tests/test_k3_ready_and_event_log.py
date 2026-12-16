"""K3 (#364) tasarım 1-2: /ready hazırlık denetimi, çözüm olay günlüğü ve X-Request-ID.

Kapsam: /ready durumları (boş, doygun, alt süreç başlatılamıyor, yapılandırma geçersiz, bellek/disk), yanıt alan
beyaz listesi, cgroup dosyaları olmayan ortamda çökmeme, her ExecutionFailure.kind için tek olay satırı,
solver_busy ↔ configuration ayrımı, ham kullanıcı adı/gövde sızdırmama, X-Request-ID yankısı ve nginx şablonu.
"""
from __future__ import annotations

import asyncio
import http.client
import json
import logging
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from qit_solver import api, observability
from qit_solver.http_execution import ExecutionFailure, capacity, probe_worker_launch
from test_k1_two_instance_ha import _free_port, _main_conf, nginx_bin, short_tmp  # noqa: F401 (fixture'lar)
from test_k2_identity_isolation import _nginx_statements

ROOT = Path(__file__).resolve().parents[1]
NGINX = ROOT / "deploy/pilot/nginx-qit-pilot.conf"
PROBLEM = json.loads((ROOT / "examples/resource_allocation_sample.json").read_text())
READY_KEYS = {"status", "saturated", "queue_full", "checks", "llm"}
CHECK_KEYS = {"solver_config", "solver_spawn", "memory", "disk"}
EVENT_KEYS = {"event", "ts", "request_id", "route", "kind", "solver", "outcome", "status", "duration_ms",
              "active", "max_active", "queue_outcome", "queue_wait_ms", "queued_ahead", "queue_max", "child_vmhwm_kib",
              "user_hash"}
# Gerçek disk okuması; autouse fixture bunu sabitler, diski sınayan testler geri koyar (#473).
_REAL_DISK_FREE_RATIO = observability.disk_free_ratio
HEALTHY_DISK_FREE_RATIO = 0.5


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    observability.reset_ready_state()
    # Gerçek /sys ve /proc dosyalarına bağlı kalmamak için varsayılan: hiçbiri yok (sahte yol).
    monkeypatch.setattr(observability, "CGROUP_ROOT", str(tmp_path / "no-cgroup"))
    monkeypatch.setattr(observability, "PROC_SELF_CGROUP", str(tmp_path / "no-proc-cgroup"))
    monkeypatch.setattr(observability, "PROC_SELF_STATUS", str(tmp_path / "no-proc-status"))
    # Test makinesinin disk doluluğu sonucu değiştirmesin (#473): varsayılan sağlıklı boş alan oranı.
    monkeypatch.setattr(observability, "disk_free_ratio", lambda _path=None: HEALTHY_DISK_FREE_RATIO)
    monkeypatch.setenv("QIT_IDENTITY_MODE", "off")
    monkeypatch.delenv("QIT_LOG_HASH_KEY", raising=False)
    yield
    observability.reset_ready_state()
    assert capacity.active == 0


class _Events(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines: list[str] = []

    def emit(self, record):
        self.lines.append(record.getMessage())

    def records(self, event: str | None = None) -> list[dict]:
        parsed = [json.loads(line) for line in self.lines]
        return [r for r in parsed if event is None or r["event"] == event]


@pytest.fixture
def events():
    handler = _Events()
    observability._event_logger.addHandler(handler)
    yield handler
    observability._event_logger.removeHandler(handler)


@pytest.fixture
def client():
    return TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False)


def _probe(result):
    calls = []

    async def probe():
        calls.append(1)
        if isinstance(result, Exception):
            raise result
        return result

    probe.calls = calls
    return probe


def _write_cgroup(tmp_path, current: str, maximum: str) -> None:
    unit = tmp_path / "cg" / "system.slice" / "qit-pilot@a.service"
    unit.mkdir(parents=True, exist_ok=True)
    (unit / "memory.current").write_text(current + "\n")
    (unit / "memory.max").write_text(maximum + "\n")
    (tmp_path / "proc-cgroup").write_text("0::/system.slice/qit-pilot@a.service\n")
    observability.CGROUP_ROOT = str(tmp_path / "cg")
    observability.PROC_SELF_CGROUP = str(tmp_path / "proc-cgroup")


# ==============================================================================
# 1. /ready durumları
# ==============================================================================

def test_ready_idle_instance_is_ready_and_health_unchanged(monkeypatch, client):
    monkeypatch.setattr(api, "probe_worker_launch", _probe(True))
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "saturated": False, "queue_full": False,
                               "checks": {"solver_config": True, "solver_spawn": True, "memory": True, "disk": True},
                               "llm": "disabled" if not api.configured_llm_providers() else "ok"}
    assert response.headers["cache-control"] == "no-store"
    assert client.get("/health").json() == {"status": "ok", "service": "qit-solver"}


def test_ready_saturated_is_200_with_saturated_flag(monkeypatch, client):
    monkeypatch.setattr(api, "probe_worker_launch", _probe(True))
    monkeypatch.setenv("QIT_HTTP_SOLVER_MAX_ACTIVE", "2")
    assert capacity.acquire(2) and capacity.acquire(2)
    try:
        response = client.get("/ready")
    finally:
        capacity.release()
        capacity.release()
    assert response.status_code == 200
    assert response.json()["saturated"] is True and response.json()["status"] == "ready"
    # Slot boşalınca doygunluk kalkar.
    assert client.get("/ready").json()["saturated"] is False


@pytest.mark.parametrize("probe_result", [False, RuntimeError("boom")])
def test_ready_returns_503_when_worker_cannot_start(monkeypatch, client, probe_result):
    monkeypatch.setattr(api, "probe_worker_launch", _probe(probe_result))
    response = client.get("/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready" and body["checks"]["solver_spawn"] is False
    assert set(body) == READY_KEYS and set(body["checks"]) == CHECK_KEYS
    assert "boom" not in response.text


def test_ready_invalid_solver_configuration_is_503_without_spawning(monkeypatch, client):
    probe = _probe(True)
    monkeypatch.setattr(api, "probe_worker_launch", probe)
    monkeypatch.setenv("QIT_HTTP_SOLVER_MEMORY_MB", "96")
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["solver_config"] is False and response.json()["saturated"] is False
    assert probe.calls == []


def test_spawn_probe_is_cached_for_at_least_60_seconds(monkeypatch, client):
    assert observability.SPAWN_PROBE_TTL_SECONDS >= 60
    probe = _probe(True)
    monkeypatch.setattr(api, "probe_worker_launch", probe)
    now = [1000.0]
    monkeypatch.setattr(observability.time, "monotonic", lambda: now[0])
    for _ in range(3):
        assert client.get("/ready").status_code == 200
    assert len(probe.calls) == 1
    now[0] += observability.SPAWN_PROBE_TTL_SECONDS - 1
    client.get("/ready")
    assert len(probe.calls) == 1
    now[0] += 2
    client.get("/ready")
    assert len(probe.calls) == 2


def test_failed_spawn_probe_is_cached_too_and_recovers(monkeypatch, client):
    results = iter([False, True])

    async def probe():
        return next(results)

    monkeypatch.setattr(api, "probe_worker_launch", probe)
    now = [1000.0]
    monkeypatch.setattr(observability.time, "monotonic", lambda: now[0])
    assert client.get("/ready").status_code == 503
    assert client.get("/ready").status_code == 503  # önbellekten; ikinci sonuç henüz tüketilmedi
    now[0] += observability.SPAWN_PROBE_TTL_SECONDS + 1
    assert client.get("/ready").status_code == 200


def test_ready_without_cgroup_files_does_not_crash(monkeypatch, client):
    # autouse fixture sahte (var olmayan) cgroup/proc yollarını gösterir.
    monkeypatch.setattr(api, "probe_worker_launch", _probe(True))
    response = client.get("/ready")
    assert response.status_code == 200 and response.json()["checks"]["memory"] is True
    assert observability.cgroup_memory() == (None, None)
    assert observability.process_rss_bytes() is None


def test_ready_cgroup_memory_pressure_is_degraded_not_unavailable(monkeypatch, client, tmp_path):
    monkeypatch.setattr(api, "probe_worker_launch", _probe(True))
    _write_cgroup(tmp_path, "90", "100")
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "degraded" and response.json()["checks"]["memory"] is False


def test_ready_cgroup_below_threshold_and_unlimited_are_ready(monkeypatch, client, tmp_path):
    monkeypatch.setattr(api, "probe_worker_launch", _probe(True))
    _write_cgroup(tmp_path, "70", "100")
    assert client.get("/ready").json()["status"] == "ready"
    _write_cgroup(tmp_path, "999999", "max")  # sınırsız: oran hesaplanamaz, hata değil
    assert observability.cgroup_memory() == (999999, None)
    assert client.get("/ready").json()["status"] == "ready"


def test_cgroup_path_traversal_from_proc_content_stays_under_root(tmp_path):
    (tmp_path / "root").mkdir()
    (tmp_path / "memory.current").write_text("1\n")  # kökün dışı: okunmamalı
    (tmp_path / "proc-cgroup").write_text("0::/../../..\n")
    assert observability.cgroup_memory(str(tmp_path / "root"), str(tmp_path / "proc-cgroup")) == (None, None)


def _real_disk(monkeypatch, *, total: int, free: int) -> None:
    """Gerçek ``disk_free_ratio``yu geri koyar ve ``shutil.disk_usage`` değerini açıkça verir."""
    monkeypatch.setattr(observability, "disk_free_ratio", _REAL_DISK_FREE_RATIO)
    usage = SimpleNamespace(total=total, free=free, used=total - free)
    monkeypatch.setattr(observability.shutil, "disk_usage", lambda _path: usage)


@pytest.mark.parametrize("free, status, disk_ok", [(50, "degraded", False), (99, "degraded", False),
                                                   (100, "ready", True), (500, "ready", True)])
def test_ready_disk_threshold_uses_given_free_space(monkeypatch, client, free, status, disk_ok):
    # Eşik DISK_DEGRADED_FREE_RATIO = 0.10: altı degraded, tam eşik ve üstü ready.
    monkeypatch.setattr(api, "probe_worker_launch", _probe(True))
    _real_disk(monkeypatch, total=1000, free=free)
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json()["status"] == status and response.json()["checks"]["disk"] is disk_ok


def test_ready_low_disk_is_degraded(monkeypatch, client):
    monkeypatch.setattr(api, "probe_worker_launch", _probe(True))
    monkeypatch.setattr(observability, "disk_free_ratio", _REAL_DISK_FREE_RATIO)
    usage = SimpleNamespace(total=1000, free=50, used=950)
    monkeypatch.setattr(observability.shutil, "disk_usage", lambda _path: usage)
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "degraded" and response.json()["checks"]["disk"] is False


def test_ready_unreadable_disk_does_not_crash(monkeypatch, client):
    monkeypatch.setattr(api, "probe_worker_launch", _probe(True))
    monkeypatch.setattr(observability, "disk_free_ratio", _REAL_DISK_FREE_RATIO)

    def broken(_path):
        raise OSError("no disk")

    monkeypatch.setattr(observability.shutil, "disk_usage", broken)
    assert client.get("/ready").status_code == 200


def test_ready_body_whitelist_leaks_no_detail(monkeypatch, client, tmp_path):
    monkeypatch.setattr(api, "probe_worker_launch", _probe(True))
    _write_cgroup(tmp_path, "90", "100")
    for probe_result in (True, False):
        observability.reset_ready_state()
        monkeypatch.setattr(api, "probe_worker_launch", _probe(probe_result))
        response = client.get("/ready")
        body = response.json()
        assert set(body) == READY_KEYS and set(body["checks"]) == CHECK_KEYS
        assert body["status"] in {"ready", "degraded", "not_ready"}
        assert isinstance(body["saturated"], bool) and all(isinstance(v, bool) for v in body["checks"].values())
        text = response.text
        for secret in (str(os.getpid()), str(tmp_path), sys.executable, "/sys/", "/proc", os.getenv("USER", "\0"),
                       "qit-pilot@a", "90", "version"):
            assert secret not in text, secret


def test_ready_state_change_logs_numeric_detail_once(monkeypatch, client, events, tmp_path):
    monkeypatch.setattr(api, "probe_worker_launch", _probe(True))
    status_file = tmp_path / "status"
    status_file.write_text("Name:\tpython\nVmRSS:\t   2048 kB\n")
    monkeypatch.setattr(observability, "PROC_SELF_STATUS", str(status_file))
    _write_cgroup(tmp_path, "50", "100")
    for _ in range(3):
        client.get("/ready")
    records = events.records("ready_state")
    assert len(records) == 1  # yoklama başına değil, durum değişiminde
    assert records[0]["status"] == "ready" and records[0]["rss"] == 2048 * 1024
    assert records[0]["cgroup_current"] == 50 and records[0]["cgroup_max"] == 100
    _write_cgroup(tmp_path, "95", "100")
    client.get("/ready")
    assert [r["status"] for r in events.records("ready_state")] == ["ready", "degraded"]


def test_real_worker_launch_probe_succeeds_and_respects_timeout():
    assert asyncio.run(probe_worker_launch()) is True
    assert capacity.active == 0  # çözüm slotu tüketmez
    assert asyncio.run(probe_worker_launch(timeout_seconds=0.0)) is False


def test_worker_launch_probe_fails_closed_on_spawn_error_and_bad_config(monkeypatch):
    async def broken(*_args, **_kwargs):
        raise OSError("no exec")

    monkeypatch.setattr("qit_solver.http_execution.asyncio.create_subprocess_exec", broken)
    assert asyncio.run(probe_worker_launch()) is False
    monkeypatch.undo()
    monkeypatch.setenv("QIT_HTTP_SOLVER_MEMORY_MB", "96")
    assert asyncio.run(probe_worker_launch()) is False


# ==============================================================================
# 2. Çözüm olayı: her ExecutionFailure.kind için tek satır
# ==============================================================================

KIND_STATUS = {
    "timeout": 504, "solver_timeout": 504, "solver_unknown": 422, "resource_limit": 507, "busy": 503,
    "heuristic_no_allocation": 422,
    "validation_failed": 422, "safety_bound": 422, "unsupported_capability": 422, "invalid_problem": 400,
    "no_feasible_schedule": 422, "heuristic_no_schedule": 422, "no_feasible_allocation": 422,
    "no_valid_candidate": 422,
    "unsupported_platform": 503, "configuration": 503, "crash": 500, "solver_error": 500,
}


def _failing_execute(kind):
    async def fake(*_args, **_kwargs):
        raise ExecutionFailure(kind)

    return fake


@pytest.mark.parametrize("kind,status", sorted(KIND_STATUS.items()))
def test_each_execution_failure_kind_emits_exactly_one_event(monkeypatch, client, events, kind, status):
    monkeypatch.setattr(api, "execute", _failing_execute(kind))
    response = client.post("/v1/solve", json={"problem": PROBLEM}, headers={"X-Request-ID": "req-0123456789"})
    assert response.status_code == status
    records = events.records("solve")
    assert len(records) == 1 and len(events.lines) == 1
    record = records[0]
    assert set(record) == EVENT_KEYS
    assert record["outcome"] == kind and record["status"] == status
    assert record["request_id"] == "req-0123456789" == response.headers["x-request-id"]
    assert record["route"] == "/v1/solve" and record["solver"] == "auto" and record["kind"] == "solve"
    assert isinstance(record["duration_ms"], (int, float)) and record["duration_ms"] >= 0
    assert record["user_hash"] is None  # kimlik modu kapalı


def test_unclassified_worker_kind_is_sanitised_in_event(monkeypatch, client, events):
    monkeypatch.setattr(api, "execute", _failing_execute("Bad Kind\nwith {json}"))
    assert client.post("/v1/solve", json={"problem": PROBLEM}).status_code == 500
    assert events.records("solve")[0]["outcome"] == "unknown"
    assert len(events.lines) == 1


def test_successful_execution_emits_ok_event(monkeypatch, client, events):
    async def fake_ok(*_args, **_kwargs):
        return {"validation_status": "VALID"}

    monkeypatch.setattr(api, "execute", fake_ok)
    assert client.post("/v1/solve", json={"problem": PROBLEM}).status_code == 200
    record = events.records("solve")[0]
    assert record["outcome"] == "ok" and record["status"] == 200


def test_unexpected_exception_in_execution_is_internal_error_event(monkeypatch, client, events):
    async def explode(*_args, **_kwargs):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(api, "execute", explode)
    response = client.post("/v1/solve", json={"problem": PROBLEM})
    assert response.status_code == 500 and "x-request-id" in response.headers
    assert events.records("solve")[0]["outcome"] == "internal_error"
    assert "secret internal detail" not in "".join(events.lines)


def test_client_disconnect_is_cancelled_event(monkeypatch, events):
    async def slow(*_args, **_kwargs):
        await asyncio.sleep(30)

    async def blocked_receive():
        await asyncio.sleep(30)

    monkeypatch.setattr(api, "execute", slow)
    request = SimpleNamespace(scope={"path": "/v1/solve", "state": {"request_id": "req-cancelled01"}}, receive=blocked_receive,
                              url=None)

    async def scenario():
        task = asyncio.create_task(api._execute(request, "solve", SimpleNamespace(to_dict=lambda: {})))
        await asyncio.sleep(0.1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())
    record = events.records("solve")[0]
    assert record["outcome"] == "cancelled" and record["status"] == 499
    assert record["request_id"] == "req-cancelled01"
    assert record["route"] == "/v1/solve"


def test_event_failure_never_breaks_the_solve_response(monkeypatch, client):
    async def fake_ok(*_args, **_kwargs):
        return {"validation_status": "VALID"}

    def broken_event(**_fields):
        raise RuntimeError("log sink down")

    monkeypatch.setattr(api, "execute", fake_ok)
    monkeypatch.setattr(api, "solve_event", broken_event)
    assert client.post("/v1/solve", json={"problem": PROBLEM}).status_code == 200


def test_busy_and_configuration_both_503_are_separated_by_outcome(monkeypatch, client, events):
    """503 solver_busy ↔ 503 configuration: durum kodu aynı, olay günlüğünde `outcome` ayırır (gerçek yürütme)."""
    monkeypatch.setenv("QIT_HTTP_SOLVER_MAX_ACTIVE", "2")
    monkeypatch.setenv("QIT_HTTP_SOLVER_QUEUE_MAX", "0")  # #408: kuyruksuz yol (dolu kapasitede anında 503)
    assert capacity.acquire(2) and capacity.acquire(2)
    try:
        busy = client.post("/v1/solve", json={"problem": PROBLEM})
    finally:
        capacity.release()
        capacity.release()
    monkeypatch.setenv("QIT_HTTP_SOLVER_MEMORY_MB", "96")
    configuration = client.post("/v1/solve", json={"problem": PROBLEM})
    assert busy.status_code == configuration.status_code == 503
    assert busy.json()["error"]["code"] == "solver_busy"
    assert configuration.json()["error"]["code"] == "solver_execution_failed"
    busy_event, config_event = events.records("solve")
    assert (busy_event["outcome"], busy_event["status"]) == ("busy", 503)
    assert (config_event["outcome"], config_event["status"]) == ("configuration", 503)
    assert busy_event["active"] == busy_event["max_active"] == 2  # varışta doygun
    assert config_event["max_active"] is None  # yapılandırma geçersiz: azami bilinmiyor


def test_real_solve_event_has_no_body_or_raw_username(monkeypatch, events):
    monkeypatch.setenv("QIT_IDENTITY_MODE", "proxy")

    class UnixScope:
        def __init__(self, app):
            self.app = app

        async def __call__(self, scope, receive, send):
            if scope["type"] == "http":
                scope = {**scope, "server": ("/run/qit/a/qit.sock", None), "client": None}
            await self.app(scope, receive, send)

    client = TestClient(UnixScope(api.app), base_url="http://localhost", raise_server_exceptions=False)
    response = client.post("/v1/solve", json={"problem": PROBLEM}, headers={"X-QIT-User": "alice.smith"})
    assert response.status_code == 200, response.text
    record = events.records("solve")[0]
    assert set(record) == EVENT_KEYS and record["outcome"] == "ok" and record["status"] == 200
    assert record["solver"] == "auto" and record["max_active"] == 2
    assert re.fullmatch(r"[0-9a-f]{16}", record["user_hash"])
    assert record["request_id"] == response.headers["x-request-id"] and len(record["request_id"]) == 32
    joined = "".join(events.lines)
    assert "alice" not in joined and "smith" not in joined
    assert "TaskA" not in joined and "Worker1" not in joined and "example_resource" not in joined
    assert len(events.lines) == 1


def test_user_hash_is_stable_distinct_and_keyed(monkeypatch):
    plain = observability.user_hash("alice")
    assert plain == observability.user_hash("alice") != observability.user_hash("bob")
    assert observability.user_hash(None) is None and observability.user_hash("") is None
    monkeypatch.setenv("QIT_LOG_HASH_KEY", "owner-key")
    keyed = observability.user_hash("alice")
    assert keyed != plain and re.fullmatch(r"[0-9a-f]{16}", keyed)


def test_event_logger_writes_single_json_line_to_stderr(capsys):
    observability.configure_event_logging()
    observability.configure_event_logging()  # yinelenen çağrı ikinci işleyici eklemez
    observability.emit_event("probe", n=1)
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1 and json.loads(err[0])["event"] == "probe"


# ==============================================================================
# 3. X-Request-ID
# ==============================================================================

def test_request_id_echoed_when_valid_and_generated_otherwise(client):
    echoed = client.get("/health", headers={"X-Request-ID": "0123456789abcdef0123456789abcdef"})
    assert echoed.headers["x-request-id"] == "0123456789abcdef0123456789abcdef"
    generated = client.get("/health")
    assert re.fullmatch(r"[0-9a-f]{32}", generated.headers["x-request-id"])
    assert generated.headers["x-request-id"] != client.get("/health").headers["x-request-id"]
    for bad in ("short", "has space in it!", "x" * 65, "aé" * 8):
        response = client.get("/health", headers={"X-Request-ID": bad.encode("latin-1")})
        assert re.fullmatch(r"[0-9a-f]{32}", response.headers["x-request-id"]), bad


def test_duplicate_request_id_headers_are_replaced(client):
    response = client.get("/health", headers=[("X-Request-ID", "first-valid-0001"), ("X-Request-ID", "second-valid-02")])
    assert re.fullmatch(r"[0-9a-f]{32}", response.headers["x-request-id"])


def test_request_id_present_on_boundary_rejections_and_unhandled_errors(monkeypatch):
    monkeypatch.setenv("QIT_IDENTITY_MODE", "proxy")
    client = TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False)
    rejected = client.get("/v1/capabilities", headers={"X-Request-ID": "reject-0000001"})
    assert rejected.status_code == 401 and rejected.headers["x-request-id"] == "reject-0000001"
    monkeypatch.setenv("QIT_IDENTITY_MODE", "off")

    def explode(*_args, **_kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(api, "intake", explode)
    failed = client.post("/v1/model", json={"problem": PROBLEM}, headers={"X-Request-ID": "failure-000001"})
    assert failed.status_code == 500 and failed.headers["x-request-id"] == "failure-000001"
    assert failed.json()["error"]["code"] == "INTERNAL_ERROR"


# ==============================================================================
# 4. nginx şablonu
# ==============================================================================

def test_nginx_template_logs_duration_and_upstream_status_and_forwards_request_id():
    text = NGINX.read_text(encoding="utf-8")
    statements = _nginx_statements(text)
    formats = [s for ctx, s in statements if ctx == () and s.startswith("log_format qit_pilot ")]
    assert len(formats) == 1
    for variable in ("$request_time", "$upstream_status", "$request_id", "$remote_user"):
        assert variable in formats[0]
    logs = [s for ctx, s in statements if s.startswith("access_log")]
    assert logs == ["access_log /var/log/nginx/qit/qit_pilot_access.log qit_pilot"]
    forwarded = [(ctx, s) for ctx, s in statements if s.lower().startswith("proxy_set_header x-request-id")]
    assert forwarded == [(("server",), "proxy_set_header X-Request-ID $request_id")]
    assert not [s for ctx, s in statements if "location" in ctx and s.startswith("proxy_set_header")]


BACKEND_ECHO = r"""
import socketserver, sys
from http.server import BaseHTTPRequestHandler
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def do_GET(self):
        body = (self.headers.get("X-Request-ID") or "").encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *args):
        pass
class Server(socketserver.UnixStreamServer):
    def get_request(self):
        conn, _ = self.socket.accept()
        return conn, ("unix", 0)
server = Server(sys.argv[1], Handler)
print("ready", flush=True)
server.serve_forever()
"""


def test_real_nginx_sets_request_id_overrides_client_value_and_logs_it(nginx_bin, short_tmp):
    d = short_tmp
    text = NGINX.read_text(encoding="utf-8")
    log_format = re.search(r"^log_format qit_pilot .*?;$", text, re.S | re.M).group(0)
    sock = f"{d}/b.sock"
    backend = subprocess.Popen([sys.executable, "-c", BACKEND_ECHO, sock], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True)
    nginx = None
    try:
        assert backend.stdout.readline().strip() == "ready", backend.stderr.read()
        (d / "htpasswd").write_text("u1:{PLAIN}pw\n", encoding="utf-8")
        port = _free_port()
        conf = _main_conf(d, f"""
{log_format}
  upstream qit_backend {{ server unix:{sock}; keepalive 2; }}
  server {{
    listen 127.0.0.1:{port};
    auth_basic "qit";
    auth_basic_user_file {d}/htpasswd;
    access_log {d}/qit_access.log qit_pilot;
    proxy_http_version 1.1;
    proxy_set_header Connection "";
    proxy_set_header X-Request-ID $request_id;
    location / {{ proxy_pass http://qit_backend; }}
  }}""")
        nginx = subprocess.Popen([nginx_bin, "-p", str(d), "-c", str(conf), "-g", "daemon off;"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                http.client.HTTPConnection("127.0.0.1", port, timeout=0.5).connect()
                break
            except OSError:
                time.sleep(0.05)
        import base64
        auth = {"Authorization": "Basic " + base64.b64encode(b"u1:pw").decode(), "X-Request-ID": "client-forged-id-1"}
        seen = []
        for _ in range(2):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            conn.request("GET", "/v1/x", headers=auth)
            response = conn.getresponse()
            seen.append(response.read().decode())
            assert response.status == 200
            conn.close()
        assert all(re.fullmatch(r"[0-9a-f]{32}", value) for value in seen) and seen[0] != seen[1]
        assert "client-forged-id-1" not in seen
        time.sleep(0.3)
        log = (d / "qit_access.log").read_text(encoding="utf-8")
        for value in seen:
            line = next(l for l in log.splitlines() if f"rid={value}" in l)
            assert re.search(r" rt=\d+\.\d+ us=200 ", line), line
    finally:
        if nginx is not None:
            nginx.terminate()
            nginx.wait(timeout=10)
        backend.kill()
        backend.wait(timeout=10)
