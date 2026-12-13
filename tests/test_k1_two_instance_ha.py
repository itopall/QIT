"""K1 HA (#361): tek makinede iki Uvicorn örneği, iki Unix soketi ve nginx yapışkan yönlendirmesi.

Sahip kararı (4 Aralık 2026, PR #379): süreç arızasına karşı 2 örnek, örnek başına
QIT_HTTP_SOLVER_MAX_ACTIVE=2 (toplam 4), nginx `hash $remote_user consistent`, RTO <= 30 s,
çöken örnekteki oturumların kaybı kabul. PR #387 sonrası `/v1/*` yalnız Unix soketinden kabul
edildiği için örnekler port değil soket dinler.

Statik testler dağıtım şablonlarını denetler. Davranış testleri gerçek nginx'i (varsa) geçici
dizinde, yetkisiz kullanıcıyla ve yüksek portta çalıştırır; iki sahte arka uç Unix soketlerinde
dinler. Sunucuya kurulum veya systemd başlatma yapılmaz.
"""
from __future__ import annotations

import base64
import configparser
import http.client
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNIT = ROOT / "deploy/pilot/qit-pilot@.service"
NGINX = ROOT / "deploy/pilot/nginx-qit-pilot.conf"
ENV = ROOT / "deploy/pilot/pilot.env.example"
INSTANCES = ("a", "b")
RTO_SECONDS = 30.0
MAIN_PROCESS_BUDGET_MIB = 512
IMPORT_CHILDREN = 2  # üretim v2 + p2a içe aktarma, her biri en çok 1 (#361 bellek notu)
IMPORT_CHILD_MIB = 512  # içe aktarma çocuklarının RLIMIT_AS değeri koda gömülüdür (çözücüden bağımsız)


def _unit() -> configparser.ConfigParser:
    parser = configparser.ConfigParser(interpolation=None, strict=True)
    parser.optionxform = str
    parser.read(UNIT, encoding="utf-8")
    return parser


def _env() -> dict[str, str]:
    values = {}
    for line in ENV.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
    return values


def _mib(value: str) -> int:
    match = re.fullmatch(r"(\d+)([MG])", value)
    assert match, value
    return int(match.group(1)) * (1024 if match.group(2) == "G" else 1)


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


def _socket_path(instance: str) -> str:
    """Birimin ExecStart satırındaki soket yolu, %i örnek adıyla açılmış hâliyle."""
    exec_start = _unit()["Service"]["ExecStart"]
    match = re.search(r"--uds (\S+)", exec_start)
    assert match, exec_start
    return match.group(1).replace("%i", instance)


# ------------------------------------------------------------------------------
# systemd şablon birimi
# ------------------------------------------------------------------------------

def test_single_unit_replaced_by_template():
    assert UNIT.is_file()
    assert not (ROOT / "deploy/pilot/qit-pilot.service").exists()


def test_each_instance_has_own_runtime_directory_and_socket():
    service = _unit()["Service"]
    # Paylaşılan RuntimeDirectory=qit olsaydı ilk duran örnek /run/qit'i ve iki soketi silerdi.
    assert service["RuntimeDirectory"] == "qit/%i"
    assert service["RuntimeDirectoryMode"] == "0750"
    assert "RuntimeDirectoryPreserve" not in service
    paths = {i: _socket_path(i) for i in INSTANCES}
    assert paths == {"a": "/run/qit/a/qit.sock", "b": "/run/qit/b/qit.sock"}
    for instance, path in paths.items():
        # Soket, systemd'nin o örnek için açtığı (ve yalnız onu durdurunca sildiği) dizinde.
        assert os.path.dirname(path) == "/run/" + service["RuntimeDirectory"].replace("%i", instance)
    assert "--uds-perms 0660" in service["ExecStart"]
    assert service["Group"] == "www-data"


def test_instance_logs_are_distinguishable():
    assert _unit()["Service"]["SyslogIdentifier"] == "qit-api-%i"


