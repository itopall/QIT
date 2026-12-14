"""#467 (K1 #361'den ayrı iş): çözüm kuyruğunda canlı sıra numarası.

Kabul ölçütleri: kuyruktaki istek için uç doğru sırayı döner, öndeki çözüm bitince sıra azalır, çözüm başlayınca
``running`` olur; kimlik modu açıkken kullanıcı yalnız kendi jetonunu görür (başkasının jetonu, bilinmeyen jeton ve
geçersiz biçim aynı 404); ``QIT_HTTP_SOLVER_QUEUE_MAX=0`` iken davranış bozulmaz; jeton istek bitince silinir.

#408 testlerinin sahte saat, sahte zamanlayıcı ve kapılı ``execute`` düzeni kullanılır (gerçek bekleme yok).
"""
from __future__ import annotations

import asyncio
import json
import re
import uuid
from pathlib import Path

import pytest

from qit_solver import api
from qit_solver.http_execution import ExecutionFailure, QueueTicket
from test_408_solver_queue import (  # noqa: F401 (http_env fixture'ı)
    PROBLEM, _client, http_env, make_admission, settle,
)

ROOT = Path(__file__).resolve().parents[1]


def token() -> str:
    return uuid.uuid4().hex


class Holder:
    def __init__(self, admission, user=None, tok=None, *, max_active=1, queue_max=5, wait_seconds=60.0):
        self.kwargs = dict(max_active=max_active, queue_max=queue_max, wait_seconds=wait_seconds)
        self.admission, self.user, self.token = admission, user, tok
        self.ticket = QueueTicket()
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.task = asyncio.create_task(self._run())

    async def _run(self):
        async with self.admission.slot(self.user, ticket=self.ticket, token=self.token, **self.kwargs):
            self.entered.set()
            await self.release.wait()
        return "done"


# ==============================================================================
# 1. SolverAdmission.position birim testleri
# ==============================================================================

def test_position_advances_as_queue_drains():
    async def scenario():
        admission, _, _ = make_admission()
        a, b, c = token(), token(), token()
        first = Holder(admission, tok=a)
        await settle()
        second, third = Holder(admission, tok=b), Holder(admission, tok=c)
        await settle()
        assert admission.position(a, None) == {"state": "running"}
        assert admission.position(b, None) == {"state": "queued", "position": 1, "queued_ahead": 0}
        assert admission.position(c, None) == {"state": "queued", "position": 2, "queued_ahead": 1}
        first.release.set()
        await settle()
        assert admission.position(a, None) is None  # biten isteğin jetonu silindi
        assert admission.position(b, None) == {"state": "running"}
        assert admission.position(c, None) == {"state": "queued", "position": 1, "queued_ahead": 0}
        second.release.set()
        await settle()
        assert admission.position(c, None) == {"state": "running"}
        third.release.set()
        await asyncio.gather(first.task, second.task, third.task)
        assert admission._tokens == {}

    asyncio.run(scenario())


def test_position_is_owner_scoped():
    async def scenario():
        admission, _, _ = make_admission()
        a, b = token(), token()
        alice = Holder(admission, "alice", a)
        bob = Holder(admission, "bob", b)
        await settle()
        assert admission.position(a, "alice") == {"state": "running"}
        assert admission.position(b, "bob") == {"state": "queued", "position": 1, "queued_ahead": 0}
        # Başka kullanıcı ve kimliksiz sorgu, jetonu bilse bile göremez.
        assert admission.position(b, "alice") is None and admission.position(b, None) is None
        assert admission.position(a, "bob") is None
        alice.release.set()
        bob.release.set()
        await asyncio.gather(alice.task, bob.task)

    asyncio.run(scenario())


def test_in_use_token_is_not_overwritten_by_another_request():
    async def scenario():
        admission, _, _ = make_admission()
        shared = token()
        alice = Holder(admission, "alice", shared, max_active=2)
        await settle()
        bob = Holder(admission, "bob", shared, max_active=2)
        await settle()
        assert bob.entered.is_set()  # çakışan jeton isteği engellemez, yalnız kaydedilmez
        assert admission.position(shared, "alice") == {"state": "running"}
        assert admission.position(shared, "bob") is None
        bob.release.set()
        await bob.task
        assert admission.position(shared, "alice") == {"state": "running"}  # bob bitince alice'in kaydı silinmedi
        alice.release.set()
        await alice.task
        assert admission._tokens == {}

    asyncio.run(scenario())


def test_rejected_requests_register_no_token():
    async def scenario():
        admission, _, _ = make_admission()
        running = Holder(admission, "alice", token(), queue_max=0)
        await settle()
        busy, limited = token(), token()
        with pytest.raises(ExecutionFailure) as full:
            async with admission.slot("bob", max_active=1, queue_max=0, wait_seconds=60, token=busy):
                pass
        with pytest.raises(ExecutionFailure) as same_user:
            async with admission.slot("alice", max_active=1, queue_max=5, wait_seconds=60, token=limited):
                pass
        assert (full.value.kind, same_user.value.kind) == ("busy", "user_limit")
        assert admission.position(busy, "bob") is None and admission.position(limited, "alice") is None
        assert len(admission._tokens) == 1
        running.release.set()
        await running.task

    asyncio.run(scenario())


