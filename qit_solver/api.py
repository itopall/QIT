"""Stateless HTTP boundary for the accepted QIT product services."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import ipaddress
import json
import logging
import math
import os
import re
import secrets
import time
import urllib.parse
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import Headers, UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException
from pathlib import Path

from qit_solver.constants import AUTO_SOLVER_ID, SUPPORTED_SOLVER_IDS
from qit_solver.exceptions import (InfeasibleAllocationError, ProblemValidationError, SolutionValidationError, SolverExecutionError,
                                   is_heuristic_no_allocation)
from qit_solver.intake import IntakeError, OBJECTIVES, intake
from qit_solver.model import SUPPORTED_PROBLEM_FAMILIES, parse_problem_dict
from qit_solver.quantum_search import DEFAULT_MAX_PARAMETER_EVALUATIONS, DEFAULT_MAX_TOTAL_SHOTS
from qit_solver.registry import create_default_registry
from qit_solver.service import solve
from qit_solver.draft import DeterministicProblemInterpreter, DraftError, preview as draft_preview, draft_to_intake
from qit_solver.llm_interpreter import LLMProblemInterpreter, InterpretationFailure, configured_llm_providers
from qit_solver.providers.policy import provider_allowed
from qit_solver.decision import solve_and_analyze, compare_solvers, scenario
from qit_solver.http_execution import (execute, ExecutionConfig, ExecutionFailure, QueueTicket, SolverCapacity, admission,
                                       capacity_snapshot, probe_worker_launch, queue_snapshot)
from qit_solver.observability import (
    REQUEST_ID_HEADER, configure_event_logging, emit_event, log_hash_key_configured, readiness, record_interpret,
    solve_event, user_hash, valid_request_id,
)
from qit_solver.account_suspension import SuspensionConfigError, suspensions as account_suspensions
from qit_solver.business.workforce import WorkforceInputError, build_workforce_model
from qit_solver.business.import_files import ImportError as WorkforceImportError, MAX_FILE_BYTES, import_workforce, template_bytes
from qit_solver.business.production_import import import_production, template_bytes as production_template_bytes
from qit_solver.business.production_v2 import BODY_LIMIT, FILE_LIMIT, HEADERS as V2_HEADERS, V2Error, template_bytes_v2
from qit_solver.business.production_v2_execution import ImportFailure, import_isolated
from qit_solver.business.production_v2_snapshots import (
    SESSION_TTL_SECONDS, SnapshotError, canonical_bytes, session_key as v2_session_key, store as v2_store,
)
from qit_solver.business.production_editor import EditorError, manual_problem, preview_problem
from qit_solver.business.p2a_ingestion import (
    ALL_TABLES as P2A_ALL_TABLES,
    MANDATORY_TABLES as P2A_MANDATORY_TABLES,
    MAX_FILE_BYTES as P2A_MAX_FILE_BYTES,
    P2AIngestionError,
    P2AIngestionResult,
    ingest_p2a,
    ingest_p2a_isolated,
)
from qit_solver.business.p2a_workflow import (
    extract_zip_csv_bundle,
    format_business_solution,
    get_template_bytes,
)
from qit_solver.version import __version__

app = FastAPI(title="QIT Solver", version=__version__)
_WEB = Path(__file__).resolve().parent / "web"
app.mount("/static", StaticFiles(directory=_WEB), name="static")


@app.get("/", include_in_schema=False)
def web_app() -> FileResponse:
    return FileResponse(_WEB / "index.html", media_type="text/html")


class APIError(Exception):
    def __init__(self, code: str, message: str, status: int, details: dict[str, Any] | None = None,
                 headers: dict[str, str] | None = None):
        self.code, self.message, self.status, self.details = code, message, status, details or {}
        self.headers = headers


def _error(code: str, message: str, status: int, details: dict[str, Any] | None = None,
           headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message, "details": details or {}}}, status_code=status,
                        headers=headers)


# K1 (#361): sunucu tarafı istek tavanları ve Retry-After. Değerler ÖNERİDİR (sahip kararına kadar);
# ortam değişkenleriyle yapılandırılır, geçersiz değer varsayılana düşer.
SOLVER_BUSY_RETRY_AFTER_DEFAULT = 5
IMPORT_BUSY_RETRY_AFTER_DEFAULT = 2
# #361 sahip kararı (sohbet, 14 Aralık 2026): tavan 4 → 2. Ölçülen en yüksek 2 iş parçacığı (VmPeak ≈ 605 MiB, #450);
# 4 iş parçacığı 1 GiB RLIMIT_AS altında ölçülmedi (#448 çöküşü dönebilir).
MAX_REQUEST_NUM_WORKERS_DEFAULT = 2
_RETRY_AFTER_MAX_SECONDS = 300


def _env_positive_int(name: str, default: int, upper: int | None = None) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        return default
    if value < 1 or (upper is not None and value > upper):
        return default
    return value


def _solver_busy_retry_after() -> str:
    return str(_env_positive_int("QIT_HTTP_SOLVER_RETRY_AFTER_SECONDS", SOLVER_BUSY_RETRY_AFTER_DEFAULT,
                                 _RETRY_AFTER_MAX_SECONDS))


def _import_busy_retry_after() -> str:
    return str(_env_positive_int("QIT_HTTP_IMPORT_RETRY_AFTER_SECONDS", IMPORT_BUSY_RETRY_AFTER_DEFAULT,
                                 _RETRY_AFTER_MAX_SECONDS))


def _max_request_num_workers() -> int:
    return _env_positive_int("QIT_HTTP_SOLVER_MAX_NUM_WORKERS", MAX_REQUEST_NUM_WORKERS_DEFAULT)


def _max_request_time_limit() -> float:
    """İstekteki ``time_limit`` tavanı (sn). Açıkça ayarlanmadıysa gerçek yürütme süre sınırıdır
    (``QIT_HTTP_SOLVER_TIMEOUT_SECONDS``): ondan uzun ``time_limit`` zaten 504 ile biterdi."""
    raw = os.getenv("QIT_HTTP_SOLVER_MAX_TIME_LIMIT_SECONDS")
    if raw is not None:
        try:
            value = float(raw)
        except ValueError:
            value = 0.0
        if math.isfinite(value) and value > 0:
            return value
    try:
        return ExecutionConfig.from_environment().timeout_seconds
    except (ValueError, OverflowError):
        return 30.0


def _enforce_request_ceilings(config: dict[str, Any], prefix: str = "", code: str = "INVALID_REQUEST",
                              names: tuple[str, str] = ("num_workers", "time_limit")) -> None:
    """Tavanı aşan ``num_workers``/``time_limit`` sessizce kırpılmaz, açık 400 ile reddedilir (kanıtın,
    istenen ayarla çalışmış gibi görünmesini önlemek için; kuantum tavanlarındaki mevcut davranışla aynı)."""
    if "num_workers" in config:
        limit = _max_request_num_workers()
        if config["num_workers"] > limit:
            raise APIError(code, f"{prefix}{names[0]} cannot exceed service bound {limit}", 400,
                           {"field": f"{prefix}{names[0]}", "requested": config["num_workers"], "limit": limit})
    if "time_limit" in config:
        limit = _max_request_time_limit()
        if config["time_limit"] > limit:
            raise APIError(code, f"{prefix}{names[1]} cannot exceed service bound {limit:g} seconds", 400,
                           {"field": f"{prefix}{names[1]}", "requested": config["time_limit"], "limit": limit})


@app.exception_handler(APIError)
async def api_error_handler(_request: Request, exc: APIError) -> JSONResponse:
    return _error(exc.code, exc.message, exc.status, exc.details, exc.headers)


logger = logging.getLogger("qit_solver.api")
configure_event_logging()
_REQUEST_ID_STATE_KEY = "request_id"


def _scope_request_id(scope: dict) -> str | None:
    return (scope.get("state") or {}).get(_REQUEST_ID_STATE_KEY)


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception(
        "Unexpected server error during %s %s: %s",
        request.method,
        request.url.path,
        type(exc).__name__,
    )
    # ServerErrorMiddleware, istek kimliği ara katmanının dışındadır: başlık burada eklenir.
    request_id = _scope_request_id(request.scope)
    return _error("INTERNAL_ERROR", "Internal service error", 500,
                  headers={REQUEST_ID_HEADER: request_id} if request_id else None)


_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
JSON_BODY_LIMIT = 2 * 1024 * 1024


def _parse_host(val: str, allow_unbracketed_ipv6: bool = False) -> tuple[str, int | None] | None:
    """Parse and validate a host[:port] string.

    Returns (normalized_host, port_or_none) or None if malformed or containing
    forbidden characters (wildcards, paths, credentials, spaces, etc.).
    """
    val = val.strip().lower()
    if not val or any(c in val for c in ("*", "?", "/", "\\", "%", " ", "\t", "\r", "\n", "@")):
        return None
    port_str: str | None = None
    if val.startswith("["):
        name, bracket, rest = val[1:].partition("]")
        if not bracket or (rest and not rest.startswith(":")):
            return None
        port_str = rest[1:] if rest.startswith(":") else None
        try:
            name = str(ipaddress.IPv6Address(name))
        except ValueError:
            return None
    elif allow_unbracketed_ipv6 and ":" in val:
        try:
            name = str(ipaddress.IPv6Address(val))
            port_str = None
        except ValueError:
            name, sep, port_str = val.partition(":")
            if not sep:
                port_str = None
            try:
                name = str(ipaddress.IPv4Address(name))
            except ValueError:
                labels = name.split(".")
                for l in labels:
                    if not l or len(l) > 63 or l.startswith("-") or l.endswith("-") or not all(c.isalnum() or c == "-" for c in l):
                        return None
    else:
        name, sep, port_str = val.partition(":")
        if not sep:
            port_str = None
        try:
            name = str(ipaddress.IPv4Address(name))
        except ValueError:
            labels = name.split(".")
            for l in labels:
                if not l or len(l) > 63 or l.startswith("-") or l.endswith("-") or not all(c.isalnum() or c == "-" for c in l):
                    return None
    if port_str is not None:
        if not port_str.isdecimal():
            return None
        port = int(port_str)
        if not (1 <= port <= 65535):
            return None
    else:
        port = None
    return name, port


def _get_allowed_hosts() -> frozenset[tuple[str, int | None]]:
    """Parse QIT_ALLOWED_HOSTS into a set of (host, optional_port). Fails closed on any invalid entry."""
    raw = os.getenv("QIT_ALLOWED_HOSTS", "").strip()
    if not raw:
        return frozenset()
    allowed: set[tuple[str, int | None]] = set()
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        parsed = _parse_host(item, allow_unbracketed_ipv6=True)
        if parsed is None:
            logger.warning("Invalid entry in QIT_ALLOWED_HOSTS: %r; failing closed.", item)
            return frozenset()
        allowed.add(parsed)
    return frozenset(allowed)


def _is_host_allowed(req_host: str, req_port: int | None) -> bool:
    """Check if request host and port match loopback or explicitly configured QIT_ALLOWED_HOSTS."""
    if req_host in _LOCAL_HOSTS:
        return True
    for allowed_host, allowed_port in _get_allowed_hosts():
        if allowed_host == req_host:
            if allowed_port is None or allowed_port == req_port:
                return True
    return False


def _parse_origin(val: str) -> str | None:
    """Parse and normalize an Origin string (scheme://host[:port]).

    Returns normalized origin or None if invalid or contains path/query/wildcards.
    """
    val = val.strip().lower()
    if not val or any(c in val for c in ("*", "?", " ", "\t", "\r", "\n", "@")):
        return None
    if val.startswith("http://"):
        scheme = "http"
        rest = val[len("http://"):]
    elif val.startswith("https://"):
        scheme = "https"
        rest = val[len("https://"):]
    else:
        return None
    if "/" in rest or "?" in rest or "#" in rest:
        return None
    parsed = _parse_host(rest, allow_unbracketed_ipv6=False)
    if not parsed:
        return None
    host_part, port = parsed
    formatted_host = f"[{host_part}]" if ":" in host_part else host_part
    return f"{scheme}://{formatted_host}:{port}" if port is not None else f"{scheme}://{formatted_host}"


def _get_allowed_origins() -> frozenset[str]:
    """Parse QIT_ALLOWED_ORIGINS into normalized origin strings. Fails closed on any invalid entry."""
    raw = os.getenv("QIT_ALLOWED_ORIGINS", "").strip()
    if not raw:
        return frozenset()
    allowed: set[str] = set()
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        parsed = _parse_origin(item)
        if parsed is None:
            logger.warning("Invalid entry in QIT_ALLOWED_ORIGINS: %r; failing closed.", item)
            return frozenset()
        allowed.add(parsed)
    return frozenset(allowed)


def _is_proxy_trusted(scope: dict | None) -> bool:
    """Determine whether the immediate connection is within the trusted reverse proxy boundary.

    A connection is trusted if:
    1. It arrives over a UNIX domain socket (client is None or server has None port / socket path),
       which is protected by Linux filesystem permissions accessible only to Nginx.
    2. Explicitly enabled via QIT_TRUST_PROXY_HEADERS=1 for loopback proxy architectures.
    """
    if scope is None:
        return False
    client = scope.get("client")
    server = scope.get("server")

    # 1. UNIX Domain Socket: Uvicorn sets client=None or server=(path, None)
    if client is None:
        return True
    if isinstance(server, (list, tuple)) and len(server) >= 2 and server[1] is None:
        return True

    # 2. Configured trusted proxy headers for loopback / test clients
    trust_env = os.getenv("QIT_TRUST_PROXY_HEADERS", "").strip().lower()
    if trust_env in ("1", "true", "yes", "on"):
        peer = client[0] if isinstance(client, (list, tuple)) and client else ""
        if peer in ("127.0.0.1", "::1", "testclient"):
            return True

    return False


def _effective_scheme(headers: Any, scope_scheme: str = "http", *, scope: dict | None = None) -> str:
    """Determine effective request scheme, recognizing trusted proxy TLS indicator.

    X-Forwarded-Proto is only trusted if the connection originated within the trusted
    proxy boundary (UNIX domain socket or configured trusted proxy). Otherwise, the
    underlying connection scheme is used to prevent header spoofing.
    """
    if scope is not None:
        scope_scheme = scope.get("scheme", scope_scheme)
        if _is_proxy_trusted(scope):
            forwarded = headers.get("x-forwarded-proto")
            if forwarded:
                first = forwarded.split(",", 1)[0].strip().lower()
                if first in ("http", "https"):
                    return first
        return scope_scheme if scope_scheme in ("http", "https") else "http"

    return scope_scheme if scope_scheme in ("http", "https") else "http"


def _extract_origin_from_url(url: str) -> str | None:
    """Extract and normalize scheme://host[:port] from a full URL."""
    val = url.strip()
    if not val or val.lower() == "null":
        return None
    try:
        parts = urllib.parse.urlsplit(val)
    except Exception:
        return None
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https") or not parts.netloc:
        return None
    return _parse_origin(f"{scheme}://{parts.netloc}")


def _is_origin_allowed(origin: str, host_header: str, effective_scheme: str = "http") -> bool:
    """Check if origin matches the request host (same-origin) or explicitly configured QIT_ALLOWED_ORIGINS.

    When effective_scheme is 'https', plain http:// origins are rejected to prevent scheme-downgrade CSRF.
    """
    parsed_origin = _parse_origin(origin)
    if not parsed_origin:
        return False
    host_norm = host_header.strip().lower()
    parsed_host = _parse_host(host_norm, allow_unbracketed_ipv6=False)
    if parsed_host:
        h_name, h_port = parsed_host
        formatted_host = f"[{h_name}]" if ":" in h_name else h_name
        same_origins = {
            f"{effective_scheme}://{formatted_host}:{h_port}" if h_port is not None else f"{effective_scheme}://{formatted_host}",
            f"{effective_scheme}://{formatted_host}",
        }
        if effective_scheme == "https" and h_port == 443:
            same_origins.add(f"https://{formatted_host}")
            same_origins.add(f"https://{formatted_host}:443")
        elif effective_scheme == "http" and h_port == 80:
            same_origins.add(f"http://{formatted_host}")
            same_origins.add(f"http://{formatted_host}:80")
        if parsed_origin in same_origins:
            return True
    elif parsed_origin == f"{effective_scheme}://{host_norm}":
        return True

    if parsed_origin in _get_allowed_origins():
        return True
    return False


def _host_name(host: str) -> str | None:
    """Host name of a Host header value; None if malformed. Retained for backward compatibility."""
    parsed = _parse_host(host, allow_unbracketed_ipv6=False)
    return parsed[0] if parsed else None


def _boundary_problem(headers: Any, method: str, scheme: str = "http", *, scope: dict | None = None) -> str | None:
    """Reject non-allowlisted Host (DNS rebinding) and untrusted Origin on state-changing requests."""
    host = headers.get("host", "")
    parsed_host = _parse_host(host, allow_unbracketed_ipv6=False)
    if not parsed_host or not _is_host_allowed(parsed_host[0], parsed_host[1]):
        return "Yerel host gerekli."

    if method in ("GET", "HEAD", "OPTIONS"):
        return None

    effective_scheme = _effective_scheme(headers, scope_scheme=scheme, scope=scope)

    # 1. Reject explicit cross-site and same-site browser requests (W3C Fetch Metadata)
    sec_fetch_site = headers.get("sec-fetch-site", "").strip().lower()
    if sec_fetch_site in ("cross-site", "same-site"):
        return "Origin uyuşmuyor."

    origin = headers.get("origin")
    if origin is not None:
        if not _is_origin_allowed(origin, host, effective_scheme):
            return "Origin uyuşmuyor."
        return None

    # 2. Origin header is absent: inspect Referer header if present
    referer = headers.get("referer")
    if referer is not None:
        ref_origin = _extract_origin_from_url(referer)
        if not ref_origin or not _is_origin_allowed(ref_origin, host, effective_scheme):
            return "Origin uyuşmuyor."
        return None

    # 3. Origin and Referer both absent:
    # If browser fetch metadata indicates a cross-origin context, reject.
    sec_fetch_mode = headers.get("sec-fetch-mode", "").strip().lower()
    if sec_fetch_mode and sec_fetch_site and sec_fetch_site not in ("same-origin", "none"):
        return "Origin uyuşmuyor."

    # Programmatic clients (curl, python SDK, CLI, TestClient) without browser fetch metadata
    # are permitted when Host is valid and allowlisted.
    return None


# ------------------------------------------------------------------------------
# Bireysel kimlik (K2, #366): nginx Basic Auth kullanıcı adını `X-QIT-User` ile iletir.
# QIT_IDENTITY_MODE=proxy iken /v1/* yalnız Unix soketinden gelen ve geçerli tek bir kimlik
# başlığı taşıyan istekleri kabul eder (fail-closed). Kapalıyken (varsayılan) başlık yok sayılır.
# ------------------------------------------------------------------------------
_IDENTITY_HEADER = b"x-qit-user"
_IDENTITY_PATTERN = re.compile(r"[a-z0-9._-]{1,64}")
_IDENTITY_STATE_KEY = "qit_user"


def _identity_mode() -> str:
    """'off' (varsayılan), 'proxy' veya tanınmayan değerde 'invalid' (istekler reddedilir)."""
    raw = os.getenv("QIT_IDENTITY_MODE", "").strip().lower()
    if raw in ("", "off"):
        return "off"
    return "proxy" if raw == "proxy" else "invalid"


def _identity_connection_trusted(scope: dict) -> bool:
    """Kimlik başlığına yalnız Unix soketi bağlantısında güvenilir.

    Uvicorn Unix soketinde ``server`` değerini ``(soket_yolu, None)`` yapar; TCP'de ``(adres, port)``.
    ``client`` kullanılmaz: proxy-headers ara katmanı X-Forwarded-For ile onu yeniden yazabilir.
    ``QIT_TRUST_PROXY_HEADERS`` loopback güveni kimlik için geçerli değildir (yerel her süreç TCP'ye bağlanabilir).
    """
    server = scope.get("server")
    return isinstance(server, (list, tuple)) and len(server) == 2 and server[1] is None


def _identity_problem(scope: dict) -> tuple[str, str, int] | None:
    """Kimlik modu açıksa doğrular ve kullanıcıyı ``scope['state']``e yazar; sorun varsa (kod, ileti, durum)."""
    mode = _identity_mode()
    if mode == "off":
        return None
    if mode == "invalid":
        logger.error("Invalid QIT_IDENTITY_MODE; rejecting /v1 requests (fail-closed).")
        return "IDENTITY_CONFIG_INVALID", "Kimlik modu yapılandırması geçersiz.", 500
    if not _identity_connection_trusted(scope):
        return "IDENTITY_UNTRUSTED_CONNECTION", "Kimlik yalnız güvenilir proxy soketinden kabul edilir.", 401
    values = [value for name, value in scope.get("headers", []) if name.lower() == _IDENTITY_HEADER]
    if not values or not values[0].strip():
        return "IDENTITY_REQUIRED", "Kullanıcı kimliği gerekli.", 401
    if len(values) > 1:
        return "IDENTITY_INVALID", "Kullanıcı kimliği birden fazla kez gönderildi.", 400
    user = values[0].decode("latin-1")
    if not _IDENTITY_PATTERN.fullmatch(user):
        return "IDENTITY_INVALID", "Kullanıcı kimliği geçersiz.", 400
    suspension = _suspension_problem(scope, user)
    if suspension is not None:
        return suspension
    scope.setdefault("state", {})[_IDENTITY_STATE_KEY] = user
    return None


def _purge_suspended(users: frozenset[str]) -> None:
    """Askı listesine yeni giren kullanıcıların bu örnekteki bellek kayıtlarını siler (K2, #366)."""
    for user in users:
        v2_store.purge_user(user)


account_suspensions.on_added = _purge_suspended


def _suspension_problem(scope: dict, user: str) -> tuple[str, str, int] | None:
    """Askıdaki kullanıcıyı tüm /v1 uçlarında, kuyruğa ve çözücüye ulaşmadan reddeder (K2, #366).

    Liste tanımlı ama okunamıyorsa fail-closed: hiçbir /v1 isteği kabul edilmez. Günlüğe kullanıcı adı yazılmaz.
    """
    try:
        suspended = account_suspensions.load()
    except SuspensionConfigError as exc:
        logger.error("Suspended users list unusable (%s); rejecting /v1 requests (fail-closed).", exc)
        return "SUSPENSION_CONFIG_INVALID", "Hesap askı listesi yapılandırması geçersiz.", 500
    if suspended is None or user not in suspended:
        return None
    emit_event("account_rejected", reason="suspended", request_id=_scope_request_id(scope), user_hash=user_hash(user))
    return "ACCOUNT_SUSPENDED", "Hesap askıya alınmış.", 403


def _identity_config_checks() -> dict[str, bool]:
    """/ready için kimlik yapılandırma denetimleri; kimlik modu kapalıyken boş (yanıt şekli değişmez).

    ``proxy`` modunda olay günlüğündeki kullanıcı karması anahtarlı olmalıdır (``log_hash_key``); askı listesi
    tanımlıysa okunabilir olmalıdır (``suspension_list``). Biri ``False`` ise örnek ``not_ready`` olur.
    """
    if _identity_mode() != "proxy":
        return {}
    checks = {"log_hash_key": log_hash_key_configured()}
    suspension = account_suspensions.healthy()
    if suspension is not None:
        checks["suspension_list"] = suspension
    return checks


def _request_user(request: Request) -> str | None:
    """Kimlik modu kapalıyken ``None``; açıkken ara katmanın doğruladığı kullanıcı (yoksa 401)."""
    if _identity_mode() == "off":
        return None
    user = (request.scope.get("state") or {}).get(_IDENTITY_STATE_KEY)
    if not user:
        raise APIError("IDENTITY_REQUIRED", "Kullanıcı kimliği gerekli.", 401)
    return user


class _LocalBoundary:
    """Pure ASGI guard for /v1/*; applies under `qit web` and direct Uvicorn alike."""

    def __init__(self, app: Any):
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        # Starlette keeps a configured root_path (e.g. `uvicorn --root-path`) in scope["path"].
        path, root = scope.get("path", ""), scope.get("root_path", "")
        if root and path.startswith(root):
            path = path[len(root):]
        if scope["type"] == "http" and path.startswith("/v1/"):
            identity = _identity_problem(scope)
            if identity is not None:
                await _error(*identity)(scope, receive, send)
                return
            headers = Headers(scope=scope)
            scheme = scope.get("scheme", "http")
            problem = _boundary_problem(headers, scope["method"], scheme=scheme, scope=scope)
            if problem is not None:
                await _error("INVALID_REQUEST", problem, 400)(scope, receive, send)
                return
        await self.app(scope, receive, send)


app.add_middleware(_LocalBoundary)


class _RequestID:
    """Her HTTP isteğine bir kimlik verir ve yanıtta ``X-Request-ID`` olarak yankılar (K3 #364).

    nginx ``proxy_set_header X-Request-ID $request_id`` ile kimliği yazar (istemcininki ezilir). Başlık yoksa,
    birden çok kez gelmişse veya biçimi geçersizse uygulama kendi kimliğini üretir; istemci metni günlüğe geçmez.
    En dışta durur: /v1 reddi (400/401) dahil tüm yanıtlar kimlik taşır.
    """

    def __init__(self, app: Any):
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        wanted = REQUEST_ID_HEADER.lower().encode("ascii")
        values = [value for name, value in scope.get("headers", []) if name.lower() == wanted]
        candidate = values[0].decode("latin-1") if len(values) == 1 else None
        request_id = candidate if valid_request_id(candidate) else uuid.uuid4().hex
        scope.setdefault("state", {})[_REQUEST_ID_STATE_KEY] = request_id

        async def send_with_id(message: dict) -> None:
            if message["type"] == "http.response.start":
                headers = [(name, value) for name, value in message.get("headers", []) if name.lower() != wanted]
                headers.append((wanted, request_id.encode("ascii")))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_id)


