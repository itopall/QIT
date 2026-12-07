"""K3 (#364) tasarım 3–6: alarm, günlük, sürüm/rollback dağıtım dosyaları.

Betikler geçici dizinde sahte kök (QIT_FS_ROOT) ve PATH'e konan sahte systemctl/curl/nginx/
python3/openssl/df ile koşulur; gerçek systemctl, sudo veya ağ kullanılmaz.
"""
from __future__ import annotations

import configparser
import hashlib
import http.client
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from test_k1_two_instance_ha import _free_port, _main_conf, nginx_bin, short_tmp  # noqa: F401 (fixture'lar)

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "deploy/pilot"
ALERT = PILOT / "qit-alert.sh"
HEALTHCHECK = PILOT / "qit-healthcheck.sh"
RELEASE = PILOT / "qit-release.sh"
SCRIPTS = [ALERT, HEALTHCHECK, RELEASE]
BASH = shutil.which("bash") or "/bin/bash"

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="betikler Linux/GNU araçları ister")


def _unit(rel: str) -> configparser.ConfigParser:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    parser.read(PILOT / rel, encoding="utf-8")
    return parser


def _nginx_quoted_statements(text: str) -> list[tuple[tuple[str, ...], str]]:
    """_nginx_statements gibi, ama tırnak içindeki { } ; # karakterlerini yapı saymaz (JSON log_format)."""
    out, stack, buf, quote, comment = [], [], "", "", False
    for ch in text:
        if comment:
            comment = ch != "\n"
            if not comment:
                buf += ch
            continue
        if quote:
            buf += ch
            quote = "" if ch == quote else quote
        elif ch in "'\"":
            quote = ch
            buf += ch
        elif ch == "#":
            comment = True
        elif ch == "{":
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
    assert not stack and not quote
    return out


def _write_exec(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)
    return path


def _run(cmd: list[str], env: dict[str, str], timeout: float = 60) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout)


def _base_env(fake_bin: Path) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("QIT_", "PYTHON"))}
    env["PATH"] = f"{fake_bin}:/usr/bin:/bin"
    env["LC_ALL"] = "C.UTF-8"
    return env


# ==============================================================================
# 1. Statik denetimler: sözdizimi, birimler, nginx, günlük yapılandırması
# ==============================================================================

