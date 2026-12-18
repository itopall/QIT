"""K2 (#366) hesap yaşam döngüsü boşlukları: çıkış, askı, kullanıcı karması anahtarı ve yaşam döngüsü kaydı.

Kapsam:
* Çıkış: oturum kaydı silinir, çerez silinir, eski çerez veriye ulaşmaz, başka oturum/kullanıcı etkilenmez,
  olay günlüğünde ham kullanıcı adı yok.
* Askı: askıdaki kullanıcı tüm /v1 uçlarında (solve, import, interpret, v2, karar, kuyruk) çözücüye/kuyruğa ulaşmadan
  403 alır; liste değişince bellek kayıtları silinir; liste okunamazsa fail-closed; kimlik kapalıyken etkisiz.
* /ready: proxy modunda ``QIT_LOG_HASH_KEY`` ve askı listesi denetimi; kimlik kapalıyken yanıt şekli aynı.
* Şablonlar ve ``deploy/pilot/qit-account.sh`` (askı listesi + JSON Lines yaşam döngüsü kaydı).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import stat
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from qit_solver import api, observability
from qit_solver.account_suspension import SuspensionConfigError, SuspensionList, parse
from qit_solver.business.production_v2_snapshots import SnapshotStore, session_key

from test_task27ca_v2 import approve, http_files, preview

ROOT = Path(__file__).resolve().parents[1]
COOKIE = "qit_production_v2"
SOCK = "/run/qit/a/qit.sock"
SCRIPT = ROOT / "deploy/pilot/qit-account.sh"
PROBLEM = json.loads((ROOT / "examples/resource_allocation_sample.json").read_text())
KEY = "0123456789abcdef" * 4


class _UnixSocketScope:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            scope = dict(scope, server=(SOCK, None), client=None)
        await self.app(scope, receive, send)


class _Events(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines: list[str] = []

    def emit(self, record):
        self.lines.append(record.getMessage())

    def records(self, event: str) -> list[dict]:
        return [r for r in map(json.loads, self.lines) if r["event"] == event]


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    store = SnapshotStore()
    monkeypatch.setattr(api, "v2_store", store)
    monkeypatch.setattr(api, "account_suspensions", SuspensionList(on_added=api._purge_suspended))
    monkeypatch.setenv("QIT_IDENTITY_MODE", "proxy")
    for name in ("QIT_SECURE_COOKIES", "QIT_TRUST_PROXY_HEADERS", "QIT_ALLOWED_HOSTS", "QIT_ALLOWED_ORIGINS",
                 "QIT_LOG_HASH_KEY", "QIT_SUSPENDED_USERS_FILE"):
        monkeypatch.delenv(name, raising=False)
    observability.reset_ready_state()
    monkeypatch.setattr(observability, "CGROUP_ROOT", str(tmp_path / "no-cgroup"))
    monkeypatch.setattr(observability, "PROC_SELF_CGROUP", str(tmp_path / "no-proc-cgroup"))
    monkeypatch.setattr(observability, "PROC_SELF_STATUS", str(tmp_path / "no-proc-status"))
    yield store
    observability.reset_ready_state()


@pytest.fixture
def events():
    handler = _Events()
    observability._event_logger.addHandler(handler)
    yield handler
    observability._event_logger.removeHandler(handler)


@pytest.fixture
def suspended_file(monkeypatch, tmp_path):
    path = tmp_path / "suspended_users"
    path.write_text("# askı listesi\n")
    monkeypatch.setenv("QIT_SUSPENDED_USERS_FILE", str(path))

    def write(*users: str) -> Path:
        # Araç gibi atomik değiştirme: yeni inode (aynı mtime_ns'de bile imza değişir).
        tmp = path.with_name(".tmp")
        tmp.write_text("# askı listesi\n" + "".join(f"{u}\n" for u in users))
        os.replace(tmp, path)
        return path

    return write


def uds(user: str | None) -> TestClient:
    headers = {"X-QIT-User": user} if user is not None else {}
    return TestClient(_UnixSocketScope(api.app), base_url="http://localhost", headers=headers,
                      raise_server_exceptions=False)


def code(response) -> str:
    return response.json()["error"]["code"]


def principal_of(user: str) -> str:
    return hashlib.sha256(user.encode()).hexdigest()


def owners_of(store: SnapshotStore, user: str) -> list[str]:
    return [owner for owner, record in store.active.items() if record["principal"] == principal_of(user)]


# ==============================================================================
# 1. Çıkış
# ==============================================================================

def test_logout_purges_only_this_session_and_deletes_cookie(isolated, events):
    store = isolated
    with uds("alice") as alice, uds("alice") as alice_other, uds("bob") as bob:
        first = preview(alice).json()
        assert preview(alice_other).status_code == 200
        assert preview(bob).status_code == 200
        old_cookie = alice.cookies[COOKIE]
        assert len(owners_of(store, "alice")) == 2

        response = alice.post("/v1/business/production/logout")
        assert response.status_code == 200 and response.json() == {"logged_out": True}
        assert response.headers["cache-control"] == "no-store"
        set_cookie = response.headers["set-cookie"]
        assert set_cookie.startswith(f"{COOKIE}=") and "Max-Age=0" in set_cookie
        assert "Path=/v1/business/production" in set_cookie and "HttpOnly" in set_cookie
        assert "samesite=strict" in set_cookie.lower()
        assert COOKIE not in alice.cookies

        # Diğer tarayıcı oturumu ve başka kullanıcı etkilenmez.
        assert len(owners_of(store, "alice")) == 1 and len(owners_of(store, "bob")) == 1

        # Eski çerez yeniden sunulsa bile sunucu kaydı yoktur.
        alice.cookies.set(COOKIE, old_cookie, path="/v1/business/production")
        assert approve(alice, first).status_code != 200
        state = alice.post("/v1/business/production/editor/state", json={},
                           headers={"X-QIT-Tab-ID": "6f1c2d3e-4a5b-4c6d-8e7f-001122334455"}).json()
        assert state["status"] == "YOK" and state["session_epoch"] == 0

    record = events.records("account_logout")[0]
    assert record["had_session"] is True and re.fullmatch(r"[0-9a-f]{16}", record["user_hash"])
    assert "alice" not in "".join(events.lines) and "bob" not in "".join(events.lines)


def test_logout_without_cookie_is_idempotent(isolated):
    with uds("alice") as alice:
        for _ in range(2):
            response = alice.post("/v1/business/production/logout")
            assert response.status_code == 200 and "Max-Age=0" in response.headers["set-cookie"]
    assert not isolated.active and not isolated.generations


def test_logout_requires_identity_and_same_origin():
    with uds(None) as anonymous:
        assert code(anonymous.post("/v1/business/production/logout")) == "IDENTITY_REQUIRED"
    with uds("alice") as alice:
        response = alice.post("/v1/business/production/logout", headers={"Origin": "https://evil.example"})
        assert response.status_code == 400


def test_logout_with_identity_off_purges_shared_session(monkeypatch, isolated):
    monkeypatch.setenv("QIT_IDENTITY_MODE", "off")
    with TestClient(api.app, base_url="http://127.0.0.1") as client:
        assert preview(client).status_code == 200
        assert len(isolated.active) == 1
        assert client.post("/v1/business/production/logout").status_code == 200
    assert not isolated.active


def test_store_purge_user_leaves_other_users_and_shared_records():
    store = SnapshotStore()
    alice1, alice2, bob = (session_key(f"tok{i}.x", u) for i, u in ((1, "alice"), (2, "alice"), (3, "bob")))
    shared = session_key("tok4.x", None)
    for session in (alice1, alice2, bob, shared):
        store.create(session, PROBLEM)
    store.invalidate(session_key("tok5.x", "alice"))  # yalnız generation satırı
    assert store.purge_user("alice") == 3
    assert set(store.active) == {store.owner(bob), store.owner(shared)}
    assert principal_of("alice") not in store.principals.values()
    assert store.purge_user("alice") == 0


# ==============================================================================
# 2. Askı
# ==============================================================================

SUSPENDED_CALLS = [
    ("POST", "/v1/solve", {"json": {"problem": PROBLEM}}),
    ("POST", "/v1/solve-intake", {"json": {"problem": PROBLEM}}),
    ("POST", "/v1/model", {"json": {"problem": PROBLEM}}),
    ("POST", "/v1/interpret", {"json": {"text": "iki makine üç iş"}}),
    ("POST", "/v1/solve-draft", {"json": {"text": "iki makine üç iş"}}),
    ("POST", "/v1/decision/solve", {"json": {"problem": PROBLEM}}),
    ("POST", "/v1/business/solve", {"json": {}}),
    ("POST", "/v1/business/import", {"files": {"file": ("a.csv", b"x")}}),
    ("POST", "/v1/business/production/import", {"files": {"file": ("a.csv", b"x")}}),
    ("POST", "/v1/business/production/preview", {"files": http_files()}),
    ("POST", "/v1/business/production/invalidate", {}),
    ("POST", "/v1/business/production/logout", {}),
    ("POST", "/v1/business/production/editor/state", {"json": {}}),
    ("POST", "/v1/business/production/decision/solve", {"json": {"approval_id": "x"}}),
    ("POST", "/v1/business/workforce/import", {"files": {"file": ("a.csv", b"x")}}),
    ("GET", "/v1/capabilities", {}),
    ("GET", "/v1/business/production/template-v2/csv", {}),
]


@pytest.fixture
def no_solver(monkeypatch):
    """Askıdaki istek çözücüye, kuyruğa, içe aktarmaya veya yorumlayıcıya ulaşırsa çağrı sayılır."""
    calls = []

    def forbidden(name):
        def _call(*args, **kwargs):
            calls.append(name)
            raise AssertionError(f"{name} askıdaki kullanıcı için çağrıldı")
        return _call

    for name in ("execute", "admission", "import_isolated", "intake", "solve", "solve_and_analyze",
                 "import_production", "import_workforce", "draft_preview"):
        if hasattr(api, name):
            monkeypatch.setattr(api, name, forbidden(name))
    return calls


@pytest.mark.parametrize("method,path,kwargs", SUSPENDED_CALLS, ids=[c[1] for c in SUSPENDED_CALLS])
def test_suspended_user_rejected_on_every_v1_route_before_any_work(suspended_file, no_solver, method, path, kwargs):
    suspended_file("alice")
    with uds("alice") as alice:
        response = alice.request(method, path, **kwargs)
    assert response.status_code == 403 and code(response) == "ACCOUNT_SUSPENDED", response.text
    assert no_solver == []
    assert "alice" not in response.text


def test_suspended_user_does_not_touch_solver_queue(suspended_file):
    from qit_solver.http_execution import capacity
    suspended_file("alice")
    before = (capacity.active, api.queue_snapshot())
    with uds("alice") as alice:
        for _ in range(5):
            assert alice.post("/v1/solve", json={"problem": PROBLEM}).status_code == 403
    assert (capacity.active, api.queue_snapshot()) == before


def test_other_users_and_non_v1_paths_unaffected(suspended_file):
    suspended_file("alice")
    with uds("bob") as bob:
        assert bob.get("/v1/capabilities").status_code == 200
    with uds("alice") as alice:
        assert alice.get("/health").status_code == 200


def test_suspension_purges_memory_records_and_resume_starts_fresh(isolated, suspended_file, events):
    store = isolated
    with uds("alice") as alice, uds("bob") as bob:
        first = preview(alice).json()
        assert preview(bob).status_code == 200
        assert owners_of(store, "alice")

        suspended_file("alice")
        # Herhangi bir /v1 isteği (bob'unki dahil) listeyi okur ve alice'in kayıtlarını siler.
        assert bob.get("/v1/capabilities").status_code == 200
        assert owners_of(store, "alice") == [] and len(owners_of(store, "bob")) == 1
        assert principal_of("alice") not in store.principals.values()  # yan tablolar da temiz
        assert code(alice.post("/v1/business/production/invalidate")) == "ACCOUNT_SUSPENDED"

        suspended_file()  # askı kaldırıldı
        assert approve(alice, first).status_code != 200  # eski kayıt geri gelmez
        assert preview(alice).status_code == 200

    rejects = events.records("account_rejected")
    assert rejects and all(r["reason"] == "suspended" and re.fullmatch(r"[0-9a-f]{16}", r["user_hash"])
                           for r in rejects)
    assert "alice" not in "".join(events.lines)


@pytest.mark.parametrize("content", ["Alice\n", "alice bob\n", "ali/ce\n", "a" * 65 + "\n", "çağlar\n"])
def test_invalid_list_fails_closed_for_everyone(monkeypatch, tmp_path, content):
    path = tmp_path / "suspended_users"
    path.write_bytes(content.encode("utf-8"))
    monkeypatch.setenv("QIT_SUSPENDED_USERS_FILE", str(path))
    with uds("bob") as bob:
        response = bob.get("/v1/capabilities")
    assert response.status_code == 500 and code(response) == "SUSPENSION_CONFIG_INVALID"
    assert content.strip() not in response.text


def test_missing_or_directory_list_fails_closed(monkeypatch, tmp_path):
    for target in (tmp_path / "missing", tmp_path):
        monkeypatch.setenv("QIT_SUSPENDED_USERS_FILE", str(target))
        with uds("bob") as bob:
            assert code(bob.get("/v1/capabilities")) == "SUSPENSION_CONFIG_INVALID"


def test_list_that_becomes_unreadable_fails_closed_after_cached_success(suspended_file):
    path = suspended_file()
    with uds("bob") as bob:
        assert bob.get("/v1/capabilities").status_code == 200
        path.unlink()
        assert code(bob.get("/v1/capabilities")) == "SUSPENSION_CONFIG_INVALID"


def test_suspension_ignored_when_identity_off(monkeypatch, suspended_file):
    suspended_file("alice")
    monkeypatch.setenv("QIT_IDENTITY_MODE", "off")
    with TestClient(api.app, base_url="http://127.0.0.1", headers={"X-QIT-User": "alice"}) as client:
        assert client.get("/v1/capabilities").status_code == 200


def test_unset_list_keeps_feature_off():
    assert SuspensionList().load() is None and SuspensionList().healthy() is None
    with uds("alice") as alice:
        assert alice.get("/v1/capabilities").status_code == 200


def test_parse_ignores_comments_and_blank_lines():
    assert parse("# not\n\n  alice  \nbob\n#carol\n") == frozenset({"alice", "bob"})
    with pytest.raises(SuspensionConfigError):
        parse("alice # yorum\n")


# ==============================================================================
# 3. /ready: kullanıcı karması anahtarı ve askı listesi (yalnız proxy modunda)
# ==============================================================================

def _ready(monkeypatch):
    async def ok():
        return True
    monkeypatch.setattr(api, "probe_worker_launch", ok)
    monkeypatch.setattr(api, "configured_llm_providers", lambda: [])
    return TestClient(api.app, base_url="http://127.0.0.1").get("/ready")


def test_ready_requires_log_hash_key_in_proxy_mode(monkeypatch):
    response = _ready(monkeypatch)
    assert response.status_code == 503 and response.json()["status"] == "not_ready"
    assert response.json()["checks"]["log_hash_key"] is False
    for short in ("", "short", "x" * 31):
        monkeypatch.setenv("QIT_LOG_HASH_KEY", short)
        assert _ready(monkeypatch).status_code == 503
    monkeypatch.setenv("QIT_LOG_HASH_KEY", KEY)
    response = _ready(monkeypatch)
    assert response.status_code == 200 and response.json()["checks"]["log_hash_key"] is True
    assert KEY not in response.text and "suspension_list" not in response.json()["checks"]


def test_ready_reports_suspension_list_health(monkeypatch, suspended_file):
    monkeypatch.setenv("QIT_LOG_HASH_KEY", KEY)
    path = suspended_file("alice")
    response = _ready(monkeypatch)
    assert response.status_code == 200 and response.json()["checks"]["suspension_list"] is True
    assert "alice" not in response.text
    path.write_text("Not Valid\n")
    response = _ready(monkeypatch)
    assert response.status_code == 503 and response.json()["checks"]["suspension_list"] is False


def test_ready_shape_unchanged_when_identity_off(monkeypatch):
    monkeypatch.setenv("QIT_IDENTITY_MODE", "off")
    response = _ready(monkeypatch)
    assert response.status_code == 200
    assert set(response.json()["checks"]) == {"solver_config", "solver_spawn", "memory", "disk"}


def test_user_hash_keyed_with_configured_key(monkeypatch):
    plain = observability.user_hash("alice")
    assert not observability.log_hash_key_configured()
    monkeypatch.setenv("QIT_LOG_HASH_KEY", KEY)
    assert observability.log_hash_key_configured()
    assert observability.user_hash("alice") != plain


# ==============================================================================
# 4. Şablonlar
# ==============================================================================

def test_pilot_templates_declare_empty_hash_key_and_suspension_list():
    pilot = (ROOT / "deploy/pilot/pilot.env.example").read_text()
    local = (ROOT / "deploy/pilot/pilot.localhost.env.example").read_text()
    for text in (pilot, local):
        assert re.search(r"^QIT_LOG_HASH_KEY=$", text, re.M)  # gerçek değer şablona yazılmaz
        assert "openssl rand -hex 32" in text
    assert re.search(r"^QIT_SUSPENDED_USERS_FILE=/etc/qit/suspended_users$", pilot, re.M)


def test_release_history_excludes_suspension_list():
    text = (ROOT / "deploy/pilot/qit-release.sh").read_text()
    paths = re.search(r"CONFIG_PATHS=\((.*?)\)", text, re.S).group(1)
    assert "suspended_users" not in paths and "htpasswd" not in paths


# ==============================================================================
# 5. qit-account.sh: askı listesi ve yaşam döngüsü kaydı
# ==============================================================================

@pytest.fixture
def account(tmp_path):
    etc, var = tmp_path / "etc", tmp_path / "var"
    etc.mkdir()
    var.mkdir()
    listing = etc / "suspended_users"
    listing.write_text("# askı listesi\n")
    log = var / "account_lifecycle.jsonl"
    # Sahte WireGuard: wg0.conf + wg/wg-quick (çağrıları ve uygulanan yapılandırmayı kaydeder).
    wg_dir, fake = tmp_path / "wireguard", tmp_path / "bin"
    wg_dir.mkdir()
    fake.mkdir()
    conf = wg_dir / "wg0.conf"
    conf.write_text(WG_CONF)
    conf.chmod(0o600)
    calls = tmp_path / "wg.calls"
    (fake / "wg-quick").write_text('#!/bin/sh\n[ "$1" = strip ] || exit 9\ncat "$2"\n')
    (fake / "wg").write_text(f'#!/bin/sh\necho "$1 $2" >> {calls}\n'
                             f'[ -f {tmp_path}/wg.fail ] && exit 1\ncat "$3" > {tmp_path}/wg.applied\n')
    for f in fake.iterdir():
        f.chmod(0o755)
    env = {"PATH": f"{fake}:/usr/bin:/bin", "QIT_SUSPENDED_USERS_FILE": str(listing), "QIT_ACCOUNT_LOG": str(log),
           "QIT_WG_CONF": str(conf), "QIT_WG_STASH_DIR": str(wg_dir / "qit-suspended"), "LC_ALL": "C.UTF-8"}

    def run(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["/bin/bash", str(SCRIPT), *args], env=env, capture_output=True, text=True,
                              timeout=30)

    run.listing, run.log, run.conf, run.calls, run.tmp = listing, log, conf, calls, tmp_path
    run.stash = wg_dir / "qit-suspended"
    return run


WG_CONF = """[Interface]
Address = 10.80.0.1/24
ListenPort = 51820