app.add_middleware(_RequestID)


async def _json_body(request: Request) -> bytes:
    """application/json body read with a size limit, before any solver or provider can start."""
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise APIError("UNSUPPORTED_MEDIA_TYPE", "Content-Type must be application/json", 415)
    length = request.headers.get("content-length")
    if length and length.isdecimal() and int(length) > JSON_BODY_LIMIT:
        raise APIError("REQUEST_TOO_LARGE", "JSON body exceeds the 2 MiB limit", 413)
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > JSON_BODY_LIMIT:
            raise APIError("REQUEST_TOO_LARGE", "JSON body exceeds the 2 MiB limit", 413)
    return bytes(body)


def _reject_constant(value: str) -> None:
    raise ValueError(f"Non-finite JSON value {value} is not allowed")


def _finite(value: Any) -> bool:
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, dict):
        return all(_finite(k) and _finite(v) for k, v in value.items())
    if isinstance(value, list):
        return all(_finite(v) for v in value)
    return True


async def _envelope(request: Request, allowed: set[str]) -> dict[str, Any]:
    raw = await _json_body(request)
    try:
        body = json.loads(raw, parse_constant=_reject_constant)
    except (ValueError, UnicodeDecodeError) as exc:
        raise APIError("INVALID_REQUEST", f"Malformed JSON body: {exc}", 400) from exc
    if not isinstance(body, dict) or not _finite(body):
        raise APIError("INVALID_REQUEST", "Request must be a finite JSON object", 400)
    unknown = sorted(set(body) - allowed)
    if unknown:
        raise APIError("INVALID_REQUEST", "Unknown request fields", 400, {"fields": unknown})
    if "problem" not in body or not isinstance(body["problem"], dict):
        raise APIError("INVALID_REQUEST", "problem must be an object", 400)
    if "strict" in body and type(body["strict"]) is not bool:
        raise APIError("INVALID_REQUEST", "strict must be a boolean", 400)
    if "include_evidence" in body and type(body["include_evidence"]) is not bool:
        raise APIError("INVALID_REQUEST", "include_evidence must be a boolean", 400)
    if "solver" in body:
        if not isinstance(body["solver"], str):
            raise APIError("INVALID_REQUEST", "solver must be a supported string ID", 400)
        if body["solver"] not in SUPPORTED_SOLVER_IDS:
            raise APIError("UNSUPPORTED_SOLVER", f"Unsupported solver {body['solver']!r}", 422)
    if "quantum" in body:
        body["quantum"] = _quantum_config(body["quantum"])
        if body.get("solver", "auto") != "quantum_local":
            raise APIError("INVALID_REQUEST", "quantum settings require solver quantum_local", 400)
    if "cp_sat" in body:
        body["cp_sat"] = _cp_sat_config(body["cp_sat"])
        if body.get("solver", "auto") not in ("cp_sat", "auto"):
            raise APIError("INVALID_REQUEST", "cp_sat settings require solver cp_sat or auto", 400)
    if "adaptive_lns" in body:
        body["adaptive_lns"] = _adaptive_lns_config(body["adaptive_lns"])
        if body.get("solver", "auto") not in ("adaptive_lns", "adaptive_lns_matched", "auto"):
            raise APIError("INVALID_REQUEST", "adaptive_lns settings require solver adaptive_lns", 400)
    if "objective" in body:
        if not isinstance(body["objective"], str) or not body["objective"].strip():
            raise APIError("INVALID_REQUEST", "objective must be a non-empty string", 400)
    return body