@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_scripts_pass_bash_syntax_check_and_are_executable(script):
    result = subprocess.run([BASH, "-n", str(script)], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert os.access(script, os.X_OK)
    assert script.read_text(encoding="utf-8").startswith("#!/bin/bash\n")


def test_pilot_unit_alerts_on_failure_and_keeps_crash_loop_limit():
    unit = _unit("qit-pilot@.service")["Unit"]
    assert unit["OnFailure"] == "qit-alert@%n.service"
    assert unit["StartLimitIntervalSec"] == "300"
    assert unit["StartLimitBurst"] == "5"


def test_pilot_unit_runs_resolved_release_from_current_link():
    service = _unit("qit-pilot@.service")["Service"]
    exec_start = service["ExecStart"]
    assert exec_start.startswith("/bin/sh -c '")
    assert "readlink -e /opt/qit/current" in exec_start
    assert '"$$release/.venv/bin/python" -m qit_solver web --uds /run/qit/%i/qit.sock --uds-perms 0660' in exec_start
    assert "/opt/qit/.venv" not in exec_start


def test_pilot_unit_exec_start_resolves_link_at_start(tmp_path):
    """ExecStart'taki kabuk komutu: bağlantı çözülür, süreç çözülmüş sürümün python'u ve dizininde çalışır."""
    exec_start = _unit("qit-pilot@.service")["Service"]["ExecStart"]
    script = re.fullmatch(r"/bin/sh -c '(.*)'", exec_start).group(1)
    base = tmp_path / "opt/qit"
    release = base / "releases/20261205T000000Z-0123456789ab"
    (release / ".venv/bin").mkdir(parents=True)
    _write_exec(release / ".venv/bin/python", '#!/bin/sh\necho "exe=$0"\necho "cwd=$(pwd)"\necho "args=$*"\n')
    (base / "current").symlink_to("releases/20261205T000000Z-0123456789ab")
    # systemd'nin yaptığı açılımlar: $$ -> $, %i -> örnek adı.
    command = script.replace("$$", "$").replace("%i", "a").replace("/opt/qit/current", str(base / "current"))
    result = subprocess.run(["/bin/sh", "-c", command], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert f"exe={release}/.venv/bin/python" in result.stdout
    assert f"cwd={release}" in result.stdout
    assert "args=-m qit_solver web --uds /run/qit/a/qit.sock --uds-perms 0660" in result.stdout
    # Bağlantı yoksa başlatma başarısız olur (yanlış sürümle sessizce açılmaz).
    (base / "current").unlink()
    assert subprocess.run(["/bin/sh", "-c", command], capture_output=True, timeout=30).returncode != 0


def test_alert_unit_is_unprivileged_oneshot_reading_optional_channel_file():
    parser = _unit("qit-alert@.service")
    service = parser["Service"]
    assert service["Type"] == "oneshot"
    assert service["DynamicUser"] == "yes"
    assert service["EnvironmentFile"] == "-/etc/qit/alert.env"
    assert service["ExecStart"].startswith("/usr/local/lib/qit/qit-alert.sh critical %i ")
    # Alarm biriminin kendisi OnFailure tetiklemez (döngü olmaz).
    assert "OnFailure" not in parser["Unit"]


def test_healthcheck_timer_runs_every_minute_with_least_privilege():
    timer = _unit("qit-healthcheck.timer")
    assert timer["Timer"]["OnUnitActiveSec"] == "1min"
    assert timer["Timer"]["Unit"] == "qit-healthcheck.service"
    assert timer["Install"]["WantedBy"] == "timers.target"
    text = (PILOT / "qit-healthcheck.service").read_text(encoding="utf-8")
    parser = _unit("qit-healthcheck.service")
    service = parser["Service"]
    assert parser["Unit"]["OnFailure"] == "qit-alert@%n.service"
    assert service["Type"] == "oneshot"
    assert service["DynamicUser"] == "yes"
    assert service["SupplementaryGroups"] == "www-data adm"
    assert service["StateDirectory"] == "qit-healthcheck"
    assert service["ExecStart"] == "/usr/local/lib/qit/qit-healthcheck.sh"
    assert "EnvironmentFile=-/etc/qit/alert.env" in text
    assert "EnvironmentFile=-/etc/qit/healthcheck.env" in text


@pytest.mark.skipif(not shutil.which("systemd-analyze"), reason="systemd-analyze yok")
def test_units_pass_systemd_analyze_verify(tmp_path):
    """Birimler geçici kopyalarla doğrulanır; betik yolları kopyalara çevrilir, kullanıcı adı denetlenmez."""
    lib = tmp_path / "lib"
    lib.mkdir()
    for script in (ALERT, HEALTHCHECK):
        shutil.copy2(script, lib / script.name)
    units = tmp_path / "units"
    units.mkdir()
    names = ["qit-pilot@.service", "qit-alert@.service", "qit-healthcheck.service", "qit-healthcheck.timer"]
    for name in names:
        text = (PILOT / name).read_text(encoding="utf-8").replace("/usr/local/lib/qit/", f"{lib}/")
        (units / name).write_text(text, encoding="utf-8")
    targets = [str(units / "qit-pilot@a.service"), str(units / "qit-alert@qit-pilot@a.service.service"),
               str(units / "qit-healthcheck.service"), str(units / "qit-healthcheck.timer")]
    os.symlink(units / "qit-pilot@.service", units / "qit-pilot@a.service")
    os.symlink(units / "qit-alert@.service", units / "qit-alert@qit-pilot@a.service.service")
    env = dict(os.environ, SYSTEMD_UNIT_PATH=f"{units}:")
    result = subprocess.run(["systemd-analyze", "verify", "--man=no", *targets],
                            capture_output=True, text=True, timeout=60, env=env)
    # Bu makinede olmayan User=qit / www-data gibi ortam farkları hata değildir; birim sözdizimi hatası hatadır.
    problems = [line for line in result.stderr.splitlines()
                if str(units) in line and not re.search(r"(No such file or directory|Failed to resolve|user|group)",
                                                         line, re.I)]
    assert not problems, result.stderr


def test_nginx_defines_k4_json_log_format_and_optional_include():
    text = (PILOT / "nginx-qit-pilot.conf").read_text(encoding="utf-8")
    statements = _nginx_quoted_statements(text)
    formats = [s for ctx, s in statements if ctx == () and s.startswith("log_format qit_k4 ")]
    assert len(formats) == 1
    assert "escape=json" in formats[0]
    for variable in ("$time_iso8601", "$remote_addr", "$remote_user", "$status", "$request_time", "$upstream_response_time",
                     "$upstream_status", "$request_uri", "$request_id"):
        assert variable in formats[0]
    includes = [(ctx, s) for ctx, s in statements if s.startswith("include ")]
    assert includes == [(("server",), "include /etc/nginx/snippets/qit-pilot-k4-log*.conf")]
    # qit_pilot varsayılan günlüğü olduğu gibi kalır; K4 günlüğü parçayla açılır.
    assert [s for ctx, s in statements if s.startswith("access_log")] == [
        "access_log /var/log/nginx/qit/qit_pilot_access.log qit_pilot"]
    snippet = _nginx_quoted_statements((PILOT / "nginx-qit-k4-log.conf").read_text(encoding="utf-8"))
    assert snippet == [((), "access_log /var/log/nginx/qit/qit_k4_access.log qit_k4")]


def test_logrotate_covers_k4_log_and_keeps_30_days():
    body = "\n".join(line.split("#", 1)[0].strip()
                     for line in (PILOT / "logrotate-qit-nginx").read_text(encoding="utf-8").splitlines())
    assert "/var/log/nginx/qit/*.log {" in body
    assert "qit_k4_access.log".endswith(".log")
    for directive in ("rotate 30", "maxage 30", "create 0640 www-data adm"):
        assert re.search(rf"^{directive}$", body, re.M)


def test_nginx_template_with_k4_snippet_passes_syntax_check(nginx_bin, short_tmp):
    if not shutil.which("openssl"):
        pytest.skip("openssl kurulu değil")
    d = short_tmp
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-subj", "/CN=pilot.example.internal", "-keyout", str(d / "k.key"), "-out", str(d / "c.crt")],
                   check=True, capture_output=True, timeout=60)
    snippets = d / "snippets"
    snippets.mkdir()
    snippet = (PILOT / "nginx-qit-k4-log.conf").read_text(encoding="utf-8").replace("/var/log/nginx/qit/", f"{d}/")
    (snippets / "qit-pilot-k4-log.conf").write_text(snippet, encoding="utf-8")
    text = (PILOT / "nginx-qit-pilot.conf").read_text(encoding="utf-8")
    text = text.replace("/etc/ssl/certs/qit-pilot.crt", str(d / "c.crt"))
    text = text.replace("/etc/ssl/private/qit-pilot.key", str(d / "k.key"))
    text = text.replace("/var/log/nginx/qit/", f"{d}/")
    text = text.replace("/etc/nginx/snippets/", f"{snippets}/")
    # #409: şablon yalnız WireGuard tünel adresini dinler; test makinesinde o adres yok, geri döngüye çevrilir.
    text = text.replace("listen 10.80.0.1:80;", f"listen 127.0.0.1:{_free_port()};")
    text = text.replace("listen 10.80.0.1:443 ssl http2;", f"listen 127.0.0.1:{_free_port()} ssl http2;")
    assert "10.80.0.1:" not in text
    (d / "site.conf").write_text(text, encoding="utf-8")
    conf = _main_conf(d, f"include {d}/site.conf;")
    result = subprocess.run([nginx_bin, "-t", "-p", str(d), "-c", str(conf)], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr


def test_k4_log_format_writes_parseable_json_that_separates_nginx_429(nginx_bin, short_tmp):
    """Gerçek nginx: qit_k4 satırları JSON'dur; nginx'in kendi 429'unda upstream_status boştur (K4 S3)."""
    d = short_tmp
    text = (PILOT / "nginx-qit-pilot.conf").read_text(encoding="utf-8")
    fmt = next(s for ctx, s in _nginx_quoted_statements(text) if s.startswith("log_format qit_k4 "))
    port = _free_port()
    body = (f"{fmt};\n  server {{ listen 127.0.0.1:{port}; access_log {d}/k4.log qit_k4;\n"
            '    location / { return 429; } }')
    conf = _main_conf(d, body)
    proc = subprocess.Popen([nginx_bin, "-p", str(d), "-c", str(conf), "-g", "daemon off;"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for _ in range(50):
            try:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request("GET", '/v1/x?q="a"', headers={"Authorization": "Basic dTpw"})
                status = conn.getresponse().status
                conn.close()
                break
            except OSError:
                time.sleep(0.1)
        else:
            pytest.fail("nginx açılmadı")
        assert status == 429
    finally:
        proc.send_signal(signal.SIGQUIT)
        proc.wait(timeout=10)
    lines = (d / "k4.log").read_text(encoding="utf-8").splitlines()
    record = json.loads(lines[-1])
    assert set(record) == {"time", "remote_addr", "remote_user", "status", "request_time", "upstream_response_time",
                           "upstream_status", "request_uri", "request_id"}
    assert record["status"] == 429
    assert record["upstream_status"] in ("", "-")
    assert isinstance(record["request_time"], (int, float))
    assert record["remote_user"] == "u"
    assert len(record["request_id"]) == 32


def test_journald_dropin_is_persistent_with_explicit_retention():
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    parser.read(PILOT / "journald-qit.conf", encoding="utf-8")
    journal = parser["Journal"]
    assert journal["Storage"] == "persistent"
    assert journal["MaxRetentionSec"] == "30day"
    assert journal["SystemMaxUse"] and journal["SystemKeepFree"]
    # Saklama süresi sahip kararıdır (7 Aralık 2026, #364 soru 2); disk tavanı değerleri öneridir.
    assert "Sahip kararı: 30 gün" in (PILOT / "journald-qit.conf").read_text(encoding="utf-8")


def test_central_forwarding_examples_are_tls_and_off_by_default():
    rsyslog = (PILOT / "rsyslog-qit-forward.conf.example").read_text(encoding="utf-8")
    assert 'StreamDriverMode="1"' in rsyslog and 'DefaultNetstreamDriver="gtls"' in rsyslog
    assert 'StreamDriverAuthMode="x509/name"' in rsyslog
    assert 'queue.saveOnShutdown="on"' in rsyslog and 'action.resumeRetryCount="-1"' in rsyslog
    upload = (PILOT / "journal-upload-qit.conf.example").read_text(encoding="utf-8")
    assert re.search(r"^URL=https://", upload, re.M)
    assert re.search(r"^TrustedCertificateFile=", upload, re.M)
    for text in (rsyslog, upload):
        assert "VARSAYILAN KAPALI" in text
    # Kılavuz bu örnekleri varsayılan kurulum adımlarına koymaz.
    guide = (PILOT / "PILOT_OPERATIONS_GUIDE.md").read_text(encoding="utf-8")
    assert "/etc/rsyslog.d/60-qit-forward.conf" not in guide.split("## 8.")[0]


def test_alert_env_example_selects_mail_channel_and_leaves_secrets_empty():
    # Sahip kararı 7 Aralık 2026 (#364): alarm kanalı e-posta; webhook seçilmedi.
    text = (PILOT / "alert.env.example").read_text(encoding="utf-8")
    assert re.search(r"^QIT_ALERT_COMMAND=/usr/local/lib/qit/qit-alert-mail\.sh$", text, re.M)
    for empty in ("QIT_ALERT_WEBHOOK_URL", "QIT_ALERT_MAIL_TO", "QIT_SMTP_PASSWORD"):
        assert re.search(rf"^{empty}=$", text, re.M), empty


# ==============================================================================
# 2. qit-alert.sh
# ==============================================================================

@pytest.fixture
def fake_bin(tmp_path):
    path = tmp_path / "bin"
    path.mkdir()
    return path


def test_alert_without_channel_writes_only_journal(fake_bin):
    result = _run([str(ALERT), "critical", "qit-pilot@a.service", "birim failed"], _base_env(fake_bin))
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("<2>QIT ALARM [critical] ")
    assert "qit-pilot@a.service: birim failed" in result.stdout


@pytest.mark.parametrize("args", [["fatal", "k", "m"], ["warning", "bad key;rm", "m"], []])
def test_alert_rejects_bad_usage(fake_bin, args):
    assert _run([str(ALERT), *args], _base_env(fake_bin)).returncode == 2


def test_alert_command_channel_gets_args_and_message_on_stdin(fake_bin, tmp_path):
    out = tmp_path / "cmd.out"
    command = _write_exec(fake_bin / "notify", f'#!/bin/sh\necho "args=$*" > {out}\ncat >> {out}\n')
    env = _base_env(fake_bin) | {"QIT_ALERT_COMMAND": str(command)}
    result = _run([str(ALERT), "warning", "health.a", "satır\x01bir; $(id)"], env)
    assert result.returncode == 0, result.stderr
    text = out.read_text(encoding="utf-8")
    assert text.splitlines()[0] == "args=warning health.a"
    assert text.splitlines()[1] == "satırbir; $(id)"  # denetim karakteri silindi, kabukla yorumlanmadı


def test_alert_relative_command_or_http_webhook_is_refused_but_journaled(fake_bin):
    for extra in ({"QIT_ALERT_COMMAND": "notify"}, {"QIT_ALERT_WEBHOOK_URL": "http://hook.example.internal/x"}):
        result = _run([str(ALERT), "info", "k", "m"], _base_env(fake_bin) | extra)
        assert result.returncode == 1
        assert "<6>QIT ALARM [info]" in result.stdout


def test_alert_webhook_posts_escaped_json(fake_bin, tmp_path):
    captured = tmp_path / "curl.json"
    _write_exec(fake_bin / "curl", f'#!/bin/sh\necho "$@" > {tmp_path}/curl.args\ncat > {captured}\n')
    env = _base_env(fake_bin) | {"QIT_ALERT_WEBHOOK_URL": "https://hook.example.internal/x"}
    result = _run([str(ALERT), "critical", "oom.a", 'oom "tırnak" \\ ters'], env)
    assert result.returncode == 0, result.stderr
    payload = json.loads(captured.read_text(encoding="utf-8"))
    assert payload["source"] == "qit" and payload["severity"] == "critical" and payload["key"] == "oom.a"
    assert payload["message"] == 'oom "tırnak" \\ ters'
    assert "--proto =https" in (tmp_path / "curl.args").read_text(encoding="utf-8")


def test_alert_reports_failed_channel(fake_bin):
    _write_exec(fake_bin / "curl", "#!/bin/sh\nexit 22\n")
    env = _base_env(fake_bin) | {"QIT_ALERT_WEBHOOK_URL": "https://hook.example.internal/x"}
    assert _run([str(ALERT), "critical", "k", "m"], env).returncode == 1


# ==============================================================================
# 3. qit-healthcheck.sh
# ==============================================================================

FAKE_CURL = r"""#!/usr/bin/python3 -I
import os, sys
args = sys.argv[1:]
sock = args[args.index("--unix-socket") + 1]
url = args[-1]
inst = os.path.basename(os.path.dirname(sock))
route = url.rsplit("/", 1)[-1]
state = os.environ["FAKE_DIR"]
try:
    with open(os.path.join(state, f"{route}_{inst}"), encoding="utf-8") as f:
        code, _, body = f.read().partition("\n")
except FileNotFoundError:
    sys.exit(7)  # bağlantı kurulamadı
if "-o" in args:
    sys.stdout.write(code)
else:
    sys.stdout.write(body + "\n" + code)
"""

FAKE_SYSTEMCTL = r"""#!/usr/bin/python3 -I
import os, sys
state = os.environ["FAKE_DIR"]
args = sys.argv[1:]
with open(os.path.join(state, "systemctl.log"), "a", encoding="utf-8") as log:
    log.write(" ".join(args) + "\n")
if args[0] == "show":
    unit = args[-1]
    inst = unit.split("@", 1)[1].split(".", 1)[0]
    def read(name, default):
        try:
            with open(os.path.join(state, f"{name}_{inst}"), encoding="utf-8") as f:
                return f.read().strip()
        except FileNotFoundError:
            return default
    print(f"ActiveState={read('active', 'active')}")
    print(f"NRestarts={read('nrestarts', '0')}")
    print(f"ControlGroup=/system.slice/system-qit\\x2dpilot.slice/{unit}")
elif args[0] == "is-active":
    sys.exit(0 if not os.path.exists(os.path.join(state, "nginx_down")) else 3)
else:
    code = os.path.join(state, f"exit_{args[0]}_{args[-1]}")
    sys.exit(int(open(code).read()) if os.path.exists(code) else 0)
"""

RECORDER = """#!/bin/sh
printf '%s|%s|%s\\n' "$1" "$2" "$3" >> "$FAKE_DIR/alerts"
exit "$(cat "$FAKE_DIR/alert_exit" 2>/dev/null || echo 0)"
"""

READY = '{"status":"%s","saturated":%s,"checks":{"solver_config":true,"solver_spawn":true,"memory":true,"disk":true}}'


class Health:
    """Sahte sunucu durumu + healthcheck çalıştırıcısı."""

    def __init__(self, tmp_path: Path, fake_bin: Path):
        self.root = tmp_path / "root"
        self.fake = tmp_path / "fake"
        self.fake.mkdir()
        self.state = tmp_path / "state"
        _write_exec(fake_bin / "curl", FAKE_CURL)
        _write_exec(fake_bin / "systemctl", FAKE_SYSTEMCTL)
        _write_exec(fake_bin / "openssl", '#!/bin/sh\nexit "$(cat "$FAKE_DIR/openssl_exit" 2>/dev/null || echo 0)"\n')
        recorder = _write_exec(tmp_path / "recorder.sh", RECORDER)
        self.log = self.root / "var/log/nginx/qit/qit_pilot_access.log"
        self.log.parent.mkdir(parents=True)
        self.log.write_text("", encoding="utf-8")
        self.cert = self.root / "etc/ssl/certs/qit-pilot.crt"
        self.cert.parent.mkdir(parents=True)
        self.cert.write_text("PEM\n", encoding="utf-8")
        self.env = _base_env(fake_bin) | {
            "FAKE_DIR": str(self.fake), "QIT_FS_ROOT": str(self.root), "QIT_HC_STATE_DIR": str(self.state),
            "QIT_ALERT_SCRIPT": str(recorder), "QIT_HC_DISK_PATHS": str(tmp_path),
        }
        for inst in ("a", "b"):
            self.set_http(inst, health=200, ready=200, status="ready")
            self.cgroup(inst, current=100, maximum=1000, oom=0)

    def set_http(self, inst, health=200, ready=200, status="ready", saturated=False):
        for route, code, body in (("health", health, '{"status":"ok"}'),
                                  ("ready", ready, READY % (status, str(saturated).lower()))):
            path = self.fake / f"{route}_{inst}"
            if code is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(f"{code}\n{body}", encoding="utf-8")

    def cgroup(self, inst, current=None, maximum=None, oom=None):
        d = self.root / f"sys/fs/cgroup/system.slice/system-qit\\x2dpilot.slice/qit-pilot@{inst}.service"
        d.mkdir(parents=True, exist_ok=True)
        if current is not None:
            (d / "memory.current").write_text(f"{current}\n")
        if maximum is not None:
            (d / "memory.max").write_text(f"{maximum}\n")
        if oom is not None:
            (d / "memory.events").write_text(f"low 0\nhigh 0\nmax 3\noom 1\noom_kill {oom}\n")

    def fake_file(self, name, value):
        (self.fake / name).write_text(str(value), encoding="utf-8")

    def run(self, **extra) -> tuple[subprocess.CompletedProcess, list[tuple[str, str, str]]]:
        alerts = self.fake / "alerts"
        alerts.unlink(missing_ok=True)
        result = _run([str(HEALTHCHECK)], self.env | extra)
        lines = alerts.read_text(encoding="utf-8").splitlines() if alerts.exists() else []
        return result, [tuple(line.split("|", 2)) for line in lines]


@pytest.fixture
def health(tmp_path, fake_bin):
    return Health(tmp_path, fake_bin)


def _keys(alerts):
    return [(sev, key) for sev, key, _ in alerts]


def test_healthcheck_all_healthy_raises_nothing_and_covers_both_instances(health):
    result, alerts = health.run()
    assert result.returncode == 0, result.stderr
    assert alerts == []
    calls = (health.fake / "systemctl.log").read_text(encoding="utf-8")
    assert "qit-pilot@a.service" in calls and "qit-pilot@b.service" in calls
    state = (health.state / "state").read_text(encoding="utf-8")
    assert "nrestarts.a=0" in state and "nrestarts.b=0" in state


def test_healthcheck_three_consecutive_health_failures_alert_once_then_recover(health):
    health.set_http("b", health=None)  # soket yok
    assert health.run()[1] == []
    assert _keys(health.run()[1]) == [("warning", "ha.partial")]  # 2 dakikadır 1/2 örnek (#364 HA)
    _, alerts = health.run()
    assert _keys(alerts) == [("critical", "health.b")]
    assert "3 ardışık" in alerts[0][2]
    assert health.run()[1] == []  # alarm her dakika yinelenmez
    health.set_http("b", health=200)
    assert _keys(health.run()[1]) == [("info", "health.b"), ("info", "ha.partial")]


def test_healthcheck_hung_instance_timeout_counts_as_failure(health):
    health.set_http("a", health="000")  # askıdaki örnek (kill -STOP): curl zaman aşımı, http_code=000
    assert health.run(QIT_HC_HEALTH_FAILS="2")[1] == []
    _, alerts = health.run(QIT_HC_HEALTH_FAILS="2")
    assert _keys(alerts) == [("critical", "health.a"), ("warning", "ha.partial")]
    assert "son kod 000" in alerts[0][2]


def test_healthcheck_restart_and_oom_kill_increase_alert_per_increase(health):
    health.run()
    health.fake_file("nrestarts_a", 1)
    health.cgroup("b", oom=2)
    _, alerts = health.run()
    assert sorted(_keys(alerts)) == [("critical", "oom.b"), ("warning", "restart.a")]
    assert "NRestarts 0 -> 1" in dict(((k, m) for _, k, m in alerts))["restart.a"]
    assert health.run()[1] == []  # artış yoksa yeni alarm yok


def test_healthcheck_failed_unit_and_inactive_nginx_are_critical(health):
    health.fake_file("active_a", "failed")
    health.fake_file("nginx_down", 1)
    _, alerts = health.run()
    assert sorted(_keys(alerts)) == [("critical", "nginx"), ("critical", "unit.a")]


def test_healthcheck_memory_ready_degraded_and_saturation(health):
    health.cgroup("a", current=850, maximum=1000)
    health.set_http("b", ready=503, status="not_ready")
    _, alerts = health.run(QIT_HC_SATURATED_MINUTES="2")
    assert sorted(_keys(alerts)) == [("critical", "ready.b"), ("warning", "memory.a")]
    health.set_http("b", ready=200, status="degraded", saturated=True)
    _, alerts = health.run(QIT_HC_SATURATED_MINUTES="2")
    assert sorted(_keys(alerts)) == [("info", "ready.b"), ("warning", "degraded.b")]
    _, alerts = health.run(QIT_HC_SATURATED_MINUTES="2")
    assert _keys(alerts) == [("warning", "saturated.b")]


def test_healthcheck_unlimited_memory_max_is_not_an_alarm(health):
    (health.root / "sys/fs/cgroup/system.slice/system-qit\\x2dpilot.slice/qit-pilot@a.service/memory.max").write_text(
        "max\n")
    assert health.run()[1] == []


def _log_line(status: int, user: str = "u1") -> str:
    return (f'10.0.0.1 - {user} [05/Dec/2026:22:00:00 +0300] "POST /v1/solve HTTP/2.0" {status} 12 '
            f'"-" "curl/8" rt=0.010 us={status} rid=abc\n')


def test_healthcheck_counts_new_5xx_and_401_lines_since_last_run(health):
    health.run()
    with health.log.open("a", encoding="utf-8") as f:
        f.write("".join(_log_line(502) for _ in range(5)))
        f.write("".join(_log_line(401, "-") for _ in range(20)))
        f.write("".join(_log_line(200) for _ in range(50)))
    _, alerts = health.run()
    assert sorted(_keys(alerts)) == [("warning", "http_401"), ("warning", "http_5xx")]
    assert "5 adet 5xx" in dict((k, m) for _, k, m in alerts)["http_5xx"]
    # Yeni satır yok: eski satırlar yeniden sayılmaz, alarm düzelir.
    _, alerts = health.run()
    assert sorted(_keys(alerts)) == [("info", "http_401"), ("info", "http_5xx")]


def test_healthcheck_first_run_does_not_count_existing_log_history(health):
    health.log.write_text("".join(_log_line(502) for _ in range(50)), encoding="utf-8")
    assert health.run()[1] == []  # durum yok: geçmiş satırlar sayılmaz
    with health.log.open("a", encoding="utf-8") as f:
        f.write("".join(_log_line(502) for _ in range(5)))
    assert _keys(health.run()[1]) == [("warning", "http_5xx")]


def test_healthcheck_rotated_log_is_read_from_start(health):
    health.log.write_text("".join(_log_line(200) for _ in range(100)), encoding="utf-8")
    health.run()
    health.log.unlink()
    health.log.write_text("".join(_log_line(503) for _ in range(6)), encoding="utf-8")
    _, alerts = health.run()
    assert _keys(alerts) == [("warning", "http_5xx")]


def test_healthcheck_disk_and_certificate(health, fake_bin):
    _write_exec(fake_bin / "df", "#!/bin/sh\necho 'Filesystem 1024-blocks Used Available Capacity Mounted on'\n"
                                 "echo '/dev/x 100 95 5 95% /'\n")
    health.fake_file("openssl_exit", 1)
    _, alerts = health.run()
    assert sorted(_keys(alerts)) == [("warning", "cert"), ("warning", f"disk.{str(health.root.parent).replace('/', '_')}")]
    health.cert.unlink()
    (health.fake / "openssl_exit").unlink()
    assert health.run()[1] == []  # cert alarmı zaten açık; okunamaz olması yeni ileti üretmez


def test_healthcheck_fails_when_alert_cannot_be_delivered(health):
    health.fake_file("active_a", "failed")
    health.fake_file("alert_exit", 1)
    result, alerts = health.run()
    assert alerts and result.returncode == 1


def test_healthcheck_rejects_non_numeric_threshold(health):
    assert health.run(QIT_HC_MEMORY_PCT="80;id")[0].returncode == 2


def _wg_flags(health, value):
    d = health.root / "sys/class/net/wg0"
    d.mkdir(parents=True, exist_ok=True)
    (d / "flags").write_text(f"{value}\n", encoding="utf-8")


def test_healthcheck_wireguard_missing_or_down_is_critical_then_recovers(health):
    """#409: QIT_HC_WG_INTERFACE tanımlıysa arayüz yok/kapalı critical; açılınca düzeldi bilgisi."""
    _, alerts = health.run(QIT_HC_WG_INTERFACE="wg0")
    assert _keys(alerts) == [("critical", "wireguard")] and "yok" in alerts[0][2]
    _wg_flags(health, "0x1090")  # IFF_UP biti yok
    assert health.run(QIT_HC_WG_INTERFACE="wg0")[1] == []  # alarm zaten açık; yinelenmez
    _wg_flags(health, "0x91")
    result, alerts = health.run(QIT_HC_WG_INTERFACE="wg0")
    assert result.returncode == 0 and _keys(alerts) == [("info", "wireguard")]
    _wg_flags(health, "0x90")
    _, alerts = health.run(QIT_HC_WG_INTERFACE="wg0")
    assert _keys(alerts) == [("critical", "wireguard")] and "kapalı" in alerts[0][2]


def test_healthcheck_wireguard_unset_is_not_checked_and_bad_name_rejected(health):
    assert health.run()[1] == []  # varsayılan boş: localhost profili ve mevcut kurulumlar etkilenmez
    assert health.run(QIT_HC_WG_INTERFACE="wg0;id")[0].returncode == 2
    assert health.run(QIT_HC_WG_INTERFACE="../../etc")[0].returncode == 2


# ==============================================================================
# 4. qit-release.sh
# ==============================================================================

FAKE_PYTHON3 = r"""#!/bin/sh
# Sahte "python3 -m venv DIR": DIR/bin/python sahte yorumlayıcısını oluşturur.
[ "$1" = "-m" ] && [ "$2" = "venv" ] || exit 9
mkdir -p "$3/bin"
cat > "$3/bin/python" <<'EOF'
#!/bin/sh
echo "$*" >> "$FAKE_DIR/python.log"
case "$*" in
  "-m pip install"*) exit "$(cat "$FAKE_DIR/pip_exit" 2>/dev/null || echo 0)" ;;
  "-m pip freeze"*) printf 'ortools==9.10.4067\nfastapi==0.115.0\n' ;;
  "-m compileall"*) exit 0 ;;
  "-m qit_solver --version") echo "qit-solver 0.1.0" ;;
  "-c "*) echo "3.10.12" ;;
  *) exit 8 ;;
esac
EOF
chmod 755 "$3/bin/python"
"""

FAKE_NGINX = '#!/bin/sh\necho "nginx $*" >> "$FAKE_DIR/systemctl.log"\nexit "$(cat "$FAKE_DIR/nginx_exit" 2>/dev/null || echo 0)"\n'

SHA_N = "1" * 40
SHA_N1 = "2" * 40


class Releases:
    def __init__(self, tmp_path: Path, fake_bin: Path):
        self.root = tmp_path / "root"
        self.fake = tmp_path / "fake"
        self.fake.mkdir()
        _write_exec(fake_bin / "python3", FAKE_PYTHON3)
        _write_exec(fake_bin / "systemctl", FAKE_SYSTEMCTL)
        _write_exec(fake_bin / "curl", FAKE_CURL)
        _write_exec(fake_bin / "nginx", FAKE_NGINX)
        self.env = _base_env(fake_bin) | {"FAKE_DIR": str(self.fake), "QIT_FS_ROOT": str(self.root),
                                          "QIT_READY_TIMEOUT": "2"}
        self.src = tmp_path / "src"
        (self.src / "qit_solver").mkdir(parents=True)
        (self.src / "qit_solver/__init__.py").write_text("__version__ = '0.1.0'\n")
        (self.src / "requirements.lock").write_text("ortools>=9\n")
        (self.src / ".venv").mkdir()
        (self.src / ".venv/junk").write_text("x")
        for inst in ("a", "b"):
            self.ready(inst, 200)
        # Örnek yapılandırma dosyaları (sahte /etc).
        for rel, text in (("etc/qit/pilot.env", "QIT_IDENTITY_MODE=proxy\n"),
                          ("etc/nginx/sites-available/qit-pilot.conf", "server {}\n"),
                          ("etc/systemd/system/qit-pilot@.service", "[Unit]\n"),
                          ("etc/systemd/system/qit-pilot@.service.d/k4.conf", "[Service]\nMemoryMax=1G\n"),
                          ("etc/nginx/qit_pilot.htpasswd", "u:$2y$10$hash\n")):
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

    def ready(self, inst, code):
        (self.fake / f"ready_{inst}").write_text(f"{code}\n" + READY % ("ready", "false"))

    def run(self, *args, **extra) -> subprocess.CompletedProcess:
        (self.fake / "systemctl.log").unlink(missing_ok=True)
        return _run([str(RELEASE), *args], self.env | extra)

    def calls(self) -> list[str]:
        path = self.fake / "systemctl.log"
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    def install(self, sha=SHA_N) -> str:
        result = self.run("install", "--source", str(self.src), "--sha", sha)
        assert result.returncode == 0, result.stderr + result.stdout
        return re.search(r"kuruldu: (\S+)", result.stdout).group(1)

    def link(self, name) -> str:
        return os.readlink(self.root / "opt/qit" / name)


@pytest.fixture
def rel(tmp_path, fake_bin):
    return Releases(tmp_path, fake_bin)


def _release_file(path: Path) -> dict[str, str]:
    return dict(line.split("=", 1) for line in path.read_text(encoding="utf-8").splitlines())


def test_release_install_creates_versioned_dir_with_release_record(rel):
    rid = rel.install()
    assert re.fullmatch(r"\d{8}T\d{6}Z-111111111111", rid)
    d = rel.root / "opt/qit/releases" / rid
    info = _release_file(d / "RELEASE")
    assert info["git_sha"] == SHA_N
    assert info["sha_verified"] == "no"  # kaynakta .git yok
    assert info["pip_freeze_sha256"] == hashlib.sha256((d / "pip-freeze.txt").read_bytes()).hexdigest()
    assert info["requirements_sha256"] == hashlib.sha256(b"ortools>=9\n").hexdigest()
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", info["installed_at"])
    assert (d / "qit_solver/__init__.py").is_file()
    assert not (d / ".venv/junk").exists()  # kaynağın venv'i kopyalanmaz; sürüm kendi venv'ini kurar
    assert (d / ".venv/bin/python").is_file()
    assert not (rel.root / "opt/qit/current").exists()  # kurulum etkinleştirmez
    assert rel.calls() == []
    assert not (rel.root / "opt/qit/.qit-release.lock").exists()


def test_release_install_verifies_git_head_and_cleanliness(rel):
    if not shutil.which("git"):
        pytest.skip("git yok")
    git = ["git", "-C", str(rel.src), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
           "-c", "commit.gpgsign=false"]
    subprocess.run([*git, "init", "-q"], check=True)
    (rel.src / ".gitignore").write_text(".venv/\n")
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "x"], check=True)
    head = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    wrong = rel.run("install", "--source", str(rel.src), "--sha", SHA_N)
    assert wrong.returncode != 0 and "eşleşmiyor" in wrong.stderr
    assert not (rel.root / "opt/qit/releases").exists()
    # İzlenmeyen dosya "temiz" denetimini geçer ama sürüme GİRMEMELİ (içerik = commit).
    (rel.src / "qit_solver/untracked_patch.py").write_text("EVIL = 1\n")
    rid = rel.install(head)
    assert _release_file(rel.root / "opt/qit/releases" / rid / "RELEASE")["sha_verified"] == "yes"
    assert not (rel.root / "opt/qit/releases" / rid / ".git").exists()
    assert not (rel.root / "opt/qit/releases" / rid / "qit_solver/untracked_patch.py").exists()
    assert (rel.root / "opt/qit/releases" / rid / "qit_solver/__init__.py").is_file()
    (rel.src / "requirements.lock").write_text("changed\n")
    dirty = rel.run("install", "--source", str(rel.src), "--sha", head)
    assert dirty.returncode != 0 and "commit edilmemiş" in dirty.stderr


@pytest.mark.parametrize("args,needle", [
    (["--sha", "abc"], "--sha"),
    (["--sha", SHA_N, "--requirements", "../x.txt"], "göreli"),
    (["--sha", SHA_N, "--requirements", "missing.txt"], "bağımlılık dosyası yok"),
])
def test_release_install_rejects_bad_input(rel, args, needle):
    result = rel.run("install", "--source", str(rel.src), *args)
    assert result.returncode != 0 and needle in result.stderr


def test_release_install_failure_removes_partial_dir_and_lock(rel):
    (rel.fake / "pip_exit").write_text("1")
    result = rel.run("install", "--source", str(rel.src), "--sha", SHA_N)
    assert result.returncode != 0
    assert list((rel.root / "opt/qit/releases").iterdir()) == []
    assert not (rel.root / "opt/qit/.qit-release.lock").exists()


def test_release_install_dry_run_writes_nothing(rel):
    result = rel.run("install", "--source", str(rel.src), "--sha", SHA_N, "--dry-run")
    assert result.returncode == 0, result.stderr
    assert "[dry-run]" in result.stdout
    assert not (rel.root / "opt").exists()


def test_release_install_with_real_python_venv_offline(tmp_path):
    """Sahte araç yok: gerçek python3 -m venv, pip (çevrimdışı, boş wheelhouse), compileall, freeze."""
    if not shutil.which("python3"):
        pytest.skip("python3 yok")
    src = tmp_path / "src"
    (src / "qit_solver").mkdir(parents=True)
    (src / "qit_solver/__init__.py").write_text("")
    (src / "qit_solver/__main__.py").write_text("print('qit-solver test')\n")
    (src / "requirements.lock").write_text("")
    wheelhouse = tmp_path / "wheels"
    wheelhouse.mkdir()
    root = tmp_path / "root"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("QIT_", "PYTHON", "PIP_", "VIRTUAL_ENV"))}
    env |= {"QIT_FS_ROOT": str(root), "PIP_NO_CACHE_DIR": "1"}
    result = _run([str(RELEASE), "install", "--source", str(src), "--sha", SHA_N, "--wheelhouse", str(wheelhouse)],
                  env, timeout=300)
    if result.returncode != 0 and re.search(r"ensurepip|venv", result.stderr + result.stdout):
        pytest.skip(f"python3-venv kullanılamıyor: {result.stderr[-300:]}")
    assert result.returncode == 0, result.stderr + result.stdout
    rid = re.search(r"kuruldu: (\S+)", result.stdout).group(1)
    d = root / "opt/qit/releases" / rid
    info = _release_file(d / "RELEASE")
    assert info["pip_freeze_sha256"] == hashlib.sha256((d / "pip-freeze.txt").read_bytes()).hexdigest()
    assert re.fullmatch(r"3\.\d+\.\d+", info["python_version"])
    assert (d / ".venv/pyvenv.cfg").is_file()
    assert "qit-solver test" in result.stdout  # sürüm venv'iyle içe aktarma doğrulandı


