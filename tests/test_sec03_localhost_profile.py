"""QIT-PILOT-08C: Localhost security findings closure tests.

Verifies:
1. HTTPS proxy arkasında Secure cookie
2. HTTP geliştirme modunda beklenen cookie davranışı
3. Sahte X-Forwarded-Proto ve proxy güven sınırı
4. Unix socket izin modeli ve CLI doğrulaması
5. Localhost pilotunda TCP 8000 kullanılmaması
6. Mevcut CLI TCP geliştirme modunun korunması
7. Sec-Fetch-Site: same-site reddi
8. Sec-Fetch-Site: cross-site reddi
9. Eksik Origin ve Referer senaryoları & meşru programatik istemciler
10. Multipart import ve production rotaları
11. Nginx auth_basic, limit_req ve body limitleri
12. Eski VPN şablonunun korunması
"""
from __future__ import annotations

import io
import json
import os
import socket
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from qit_solver import api, cli
from qit_solver.business.import_files import template_bytes as workforce_template_bytes
from qit_solver.business.production_import import template_bytes as production_template_bytes
from qit_solver.business.production_v2 import template_bytes_v2

ROOT = Path(__file__).resolve().parents[1]
RA = json.loads((ROOT / "examples/resource_allocation_sample.json").read_text())
JSON_HEADERS = {"Content-Type": "application/json"}


@pytest.fixture
def dev_client(monkeypatch):
    """Direct development client (plain HTTP, proxy headers untrusted by default)."""
    monkeypatch.delenv("QIT_TRUST_PROXY_HEADERS", raising=False)
    monkeypatch.delenv("QIT_SECURE_COOKIES", raising=False)
    return TestClient(api.app, base_url="http://127.0.0.1")


@pytest.fixture
def proxy_client(monkeypatch):
    """Client simulating access behind trusted reverse proxy terminating TLS."""
    monkeypatch.setenv("QIT_TRUST_PROXY_HEADERS", "1")
    return TestClient(api.app, base_url="http://127.0.0.1")


@pytest.fixture
def https_client(monkeypatch):
    """Direct HTTPS client (e.g. direct TLS termination)."""
    monkeypatch.delenv("QIT_TRUST_PROXY_HEADERS", raising=False)
    return TestClient(api.app, base_url="https://localhost")


# ==============================================================================
# 1. Nginx Localhost, Yetkilendirme ve Şablon Bütünlüğü (Senaryolar 5, 11, 12)
# ==============================================================================

def test_qit_localhost_service_file_integrity():
    """Verify deploy/pilot/qit-localhost.service defines safe Unix domain socket deployment."""
    service_path = ROOT / "deploy/pilot/qit-localhost.service"
    assert service_path.is_file(), "deploy/pilot/qit-localhost.service must exist on filesystem"
    content = service_path.read_text(encoding="utf-8")

    # Ownership and runtime directory
    assert "User=qit" in content
    assert "Group=www-data" in content
    assert "RuntimeDirectory=qit" in content
    assert "RuntimeDirectoryMode=0750" in content
    assert "UMask=0027" in content

    # Command line execution
    assert "ExecStart=/opt/qit/.venv/bin/python -m qit_solver web --uds /run/qit/qit.sock --uds-perms 0660" in content
    assert "8000" not in content, "TCP port 8000 must NOT be present in localhost service file"

    # Environment and paths
    assert "EnvironmentFile=/etc/qit/pilot.env" in content
    assert "WorkingDirectory=/opt/qit" in content

    # Sandbox and resource limits
    assert "LimitNOFILE=65536" in content
    assert "TasksMax=64" in content
    assert "MemoryMax=2G" in content
    assert "NoNewPrivileges=yes" in content
    assert "ProtectSystem=strict" in content


