"""#408 (K1 #361): çözüm kuyruğu ve kullanıcı başına tek eşzamanlı çözüm.

Kabul ölçütleri: kuyruğa giriş ve sırayla çıkış; bekleme zaman aşımı; kuyruk doluyken 503; bağlantı kapanınca
kuyruktan düşme ve slot sızıntısı olmaması; aynı kullanıcının ikinci isteğinin reddi (çalışırken ve kuyruktayken);
farklı kullanıcıların birbirini engellememesi; kimlik modu kapalıyken kullanıcı sınırının uygulanmaması.

Zaman bağımlı her şey sahte saat ve elle tetiklenen sahte zamanlayıcıyla sınanır (gerçek bekleme yok;
``wallclock`` işareti gerekmez). HTTP testleri tek olay döngüsünde ``httpx.ASGITransport`` ile koşar.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from pathlib import Path

import httpx
import pytest

from qit_solver import api, observability
from qit_solver.http_execution import (
    MAX_TIMEOUT_LIMIT_SECONDS, QUEUE_WAIT_LIMIT_SECONDS, ExecutionConfig, ExecutionFailure, QueueTicket, SolverAdmission, SolverCapacity,
)

ROOT = Path(__file__).resolve().parents[1]
NGINX = ROOT / "deploy/pilot/nginx-qit-pilot.conf"
PROBLEM = json.loads((ROOT / "examples/resource_allocation_sample.json").read_text())
SOCK = "/run/qit/a/qit.sock"
QUEUE_ENV = ("QIT_HTTP_SOLVER_MAX_ACTIVE", "QIT_HTTP_SOLVER_QUEUE_MAX", "QIT_HTTP_SOLVER_QUEUE_WAIT_SECONDS")


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class FakeTimer:
    """``call_later`` yerine geçer; geri çağrılar yalnız ``fire`` ile çalışır."""

    class Handle:
        def __init__(self, delay, callback):
            self.delay, self.callback, self.cancelled = delay, callback, False

        def cancel(self):
            self.cancelled = True

    def __init__(self):
        self.handles: list[FakeTimer.Handle] = []

    def __call__(self, delay, callback):
        handle = FakeTimer.Handle(delay, callback)
        self.handles.append(handle)
        return handle

    def pending(self):
        return [h for h in self.handles if not h.cancelled]

    def fire(self, clock: FakeClock | None = None):
        for handle in self.pending():
            if clock is not None:
                clock.now += handle.delay
            handle.cancel()
            handle.callback()


def make_admission(slots: SolverCapacity | None = None):
    clock, timer = FakeClock(), FakeTimer()
    return SolverAdmission(slots or SolverCapacity(), clock=clock, timer=timer), clock, timer


async def settle(rounds: int = 10):
    for _ in range(rounds):
        await asyncio.sleep(0)


class Holder:
    """Slot içinde bir olay gelene kadar bekleyen istek."""

    def __init__(self, admission, user=None, *, max_active=1, queue_max=5, wait_seconds=60.0):
        self.admission, self.user = admission, user
        self.kwargs = dict(max_active=max_active, queue_max=queue_max, wait_seconds=wait_seconds)
        self.ticket = QueueTicket()
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.task = asyncio.create_task(self._run())

    async def _run(self):
        async with self.admission.slot(self.user, ticket=self.ticket, **self.kwargs):
            self.entered.set()
            await self.release.wait()
        return "done"


# ==============================================================================
# 1. SolverAdmission birim testleri
# ==============================================================================

def test_fifo_queue_order_and_slot_handoff():
    async def scenario():
        slots = SolverCapacity()
        admission, _, _ = make_admission(slots)
        first = Holder(admission)
        await settle()
        second, third = Holder(admission), Holder(admission)
        await settle()
        assert first.entered.is_set() and not second.entered.is_set() and not third.entered.is_set()
        assert (first.ticket.outcome, second.ticket.outcome, third.ticket.outcome) == ("immediate", "queued", "queued")
        assert (second.ticket.ahead, third.ticket.ahead) == (0, 1)
        assert admission.snapshot() == 2 and slots.snapshot() == 1
        first.release.set()
        await settle()
        assert second.entered.is_set() and not third.entered.is_set()
        assert slots.snapshot() == 1  # slot sıradakine devredildi, sayaç düşmedi
        second.release.set()
        await settle()
        assert third.entered.is_set()
        third.release.set()
        assert await asyncio.gather(first.task, second.task, third.task) == ["done"] * 3
        assert slots.snapshot() == 0 and admission.snapshot() == 0

    asyncio.run(scenario())


def test_new_arrival_cannot_jump_queue_while_waiters_exist():
    async def scenario():
        slots = SolverCapacity()
        admission, _, _ = make_admission(slots)
        holder = Holder(admission, max_active=2)
        waiter = Holder(admission, max_active=1)  # max_active=1 ile sıraya girer
        await settle()
        assert waiter.ticket.outcome == "queued"
        late = Holder(admission, max_active=2)  # boş slot olsa bile sıra varken öne geçmez
        await settle()
        assert late.ticket.outcome == "queued" and late.ticket.ahead == 1
        for h in (holder, waiter, late):
            h.release.set()
        await asyncio.gather(holder.task, waiter.task, late.task)
        assert slots.snapshot() == 0

    asyncio.run(scenario())


def test_queue_wait_timeout_returns_queue_timeout_without_slot_leak():
    async def scenario():
        slots = SolverCapacity()
        admission, clock, timer = make_admission(slots)
        holder = Holder(admission)
        await settle()
        waiter = Holder(admission, wait_seconds=60.0)
        await settle()
        assert [h.delay for h in timer.pending()] == [60.0]
        timer.fire(clock)
        await settle()
        with pytest.raises(ExecutionFailure) as exc:
            await waiter.task
        assert exc.value.kind == "queue_timeout"
        assert waiter.ticket.outcome == "queue_timeout" and waiter.ticket.wait_ms == 60000.0
        assert admission.snapshot() == 0 and slots.snapshot() == 1
        holder.release.set()
        await holder.task
        assert slots.snapshot() == 0

    asyncio.run(scenario())


def test_granted_waiter_cancels_its_timer():
    async def scenario():
        admission, clock, timer = make_admission()
        holder = Holder(admission)
        await settle()
        waiter = Holder(admission)
        await settle()
        clock.now += 12.5
        holder.release.set()
        await settle()
        assert waiter.entered.is_set() and timer.pending() == []
        assert waiter.ticket.wait_ms == 12500.0
        waiter.release.set()
        await asyncio.gather(holder.task, waiter.task)

    asyncio.run(scenario())


@pytest.mark.parametrize("queue_max", [0, 2])
def test_full_queue_rejects_as_busy(queue_max):
    async def scenario():
        slots = SolverCapacity()
        admission, _, _ = make_admission(slots)
        holders = [Holder(admission, queue_max=queue_max) for _ in range(1 + queue_max)]
        await settle()
        ticket = QueueTicket()
        with pytest.raises(ExecutionFailure) as exc:
            async with admission.slot(None, max_active=1, queue_max=queue_max, wait_seconds=60, ticket=ticket):
                pass
        assert exc.value.kind == "busy" and ticket.outcome == "queue_full"
        assert admission.snapshot() == queue_max
        for h in holders:
            h.release.set()
            await settle()
        await asyncio.gather(*(h.task for h in holders))
        assert slots.snapshot() == 0

    asyncio.run(scenario())


def test_cancelled_waiter_leaves_queue_and_holds_no_slot():
    async def scenario():
        slots = SolverCapacity()
        admission, _, timer = make_admission(slots)
        holder = Holder(admission)
        await settle()
        gone, next_one = Holder(admission), Holder(admission)
        await settle()
        gone.task.cancel()
        await settle()
        with pytest.raises(asyncio.CancelledError):
            await gone.task
        assert gone.ticket.outcome == "cancelled_in_queue"
        assert admission.snapshot() == 1 and len(timer.pending()) == 1
        holder.release.set()
        await settle()
        assert next_one.entered.is_set()
        next_one.release.set()
        await asyncio.gather(holder.task, next_one.task)
        assert slots.snapshot() == 0 and admission.snapshot() == 0

    asyncio.run(scenario())


def test_cancel_racing_with_grant_passes_slot_on():
    """Slot devredildiği anda bekleyen iptal edilirse slot kaybolmaz, sıradakine geçer."""
    async def scenario():
        slots = SolverCapacity()
        admission, _, _ = make_admission(slots)
        holder = Holder(admission)
        await settle()
        racer, next_one = Holder(admission), Holder(admission)
        await settle()
        holder.release.set()
        await asyncio.sleep(0)  # holder slotu bırakır; _grant henüz çalışmadı
        racer.task.cancel()
        await settle()
        with pytest.raises(asyncio.CancelledError):
            await racer.task
        assert next_one.entered.is_set()
        next_one.release.set()
        await asyncio.gather(holder.task, next_one.task)
        assert slots.snapshot() == 0 and admission.snapshot() == 0

    asyncio.run(scenario())


def test_same_user_rejected_while_running_and_while_queued():
    async def scenario():
        slots = SolverCapacity()
        admission, _, _ = make_admission(slots)
        running = Holder(admission, "alice")
        queued = Holder(admission, "bob")
        await settle()
        assert running.ticket.outcome == "immediate" and queued.ticket.outcome == "queued"
        for user in ("alice", "bob"):  # alice çalışıyor, bob sırada
            ticket = QueueTicket()
            with pytest.raises(ExecutionFailure) as exc:
                async with admission.slot(user, max_active=1, queue_max=5, wait_seconds=60, ticket=ticket):
                    pass
            assert exc.value.kind == "user_limit" and ticket.outcome == "user_limit"
        assert admission.snapshot() == 1  # ret kuyruğa girmez
        other = Holder(admission, "carol")  # farklı kullanıcı engellenmez (sıraya girer)
        await settle()
        assert other.ticket.outcome == "queued"
        for h in (running, queued, other):
            h.release.set()
            await settle()
        await asyncio.gather(running.task, queued.task, other.task)
        assert not admission.user_active("alice") and not admission.user_active("bob")
        again = Holder(admission, "alice")  # bittikten sonra yeniden çözebilir
        await settle()
        assert again.ticket.outcome == "immediate"
        again.release.set()
        await again.task

    asyncio.run(scenario())


def test_user_counter_cleared_after_timeout_and_cancel():
    async def scenario():
        admission, clock, timer = make_admission()
        holder = Holder(admission, "alice")
        timed, cancelled = Holder(admission, "bob"), Holder(admission, "carol")
        await settle()
        cancelled.task.cancel()
        timer.fire(clock)
        await settle()
        for task in (timed.task, cancelled.task):
            with pytest.raises((ExecutionFailure, asyncio.CancelledError)):
                await task
        assert not admission.user_active("bob") and not admission.user_active("carol")
        holder.release.set()
        await holder.task
        assert not admission.user_active("alice")

    asyncio.run(scenario())


def test_anonymous_requests_have_no_user_limit():
    async def scenario():
        admission, _, _ = make_admission()
        a, b = Holder(admission, None, max_active=2), Holder(admission, None, max_active=2)
        await settle()
        assert a.entered.is_set() and b.entered.is_set()
        a.release.set()
        b.release.set()
        await asyncio.gather(a.task, b.task)

    asyncio.run(scenario())


def test_queue_configuration_defaults_and_validation(monkeypatch):
    for name in QUEUE_ENV:
        monkeypatch.delenv(name, raising=False)
    config = ExecutionConfig.from_environment()
    assert (config.queue_max, config.queue_wait_seconds) == (5, 60.0)
    for name, value in (("QIT_HTTP_SOLVER_QUEUE_MAX", "-1"), ("QIT_HTTP_SOLVER_QUEUE_MAX", "51"),
                        ("QIT_HTTP_SOLVER_QUEUE_WAIT_SECONDS", "0"), ("QIT_HTTP_SOLVER_QUEUE_WAIT_SECONDS", "76"),
                        ("QIT_HTTP_SOLVER_QUEUE_WAIT_SECONDS", "nan")):
        monkeypatch.setenv(name, value)
        with pytest.raises(ValueError):
            ExecutionConfig.from_environment()
        monkeypatch.delenv(name)
    monkeypatch.setenv("QIT_HTTP_SOLVER_QUEUE_MAX", "0")
    assert ExecutionConfig.from_environment().queue_max == 0


# ==============================================================================
# 2. HTTP katmanı (tek olay döngüsü, sahte execute)
# ==============================================================================

class _UnixSocketScope:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            scope = dict(scope, server=(SOCK, None), client=None)
        await self.app(scope, receive, send)


class GatedExecute:
    """``api.execute`` yerine: her çağrı ``release`` olayına kadar bekler."""

    def __init__(self):
        self.started = 0
        self.release = asyncio.Event()
        self.kwargs: list[dict] = []

    async def __call__(self, kind, problem, **kwargs):
        self.started += 1
        self.kwargs.append(kwargs)
        await self.release.wait()
        raise ExecutionFailure("crash")  # gövde içeriği önemsiz; olay ve sıra sınanır


class _Events(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines: list[str] = []

    def emit(self, record):
        self.lines.append(record.getMessage())

    def solves(self):
        return [r for r in map(json.loads, self.lines) if r["event"] == "solve"]


@pytest.fixture
def events():
    handler = _Events()
    observability._event_logger.addHandler(handler)
    yield handler
    observability._event_logger.removeHandler(handler)


@pytest.fixture
def http_env(monkeypatch):
    admission, clock, timer = make_admission(api.admission._slots)
    monkeypatch.setattr(api, "admission", admission)
    monkeypatch.setenv("QIT_HTTP_SOLVER_MAX_ACTIVE", "1")
    monkeypatch.setenv("QIT_HTTP_SOLVER_QUEUE_MAX", "1")
    monkeypatch.delenv("QIT_HTTP_SOLVER_QUEUE_WAIT_SECONDS", raising=False)
    monkeypatch.delenv("QIT_HTTP_SOLVER_RETRY_AFTER_SECONDS", raising=False)
    for name in ("QIT_TRUST_PROXY_HEADERS", "QIT_ALLOWED_HOSTS", "QIT_ALLOWED_ORIGINS"):
        monkeypatch.delenv(name, raising=False)
    gate = GatedExecute()
    monkeypatch.setattr(api, "execute", gate)
    yield admission, clock, timer, gate
    assert api.admission._slots.snapshot() == 0


def _client(user: str | None):
    headers = {"X-QIT-User": user} if user else {}
    transport = httpx.ASGITransport(app=_UnixSocketScope(api.app))
    return httpx.AsyncClient(transport=transport, base_url="http://localhost", headers=headers)


async def _post(user: str | None):
    async with _client(user) as client:
        return await client.post("/v1/solve", json={"problem": PROBLEM})


def test_http_same_user_gets_409_other_user_queues(monkeypatch, http_env, events):
    monkeypatch.setenv("QIT_IDENTITY_MODE", "proxy")
    admission, _, _, gate = http_env

    async def scenario():
        first = asyncio.create_task(_post("alice"))
        await settle(50)
        assert gate.started == 1 and gate.kwargs[0]["slot_held"] is True
        second = await _post("alice")
        other = asyncio.create_task(_post("bob"))
        await settle(50)
        assert admission.snapshot() == 1  # bob sırada; alice'in ikinci isteği sıraya girmedi
        gate.release.set()
        return await first, second, await other

    first, second, other = asyncio.run(scenario())
    assert second.status_code == 409
    error = second.json()["error"]
    assert error["code"] == "solve_in_progress" and "Önceki çözümünüz" in error["message"]
    assert "retry-after" not in second.headers
    assert first.status_code == other.status_code == 500  # sahte execute "crash" döner; ikisi de yürütüldü
    assert gate.started == 2
    by_outcome = {r["queue_outcome"]: r for r in events.solves()}
    assert by_outcome["user_limit"]["outcome"] == "user_limit" and by_outcome["user_limit"]["status"] == 409
    assert by_outcome["queued"]["queued_ahead"] == 0 and by_outcome["queued"]["queue_max"] == 1
    assert by_outcome["immediate"]["queue_wait_ms"] == 0.0
    assert all(r["user_hash"] for r in events.solves())


def test_http_identity_off_has_no_user_limit(monkeypatch, http_env, events):
    monkeypatch.setenv("QIT_IDENTITY_MODE", "off")
    monkeypatch.setenv("QIT_HTTP_SOLVER_MAX_ACTIVE", "2")
    _, _, _, gate = http_env

    async def scenario():
        tasks = [asyncio.create_task(_post(None)) for _ in range(2)]
        await settle(50)
        started = gate.started
        gate.release.set()
        return started, await asyncio.gather(*tasks)

    started, responses = asyncio.run(scenario())
    assert started == 2 and [r.status_code for r in responses] == [500, 500]
    assert {r["queue_outcome"] for r in events.solves()} == {"immediate"}


def test_http_queue_full_and_queue_timeout_are_503_solver_busy(monkeypatch, http_env, events):
    monkeypatch.setenv("QIT_IDENTITY_MODE", "off")
    _, clock, timer, gate = http_env

    async def scenario():
        running = asyncio.create_task(_post(None))
        await settle(50)
        waiting = asyncio.create_task(_post(None))
        await settle(50)
        full = await _post(None)
        timer.fire(clock)
        timed_out = await waiting
        gate.release.set()
        await running
        return full, timed_out

    full, timed_out = asyncio.run(scenario())
    for response, reason in ((full, "queue_full"), (timed_out, "queue_timeout")):
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "solver_busy"
        assert response.json()["error"]["details"] == {"reason": reason}
        assert response.headers["Retry-After"] == "5"
    assert gate.started == 1
    busy = [r for r in events.solves() if r["status"] == 503]
    assert sorted(r["queue_outcome"] for r in busy) == ["queue_full", "queue_timeout"]
    assert {r["outcome"] for r in busy} == {"busy"}  # K4 S1 analizi outcome=busy bekler
    assert [r["queue_wait_ms"] for r in busy if r["queue_outcome"] == "queue_timeout"] == [60000.0]


def test_http_disconnect_while_queued_drops_request(monkeypatch, http_env, events):
    monkeypatch.setenv("QIT_IDENTITY_MODE", "proxy")
    admission, _, _, gate = http_env

    async def scenario():
        running = asyncio.create_task(_post("alice"))
        await settle(50)
        waiting = asyncio.create_task(_post("bob"))
        await settle(50)
        assert admission.snapshot() == 1
        waiting.cancel()  # istemci bağlantıyı kapattı
        await settle(50)
        assert admission.snapshot() == 0 and not admission.user_active("bob")
        gate.release.set()
        await running
        assert gate.started == 1
        again = asyncio.create_task(_post("bob"))  # bob yeniden gönderebilir, slot sızmadı
        await settle(50)
        assert gate.started == 2
        await again

    asyncio.run(scenario())
    assert api.admission._slots.snapshot() == 0


def test_execute_without_admission_keeps_immediate_busy(monkeypatch):
    """Doğrudan ``execute`` çağrısı (kuyruksuz yol) dolu kapasitede anında ``busy`` verir."""
    from qit_solver import http_execution

    monkeypatch.setenv("QIT_HTTP_SOLVER_MAX_ACTIVE", "1")
    assert http_execution.capacity.acquire(1)
    try:
        with pytest.raises(ExecutionFailure) as exc:
            asyncio.run(http_execution.execute("solve", {}))
        assert exc.value.kind == "busy"
    finally:
        http_execution.capacity.release()


# ==============================================================================
# 3. /ready ve nginx
# ==============================================================================

@pytest.mark.parametrize("active,queued,queue_max,expected", [
    (1, 0, 0, True), (1, 1, 1, True), (1, 0, 1, False), (0, 0, 0, False), (1, 0, None, False)])
def test_ready_queue_full_flag(tmp_path, active, queued, queue_max, expected):
    observability.reset_ready_state()

    async def probe():
        return True

    code, body = asyncio.run(observability.readiness(
        probe=probe, capacity_snapshot=lambda: (active, 1), queue_snapshot=lambda: (queued, queue_max),
        cgroup_root=str(tmp_path / "x"), self_cgroup=str(tmp_path / "y"), status_path=str(tmp_path / "z"),
        disk_path=str(tmp_path)))
    observability.reset_ready_state()
    assert code == 200 and body["queue_full"] is expected
    assert body["saturated"] is (active >= 1)


def test_nginx_read_timeout_covers_queue_wait_plus_solver_ceiling():
    text = NGINX.read_text()
    read = int(re.search(r"^\s*proxy_read_timeout\s+(\d+)s;", text, re.M).group(1))
    send = int(re.search(r"^\s*proxy_send_timeout\s+(\d+)s;", text, re.M).group(1))
    defaults = ExecutionConfig()
    assert read > defaults.queue_wait_seconds + defaults.max_timeout_seconds
    assert read > QUEUE_WAIT_LIMIT_SECONDS + MAX_TIMEOUT_LIMIT_SECONDS  # en kötü yapılandırma da kapsanır
    # #412: zaman aşımı askıda kalmış örneği gösterir; en kötü meşru süreden çok uzun tutulmaz.
    assert read <= QUEUE_WAIT_LIMIT_SECONDS + MAX_TIMEOUT_LIMIT_SECONDS + 15
    assert send >= read