def test_release_activate_switches_link_snapshots_config_and_restarts_in_order(rel):
    rid = rel.install()
    result = rel.run("activate", rid)
    assert result.returncode == 0, result.stderr
    assert rel.link("current") == f"releases/{rid}"
    assert not (rel.root / "opt/qit/previous").exists()
    restarts = [c for c in rel.calls() if c.startswith("restart")]
    assert restarts == ["restart qit-pilot@a.service", "restart qit-pilot@b.service"]
    history = list((rel.root / "etc/qit/history").iterdir())
    assert len(history) == 1
    snap = history[0]
    assert (snap / "etc/qit/pilot.env").read_text() == "QIT_IDENTITY_MODE=proxy\n"
    assert (snap / "etc/systemd/system/qit-pilot@.service.d/k4.conf").is_file()
    assert not (snap / "etc/nginx/qit_pilot.htpasswd").exists()  # iptal edilen kullanıcı geri gelmesin
    assert "activate" in (snap / "REASON").read_text()
    check = subprocess.run(["sha256sum", "-c", "MANIFEST"], cwd=snap, capture_output=True, text=True)
    assert check.returncode == 0, check.stdout
    line = (rel.root / "opt/qit/ACTIVATIONS").read_text().split()
    assert line[1:] == ["activate", rid, "-"]


