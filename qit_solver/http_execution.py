"""Bounded subprocess execution for every HTTP solver path."""
from __future__ import annotations

import asyncio
import json
import os
import signal
import sys
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, AsyncIterator, Callable

from qit_solver.oom_priority import prefer_oom_victim
from qit_solver.subprocess_env import child_environment


@dataclass(frozen=True)
class ExecutionConfig:
    timeout_seconds: float = 30.0
    max_timeout_seconds: float = 40.0
    memory_mb: int = 1024  # #448: 2 iş parçacıklı CP-SAT sanal adres tepesi ~605 MiB; sahip kararı 1 GiB
    max_active: int = 2
    # #408: örnek başına çözüm kuyruğu. queue_max=0 kuyruğu kapatır (kapasite doluysa anında 503).
    queue_max: int = 5
    queue_wait_seconds: float = 60.0

    @classmethod
    def from_environment(cls) -> "ExecutionConfig":
        config = cls(float(os.getenv("QIT_HTTP_SOLVER_TIMEOUT_SECONDS", "30")),
                     float(os.getenv("QIT_HTTP_SOLVER_MAX_TIMEOUT_SECONDS", "40")),
                     int(os.getenv("QIT_HTTP_SOLVER_MEMORY_MB", "1024")),
                     int(os.getenv("QIT_HTTP_SOLVER_MAX_ACTIVE", "2")),
                     int(os.getenv("QIT_HTTP_SOLVER_QUEUE_MAX", "5")),
                     float(os.getenv("QIT_HTTP_SOLVER_QUEUE_WAIT_SECONDS", "60")))
        if (not 0 < config.timeout_seconds <= config.max_timeout_seconds or
                not 0 < config.max_timeout_seconds <= MAX_TIMEOUT_LIMIT_SECONDS or config.memory_mb < 128 or config.max_active < 1 or
                not 0 <= config.queue_max <= QUEUE_MAX_LIMIT or
                not 0 < config.queue_wait_seconds <= QUEUE_WAIT_LIMIT_SECONDS):
            raise ValueError("Invalid HTTP solver execution configuration")
        return config


# Kuyruk ve çözüm süresi değerlerinin üst sınırları. nginx proxy_read_timeout (120 s), izin verilen en uzun
# bekleme ile çözüm süresi sert tavanının toplamından (75 + 40 = 115 s) büyük olmalıdır; aksi hâlde nginx 504
# üretir ve max_fails=1 örneği devre dışı bırakır (bkz. deploy/pilot/nginx-qit-pilot.conf). Bu iki tavandan
# birini artırmak nginx'i de değiştirir.
QUEUE_MAX_LIMIT = 50
QUEUE_WAIT_LIMIT_SECONDS = 75.0
# #412: QIT_HTTP_SOLVER_TIMEOUT_SECONDS'ın (varsayılan 30 s) yapılandırmayla çıkarılabileceği sert üst sınır
# (sahip kararı 40 s; önceki değer 120 s). İstemci bu süreyi isteyemez; istek time_limit tavanı ayrıdır.
MAX_TIMEOUT_LIMIT_SECONDS = 40.0

# #372 (K4 yerel ön prova R1): istemci CP-SAT süre sınırı vermediğinde kütüphane varsayılanı 30 s'dir ve
# QIT_HTTP_SOLVER_TIMEOUT_SECONDS'ın varsayılanına (30 s) eşittir; alt süreç başlatma, model kurma, bağımsız
# doğrulama ve JSON yazımı bu süreye eklenince üst süreç çocuğu öldürür, CP-SAT'ın bulduğu çözüm kaybolur ve
# istek 504 ile biter. HTTP yolunda varsayılan süre sınırı bu yüzden yürütme süresinin kalanından türetilir.
# Bu sabit sahip kararı değil, uygulama payıdır (yerel 120x8 ölçümünde ek yük ~0,25 s).
HTTP_SOLVER_TIME_RESERVE_SECONDS = 5.0


