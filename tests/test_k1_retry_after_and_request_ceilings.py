"""K1 (#361): 503 solver_busy için Retry-After, istek başına num_workers/time_limit tavanı, IMPORT_BUSY ayrımı.

Eşik değerleri sahip kararına kadar ÖNERİDİR ve ortam değişkeniyle yapılandırılır.
"""
import asyncio
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from qit_solver import api
from qit_solver.api import app
from qit_solver.business import production_v2_execution as v2_execution
from qit_solver.business.p2a_ingestion import P2AIngestionError
from qit_solver.business.production_v2 import HEADERS, template_bytes_v2
from qit_solver.business.production_v2_snapshots import SnapshotStore
from qit_solver.http_execution import capacity

ROOT = Path(__file__).resolve().parents[1]


def sample_problem():
    return json.loads((ROOT / "examples/resource_allocation_sample.json").read_text(encoding="utf-8"))


@pytest.fixture
def client():
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as c:
        yield c


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("QIT_HTTP_SOLVER_RETRY_AFTER_SECONDS", "QIT_HTTP_IMPORT_RETRY_AFTER_SECONDS",
                 "QIT_HTTP_SOLVER_MAX_NUM_WORKERS", "QIT_HTTP_SOLVER_MAX_TIME_LIMIT_SECONDS",
                 "QIT_HTTP_SOLVER_TIMEOUT_SECONDS", "QIT_HTTP_SOLVER_MAX_TIMEOUT_SECONDS"):
        monkeypatch.delenv(name, raising=False)


# --- 1. Retry-After -------------------------------------------------------------------------

def _fill_capacity(monkeypatch, n=2):
    monkeypatch.setenv("QIT_HTTP_SOLVER_MAX_ACTIVE", str(n))
    monkeypatch.setenv("QIT_HTTP_SOLVER_QUEUE_MAX", "0")  # #408: kuyruksuz yol (dolu kapasitede anında 503)
    for _ in range(n):
        assert capacity.acquire(n)


def _drain_capacity(n=2):
    for _ in range(n):
        capacity.release()
    assert capacity.active == 0


def test_solver_busy_503_carries_default_retry_after(client, monkeypatch):
    _fill_capacity(monkeypatch)
    try:
        response = client.post("/v1/solve", json={"problem": sample_problem()})
    finally:
        _drain_capacity()
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "solver_busy"
    assert response.headers["Retry-After"] == "5"


def test_solver_busy_retry_after_is_configurable(client, monkeypatch):
    monkeypatch.setenv("QIT_HTTP_SOLVER_RETRY_AFTER_SECONDS", "12")
    _fill_capacity(monkeypatch)
    try:
        response = client.post("/v1/solve", json={"problem": sample_problem()})
    finally:
        _drain_capacity()
    assert response.headers["Retry-After"] == "12"


@pytest.mark.parametrize("bad", ["0", "-3", "abc", "", "301", "1.5"])
def test_invalid_retry_after_falls_back_to_default(bad, monkeypatch):
    monkeypatch.setenv("QIT_HTTP_SOLVER_RETRY_AFTER_SECONDS", bad)
    monkeypatch.setenv("QIT_HTTP_IMPORT_RETRY_AFTER_SECONDS", bad)
    assert api._solver_busy_retry_after() == "5"
    assert api._import_busy_retry_after() == "2"


def test_other_execution_failures_do_not_carry_retry_after():
    from qit_solver.http_execution import ExecutionFailure
    for kind in ("timeout", "resource_limit", "configuration", "unsupported_platform", "crash"):
        assert api._execution_error(ExecutionFailure(kind)).headers is None
    assert api._execution_error(ExecutionFailure("busy")).headers == {"Retry-After": "5"}


# --- 2. Tavan -------------------------------------------------------------------------------

def _post_cp_sat(client, cp_sat, solver="cp_sat"):
    return client.post("/v1/solve", json={"problem": sample_problem(), "solver": solver, "cp_sat": cp_sat})


def test_num_workers_above_ceiling_rejected_with_400_and_no_slot_used(client):
    response = _post_cp_sat(client, {"num_workers": 3})
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "INVALID_REQUEST"
    assert error["details"] == {"field": "cp_sat.num_workers", "requested": 3, "limit": 2}
    assert capacity.active == 0


def test_num_workers_at_ceiling_is_accepted(client):
    assert _post_cp_sat(client, {"num_workers": 2, "time_limit": 5}).status_code == 200


def test_num_workers_ceiling_is_configurable(client, monkeypatch):
    monkeypatch.setenv("QIT_HTTP_SOLVER_MAX_NUM_WORKERS", "1")
    assert _post_cp_sat(client, {"num_workers": 2}).status_code == 400
    assert _post_cp_sat(client, {"num_workers": 1, "time_limit": 5}).status_code == 200