def test_release_activate_stops_rolling_restart_when_first_instance_not_ready(rel):
    first = rel.install(SHA_N)
    assert rel.run("activate", first).returncode == 0
    time.sleep(1.1)
    second = rel.install(SHA_N1)
    rel.ready("a", 503)
    result = rel.run("activate", second)
    assert result.returncode == 3
    assert [c for c in rel.calls() if c.startswith("restart")] == ["restart qit-pilot@a.service"]
    assert "rollback" in result.stderr
    assert rel.link("current") == f"releases/{second}"
    assert rel.link("previous") == f"releases/{first}"


def test_release_rolling_restart_resets_start_limit_before_each_restart(rel):
    """Bozuk sürümde çökme döngüsü sınırına takılan örnek rollback'te başlatılabilmeli (reset-failed)."""
    rel.run("activate", rel.install())
    calls = [c for c in rel.calls() if c.startswith(("reset-failed", "restart"))]
    assert calls == ["reset-failed qit-pilot@a.service", "restart qit-pilot@a.service",
                     "reset-failed qit-pilot@b.service", "restart qit-pilot@b.service"]


def test_release_restart_failure_stops_with_message(rel):
    rid = rel.install()
    (rel.fake / "exit_restart_qit-pilot@a.service").write_text("1")
    result = rel.run("activate", rid)
    assert result.returncode == 3
    assert "systemctl restart qit-pilot@a.service başarısız" in result.stderr
    assert "restart qit-pilot@b.service" not in rel.calls()
    assert not (rel.root / "opt/qit/.qit-release.lock").exists()