def _cp_sat_config(value: Any) -> dict[str, Any]:
    allowed_keys = {"time_limit", "num_workers", "random_seed", "objective"}
    if not isinstance(value, dict) or set(value) - allowed_keys:
        unknown = sorted(set(value) - allowed_keys) if isinstance(value, dict) else []
        raise APIError("INVALID_REQUEST", f"Malformed CP-SAT configuration: unknown or invalid keys {unknown}", 400)
    if "time_limit" in value:
        tl = value["time_limit"]
        if type(tl) not in (int, float) or not math.isfinite(tl) or tl <= 0:
            raise APIError("INVALID_REQUEST", "time_limit must be a positive finite number", 400)
    if "num_workers" in value:
        nw = value["num_workers"]
        if type(nw) is not int or nw < 1:
            raise APIError("INVALID_REQUEST", "num_workers must be an integer >= 1", 400)
    if "random_seed" in value:
        rs = value["random_seed"]
        if type(rs) is not int or rs < 0:
            raise APIError("INVALID_REQUEST", "random_seed must be an integer >= 0", 400)
    if "objective" in value:
        obj = value["objective"]
        if not isinstance(obj, str) or not obj.strip():
            raise APIError("INVALID_REQUEST", "cp_sat.objective must be a non-empty string", 400)
    _enforce_request_ceilings(value, "cp_sat.")
    return dict(value)


def _adaptive_lns_config(value: Any) -> dict[str, Any]:
    allowed_keys = {
        "time_limit", "budget", "steps", "seed", "random_seed", "mode", "policy", "base_policy", "pool_refresh",
    }
    if not isinstance(value, dict) or set(value) - allowed_keys:
        unknown = sorted(set(value) - allowed_keys) if isinstance(value, dict) else []
        raise APIError("INVALID_REQUEST", f"Malformed Adaptive LNS configuration: unknown or invalid keys {unknown}", 400)
    if "time_limit" in value:
        tl = value["time_limit"]
        if type(tl) not in (int, float) or not math.isfinite(tl) or tl <= 0:
            raise APIError("INVALID_REQUEST", "adaptive_lns.time_limit must be a positive finite number", 400)
    for key in ("budget", "steps"):
        if key in value:
            v = value[key]
            if type(v) is not int or v <= 0:
                raise APIError("INVALID_REQUEST", f"adaptive_lns.{key} must be an integer >= 1", 400)
    for key in ("seed", "random_seed"):
        if key in value:
            v = value[key]
            if type(v) is not int or v < 0:
                raise APIError("INVALID_REQUEST", f"adaptive_lns.{key} must be an integer >= 0", 400)
    if "pool_refresh" in value and type(value["pool_refresh"]) is not bool:
        raise APIError("INVALID_REQUEST", "adaptive_lns.pool_refresh must be a boolean", 400)
    if "mode" in value:
        m = value["mode"]
        if m not in ("fixed_k4", "fixed_k6", "adaptive_k4_k6"):
            raise APIError("INVALID_REQUEST", f"adaptive_lns.mode must be one of ('fixed_k4', 'fixed_k6', 'adaptive_k4_k6'), got {m!r}", 400)
    for p_key in ("policy", "base_policy"):
        if p_key in value:
            p = value[p_key]
            allowed_policies = {
                "high_cost_priority",
                "consecutive_sliding_window",
                "deterministic_lexicographical",
                "pseudo_random_sample",
                "cross_resource_diverse",
                "high_cost_anchored_random",
            }
            if not isinstance(p, str) or p not in allowed_policies:
                raise APIError(
                    "INVALID_REQUEST",
                    f"adaptive_lns.{p_key} must be one of {sorted(allowed_policies)}, got {p!r}",
                    400,
                )
    if "policy" in value and "base_policy" in value and value["policy"] != value["base_policy"]:
        raise APIError(
            "INVALID_REQUEST",
            "adaptive_lns.policy and adaptive_lns.base_policy conflict; send one of them",
            400,
        )
    _enforce_request_ceilings({k: value[k] for k in ("time_limit",) if k in value}, "adaptive_lns.")
    return dict(value)


def _quantum_config(value: Any) -> dict[str, Any]:
    keys = {"quantum_strategy", "shots", "seed", "gamma", "beta", "gamma_grid", "beta_grid",
            "max_parameter_evaluations", "max_total_shots"}
    if not isinstance(value, dict) or set(value) - keys:
        raise APIError("INVALID_REQUEST", "Malformed quantum configuration", 400)
    strategy = value.get("quantum_strategy")
    if strategy is None:
        strategy = "fixed" if ("gamma" in value or "beta" in value) else "parameter_search"
    if strategy not in ("fixed", "parameter_search"):
        raise APIError("INVALID_REQUEST", "Invalid quantum_strategy", 400)
    for key in ("shots", "seed", "max_parameter_evaluations", "max_total_shots"):
        if key in value and type(value[key]) is not int:
            raise APIError("INVALID_REQUEST", f"{key} must be an integer", 400)
    for key in ("shots", "max_parameter_evaluations", "max_total_shots"):
        if key in value and value[key] <= 0:
            raise APIError("INVALID_REQUEST", f"{key} must be positive", 400)
    if value.get("max_parameter_evaluations", 1) > DEFAULT_MAX_PARAMETER_EVALUATIONS:
        raise APIError("INVALID_REQUEST", "parameter evaluation limit cannot exceed service bound", 400)
    if value.get("max_total_shots", 1) > DEFAULT_MAX_TOTAL_SHOTS:
        raise APIError("INVALID_REQUEST", "total shot limit cannot exceed service bound", 400)
    if strategy == "fixed" and ("gamma_grid" in value or "beta_grid" in value):
        raise APIError("INVALID_REQUEST", "Grids require parameter_search", 400)
    if strategy == "parameter_search" and ("gamma" in value or "beta" in value):
        raise APIError("INVALID_REQUEST", "Scalar parameters require fixed strategy", 400)
    for key in ("gamma", "beta"):
        if key in value and (type(value[key]) not in (int, float) or not math.isfinite(value[key])):
            raise APIError("INVALID_REQUEST", f"{key} must be finite numeric", 400)
    for key in ("gamma_grid", "beta_grid"):
        if key in value and (not isinstance(value[key], list) or not value[key] or
                             any(type(x) not in (int, float) or not math.isfinite(x) for x in value[key])):
            raise APIError("INVALID_REQUEST", f"{key} must be a nonempty finite numeric list", 400)
    # Enforce the hard service ceilings even when callers request a larger grid or shot count.
    grid_size = len(value.get("gamma_grid", [0.2, 0.7])) * len(value.get("beta_grid", [0.4, 0.8])) if strategy == "parameter_search" else 1
    if grid_size > min(value.get("max_parameter_evaluations", DEFAULT_MAX_PARAMETER_EVALUATIONS), DEFAULT_MAX_PARAMETER_EVALUATIONS):
        raise APIError("INVALID_REQUEST", "parameter evaluation budget exceeded", 400)
    if grid_size * value.get("shots", 1024) > min(value.get("max_total_shots", DEFAULT_MAX_TOTAL_SHOTS), DEFAULT_MAX_TOTAL_SHOTS):
        raise APIError("INVALID_REQUEST", "total quantum shot budget exceeded", 400)
    return dict(value)