def test_memory_budget_is_per_instance_and_matches_env():
    service = _unit()["Service"]
    env = _env()
    max_active = int(env["QIT_HTTP_SOLVER_MAX_ACTIVE"])
    child_mib = int(env["QIT_HTTP_SOLVER_MEMORY_MB"])
    assert max_active == 2  # örnek başına; iki örnekte toplam 4 (sahip kararı)
    expected_max = max_active * child_mib + IMPORT_CHILDREN * IMPORT_CHILD_MIB + MAIN_PROCESS_BUDGET_MIB
    assert child_mib == 1024  # #448 sahip kararı
    assert _mib(service["MemoryMax"]) == expected_max == 3584
    assert _mib(service["MemoryHigh"]) == expected_max - MAIN_PROCESS_BUDGET_MIB
    assert int(service["TasksMax"]) == 96
    # Önceki tek örnek sertleştirmesi korunur.
    assert service["OOMPolicy"] == "continue"
    assert service["Restart"] == "on-failure"


# ------------------------------------------------------------------------------
# nginx yukarı akışı
# ------------------------------------------------------------------------------

def test_nginx_upstream_is_sticky_over_two_instance_sockets():
    statements = _nginx_statements(NGINX.read_text(encoding="utf-8"))
    upstream = [s for ctx, s in statements if ctx == ("upstream",)]
    # Dengeleme yöntemi keepalive'dan önce yazılmalıdır (nginx kuralı).
    assert upstream[0] == "hash $remote_user consistent"
    assert upstream.index("keepalive 8") > 0
    servers = [s for s in upstream if s.startswith("server ")]
    assert servers == [
        f"server unix:{_socket_path(i)} max_fails=1 fail_timeout=10s" for i in INSTANCES
    ]


def test_nginx_failover_settings_fit_rto_and_never_replay_requests():
    statements = _nginx_statements(NGINX.read_text(encoding="utf-8"))
    server_level = [s for ctx, s in statements if ctx == ("server",)]
    next_upstream = [s for s in server_level if s.startswith("proxy_next_upstream ")]
    # Bağlantı hatası ve zaman aşımı aktarılır; iletilmiş POST yeniden çalıştırılmaz
    # (non_idempotent yok), 503 solver_busy aktarılmaz (http_503 yok).
    assert next_upstream == ["proxy_next_upstream error timeout"]
    assert "proxy_next_upstream_tries 2" in server_level
    assert not any("proxy_next_upstream" in s for ctx, s in statements if "location" in ctx)
    for ctx, s in statements:
        if ctx == ("upstream",) and s.startswith("server "):
            fail_timeout = int(re.search(r"fail_timeout=(\d+)s", s).group(1))
            assert fail_timeout <= RTO_SECONDS


@pytest.fixture(scope="module")
def nginx_bin() -> str:
    if not sys.platform.startswith("linux"):
        pytest.skip("Unix soketli nginx denemesi yalnız Linux")
    path = shutil.which("nginx") or ("/usr/sbin/nginx" if os.access("/usr/sbin/nginx", os.X_OK) else None)
    if not path:
        pytest.skip("nginx kurulu değil")
    return path


@pytest.fixture
def short_tmp():
    # Unix soket yolu 108 bayt sınırı: pytest tmp_path uzun olabilir.
    path = tempfile.mkdtemp(prefix="qitha")
    yield Path(path)
    shutil.rmtree(path, ignore_errors=True)