def test_release_rollback_returns_to_previous_release_and_its_record(rel):
    first = rel.install(SHA_N)
    rel.run("activate", first)
    time.sleep(1.1)
    second = rel.install(SHA_N1)
    rel.run("activate", second)
    before = _release_file(rel.root / "opt/qit/releases" / first / "RELEASE")
    result = rel.run("rollback")
    assert result.returncode == 0, result.stderr
    assert rel.link("current") == f"releases/{first}"
    assert rel.link("previous") == f"releases/{second}"
    after = _release_file(rel.root / "opt/qit/current/RELEASE")
    assert after["git_sha"] == SHA_N and after["pip_freeze_sha256"] == before["pip_freeze_sha256"]
    assert [c for c in rel.calls() if c.startswith("restart")] == ["restart qit-pilot@a.service",
                                                                     "restart qit-pilot@b.service"]
    assert (rel.root / "opt/qit/ACTIVATIONS").read_text().splitlines()[-1].split()[1:] == ["rollback", first, second]
    listing = rel.run("list").stdout
    assert f"* {first}" in listing and f"p {second}" in listing


def test_release_activate_dry_run_changes_nothing(rel):
    rid = rel.install()
    result = rel.run("activate", rid, "--dry-run")
    assert result.returncode == 0, result.stderr
    assert "[dry-run]" in result.stdout and "restart qit-pilot@a.service" in result.stdout
    assert not (rel.root / "opt/qit/current").exists()
    assert not (rel.root / "etc/qit/history").exists()
    assert rel.calls() == []


