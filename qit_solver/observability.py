"""Hazırlık denetimi (/ready) ve çözüm başına yapılandırılmış olay günlüğü (K3 #364, tasarım 1-2).

Yalnız standart kütüphane kullanılır. Kullanıcı verisi, problem içeriği, yol, PID veya ham kullanıcı
adı hiçbir yanıta ya da olay satırına yazılmaz.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
import shutil
import sys
import tempfile
import threading
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

# ------------------------------------------------------------------------------
# İstek kimliği
# ------------------------------------------------------------------------------
REQUEST_ID_HEADER = "X-Request-ID"
_REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9._-]{8,64}")


def valid_request_id(value: str | None) -> bool:
    return bool(value) and _REQUEST_ID_PATTERN.fullmatch(value) is not None


# ------------------------------------------------------------------------------
# Yapılandırılmış olay günlüğü
# ------------------------------------------------------------------------------
EVENT_LOGGER_NAME = "qit_solver.events"
_event_logger = logging.getLogger(EVENT_LOGGER_NAME)
_OUTCOME_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,39}")
_SOLVER_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,39}")


class _StderrHandler(logging.StreamHandler):
    """Her yazımda güncel ``sys.stderr``e yazar (yeniden yönlendirmeye ve testlere uyumlu)."""

    def __init__(self) -> None:
        super().__init__(sys.stderr)

    @property  # type: ignore[override]
    def stream(self):  # noqa: D401
        return sys.stderr

    @stream.setter
    def stream(self, _value) -> None:
        pass


def configure_event_logging() -> None:
    """Olayları stderr'e (journald) tek satır JSON olarak yazar; yinelenen çağrı güvenlidir.

    ``propagate=False``: kök günlükçü yapılandırılmışsa aynı satır iki kez yazılmaz.
    """
    _event_logger.setLevel(logging.INFO)
    _event_logger.propagate = False
    if not any(isinstance(h, _StderrHandler) for h in _event_logger.handlers):
        handler = _StderrHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        _event_logger.addHandler(handler)


def user_hash(user: str | None) -> str | None:
    """Kullanıcı adının karması (16 onaltılık hane); kimlik modu kapalıysa ``None``.

    ``QIT_LOG_HASH_KEY`` tanımlıysa HMAC-SHA256, değilse SHA-256 kullanılır. Anahtarsız karma küçük bir
    kullanıcı kümesinde sözlükle geri çözülebilir; geri çözülemezlik için anahtar tanımlanmalıdır.
    """
    if not user:
        return None
    key = os.getenv("QIT_LOG_HASH_KEY", "").encode("utf-8")
    data = user.encode("utf-8")
    digest = hmac.new(key, data, hashlib.sha256) if key else hashlib.sha256(data)
    return digest.hexdigest()[:16]


LOG_HASH_KEY_MIN_LENGTH = 32


def log_hash_key_configured() -> bool:
    """``QIT_LOG_HASH_KEY`` en az 32 karakter mi (``openssl rand -hex 32`` 64 verir). Anahtarın kendisi dönmez.

    Kimlik modu ``proxy`` iken /ready bunu zorunlu tutar (K2, #366): anahtarsız karma küçük kullanıcı kümesinde
    sözlükle geri çözülebilir. Anahtar yoksa ``user_hash`` geriye uyumlu olarak düz SHA-256 üretmeyi sürdürür.
    """
    return len(os.getenv("QIT_LOG_HASH_KEY", "")) >= LOG_HASH_KEY_MIN_LENGTH


def safe_label(value: Any, pattern: re.Pattern[str] = _OUTCOME_PATTERN, default: str = "unknown") -> str:
    """Olay alanına yalnız küçük harf/rakam/alt çizgi etiketi girer; serbest metin sızdırmaz."""
    return value if isinstance(value, str) and pattern.fullmatch(value) else default


def emit_event(event: str, **fields: Any) -> None:
    """Tek JSON satırı yazar. Günlük hatası isteği asla bozmaz."""
    try:
        record = {"event": event, "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds")}
        record.update(fields)
        _event_logger.info(json.dumps(record, ensure_ascii=True, separators=(",", ":"), sort_keys=False))
    except Exception:  # pragma: no cover - günlükleme asla istek hatası olmaz
        pass


def solve_event(*, request_id: str | None, route: str, solver: Any, kind: Any, outcome: Any, status: int,
                duration_ms: float, active: int, max_active: int | None, user: str | None,
                queue_outcome: Any = "none", queue_wait_ms: float = 0.0, queued_ahead: int = 0,
                queue_max: int | None = None, child_vmhwm_kib: int | None = None) -> None:
    """``queue_*`` (#408): kuyruk sonucu, kuyrukta geçen süre, varışta öndeki bekleyen sayısı ve azami kuyruk.

    ``child_vmhwm_kib`` (#489, K4 S9): çözücü çocuğunun bildirdiği bellek tepesi (KiB); yoksa ``null``.
    """
    emit_event(
        "solve",
        request_id=request_id if valid_request_id(request_id) else None,
        route=route,
        kind=safe_label(kind),
        solver=safe_label(solver, _SOLVER_PATTERN),
        outcome=safe_label(outcome),
        status=int(status),
        duration_ms=round(float(duration_ms), 1),
        active=int(active),
        max_active=max_active,
        queue_outcome=safe_label(queue_outcome),
        queue_wait_ms=round(float(queue_wait_ms), 1),
        queued_ahead=int(queued_ahead),
        queue_max=queue_max,
        child_vmhwm_kib=child_vmhwm_kib if type(child_vmhwm_kib) is int and child_vmhwm_kib > 0 else None,
        user_hash=user_hash(user),
    )


# ------------------------------------------------------------------------------
# Hazırlık denetimi
# ------------------------------------------------------------------------------
SPAWN_PROBE_TTL_SECONDS = 60.0
MEMORY_DEGRADED_RATIO = 0.80
DISK_DEGRADED_FREE_RATIO = 0.10

CGROUP_ROOT = "/sys/fs/cgroup"
PROC_SELF_CGROUP = "/proc/self/cgroup"
PROC_SELF_STATUS = "/proc/self/status"

# Kimliksiz yanıtta görünen tek denetim adları (boolean: true = sağlıklı).
READY_CHECK_NAMES = ("solver_config", "solver_spawn", "memory", "disk")

_spawn_cache: tuple[float, bool] | None = None
_spawn_lock: asyncio.Lock | None = None
_spawn_lock_loop: asyncio.AbstractEventLoop | None = None
_last_ready_state: tuple[str, bool, bool, str] | None = None


def reset_ready_state() -> None:
    """Önbellekleri sıfırlar (testler için)."""
    global _spawn_cache, _spawn_lock, _spawn_lock_loop, _last_ready_state
    _spawn_cache = None
    _spawn_lock = None
    _spawn_lock_loop = None
    _last_ready_state = None
    reset_llm_window()


def _read_text(path: str) -> str | None:
    try:
        with open(path, "r", encoding="ascii", errors="replace") as handle:
            return handle.read(4096)
    except OSError:
        return None


def _read_int(path: str) -> int | None:
    text = _read_text(path)
    if text is None:
        return None
    text = text.strip()
    if not text.isdigit():  # "max" (sınırsız) ve bozuk içerik
        return None
    return int(text)


def process_rss_bytes(status_path: str | None = None) -> int | None:
    text = _read_text(status_path or PROC_SELF_STATUS)
    if text is None:
        return None
    match = re.search(r"^VmRSS:\s+(\d+)\s+kB", text, re.M)
    return int(match.group(1)) * 1024 if match else None


def cgroup_memory(cgroup_root: str | None = None, self_cgroup: str | None = None) -> tuple[int | None, int | None]:
    """(memory.current, memory.max) bayt; cgroup v2 yoksa, okunamıyorsa veya sınırsızsa ilgili değer ``None``."""
    root = cgroup_root or CGROUP_ROOT
    listing = _read_text(self_cgroup or PROC_SELF_CGROUP)
    relative = ""
    if listing:
        for line in listing.splitlines():
            if line.startswith("0::"):
                relative = line[3:].strip()
                break
    base = os.path.normpath(os.path.join(root, relative.lstrip("/")))
    # Normalleştirilmiş yol kökün dışına çıkamaz (/proc içeriği güvenilir kabul edilmez).
    if base != os.path.normpath(root) and not base.startswith(os.path.normpath(root) + os.sep):
        base = os.path.normpath(root)
    return _read_int(os.path.join(base, "memory.current")), _read_int(os.path.join(base, "memory.max"))


def disk_free_ratio(path: str | None = None) -> float | None:
    try:
        usage = shutil.disk_usage(path or tempfile.gettempdir())
    except OSError:
        return None
    return usage.free / usage.total if usage.total else None


async def _spawn_ok(probe: Callable[[], Awaitable[bool]]) -> bool:
    """Alt süreç başlatma denemesi; sonuç ``SPAWN_PROBE_TTL_SECONDS`` boyunca önbelleklenir."""
    global _spawn_cache, _spawn_lock, _spawn_lock_loop
    loop = asyncio.get_running_loop()
    if _spawn_lock is None or _spawn_lock_loop is not loop:
        _spawn_lock, _spawn_lock_loop = asyncio.Lock(), loop
    clock = time.monotonic
    cached = _spawn_cache
    if cached is not None and clock() - cached[0] < SPAWN_PROBE_TTL_SECONDS:
        return cached[1]
    async with _spawn_lock:
        cached = _spawn_cache  # bekleyen istek, kilidi tutanın sonucunu yeniden kullanır
        if cached is not None and clock() - cached[0] < SPAWN_PROBE_TTL_SECONDS:
            return cached[1]
        try:
            ok = bool(await probe())
        except asyncio.CancelledError:
            raise
        except Exception:
            ok = False
        _spawn_cache = (clock(), ok)
        return ok


async def readiness(*, probe: Callable[[], Awaitable[bool]],
                    capacity_snapshot: Callable[[], tuple[int, int | None]],
                    queue_snapshot: Callable[[], tuple[int, int | None]] | None = None,
                    llm_providers: Callable[[], Any] | None = None,
                    config_checks: Callable[[], dict[str, bool]] | None = None,
                    cgroup_root: str | None = None, self_cgroup: str | None = None,
                    status_path: str | None = None, disk_path: str | None = None) -> tuple[int, dict[str, Any]]:
    """(HTTP durumu, kimliksiz yanıt gövdesi).

    * ``not_ready`` (503): çözücü yapılandırması geçersiz veya alt süreç başlatılamıyor.
    * ``degraded`` (200): bellek (cgroup) ya da disk eşiği aşıldı; hizmet sürüyor.
    * ``ready`` (200): diğer durumlar; kapasite doluysa ``saturated: true`` (hata değil, doluluk bilgisi).
      ``queue_full: true`` (#408): slotlar ve çözüm kuyruğu dolu; yeni çözüm isteği şu an 503 alır.
    * ``llm`` (ayrı alan): ``disabled|ok|degraded``; ``status``u ve ``checks``i **etkilemez** (LLM isteğe bağlıdır,
      çözücü hazırlığı LLM sağlayıcısına bağlı değildir). Ayrıntı için ``llm_state``.
    * ``config_checks`` (K2, #366): ek yapılandırma denetimleri (ör. kimlik modunda ``log_hash_key``,
      ``suspension_list``); ``checks``e eklenir, biri ``False`` ise ``not_ready`` (503). Boş sözlük şekli değiştirmez.
    Sayısal ayrıntılar yanıta girmez; durum değişince ``ready_state`` olayı olarak günlüğe yazılır.
    """
    active, max_active = capacity_snapshot()
    config_ok = max_active is not None
    spawn_ok = await _spawn_ok(probe) if config_ok else False
    current, limit = cgroup_memory(cgroup_root, self_cgroup)
    memory_ratio = current / limit if current is not None and limit else None
    memory_ok = memory_ratio is None or memory_ratio < MEMORY_DEGRADED_RATIO
    free = disk_free_ratio(disk_path)
    disk_ok = free is None or free >= DISK_DEGRADED_FREE_RATIO
    saturated = bool(config_ok and max_active is not None and active >= max_active)
    queued, queue_max = queue_snapshot() if queue_snapshot is not None else (0, 0)
    queue_full = bool(saturated and queue_max is not None and queued >= queue_max)

    checks = {"solver_config": config_ok, "solver_spawn": spawn_ok, "memory": memory_ok, "disk": disk_ok}
    extra = config_checks() if config_checks is not None else {}
    checks.update({name: bool(ok) for name, ok in extra.items()})
    if not (config_ok and spawn_ok and all(extra.values())):
        status, code = "not_ready", 503
    elif not (memory_ok and disk_ok):
        status, code = "degraded", 200
    else:
        status, code = "ready", 200
    llm = llm_state(llm_providers)
    body = {"status": status, "saturated": saturated, "queue_full": queue_full, "checks": checks, "llm": llm}

    _log_state_change(status, saturated, checks, llm=llm, queue_full=queue_full, active=active,
                      max_active=max_active, queued=queued, queue_max=queue_max,
                      rss=process_rss_bytes(status_path), cgroup_current=current, cgroup_max=limit, disk_free=free)
    return code, body


def _log_state_change(status: str, saturated: bool, checks: dict[str, bool], *, llm: str = "disabled",
                      queue_full: bool = False, **detail: Any) -> None:
    """Durum, doygunluk, kuyruk doluluğu veya LLM durumu değişince bir kez, sayısal ayrıntılarla yazar."""
    global _last_ready_state
    state = (status, saturated, queue_full, llm)
    if state == _last_ready_state:
        return
    _last_ready_state = state
    rounded = {key: (round(value, 4) if isinstance(value, float) else value) for key, value in detail.items()}
    emit_event("ready_state", status=status, saturated=saturated, queue_full=queue_full, checks=checks, llm=llm,
               **rounded)


# ------------------------------------------------------------------------------
# LLM sağlayıcısı (isteğe bağlı bağımlılık): /ready'nin ayrı alanı ve ``interpret`` olayı
# ------------------------------------------------------------------------------
# LLM, çözücü hazırlığının parçası değildir: sağlayıcı kapalı, yapılandırılmamış veya hatalıyken çözümler
# (/v1/solve*) etkilenmez, bu yüzden ``llm`` durumu ``status``u ve ``checks``i değiştirmez.
#   disabled : sunucuda kullanılabilir sağlayıcı yok (anahtar/paket/izin listesi); beklenen durum olabilir.
#   ok       : sağlayıcı var; son pencerede hata oranı eşiğin altında (veya yeterli örnek yok).
#   degraded : sağlayıcı var; son LLM_WINDOW_SECONDS içinde en az LLM_MIN_SAMPLES çağrıda hata oranı >= LLM_FAILURE_RATIO.
# Durum süreç içidir (örnek başına) ve yeniden başlatmada sıfırlanır. Sağlayıcıya /ready'den çağrı YAPILMAZ
# (maliyet, kota ve veri çıkışı yok); durum yalnız gerçek /v1/interpret çağrılarının sonucundan türetilir.
LLM_WINDOW_SECONDS = 300.0
LLM_MIN_SAMPLES = 5
LLM_FAILURE_RATIO = 0.5
LLM_PROVIDER_FAILURE_CODES = frozenset({"PROVIDER_FAILURE", "INVALID_PROVIDER_OUTPUT"})
_LLM_WINDOW_MAX = 256

_llm_lock = threading.Lock()
_llm_calls: deque[tuple[float, bool]] = deque(maxlen=_LLM_WINDOW_MAX)  # (monotonic, sağlayıcı_hatası)


def reset_llm_window() -> None:
    with _llm_lock:
        _llm_calls.clear()


def record_llm_provider_result(provider_failed: bool) -> None:
    with _llm_lock:
        _llm_calls.append((time.monotonic(), bool(provider_failed)))


def llm_state(providers: Callable[[], Any] | None) -> str:
    """``disabled|ok|degraded``; ``providers`` kullanılabilir sağlayıcı listesini döndürür."""
    try:
        configured = bool(providers()) if providers is not None else False
    except Exception:
        configured = False
    if not configured:
        return "disabled"
    horizon = time.monotonic() - LLM_WINDOW_SECONDS
    with _llm_lock:
        recent = [failed for stamp, failed in _llm_calls if stamp >= horizon]
    if len(recent) >= LLM_MIN_SAMPLES and sum(recent) / len(recent) >= LLM_FAILURE_RATIO:
        return "degraded"
    return "ok"


def interpret_outcome(exc: BaseException | None) -> tuple[str, int, bool | None]:
    """(outcome etiketi, HTTP durumu, sağlayıcı hatası mı). ``None`` = istemci hatası, pencereye girmez."""
    if exc is None:
        return "ok", 200, False
    code = getattr(exc, "code", None)
    if isinstance(exc, asyncio.CancelledError):
        return "cancelled", 499, None
    if isinstance(code, str):  # InterpretationFailure
        status = 502 if code == "PROVIDER_FAILURE" else 422
        return safe_label(code.lower()), status, code in LLM_PROVIDER_FAILURE_CODES
    if isinstance(exc, (ValueError, UnicodeDecodeError)):  # DraftError dahil: kullanıcı girdisi
        return "invalid_request", 400, None
    return "internal_error", 500, None


def record_interpret(*, request_id: str | None, provider: Any, exc: BaseException | None, duration_ms: float,
                     active: int, max_active: int | None, user: str | None) -> None:
    """LLM yorumlama çağrısı için tek ``interpret`` olayı yazar ve hata penceresini besler.

    Metin, veri, sağlayıcı yanıtı ve hata iletisi yazılmaz; yalnız etiketler ve sayılar.
    """
    try:
        outcome, status, provider_failed = interpret_outcome(exc)
        if provider_failed is not None:
            record_llm_provider_result(provider_failed)
        emit_event(
            "interpret",
            request_id=request_id if valid_request_id(request_id) else None,
            route="/v1/interpret",
            provider=safe_label(provider, _SOLVER_PATTERN),
            outcome=outcome,
            status=status,
            duration_ms=round(float(duration_ms), 1),
            active=int(active),
            max_active=max_active,
            user_hash=user_hash(user),
        )
    except Exception:  # pragma: no cover - günlükleme asla istek hatası olmaz
        pass
