"""K3 (#364) sahip kararları, 7 Aralık 2026: üretim kilidi (qiskit/LLM SDK yok) ve e-posta alarm kanalı.

- `requirements.lock`: tam sabitleme ve karma; qiskit, qiskit-aer, LLM SDK'sı (#523'ten beri anthropic;
  önce openai), cryptography yok.
- Üretim HTTP çözüm yolu qiskit ve LLM SDK'sı olmadan çalışır (paketler süreç içinde engellenir).
- `qit-alert-mail.sh`: sendmail'e alıcıları argümanla verir, başlık enjeksiyonunu reddeder.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "deploy/pilot"
MAIL = PILOT / "qit-alert-mail.sh"
EXCLUDED = {"qiskit", "qiskit-aer", "anthropic", "openai", "cryptography"}


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _lock_pins() -> dict[str, str]:
    pins: dict[str, str] = {}
    for line in (ROOT / "requirements.lock").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s\\]+)", line)
        if m:
            pins[_norm(m.group(1))] = m.group(2)
    return pins


def _in_names(path: Path) -> set[str]:
    names = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            names.add(_norm(re.split(r"[<>=!~;\[ ]", line, maxsplit=1)[0]))
    return names


# ==============================================================================
# 1. Kilit
# ==============================================================================

def test_lock_pins_every_package_exactly_with_hashes():
    text = (ROOT / "requirements.lock").read_text(encoding="utf-8")
    blocks = re.split(r"\n(?=[A-Za-z0-9])", text.split("\n", 1)[1] if text.startswith("#") else text)
    reqs = [b for b in blocks if re.match(r"^[A-Za-z0-9]", b)]
    assert len(reqs) == len(_lock_pins()) > 0
    for block in reqs:
        assert re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*==\S+ \\", block), block.splitlines()[0]
        assert "--hash=sha256:" in block, block.splitlines()[0]
    assert not re.search(r"^[^#\s].*(>=|<=|~=|<|>)", text, re.M)


def test_lock_excludes_quantum_llm_and_experiment_packages():
    pins = _lock_pins()
    assert not EXCLUDED & set(pins), EXCLUDED & set(pins)
    assert not any(n.startswith(("qiskit", "anthropic", "openai")) for n in pins)


def test_lock_covers_every_production_input_and_input_is_subset_of_dev_requirements():
    prod = _in_names(ROOT / "requirements-production.in")
    assert prod <= set(_lock_pins())
    assert prod <= _in_names(ROOT / "requirements.txt")
    assert {"fastapi", "uvicorn", "ortools", "scipy", "openpyxl", "python-multipart"} <= prod
    assert not EXCLUDED & prod
    # Dışarıda bırakılanlar geliştirme/araştırma ortamında kalır.
    assert {"qiskit", "qiskit-aer", "anthropic"} <= _in_names(ROOT / "requirements.txt")
    assert "openai" not in _in_names(ROOT / "requirements.txt")  # #523: OpenAI kaldırıldı


def test_release_tool_installs_lock_by_default():
    text = (PILOT / "qit-release.sh").read_text(encoding="utf-8")
    assert 'req="requirements.lock"' in text


# ==============================================================================
# 2. qiskit ve LLM SDK'sı olmadan üretim yolu
# ==============================================================================

_BLOCKED_RUN = r"""
import importlib.abc, json, sys
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path, target=None):
        if name.split(".")[0] in ("qiskit", "qiskit_aer", "anthropic", "openai"):
            raise ImportError("engellendi: " + name)
        return None
sys.meta_path.insert(0, Block())
import qit_solver.api  # noqa: F401  (uygulama ve rotalar)
from qit_solver import http_worker
from qit_solver.llm_interpreter import PROVIDERS
root = sys.argv[1]
ra = json.load(open(root + "/examples/resource_allocation_sample.json", encoding="utf-8"))
ps = json.load(open(root + "/examples/parallel_machine_scheduling_sample.json", encoding="utf-8"))
out = {}
for solver in ("auto", "cp_sat", "exact_reference", "compare", "quantum_local"):
    out["ra_" + solver] = http_worker.run({"kind": "solve", "problem": ra, "solver": solver}).get("validation_status")
for solver in ("auto", "cp_sat"):
    out["ps_" + solver] = http_worker.run({"kind": "solve", "problem": ps, "solver": solver}).get("validation_status")