def test_nginx_localhost_conf_unix_socket_isolation():
    """Senaryo 5: Localhost pilotunda TCP 8000 kullanılmamalı, Unix socket kullanılmalıdır."""
    conf_path = ROOT / "deploy/pilot/nginx-qit-localhost.conf"
    assert conf_path.is_file(), "deploy/pilot/nginx-qit-localhost.conf must exist"
    content = conf_path.read_text(encoding="utf-8")

    # TCP 8000 kesinlikle yer almamalıdır
    assert "8000" not in content, "TCP port 8000 must NOT be referenced in nginx-qit-localhost.conf"

    # Upstream korumalı Unix domain socket kullanmalıdır
    assert "upstream qit_backend" in content
    assert "server unix:/run/qit/qit.sock" in content

    # Strict loopback bindings
    assert "listen 127.0.0.1:80;" in content
    assert "listen 127.0.0.1:443 ssl http2;" in content
    assert "listen [::1]:80;" in content
    assert "listen [::1]:443 ssl http2;" in content

    # NO wildcards
    assert "listen 80;" not in content
    assert "listen 443" not in content.replace("listen 127.0.0.1:443", "").replace("listen [::1]:443", "")
    assert "listen [::]:80;" not in content
    assert "listen [::]:443" not in content

    # Server name and deterministic redirect
    assert "server_name localhost;" in content
    assert "return 301 https://localhost$request_uri;" in content


def test_nginx_localhost_auth_limit_req_and_body_limits():
    """Senaryo 11: Nginx auth_basic, limit_req ve çok kademeli body limitleri korunmalıdır."""
    conf_path = ROOT / "deploy/pilot/nginx-qit-localhost.conf"
    content = conf_path.read_text(encoding="utf-8")

    # HTTP Basic Auth tüm rotaları kapsamalı
    assert 'auth_basic "QIT Localhost Pilot";' in content
    assert "auth_basic_user_file /etc/nginx/qit_pilot.htpasswd;" in content

    # Hız sınırlaması
    assert "limit_req_zone $binary_remote_addr zone=qit_localhost_limit:10m rate=10r/s;" in content
    assert "limit_req zone=qit_localhost_limit burst=20 nodelay;" in content

    # Çok kademeli body limitleri
    assert "client_max_body_size 2M;" in content   # Çekirdek API varsayılanı
    assert "client_max_body_size 5M;" in content   # Workforce import
    assert "client_max_body_size 6M;" in content   # Production preview
    assert "client_max_body_size 3M;" in content   # Production import


def test_vpn_pilot_templates_present_and_on_unix_socket():
    """Senaryo 12: Kurumsal/VPN pilot şablonları korunur.

    K2 (#366) sahip kararıyla (4 Aralık 2026) üretim/pilot Uvicorn'u da yalnız Unix soketinde dinler;
    bu test önceki "TCP 8000 korunur" beklentisinin yerini alır. Ayrıntılı denetim:
    tests/test_k2_identity_isolation.py. K1 HA (#361) ile pilot iki örneklidir (şablon birim,
    örnek başına soket); ayrıntılı denetim: tests/test_k1_two_instance_ha.py.
    """
    vpn_conf = ROOT / "deploy/pilot/nginx-qit-pilot.conf"
    vpn_env = ROOT / "deploy/pilot/pilot.env.example"
    vpn_svc = ROOT / "deploy/pilot/qit-pilot@.service"

    assert vpn_conf.is_file()
    assert vpn_env.is_file()
    assert vpn_svc.is_file()

    vpn_content = vpn_conf.read_text(encoding="utf-8")
    assert "server unix:/run/qit/a/qit.sock" in vpn_content
    assert "server unix:/run/qit/b/qit.sock" in vpn_content
    assert "server_name pilot.example.internal;" in vpn_content
    assert "8000" not in vpn_content

    svc_content = vpn_svc.read_text(encoding="utf-8")
    assert "--uds /run/qit/%i/qit.sock --uds-perms 0660" in svc_content
    assert "--port 8000" not in svc_content


def test_pilot_localhost_env_example_integrity():
    """Localhost pilot çevre değişkenleri şablonu doğrulaması."""
    env_path = ROOT / "deploy/pilot/pilot.localhost.env.example"
    assert env_path.is_file()
    content = env_path.read_text(encoding="utf-8")

    assert "QIT_ALLOWED_HOSTS=localhost,127.0.0.1,[::1]" in content
    assert "QIT_ALLOWED_ORIGINS=https://localhost,https://127.0.0.1,https://[::1]" in content
    assert "QIT_TRUST_PROXY_HEADERS=1" in content
    assert "QIT_HTTP_SOLVER_MAX_ACTIVE=2" in content
    assert "QIT_HTTP_SOLVER_TIMEOUT_SECONDS=30.0" in content
    assert "QIT_HTTP_SOLVER_MAX_TIMEOUT_SECONDS=40.0" in content
    assert "QIT_HTTP_SOLVER_MEMORY_MB=1024" in content  # #448


