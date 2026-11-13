"""P4/R3-R4 regression tests for the single-operator pilot UAT guide (Issues #97, #143).

These guard the facts the guide tells a human operator to expect and validate
the UAT matrix structure; they do not replace human UAT evidence. Automated
results stay separate from the human column, partial sub-checks keep their
PASS/UNVERIFIED split, and steps with missing persistent evidence cannot be
marked unconditionally PASS.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from qit_solver.api import app

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "PILOT_SINGLE_OPERATOR_UAT_TR.md"
EVIDENCE = ROOT / "reports" / "p4_r3_pilot_uat_smoke_evidence.json"
SCENARIOS = ROOT / "fixtures" / "manufacturing_scenarios"
LARGE = ROOT / "fixtures" / "pilot_uat" / "pilot_large_feasible_120x8.json"


@pytest.fixture
def client():
    return TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_scenario_d_weighted_tardiness_requires_explicit_objective(client):
    problem = _load(SCENARIOS / "mfg_scenario_d_due_dates_priority.json")
    weighted = client.post("/v1/solve", json={"problem": problem, "solver": "cp_sat",
                                              "objective": "min_weighted_tardiness"})
    assert weighted.status_code == 200
    body = weighted.json()
    assert body["validation_status"] == "VALID"
    assert body["objective_name"] == "min_weighted_tardiness"
    assert body["objective_value"] == pytest.approx(30.0)
    assert body["metadata"]["proven_optimality_status"] == "PROVEN_OPTIMAL"

    # Without the objective the default is makespan; the guide warns about this.
    default = client.post("/v1/solve", json={"problem": problem, "solver": "cp_sat"})
    assert default.status_code == 200
    assert default.json()["objective_name"] == "makespan"


def test_large_pilot_fixture_is_synthetic_and_never_labels_feasible_as_optimal(client):
    problem = _load(LARGE)
    assert problem["metadata"]["provenance"] == "SYNTHETIC_ANONYMIZED"
    assert len(problem["jobs"]) == 120 and len(problem["machines"]) == 8
    response = client.post("/v1/solve", json={"problem": problem, "solver": "cp_sat",
                                              "cp_sat": {"time_limit": 1}})
    assert response.status_code == 200
    body = response.json()
    meta = body["metadata"]
    assert body["validation_status"] == "VALID"
    assert meta["solver_status"] in ("FEASIBLE", "OPTIMAL")
    if meta["solver_status"] == "FEASIBLE":
        assert meta["proven_optimality_status"] != "PROVEN_OPTIMAL"
        assert meta["is_optimal"] is False


def test_guide_human_rows_are_not_run_and_carry_required_fields():
    """Validate UAT matrix columns, status separation, and missing-evidence guards."""
    text = GUIDE.read_text(encoding="utf-8")
    header = next(line for line in text.splitlines() if line.startswith("| No | Adım | EXPECTED"))
    expected_columns = (
        "No",
        "Adım",
        "EXPECTED",
        "ACTUAL",
        "İnsan durumu",
        "AUTOMATED (ajan)",
        "Kanıt",
        "Tarih",
        "Git SHA",
    )
    header_cells = [c.strip() for c in header.split("|")[1:-1]]
    assert len(header_cells) == len(expected_columns)
    for idx, field in enumerate(expected_columns):
        assert field in header_cells[idx], f"Missing required column {field!r} at index {idx}"

    valid_human_statuses = {"PASS", "FAIL", "BLOCKED", "NOT_RUN", "UNVERIFIED"}
    valid_automated_statuses = {"AUTOMATED_PASS", "UNVERIFIED", "NOT_RUN", "OBSERVATION", "FAIL", "BLOCKED"}

    rows = [line for line in text.splitlines() if re.match(r"\| UAT-\d{2} \|", line)]
    assert [r.split("|")[1].strip() for r in rows] == [f"UAT-{i:02d}" for i in range(1, 18)]

    missing_evidence_count = 0
    partial_evidence_count = 0
    automated_not_human_pass_count = 0

    for row in rows:
        cells = [c.strip() for c in row.split("|")[1:-1]]
        assert len(cells) == len(expected_columns), f"{cells[0]} must have {len(expected_columns)} columns"
        step_id, step_name, expected, actual, human_status, automated_status, evidence, date_str, git_sha = cells
        assert step_name and expected and human_status and automated_status and evidence, (
            f"{step_id} is missing required matrix fields"
        )

        human_tokens = set(re.findall(r"`([A-Z][A-Z0-9_]+)`", human_status))
        assert human_tokens, f"{step_id} must declare a valid human status token"
        assert human_tokens <= valid_human_statuses, f"{step_id} invalid human status: {human_tokens}"
        assert "AUTOMATED_PASS" not in human_status, f"{step_id} must not mix automated status into human column"

        auto_tokens = set(re.findall(r"`([A-Z][A-Z0-9_]+)`", automated_status))
        assert auto_tokens, f"{step_id} must declare a valid automated status token"
        assert auto_tokens <= valid_automated_statuses, f"{step_id} invalid automated status: {auto_tokens}"
        assert "PASS" not in auto_tokens, f"{step_id} automated column must use AUTOMATED_PASS, not human PASS"

        if human_tokens != {"NOT_RUN"}:
            assert actual and date_str and git_sha, (
                f"{step_id} with recorded human status must carry ACTUAL, Tarih, and Git SHA"
            )

        missing_evidence = bool(
            re.search(r"\b(?:eksik|unverified|redaksiyonsuz)\b|<REDACTED>", evidence, re.I)
        )
        has_persistent_evidence = "mevcut:" in evidence.lower()
        if missing_evidence:
            missing_evidence_count += 1
            assert human_tokens != {"PASS"}, (
                f"{step_id} documents missing persistent evidence and must not be unconditionally PASS"
            )
            assert not human_tokens.isdisjoint({"UNVERIFIED", "NOT_RUN", "FAIL", "BLOCKED"}), (
                f"{step_id} with missing persistent evidence must keep a non-PASS status token"
            )
            if has_persistent_evidence:
                partial_evidence_count += 1
                if not (human_tokens & {"FAIL", "BLOCKED"}):
                    assert {"PASS", "UNVERIFIED"} <= human_tokens, (
                        f"{step_id} with partial persistent evidence must preserve both PASS and UNVERIFIED"
                    )
            else:
                assert "PASS" not in human_tokens, (
                    f"{step_id} without persistent human evidence must not declare PASS"
                )

        if "AUTOMATED_PASS" in auto_tokens and "PASS" not in human_tokens:
            automated_not_human_pass_count += 1

    assert missing_evidence_count > 0, "expected missing-evidence regression checks to cover matrix rows"
    assert partial_evidence_count > 0, "expected partial-evidence regression checks to cover split rows"
    assert automated_not_human_pass_count > 0, "AUTOMATED_PASS must remain separate from human PASS"

    assert "insan UAT yerine geçmez" in text
    assert "insan sütununu **değiştirmez**" in text
    # Güncel karar (Issue #66 insan kabulü, 13 Kasım 2026): yalnız kontrollü yerel pilot READY.
    assert "**Güncel karar (13 Kasım 2026): `READY` (yalnız kontrollü yerel pilot)**" in text
    assert "issuecomment-6849523822" in text
    assert "üretim hazırlığı" in text.lower()
    # Eski CONDITIONAL kaydı silinmemeli; yalnız tarihsel kanıt olarak etiketli kalmalı.
    assert "**Önceki karar (tarihsel kanıt): `CONDITIONAL`**" in text
    assert "**Güncel karar: `CONDITIONAL`**" not in text
    assert "**Güncel karar: `READY`**" not in text  # ajan tarafından sade READY ilanı yok


def test_guide_referenced_fixtures_exist():
    text = GUIDE.read_text(encoding="utf-8")
    for rel in set(re.findall(r"fixtures/[\w/]+\.json", text)):
        assert (ROOT / rel).is_file(), rel
    for name in re.findall(r"\$F/(mfg_scenario_\w+\.json)", text):
        assert (SCENARIOS / name).is_file(), name


def test_agent_evidence_never_claims_human_pass():
    evidence = _load(EVIDENCE)
    assert evidence["human_uat_status"] == "NOT_RUN"
    # Bu JSON 12 Kasım tarihli geçmiş ajan kanıtıdır; CONDITIONAL tarihsel kayıttır, güncel karar değildir.
    assert evidence["pilot_decision"] == "CONDITIONAL"
    allowed = {"AUTOMATED_PASS", "UNVERIFIED", "OBSERVATION"}
    assert {r["status"] for r in evidence["results"]} <= allowed


def test_p4_r4_final_evidence_preserves_human_separation_and_open_risk_gate():
    r4_uat = _load(ROOT / "reports" / "p4_r4_pilot_uat_automated_evidence.json")
    assert r4_uat["evidence_kind"] == "AUTOMATED_AGENT_VERIFICATION"
    assert r4_uat["human_uat_status"] != "PASS"
    allowed = {"AUTOMATED_PASS", "HUMAN_REQUIRED", "UNVERIFIED", "OBSERVATION"}
    assert {r["status"] for r in r4_uat["results"]} <= allowed
    assert [r["uat"] for r in r4_uat["results"]] == [f"UAT-{i:02d}" for i in range(1, 18)]

    issue96 = _load(ROOT / "reports" / "p4_r4_issue96_risk_reevaluation.json")
    assert issue96["other_dependency_versions_status"] == "NOT_TESTED"
    assert issue96["risk_acceptance_status"] == "AWAITING_HUMAN_APPROVAL"
    assert issue96["issue_96_status"] == "OPEN"


# --- UAT-12 -> 13 -> 14 -> 15 server transitions (ChatGPT REWORK on PR #98) ---
#
# Each of these steps restarts the server with a different QIT_HTTP_SOLVER_*
# configuration. If the previous server is left running, the new one cannot bind
# 127.0.0.1:8000 and the operator's request silently reaches the old
# configuration (e.g. a misleading 504 instead of the expected 507 in UAT-14).

TRANSITIONS = [
    ("UAT-12", ["QIT_HTTP_SOLVER_MAX_ACTIVE=1"]),
    ("UAT-13", ["QIT_HTTP_SOLVER_TIMEOUT_SECONDS=2"]),
    ("UAT-14", ["QIT_HTTP_SOLVER_MEMORY_MB=128"]),
    ("UAT-15", []),  # back to defaults after UAT-14
]
_FENCE = re.compile(r"```bash\n(.*?)```", re.S)


def _section(text: str, step: str) -> str:
    match = re.search(rf"^### {step} .*?(?=^### |^---$)", text, re.S | re.M)
    assert match, step
    return match.group(0)


def _helpers_script() -> str:
    text = GUIDE.read_text(encoding="utf-8")
    blocks = [b for b in _FENCE.findall(text) if "qit_server_gate()" in b]
    assert len(blocks) == 1, "guide must define qit_port_free/qit_server_gate in one helper block"
    qit_blocks = [b for b in _FENCE.findall(text) if "qit_post()" in b]
    return qit_blocks[0] + "\n" + blocks[0]


@pytest.mark.parametrize("step,env", TRANSITIONS, ids=[t[0] for t in TRANSITIONS])
def test_guide_server_transition_stops_checks_port_and_gates_every_request(step, env):
    section = _section(GUIDE.read_text(encoding="utf-8"), step)
    blocks = [(m.start(), m.group(1).strip()) for m in _FENCE.finditer(section)]
    starts = [(pos, b) for pos, b in blocks if "scripts/start_local.py" in b]
    assert len(starts) == 1, f"{step}: exactly one server (re)start expected"
    start_pos, start = starts[0]
    log = f"uat_{step[-2:]}_server.log"

    # 1) stop the previous server and 2) prove the port is free, before starting.
    before = section[:start_pos]
    assert "Ctrl+C" in before, f"{step}: previous server must be stopped first"
    assert any(b == "qit_port_free" for pos, b in blocks if pos < start_pos), \
        f"{step}: port-free check must precede the restart"
    assert "DURUN" in before and "devam etmeyin" in before, f"{step}: must say not to continue on a busy port"

    # 3) the restart uses exactly the expected configuration (and nothing else).
    cmd = start.split("python scripts/start_local.py")[0].split()
    assert cmd == env, f"{step}: start env {cmd} != {env}"
    assert start.endswith(f"tee reports/uat_evidence/p4_r3/{log}")

    # 4) every request in the step is behind a gate that pins this configuration.
    gate = " ".join(["qit_server_gate", f"$E/{log}", *env]) + " && {"
    requests = [(pos, b) for pos, b in blocks if "qit_post " in b or "/v1/" in b]
    assert requests, f"{step}: no request block found"
    for pos, block in requests:
        assert pos > start_pos, f"{step}: request before the restart"
        lines = block.splitlines()
        assert lines[0] == gate and lines[-1] == "}", f"{step}: ungated request block:\n{block}"


def test_guide_has_no_ungated_server_restart_after_uat_14():
    text = GUIDE.read_text(encoding="utf-8")
    uat14 = _section(text, "UAT-14")
    # The old guide restarted defaults here without stopping the 128 MiB server.
    assert "start_local.py" not in uat14.split("**EXPECTED:**", 1)[1]
    assert "BLOCKED" in uat14, "a gate failure must be BLOCKED, never a 504/507 verdict"


def _free_port() -> int:
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _bash(script: str, port: int, cwd: Path, timeout: float = 60):
    import subprocess
    return subprocess.run(["bash", "-c", _helpers_script() + "\n" + script], cwd=cwd, capture_output=True,
                          text=True, timeout=timeout, env={**_clean_env(), "PORT": str(port)})


def _clean_env() -> dict:
    import os
    return {k: v for k, v in os.environ.items() if not k.startswith("QIT_HTTP_SOLVER_")}


def _start_server(port: int, log: Path, env: dict):
    import subprocess
    import sys
    handle = log.open("w")
    proc = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "start_local.py"), "--port", str(port)],
                            cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT, env={**_clean_env(), **env})
    handle.close()
    return proc


def _stop(proc) -> None:
    import signal
    if proc.poll() is None:
        proc.send_signal(signal.SIGINT)  # the operator's Ctrl+C
        try:
            proc.wait(timeout=20)
        except Exception:
            proc.kill()
            proc.wait()


@pytest.mark.skipif(__import__("shutil").which("ss") is None or not Path("/proc/self/environ").exists(),
                    reason="guide helpers need iproute2 ss and /proc (Linux pilot host)")
def test_guide_gate_blocks_requests_when_new_server_cannot_bind(tmp_path):
    port = _free_port()
    old_log, new_log, default_log = tmp_path / "uat_13.log", tmp_path / "uat_14.log", tmp_path / "uat_15.log"
    out = tmp_path / "uat_14_507.json"
    old = _start_server(port, old_log, {"QIT_HTTP_SOLVER_TIMEOUT_SECONDS": "2"})
    new = default = None
    try:
        ok = _bash(f"qit_server_gate {old_log} QIT_HTTP_SOLVER_TIMEOUT_SECONDS=2", port, tmp_path)
        assert ok.returncode == 0 and "SUNUCU KAPISI OK" in ok.stdout, ok.stderr

        # Operator forgot Ctrl+C: port check must stop them.
        busy = _bash("qit_port_free", port, tmp_path)
        assert busy.returncode != 0 and "DOLU" in busy.stderr

        # The 128 MiB server cannot bind; it must fail loudly, not silently.
        new = _start_server(port, new_log, {"QIT_HTTP_SOLVER_MEMORY_MB": "128"})
        assert new.wait(timeout=60) == 2
        assert "QIT başlatılamadı" in new_log.read_text(encoding="utf-8")

        # The guarded UAT-14 block must not send anything to the old 2 s server.
        guarded = _bash(f"qit_server_gate {new_log} QIT_HTTP_SOLVER_MEMORY_MB=128 && {{\n"
                        f"qit_body {SCENARIOS}/mfg_scenario_a_shift_maintenance.json | qit_post /v1/solve {out}\n}}",
                        port, tmp_path)
        assert guarded.returncode != 0 and "SUNUCU KAPISI FAIL" in guarded.stderr
        assert not out.exists()
        # Even a log that looks healthy cannot vouch for the wrong configuration.
        wrong = _bash(f"qit_server_gate {old_log} QIT_HTTP_SOLVER_MEMORY_MB=128", port, tmp_path)
        assert wrong.returncode != 0 and "QIT_HTTP_SOLVER_TIMEOUT_SECONDS=2" in wrong.stderr
        assert "POST /v1/solve" not in old_log.read_text(encoding="utf-8")

        # Correct transition: Ctrl+C -> port free -> default restart -> gate OK.
        _stop(old)
        free = _bash("qit_port_free", port, tmp_path)
        assert free.returncode == 0 and f"port {port} bos" in free.stdout
        default = _start_server(port, default_log, {})
        back = _bash(f"qit_server_gate {default_log}", port, tmp_path)
        assert back.returncode == 0 and "varsayilan" in back.stdout, back.stderr
        # A default gate refuses a server that still carries a test override.
        assert _bash(f"qit_server_gate {default_log} QIT_HTTP_SOLVER_MEMORY_MB=128", port, tmp_path).returncode != 0
    finally:
        for proc in (old, new, default):
            if proc is not None:
                _stop(proc)
