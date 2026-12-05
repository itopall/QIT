"""K3 (#364): systemd birim sertleştirmesi ve çözücü çocuk OOM önceliği."""
from __future__ import annotations

import configparser
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNITS = ["deploy/pilot/qit-pilot@.service", "deploy/pilot/qit-localhost.service"]


def _parse(rel: str) -> configparser.ConfigParser:
    parser = configparser.ConfigParser(interpolation=None, strict=True)
    parser.optionxform = str
    parser.read(ROOT / rel, encoding="utf-8")
    return parser


@pytest.mark.parametrize("rel", UNITS)
def test_unit_oom_policy_and_core_in_service_section(rel):
    service = _parse(rel)["Service"]
    assert service["OOMPolicy"] == "continue"
    assert service["OOMScoreAdjust"] == "-500"
    assert service["LimitCORE"] == "0"
    assert service["Restart"] == "on-failure"


@pytest.mark.parametrize("rel", UNITS)
def test_unit_start_limit_in_unit_section(rel):
    parser = _parse(rel)
    unit = parser["Unit"]
    assert unit["StartLimitIntervalSec"] == "300"
    assert unit["StartLimitBurst"] == "5"
    # Bu anahtarlar [Service] içinde geçersizdir (systemd yok sayar).
    assert "StartLimitIntervalSec" not in parser["Service"]
    assert "StartLimitBurst" not in parser["Service"]


@pytest.mark.parametrize("rel", UNITS)
def test_unit_restart_loop_actually_hits_limit(rel):
    """RestartSec x Burst, aralığa sığmalı; yoksa sınır hiç aşılmaz."""
    parser = _parse(rel)
    restart_sec = float(parser["Service"]["RestartSec"].rstrip("s"))
    burst = int(parser["Unit"]["StartLimitBurst"])
    interval = float(parser["Unit"]["StartLimitIntervalSec"])
    assert restart_sec * burst < interval


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="/proc yalnız Linux")
def test_solver_child_gets_high_oom_score_adj():
    code = (
        "from qit_solver import http_execution as h\n"
        "h._memory_limit(512)\n"
        "print(open('/proc/self/oom_score_adj').read().strip())\n"
    )
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "1000"


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="/proc yalnız Linux")
@pytest.mark.parametrize("module,func", [
    ("qit_solver.business.production_v2_execution", "_limits"),
    ("qit_solver.business.p2a_ingestion", "_apply_worker_rlimits"),
])
def test_import_children_get_high_oom_score_adj(module, func):
    code = (
        f"import importlib\n"
        f"m = importlib.import_module({module!r})\n"
        f"m.{func}()\n"
        "print(open('/proc/self/oom_score_adj').read().strip())\n"
    )
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "1000"


def test_prefer_oom_victim_swallows_unwritable_proc(monkeypatch):
    from qit_solver.oom_priority import prefer_oom_victim

    def boom(*args, **kwargs):
        raise PermissionError("denied")

    monkeypatch.setattr("builtins.open", boom)
    prefer_oom_victim()  # OSError yutulur, istisna fırlatmaz