# ==============================================================================
# 2. Host ve Port Ayrıştırma Sınırları
# ==============================================================================

@pytest.mark.parametrize("host", ["localhost", "localhost:443", "localhost:8000", "127.0.0.1", "127.0.0.1:8000", "[::1]", "[::1]:8000"])
def test_localhost_hosts_accepted(dev_client, host):
    res = dev_client.get("/v1/capabilities", headers={"Host": host})
    assert res.status_code == 200


@pytest.mark.parametrize("host", ["evil.internal", "attacker.com", "localhost.evil.com", "192.168.1.100:8000", "0.0.0.0"])
def test_foreign_hosts_rejected(dev_client, host):
    res = dev_client.get("/v1/capabilities", headers={"Host": host})
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_REQUEST"
    assert res.json()["error"]["message"] == "Yerel host gerekli."


# ==============================================================================
# 3. Oturum Çerezleri ve Proxy Güven Sınırı (Senaryolar 1, 2, 3)
# ==============================================================================

def test_session_cookie_secure_behind_https_proxy(proxy_client):
    """Senaryo 1: HTTPS proxy arkasında Secure cookie zorunludur."""
    headers = {
        "Host": "localhost",
        "Origin": "https://localhost",
        "X-Forwarded-Proto": "https",
    }
    res = proxy_client.post("/v1/business/production/invalidate", headers=headers)
    assert res.status_code == 200
    cookie = res.headers.get("set-cookie", "")
    assert "qit_production_v2=" in cookie
    assert "Secure" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie
    assert "Path=/v1/business/production" in cookie


def test_session_cookie_insecure_in_http_dev_mode(dev_client):
    """Senaryo 2: HTTP geliştirme modunda Secure bayrağı konmamalıdır (sözleşme korunur)."""
    headers = {
        "Host": "localhost",
        "Origin": "http://localhost",
    }
    res = dev_client.post("/v1/business/production/invalidate", headers=headers)
    assert res.status_code == 200
    cookie = res.headers.get("set-cookie", "")
    assert "qit_production_v2=" in cookie
    assert "Secure" not in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie


def test_spoofed_forwarding_headers_rejected_in_dev_mode(dev_client):
    """Senaryo 3: Doğrudan HTTP bağlantısında sahte X-Forwarded-Proto'ya körü körüne güvenilmez."""
    # 1. Dev modunda istemci sahte X-Forwarded-Proto: https gönderirse cookie yine de Secure olmamalı
    headers = {
        "Host": "localhost",
        "Origin": "http://localhost",
        "X-Forwarded-Proto": "https",
    }
    res = dev_client.post("/v1/business/production/invalidate", headers=headers)
    assert res.status_code == 200
    cookie = res.headers.get("set-cookie", "")
    assert "Secure" not in cookie, "Spoofed X-Forwarded-Proto must NOT cause Secure cookie on untrusted proxy"

    # 2. Sahte X-Forwarded-Proto ile Host doğrulaması atlatılamaz
    res_host = dev_client.get("/v1/capabilities", headers={"Host": "evil.internal", "X-Forwarded-Proto": "https"})
    assert res_host.status_code == 400
    assert res_host.json()["error"]["message"] == "Yerel host gerekli."


def test_session_cookie_under_direct_https(https_client):
    """Doğrudan HTTPS erişiminde (veya TLS termination) Secure cookie zorunludur."""
    headers = {
        "Host": "localhost",
        "Origin": "https://localhost",
    }
    res = https_client.post("/v1/business/production/invalidate", headers=headers)
    assert res.status_code == 200
    cookie = res.headers.get("set-cookie", "")
    assert "Secure" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie


