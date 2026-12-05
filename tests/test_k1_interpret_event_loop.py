"""K1 (#361): /v1/interpret LLM çağrısı olay döngüsünü bloklamaz; LLM eşzamanlılık tavanı."""
import threading
import time

import pytest
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from qit_solver import api
from qit_solver.api import app
from qit_solver.llm_interpreter import PROVIDERS, register_provider

RA_TEXT = "Assign T1, T2 and T3 to R1 and R2 while minimizing total assignment cost."
RA_DATA = {"tasks": ["T1", "T2", "T3"], "resources": ["R1", "R2"],
           "capacities": {"R1": 2, "R2": 2},
           "cost_matrix": {"T1": {"R1": 1, "R2": 2}, "T2": {"R1": 2, "R2": 1}, "T3": {"R1": 1, "R2": 2}},
           "drop_enabled": False}


def proposal():
    return {"proposed_family": "constrained_resource_allocation", "proposed_objective": "total_cost",
            "extracted_fields": {}, "missing_information": [], "ambiguities": [],
            "unsupported_requirements": [], "evidence": []}


class FakeProvider:
    def __init__(self, output=None, error=None):
        self.output, self.error = output, error

    def generate_problem_proposal(self, text, data):
        if self.error:
            raise self.error
        return self.output

BODY = {"text": RA_TEXT, "data": RA_DATA, "interpreter": "llm", "provider": "slow"}


class BlockingProvider:
    def __init__(self):
        self.entered = threading.Semaphore(0)
        self.release = threading.Event()

    def generate_problem_proposal(self, text, data):
        self.entered.release()
        assert self.release.wait(10)
        return proposal()


@pytest.fixture
def blocking(monkeypatch):
    monkeypatch.setenv("QIT_LLM_PROVIDER", "slow")  # #366: sunucu izin listesi
    original = dict(PROVIDERS)
    provider = BlockingProvider()
    register_provider("slow", provider)
    monkeypatch.setenv("QIT_HTTP_LLM_MAX_ACTIVE", "2")
    yield provider
    provider.release.set()
    PROVIDERS.clear()
    PROVIDERS.update(original)
    assert api.llm_capacity.active == 0


def _client():
    return TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)


def test_health_fast_while_llm_blocks_and_cap_behaviour(blocking):
    with _client() as client, ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(client.post, "/v1/interpret", json=BODY) for _ in range(2)]
        for _ in range(2):
            assert blocking.entered.acquire(timeout=5)
        start = time.monotonic()
        health = client.get("/health")
        assert health.status_code == 200 and time.monotonic() - start < 1.0
        busy = client.post("/v1/interpret", json=BODY)
        assert busy.status_code == 503 and busy.headers["retry-after"]
        assert busy.json()["error"]["code"] == "LLM_BUSY"
        # Deterministik yol tavandan etkilenmez.
        assert client.post("/v1/interpret", json={"text": RA_TEXT, "data": RA_DATA}).status_code == 200
        blocking.release.set()
        assert [f.result(timeout=10).status_code for f in futures] == [200, 200]
        assert client.post("/v1/interpret", json=BODY).status_code == 200


def test_error_mappings_unchanged_and_slot_released(monkeypatch):
    monkeypatch.setenv("QIT_LLM_PROVIDER", "slow")  # #366: sunucu izin listesi
    original = dict(PROVIDERS)
    try:
        with _client() as client:
            register_provider("slow", FakeProvider(error=RuntimeError("secret")))
            r = client.post("/v1/interpret", json=BODY)
            assert r.status_code == 502 and r.json()["error"]["code"] == "PROVIDER_FAILURE"
            assert "secret" not in r.text
            register_provider("slow", FakeProvider("not json"))
            r = client.post("/v1/interpret", json=BODY)
            assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_PROVIDER_OUTPUT"
            r = client.post("/v1/interpret", json={**BODY, "provider": "missing"})
            assert r.status_code == 422 and r.json()["error"]["code"] == "INTERPRETER_UNAVAILABLE"
            r = client.post("/v1/interpret", json={**BODY, "provider": 5})
            assert r.status_code == 422 and r.json()["error"]["code"] == "INTERPRETER_UNAVAILABLE"
            assert api.llm_capacity.active == 0
    finally:
        PROVIDERS.clear()
        PROVIDERS.update(original)