def _service_error(exc: Exception) -> APIError:
    if isinstance(exc, IntakeError):
        status = exc.result.status
        code = {"NEEDS_CLARIFICATION": "INTAKE_NEEDS_CLARIFICATION", "AMBIGUOUS": "INTAKE_AMBIGUOUS",
                "UNSUPPORTED": "INTAKE_UNSUPPORTED", "INVALID": "INTAKE_INVALID"}[status]
        return APIError(code, str(exc), 409 if status in ("NEEDS_CLARIFICATION", "AMBIGUOUS") else 422,
                        {"intake": exc.result.to_dict()})
    if isinstance(exc, ProblemValidationError):
        return APIError("INVALID_PROBLEM", str(exc), 400)
    if isinstance(exc, SolutionValidationError):
        return APIError("SOLUTION_VALIDATION_FAILED", str(exc), 422)
    if isinstance(exc, InfeasibleAllocationError):
        return APIError("NO_FEASIBLE_ALLOCATION", str(exc), 422)
    if isinstance(exc, SolverExecutionError):
        msg = str(exc)
        if is_heuristic_no_allocation(exc):
            return APIError('HEURISTIC_NO_ALLOCATION', msg, 422)
        if msg.startswith('NO_FEASIBLE_SCHEDULE'):
            return APIError('NO_FEASIBLE_SCHEDULE', msg, 422)
        if msg.startswith('HEURISTIC_NO_SCHEDULE'):
            return APIError('HEURISTIC_NO_SCHEDULE', msg, 422)
        if msg.startswith('NO_VALID_CANDIDATE'):
            return APIError('NO_VALID_CANDIDATE', msg, 422)
        if "timed out" in msg.lower() or "timeout" in msg.lower():
            return APIError("SOLVER_TIMEOUT", msg, 504)
        if "unknown status" in msg.lower() or "solver_unknown" in msg.lower():
            return APIError("SOLVER_UNKNOWN", msg, 422)
        if "safety guard" in msg or "safety bound" in msg:
            return APIError("EXACT_SAFETY_BOUND", msg, 422)
        if "Unsupported capability" in msg or "capability limit" in msg or "Unsupported problem type" in msg:
            return APIError("UNSUPPORTED_CAPABILITY", msg, 422)
        return APIError("SOLVER_EXECUTION_FAILED", msg, 422)
    return APIError("INTERNAL_ERROR", "Internal service error", 500)


def _result(result: Any) -> JSONResponse:
    payload = result if isinstance(result, dict) else result.to_dict()
    try:
        json.dumps(payload, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise APIError("INTERNAL_ERROR", "Service returned non-JSON result", 500) from exc
    if payload.get("validation_status") != "VALID":
        raise APIError("SOLUTION_VALIDATION_FAILED", "Service returned an invalid solution", 422)
    return JSONResponse(payload)


def _execution_error(exc: ExecutionFailure) -> APIError:
    errors = {
        "timeout": ("solver_timeout", "Çözüm için ayrılan süre doldu. Yeniden deneyin.", 504),
        "solver_timeout": ("solver_timeout", "Çözüm zaman aşımına uğradı.", 504),
        "solver_unknown": ("solver_unknown", "Çözücü uygun bir çözüm bulamadı.", 422),
        "resource_limit": ("solver_resource_limit", "Çözüm bellek sınırını aştı.", 507),
        "busy": ("solver_busy", "Çözücü kapasitesi dolu. Lütfen tekrar deneyin.", 503),
        "queue_timeout": ("solver_busy", "Çözücü sırasında beklerken süre doldu; kapasite hâlâ dolu. Lütfen tekrar deneyin.", 503),
        "user_limit": ("solve_in_progress", "Önceki çözümünüz henüz bitmedi (çalışıyor veya sırada). Bitince yeniden deneyin.", 409),
        "validation_failed": ("solver_validation_failed", "Çözüm bağımsız doğrulamadan geçemedi.", 422),
        "safety_bound": ("EXACT_SAFETY_BOUND", "Kesin çözüm güvenlik sınırını aşıyor.", 422),
        "unsupported_capability": ("UNSUPPORTED_CAPABILITY", "Seçilen çözücü bu problemi desteklemiyor.", 422),
        "invalid_problem": ("INVALID_PROBLEM", "Problem verileri geçersiz.", 400),
        # #495, #496: kaynak tahsisi sezgiseli çözüm bulamadı; çözümsüzlük kanıtlanmadı (genel 500 değil).
        "heuristic_no_allocation": ("HEURISTIC_NO_ALLOCATION", "Sezgisel yöntem kaynak tahsisi bulamadı; çözümsüzlük kanıtlanmadı.", 422),
        "no_feasible_schedule": ("NO_FEASIBLE_SCHEDULE", "Tam arama uygulanabilir çizelge bulamadı.", 422),
        "heuristic_no_schedule": ("HEURISTIC_NO_SCHEDULE", "Sezgisel yöntem çizelge bulamadı; çözümsüzlük kanıtlanmadı.", 422),
        "no_feasible_allocation": ("NO_FEASIBLE_ALLOCATION", "Uygulanabilir kaynak tahsisi yok; çözümsüzlük kanıtlandı.", 422),
        # #492: karşılaştırmada hiçbir aday bağımsız doğrulamadan geçmedi; çözümsüzlük kanıtlanmadı.
        "no_valid_candidate": ("NO_VALID_CANDIDATE", "Karşılaştırmada bağımsız doğrulamadan geçen aday çıkmadı; çözümsüzlük kanıtlanmadı.", 422),
        "unsupported_platform": ("solver_execution_failed", "Bu sunucuda güvenli çözücü yürütmesi desteklenmiyor.", 503),
        "configuration": ("solver_execution_failed", "Çözücü yapılandırması geçersiz.", 503),
    }
    code, message, status = errors.get(exc.kind, ("solver_execution_failed", "Çözücü işlemi tamamlanamadı.", 500))
    result_status = {"timeout": "TIMEOUT", "solver_timeout": "TIMEOUT", "solver_unknown": "UNKNOWN",
                     "resource_limit": "RESOURCE_LIMIT",
                     "validation_failed": "VALIDATION_FAILED", "solver_error": "SOLVER_ERROR",
                     "crash": "SOLVER_ERROR"}.get(exc.kind)
    busy_reason = {"busy": "queue_full", "queue_timeout": "queue_timeout"}.get(exc.kind)
    headers = {"Retry-After": _solver_busy_retry_after()} if busy_reason else None
    details = {"status": result_status} if result_status else {"reason": busy_reason} if busy_reason else {}
    return APIError(code, message, status, details, headers)


def _emit_solve_event(request: Request, **fields: Any) -> None:
    """Olay hatası (eksik kapsam alanı vb.) çözüm yanıtını asla bozmaz."""
    try:
        scope = request.scope
        route = getattr(scope.get("route"), "path", None) or scope.get("path") or ""
        solve_event(request_id=_scope_request_id(scope), route=route,
                    user=(scope.get("state") or {}).get(_IDENTITY_STATE_KEY), **fields)
    except Exception:
        logger.warning("Solve event could not be written.", exc_info=True)


async def _execute(request: Request, kind: str, problem: Any, *, solver: str = "auto", operation: dict | None = None,
                   quantum: dict | None = None, cp_sat: dict | None = None, adaptive_lns: dict | None = None, evidence: bool = False) -> dict:
    async def disconnected() -> None:
        # The request body has already been read by each caller. ASGI receive
        # now yields the connection close event without consuming request data.
        while (await request.receive())["type"] != "http.disconnect":
            await asyncio.sleep(0.05)

    # #408: kimlik modu açıkken doğrulanmış kullanıcı başına tek çözüm (çalışan + kuyruktaki); kapalıyken sınır yok.
    user = (request.scope.get("state") or {}).get(_IDENTITY_STATE_KEY) if _identity_mode() == "proxy" else None
    ticket = QueueTicket()
    execution_report: dict[str, Any] = {}  # #489: çocuk VmHWM (K4 S9) olay satırına buradan gelir
    queue_token = _queue_token((getattr(request, "headers", None) or {}).get(QUEUE_TOKEN_HEADER))

    async def admitted() -> dict:
        try:
            config = ExecutionConfig.from_environment()
        except (ValueError, OverflowError):
            raise ExecutionFailure("configuration") from None
        # Kapasite doluysa bağlantı açıkken sırada bekler (en çok queue_wait_seconds); istemci koparsa
        # aşağıdaki disconnect yarışı görevi iptal eder ve istek kuyruktan düşer.
        async with admission.slot(user, max_active=config.max_active, queue_max=config.queue_max,
                                  wait_seconds=config.queue_wait_seconds, ticket=ticket, token=queue_token):
            return await execute(kind, problem.to_dict(), solver=solver, operation=operation, quantum=quantum,
                                 cp_sat=cp_sat, adaptive_lns=adaptive_lns, evidence=evidence, slot_held=True,
                                 report=execution_report)

    # K3 #364: çözüm başına tek olay satırı. ``status``/``outcome`` çözücü yürütmesinin sonucudur
    # (nihai HTTP yanıtı sonradan doğrulamada 422'ye dönebilir); ``active`` varışta dolu slot sayısıdır.
    # #408: iki 503 (kuyruk dolu, kuyruk zaman aşımı) ``outcome=busy`` kalır; ayrımı ``queue_outcome`` yapar.
    started = time.monotonic()
    active, max_active = capacity_snapshot()
    _, queue_max = queue_snapshot()
    outcome, outcome_status = "ok", 200
    solver_task = asyncio.create_task(admitted())
    disconnect_task = asyncio.create_task(disconnected())
    try:
        done, _ = await asyncio.wait((solver_task, disconnect_task), return_when=asyncio.FIRST_COMPLETED)
        if disconnect_task in done and solver_task not in done:
            solver_task.cancel()
            await asyncio.gather(solver_task, return_exceptions=True)
            raise asyncio.CancelledError
        return await solver_task
    except ExecutionFailure as exc:
        api_error = _execution_error(exc)
        outcome = "busy" if exc.kind == "queue_timeout" else exc.kind
        outcome_status = api_error.status
        raise api_error from exc
    except asyncio.CancelledError:
        outcome, outcome_status = "cancelled", 499
        raise
    except Exception:
        outcome, outcome_status = "internal_error", 500
        raise
    finally:
        if not solver_task.done():
            solver_task.cancel()
            await asyncio.gather(solver_task, return_exceptions=True)
        disconnect_task.cancel()
        await asyncio.gather(disconnect_task, return_exceptions=True)
        _emit_solve_event(request, solver=solver, kind=kind, outcome=outcome, status=outcome_status,
                          duration_ms=(time.monotonic() - started) * 1000, active=active, max_active=max_active,
                          queue_outcome=ticket.outcome, queue_wait_ms=ticket.wait_ms, queued_ahead=ticket.ahead,
                          queue_max=queue_max, child_vmhwm_kib=execution_report.get("child_vmhwm_kib"))


def _solve_options(body: dict[str, Any], problem: Any) -> dict[str, Any]:
    solver_id = body.get("solver", "auto")
    if solver_id in ("quantum_local", "cp_sat", "adaptive_lns", "adaptive_lns_matched"):
        registry = create_default_registry()
        if not registry.has(solver_id):
            raise APIError("UNSUPPORTED_SOLVER", f"Solver {solver_id!r} is not registered or unavailable", 422)
        capability = registry.get(solver_id).can_solve(problem)
        if not capability.can_solve:
            raise APIError("UNSUPPORTED_CAPABILITY", capability.reason or "Unsupported capability", 422)
    cp_sat = dict(body.get("cp_sat") or {})
    top_obj = body.get("objective")
    cp_obj = cp_sat.get("objective")

    if top_obj is not None and cp_obj is not None:
        from qit_solver.scheduling import normalize_scheduling_objective
        norm_top = normalize_scheduling_objective(top_obj)
        norm_cp = normalize_scheduling_objective(cp_obj)
        if norm_top != norm_cp:
            raise APIError(
                "INVALID_REQUEST",
                f"Conflicting objectives specified: top-level objective {top_obj!r} contradicts cp_sat.objective {cp_obj!r}",
                400,
                {"objective": top_obj, "cp_sat_objective": cp_obj},
            )

    eff_obj = top_obj if top_obj is not None else cp_obj
    if eff_obj is not None:
        cp_sat["objective"] = eff_obj

    return {
        "solver_id": solver_id,
        "quantum_config": body.get("quantum"),
        "cp_sat_config": cp_sat if cp_sat else None,
        "adaptive_lns_config": body.get("adaptive_lns"),
        "objective": eff_obj,
    }


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "qit-solver"}