def default_cp_sat_time_limit(timeout_seconds: float, solves: int = 1) -> float:
    """İstemci ``time_limit`` vermediğinde HTTP alt sürecinde CP-SAT'a verilecek süre sınırı (sn).

    Yürütme süresinden en az ``HTTP_SOLVER_TIME_RESERVE_SECONDS`` (kısa sürelerde sürenin yarısı) pay ayrılır,
    kalan ardışık ``solves`` çözüme bölünür ve CP-SAT kütüphane varsayılanını aşmaz. İstemcinin açıkça verdiği
    ``time_limit`` bu işlevden etkilenmez.
    """
    from qit_solver.constants import DEFAULT_CP_SAT_TIME_LIMIT
    if not (timeout_seconds > 0) or solves < 1:
        raise ValueError("timeout_seconds must be positive and solves >= 1")
    usable = max(timeout_seconds - HTTP_SOLVER_TIME_RESERVE_SECONDS, timeout_seconds / 2.0)
    return min(DEFAULT_CP_SAT_TIME_LIMIT, usable / solves)


class ExecutionFailure(Exception):
    def __init__(self, kind: str):
        self.kind = kind


class SolverCapacity:
    def __init__(self):
        self.lock = threading.Lock()
        self.active = 0

    def acquire(self, limit: int) -> bool:
        with self.lock:
            if self.active >= limit:
                return False
            self.active += 1
            return True

    def release(self) -> None:
        with self.lock:
            self.active -= 1

    def snapshot(self) -> int:
        """Anlık dolu slot sayısı (salt okunur; /ready ve olay günlüğü için)."""
        with self.lock:
            return self.active


capacity = SolverCapacity()


# ------------------------------------------------------------------------------
# #408: çözüm kuyruğu ve kullanıcı başına tek eşzamanlı çözüm (örnek başına, süreç içi)
# ------------------------------------------------------------------------------
@dataclass
class QueueTicket:
    """Bir çözüm isteğinin kuyruk kaydı; olay günlüğü için doldurulur.

    ``outcome``: ``none`` (kuyruğa hiç gelmedi, ör. yapılandırma hatası), ``immediate``, ``queued``,
    ``queue_full``, ``queue_timeout``, ``user_limit``, ``cancelled_in_queue``.
    """
    outcome: str = "none"
    wait_ms: float = 0.0
    ahead: int = 0


class _Waiter:
    __slots__ = ("future", "state", "handle")

    def __init__(self, future: asyncio.Future):
        self.future = future
        # waiting -> granted -> owned (slot sahibi) | abandoned | timed_out
        self.state = "waiting"
        self.handle: Any = None


Timer = Callable[[float, Callable[[], None]], Any]


