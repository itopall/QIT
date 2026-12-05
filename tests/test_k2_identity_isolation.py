"""K2 (#366) bireysel kimlik ve kullanıcılar arası veri ayrımı: kabul ölçütü negatif testleri 1–8.

1. Kimlik modu açıkken başlık yok/boş/geçersiz/çift -> fail-closed.
2. TCP'den gelen X-QIT-User reddedilir; Unix soketinden gelen kabul edilir (süreç içi + gerçek Uvicorn).
3. A'nın çereziyle B, A'nın verisine ulaşamaz; B'nin önizlemesi A'nın kaydını geçersiz kılmaz.
4. A'nın çok oturumu B'yi engellemez; A'nın oturum çoğaltması B'nin epoch/generation kaydını silmez.
5. Sunucunun vermediği/bozuk çerez kimlik modunda da reddedilir.
6. Pilot profilinde gerçek Uvicorn sürecinde Secure bayrağı konur.
7. nginx şablonu: X-QIT-User server düzeyinde, location bloklarında proxy_set_header yok.
8. İptal edilen kullanıcı adının yeniden kullanımı ve yeniden başlatmada deponun boşalması.
(9. LLM bu işin kapsamı dışındadır.)
"""
from __future__ import annotations

import http.client
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from qit_solver import api
from qit_solver.business import production_v2_snapshots as snapshots
from qit_solver.business.production_v2_snapshots import (
    MAX_ACTIVE_PER_USER, MAX_ACTIVE_RECORDS, PER_PRINCIPAL_TABLE_LIMIT, SESSION_TTL_SECONDS,
    SnapshotError, SnapshotStore, session_key,
)
from test_task27ca_v2 import approve, http_files, preview

ROOT = Path(__file__).resolve().parents[1]
COOKIE = "qit_production_v2"
SOCK = "/run/qit/qit.sock"
PROBLEM = {"problem_id": "k2", "jobs": ["J"], "machines": ["M"]}