[Peer]
# kullanıcı: alice · açılış: 2026-12-07 · açan: admin1
PublicKey = QUxJQ0VfS0VZX0FBQUFBQUFBQUFBQUFBQUFBQUFBQUE=
AllowedIPs = 10.80.0.10/32

[Peer]
# kullanıcı: bob · açılış: 2026-12-07 · açan: admin1
PublicKey = Qk9CX0tFWV9BQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUE=
AllowedIPs = 10.80.0.11/32
"""


def records(log: Path) -> list[dict]:
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def test_account_suspend_resume_updates_list_atomically_and_records(account):
    inode = account.listing.stat().st_ino
    result = account("suspend", "alice", "--by", "admin1", "--ref", "#366")
    assert result.returncode == 0, result.stderr
    assert account.listing.read_text() == "# askı listesi\nalice\n"
    assert account.listing.stat().st_ino != inode  # mv ile atomik değiştirme
    assert stat.S_IMODE(account.listing.stat().st_mode) == 0o640
    assert account("list").stdout == "alice\n"

    assert account("suspend", "alice", "--by", "admin1").returncode == 0  # yineleme: kayıt yok
    assert account("resume", "alice", "--by", "admin2").returncode == 0
    assert account.listing.read_text() == "# askı listesi\n"
    assert account("resume", "alice", "--by", "admin2").returncode == 1

    rows = records(account.log)
    assert [r["action"] for r in rows] == ["suspend", "resume"]
    assert set(rows[0]) == {"v", "at", "action", "user", "by", "ref", "wg_peer"} and rows[0]["ref"] == "#366"
    assert set(rows[1]) == {"v", "at", "action", "user", "by", "wg_peer"}
    assert [r["wg_peer"] for r in rows] == ["removed", "restored"] and {r["v"] for r in rows} == {2}
    assert all(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", r["at"]) for r in rows)
    assert stat.S_IMODE(account.log.stat().st_mode) == 0o600


def test_account_list_written_by_tool_is_enforced_by_app(account, monkeypatch):
    monkeypatch.setenv("QIT_SUSPENDED_USERS_FILE", str(account.listing))
    assert account("suspend", "alice", "--by", "admin1").returncode == 0
    with uds("alice") as alice, uds("bob") as bob:
        assert code(alice.get("/v1/capabilities")) == "ACCOUNT_SUSPENDED"
        assert bob.get("/v1/capabilities").status_code == 200
        assert account("resume", "alice", "--by", "admin1").returncode == 0
        assert alice.get("/v1/capabilities").status_code == 200


@pytest.mark.parametrize("action", ["revoke", "password_reset", "review"])
def test_account_record_actions(account, action):
    result = account("record", action, "bob", "--by", "admin1")
    assert result.returncode == 0, result.stderr
    assert records(account.log)[-1]["action"] == action and records(account.log)[-1]["user"] == "bob"


@pytest.mark.parametrize("args", [
    ("suspend", "Alice", "--by", "admin1"),
    ("suspend", "alice"),
    ("suspend", "alice", "--by", "Admin One"),
    ("suspend", "alice", "--by", "admin1", "--ref", "kişisel gerekçe metni"),
    ("suspend", "alice", "--by", "admin1", "--ref", 'x","user":"eve'),
    ("record", "suspend", "alice", "--by", "admin1"),
    ("record", "delete", "alice", "--by", "admin1"),
    ("suspend", 'a"b', "--by", "admin1"),
    ("bogus",),
    # [KARAR-1]: open üç ek alanı zorunlu ister; değerler kalıpla doğrulanır.
    ("record", "open", "carol", "--by", "admin1"),
    ("record", "open", "carol", "--by", "admin1", "--wg-addr", "10.80.0.12", "--approved-by", "owner"),
    ("record", "open", "carol", "--by", "admin1", "--wg-addr", "10.80.0.300", "--approved-by", "owner",
     "--notice", "1.0"),
    ("record", "open", "carol", "--by", "admin1", "--wg-addr", "10.80.0.12", "--approved-by", "Owner X",
     "--notice", "1.0"),
    ("record", "open", "carol", "--by", "admin1", "--wg-addr", "10.80.0.12", "--approved-by", "owner",
     "--notice", 'v1","user":"eve'),
    ("record", "review", "bob", "--by", "admin1", "--no-wg"),
    ("suspend", "alice", "--by", "admin1", "--notice", "1.0"),
    ("suspend", "carol", "--by", "admin1"),  # wg0.conf'ta eşi yok
])
def test_account_rejects_invalid_input_without_writing(account, args):
    before = account.listing.read_text()
    result = account(*args)
    assert result.returncode != 0
    assert account.listing.read_text() == before and records(account.log) == []


def test_account_missing_log_dir_fails_without_partial_write(account):
    account.log.parent.rmdir()
    assert account("suspend", "alice", "--by", "admin1").returncode != 0
    assert account.listing.read_text() == "# askı listesi\n"


def test_account_open_record_carries_wg_address_approver_and_notice(account):
    result = account("record", "open", "carol", "--by", "admin1", "--ref", "#366", "--wg-addr", "10.80.0.12",
                     "--approved-by", "owner", "--notice", "1.0")
    assert result.returncode == 0, result.stderr
    row = records(account.log)[-1]
    assert row == {"v": 2, "at": row["at"], "action": "open", "user": "carol", "by": "admin1", "ref": "#366",
                   "wg_addr": "10.80.0.12", "approved_by": "owner", "notice": "1.0"}


def test_account_suspend_moves_only_this_peer_and_resume_restores_same_key(account):
    original = account.conf.read_text()
    assert account("suspend", "alice", "--by", "owner").returncode == 0
    conf = account.conf.read_text()
    assert "QUxJQ0VfS0VZ" not in conf and "Qk9CX0tFWV9B" in conf and "[Interface]" in conf
    assert stat.S_IMODE(account.conf.stat().st_mode) == 0o600
    stash = account.stash / "alice.peer"
    assert "QUxJQ0VfS0VZ" in stash.read_text() and stat.S_IMODE(stash.stat().st_mode) == 0o600
    assert (account.tmp / "wg.applied").read_text() == conf  # canlı arayüze uygulanan = kalıcı dosya
    assert account.calls.read_text().splitlines() == ["syncconf wg0"]

    assert account("resume", "alice", "--by", "owner").returncode == 0
    conf = account.conf.read_text()
    assert conf.count("PublicKey = QUxJQ0VfS0VZX0FBQUFBQUFBQUFBQUFBQUFBQUFBQUE=") == 1
    assert sorted(conf.splitlines()) == sorted(original.splitlines())
    assert not stash.exists() and (account.tmp / "wg.applied").read_text() == conf


def test_account_wg_apply_failure_restores_conf_and_does_not_suspend(account):
    original = account.conf.read_text()
    (account.tmp / "wg.fail").write_text("")
    result = account("suspend", "alice", "--by", "owner")
    assert result.returncode != 0 and "syncconf" in result.stderr
    assert account.conf.read_text() == original
    assert not (account.stash / "alice.peer").exists()
    assert account("list").stdout == "" and records(account.log) == []


def test_account_without_wireguard_requires_explicit_no_wg(account):
    account.conf.unlink()
    assert account("suspend", "alice", "--by", "owner").returncode != 0
    assert account("list").stdout == ""
    assert account("suspend", "alice", "--by", "owner", "--no-wg").returncode == 0
    assert account("resume", "alice", "--by", "owner", "--no-wg").returncode == 0
    assert [r["wg_peer"] for r in records(account.log)] == ["skipped", "skipped"]
    assert not account.calls.exists()


# ==============================================================================
# 6. Arayüz: Çıkış düğmesi ve alt bilgi notu ([KARAR-3], 7 Aralık 2026)
# ==============================================================================

def test_page_has_logout_button_footer_note_and_script():
    with TestClient(api.app, base_url="http://127.0.0.1") as client:
        page = client.get("/").text
        script = client.get("/static/session.js")
    assert '<button id="logout" type="button"' in page and ">Çıkış</button>" in page
    assert 'aria-describedby="logout-note"' in page and 'id="logout-status"' in page and 'role="status"' in page
    note = re.search(r'<p id="logout-note"[^>]*>(.*?)</p>', page, re.S).group(1)
    assert "tarayıcıyı kapatın" in note and "belleğinde" in note
    assert '<script src="/static/session.js" defer></script>' in page
    assert script.status_code == 200
    assert "fetch('/v1/business/production/logout',{method:'POST'" in script.text
    assert "innerHTML" not in script.text  # yalnız textContent


def test_footer_text_does_not_claim_local_only_execution():
    # Sunucu kurulumunda veri kullanıcının bilgisayarında değil sunucuda işlenir (#366).
    with TestClient(api.app, base_url="http://127.0.0.1") as client:
        page = client.get("/").text
    footer = re.search(r"<footer>(.*?)<p ", page, re.S).group(1)
    assert "bu bilgisayarda" not in footer
    assert "bu sayfayı sunan QIT kurulumunda" in footer