def test_token_cleared_after_queue_timeout_and_cancel():
    async def scenario():
        admission, clock, timer = make_admission()
        first = Holder(admission, tok=token())
        await settle()
        timed, cancelled = token(), token()
        waiting = Holder(admission, tok=timed)
        await settle()
        timer.fire(clock)
        await settle()
        assert isinstance(waiting.task.exception(), ExecutionFailure)
        assert admission.position(timed, None) is None
        gone = Holder(admission, tok=cancelled)
        await settle()
        assert admission.position(cancelled, None)["state"] == "queued"
        gone.task.cancel()
        await settle()
        assert admission.position(cancelled, None) is None
        first.release.set()
        await first.task
        assert admission._tokens == {}

    asyncio.run(scenario())


# ==============================================================================
# 2. HTTP testleri
# ==============================================================================

async def _post(user, tok=None):
    headers = {api.QUEUE_TOKEN_HEADER: tok} if tok else {}
    async with _client(user) as client:
        return await client.post("/v1/solve", json={"problem": PROBLEM}, headers=headers)


async def _get(user, tok):
    async with _client(user) as client:
        return await client.get(f"/v1/solver/queue/{tok}")


def test_http_position_progress_and_identity_isolation(monkeypatch, http_env):
    monkeypatch.setenv("QIT_IDENTITY_MODE", "proxy")
    _, _, _, gate = http_env
    a, b = token(), token()

    async def scenario():
        first = asyncio.create_task(_post("alice", a))
        await settle(50)
        second = asyncio.create_task(_post("bob", b))
        await settle(50)
        seen = {
            "alice_own": await _get("alice", a),
            "bob_own": await _get("bob", b),
            "alice_on_bob": await _get("alice", b),
            "unknown": await _get("alice", token()),
            "malformed": await _get("alice", "kisa"),
        }
        # Yalnız alice'i bitir: bob kendi çağrısında yeni olayı bekler.
        alice_gate, gate.release = gate.release, asyncio.Event()
        alice_gate.set()
        await first
        await settle(50)
        seen["bob_after"] = await _get("bob", b)
        gate.release.set()
        await second
        seen["bob_done"] = await _get("bob", b)
        return seen

    seen = asyncio.run(scenario())
    assert seen["alice_own"].status_code == 200 and seen["alice_own"].json() == {"state": "running"}
    assert seen["bob_own"].json() == {"state": "queued", "position": 1, "queued_ahead": 0}
    assert seen["bob_own"].headers["cache-control"] == "no-store"
    # Başkasının jetonu, bilinmeyen jeton ve biçimsiz jeton ayırt edilemez.
    bodies = {seen[k].content for k in ("alice_on_bob", "unknown", "malformed", "bob_done")}
    assert {seen[k].status_code for k in ("alice_on_bob", "unknown", "malformed", "bob_done")} == {404}
    assert len(bodies) == 1
    assert json.loads(bodies.pop())["error"]["code"] == "queue_token_not_found"
    assert seen["bob_after"].json() == {"state": "running"}


def test_http_queue_disabled_keeps_behaviour(monkeypatch, http_env):
    monkeypatch.setenv("QIT_IDENTITY_MODE", "proxy")
    monkeypatch.setenv("QIT_HTTP_SOLVER_QUEUE_MAX", "0")
    _, _, _, gate = http_env
    a, b = token(), token()

    async def scenario():
        first = asyncio.create_task(_post("alice", a))
        await settle(50)
        rejected = await _post("bob", b)
        running, after = await _get("alice", a), await _get("bob", b)
        gate.release.set()
        await first
        return rejected, running, after

    rejected, running, after = asyncio.run(scenario())
    assert rejected.status_code == 503 and rejected.json()["error"]["details"] == {"reason": "queue_full"}
    assert running.json() == {"state": "running"}
    assert after.status_code == 404


def test_http_identity_off_and_bad_header_do_not_break_solve(monkeypatch, http_env):
    monkeypatch.setenv("QIT_IDENTITY_MODE", "off")
    admission, _, _, gate = http_env
    a = token()

    async def scenario():
        first = asyncio.create_task(_post(None, a))
        malformed = asyncio.create_task(_post(None, "x" * 200))
        await settle(50)
        position = await _get(None, a)
        gate.release.set()
        return position, await first, await malformed

    position, first, malformed = asyncio.run(scenario())
    assert position.json()["state"] in ("running", "queued")
    assert first.status_code == malformed.status_code == 500  # sahte execute; biçimsiz başlık isteği reddettirmez
    assert gate.started == 2 and admission._tokens == {}


def test_web_client_sends_token_and_announces_position():
    app_js = (ROOT / "qit_solver/web/app.js").read_text()
    allocation_js = (ROOT / "qit_solver/web/business_allocation.js").read_text()
    html = (ROOT / "qit_solver/web/index.html").read_text()
    assert "X-QIT-Queue-Token" in app_js and "/v1/solver/queue/" in app_js
    assert allocation_js.count("QITSolveQueue") >= 2
    assert re.search(r'id="solve-queue-status"[^>]*aria-live="polite"', html)