@app.get("/ready", include_in_schema=False)
async def ready() -> JSONResponse:
    """Hazırlık (K3 #364): kapasite doluluğu, alt süreç başlatma, bellek ve disk. /health canlılık olarak kalır.

    Kimliksiz gövde yalnız durum ve boolean denetim adlarını taşır; sayısal ayrıntı olay günlüğündedir.
    Her örnek yalnız kendi durumunu bildirir (iki örnekli HA'da örnek başına).
    """
    code, body = await readiness(probe=probe_worker_launch, capacity_snapshot=capacity_snapshot,
                                queue_snapshot=queue_snapshot, llm_providers=configured_llm_providers,
                                config_checks=_identity_config_checks)
    return JSONResponse(body, status_code=code, headers={"Cache-Control": "no-store"})


# #467: canlı sıra numarası. İstemci her çözüm isteğine kendi ürettiği rastgele jetonu bu başlıkla ekler ve
# istek sürerken GET /v1/solver/queue/{jeton} ile kuyruktaki yerini sorar. Sıra örnek başınadır; nginx
# `hash $remote_user consistent` aynı kullanıcının yoklamasını çözüm isteğiyle aynı örneğe yönlendirir.
QUEUE_TOKEN_HEADER = "X-QIT-Queue-Token"
_QUEUE_TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{32,64}")


def _queue_token(raw: str | None) -> str | None:
    """Geçerli biçimdeki jeton; değilse ``None`` (çözüm isteği jetonsuz sürer, reddedilmez)."""
    return raw if raw is not None and _QUEUE_TOKEN_RE.fullmatch(raw) else None


@app.get("/v1/solver/queue/{token}")
def solver_queue_position(token: str, request: Request) -> JSONResponse:
    """Kuyruktaki yer: ``queued`` (``position`` 1'den başlar, ``queued_ahead``) veya ``running``.

    Bilinmeyen, biten, başka kullanıcıya ait veya geçersiz jeton aynı 404'ü alır; yanıt başka kullanıcı
    hakkında önündeki bekleyen sayısı dışında bilgi taşımaz.
    """
    user = (request.scope.get("state") or {}).get(_IDENTITY_STATE_KEY) if _identity_mode() == "proxy" else None
    status = admission.position(token, user) if _queue_token(token) else None
    if status is None:
        raise APIError("queue_token_not_found", "Bu jetonla sırada bekleyen veya çalışan çözüm yok.", 404,
                       headers={"Cache-Control": "no-store"})
    return JSONResponse(status, headers={"Cache-Control": "no-store"})


@app.get("/v1/capabilities")
def capabilities() -> dict[str, Any]:
    registry = create_default_registry()
    matrix = {family: [sid for sid in registry.list_solver_ids()
                       if family in registry.get(sid).supported_problem_families]
              for family in SUPPORTED_PROBLEM_FAMILIES}
    return {"api_version": "v1", "product_version": __version__, "problem_families": list(SUPPORTED_PROBLEM_FAMILIES),
            "solver_modes": list(SUPPORTED_SOLVER_IDS), "family_solver_capabilities": matrix,
            "objectives": {family: sorted(set(aliases.values())) for family, aliases in OBJECTIVES.items()},
            "intake_supported": True, "quantum_status": "EXPERIMENTAL_ONLY",
            "natural_language_draft": True, "natural_language_auto_solve": False,
            "human_approval_required": True, "problem_draft_interpretation": "deterministic_mvp",
            "deterministic_interpreter": True, "llm_interpreter_boundary": True,
            "configured_llm_providers": configured_llm_providers()}


@app.post('/v1/business/workforce/model')
async def workforce_business_model(request: Request) -> JSONResponse:
    body = await _envelope(request, {'problem'})
    try:
        result = await run_in_threadpool(build_workforce_model, body['problem'])
    except WorkforceInputError as exc:
        raise APIError(exc.code, str(exc), 422, {'recovery': exc.recovery}) from exc
    return JSONResponse(result)


@app.post('/v1/business/workforce/import')
async def workforce_import(request: Request) -> JSONResponse:
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 4 * MAX_FILE_BYTES + 100_000:
            raise APIError('IMPORT_TOO_LARGE', 'Yükleme boyutu sınırı aşıldı.', 413)

    async def receive() -> dict:
        return {'type': 'http.request', 'body': bytes(body), 'more_body': False}

    bounded_request = Request(request.scope, receive)
    try:
        async with bounded_request.form(max_files=4, max_fields=0) as form:
            if len(form) != len(set(form.keys())) or set(form) not in ({'employees', 'tasks'}, {'workbook'}):
                raise APIError('INVALID_IMPORT', 'İki CSV dosyası veya tek Excel dosyası seçin.', 400)
            files = {}
            for key, value in form.items():
                if not isinstance(value, UploadFile):
                    raise APIError('INVALID_IMPORT', 'Dosya alanı bekleniyor.', 400)
                data = await value.read(MAX_FILE_BYTES + 1)
                files[key] = (value.filename or 'dosya', data)
        result = await run_in_threadpool(import_workforce, **files)
    except WorkforceImportError as exc:
        return JSONResponse({'valid': False, 'facts': None, 'employees': [], 'tasks': [],
                             'issues': exc.issues, 'counts': {'employees': 0, 'tasks': 0}}, status_code=422)
    return JSONResponse(result, status_code=200 if result['valid'] else 422)


@app.get('/v1/business/workforce/template/{kind}')
def workforce_template(kind: str) -> Response:
    if kind not in ('employees', 'tasks', 'excel'):
        raise APIError('INVALID_TEMPLATE', 'Şablon bulunamadı.', 404)
    filename = f'qit-{kind}.xlsx' if kind == 'excel' else f'qit-{kind}.csv'
    return Response(template_bytes(kind), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if kind == 'excel' else 'text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{filename}"', 'X-Content-Type-Options': 'nosniff'})


@app.post('/v1/business/production/import')
async def production_import(request: Request) -> JSONResponse:
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 2 * MAX_FILE_BYTES + 100_000:
            raise APIError('IMPORT_TOO_LARGE', 'Yükleme boyutu sınırı aşıldı.', 413)
    async def receive() -> dict:
        return {'type': 'http.request', 'body': bytes(body), 'more_body': False}
    bounded_request = Request(request.scope, receive)
    try:
        async with bounded_request.form(max_files=3, max_fields=0) as form:
            if set(form) & {'calendar', 'metadata'}:
                raise APIError('UNSUPPORTED_CALENDAR_INPUT', 'Takvimli CSV v2 henüz desteklenmiyor.', 422)
            if len(form) != len(set(form.keys())) or set(form) not in ({'machines', 'jobs'}, {'workbook'}):
                raise APIError('INVALID_IMPORT', 'İki CSV dosyası veya tek Excel dosyası seçin.', 400)
            files = {}
            for key, value in form.items():
                if not isinstance(value, UploadFile):
                    raise APIError('INVALID_IMPORT', 'Dosya alanı bekleniyor.', 400)
                files[key] = (value.filename or 'dosya', await value.read(MAX_FILE_BYTES + 1))
        result = await run_in_threadpool(import_production, **files)
    except WorkforceImportError as exc:
        return JSONResponse({'valid': False, 'machines': [], 'jobs': [], 'issues': exc.issues,
                             'counts': {'machines': 0, 'jobs': 0},
                             'code': 'UNSUPPORTED_CALENDAR_INPUT' if any('UNSUPPORTED_CALENDAR_INPUT' in x.get('message', '') for x in exc.issues) else 'INVALID_IMPORT'}, status_code=422)
    if not result['valid'] and any('UNSUPPORTED_CALENDAR_INPUT' in x.get('message', '') for x in result['issues']):
        result['code'] = 'UNSUPPORTED_CALENDAR_INPUT'
    return JSONResponse(result, status_code=200 if result['valid'] else 422)


@app.get('/v1/business/production/template/{kind}')
def production_template(kind: str) -> Response:
    if kind not in ('machines', 'jobs', 'excel'):
        raise APIError('INVALID_TEMPLATE', 'Şablon bulunamadı.', 404)
    filename = f'qit-production-{kind}.xlsx' if kind == 'excel' else f'qit-production-{kind}.csv'
    return Response(production_template_bytes(kind), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if kind == 'excel' else 'text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{filename}"', 'X-Content-Type-Options': 'nosniff'})


def _v2_error(code: str, issue: dict, status: int, counts: dict | None = None) -> JSONResponse:
    # K1 (#361): IMPORT_BUSY uygulama kaynaklıdır (nginx 429'u gövdesizdir/HTML'dir) ve yeniden deneme süresi taşır.
    headers = {'Retry-After': _import_busy_retry_after()} if code == 'IMPORT_BUSY' else None
    return JSONResponse({'valid': False, 'canonical_problem': None, 'code': code, 'issues': [issue],
                         'counts': counts or {'machines': 0, 'jobs': 0, 'calendar': 0}}, status_code=status,
                        headers=headers)


@app.get('/v1/business/production/template-v2/{kind}')
def production_v2_template(kind: str) -> Response:
    if kind not in (*V2_HEADERS, 'excel'):
        raise APIError('INVALID_TEMPLATE', 'Şablon bulunamadı.', 404)
    filename = 'qit-production-v2.xlsx' if kind == 'excel' else kind + '.csv'
    return Response(template_bytes_v2(kind),
                    media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if kind == 'excel' else 'text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{filename}"', 'X-Content-Type-Options': 'nosniff'})


def _v2_exception(exc: SnapshotError) -> APIError:
    return APIError(exc.code, exc.code, exc.status)


_V2_COOKIE = 'qit_production_v2'
_V2_COOKIE_PATH = '/v1/business/production'
# Süreç başına rastgele imza anahtarı: yeniden başlatmada oturumlar zaten kaybolur (bellek içi depo),
# bu yüzden anahtarın kalıcı olması gerekmez. Çok işçili dağıtım bu tasarımı desteklemez (pilot tek işçilidir).
_V2_COOKIE_KEY = secrets.token_bytes(32)


def _v2_mac(session_id: str) -> str:
    return hmac.new(_V2_COOKIE_KEY, session_id.encode(), hashlib.sha256).hexdigest()


def _v2_new_session() -> str:
    """Sunucunun ürettiği oturum belirteci: ``<kimlik>.<HMAC>``. Çerez değeri ve sahip girdisi bunun kendisidir."""
    session_id = secrets.token_urlsafe(32)
    return f'{session_id}.{_v2_mac(session_id)}'


def _v2_valid(value: str | None) -> bool:
    if not isinstance(value, str) or value.count('.') != 1:
        return False
    session_id, mac = value.split('.', 1)
    return bool(session_id) and hmac.compare_digest(_v2_mac(session_id), mac)


def _v2_session(request: Request, *, create: bool = False) -> str | None:
    """Yalnız sunucunun imzaladığı oturum belirtecini kabul eder; depo anahtarını döndürür.

    Tanınmayan, bozuk veya imzasız çerez yok sayılır (çerezsiz istekle aynı davranış): okuma yolları
    oturumsuz sonuç alır, ``create=True`` yolları yeni belirteç üretir ve çerezi bununla değiştirir.
    İstemci tarafından seçilen bir kimlik asla kabul edilmez (oturum sabitleme). Kimlik modunda anahtar
    ``kullanıcı + "\\0" + belirteç`` olur: başka kullanıcının çereziyle gelen istek farklı sahiptir.
    """
    user = _request_user(request)
    value = request.cookies.get(_V2_COOKIE)
    if _v2_valid(value):
        return v2_session_key(value, user)
    return v2_session_key(_v2_new_session(), user) if create else None


def _v2_set_cookie(response: Response, request: Request, session: str) -> None:
    # Depo anahtarındaki kullanıcı öneki çereze yazılmaz; çerez yalnız imzalı belirteci taşır.
    response.set_cookie(_V2_COOKIE, session.rpartition('\0')[2], httponly=True, samesite='strict',
                        secure=_cookie_secure(request), path=_V2_COOKIE_PATH,
                        max_age=SESSION_TTL_SECONDS)


def _v2_origin(request: Request) -> None:
    problem = _boundary_problem(request.headers, request.method, scheme=request.url.scheme, scope=request.scope)
    if problem is not None:
        raise APIError('INVALID_REQUEST', problem, 400)


def _cookie_secure(request: Request) -> bool:
    """Determine whether session cookies should have the Secure flag.

    Under HTTPS localhost pilot (behind trusted Nginx TLS termination or direct TLS),
    the Secure flag is mandatory. Under direct HTTP development mode, cookies remain
    non-Secure so that local development workflows are not broken.
    """
    if os.getenv("QIT_SECURE_COOKIES", "").strip().lower() in ("1", "true", "yes", "on"):
        return True
    return _effective_scheme(request.headers, scope_scheme=request.url.scheme, scope=request.scope) == "https"


