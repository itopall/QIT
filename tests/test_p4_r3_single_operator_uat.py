"""P4/R3 regression tests for the single-operator pilot UAT guide (Issue #97).

These guard the facts the guide tells a human operator to expect; they do not
replace the human UAT, whose rows must stay NOT_RUN until a person runs them.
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
    text = GUIDE.read_text(encoding="utf-8")
    header = next(line for line in text.splitlines() if line.startswith("| No | Adım | EXPECTED"))
    for field in ("EXPECTED", "ACTUAL", "İnsan durumu", "AUTOMATED (ajan)", "Kanıt", "Tarih", "Git SHA"):
        assert field in header
    rows = [line for line in text.splitlines() if re.match(r"\| UAT-\d{2} \|", line)]
    assert [r.split("|")[1].strip() for r in rows] == [f"UAT-{i:02d}" for i in range(1, 18)]
    for row in rows:
        cells = [c.strip() for c in row.split("|")[1:-1]]
        assert cells[3] == "", f"{cells[0]} ACTUAL must be blank until a human fills it"
        assert cells[4] == "`NOT_RUN`", f"{cells[0]} human status must stay NOT_RUN"
        assert "PASS" not in cells[4]
    assert "**Güncel karar: `CONDITIONAL`**" in text


def test_guide_referenced_fixtures_exist():
    text = GUIDE.read_text(encoding="utf-8")
    for rel in set(re.findall(r"fixtures/[\w/]+\.json", text)):
        assert (ROOT / rel).is_file(), rel
    for name in re.findall(r"\$F/(mfg_scenario_\w+\.json)", text):
        assert (SCENARIOS / name).is_file(), name


def test_agent_evidence_never_claims_human_pass():
    evidence = _load(EVIDENCE)
    assert evidence["human_uat_status"] == "NOT_RUN"
    assert evidence["pilot_decision"] == "CONDITIONAL"
    allowed = {"AUTOMATED_PASS", "UNVERIFIED", "OBSERVATION"}
    assert {r["status"] for r in evidence["results"]} <= allowed
