"""QIT-PILOT-02: Tests for Host/Origin allowlist configuration and secure error logging."""
from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from qit_solver import api

ROOT = Path(__file__).resolve().parents[1]
RA = json.loads((ROOT / "examples/resource_allocation_sample.json").read_text())
JSON_HEADERS = {"Content-Type": "application/json"}


@pytest.fixture
def client():
    return TestClient(api.app, base_url="http://127.0.0.1")


def test_default_localhost_only_boundary(client, monkeypatch):
    """When QIT_ALLOWED_HOSTS/ORIGINS are unset, only localhost is allowed."""
    monkeypatch.delenv("QIT_ALLOWED_HOSTS", raising=False)
    monkeypatch.delenv("QIT_ALLOWED_ORIGINS", raising=False)

    # Localhost formats accepted
    assert client.get("/v1/capabilities", headers={"Host": "127.0.0.1:8000"}).status_code == 200
    assert client.get("/v1/capabilities", headers={"Host": "localhost:8000"}).status_code == 200
    assert client.get("/v1/capabilities", headers={"Host": "[::1]:8000"}).status_code == 200
    assert client.get("/v1/capabilities", headers={"Host": "localhost"}).status_code == 200

    # Non-localhost rejected
    res = client.get("/v1/capabilities", headers={"Host": "192.168.1.50:8000"})
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_REQUEST"
    assert res.json()["error"]["message"] == "Yerel host gerekli."

    res2 = client.get("/v1/capabilities", headers={"Host": "qit.internal"})
    assert res2.status_code == 400
    assert res2.json()["error"]["code"] == "INVALID_REQUEST"


def test_allowed_hosts_ipv4_and_domains(client, monkeypatch):
    """Explicitly configured IPv4 and domain hosts are accepted."""
    monkeypatch.setenv("QIT_ALLOWED_HOSTS", "192.168.1.50:8000, qit.internal, pilot.local:9000")
    monkeypatch.delenv("QIT_ALLOWED_ORIGINS", raising=False)

    # Configured host with matching port
    res = client.get("/v1/capabilities", headers={"Host": "192.168.1.50:8000"})
    assert res.status_code == 200

    # Configured host without port allows any port
    assert client.get("/v1/capabilities", headers={"Host": "qit.internal:8000"}).status_code == 200
    assert client.get("/v1/capabilities", headers={"Host": "qit.internal"}).status_code == 200

    # Configured host with wrong port is rejected
    res_wrong_port = client.get("/v1/capabilities", headers={"Host": "192.168.1.50:9000"})
    assert res_wrong_port.status_code == 400

    # Unconfigured host is rejected
    assert client.get("/v1/capabilities", headers={"Host": "192.168.1.99:8000"}).status_code == 400

    # Default localhost still works
    assert client.get("/v1/capabilities", headers={"Host": "127.0.0.1:8000"}).status_code == 200


def test_allowed_hosts_ipv6(client, monkeypatch):
    """Explicitly configured IPv6 hosts are accepted in bracketed format."""
    monkeypatch.setenv("QIT_ALLOWED_HOSTS", "[2001:db8::1]:8443, fe80::2")

    # Bracketed IPv6 matching port
    assert client.get("/v1/capabilities", headers={"Host": "[2001:db8::1]:8443"}).status_code == 200

    # Bracketed IPv6 with wrong port rejected
    assert client.get("/v1/capabilities", headers={"Host": "[2001:db8::1]:8000"}).status_code == 400

    # Bracketed IPv6 configured without port matches any port
    assert client.get("/v1/capabilities", headers={"Host": "[fe80::2]:9000"}).status_code == 200

    # Unbracketed IPv6 in HTTP Host header is rejected per HTTP spec
    assert client.get("/v1/capabilities", headers={"Host": "2001:db8::1:8443"}).status_code == 400