def test_time_limit_ceiling_defaults_to_execution_timeout(client):
    response = _post_cp_sat(client, {"time_limit": 30.5})
    assert response.status_code == 400
    assert response.json()["error"]["details"] == {"field": "cp_sat.time_limit", "requested": 30.5, "limit": 30.0}


def test_time_limit_ceiling_follows_execution_timeout_env(client, monkeypatch):
    # #412: yürütme süresi en çok 40 s'ye çıkarılabilir; tavanın altındaki bir değerle denenir.
    monkeypatch.setenv("QIT_HTTP_SOLVER_TIMEOUT_SECONDS", "35")
    assert _post_cp_sat(client, {"time_limit": 36}).status_code == 400
    assert api._max_request_time_limit() == 35.0


def test_time_limit_explicit_ceiling_overrides_execution_timeout(monkeypatch):
    monkeypatch.setenv("QIT_HTTP_SOLVER_MAX_TIME_LIMIT_SECONDS", "10")
    assert api._max_request_time_limit() == 10.0
    for bad in ("0", "-1", "abc", "nan", "inf"):
        monkeypatch.setenv("QIT_HTTP_SOLVER_MAX_TIME_LIMIT_SECONDS", bad)
        assert api._max_request_time_limit() == 30.0


def test_pilot_env_time_limit_cap_below_execution_timeout():
    """#372 sahip kararı (15 Aralık 2026): pilotta istek tavanı 25 sn, yürütme süresi 30 sn kalır."""
    values = {}
    for line in (ROOT / "deploy/pilot/pilot.env.example").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    assert float(values["QIT_HTTP_SOLVER_MAX_TIME_LIMIT_SECONDS"]) == 25.0
    assert float(values["QIT_HTTP_SOLVER_TIMEOUT_SECONDS"]) == 30.0


def test_time_limit_at_ceiling_is_accepted():
    api._cp_sat_config({"time_limit": 30})
    api._cp_sat_config({"time_limit": 30.0, "num_workers": 1})


def test_existing_validation_precedes_ceiling(client):
    response = _post_cp_sat(client, {"num_workers": 0})
    assert response.status_code == 400
    assert response.json()["error"]["message"] == "num_workers must be an integer >= 1"


def test_adaptive_lns_time_limit_ceiling():
    with pytest.raises(api.APIError) as caught:
        api._adaptive_lns_config({"time_limit": 31})
    assert caught.value.status == 400
    assert caught.value.details == {"field": "adaptive_lns.time_limit", "requested": 31, "limit": 30.0}
    assert api._adaptive_lns_config({"time_limit": 30.0, "budget": 3})["time_limit"] == 30.0


def test_ceiling_applies_to_web_form_fields():
    cfg = {"num_workers": 9}
    with pytest.raises(api.APIError) as caught:
        api._enforce_request_ceilings(cfg, "", "INVALID_PARAMETER", ("cp_sat_workers", "cp_sat_time_limit"))
    assert caught.value.code == "INVALID_PARAMETER"
    assert caught.value.details["field"] == "cp_sat_workers"
    with pytest.raises(api.APIError) as caught:
        api._enforce_request_ceilings({"time_limit": 99.0}, "", "INVALID_PARAMETER",
                                      ("cp_sat_workers", "cp_sat_time_limit"))
    assert caught.value.details["field"] == "cp_sat_time_limit"


# --- 3. IMPORT_BUSY ↔ solver_busy -----------------------------------------------------------

def test_import_busy_is_429_with_own_code_and_retry_after(monkeypatch):
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    files = {kind: (kind + ".csv", template_bytes_v2(kind)) for kind in HEADERS}
    monkeypatch.setattr(v2_execution, "_active", True)

    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as c:
            assert (await c.post("/v1/business/production/invalidate")).status_code == 200
            return await c.post("/v1/business/production/preview", files=files)

    response = asyncio.run(run())
    assert response.status_code == 429
    assert response.json()["code"] == "IMPORT_BUSY"
    assert response.headers["Retry-After"] == "2"


def test_p2a_import_busy_response_carries_retry_after(monkeypatch):
    monkeypatch.setenv("QIT_HTTP_IMPORT_RETRY_AFTER_SECONDS", "7")
    response = api._handle_p2a_error(P2AIngestionError("IMPORT_BUSY", "Başka bir içe aktarma işlemi devam ediyor.",
                                                       status=429))
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "7"
    assert json.loads(response.body)["error"]["code"] == "IMPORT_BUSY"
    other = api._handle_p2a_error(P2AIngestionError("INVALID_IMPORT", "x", status=400))
    assert "retry-after" not in other.headers


def test_import_and_solver_busy_are_distinguishable(client, monkeypatch):
    _fill_capacity(monkeypatch)
    try:
        solver = client.post("/v1/solve", json={"problem": sample_problem()})
    finally:
        _drain_capacity()
    assert (solver.status_code, solver.json()["error"]["code"]) == (503, "solver_busy")
    assert ("IMPORT_BUSY", 429) != ("solver_busy", 503)