out["decision_solve"] = http_worker.run({"kind": "decision_solve", "problem": ps, "solver": "auto"})["result"]["validation_status"]
out["decision_compare"] = http_worker.run({"kind": "decision_compare", "problem": ps}).get("winner_solver") is not None
out["llm_registered"] = sorted(PROVIDERS)
out["quantum_modules"] = sorted(m for m in sys.modules if m.split(".")[0] in ("qiskit", "qiskit_aer", "anthropic", "openai"))
print(json.dumps(out))
"""


def test_production_solve_paths_run_without_qiskit_and_llm_sdk():
    env = {k: v for k, v in os.environ.items()
           if k not in ("PYTHONPATH", "ANTHROPIC_API_KEY", "QIT_ANTHROPIC_USE_PROFILE")}
    env["PYTHONPATH"] = str(ROOT)
    result = subprocess.run([sys.executable, "-c", _BLOCKED_RUN, str(ROOT)], cwd=ROOT, env=env,
                            capture_output=True, text=True, timeout=300)
    assert result.returncode == 0, result.stderr[-2000:]
    out = json.loads(result.stdout.strip().splitlines()[-1])
    for key in ("ra_auto", "ra_cp_sat", "ra_exact_reference", "ra_compare", "ra_quantum_local",
                "ps_auto", "ps_cp_sat", "decision_solve"):
        assert out[key] == "VALID", (key, out)
    assert out["decision_compare"] is True
    assert out["llm_registered"] == []
    assert out["quantum_modules"] == []


# ==============================================================================
# 3. E-posta alarm kanalı
# ==============================================================================

@pytest.fixture
def mail_env(tmp_path):
    out = tmp_path / "sendmail.out"
    fake = tmp_path / "sendmail"
    fake.write_text(f'#!/bin/sh\nprintf "args=%s\\n" "$*" > {out}\ncat >> {out}\n', encoding="utf-8")
    fake.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith("QIT_")}
    env |= {"QIT_ALERT_SENDMAIL": str(fake), "QIT_ALERT_MAIL_TO": "ops@example.invalid,owner@example.invalid",
            "LC_ALL": "C.UTF-8"}
    return env, out


def _mail(args, env, stdin="denetim: health.a ardışık hata 3"):
    bash = shutil.which("bash") or "/bin/bash"
    return subprocess.run([bash, str(MAIL), *args], env=env, input=stdin, capture_output=True, text=True, timeout=30)


def test_mail_sends_recipients_as_arguments_with_plain_headers(mail_env):
    env, out = mail_env
    result = _mail(["critical", "qit-pilot@a.service"], env | {"QIT_ALERT_MAIL_FROM": "qit-alert@example.invalid"})
    assert result.returncode == 0, result.stderr
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "args=-oi -- ops@example.invalid owner@example.invalid"
    assert "To: ops@example.invalid,owner@example.invalid" in lines
    assert "From: qit-alert@example.invalid" in lines
    assert any(re.match(r"^Subject: QIT ALARM \[critical\] \S+ qit-pilot@a\.service$", line) for line in lines)
    assert "Auto-Submitted: auto-generated" in lines
    assert lines[-1] == "denetim: health.a ardışık hata 3"


@pytest.mark.parametrize("args,extra", [
    (["fatal", "k"], {}),
    (["warning", "bad key"], {}),
    (["warning", "k"], {"QIT_ALERT_MAIL_TO": ""}),
    (["warning", "k"], {"QIT_ALERT_MAIL_TO": "ops@example.invalid\nBcc: x@evil.invalid"}),
    (["warning", "k"], {"QIT_ALERT_MAIL_TO": "a@x.invalid,b@x.invalid,c@x.invalid,d@x.invalid,e@x.invalid,f@x.invalid"}),
    (["warning", "k"], {"QIT_ALERT_MAIL_FROM": "x@y.invalid\nBcc: z@evil.invalid"}),
    (["warning", "k"], {"QIT_ALERT_SENDMAIL": "sendmail"}),
])
def test_mail_rejects_bad_usage_and_header_injection(mail_env, args, extra):
    env, out = mail_env
    assert _mail(args, env | extra).returncode == 2
    assert not out.exists()


def test_mail_reports_sendmail_failure(mail_env, tmp_path):
    env = mail_env[0]
    failing = tmp_path / "fail"
    failing.write_text("#!/bin/sh\ncat >/dev/null\nexit 75\n", encoding="utf-8")
    failing.chmod(0o755)
    assert _mail(["info", "k"], env | {"QIT_ALERT_SENDMAIL": str(failing)}).returncode == 1


def test_mail_script_is_executable_and_bash_syntax_is_valid():
    assert os.access(MAIL, os.X_OK)
    bash = shutil.which("bash") or "/bin/bash"
    assert subprocess.run([bash, "-n", str(MAIL)], capture_output=True, timeout=30).returncode == 0