def _editor_tab(request: Request) -> str:
    value = request.headers.get("x-qit-tab-id")
    try:
        if isinstance(value, str) and str(uuid.UUID(value, version=4)) == value:
            return value
    except (ValueError, AttributeError):
        pass
    raise APIError("INVALID_REQUEST", "Geçerli sekme kimliği gerekli.", 400)


def _editor_error(exc: EditorError) -> APIError:
    return APIError(exc.code, exc.code, exc.status,
                    {"issues": [exc.issue]} if exc.issue else {})


async def _editor_json(request: Request) -> dict:
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise APIError("INVALID_REQUEST", "application/json gerekli.", 400)
    limit = 2 * 1024 * 1024
    length = request.headers.get("content-length")
    if length and length.isdecimal() and int(length) > limit:
        raise APIError("EDITOR_BODY_LIMIT", "Editör JSON sınırı aşıldı.", 413)
    chunks = bytearray()
    async for chunk in request.stream():
        chunks.extend(chunk)
        if len(chunks) > limit:
            raise APIError("EDITOR_BODY_LIMIT", "Editör JSON sınırı aşıldı.", 413)
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Yinelenen JSON anahtarı.")
            result[key] = value
        return result
    try:
        body = json.loads(chunks, object_pairs_hook=pairs, parse_constant=_reject_constant)
    except (ValueError, UnicodeDecodeError) as exc:
        raise APIError("INVALID_REQUEST", "Geçersiz JSON.", 400) from exc
    if not isinstance(body, dict) or not _finite(body):
        raise APIError("INVALID_REQUEST", "JSON nesnesi gerekli.", 400)
    return body


def _editor_epoch(body: dict) -> int:
    value = body.get("session_epoch")
    if type(value) is not int or value < 0:
        raise APIError("INVALID_REQUEST", "Geçerli session_epoch gerekli.", 400)
    return value


@app.post('/v1/business/production/editor/state')
async def production_editor_state(request: Request) -> JSONResponse:
    _v2_origin(request)
    tab = _editor_tab(request)
    if await _editor_json(request):
        raise APIError("INVALID_REQUEST", "Boş JSON nesnesi gerekli.", 400)
    return JSONResponse(v2_store.editor_state(_v2_session(request), tab))


@app.post('/v1/business/production/editor/start')
async def production_editor_start(request: Request) -> JSONResponse:
    _v2_origin(request)
    tab = _editor_tab(request)
    body = await _editor_json(request)
    if set(body) != {"source", "session_epoch"} or not isinstance(body["source"], dict):
        raise APIError("INVALID_REQUEST", "Geçersiz editor/start gövdesi.", 400)
    epoch = _editor_epoch(body)
    source = body["source"]
    if source.get("kind") == "manual" and set(source) == {"kind", "manual_problem"}:
        try:
            problem = manual_problem(source["manual_problem"])
        except EditorError as exc:
            raise _editor_error(exc) from exc
        source_kind = source_id = digest = None
    elif source.get("kind") in ("import_preview", "import_approval") and set(source) == {"kind", "id", "canonical_sha256"}:
        if not isinstance(source["id"], str) or not isinstance(source["canonical_sha256"], str):
            raise APIError("INVALID_REQUEST", "Kaynak kimliği/özeti gerekli.", 400)
        problem = None
        source_kind = source["kind"]
        source_id, digest = source["id"], source["canonical_sha256"]
    else:
        raise APIError("INVALID_REQUEST", "Geçersiz editör kaynağı.", 400)
    session = _v2_session(request, create=True)
    try:
        result = v2_store.editor_start(session, tab, epoch, source_kind=source_kind, source_id=source_id,
                                       source_digest=digest, manual=problem)
    except SnapshotError as exc:
        raise _v2_exception(exc) from exc
    response = JSONResponse(result)
    _v2_set_cookie(response, request, session)
    return response


@app.post('/v1/business/production/editor/preview')
async def production_editor_preview(request: Request) -> JSONResponse:
    _v2_origin(request)
    tab = _editor_tab(request)
    body = await _editor_json(request)
    if type(body.get("editor_revision")) is not int or body["editor_revision"] < 0 or not isinstance(body.get("edit_id"), str):
        raise APIError("INVALID_REQUEST", "Geçersiz editör revizyonu/kimliği.", 400)
    epoch = _editor_epoch(body)
    session = _v2_session(request)
    try:
        source = v2_store.editor_reserve(session, body["edit_id"], tab, epoch, body["editor_revision"])
        try:
            problem = await run_in_threadpool(preview_problem, source, body)
            result = v2_store.editor_finish(session, body["edit_id"], tab, epoch, problem)
            return JSONResponse(result)
        finally:
            v2_store.editor_release(session, body["edit_id"])
    except EditorError as exc:
        raise _editor_error(exc) from exc
    except SnapshotError as exc:
        raise _v2_exception(exc) from exc


@app.post('/v1/business/production/editor/canonical')
async def production_editor_canonical(request: Request) -> Response:
    _v2_origin(request)
    tab = _editor_tab(request)
    body = await _editor_json(request)
    if set(body) != {"approval_id", "session_epoch"} or not isinstance(body["approval_id"], str):
        raise APIError("INVALID_REQUEST", "Geçersiz canonical isteği.", 400)
    try:
        problem, digest = v2_store.approved(_v2_session(request), body["approval_id"],
                                             tab_id=tab, epoch=_editor_epoch(body))
    except SnapshotError as exc:
        raise _v2_exception(exc) from exc
    return Response(canonical_bytes(problem), media_type="application/json",
                    headers={"X-QIT-Canonical-SHA256": digest})


async def _v2_json(request: Request, allowed: set[str]) -> dict:
    body = await _editor_json(request)
    if not isinstance(body, dict) or not _finite(body) or set(body) - allowed or 'problem' in body:
        raise APIError('INVALID_REQUEST', 'Geçersiz v2 istek alanları.', 400)
    if 'solver' in body and body['solver'] not in SUPPORTED_SOLVER_IDS:
        raise APIError('UNSUPPORTED_SOLVER', 'Desteklenmeyen çözücü.', 422)
    return body


@app.post('/v1/business/production/preview')
async def production_v2_preview(request: Request) -> JSONResponse:
    _v2_origin(request)
    session = _v2_session(request, create=True)
    generation = v2_store.invalidate(session)
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > BODY_LIMIT:
            return _v2_error('IMPORT_BODY_LIMIT', {'file': 'yükleme', 'row': None, 'column': None,
                             'code': 'IMPORT_BODY_LIMIT', 'message': 'Toplam yük sınırı aşıldı.'}, 413)
    async def receive() -> dict:
        return {'type': 'http.request', 'body': bytes(body), 'more_body': False}
    bounded = Request(request.scope, receive)
    try:
        async with bounded.form(max_files=5, max_fields=0) as form:
            items = list(form.multi_items())
            keys = [key for key, _ in items]
            if len(keys) != len(set(keys)) or set(keys) not in (set(V2_HEADERS), {'workbook'}):
                raise V2Error('INVALID_IMPORT', 'Tam dört CSV veya tek XLSX gerekli; alan tekrar edemez.', status=400)
            files = {}
            for key, value in items:
                if not isinstance(value, UploadFile):
                    raise V2Error('INVALID_IMPORT', 'Dosya alanı bekleniyor.', status=400, field=key)
                data = await value.read(FILE_LIMIT + 1)
                if len(data) > FILE_LIMIT:
                    raise V2Error('IMPORT_ZIP_LIMIT' if key == 'workbook' else 'IMPORT_FILE_LIMIT',
                                  'Tek dosya sınırı aşıldı.', status=413, file=value.filename or key)
                files[key] = (value.filename or key, data)
        result = await import_isolated(files)
        saved = v2_store.create(session, result['canonical_problem'], generation=generation)
        response = JSONResponse({**result, **saved})
        _v2_set_cookie(response, request, session)
        return response
    except V2Error as exc:
        return _v2_error(exc.code, exc.issue, exc.status)
    except StarletteHTTPException as exc:
        return _v2_error('INVALID_IMPORT', {'file': 'yükleme', 'row': None, 'column': None,
                         'code': 'INVALID_IMPORT', 'message': str(exc.detail)}, 400)
    except ImportFailure as exc:
        return _v2_error(exc.code, exc.issue, exc.status)
    except SnapshotError as exc:
        return _v2_error(exc.code, {'file': 'yükleme', 'row': None, 'column': None,
                                    'code': exc.code, 'message': exc.code}, exc.status)


@app.post('/v1/business/production/logout')
async def production_v2_logout(request: Request) -> JSONResponse:
    """Çıkış (K2, #366): bu tarayıcı oturumunun sunucu kaydını siler ve v2 oturum çerezini siler.

    Yalnız bu oturum etkilenir; kullanıcının başka tarayıcıdaki oturumu ve başka kullanıcılar etkilenmez.
    nginx Basic Auth kimliği tarayıcıda kalır: sonraki istek yeniden kimliklenir ve yeni, boş bir oturum alır.
    Çerezsiz veya geçersiz çerezle çağrı da başarılıdır (idempotent).
    """
    _v2_origin(request)
    session = _v2_session(request)
    removed = v2_store.purge_session(session) if session else False
    user = _request_user(request)
    if user is not None:
        emit_event('account_logout', request_id=_scope_request_id(request.scope), user_hash=user_hash(user),
                   had_session=bool(removed))
    response = JSONResponse({'logged_out': True}, headers={'Cache-Control': 'no-store'})
    response.delete_cookie(_V2_COOKIE, path=_V2_COOKIE_PATH, secure=_cookie_secure(request), httponly=True,
                           samesite='strict')
    return response


@app.post('/v1/business/production/invalidate')
async def production_v2_invalidate(request: Request) -> JSONResponse:
    _v2_origin(request)
    existing = _v2_session(request)
    session = existing or _v2_session(request, create=True)
    if request.headers.get('content-type', '').split(';', 1)[0].strip().lower() == 'application/json':
        body = await _editor_json(request)
        if set(body) != {'session_epoch'}:
            raise APIError('INVALID_REQUEST', 'Geçersiz invalidate isteği.', 400)
        epoch = _editor_epoch(body)
        tab = _editor_tab(request)
        try:
            next_epoch = v2_store.editor_invalidate(session, tab, epoch)
        except SnapshotError as exc:
            raise _v2_exception(exc) from exc
    else:
        epoch = None
        try:
            v2_store.legacy_invalidate(session)
        except SnapshotError as exc:
            raise _v2_exception(exc) from exc
    result = {'invalidated': True}
    if epoch is not None:
        result['session_epoch'] = next_epoch
    response = JSONResponse(result)
    if not existing:
        _v2_set_cookie(response, request, session)
    return response


@app.post('/v1/business/production/approve')
async def production_v2_approve(request: Request) -> JSONResponse:
    _v2_origin(request)
    body = await _v2_json(request, {'preview_id', 'canonical_sha256', 'session_epoch'})
    if not isinstance(body.get('preview_id'), str) or not isinstance(body.get('canonical_sha256'), str):
        raise APIError('INVALID_REQUEST', 'Kimlik ve özet gerekli.', 400)
    session = _v2_session(request)
    try:
        result = v2_store.approve(session, body['preview_id'], body['canonical_sha256'],
                                  tab_id=request.headers.get('x-qit-tab-id'),
                                  epoch=_editor_epoch(body) if 'session_epoch' in body else None)
    except SnapshotError as exc:
        raise _v2_exception(exc) from exc
    response = JSONResponse(result)
    # approve kaydın ömrünü onay anından +TTL uzatır; çerez de aynı değerle yenilenir ki
    # tarayıcı çerezi kayıttan önce silip decision/solve|export çağrılarını OWNER_MISMATCH'e düşürmesin.
    _v2_set_cookie(response, request, session)
    return response