def test_allowed_origins_configuration(client, monkeypatch):
    """Explicitly configured QIT_ALLOWED_ORIGINS permit cross-origin requests from trusted origins."""
    monkeypatch.setenv("QIT_ALLOWED_HOSTS", "192.168.1.50:8000")
    monkeypatch.setenv("QIT_ALLOWED_ORIGINS", "https://portal.internal:8443, http://dashboard.local")

    host_headers = {
        **JSON_HEADERS,
        "Host": "192.168.1.50:8000",
    }
    body = json.dumps({"problem": RA, "solver": "exact_reference"})

    # Same-origin matches Host header
    res_same = client.post("/v1/solve", content=body, headers={**host_headers, "Origin": "http://192.168.1.50:8000"})
    assert res_same.status_code == 200

    # Explicitly allowed origin
    res_allowed1 = client.post("/v1/solve", content=body, headers={**host_headers, "Origin": "https://portal.internal:8443"})
    assert res_allowed1.status_code == 200

    res_allowed2 = client.post("/v1/solve", content=body, headers={**host_headers, "Origin": "http://dashboard.local"})
    assert res_allowed2.status_code == 200

    # Disallowed foreign origin
    res_evil = client.post("/v1/solve", content=body, headers={**host_headers, "Origin": "http://evil.example"})
    assert res_evil.status_code == 400
    assert res_evil.json()["error"]["code"] == "INVALID_REQUEST"
    assert res_evil.json()["error"]["message"] == "Origin uyuşmuyor."

    # Origin with wrong port
    res_wrong_origin_port = client.post("/v1/solve", content=body, headers={**host_headers, "Origin": "https://portal.internal:9999"})
    assert res_wrong_origin_port.status_code == 400
    assert res_wrong_origin_port.json()["error"]["message"] == "Origin uyuşmuyor."

    # Malformed null origin
    res_null = client.post("/v1/solve", content=body, headers={**host_headers, "Origin": "null"})
    assert res_null.status_code == 400


def test_malformed_host_and_origin_env_fail_closed(client, monkeypatch):
    """Malformed allowlist definitions fail closed (no external access opened)."""
    # Wildcards in hosts must fail closed
    monkeypatch.setenv("QIT_ALLOWED_HOSTS", "192.168.1.50, *")
    assert client.get("/v1/capabilities", headers={"Host": "192.168.1.50"}).status_code == 400
    # Localhost still safe
    assert client.get("/v1/capabilities", headers={"Host": "127.0.0.1:8000"}).status_code == 200

    # CIDR in hosts must fail closed
    monkeypatch.setenv("QIT_ALLOWED_HOSTS", "192.168.1.0/24")
    assert client.get("/v1/capabilities", headers={"Host": "192.168.1.50"}).status_code == 400

    # Malformed origin env var must fail closed
    monkeypatch.setenv("QIT_ALLOWED_HOSTS", "192.168.1.50:8000")
    monkeypatch.setenv("QIT_ALLOWED_ORIGINS", "http://trusted.local, http://*")
    body = json.dumps({"problem": RA, "solver": "exact_reference"})
    headers = {**JSON_HEADERS, "Host": "192.168.1.50:8000"}

    # Foreign origin not allowed
    assert client.post("/v1/solve", content=body, headers={**headers, "Origin": "http://trusted.local"}).status_code == 400
    # Same origin to Host still works
    assert client.post("/v1/solve", content=body, headers={**headers, "Origin": "http://192.168.1.50:8000"}).status_code == 200


def test_proxy_headers_not_trusted(client, monkeypatch):
    """Forwarded headers do not bypass host restrictions."""
    monkeypatch.delenv("QIT_ALLOWED_HOSTS", raising=False)
    # Attacker sets X-Forwarded-Host to localhost but Host is evil
    headers = {
        "Host": "attacker.example",
        "X-Forwarded-Host": "127.0.0.1",
        "X-Forwarded-Proto": "http",
    }
    assert client.get("/v1/capabilities", headers=headers).status_code == 400


def test_secure_500_error_logging(monkeypatch):
    """Unexpected 500 errors log tracebacks server-side without leaking body/trace to client."""
    client = TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False)
    secret_body = {"problem": RA, "solver": "exact_reference"}

    records: list[logging.LogRecord] = []

    class MemoryHandler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    handler = MemoryHandler()
    api.logger.addHandler(handler)

    async def crash_execute(*args, **kwargs):
        raise RuntimeError("simulated_unexpected_internal_crash_with_secret_trace")

    monkeypatch.setattr(api, "execute", crash_execute)
    try:
        res = client.post("/v1/solve", json=secret_body, headers=JSON_HEADERS)

        # 1. Client contract preserved
        assert res.status_code == 500
        data = res.json()
        assert data == {
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "Internal service error",
                "details": {},
            }
        }
        # Client never sees stack trace or exception message
        assert "simulated_unexpected_internal_crash" not in res.text
        assert "Traceback" not in res.text

        # 2. Server-side log records traceback and endpoint info
        assert len(records) >= 1
        record = records[-1]
        formatted = record.getMessage()
        assert "POST" in formatted
        assert "/v1/solve" in formatted
        assert "RuntimeError" in formatted
        assert record.exc_info is not None  # Traceback captured
        assert record.levelno == logging.ERROR

        # 3. Sensitive body data must NOT be in the log message
        assert "problem" not in formatted
        assert "exact_reference" not in formatted
    finally:
        api.logger.removeHandler(handler)