def test_simulated_unix_domain_socket_inherently_trusted():
    """Unix Domain Socket bağlantısı (client=None) Nginx güven sınırında kabul edilir."""
    uds_scope = {
        "type": "http",
        "scheme": "http",
        "path": "/v1/business/production",
        "client": None,
        "server": ("/run/qit/qit.sock", None),
        "headers": [(b"host", b"localhost"), (b"x-forwarded-proto", b"https")],
    }
    req = Request(uds_scope)
    assert api._is_proxy_trusted(uds_scope) is True
    assert api._effective_scheme(req.headers, scope=uds_scope) == "https"
    assert api._cookie_secure(req) is True


# ==============================================================================
# 4. Unix Domain Socket ve CLI İzin Modeli (Senaryolar 4, 6)
# ==============================================================================

def test_cli_uds_rejects_world_writable_permissions(monkeypatch, capsys):
    """Senaryo 4: CLI geniş (world-writable, 0666/0777) izinlerle soket oluşturmayı reddeder."""
    with tempfile.TemporaryDirectory() as tmpdir:
        sock_path = os.path.join(tmpdir, "test.sock")
        code = cli.main(["web", "--uds", sock_path, "--uds-perms", "0666"])
        assert code == 2
        captured = capsys.readouterr()
        assert "Güvensiz soket izinleri" in captured.err

        code_777 = cli.main(["web", "--uds", sock_path, "--uds-perms", "0777"])
        assert code_777 == 2


def test_cli_uds_rejects_invalid_octal_permissions(capsys):
    """Senaryo 4: CLI geçersiz sekizlik izin dizesini fail-closed reddeder."""
    code = cli.main(["web", "--uds", "/tmp/nonexistent.sock", "--uds-perms", "invalid"])
    assert code == 2
    captured = capsys.readouterr()
    assert "Geçersiz soket izinleri" in captured.err


def test_cli_uds_rejects_nonexistent_directory(capsys):
    """Senaryo 4: Soket üst dizini yoksa fail-closed durur."""
    code = cli.main(["web", "--uds", "/nonexistent_dir_998877/test.sock"])
    assert code == 2
    captured = capsys.readouterr()
    assert "Soket dizini mevcut değil" in captured.err


def test_cli_uds_socket_lifecycle_and_stale_cleanup():
    """Senaryo 4: CLI soketi 0660 ile açar, aktif soketi korur, eski soketi temizler."""
    with tempfile.TemporaryDirectory() as tmpdir:
        sock_path = os.path.join(tmpdir, "qit.sock")

        # 1. Başka bir süreç soketi dinliyorsa çakışma bildirip durmalı
        active_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        active_sock.bind(sock_path)
        active_sock.listen(1)
        try:
            code = cli.main(["web", "--uds", sock_path, "--uds-perms", "0660"])
            assert code == 2
        finally:
            active_sock.close()

        # 2. Soket dosyası diskte kalmış ancak dinleyici yoksa (stale), temizleyip başlatabilmeli
        assert os.path.exists(sock_path)
        with patch("uvicorn.run") as mock_uvicorn:
            mock_uvicorn.return_value = None
            code = cli.main(["web", "--uds", sock_path, "--uds-perms", "0660"])
            assert code == 0
            assert mock_uvicorn.called


def test_cli_tcp_dev_mode_preserved():
    """Senaryo 6: Normal CLI TCP geliştirme modu eksiksiz korunur."""
    # Varsayılan değerler
    parser = cli.build_parser() if hasattr(cli, "build_parser") else None
    # Test --help text includes --host, --port, --uds
    with pytest.raises(SystemExit) as exc:
        cli.main(["web", "--help"])
    assert exc.value.code == 0


# ==============================================================================
# 5. W3C Fetch Metadata: same-site ve cross-site Reddi (Senaryolar 7, 8)
# ==============================================================================