def test_release_rollback_without_previous_is_refused(rel):
    rel.run("activate", rel.install())
    result = rel.run("rollback")
    assert result.returncode != 0 and "önceki sürüm kaydı yok" in result.stderr


@pytest.mark.parametrize("rid", ["../../etc", "20261205T000000Z-xyz", "20261205T000000Z-0123456789ab"])
def test_release_activate_rejects_invalid_or_missing_release(rel, rid):
    result = rel.run("activate", rid)
    assert result.returncode != 0
    assert not (rel.root / "opt/qit/current").exists()


def test_release_incomplete_release_is_refused(rel):
    rid = rel.install()
    (rel.root / "opt/qit/releases" / rid / "RELEASE").unlink()
    result = rel.run("activate", rid)
    assert result.returncode != 0 and "tamamlanmamış" in result.stderr


def test_release_concurrent_run_is_refused_by_lock(rel):
    rid = rel.install()
    (rel.root / "opt/qit/.qit-release.lock").mkdir()
    result = rel.run("activate", rid)
    assert result.returncode != 0 and "başka bir qit-release" in result.stderr


def test_release_restore_config_returns_nginx_and_dropins_and_is_reversible(rel):
    rel.run("activate", rel.install())
    snap = next((rel.root / "etc/qit/history").iterdir()).name
    site = rel.root / "etc/nginx/sites-available/qit-pilot.conf"
    site.write_text("server { broken }\n")
    k4 = rel.root / "etc/nginx/snippets/qit-pilot-k4-log.conf"
    k4.parent.mkdir(parents=True)
    k4.write_text("access_log x qit_k4;\n")
    time.sleep(1.1)
    result = rel.run("restore-config", snap)
    assert result.returncode == 0, result.stderr
    assert site.read_text() == "server {}\n"
    assert not k4.exists()  # kayıtta olmayan parça kaldırıldı
    calls = rel.calls()
    assert "nginx -t" in calls and "reload nginx.service" in calls
    assert "daemon-reload" not in calls  # birim dosyaları değişmedi
    pre = sorted((rel.root / "etc/qit/history").iterdir())[-1]
    assert (pre / "etc/nginx/snippets/qit-pilot-k4-log.conf").read_text() == "access_log x qit_k4;\n"
    assert (rel.root / "etc/nginx/qit_pilot.htpasswd").read_text() == "u:$2y$10$hash\n"  # dokunulmadı


