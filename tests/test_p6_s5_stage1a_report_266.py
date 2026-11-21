"""Offline CLI contract; forbidden host operations are never invoked."""

import json
from pathlib import Path
import subprocess
import sys

from scripts import report_p6_s5_stage1a_acceptance as cli
from qit_solver.p6_s5_stage1a_acceptance import CONDITIONS, Evidence, PRIMARY, evaluate


def test_report_is_deterministic_and_exposes_gaps(capsys, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("host access forbidden")

    monkeypatch.setattr(Path, "home", forbidden)
    monkeypatch.setattr(Path, "read_text", forbidden)
    monkeypatch.setattr(Path, "write_text", forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    assert cli.main([]) == 0
    first = capsys.readouterr().out
    assert cli.main([]) == 0
    assert capsys.readouterr().out == first
    report = json.loads(first)
    assert report["schema_version"] == 1
    assert report["report_type"] == "OFFLINE_REPORT_ONLY"
    assert report["verdict"] == "BLOCKED"
    assert report["stage1a"] == "STAGE1A_NOT_PASSED"
    assert report["historical_attempt"] == "HISTORICAL_ATTEMPT_CONSUMED"
    assert report["retry"] == "NO_RETRY"
    assert report["historical_evidence_ci"] == "CI_NOT_RUN"
    assert "ci" not in report
    assert report["primary_artifacts_verified"] is False
    assert list(report["checks"]) == list(CONDITIONS)
    leaf = report["checks"]["same_leaf_populated_zero"]
    assert (leaf["status"], leaf["provenance"]) == ("UNKNOWN", "NOT_OBSERVED")
    assert all(check["status"] != "PROVEN" for check in report["checks"].values())


def test_blocked_gate_and_unverified_primary(capsys):
    assert cli.main(["--fail-if-blocked"]) == cli.BLOCKED_EXIT_CODE
    assert json.loads(capsys.readouterr().out)["verdict"] == "BLOCKED"
    claim = evaluate({"marker_integrity": Evidence(PRIMARY, True, "synthetic://claim")})
    assert claim["checks"]["marker_integrity"]["status"] == "UNVERIFIED_PRIMARY_CLAIM"


def test_direct_script_invocation():
    script = Path(__file__).resolve().parents[1] / "scripts/report_p6_s5_stage1a_acceptance.py"
    result = subprocess.run([sys.executable, str(script), "--fail-if-blocked"], capture_output=True, text=True, check=False)
    assert result.returncode == cli.BLOCKED_EXIT_CODE
    assert result.stderr == ""
    assert json.loads(result.stdout)["verdict"] == "BLOCKED"