class SolverAdmission:
    """Çözüm slotlarına FIFO giriş: kapasite doluysa istek bağlantı açıkken sırada bekler.

    * Slot sayacı ``slots`` (``capacity``) ile paylaşılır; biten çözüm slotu sıradakine doğrudan devreder,
      böylece sıra varken yeni gelen öne geçemez.
    * Kullanıcı başına sayaç çalışan + kuyruktaki istekleri sayar; ``user=None`` (kimlik modu kapalı) sayılmaz.
    * ``clock`` ve ``timer`` testlerde sahte saatle değiştirilir (gerçek bekleme yok).
    * Bekleyen iptal edilirse (istemci koptu) kuyruktan düşer; slot verilmişse hemen sıradakine geçer.
    """

    def __init__(self, slots: SolverCapacity, *, clock: Callable[[], float] = time.monotonic,
                 timer: Timer | None = None):
        self._slots = slots
        self._lock = threading.Lock()
        self._waiters: deque[_Waiter] = deque()
        self._users: dict[str, int] = {}
        # #467: canlı sıra numarası için istemci jetonu -> (sahip kullanıcı, bekleyen | None). Yalnız kuyruğa
        # alınan veya slot alan istek kaydedilir; istek bitince (her yoldan) silinir.
        self._tokens: dict[str, tuple[str | None, _Waiter | None]] = {}
        self._clock = clock
        self._timer = timer

    def snapshot(self) -> int:
        """Kuyruktaki bekleyen sayısı."""
        with self._lock:
            return len(self._waiters)

    def position(self, token: str, user: str | None) -> dict[str, Any] | None:
        """#467: jetonun kuyruk durumu; jeton yoksa veya başka kullanıcınınsa ``None``.

        Dönen bilgi yalnız isteğin kendisi ve önündeki bekleyen sayısıdır; arkasındakiler, toplam kuyruk ve
        başka kullanıcıların kimliği verilmez.
        """
        with self._lock:
            entry = self._tokens.get(token)
            if entry is None or entry[0] != user:
                return None
            waiter = entry[1]
            if waiter is None or waiter.state != "waiting":
                return {"state": "running"}
            try:
                ahead = self._waiters.index(waiter)
            except ValueError:  # pragma: no cover - bekleyen kuyrukta değilse state "waiting" kalmaz
                return {"state": "running"}
            return {"state": "queued", "position": ahead + 1, "queued_ahead": ahead}

    def user_active(self, user: str) -> bool:
        with self._lock:
            return self._users.get(user, 0) > 0

    def _schedule(self, delay: float, callback: Callable[[], None]) -> Any:
        if self._timer is not None:
            return self._timer(delay, callback)
        return asyncio.get_running_loop().call_later(delay, callback)

    def _release(self) -> None:
        """Slotu bırakır: sırada bekleyen varsa ona devreder, yoksa sayacı düşürür."""
        with self._lock:
            while self._waiters:
                waiter = self._waiters.popleft()
                if waiter.state == "waiting":
                    waiter.state = "granted"
                    waiter.future.get_loop().call_soon_threadsafe(self._grant, waiter)
                    return
            self._slots.release()

    def _grant(self, waiter: _Waiter) -> None:
        with self._lock:
            if waiter.state != "granted":
                return  # bekleyen bu arada vazgeçti; slotu _abandon zaten devretti
            waiter.state = "owned"
        if not waiter.future.done():
            waiter.future.set_result(None)
        # Gelecek iptal edildiyse görev CancelledError alır ve _abandon slotu bırakır.

    def _expire(self, waiter: _Waiter) -> None:
        with self._lock:
            if waiter.state != "waiting":
                return
            self._waiters.remove(waiter)
            waiter.state = "timed_out"
        if not waiter.future.done():
            waiter.future.set_exception(ExecutionFailure("queue_timeout"))

    def _abandon(self, waiter: _Waiter) -> None:
        holds_slot = False
        with self._lock:
            if waiter.state == "waiting":
                self._waiters.remove(waiter)
            elif waiter.state in ("granted", "owned"):
                holds_slot = True
            if waiter.state != "timed_out":
                waiter.state = "abandoned"
        if holds_slot:
            self._release()

    @asynccontextmanager
    async def slot(self, user: str | None, *, max_active: int, queue_max: int, wait_seconds: float,
                   ticket: QueueTicket | None = None, token: str | None = None) -> AsyncIterator[QueueTicket]:
        ticket = ticket if ticket is not None else QueueTicket()
        loop = asyncio.get_running_loop()
        waiter: _Waiter | None = None
        registered = False
        with self._lock:
            if user is not None and self._users.get(user, 0) > 0:
                ticket.outcome = "user_limit"
                raise ExecutionFailure("user_limit")
            if not self._waiters and self._slots.acquire(max_active):
                ticket.outcome = "immediate"
            elif len(self._waiters) >= queue_max:
                ticket.outcome = "queue_full"
                raise ExecutionFailure("busy")
            else:
                waiter = _Waiter(loop.create_future())
                ticket.ahead = len(self._waiters)
                ticket.outcome = "queued"
                self._waiters.append(waiter)
            if user is not None:
                self._users[user] = self._users.get(user, 0) + 1
            # Çakışan jeton (kullanımda) üzerine yazılmaz: başkasının kaydı ele geçirilemez.
            if token is not None and token not in self._tokens:
                self._tokens[token] = (user, waiter)
                registered = True
        try:
            if waiter is not None:
                started = self._clock()
                waiter.handle = self._schedule(wait_seconds, lambda: self._expire(waiter))
                try:
                    await waiter.future
                except ExecutionFailure:
                    ticket.outcome = "queue_timeout"
                    raise
                except BaseException:
                    ticket.outcome = "cancelled_in_queue"
                    self._abandon(waiter)
                    raise
                finally:
                    waiter.handle.cancel()
                    ticket.wait_ms = max(0.0, (self._clock() - started) * 1000.0)
            try:
                yield ticket
            finally:
                self._release()
        finally:
            if registered:
                with self._lock:
                    self._tokens.pop(token, None)
            if user is not None:
                with self._lock:
                    remaining = self._users.get(user, 0) - 1
                    if remaining > 0:
                        self._users[user] = remaining
                    else:
                        self._users.pop(user, None)


