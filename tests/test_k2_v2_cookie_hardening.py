"""K2 (#366) v2 oturum çerezi sertleştirmesi: imzalı belirteç, TTL hizası, Secure bayrağı."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from qit_solver import api
from qit_solver.api import app
from qit_solver.business.production_v2_snapshots import SESSION_TTL_SECONDS, SnapshotStore
from test_task27ca_v2 import approve, preview

COOKIE = "qit_production_v2"
BASE = "http://127.0.0.1"


@pytest.fixture(autouse=True)
def isolate_store(monkeypatch):
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    monkeypatch.delenv("QIT_SECURE_COOKIES", raising=False)


def _issued(client: TestClient) -> str:
    assert client.post("/v1/business/production/invalidate").status_code == 200
    return client.cookies[COOKIE]


def _with_cookie(value: str) -> dict:
    return {"Cookie": f"{COOKIE}={value}"}


def _set_cookie_value(res) -> str:
    header = res.headers["set-cookie"]
    return header.split(";", 1)[0].split("=", 1)[1]


def test_server_issued_cookie_works():
    with TestClient(app, base_url=BASE) as client:
        _issued(client)
        data = preview(client).json()
        assert approve(client, data).status_code == 200


@pytest.mark.parametrize("forged", [
    "attacker-chosen-id",
    "attacker.deadbeef",
    ".",
    "a.b.c",
    "x" * 43 + "." + "0" * 64,
])
def test_foreign_or_malformed_cookie_is_replaced_not_adopted(forged):
    with TestClient(app, base_url=BASE) as client:
        res = client.post("/v1/business/production/invalidate", headers=_with_cookie(forged))
        assert res.status_code == 200
        issued = _set_cookie_value(res)
        assert issued != forged
        assert api._v2_valid(issued)
        assert not api._v2_valid(forged)
        assert api.v2_store.owner(forged) not in api.v2_store.active


def test_forged_cookie_cannot_reach_other_sessions_data():
    with TestClient(app, base_url=BASE) as victim:
        victim_cookie = _issued(victim)
        data = preview(victim).json()
        aid = approve(victim, data).json()["approval_id"]
        sid = victim_cookie.split(".", 1)[0]
        with TestClient(app, base_url=BASE) as attacker:
            for forged in (sid, sid + ".", sid + "." + "0" * 64):
                res = attacker.post("/v1/business/production/decision/solve",
                                    json={"approval_id": aid}, headers=_with_cookie(forged))
                assert res.status_code >= 400
        ok = victim.post("/v1/business/production/decision/solve", json={"approval_id": aid, "solver": "exact_reference"})
        assert ok.status_code == 200


def test_cookie_max_age_equals_server_ttl():
    assert SESSION_TTL_SECONDS == 1800
    with TestClient(app, base_url=BASE) as client:
        res = client.post("/v1/business/production/invalidate")
        assert f"Max-Age={SESSION_TTL_SECONDS}" in res.headers["set-cookie"]
        res = preview(client)
        assert f"Max-Age={SESSION_TTL_SECONDS}" in res.headers.get("set-cookie", "")


def test_secure_flag_set_by_pilot_env_on_plain_http(monkeypatch):
    with TestClient(app, base_url=BASE) as client:
        assert "Secure" not in client.post("/v1/business/production/invalidate").headers["set-cookie"]
    monkeypatch.setenv("QIT_SECURE_COOKIES", "1")
    with TestClient(app, base_url=BASE) as client:
        assert "Secure" in client.post("/v1/business/production/invalidate").headers["set-cookie"]


def test_pilot_env_example_enables_secure_cookies():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "deploy/pilot/pilot.env.example").read_text(encoding="utf-8")
    assert "\nQIT_SECURE_COOKIES=1\n" in text


def test_approve_renews_cookie_aligned_with_extended_record_lifetime(monkeypatch):
    now = [1000.0]
    store = SnapshotStore(clock=lambda: now[0])
    monkeypatch.setattr(api, "v2_store", store)
    with TestClient(app, base_url=BASE) as client:
        issued = _issued(client)
        now[0] += 1500  # çerez t=1800'de biter; önizleme t=1500'de
        data = preview(client).json()
        now[0] += 100   # onay t=1600
        res = approve(client, data)
        assert res.status_code == 200
        header = res.headers["set-cookie"]
        assert _set_cookie_value(res) == issued  # aynı oturum değeri
        assert f"Max-Age={SESSION_TTL_SECONDS}" in header
        assert "HttpOnly" in header and "Path=/v1/business/production" in header
        record = store.active[store.owner(issued)]
        # Kaydın son kullanma anı, yenilenen çerezin son kullanma anını aşmaz.
        assert record["expires"] <= now[0] + SESSION_TTL_SECONDS
        # Eski çerezin biteceği anın (t=1800) ötesinde kayıt hâlâ geçerli; yenilenen çerezle erişim sürer.
        now[0] += 400   # t=2000 > eski çerez sonu
        aid = res.json()["approval_id"]
        ok = client.post("/v1/business/production/decision/solve",
                         json={"approval_id": aid, "solver": "exact_reference"})
        assert ok.status_code == 200
