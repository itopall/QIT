"""QIT #372 (K4) — ağ üzerinden yük istemcisi (yalnız stdlib).

Protokol: docs/reports/K4_PRODUCTION_READINESS_EVIDENCE_PROTOCOL.md (durum: DRAFT — NOT SEALED).

Bu betik VPN arkasındaki AYRI istemci makinede çalışır ve dondurulmuş bir yük planını
(`qit.k4.plan.v1`) yürütür. Her kullanıcı kendi Basic Auth kimliği, kendi çerez kavanozu,
kendi `x-qit-tab-id` değeri ve sabit `Origin` başlığı ile istek gönderir. Her istek tek bir
JSONL satırı olarak `client/requests.jsonl` dosyasına yazılır.

Güvenlik ve kapılar:
- Varsayılan kip `--dry-run`dır: plan, yük dosyalarının SHA-256'ları ve kimlik bilgilerinin
  VARLIĞI doğrulanır; hiçbir ağ bağlantısı açılmaz.
- Gerçek koşu yalnız `--authorize-run --confirm-real-run` bayrakları ve
  `QIT_ALLOW_K4_LOAD=EXPLICIT_HUMAN_OPERATOR_AUTHORIZED` ortam değişkeni birlikteyken başlar;
  ayrıca `--expected-plan-sha256` mühürde dondurulan plan SHA'sıyla eşleşmelidir.
- Kimlik bilgileri yalnız `QIT_K4_CREDENTIALS` ortam değişkeninden (JSON) veya izinleri
  0600/0400 olan, çalıştıran kullanıcıya ait dosyadan okunur. Kullanıcı adı, parola, çerez
  değeri ve `Authorization` başlığı JSONL'e, stdout'a veya özet dosyasına asla yazılmaz;
  kayıtlarda yalnız kullanıcı takma adı (`alias`) görünür.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import http.client
import json
import os
import ssl
import stat
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from http.cookies import SimpleCookie
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

REPO_ROOT = Path(__file__).resolve().parents[1]

PLAN_SCHEMA = "qit.k4.plan.v1"
RECORD_SCHEMA = "qit.k4.request.v1"
REAL_RUN_ENV_KEY = "QIT_ALLOW_K4_LOAD"
REAL_RUN_ENV_VALUE = "EXPLICIT_HUMAN_OPERATOR_AUTHORIZED"
CREDENTIALS_ENV_KEY = "QIT_K4_CREDENTIALS"
SCENARIOS = tuple(f"S{i}" for i in range(12))
ALLOWED_METHODS = ("GET", "POST", "PUT", "DELETE")
ABORTED_BY_CLIENT = "ABORTED_BY_CLIENT"
# Yanıt gövdesinden yalnız bu alanlar kayda geçer; gövdenin kendisi (kişisel veri
# içerebilir) yazılmaz.
RESULT_STATUS_KEYS = ("validation_status", "status", "result_status")


class K4GateError(RuntimeError):
    """Kapı reddi: gerçek koşu izni, plan bütünlüğü veya kimlik bilgisi sorunu."""


# ---------------------------------------------------------------------------------------
# Plan ve dondurulmuş yükler
# ---------------------------------------------------------------------------------------

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class Plan:
    path: Path
    sha256: str
    data: Dict[str, Any]
    payloads: Dict[str, bytes] = field(default_factory=dict)  # payload anahtarı -> bayt
    payload_sha256: Dict[str, str] = field(default_factory=dict)


def load_plan(plan_path: Path) -> Plan:
    """Planı okur ve her yükün SHA-256'sını plandaki dondurulmuş değerle karşılaştırır.

    Uyuşmazlık, eksik dosya veya şema hatası `K4GateError` fırlatır (koşu başlamaz).
    """
    plan_path = Path(plan_path)
    try:
        raw = plan_path.read_bytes()
        data = json.loads(raw)
    except (OSError, ValueError) as exc:
        raise K4GateError(f"plan okunamadı: {plan_path}: {exc.__class__.__name__}") from None
    if data.get("schema") != PLAN_SCHEMA:
        raise K4GateError(f"plan şeması {PLAN_SCHEMA} olmalı")
    if data.get("scenario") not in SCENARIOS:
        raise K4GateError("plan.scenario S0..S11 olmalı")
    users = data.get("users")
    if not isinstance(users, list) or not users:
        raise K4GateError("plan.users boş olamaz")
    plan = Plan(path=plan_path, sha256=hashlib.sha256(raw).hexdigest(), data=data)
    base_dir = plan_path.parent
    for key, spec in sorted((data.get("payloads") or {}).items()):
        if not isinstance(spec, dict) or "path" not in spec or "sha256" not in spec:
            raise K4GateError(f"payload {key}: path ve sha256 zorunlu")
        p = Path(spec["path"])
        if not p.is_absolute():
            p = (base_dir / p).resolve()
        if not p.is_file():
            raise K4GateError(f"payload {key}: dosya yok")
        body = p.read_bytes()
        actual = hashlib.sha256(body).hexdigest()
        if actual != spec["sha256"]:
            raise K4GateError(f"payload {key}: SHA-256 uyuşmazlığı (dondurulmuş değer tutmuyor)")
        plan.payloads[key] = body
        plan.payload_sha256[key] = actual
    seen_alias = set()
    for user in users:
        alias = user.get("alias")
        if not isinstance(alias, str) or not alias or alias in seen_alias:
            raise K4GateError("her kullanıcının benzersiz alias değeri olmalı")
        seen_alias.add(alias)
        actions = user.get("actions")
        if not isinstance(actions, list) or not actions:
            raise K4GateError(f"{alias}: actions boş olamaz")
        for act in actions:
            if act.get("method") not in ALLOWED_METHODS:
                raise K4GateError(f"{alias}: geçersiz method")
            path = act.get("path")
            if not isinstance(path, str) or not path.startswith("/"):
                raise K4GateError(f"{alias}: path '/' ile başlamalı")
            if act.get("payload") is not None and act["payload"] not in plan.payloads:
                raise K4GateError(f"{alias}: tanımsız payload {act['payload']}")
    return plan


# ---------------------------------------------------------------------------------------
# Kimlik bilgileri (asla kayda geçmez)
# ---------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Credential:
    alias: str
    username: str
    password: str = field(repr=False)

    def __repr__(self) -> str:  # günlüğe kazara düşmesin
        return f"Credential(alias={self.alias!r}, username=<redacted>, password=<redacted>)"

    def authorization(self) -> str:
        token = base64.b64encode(f"{self.username}:{self.password}".encode("utf-8")).decode("ascii")
        return f"Basic {token}"


def _parse_credentials(text: str) -> Dict[str, Credential]:
    try:
        data = json.loads(text)
    except ValueError:
        raise K4GateError("kimlik bilgisi JSON'u ayrıştırılamadı") from None
    if not isinstance(data, dict):
        raise K4GateError("kimlik bilgisi {alias: {username, password}} biçiminde olmalı")
    out: Dict[str, Credential] = {}
    for alias, spec in data.items():
        if not isinstance(spec, dict) or not spec.get("username") or not spec.get("password"):
            raise K4GateError(f"kimlik bilgisi eksik: {alias}")
        out[alias] = Credential(alias, str(spec["username"]), str(spec["password"]))
    return out


def load_credentials(path: Optional[Path], environ: Optional[Dict[str, str]] = None) -> Dict[str, Credential]:
    """Kimlik bilgilerini ortam değişkeninden veya izinleri denetlenen dosyadan okur."""
    env = os.environ if environ is None else environ
    if path is None:
        text = env.get(CREDENTIALS_ENV_KEY)
        if not text:
            raise K4GateError(f"kimlik bilgisi yok: --credentials-file veya {CREDENTIALS_ENV_KEY}")
        return _parse_credentials(text)
    path = Path(path)
    try:
        st = path.stat()
    except OSError:
        raise K4GateError("kimlik bilgisi dosyası okunamadı") from None
    if not stat.S_ISREG(st.st_mode):
        raise K4GateError("kimlik bilgisi dosyası düzenli dosya olmalı")
    if st.st_mode & 0o077:
        raise K4GateError("kimlik bilgisi dosyası grup/diğerlerine açık; izin 0600 veya 0400 olmalı")
    if hasattr(os, "getuid") and st.st_uid != os.getuid():
        raise K4GateError("kimlik bilgisi dosyası çalıştıran kullanıcıya ait olmalı")
    return _parse_credentials(path.read_text(encoding="utf-8"))


def check_real_run_gate(args: argparse.Namespace, plan: Plan, environ: Optional[Dict[str, str]] = None) -> None:
    env = os.environ if environ is None else environ
    if not (args.authorize_run and args.confirm_real_run):
        raise K4GateError("gerçek koşu için --authorize-run ve --confirm-real-run gerekir; yalnız --dry-run serbesttir")
    if env.get(REAL_RUN_ENV_KEY) != REAL_RUN_ENV_VALUE:
        raise K4GateError(f"gerçek koşu için {REAL_RUN_ENV_KEY}={REAL_RUN_ENV_VALUE} gerekir")
    if not args.expected_plan_sha256 or args.expected_plan_sha256 != plan.sha256:
        raise K4GateError("--expected-plan-sha256 mühürde dondurulan plan SHA-256'sıyla eşleşmiyor")
    if not args.base_url or not args.base_url.startswith("https://"):
        raise K4GateError("gerçek koşu yalnız https:// taban adresiyle yapılır")


# ---------------------------------------------------------------------------------------
# HTTP taşıma (enjekte edilebilir)
# ---------------------------------------------------------------------------------------

Response = Tuple[int, List[Tuple[str, str]], bytes]
Transport = Callable[[str, str, Dict[str, str], Optional[bytes], float], Response]


class ClientAbort(Exception):
    """Plan gereği istemci bağlantıyı bilerek kesti (S8)."""


def make_http_transport(ca_file: Optional[str] = None) -> Transport:
    ctx = ssl.create_default_context(cafile=ca_file) if ca_file else ssl.create_default_context()

    def transport(method: str, url: str, headers: Dict[str, str], body: Optional[bytes], timeout: float) -> Response:
        parts = urlsplit(url)
        conn_cls = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
        kwargs: Dict[str, Any] = {"timeout": timeout}
        if parts.scheme == "https":
            kwargs["context"] = ctx
        conn = conn_cls(parts.hostname or "", parts.port, **kwargs)
        try:
            target = parts.path + (f"?{parts.query}" if parts.query else "")
            conn.request(method, target, body=body, headers=headers)
            resp = conn.getresponse()
            data = resp.read()
            return resp.status, list(resp.getheaders()), data
        except TimeoutError:
            raise ClientAbort() from None
        finally:
            conn.close()

    return transport


# ---------------------------------------------------------------------------------------
# Kullanıcı oturumu
# ---------------------------------------------------------------------------------------

class UserSession:
    def __init__(self, alias: str, credential: Credential, tab_id: Optional[str] = None):
        self.alias = alias
        self._credential = credential
        self.tab_id = tab_id or str(uuid.uuid4())
        self._cookies: Dict[str, str] = {}
        self._lock = threading.Lock()

    def cookie_header(self) -> Optional[str]:
        with self._lock:
            if not self._cookies:
                return None
            return "; ".join(f"{k}={v}" for k, v in sorted(self._cookies.items()))

    def cookie_names(self) -> List[str]:
        with self._lock:
            return sorted(self._cookies)

    def absorb(self, headers: List[Tuple[str, str]]) -> None:
        for name, value in headers:
            if name.lower() != "set-cookie":
                continue
            jar = SimpleCookie()
            try:
                jar.load(value)
            except Exception:
                continue
            with self._lock:
                for key, morsel in jar.items():
                    if morsel.value == "" or morsel.get("max-age") == "0":
                        self._cookies.pop(key, None)
                    else:
                        self._cookies[key] = morsel.value

    def headers(self, origin: str, *, auth: bool = True, origin_override: Optional[str] = None) -> Dict[str, str]:
        h = {"x-qit-tab-id": self.tab_id, "Origin": origin_override or origin, "Accept": "application/json"}
        if auth:
            h["Authorization"] = self._credential.authorization()
        cookie = self.cookie_header()
        if cookie:
            h["Cookie"] = cookie
        return h


def _summarize_body(body: bytes) -> Dict[str, Any]:
    out: Dict[str, Any] = {"error_code": None, "result_status": None, "child_vmhwm_kib": None}
    try:
        data = json.loads(body)
    except (ValueError, UnicodeDecodeError):
        return out
    if not isinstance(data, dict):
        return out
    err = data.get("error")
    if isinstance(err, dict) and isinstance(err.get("code"), str):
        out["error_code"] = err["code"]
    for key in RESULT_STATUS_KEYS:
        if isinstance(data.get(key), str):
            out["result_status"] = data[key]
            break
    raw_meta = data.get("metadata")
    meta: Dict[str, Any] = raw_meta if isinstance(raw_meta, dict) else {}
    # K1 yürütücü değişikliği çocuk VmHWM'yi yanıta eklediğinde okunur; şimdilik yok.
    for src in (meta, data):
        if isinstance(src.get("child_vmhwm_kib"), (int, float)):
            out["child_vmhwm_kib"] = src["child_vmhwm_kib"]
            break
    return out


# ---------------------------------------------------------------------------------------
# Yürütme
# ---------------------------------------------------------------------------------------

class JsonlWriter:
    def __init__(self, path: Path):
        self._fh = open(path, "x", encoding="utf-8")
        self._lock = threading.Lock()
        self.count = 0

    def write(self, record: Dict[str, Any]) -> None:
        line = json.dumps(record, ensure_ascii=False, sort_keys=True)
        with self._lock:
            self._fh.write(line + "\n")
            self._fh.flush()
            self.count += 1

    def close(self) -> None:
        self._fh.close()


def _expand_actions(user: Dict[str, Any]) -> Tuple[float, float, float, List[Dict[str, Any]]]:
    start = float(user.get("start_at_s", 0.0))
    repeat_until = float(user.get("repeat_until_s", 0.0))
    think = float(user.get("think_time_s", 0.0))
    return start, repeat_until, think, list(user["actions"])


def execute_plan(
    plan: Plan,
    credentials: Dict[str, Credential],
    *,
    base_url: str,
    origin: str,
    run_id: str,
    writer: JsonlWriter,
    transport: Transport,
    default_timeout_s: float = 60.0,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    scenario = plan.data["scenario"]
    users = plan.data["users"]
    sessions = {u["alias"]: UserSession(u["alias"], credentials[u["alias"]], u.get("tab_id")) for u in users}
    seq_lock = threading.Lock()
    seq = [0]
    t0 = clock()

    def next_seq() -> int:
        with seq_lock:
            seq[0] += 1
            return seq[0]

    def one(alias: str, act: Dict[str, Any], iteration: int) -> None:
        sess = sessions[alias]
        payload_key = act.get("payload")
        body = plan.payloads[payload_key] if payload_key else None
        headers = sess.headers(origin, auth=act.get("auth", True), origin_override=act.get("origin_override"))
        if act.get("cookie_from"):
            donor = sessions[act["cookie_from"]].cookie_header()
            if donor:
                headers["Cookie"] = donor
            else:
                headers.pop("Cookie", None)
        if body is not None:
            headers["Content-Type"] = act.get("content_type", "application/json")
        timeout = float(act.get("abort_after_s") or act.get("timeout_s") or default_timeout_s)
        rec: Dict[str, Any] = {
            "schema": RECORD_SCHEMA,
            "run_id": run_id,
            "seq": next_seq(),
            "scenario": scenario,
            "phase": act.get("phase", plan.data.get("phase")),
            "concurrency": act.get("concurrency"),
            "problem_type": act.get("problem_type"),
            "label": act.get("label", act["path"]),
            "user": alias,
            "iteration": iteration,
            "method": act["method"],
            "path": act["path"],
            "payload": payload_key,
            "payload_sha256": plan.payload_sha256.get(payload_key) if payload_key else None,
            "t_start_epoch": time.time(),
        }
        start = clock()
        status: Optional[int] = None
        summary = {"error_code": None, "result_status": None, "child_vmhwm_kib": None}
        client_error: Optional[str] = None
        try:
            status, resp_headers, resp_body = transport(act["method"], base_url + act["path"], headers, body, timeout)
            sess.absorb(resp_headers)
            summary = _summarize_body(resp_body)
        except ClientAbort:
            client_error = ABORTED_BY_CLIENT if act.get("abort_after_s") else "CLIENT_TIMEOUT"
        except Exception as exc:  # ağ hatası kayda geçer, koşu devam eder
            client_error = exc.__class__.__name__
        end = clock()
        rec.update(
            {
                "t_start_mono": round(start - t0, 6),
                "t_end_mono": round(end - t0, 6),
                "latency_ms": round((end - start) * 1000.0, 3),
                "http_status": status,
                "client_error": client_error,
                "cookie_names": sess.cookie_names(),
                **summary,
            }
        )
        writer.write(rec)

    def user_loop(user: Dict[str, Any]) -> None:
        alias = user["alias"]
        start_at, repeat_until, think, actions = _expand_actions(user)
        delay = start_at - (clock() - t0)
        if delay > 0:
            sleep(delay)
        iteration = 0
        while True:
            for act in actions:
                one(alias, act, iteration)
                if think > 0:
                    sleep(think)
            iteration += 1
            if repeat_until <= 0 or (clock() - t0) >= repeat_until:
                break

    with ThreadPoolExecutor(max_workers=len(users)) as pool:
        futures = [pool.submit(user_loop, u) for u in users]
        for fut in futures:
            fut.result()


def plan_summary(plan: Plan, credentials_count: int) -> Dict[str, Any]:
    users = plan.data["users"]
    return {
        "scenario": plan.data["scenario"],
        "plan_sha256": plan.sha256,
        "payload_sha256": dict(sorted(plan.payload_sha256.items())),
        "user_count": len(users),
        "action_count": sum(len(u["actions"]) for u in users),
        "credentials_present": credentials_count,
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="QIT K4 yük istemcisi (#372). Varsayılan: --dry-run, ağ yok.")
    p.add_argument("--plan", required=True, type=Path, help="qit.k4.plan.v1 JSON dosyası")
    p.add_argument("--base-url", default=None, help="https://<sunucu> (gerçek koşu)")
    p.add_argument("--origin", default=None, help="Origin başlığı (varsayılan: base-url kökü)")
    p.add_argument("--ca-file", default=None, help="Özel CA dosyası (TLS doğrulaması kapatılmaz)")
    p.add_argument("--credentials-file", type=Path, default=None, help="0600/0400 JSON {alias: {username, password}}")
    p.add_argument("--out-dir", type=Path, default=None, help="reports/k4/<run_id>; var olan dizin kullanılmaz")
    p.add_argument("--run-id", default=None)
    p.add_argument("--expected-plan-sha256", default=None)
    p.add_argument("--timeout-s", type=float, default=60.0)
    p.add_argument("--dry-run", action="store_true", help="Varsayılan kip; ağ açmaz")
    p.add_argument("--authorize-run", action="store_true", help="Gerçek koşu izni (yalnız insan operatör)")
    p.add_argument("--confirm-real-run", action="store_true", help="Gerçek koşu teyidi (yalnız insan operatör)")
    return p


def main(argv: Optional[List[str]] = None, *, transport: Optional[Transport] = None,
         environ: Optional[Dict[str, str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        plan = load_plan(args.plan)
        creds = load_credentials(args.credentials_file, environ)
        missing = [u["alias"] for u in plan.data["users"] if u["alias"] not in creds]
        if missing:
            raise K4GateError(f"plan kullanıcıları için kimlik bilgisi yok: {', '.join(missing)}")
        summary = plan_summary(plan, len(creds))
        real = args.authorize_run or args.confirm_real_run
        if args.dry_run or not real:
            print(json.dumps({"mode": "DRY_RUN", "network": "NOT_OPENED", **summary}, ensure_ascii=False, sort_keys=True))
            return 0
        check_real_run_gate(args, plan, environ)
        if args.out_dir is None:
            raise K4GateError("gerçek koşu için --out-dir gerekir")
        run_id = args.run_id or time.strftime("k4-%Y%m%dT%H%M%SZ", time.gmtime()) + f"-{uuid.uuid4().hex[:6]}"
        out = Path(args.out_dir)
        if out.exists():
            raise K4GateError("--out-dir zaten var; kanıt dizini yeniden kullanılmaz (yeni run_id gerekir)")
        out.mkdir(parents=True, exist_ok=False)
        (out / "client").mkdir()
        parts = urlsplit(args.base_url)
        origin = args.origin or f"{parts.scheme}://{parts.netloc}"
        writer = JsonlWriter(out / "client" / "requests.jsonl")
        started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        try:
            execute_plan(plan, creds, base_url=args.base_url.rstrip("/"), origin=origin, run_id=run_id,
                         writer=writer, transport=transport or make_http_transport(args.ca_file),
                         default_timeout_s=args.timeout_s)
        finally:
            writer.close()
        meta = {"run_id": run_id, "started_at_utc": started,
                "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "records": writer.count, **summary}
        (out / "client" / "run_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                                                      encoding="utf-8")
        print(json.dumps({"mode": "REAL_RUN", **meta}, ensure_ascii=False, sort_keys=True))
        return 0
    except K4GateError as exc:
        print(f"K4 kapısı reddetti: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