async def _v2_decision(request: Request, kind: str) -> JSONResponse:
    _v2_origin(request)
    allowed = ({'approval_id', 'solver', 'operation', 'operation_id'} if kind == 'scenario'
               else {'approval_id', 'solver'} if kind == 'solve' else {'approval_id'})
    allowed |= {'session_epoch', 'canonical_sha256'}
    body = await _v2_json(request, allowed)
    approval_id = body.get('approval_id')
    if not isinstance(approval_id, str):
        raise APIError('INVALID_REQUEST', 'approval_id gerekli.', 400)
    session = _v2_session(request)
    epoch = _editor_epoch(body) if 'session_epoch' in body else None
    tab = request.headers.get('x-qit-tab-id')
    try:
        problem_data, digest = v2_store.approved(session, approval_id, tab_id=tab, epoch=epoch,
                                                  digest=body.get('canonical_sha256'))
        problem = parse_problem_dict(problem_data)
        if hashlib.sha256(canonical_bytes(problem.to_dict())).hexdigest() != digest:
            raise APIError('INTERNAL_ERROR', 'Snapshot özeti uyuşmuyor.', 500)
        if kind in ('solve', 'scenario'):
            _solve_options(body, problem)
        operation = body.get('operation')
        allowed_scenario_keys = {
            'type', 'resource', 'capacity', 'machine', 'job', 'operation_id',
            'due_date', 'priority_weight', 'weight', 'duration', 'processing_time',
            'start', 'end', 'from_family', 'to_family', 'setup_time'
        }
        if kind == 'scenario' and (not isinstance(operation, dict) or set(operation) - allowed_scenario_keys):
            raise APIError('INVALID_REQUEST', 'Geçersiz senaryo işlemi.', 400)
        operation_id = body.get('operation_id')
        if kind == 'scenario':
            try:
                valid_id = isinstance(operation_id, str) and str(uuid.UUID(operation_id, version=4)) == operation_id
            except (ValueError, AttributeError):
                valid_id = False
            if not valid_id:
                raise APIError('INVALID_REQUEST', 'Geçerli operation_id gerekli.', 400)
            v2_store.begin_scenario(session, approval_id, operation_id, tab_id=tab, epoch=epoch)
        result = await _execute(request, 'decision_' + kind, problem,
                                solver=body.get('solver', 'auto'), operation=operation)
        baseline = result.get('baseline') if kind == 'scenario' else result
        if hashlib.sha256(canonical_bytes(baseline['problem'] if kind != 'compare' else result['problem'])).hexdigest() != digest:
            raise APIError('SOLVER_VALIDATION_FAILED', 'Karar baseline özeti uyuşmuyor.', 422)
        if kind == 'scenario':
            result['operation_id'] = operation_id
        v2_store.decision_finish(session, approval_id, tab_id=tab, epoch=epoch, digest=digest,
                                  packet=result if kind in ('solve', 'scenario') else None,
                                  scenario=kind == 'scenario', operation_id=operation_id)
        return JSONResponse(result)
    except SnapshotError as exc:
        raise _v2_exception(exc) from exc
    except (ProblemValidationError, SolutionValidationError, SolverExecutionError) as exc:
        raise _service_error(exc) from exc


@app.post('/v1/business/production/decision/solve')
async def production_v2_solve(request: Request) -> JSONResponse:
    return await _v2_decision(request, 'solve')


@app.post('/v1/business/production/decision/compare')
async def production_v2_compare(request: Request) -> JSONResponse:
    return await _v2_decision(request, 'compare')


@app.post('/v1/business/production/decision/scenario')
async def production_v2_scenario(request: Request) -> JSONResponse:
    return await _v2_decision(request, 'scenario')


@app.post('/v1/business/production/decision/export')
async def production_v2_export(request: Request) -> JSONResponse:
    _v2_origin(request)
    body = await _v2_json(request, {'approval_id', 'scenario', 'operation_id', 'session_epoch', 'canonical_sha256'})
    if not isinstance(body.get('approval_id'), str) or type(body.get('scenario', False)) is not bool:
        raise APIError('INVALID_REQUEST', 'Geçersiz export isteği.', 400)
    if body.get('scenario') and not isinstance(body.get('operation_id'), str) or not body.get('scenario') and 'operation_id' in body:
        raise APIError('INVALID_REQUEST', 'Geçersiz operation_id.', 400)
    try:
        packet = v2_store.export(_v2_session(request), body['approval_id'], scenario=body.get('scenario', False),
                                 operation_id=body.get('operation_id'),
                                 tab_id=request.headers.get('x-qit-tab-id'),
                                 epoch=_editor_epoch(body) if 'session_epoch' in body else None,
                                 digest=body.get('canonical_sha256'))
        return JSONResponse(packet)
    except SnapshotError as exc:
        raise _v2_exception(exc) from exc


LLM_DEFAULT_MAX_ACTIVE = 2
LLM_RETRY_AFTER_SECONDS = "5"
# Çözüm slotlarından (http_execution.capacity) bağımsız, yalnız LLM yorumlama çağrıları için tavan.
llm_capacity = SolverCapacity()


def _llm_max_active() -> int:
    try:
        value = int(os.getenv("QIT_HTTP_LLM_MAX_ACTIVE", str(LLM_DEFAULT_MAX_ACTIVE)))
    except ValueError:
        return LLM_DEFAULT_MAX_ACTIVE
    return value if value >= 1 else LLM_DEFAULT_MAX_ACTIVE


def _interpret_deterministic(text: Any, data: Any) -> dict[str, Any]:
    draft = DeterministicProblemInterpreter().interpret(text, data)
    return {"draft": draft.to_dict(), "preview": draft_preview(draft)}


def _interpret_llm_slot(provider: str, text: Any, data: Any, send_data: bool = False) -> dict[str, Any]:
    # Slot, çağıran görev iptal olsa bile iş parçacığı bitince bırakılır.
    # Sağlayıcıya kullanıcı kimliği/çerez/oturum geçirilmez: bu işlev yalnız metin, veri ve onay bayrağı alır.
    try:
        draft = LLMProblemInterpreter(provider).interpret(text, data, send_data=send_data)
        return {"draft": draft.to_dict(), "preview": draft_preview(draft),
                "data_sent_to_provider": bool(send_data and isinstance(data, dict) and data)}
    finally:
        llm_capacity.release()


@app.post("/v1/interpret")
async def interpret_request(request: Request) -> JSONResponse:
    raw = await _json_body(request)
    try:
        body = json.loads(raw, parse_constant=_reject_constant)
        if not isinstance(body, dict) or set(body) - {"text", "data", "interpreter", "provider", "llm_data_consent"} or not _finite(body):
            raise ValueError("Expected finite object with text and optional data")
        interpreter = body.get("interpreter", "deterministic")
        if "llm_data_consent" in body and type(body["llm_data_consent"]) is not bool:
            raise ValueError("llm_data_consent must be a boolean")
        if interpreter == "deterministic":
            if "provider" in body or "llm_data_consent" in body:
                raise ValueError("provider and llm_data_consent require llm interpreter")
            payload = await run_in_threadpool(_interpret_deterministic, body.get("text"), body.get("data"))
        elif interpreter == "llm":
            if not isinstance(body.get("provider"), str):
                raise APIError("INTERPRETER_UNAVAILABLE", "An available provider must be selected", 422)
            # Sunucu izin listesi (QIT_LLM_PROVIDER): listede olmayan sağlayıcıya, anahtar olsa bile, çağrı yok.
            if not provider_allowed(body["provider"]) or body["provider"] not in configured_llm_providers():
                raise APIError("INTERPRETER_UNAVAILABLE", "Requested LLM provider is unavailable", 422)
            if not llm_capacity.acquire(_llm_max_active()):
                raise APIError("LLM_BUSY", "LLM interpretation capacity is busy; retry shortly", 503,
                               headers={"Retry-After": LLM_RETRY_AFTER_SECONDS})
            started = time.monotonic()
            failure: BaseException | None = None
            try:
                payload = await run_in_threadpool(_interpret_llm_slot, body["provider"], body.get("text"),
                                                    body.get("data"), body.get("llm_data_consent", False))
            except BaseException as exc:  # olay günlüğü için kaydedilir, aynen yeniden fırlatılır
                failure = exc
                raise
            finally:
                record_interpret(request_id=_scope_request_id(request.scope), provider=body["provider"], exc=failure,
                                 duration_ms=(time.monotonic() - started) * 1000.0, active=llm_capacity.snapshot(),
                                 max_active=_llm_max_active(), user=(request.scope.get("state") or {}).get(_IDENTITY_STATE_KEY))
        else:
            raise APIError("INTERPRETER_UNAVAILABLE", "Requested interpreter is unavailable", 422)
        return JSONResponse(payload)
    except InterpretationFailure as exc:
        raise APIError(exc.code, str(exc), 422 if exc.code != "PROVIDER_FAILURE" else 502) from exc
    except (ValueError, UnicodeDecodeError, DraftError) as exc:
        raise APIError("INVALID_REQUEST", str(exc), 400) from exc


@app.post("/v1/solve-draft")
async def solve_from_draft(request: Request) -> JSONResponse:
    raw = await _json_body(request)
    try:
        body = json.loads(raw, parse_constant=_reject_constant)
        if not isinstance(body, dict) or set(body) - {"draft", "approval", "solver", "quantum", "cp_sat"} or not _finite(body):
            raise APIError("INVALID_REQUEST", "Malformed draft solve request", 400)
        if body.get("approval") is not True:
            raise APIError("APPROVAL_REQUIRED", "Explicit approval is required", 409)
        if not isinstance(body.get("draft"), dict):
            raise APIError("INVALID_REQUEST", "draft must be an object", 400)
        solver_id = body.get("solver", "auto")
        if solver_id not in SUPPORTED_SOLVER_IDS:
            raise APIError("UNSUPPORTED_SOLVER", "Unsupported solver", 422)
        modeled = draft_to_intake(body["draft"], approval=True)
        envelope_data = {"solver": solver_id}
        if "quantum" in body:
            envelope_data["quantum"] = _quantum_config(body["quantum"])
            if solver_id != "quantum_local":
                raise APIError("INVALID_REQUEST", "quantum settings require solver quantum_local", 400)
        if "cp_sat" in body:
            envelope_data["cp_sat"] = _cp_sat_config(body["cp_sat"])
            if solver_id not in ("cp_sat", "auto"):
                raise APIError("INVALID_REQUEST", "cp_sat settings require solver cp_sat or auto", 400)
        options = _solve_options(envelope_data, modeled.canonical_problem)
        result = await _execute(
            request, "solve", modeled.canonical_problem,
            solver=options["solver_id"],
            quantum=options["quantum_config"],
            cp_sat=options["cp_sat_config"],
        )
        return _result(result)
    except (ValueError, UnicodeDecodeError, DraftError) as exc:
        raise APIError("INVALID_DRAFT", str(exc), 422) from exc
    except (ProblemValidationError, SolutionValidationError, SolverExecutionError) as exc:
        raise _service_error(exc) from exc


@app.post("/v1/model")
async def model(request: Request) -> JSONResponse:
    body = await _envelope(request, {"problem", "strict"})
    result = await run_in_threadpool(intake, body["problem"], strict=body.get("strict", False))
    return JSONResponse(result.to_dict())


@app.post("/v1/solve")
async def solve_canonical(request: Request) -> JSONResponse:
    body = await _envelope(request, {"problem", "solver", "quantum", "cp_sat", "adaptive_lns", "include_evidence", "objective"})
    try:
        problem = parse_problem_dict(body["problem"])
        options = _solve_options(body, problem)
        result = await _execute(
            request, "solve", problem,
            solver=options["solver_id"],
            quantum=options["quantum_config"],
            cp_sat=options["cp_sat_config"],
            adaptive_lns=options.get("adaptive_lns_config"),
            evidence=body.get("include_evidence", False),
        )
        return _result(result)
    except (ProblemValidationError, SolutionValidationError, SolverExecutionError) as exc:
        raise _service_error(exc) from exc


@app.post("/v1/solve-intake")
async def solve_from_intake(request: Request) -> JSONResponse:
    body = await _envelope(request, {"problem", "solver", "strict", "quantum", "cp_sat", "adaptive_lns", "objective"})
    try:
        modeled = intake(body["problem"], strict=body.get("strict", False))
        if modeled.status != "READY":
            raise IntakeError(modeled)
        options = _solve_options(body, modeled.canonical_problem)
        result = await _execute(
            request, "solve", modeled.canonical_problem,
            solver=options["solver_id"],
            quantum=options["quantum_config"],
            cp_sat=options["cp_sat_config"],
            adaptive_lns=options.get("adaptive_lns_config"),
        )
        return _result(result)
    except (IntakeError, ProblemValidationError, SolutionValidationError, SolverExecutionError) as exc:
        raise _service_error(exc) from exc