class _UnixSocketScope:
    """Uvicorn'un Unix soketi kapsamını taklit eder: ``server=(yol, None)``, ``client=None``."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            scope = dict(scope, server=(SOCK, None), client=None)
        await self.app(scope, receive, send)


@pytest.fixture(autouse=True)
def identity_mode(monkeypatch):
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    monkeypatch.setenv("QIT_IDENTITY_MODE", "proxy")
    for name in ("QIT_SECURE_COOKIES", "QIT_TRUST_PROXY_HEADERS", "QIT_ALLOWED_HOSTS", "QIT_ALLOWED_ORIGINS"):
        monkeypatch.delenv(name, raising=False)


def uds(user: str | None = None) -> TestClient:
    headers = {"X-QIT-User": user} if user is not None else {}
    return TestClient(_UnixSocketScope(api.app), base_url="http://localhost", headers=headers)


def tcp(user: str | None = None) -> TestClient:
    headers = {"X-QIT-User": user} if user is not None else {}
    return TestClient(api.app, base_url="http://127.0.0.1", headers=headers)


def code(response) -> str:
    return response.json()["error"]["code"]


def cookie(value: str) -> dict:
    return {"Cookie": f"{COOKIE}={value}"}


def tab() -> dict:
    return {"X-QIT-Tab-ID": str(uuid.uuid4())}


# ==============================================================================
# 1. Kimlik modu açıkken fail-closed
# ==============================================================================

@pytest.mark.parametrize("value, status, expected", [
    (None, 401, "IDENTITY_REQUIRED"),
    ("", 401, "IDENTITY_REQUIRED"),
    ("   ", 401, "IDENTITY_REQUIRED"),
    ("Alice", 400, "IDENTITY_INVALID"),
    ("ali ce", 400, "IDENTITY_INVALID"),
    ("ali/ce", 400, "IDENTITY_INVALID"),
    ("ali\\ce", 400, "IDENTITY_INVALID"),
    ("a" * 65, 400, "IDENTITY_INVALID"),
    ("çağrı", 400, "IDENTITY_INVALID"),
])
@pytest.mark.parametrize("method, path", [
    ("GET", "/v1/capabilities"),
    ("POST", "/v1/business/production/invalidate"),
])
def test_1_missing_empty_or_invalid_identity_fails_closed(value, status, expected, method, path):
    headers = {} if value is None else {"X-QIT-User": value.encode("utf-8")}
    with uds() as client:
        res = client.request(method, path, headers=headers)
    assert res.status_code == status and code(res) == expected
    assert "set-cookie" not in res.headers
    assert not api.v2_store.generations and not api.v2_store.active


def test_1_duplicate_identity_header_fails_closed():
    with uds() as client:
        res = client.post("/v1/business/production/invalidate",
                          headers=[("X-QIT-User", "alice"), ("X-QIT-User", "bob")])
    assert res.status_code == 400 and code(res) == "IDENTITY_INVALID"
    assert not api.v2_store.generations


@pytest.mark.parametrize("user", ["a", "alice", "pilot_user1", "ali.ce-2", "a" * 64])
def test_1_valid_identity_accepted(user):
    with uds(user) as client:
        assert client.get("/v1/capabilities").status_code == 200
        assert client.post("/v1/business/production/invalidate").status_code == 200


@pytest.mark.parametrize("mode", ["proxyy", "on", "1", "true"])
def test_1_unknown_identity_mode_rejects_everything(monkeypatch, mode):
    monkeypatch.setenv("QIT_IDENTITY_MODE", mode)
    with uds("alice") as client:
        res = client.get("/v1/capabilities")
    assert res.status_code == 500 and code(res) == "IDENTITY_CONFIG_INVALID"


@pytest.mark.parametrize("mode", ["", "off", "OFF"])
def test_1_identity_off_keeps_current_behaviour(monkeypatch, mode):
    monkeypatch.setenv("QIT_IDENTITY_MODE", mode)
    with tcp() as client:
        assert client.get("/v1/capabilities").status_code == 200
        assert client.get("/v1/capabilities", headers={"X-QIT-User": "Not Valid!"}).status_code == 200
        res = client.post("/v1/business/production/invalidate")
        assert res.status_code == 200
    token = res.cookies[COOKIE]
    assert api.v2_store.owner(token) in api.v2_store.generations  # Sahip = sha256(oturum), önceki gibi.


def test_1_non_v1_paths_unaffected():
    with tcp() as client:
        assert client.get("/health").status_code == 200


# ==============================================================================
# 2. TCP'den gelen kimlik reddedilir, Unix soketinden gelen kabul edilir
# ==============================================================================

def test_2_tcp_identity_header_rejected_even_with_trusted_loopback_proxy(monkeypatch):
    with tcp("alice") as client:
        res = client.post("/v1/business/production/invalidate")
        assert res.status_code == 401 and code(res) == "IDENTITY_UNTRUSTED_CONNECTION"
    monkeypatch.setenv("QIT_TRUST_PROXY_HEADERS", "1")
    with tcp("alice") as client:
        res = client.get("/v1/capabilities")
        assert res.status_code == 401 and code(res) == "IDENTITY_UNTRUSTED_CONNECTION"
    assert not api.v2_store.generations


def test_2_connection_trust_is_based_on_socket_not_client_address():
    assert api._identity_connection_trusted({"server": (SOCK, None), "client": None})
    # proxy-headers ara katmanı client'ı X-Forwarded-For ile yeniden yazsa da soket güvenilir kalır.
    assert api._identity_connection_trusted({"server": (SOCK, None), "client": ("10.0.0.5", 0)})
    assert not api._identity_connection_trusted({"server": ("127.0.0.1", 8000), "client": None})
    assert not api._identity_connection_trusted({"server": ("127.0.0.1", 8000), "client": ("127.0.0.1", 5)})
    assert not api._identity_connection_trusted({"server": None, "client": None})
    assert not api._identity_connection_trusted({})


class _UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, path: str):
        super().__init__("localhost", timeout=30)
        self._path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(30)
        self.sock.connect(self._path)


def _request(conn: http.client.HTTPConnection, method: str, path: str, headers: dict | None = None):
    conn.request(method, path, headers={"Host": "localhost", **(headers or {})})
    res = conn.getresponse()
    body = res.read()
    conn.close()
    return res.status, res.getheaders(), json.loads(body) if body else None


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def real_servers():
    """Pilot profiliyle (QIT_IDENTITY_MODE=proxy, QIT_SECURE_COOKIES=1) gerçek Uvicorn: UDS ve TCP."""
    workdir = tempfile.mkdtemp(prefix="qitk2-")
    sock_path = os.path.join(workdir, "qit.sock")
    port = _free_port()
    env = {k: v for k, v in os.environ.items() if not k.startswith("QIT_")}
    env.update(PYTHONPATH=str(ROOT), QIT_IDENTITY_MODE="proxy", QIT_SECURE_COOKIES="1")
    procs = [
        subprocess.Popen([sys.executable, "-m", "qit_solver", "web", "--uds", sock_path, "--uds-perms", "0660"],
                         cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE),
        subprocess.Popen([sys.executable, "-m", "qit_solver", "web", "--host", "127.0.0.1", "--port", str(port)],
                         cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE),
    ]
    try:
        deadline = time.monotonic() + 60
        ready = [False, False]
        while not all(ready):
            if time.monotonic() > deadline or any(p.poll() is not None for p in procs):
                errors = [p.stderr.read().decode(errors="replace") if p.poll() is not None else "" for p in procs]
                pytest.fail(f"Uvicorn başlamadı: {errors}")
            for i, factory in enumerate((lambda: _UnixHTTPConnection(sock_path),
                                         lambda: http.client.HTTPConnection("127.0.0.1", port, timeout=5))):
                if not ready[i]:
                    try:
                        ready[i] = _request(factory(), "GET", "/health")[0] == 200
                    except OSError:
                        pass
            time.sleep(0.2)
        yield {"uds": lambda: _UnixHTTPConnection(sock_path),
               "tcp": lambda: http.client.HTTPConnection("127.0.0.1", port, timeout=30),
               "sock_path": sock_path}
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            try:
                p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
            p.stderr.close()
        shutil.rmtree(workdir, ignore_errors=True)


def test_2_real_uvicorn_tcp_rejects_and_unix_socket_accepts_identity(real_servers):
    status, _, body = _request(real_servers["tcp"](), "GET", "/v1/capabilities", {"X-QIT-User": "alice"})
    assert status == 401 and body["error"]["code"] == "IDENTITY_UNTRUSTED_CONNECTION"
    status, _, body = _request(real_servers["tcp"](), "POST", "/v1/business/production/invalidate",
                               {"X-QIT-User": "alice"})
    assert status == 401 and body["error"]["code"] == "IDENTITY_UNTRUSTED_CONNECTION"

    status, _, body = _request(real_servers["uds"](), "GET", "/v1/capabilities", {"X-QIT-User": "alice"})
    assert status == 200
    status, _, body = _request(real_servers["uds"](), "GET", "/v1/capabilities")
    assert status == 401 and body["error"]["code"] == "IDENTITY_REQUIRED"
    status, _, body = _request(real_servers["uds"](), "GET", "/v1/capabilities", {"X-QIT-User": "Alice"})
    assert status == 400 and body["error"]["code"] == "IDENTITY_INVALID"
    assert oct(os.stat(real_servers["sock_path"]).st_mode & 0o777) == "0o660"


# ==============================================================================
# 3. A'nın çereziyle B: A'nın verisine erişemez, A'nın kaydını geçersiz kılamaz
# ==============================================================================

def test_3_other_users_cookie_reaches_no_data_and_cannot_invalidate():
    with uds("alice") as alice, uds("bob") as bob:
        assert alice.post("/v1/business/production/invalidate").status_code == 200
        token = alice.cookies[COOKIE]
        h = tab()
        stolen = {**cookie(token), **h}
        alice_epoch = alice.post("/v1/business/production/editor/state", json={}, headers=h).json()["session_epoch"]
        assert alice_epoch >= 1

        # editor/state: B, A'nın çereziyle kendi (boş) durumunu görür.
        state = bob.post("/v1/business/production/editor/state", json={}, headers=stolen).json()
        assert state == {"session_epoch": 0, "status": "YOK", "tab_id_matches": False, "expires_in_seconds": 0}

        first = preview(alice).json()
        res = bob.post("/v1/business/production/approve", headers=stolen, json={
            "preview_id": first["preview_id"], "canonical_sha256": first["canonical_sha256"]})
        assert res.status_code == 409 and code(res) == "PREVIEW_OWNER_MISMATCH"

        # B'nin A'nın çereziyle önizlemesi A'nın kaydını geçersiz kılmaz.
        own = bob.post("/v1/business/production/preview", headers=cookie(token), files=http_files())
        assert own.status_code == 200
        accepted = approve(alice, first)
        assert accepted.status_code == 200, accepted.text
        approval = accepted.json()
        aid = approval["approval_id"]
        solved = alice.post("/v1/business/production/decision/solve",
                            json={"approval_id": aid, "solver": "exact_reference"})
        assert solved.status_code == 200

        operation_id = str(uuid.uuid4())
        for path, body in (
            ("/v1/business/production/decision/solve", {"approval_id": aid, "solver": "exact_reference"}),
            ("/v1/business/production/decision/compare", {"approval_id": aid}),
            ("/v1/business/production/decision/scenario", {"approval_id": aid, "operation_id": operation_id,
                                                           "solver": "exact_reference",
                                                           "operation": {"type": "machine_unavailable",
                                                                         "machine": "M2"}}),
            ("/v1/business/production/decision/export", {"approval_id": aid}),
        ):
            res = bob.post(path, json=body, headers=cookie(token))
            assert res.status_code == 409 and code(res) == "APPROVAL_OWNER_MISMATCH", (path, res.text)
            assert "canonical_problem" not in res.text and "problem" not in res.json()

        res = bob.post("/v1/business/production/editor/canonical", headers=stolen,
                       json={"approval_id": aid, "session_epoch": 0})
        assert res.status_code == 409 and code(res) == "APPROVAL_OWNER_MISMATCH"

        # A'nın kaydı hâlâ yerinde ve A'ya ait.
        export = alice.post("/v1/business/production/decision/export", json={"approval_id": aid})
        assert export.status_code == 200
        assert export.json()["problem"] == first["canonical_problem"]


# ==============================================================================
# 4. Kullanıcı başına kota; A'nın taşması B'nin tablolarını silmez
# ==============================================================================

def _key(user: str) -> str:
    return session_key(secrets.token_urlsafe(8), user)


def test_4_store_per_user_quota_and_global_cap():
    store = SnapshotStore()
    alice = [_key("alice") for _ in range(8)]
    for key in alice[:MAX_ACTIVE_PER_USER]:
        store.create(key, PROBLEM)
    for key in alice[MAX_ACTIVE_PER_USER:]:
        with pytest.raises(SnapshotError) as exc:
            store.create(key, PROBLEM)
        assert exc.value.code == "SNAPSHOT_USER_CAPACITY" and exc.value.status == 413
    # Aynı oturumun yeni önizlemesi kotayı aşmaz (kayıt yerinde değişir).
    store.create(alice[0], PROBLEM)
    store.create(session_key(secrets.token_urlsafe(8), "bob"), PROBLEM)
    # Küresel tavan örnek başına 8 olarak kalır.
    for user in ("carol", "dave", "erin"):
        for _ in range(MAX_ACTIVE_PER_USER):
            if len(store.active) < MAX_ACTIVE_RECORDS:
                store.create(_key(user), PROBLEM)
    assert len(store.active) == MAX_ACTIVE_RECORDS
    with pytest.raises(SnapshotError) as exc:
        store.create(_key("frank"), PROBLEM)
    assert exc.value.code == "SNAPSHOT_CAPACITY"


def test_4_store_editor_start_respects_per_user_quota():
    store = SnapshotStore()
    for _ in range(MAX_ACTIVE_PER_USER):
        store.editor_start(_key("alice"), "t", 0, source_kind=None, source_id=None, source_digest=None, manual=PROBLEM)
    with pytest.raises(SnapshotError) as exc:
        store.editor_start(_key("alice"), "t", 0, source_kind=None, source_id=None, source_digest=None, manual=PROBLEM)
    assert exc.value.code == "SNAPSHOT_USER_CAPACITY"
    store.editor_start(_key("bob"), "t", 0, source_kind=None, source_id=None, source_digest=None, manual=PROBLEM)


def test_4_http_one_users_sessions_do_not_block_another():
    with uds("alice") as alice, uds("bob") as bob:
        for i in range(MAX_ACTIVE_PER_USER + 2):
            alice.cookies.clear()
            res = preview(alice)
            if i < MAX_ACTIVE_PER_USER:
                assert res.status_code == 200, res.text
            else:
                assert res.status_code == 413 and res.json()["code"] == "SNAPSHOT_USER_CAPACITY"
        res = preview(bob)
        assert res.status_code == 200
        assert approve(bob, res.json()).status_code == 200


def test_4_session_flood_does_not_evict_other_users_generation_epoch_or_tombstone():
    store = SnapshotStore()
    bob = _key("bob")
    generation = store.invalidate(bob)
    first = store.create(bob, PROBLEM, generation=generation)
    generation = store.invalidate(bob)  # first -> mezar taşı (STALE)
    epoch = store.editor_state(bob, "t")["session_epoch"]
    bob_owner = store.owner(bob)

    alice_session = _key("alice")
    for _ in range(3 * PER_PRINCIPAL_TABLE_LIMIT):
        store.invalidate(_key("alice"))              # generation + epoch tablosu taşması
        store.create(alice_session, PROBLEM)          # mezar taşı taşması
    assert store.generations[bob_owner] == generation
    assert store.editor_epochs[bob_owner] == epoch
    with pytest.raises(SnapshotError) as exc:
        store.approve(bob, first["preview_id"], first["canonical_sha256"])
    assert exc.value.code == "PREVIEW_STALE"           # NOT_FOUND değil: mezar taşı korunmuş.
    store.create(bob, PROBLEM, generation=generation)  # PREVIEW_STALE değil: generation korunmuş.

    alice_principal = snapshots.principal(alice_session)
    assert sum(1 for k in store.generations if store.principals.get(k) == alice_principal) <= PER_PRINCIPAL_TABLE_LIMIT
    assert sum(1 for k in store.editor_epochs if store.principals.get(k) == alice_principal) <= PER_PRINCIPAL_TABLE_LIMIT
    assert sum(1 for t in store.tombstones.values() if t["principal"] == alice_principal) <= PER_PRINCIPAL_TABLE_LIMIT
    # Sahip -> sorumlu eşlemesi yalnız yaşayan sahipleri tutar (sızıntı yok).
    live = set(store.active) | set(store.generations) | set(store.editor_epochs)
    assert set(store.principals) <= live


def test_4_identity_off_keeps_shared_64_limits():
    store = SnapshotStore()
    for _ in range(100):
        store.invalidate(secrets.token_urlsafe(8))
    assert len(store.generations) == 64 and len(store.editor_epochs) == 64


# ==============================================================================
# 5. Sunucunun vermediği/bozuk çerez reddedilir (kimlik modunda)
# ==============================================================================

@pytest.mark.parametrize("forged", ["attacker-chosen-id", "a.b.c", "x" * 43 + "." + "0" * 64])
def test_5_forged_cookie_rejected_and_replaced(forged):
    with uds("alice") as client:
        res = client.post("/v1/business/production/invalidate", headers=cookie(forged))
        assert res.status_code == 200
        issued = res.cookies[COOKIE]
        assert issued != forged and api._v2_valid(issued)
        assert api.v2_store.owner(session_key(forged, "alice")) not in api.v2_store.generations
        state = client.post("/v1/business/production/editor/state", json={}, headers={**cookie(forged), **tab()})
        assert state.json()["status"] == "YOK" and state.json()["session_epoch"] == 0


def test_5_cookie_never_carries_user_prefix():
    with uds("alice") as client:
        res = client.post("/v1/business/production/invalidate")
    value = res.cookies[COOKIE]
    assert "alice" not in value and "\0" not in value and api._v2_valid(value)
    assert f"Max-Age={SESSION_TTL_SECONDS}" in res.headers["set-cookie"]


# ==============================================================================
# 6. Pilot profilinde gerçek Uvicorn sürecinde Secure bayrağı
# ==============================================================================

def test_6_real_uvicorn_pilot_profile_sets_secure_cookie(real_servers):
    status, headers, _ = _request(real_servers["uds"](), "POST", "/v1/business/production/invalidate",
                                  {"X-QIT-User": "alice"})
    assert status == 200
    set_cookie = [v for k, v in headers if k.lower() == "set-cookie"]
    assert len(set_cookie) == 1
    attrs = [part.strip().lower() for part in set_cookie[0].split(";")]
    assert attrs[0].startswith(COOKIE + "=")
    assert "secure" in attrs and "httponly" in attrs and "samesite=strict" in attrs
    assert f"max-age={SESSION_TTL_SECONDS}" in attrs


def test_6_pilot_env_examples_enable_identity_and_secure_cookies():
    pilot = (ROOT / "deploy/pilot/pilot.env.example").read_text(encoding="utf-8")
    assert re.search(r"^QIT_SECURE_COOKIES=1$", pilot, re.M)
    assert re.search(r"^QIT_IDENTITY_MODE=proxy$", pilot, re.M)
    local = (ROOT / "deploy/pilot/pilot.localhost.env.example").read_text(encoding="utf-8")
    assert re.search(r"^QIT_IDENTITY_MODE=proxy$", local, re.M)


# ==============================================================================
# 7. nginx şablonu: kimlik başlığı server düzeyinde, location bloklarında proxy_set_header yok
# ==============================================================================

def _nginx_statements(text: str) -> list[tuple[tuple[str, ...], str]]:
    """(bağlam yığını, ifade) listesi; '#' yorumları atılır."""
    text = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
    out, stack, buf = [], [], ""
    for ch in text:
        if ch == "{":
            stack.append(buf.split()[0] if buf.split() else "")
            buf = ""
        elif ch == "}":
            stack.pop()
            buf = ""
        elif ch == ";":
            out.append((tuple(stack), " ".join(buf.split())))
            buf = ""
        else:
            buf += ch
    assert not stack
    return out


NGINX_TEMPLATES = ["deploy/pilot/nginx-qit-pilot.conf", "deploy/pilot/nginx-qit-localhost.conf"]


@pytest.mark.parametrize("rel", NGINX_TEMPLATES)
def test_7_identity_header_set_only_at_server_level(rel):
    statements = _nginx_statements((ROOT / rel).read_text(encoding="utf-8"))
    identity = [(ctx, s) for ctx, s in statements if s.lower().startswith("proxy_set_header x-qit-user")]
    assert identity == [(("server",), "proxy_set_header X-QIT-User $remote_user")]
    in_location = [s for ctx, s in statements if "location" in ctx and s.startswith("proxy_set_header")]
    assert in_location == [], f"location bloğunda proxy_set_header server düzeyini düşürür: {in_location}"
    # Kimliği doğrulayan Basic Auth ve hız sınırı server düzeyinde, hiçbir location onları kapatmıyor.
    server_level = [s for ctx, s in statements if ctx == ("server",)]
    assert any(s.startswith("auth_basic ") for s in server_level)
    assert any(s.startswith("auth_basic_user_file ") for s in server_level)
    assert any(s.startswith("limit_req zone=") for s in server_level)
    for ctx, s in statements:
        if "location" in ctx:
            assert not s.startswith(("auth_basic", "limit_req", "satisfy", "allow", "proxy_pass_request_headers")), s


@pytest.mark.parametrize("rel", NGINX_TEMPLATES)
def test_7_upstream_is_unix_socket_and_logs_are_restricted(rel):
    content = (ROOT / rel).read_text(encoding="utf-8")
    statements = _nginx_statements(content)
    upstream = [s for ctx, s in statements if ctx == ("upstream",)]
    servers = [s for s in upstream if s.startswith("server ")]
    # Localhost profili tek soket; pilot iki örnek (K1 HA, #361). Her sunucu Unix soketi olmalı.
    assert servers and all(re.match(r"server unix:/run/qit/([ab]/)?qit\.sock( |$)", s) for s in servers), servers
    assert "8000" not in content
    logs = [s for ctx, s in statements if s.startswith(("access_log", "error_log"))]
    assert logs and all(s.split()[1].startswith("/var/log/nginx/qit/") for s in logs)


def test_7_pilot_service_listens_only_on_unix_socket():
    # K1 HA (#361): şablon birim, örnek başına soket ve çalışma dizini.
    content = (ROOT / "deploy/pilot/qit-pilot@.service").read_text(encoding="utf-8")
    # K3 (#364) sürüm dizini: python, başlatmada çözülen /opt/qit/current sürümünün venv'inden çalışır.
    assert '"$$release/.venv/bin/python" -m qit_solver web --uds /run/qit/%i/qit.sock --uds-perms 0660\'' in content
    assert "--port" not in content and "--host" not in content and "8000" not in content
    for line in ("Group=www-data", "RuntimeDirectory=qit/%i", "RuntimeDirectoryMode=0750", "UMask=0027", "LimitCORE=0"):
        assert re.search(rf"^{re.escape(line)}$", content, re.M), line


def test_7_logrotate_keeps_restricted_logs_for_30_days():
    content = (ROOT / "deploy/pilot/logrotate-qit-nginx").read_text(encoding="utf-8")
    body = "\n".join(line.split("#", 1)[0].strip() for line in content.splitlines())
    assert "/var/log/nginx/qit/*.log {" in body
    for directive in ("daily", "rotate 30", "maxage 30", "create 0640 www-data adm", "missingok"):
        assert re.search(rf"^{directive}$", body, re.M), directive


# ==============================================================================
# 8. İptal edilen kullanıcı adının yeniden kullanımı; yeniden başlatmada depo boşalır
# ==============================================================================

def test_8_revoked_username_reuse_and_ttl_expiry():
    now = [0.0]
    store = SnapshotStore(clock=lambda: now[0])
    old = session_key(secrets.token_urlsafe(16), "alice")
    created = store.create(old, PROBLEM)
    aid = store.approve(old, created["preview_id"], created["canonical_sha256"])["approval_id"]

    # İptal: htpasswd'den silinir, servis yeniden başlatılmaz. Ad (yasak olmasına rağmen) yeniden
    # verilse bile yeni kişinin yeni tarayıcı oturumu eski kayda ulaşamaz.
    reused = session_key(secrets.token_urlsafe(16), "alice")
    with pytest.raises(SnapshotError) as exc:
        store.approved(reused, aid)
    assert exc.value.code == "APPROVAL_OWNER_MISMATCH"
    assert store.editor_state(reused, "t")["status"] == "YOK"
    # Başka adla açılan yeni hesap eski çerezle de ulaşamaz.
    with pytest.raises(SnapshotError) as exc:
        store.approved(session_key(old.partition("\0")[2], "alice2"), aid)
    assert exc.value.code == "APPROVAL_OWNER_MISMATCH"

    # En geç oturum TTL'i (1800 s) sonunda kayıt, ardından mezar taşı düşer.
    now[0] = SESSION_TTL_SECONDS
    with pytest.raises(SnapshotError) as exc:
        store.approved(old, aid)
    assert exc.value.code == "APPROVAL_EXPIRED"
    assert not store.active
    now[0] = 2 * SESSION_TTL_SECONDS
    with pytest.raises(SnapshotError) as exc:
        store.approved(old, aid)
    assert exc.value.code == "APPROVAL_NOT_FOUND"


def test_8_restart_empties_store_and_invalidates_cookies(monkeypatch):
    with uds("alice") as client:
        first = preview(client)
        assert first.status_code == 200
        token = client.cookies[COOKIE]
        aid = approve(client, first.json()).json()["approval_id"]
    assert api.v2_store.active
    # Yeniden başlatma: bellek içi depo ve süreç başına çerez anahtarı yenilenir.
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    monkeypatch.setattr(api, "_V2_COOKIE_KEY", secrets.token_bytes(32))
    assert not api._v2_valid(token)
    with uds("alice") as client:
        res = client.post("/v1/business/production/decision/export", json={"approval_id": aid},
                          headers=cookie(token))
    assert res.status_code == 409 and code(res) == "APPROVAL_NOT_FOUND"
    assert not api.v2_store.active
