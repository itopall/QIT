"""K4 plan gövdeleri ve S6/S7(a) tetikleyicileri (#372, 16 Aralık 2026 sahip kararı, yorum 7776114749).

Gövdeler depoya girmez; `docs/reports/k4/plans/build_bodies.py --check` bunları fixture'lardan yeniden
üretip plan dosyalarındaki SHA-256'larla karşılaştırır (protokol §10). Fixture veya sarma biçimi değişirse
plan SHA'sı kayar ve bu test bunu CI'da yakalar.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PLANS = REPO / "docs" / "reports" / "k4" / "plans"


def _load_builder():
    spec = importlib.util.spec_from_file_location("k4_build_bodies", PLANS / "build_bodies.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _plan(name: str) -> dict:
    return json.loads((PLANS / name).read_text(encoding="utf-8"))


def test_build_bodies_check_matches_plan_sha256(capsys):
    builder = _load_builder()
    assert builder.main(["--check"]) == 0
    assert "HATA" not in capsys.readouterr().err


def test_check_does_not_write_payloads(tmp_path, monkeypatch):
    builder = _load_builder()
    monkeypatch.setattr(builder, "OUT_DIR", tmp_path / "payloads")
    assert builder.main(["--check"]) == 0
    assert not (tmp_path / "payloads").exists()


def test_s6_timeout_solve_uses_time_limit_above_solver_timeout():
    builder = _load_builder()
    plan = _plan("S6.json")
    actions = plan["users"][0]["actions"]
    assert [a["label"] for a in actions] == ["timeout_solve", "after"]
    body = json.loads(builder.body_bytes(actions[0]["payload"]))
    # 35 s > QIT_HTTP_SOLVER_TIMEOUT_SECONDS (30): çocuk 30. saniyede öldürülür, 504 beklenir.
    assert body["cp_sat"]["time_limit"] == 35
    assert actions[0]["path"] == "/v1/solve"
    assert "7776114749" in plan["_requires"]


def test_s7a_rlimit_and_other_solve_start_together():
    plan = _plan("S7a.json")
    by_label = {a["label"]: (u["alias"], u.get("start_at_s", 0.0)) for u in plan["users"] for a in u["actions"]}
    assert set(by_label) == {"rlimit", "solve_other"}
    assert by_label["rlimit"][0] != by_label["solve_other"][0]
    assert by_label["rlimit"][1] == by_label["solve_other"][1]
    assert "7776114749" in plan["_requires"]