@app.post('/v1/decision/solve')
async def decision_solve(request: Request) -> JSONResponse:
    body = await _envelope(request, {'problem', 'solver'})
    try:
        problem = parse_problem_dict(body['problem'])
        _solve_options(body, problem)
        return JSONResponse(await _execute(request, "decision_solve", problem, solver=body.get('solver', 'auto')))
    except (ProblemValidationError, SolutionValidationError, SolverExecutionError) as exc:
        raise _service_error(exc) from exc


@app.post('/v1/decision/compare')
async def decision_compare(request: Request) -> JSONResponse:
    body = await _envelope(request, {'problem'})
    try:
        return JSONResponse(await _execute(request, "decision_compare", parse_problem_dict(body['problem'])))
    except (ProblemValidationError, SolutionValidationError, SolverExecutionError) as exc:
        raise _service_error(exc) from exc


@app.post('/v1/decision/scenario')
async def decision_scenario(request: Request) -> JSONResponse:
    body = await _envelope(request, {'problem', 'solver', 'operation'})
    operation = body.get('operation')
    allowed_scenario_keys = {
        'type', 'resource', 'capacity', 'machine', 'job', 'operation_id',
        'due_date', 'priority_weight', 'weight', 'duration', 'processing_time',
        'start', 'end', 'from_family', 'to_family', 'setup_time'
    }
    if not isinstance(operation, dict) or set(operation) - allowed_scenario_keys:
        raise APIError('INVALID_REQUEST', 'Malformed scenario operation', 400)
    try:
        problem = parse_problem_dict(body['problem'])
        _solve_options(body, problem)
        return JSONResponse(await _execute(request, "decision_scenario", problem, operation=operation, solver=body.get('solver', 'auto')))
    except (ProblemValidationError, SolutionValidationError, SolverExecutionError) as exc:
        raise _service_error(exc) from exc


def _handle_p2a_error(exc: P2AIngestionError) -> JSONResponse:
    return JSONResponse(
        {
            "error": {
                "code": exc.code,
                "message": str(exc),
                "details": {
                    "issue": exc.issue,
                    "issues": exc.issues,
                },
            }
        },
        status_code=exc.status,
        headers={"Retry-After": _import_busy_retry_after()} if exc.code == "IMPORT_BUSY" else None,
    )


async def _parse_p2a_request(request: Request) -> tuple[Any, dict[str, Any]]:
    content_type = request.headers.get("content-type", "").lower().split(";", 1)[0].strip()
    if content_type == "application/json":
        raw = await _json_body(request)
        try:
            body = json.loads(raw)
        except Exception as exc:
            raise APIError("MALFORMED_JSON", f"Geçersiz JSON gövdesi: {exc}", 400)
        if not isinstance(body, dict):
            raise APIError("INVALID_IMPORT_SCHEMA", "JSON gövdesi bir nesne (dict) olmalıdır.", 400)

        allowed_json_keys = {"data", "resources", "tasks", "costs", "metadata", "solver", "cp_sat", "adaptive_lns"}
        extra_keys = set(body.keys()) - allowed_json_keys
        if extra_keys:
            raise APIError("INVALID_IMPORT_SCHEMA", f"Beklenmeyen JSON alanı: {sorted(extra_keys)!r}", 400)

        if "data" in body and any(k in body for k in ("resources", "tasks", "costs", "metadata")):
            raise APIError("CONFLICTING_INPUTS", "Hem 'data' nesnesi hem de üst düzey tablo alanları birlikte belirtilemez.", 400)

        solver_id = body.get("solver", AUTO_SOLVER_ID)
        if not isinstance(solver_id, str) or solver_id not in SUPPORTED_SOLVER_IDS:
            raise APIError("UNSUPPORTED_SOLVER", f"Unsupported solver {solver_id!r}", 422)
        cp_sat = body.get("cp_sat")
        if cp_sat is not None:
            cp_sat = _cp_sat_config(cp_sat)
        adaptive_lns = body.get("adaptive_lns")
        if adaptive_lns is not None:
            adaptive_lns = _adaptive_lns_config(adaptive_lns)
        solver_options = {
            "solver": solver_id,
            "cp_sat": cp_sat,
            "adaptive_lns": adaptive_lns,
        }
        if "data" in body and isinstance(body["data"], (dict, str)):
            source = body["data"]
        else:
            source = {k: v for k, v in body.items() if k not in ("solver", "cp_sat", "adaptive_lns")}
        return source, solver_options

    elif content_type == "multipart/form-data":
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 5 * P2A_MAX_FILE_BYTES + 200_000:
                raise APIError("IMPORT_TOO_LARGE", "Yükleme boyutu sınırı aşıldı.", 413)

        async def receive() -> dict:
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        bounded_request = Request(request.scope, receive)
        async with bounded_request.form(max_files=10, max_fields=10) as form:
            raw_keys = [k for k, _ in form.multi_items()]
            if len(raw_keys) != len(set(raw_keys)):
                raise APIError("INVALID_IMPORT", "Formda yinelenen alanlar kabul edilmez.", 400)

            solver_id = form.get("solver") or AUTO_SOLVER_ID
            if str(solver_id) not in SUPPORTED_SOLVER_IDS:
                raise APIError("UNSUPPORTED_SOLVER", f"Unsupported solver {solver_id!r}", 422)
            cp_sat_config: dict[str, Any] = {}
            if form.get("cp_sat_time_limit"):
                try:
                    cp_sat_config["time_limit"] = float(form.get("cp_sat_time_limit"))
                except ValueError:
                    raise APIError("INVALID_PARAMETER", "cp_sat_time_limit geçerli bir sayı olmalıdır.", 400)
            if form.get("cp_sat_workers"):
                try:
                    cp_sat_config["num_workers"] = int(form.get("cp_sat_workers"))
                except ValueError:
                    raise APIError("INVALID_PARAMETER", "cp_sat_workers geçerli bir tamsayı olmalıdır.", 400)
            _enforce_request_ceilings(cp_sat_config, "", "INVALID_PARAMETER", ("cp_sat_workers", "cp_sat_time_limit"))
            if form.get("cp_sat_seed"):
                try:
                    cp_sat_config["random_seed"] = int(form.get("cp_sat_seed"))
                except ValueError:
                    raise APIError("INVALID_PARAMETER", "cp_sat_seed geçerli bir tamsayı olmalıdır.", 400)

            solver_options = {
                "solver": str(solver_id),
                "cp_sat": cp_sat_config if cp_sat_config else None,
            }

            upload_files = {k: v for k, v in form.items() if isinstance(v, UploadFile)}
            if not upload_files:
                raise APIError("MISSING_FILE", "Yüklenecek dosya bulunamadı.", 400)

            # Check if this is a single archive/workbook/json upload
            if len(upload_files) == 1 and not set(upload_files.keys()).issubset(P2A_ALL_TABLES):
                field_name, upload = next(iter(upload_files.items()))
                if field_name not in ("file", "workbook", "bundle"):
                    raise APIError(
                        "INVALID_IMPORT",
                        f"Geçersiz tekil dosya alan adı: {field_name!r}. İzin verilenler: 'file', 'workbook', 'bundle'.",
                        400,
                    )
                filename = upload.filename or "upload"
                clean_name = Path(filename).name
                ext = Path(clean_name).suffix.lower()
                if ext not in (".xlsx", ".zip", ".json"):
                    raise APIError(
                        "INVALID_IMPORT",
                        f"Desteklenmeyen dosya uzantısı: {clean_name!r}. Yalnızca .xlsx, .zip veya .json kabul edilir.",
                        400,
                    )

                data = await upload.read(P2A_MAX_FILE_BYTES + 1)
                if len(data) > P2A_MAX_FILE_BYTES:
                    raise APIError("IMPORT_SIZE_LIMIT", f"Yüklenen dosya {P2A_MAX_FILE_BYTES} bayt sınırını aşıyor.", 413)

                if ext == ".zip":
                    source = extract_zip_csv_bundle(data, zip_filename=clean_name)
                elif ext == ".xlsx" or data.startswith(b"PK\x03\x04"):
                    source = (clean_name, data)
                elif ext == ".json":
                    source = data.decode("utf-8")
                else:
                    raise APIError("INVALID_IMPORT", f"Tanınmayan dosya formatı: {clean_name}", 400)
                return source, solver_options

            # Multi-file CSV bundle path
            allowed_form_keys = set(P2A_ALL_TABLES) | {"solver", "cp_sat_time_limit", "cp_sat_workers", "cp_sat_seed"}
            extra_form = set(form.keys()) - allowed_form_keys
            if extra_form:
                raise APIError("INVALID_IMPORT", f"Beklenmeyen form alanı tespit edildi: {sorted(extra_form)!r}", 400)

            bundle: dict[str, tuple[str, bytes]] = {}
            for key, upload in upload_files.items():
                clean_field = key.lower().strip()
                fname = upload.filename or f"{clean_field}.csv"
                fdata = await upload.read(P2A_MAX_FILE_BYTES + 1)
                if len(fdata) > P2A_MAX_FILE_BYTES:
                    raise APIError("IMPORT_SIZE_LIMIT", f"{fname} dosyası {P2A_MAX_FILE_BYTES} bayt sınırını aşıyor.", 413)
                bundle[clean_field] = (Path(fname).name, fdata)

            for mandatory in P2A_MANDATORY_TABLES:
                if mandatory not in bundle:
                    raise APIError("MISSING_TABLE", f"Eksik zorunlu dosya alanı: {mandatory}", 422)

            return bundle, solver_options

    else:
        raise APIError("UNSUPPORTED_MEDIA_TYPE", "Content-Type must be application/json or multipart/form-data", 415)


def _reconstruct_ingestion_result(d: dict[str, Any]) -> tuple[ResourceAllocationProblem, P2AIngestionResult]:
    problem = parse_problem_dict(d["canonical_problem"])
    res = P2AIngestionResult(
        valid=d["valid"],
        schema_version=d["schema_version"],
        canonical_problem=problem,
        canonical_sha256=d["canonical_sha256"],
        canonical_digest=d["canonical_digest"],
        hash_domain=d["hash_domain"],
        counts=dict(d["counts"]),
        canonical_tables=dict(d.get("canonical_tables", {})),
        issues=list(d.get("issues", [])),
    )
    return problem, res


@app.post("/v1/business/allocation/solve")
@app.post("/v1/business/solve")
async def business_allocation_solve(request: Request) -> JSONResponse:
    try:
        source, solver_opts = await _parse_p2a_request(request)
        # Execute ingestion inside isolated subprocess with RLIMIT_AS (512MB) and RLIMIT_CPU (5s)
        ingestion_dict = await ingest_p2a_isolated(source)
        problem, ingestion_res = _reconstruct_ingestion_result(ingestion_dict)
    except P2AIngestionError as exc:
        return _handle_p2a_error(exc)

    options = _solve_options(solver_opts, problem)
    solver_id = options["solver_id"]
    cp_sat = options["cp_sat_config"]
    adaptive_lns = options.get("adaptive_lns_config")

    try:
        # Execute solving inside isolated subprocess with RLIMIT_AS and timeout boundaries
        solver_data = await _execute(
            request,
            "solve",
            problem,
            solver=solver_id,
            cp_sat=cp_sat,
            adaptive_lns=adaptive_lns,
        )

        result = format_business_solution(
            problem,
            ingestion_res,
            solver_data,
            requested_solver=solver_id,
        )
        return JSONResponse(result, status_code=200)
    except SolutionValidationError as exc:
        return _error("VALIDATION_FAILED", str(exc), 422)
    except InfeasibleAllocationError:
        return _error("NO_FEASIBLE_ALLOCATION", "Uygulanabilir bir atama bulunamadı.", 422)
    except (ProblemValidationError, SolverExecutionError) as exc:
        raise _service_error(exc) from exc


@app.post("/v1/business/allocation/import")
@app.post("/v1/business/import")
async def business_allocation_import(request: Request) -> JSONResponse:
    try:
        source, _ = await _parse_p2a_request(request)
        # Execute ingestion inside isolated subprocess with RLIMIT_AS (512MB) and RLIMIT_CPU (5s)
        ingestion_dict = await ingest_p2a_isolated(source)
    except P2AIngestionError as exc:
        return _handle_p2a_error(exc)

    return JSONResponse(ingestion_dict, status_code=200)


@app.get("/v1/business/allocation/template/{kind}")
def business_allocation_template(kind: str) -> Response:
    try:
        data, media_type, filename = get_template_bytes(kind)
    except P2AIngestionError as exc:
        raise APIError(exc.code, str(exc), exc.status)
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