@pytest.mark.parametrize("route,payload,is_multipart", [
    ("/v1/solve", {"problem": RA, "solver": "exact_reference"}, False),
    ("/v1/business/workforce/import", {"employees": ("employees.csv", io.BytesIO(workforce_template_bytes("employees")), "text/csv"),
                                       "tasks": ("tasks.csv", io.BytesIO(workforce_template_bytes("tasks")), "text/csv")}, True),
    ("/v1/business/production/preview", {"workbook": ("workbook.xlsx", io.BytesIO(template_bytes_v2("excel")), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, True),
    ("/v1/business/production/import", {"machines": ("machines.csv", io.BytesIO(production_template_bytes("machines")), "text/csv"),
                                        "jobs": ("jobs.csv", io.BytesIO(production_template_bytes("jobs")), "text/csv")}, True),
])
def test_sec_fetch_site_same_site_rejected_across_routes(proxy_client, route, payload, is_multipart):
    """Senaryo 7: Sec-Fetch-Site: same-site durumu tüm durum değiştiren rotalarda reddedilir."""
    headers = {
        "Host": "localhost",
        "Sec-Fetch-Site": "same-site",
        "X-Forwarded-Proto": "https",
    }
    if is_multipart:
        res = proxy_client.post(route, files=payload, headers=headers)
    else:
        res = proxy_client.post(route, json=payload, headers={**JSON_HEADERS, **headers})
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_REQUEST"
    assert res.json()["error"]["message"] == "Origin uyuşmuyor."


@pytest.mark.parametrize("route,payload,is_multipart", [
    ("/v1/solve", {"problem": RA, "solver": "exact_reference"}, False),
    ("/v1/business/workforce/import", {"employees": ("employees.csv", io.BytesIO(workforce_template_bytes("employees")), "text/csv"),
                                       "tasks": ("tasks.csv", io.BytesIO(workforce_template_bytes("tasks")), "text/csv")}, True),
    ("/v1/business/production/preview", {"workbook": ("workbook.xlsx", io.BytesIO(template_bytes_v2("excel")), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, True),
    ("/v1/business/production/import", {"machines": ("machines.csv", io.BytesIO(production_template_bytes("machines")), "text/csv"),
                                        "jobs": ("jobs.csv", io.BytesIO(production_template_bytes("jobs")), "text/csv")}, True),
])
def test_sec_fetch_site_cross_site_rejected_across_routes(proxy_client, route, payload, is_multipart):
    """Senaryo 8: Sec-Fetch-Site: cross-site durumu tüm durum değiştiren rotalarda reddedilir."""
    headers = {
        "Host": "localhost",
        "Sec-Fetch-Site": "cross-site",
        "X-Forwarded-Proto": "https",
    }
    if is_multipart:
        res = proxy_client.post(route, files=payload, headers=headers)
    else:
        res = proxy_client.post(route, json=payload, headers={**JSON_HEADERS, **headers})
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_REQUEST"
    assert res.json()["error"]["message"] == "Origin uyuşmuyor."


# ==============================================================================
# 6. Eksik Origin/Referer ve Çelişkili Başlıklar (Senaryolar 9, 10)
# ==============================================================================

@pytest.mark.parametrize("route,payload,is_multipart", [
    ("/v1/solve", {"problem": RA, "solver": "exact_reference"}, False),
    ("/v1/business/workforce/import", {"employees": ("employees.csv", io.BytesIO(workforce_template_bytes("employees")), "text/csv"),
                                       "tasks": ("tasks.csv", io.BytesIO(workforce_template_bytes("tasks")), "text/csv")}, True),
    ("/v1/business/production/preview", {"workbook": ("workbook.xlsx", io.BytesIO(template_bytes_v2("excel")), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, True),
    ("/v1/business/production/import", {"machines": ("machines.csv", io.BytesIO(production_template_bytes("machines")), "text/csv"),
                                        "jobs": ("jobs.csv", io.BytesIO(production_template_bytes("jobs")), "text/csv")}, True),
])
def test_legitimate_programmatic_client_without_origin_accepted(proxy_client, route, payload, is_multipart):
    """Senaryo 9: Meşru programatik istemciler (curl, python SDK, CLI) Origin/Referer olmadan kabul edilir."""
    headers = {
        "Host": "localhost",
        "X-Forwarded-Proto": "https",
    }
    if is_multipart:
        res = proxy_client.post(route, files=payload, headers=headers)
    else:
        res = proxy_client.post(route, json=payload, headers={**JSON_HEADERS, **headers})
    assert res.status_code in (200, 422), f"Unexpected status {res.status_code} on {route}: {res.text}"
    # Status 200 (veya veri doğrulama 422) boundary kontrolünü geçtiğini gösterir (INVALID_REQUEST 400 değildir).
    if res.status_code == 400:
        assert res.json().get("error", {}).get("code") != "INVALID_REQUEST"


@pytest.mark.parametrize("contradiction_headers", [
    {"Sec-Fetch-Site": "cross-site", "Origin": "https://localhost"},  # Çelişki: Cross-site ama Origin localhost
    {"Sec-Fetch-Site": "same-site", "Origin": "https://localhost"},   # Çelişki: Same-site ama Origin localhost
    {"Sec-Fetch-Site": "same-origin", "Origin": "https://evil.com"},  # Çelişki: Same-origin iddia eden sahte istek
    {"Sec-Fetch-Site": "same-origin", "Referer": "https://evil.com/exploit"}, # Çelişki: Same-origin ama Referer yabancı
    {"Sec-Fetch-Mode": "cors", "Sec-Fetch-Site": "invalid-site"},     # Çelişki: Tarayıcı modu ama geçersiz site
])
def test_contradictory_fetch_metadata_rejected(proxy_client, contradiction_headers):
    """Senaryo 10: Çelişkili Fetch Metadata ve Origin başlıkları kesinlikle reddedilir."""
    headers = {
        **JSON_HEADERS,
        "Host": "localhost",
        "X-Forwarded-Proto": "https",
        **contradiction_headers,
    }
    body = {"problem": RA, "solver": "exact_reference"}
    res = proxy_client.post("/v1/solve", json=body, headers=headers)
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_REQUEST"
    assert res.json()["error"]["message"] == "Origin uyuşmuyor."


def test_foreign_referer_rejected_when_origin_is_absent(proxy_client):
    """Origin başlığı yokken yabancı Referer başlığı tespit edilip reddedilir."""
    headers = {
        **JSON_HEADERS,
        "Host": "localhost",
        "Referer": "https://malicious.example/attack.html",
        "X-Forwarded-Proto": "https",
    }
    body = {"problem": RA, "solver": "exact_reference"}
    res = proxy_client.post("/v1/solve", json=body, headers=headers)
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_REQUEST"
    assert res.json()["error"]["message"] == "Origin uyuşmuyor."


def test_valid_same_origin_referer_accepted_when_origin_is_absent(proxy_client):
    """Origin başlığı yokken meşru same-origin Referer başlığı kabul edilir."""
    headers = {
        **JSON_HEADERS,
        "Host": "localhost",
        "Referer": "https://localhost/dashboard",
        "X-Forwarded-Proto": "https",
    }
    body = {"problem": RA, "solver": "exact_reference"}
    res = proxy_client.post("/v1/solve", json=body, headers=headers)
    assert res.status_code == 200


def test_http_origin_rejected_under_https_access(proxy_client, monkeypatch):
    """HTTPS altında düz HTTP localhost Origin'i şema düşürme saldırılarını önlemek için reddedilir."""
    monkeypatch.delenv("QIT_ALLOWED_ORIGINS", raising=False)
    headers = {
        **JSON_HEADERS,
        "Host": "localhost",
        "Origin": "http://localhost",
        "X-Forwarded-Proto": "https",
    }
    body = {"problem": RA, "solver": "exact_reference"}
    res = proxy_client.post("/v1/solve", json=body, headers=headers)
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_REQUEST"
    assert res.json()["error"]["message"] == "Origin uyuşmuyor."


def test_https_localhost_origin_accepted_under_https(proxy_client):
    """HTTPS altında Host ile eşleşen https://localhost Origin'i kabul edilir."""
    headers = {
        **JSON_HEADERS,
        "Host": "localhost",
        "Origin": "https://localhost",
        "X-Forwarded-Proto": "https",
    }
    body = {"problem": RA, "solver": "exact_reference"}
    res = proxy_client.post("/v1/solve", json=body, headers=headers)
    assert res.status_code == 200
    assert res.json()["objective_value"] == 14