admission = SolverAdmission(capacity)


def queue_snapshot() -> tuple[int, int | None]:
    """(kuyrukta bekleyen, azami kuyruk); yapılandırma geçersizse azami ``None``."""
    try:
        queue_max = ExecutionConfig.from_environment().queue_max
    except (ValueError, OverflowError):
        queue_max = None
    return admission.snapshot(), queue_max


def capacity_snapshot() -> tuple[int, int | None]:
    """(dolu slot, azami slot); yapılandırma geçersizse azami ``None``."""
    try:
        max_active = ExecutionConfig.from_environment().max_active
    except (ValueError, OverflowError):
        max_active = None
    return capacity.snapshot(), max_active


def _worker_environment() -> tuple[dict, str]:
    """Çözücü alt sürecinin ortamı ve çalışma dizini; ``execute`` ve ``probe_worker_launch`` ortak kullanır."""
    env = child_environment()
    worktree_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    current_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{worktree_root}:{current_pp}" if current_pp else worktree_root
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", NUMEXPR_NUM_THREADS="1",
               RAYON_NUM_THREADS="1", MALLOC_ARENA_MAX="2")
    return env, worktree_root


def _memory_limit(memory_mb: int) -> None:
    import resource
    limit = memory_mb * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    prefer_oom_victim()


async def _stop(proc: asyncio.subprocess.Process) -> None:
    # A new session makes the group exclusively owned by this request.
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        await asyncio.wait_for(proc.communicate(), 0.3)
    except asyncio.TimeoutError:
        pass
    finally:
        # The leader may have exited while a grandchild still owns a pipe.
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        await proc.wait()


async def probe_worker_launch(timeout_seconds: float = 10.0) -> bool:
    """Çözücü alt sürecini üretimdekiyle aynı sınırlarla başlatır ve çalışan modülü içe aktarır (/ready, K3 #364).

    Çözüm slotu tüketmez (``capacity`` dokunulmaz) ve hiçbir problem verisi çalıştırmaz. Başarı yalnızca
    sürecin RLIMIT_AS altında başlayıp ``qit_solver.http_worker``u içe aktarabildiğini gösterir.
    """
    if sys.platform != "linux":
        return False
    try:
        config = ExecutionConfig.from_environment()
    except (ValueError, OverflowError):
        return False
    env, worktree_root = _worker_environment()
    try:
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-c", "import qit_solver.http_worker", stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL, cwd=worktree_root,
            start_new_session=True, preexec_fn=lambda: _memory_limit(config.memory_mb), env=env)
    except Exception:
        return False
    try:
        try:
            return await asyncio.wait_for(proc.wait(), timeout_seconds) == 0
        except asyncio.TimeoutError:
            return False
    finally:
        # İptal veya zaman aşımında da süreç grubu bırakılmaz.
        if proc.returncode is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            await asyncio.shield(proc.wait())


def child_vmhwm_from_payload(payload: dict) -> int | None:
    """#489: çocuğun zarfta bildirdiği ``child_vmhwm_kib``; pozitif tamsayı değilse ``None``."""
    value = payload.get("child_vmhwm_kib")
    return value if type(value) is int and value > 0 else None