def test_nginx_template_passes_syntax_check(nginx_bin, short_tmp):
    """Şablonun kendisi `nginx -t` geçer (sertifika ve günlük yolları geçici dizine, portlar yükseğe)."""
    if not shutil.which("openssl"):
        pytest.skip("openssl kurulu değil")
    d = short_tmp
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
         "-subj", "/CN=pilot.example.internal", "-keyout", str(d / "k.key"), "-out", str(d / "c.crt")],
        check=True, capture_output=True, timeout=60,
    )
    text = NGINX.read_text(encoding="utf-8")
    text = text.replace("/etc/ssl/certs/qit-pilot.crt", str(d / "c.crt"))
    text = text.replace("/etc/ssl/private/qit-pilot.key", str(d / "k.key"))
    text = text.replace("/var/log/nginx/qit/", f"{d}/")
    # #409: şablon yalnız WireGuard tünel adresini dinler; test makinesinde o adres yok, geri döngüye çevrilir.
    text = text.replace("listen 10.80.0.1:80;", f"listen 127.0.0.1:{_free_port()};")
    text = text.replace("listen 10.80.0.1:443 ssl http2;", f"listen 127.0.0.1:{_free_port()} ssl http2;")
    assert "10.80.0.1:" not in text
    (d / "site.conf").write_text(text, encoding="utf-8")
    conf = _main_conf(d, f"include {d}/site.conf;")
    result = subprocess.run([nginx_bin, "-t", "-p", str(d), "-c", str(conf)],
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert "test is successful" in result.stderr


# ------------------------------------------------------------------------------
# Davranış: gerçek nginx + iki sahte örnek
# ------------------------------------------------------------------------------

BACKEND = r"""
import socketserver, sys
from http.server import BaseHTTPRequestHandler
path, name = sys.argv[1], sys.argv[2]

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _reply(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        status = 503 if self.path == "/busy" else 200
        body = f"{name} {self.headers.get('X-QIT-User', '')}".encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = _reply

    def log_message(self, *args):
        pass

class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True

    def get_request(self):
        conn, _ = self.socket.accept()
        return conn, ("unix", 0)

server = Server(path, Handler)
print("ready", flush=True)
server.serve_forever()
"""

USERS = [f"user{n:02d}" for n in range(1, 13)]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _main_conf(d: Path, body: str) -> Path:
    temp_paths = "\n".join(
        f"  {kind}_temp_path {d}/{kind};" for kind in ("client_body", "proxy", "fastcgi", "uwsgi", "scgi")
    )
    conf = d / "nginx.conf"
    conf.write_text(
        f"pid {d}/nginx.pid;\nerror_log {d}/error.log;\nevents {{}}\n"
        f"http {{\n  access_log {d}/access.log;\n{temp_paths}\n  {body}\n}}\n",
        encoding="utf-8",
    )
    return conf


def _start_backend(path: str, name: str) -> subprocess.Popen:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    proc = subprocess.Popen([sys.executable, "-c", BACKEND, path, name],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    assert proc.stdout.readline().strip() == "ready", proc.stderr.read()
    return proc


def _request(port: int, user: str, method: str = "GET", path: str = "/v1/x") -> tuple[int, str]:
    token = base64.b64encode(f"{user}:pw".encode()).decode()
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        body = b"{}" if method == "POST" else None
        conn.request(method, path, body=body, headers={"Authorization": f"Basic {token}"})
        response = conn.getresponse()
        return response.status, response.read().decode()
    finally:
        conn.close()


@pytest.fixture
def cluster(nginx_bin, short_tmp):
    """Şablonun upstream bloğu ve aktarım ayarlarıyla çalışan nginx; soketler geçici dizinde."""
    d = short_tmp
    run_dir = f"{d}/run/"
    text = NGINX.read_text(encoding="utf-8")
    upstream = re.search(r"^upstream qit_backend \{.*?^\}", text, re.S | re.M).group(0)
    upstream = upstream.replace("/run/qit/", run_dir)
    server_level = [s for ctx, s in _nginx_statements(text) if ctx == ("server",)]
    failover = "\n".join(f"    {s};" for s in server_level if s.startswith("proxy_next_upstream"))
    (d / "htpasswd").write_text("".join(f"{u}:{{PLAIN}}pw\n" for u in USERS), encoding="utf-8")
    port = _free_port()
    conf = _main_conf(d, f"""
{upstream}
  server {{
    listen 127.0.0.1:{port};
    auth_basic "qit";
    auth_basic_user_file {d}/htpasswd;
    proxy_http_version 1.1;
    proxy_set_header Connection "";
    proxy_set_header X-QIT-User $remote_user;
    proxy_connect_timeout 5s;
{failover}
    location / {{ proxy_pass http://qit_backend; }}
  }}""")
    sockets = {i: _socket_path(i).replace("/run/qit/", run_dir) for i in INSTANCES}
    backends: dict[str, subprocess.Popen] = {}
    nginx = None

    def start(instance: str) -> None:
        backends[instance] = _start_backend(sockets[instance], instance)

    def kill(instance: str) -> None:
        backends[instance].send_signal(signal.SIGKILL)
        backends[instance].wait(timeout=10)

    def boot() -> None:
        nonlocal nginx
        nginx = subprocess.Popen([nginx_bin, "-p", str(d), "-c", str(conf), "-g", "daemon off;"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                return
            except OSError:
                if nginx.poll() is not None:
                    pytest.fail(f"nginx başlamadı: {nginx.stderr.read()}")
                time.sleep(0.05)
        pytest.fail("nginx portu açılmadı")

    try:
        yield type("Cluster", (), {"port": port, "start": staticmethod(start), "kill": staticmethod(kill),
                                   "boot": staticmethod(boot), "sockets": sockets})
    finally:
        if nginx is not None:
            nginx.terminate()
            nginx.wait(timeout=10)
        for proc in backends.values():
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)


def _assignment(port: int) -> dict[str, str]:
    owners = {}
    for user in USERS:
        status, body = _request(port, user)
        assert status == 200, (user, status, body)
        instance, echoed = body.split(" ")
        assert echoed == user  # kimlik başlığı örneğe ulaşır
        owners[user] = instance
    return owners


def test_users_are_sticky_and_spread_over_both_instances(cluster):
    cluster.start("a")
    cluster.start("b")
    cluster.boot()
    first = _assignment(cluster.port)
    assert set(first.values()) == set(INSTANCES), first
    assert _assignment(cluster.port) == first
    # Aynı kullanıcının art arda istekleri (GET ve POST) aynı örneğe gider; round-robin bunu
    # sağlamaz (sırayla 12 kullanıcı istek atınca tur başına eşleşme tesadüfen korunabilir).
    for user, instance in first.items():
        for method in ("GET", "POST", "GET"):
            assert _request(cluster.port, user, method)[1].split(" ")[0] == instance, (user, method)


def test_busy_instance_does_not_push_user_to_other_instance(cluster):
    cluster.start("a")
    cluster.start("b")
    cluster.boot()
    owners = _assignment(cluster.port)
    for user, instance in owners.items():
        status, body = _request(cluster.port, user, "POST", "/busy")
        assert status == 503
        assert body.split(" ")[0] == instance  # 503 diğer örneğe aktarılmadı (oturum korunur)


def test_killed_instance_users_fail_over_within_rto(cluster):
    """kill -9 sonrası (bayat soket, ECONNREFUSED) yeni istekler sağlam örneğe aktarılır."""
    cluster.start("a")
    cluster.start("b")
    cluster.boot()
    owners = _assignment(cluster.port)
    cluster.kill("a")
    assert os.path.exists(cluster.sockets["a"])  # bayat soket: bağlantı reddedilir
    started = time.monotonic()
    for user in owners:
        for method in ("POST", "GET"):
            status, body = _request(cluster.port, user, method)
            assert status == 200, (user, method, status, body)
            assert body.split(" ")[0] == "b"
    assert time.monotonic() - started < RTO_SECONDS
    assert "a" in owners.values()  # aktarım gerçekten sınandı


def test_missing_socket_users_fail_over(cluster):
    """systemd örnek durunca dizinini siler (ENOENT); kullanıcılar yine sağlam örneğe gider."""
    cluster.start("b")
    cluster.boot()
    assert not os.path.exists(cluster.sockets["a"])
    started = time.monotonic()
    for user in USERS:
        status, body = _request(cluster.port, user, "POST")
        assert status == 200, (user, status, body)
        assert body.split(" ")[0] == "b"
    assert time.monotonic() - started < RTO_SECONDS