def test_release_restore_config_does_not_reload_nginx_when_test_fails(rel):
    rel.run("activate", rel.install())
    snap = next((rel.root / "etc/qit/history").iterdir()).name
    (rel.root / "etc/nginx/sites-available/qit-pilot.conf").write_text("changed\n")
    (rel.root / "etc/systemd/system/qit-pilot@.service.d/k4.conf").unlink()
    (rel.fake / "nginx_exit").write_text("1")
    time.sleep(1.1)
    result = rel.run("restore-config", snap)
    assert result.returncode != 0 and "YENİDEN YÜKLENMEDİ" in result.stderr
    calls = rel.calls()
    assert "daemon-reload" in calls and "reload nginx.service" not in calls


def test_release_restore_config_refuses_tampered_snapshot(rel):
    rel.run("activate", rel.install())
    snap = next((rel.root / "etc/qit/history").iterdir())
    (snap / "etc/qit/pilot.env").write_text("QIT_IDENTITY_MODE=off\n")
    result = rel.run("restore-config", snap.name)
    assert result.returncode != 0 and "bütünlüğü bozuk" in result.stderr
    assert (rel.root / "etc/qit/pilot.env").read_text() == "QIT_IDENTITY_MODE=proxy\n"


@pytest.mark.skipif(os.geteuid() == 0, reason="root olarak çalışıyor")
def test_release_requires_root_on_real_filesystem(rel):
    env = {k: v for k, v in rel.env.items() if k != "QIT_FS_ROOT"}
    result = _run([str(RELEASE), "install", "--source", str(rel.src), "--sha", SHA_N], env)
    assert result.returncode != 0 and "root olarak" in result.stderr


# ==============================================================================
# 5. Kılavuz
# ==============================================================================

def test_guide_documents_real_rollback_alarm_and_backup():
    guide = (PILOT / "PILOT_OPERATIONS_GUIDE.md").read_text(encoding="utf-8")
    assert "c63ea2c7281ef88768f8a1f27c5e0344c18827a5" not in guide  # eskimiş sabit SHA kaldırıldı
    assert "qit-release rollback" in guide
    assert "qit-release activate" in guide
    assert "/etc/qit/history/" in guide
    assert "## 11. Alarm" in guide
    assert "## 12. Yedek" in guide
    assert "sahip kararı bekliyor" in guide.lower()