async def execute(kind: str, problem: dict, *, solver: str = "auto", operation: dict | None = None,
                  quantum: dict | None = None, cp_sat: dict | None = None,
                  adaptive_lns: dict | None = None, evidence: bool = False, slot_held: bool = False,
                  report: dict | None = None) -> dict:
    """Çözümü yalıtılmış alt süreçte yürütür.

    ``slot_held=True``: çağıran slotu ``admission.slot`` ile zaten aldı; burada alınmaz ve bırakılmaz.
    Aksi hâlde slot kuyruksuz denenir (dolu ise anında ``busy``).

    ``report`` (#489, K4 S9): verilirse çocuğun bildirdiği bellek tepesi ``report["child_vmhwm_kib"]``ye
    yazılır (KiB). Çocuk çöker, zaman aşımına uğrar veya değeri bildirmezse anahtar ``None`` kalır. ``solve``
    türünde başarılı yanıtın ``metadata.child_vmhwm_kib`` alanına da aynı değer yazılır (ekleyici alan).
    """
    if report is not None:
        report["child_vmhwm_kib"] = None
    if sys.platform != "linux":
        raise ExecutionFailure("unsupported_platform")
    try:
        config = ExecutionConfig.from_environment()
    except (ValueError, OverflowError):
        raise ExecutionFailure("configuration") from None
    if not slot_held and not capacity.acquire(config.max_active):
        raise ExecutionFailure("busy")
    proc = None
    try:
        env, worktree_root = _worker_environment()
        deadline = asyncio.get_running_loop().time() + config.timeout_seconds
        try:
            launch = asyncio.create_task(asyncio.create_subprocess_exec(
                sys.executable, "-m", "qit_solver.http_worker", stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                cwd=worktree_root,
                start_new_session=True, preexec_fn=lambda: _memory_limit(config.memory_mb), env=env))
            try:
                proc = await asyncio.shield(launch)
            except asyncio.CancelledError:
                proc = await launch
                raise
        except asyncio.CancelledError:
            raise
        except Exception:
            # A spawn/pre-exec failure does not establish that RLIMIT_AS was hit.
            raise ExecutionFailure("crash") from None
        request = json.dumps({"kind": kind, "problem": problem, "solver": solver,
                              "operation": operation, "quantum": quantum, "cp_sat": cp_sat,
                              "adaptive_lns": adaptive_lns, "evidence": evidence,
                              "timeout_seconds": config.timeout_seconds}, allow_nan=False).encode()
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(request),
                                                     max(0, deadline - asyncio.get_running_loop().time()))
        except asyncio.TimeoutError:
            raise ExecutionFailure("timeout") from None
        if proc.returncode != 0:
            # SIGKILL/SIGSEGV alone cannot identify the cause. Explicit Python,
            # dynamic-linker, C++, or OS ENOMEM allocation failure is observable
            # resource-exhaustion evidence.
            stderr_lower = stderr.lower()
            memory_failure = any(
                marker in stderr_lower
                for marker in (
                    b"memoryerror",
                    b"failed to map segment",
                    b"cannot allocate memory",
                    b"out of memory",
                    b"std::bad_alloc",
                )
            )
            raise ExecutionFailure("resource_limit" if memory_failure else "crash")
        try:
            payload = json.loads(stdout)
            if not isinstance(payload, dict) or payload.get("status") not in ("ok", "error"):
                raise ValueError
        except (ValueError, UnicodeDecodeError):
            raise ExecutionFailure("crash") from None
        child_vmhwm_kib = child_vmhwm_from_payload(payload)
        if report is not None:
            report["child_vmhwm_kib"] = child_vmhwm_kib
        if payload["status"] == "error":
            raise ExecutionFailure(payload.get("kind", "crash"))
        result = payload["result"]
        if kind == "solve" and isinstance(result, dict):
            metadata = result.get("metadata")
            if not isinstance(metadata, dict):
                metadata = result["metadata"] = {}
            metadata["child_vmhwm_kib"] = child_vmhwm_kib
        return result
    finally:
        try:
            if proc is not None:
                cleanup = asyncio.create_task(_stop(proc))
                while not cleanup.done():
                    try:
                        await asyncio.shield(cleanup)
                    except asyncio.CancelledError:
                        # Keep the slot until the process group is actually gone.
                        continue
                await cleanup
        finally:
            if not slot_held:
                capacity.release()
