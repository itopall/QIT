"""Opt-in evidence summary on /v1/solve, produced by the isolated worker after revalidation."""
import io
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from qit_solver import http_worker
from qit_solver.api import app
from qit_solver.exceptions import SolutionValidationError
from qit_solver.model import parse_problem_dict
from qit_solver.service import solve

ROOT = Path(__file__).resolve().parents[1]
RA = json.loads((ROOT / "examples" / "resource_allocation_sample.json").read_text())
SCHED = json.loads((ROOT / "examples" / "parallel_machine_scheduling_sample.json").read_text())


@pytest.fixture(scope="module")
def client():
    with TestClient(app, base_url="http://127.0.0.1") as c:
        yield c


def test_exact_solve_returns_validated_proven_optimum(client):
    response = client.post("/v1/solve", json={"problem": RA, "solver": "exact_reference", "include_evidence": True})
    assert response.status_code == 200, response.text
    body = response.json()
    evidence = body["evidence"]
    direct = solve(parse_problem_dict(RA), solver_id="exact_reference").to_dict()
    via = {k: v for k, v in body.items() if k != "evidence"}
    assert type(via["metadata"].pop("child_vmhwm_kib")) is int  # #489: yalnız HTTP yolunda ölçülür
    assert via == direct
    assert evidence["evidence_class"] == "VALIDATED_PROVEN_OPTIMAL" and evidence["proof_status"] == "PROVEN_OPTIMAL"
    assert evidence["objective"] == direct["objective_value"] == 14.0
    assert evidence["feasible"] is True and evidence["validation_status"] == "VALID"
    assert evidence["objective_integrity_status"] == "MATCH" and evidence["solver_wall_seconds"] >= 0


@pytest.mark.parametrize("solver,expected", [("classical_heuristic", "VALIDATED_FEASIBLE_HEURISTIC"),
                                             ("exact_reference", "VALIDATED_PROVEN_OPTIMAL")])
def test_scheduling_evidence(client, solver, expected):
    response = client.post("/v1/solve", json={"problem": SCHED, "solver": solver, "include_evidence": True})
    assert response.status_code == 200, response.text
    assert response.json()["evidence"]["evidence_class"] == expected
    assert response.json()["evidence"]["objective_name"] == "makespan"


def test_quantum_evidence_shows_simulator_limits(client):
    response = client.post("/v1/solve", json={"problem": RA, "solver": "quantum_local", "quantum": {"seed": 11},
                                              "include_evidence": True})
    assert response.status_code == 200, response.text
    evidence = response.json()["evidence"]
    assert evidence["evidence_class"] == "VALIDATED_FEASIBLE_LOCAL_SIMULATOR" and evidence["proof_status"] == "NONE"
    assert evidence["seed"] == 11 and "no QPU" in evidence["limitations"]
    assert evidence["objective"] >= 14.0 and evidence["feasible"] is True


def test_evidence_is_opt_in_and_validated(client):
    plain = client.post("/v1/solve", json={"problem": RA, "solver": "exact_reference"})
    assert plain.status_code == 200 and "evidence" not in plain.json()
    bad = client.post("/v1/solve", json={"problem": RA, "include_evidence": "yes"})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "INVALID_REQUEST"
    other = client.post("/v1/model", json={"problem": RA, "include_evidence": True})
    assert other.status_code == 400 and other.json()["error"]["details"]["fields"] == ["include_evidence"]


@pytest.mark.parametrize("body,status,code", [
    ({"problem": {**RA, "capacities": {"Worker1": -1, "Worker2": 1}}, "include_evidence": True}, 400, "INVALID_PROBLEM"),
    ({"problem": RA, "solver": "qpu_ibm", "include_evidence": True}, 422, "UNSUPPORTED_SOLVER"),
    ({"problem": SCHED, "solver": "quantum_local", "include_evidence": True}, 422, "UNSUPPORTED_CAPABILITY"),
])
def test_invalid_input_and_unsupported_solvers_are_explicit(client, body, status, code):
    response = client.post("/v1/solve", json=body)
    assert response.status_code == status and response.json()["error"]["code"] == code
    assert "evidence" not in response.json()


def test_tampered_solver_output_never_yields_evidence(monkeypatch, capsys):
    class Tampered:
        def to_dict(self):
            data = solve(parse_problem_dict(RA), solver_id="exact_reference").to_dict()
            data["assignment"] = {t: "Worker2" for t in RA["tasks"]}  # over capacity
            return data

    monkeypatch.setattr(http_worker, "solve", lambda *a, **k: Tampered())
    request = {"kind": "solve", "problem": RA, "solver": "exact_reference", "quantum": None, "evidence": True}
    with pytest.raises(SolutionValidationError):
        http_worker.run(request)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(request)))
    http_worker.main()
    envelope = json.loads(capsys.readouterr().out)
    assert type(envelope.pop("child_vmhwm_kib")) is int  # #489: zarfın ölçüm alanı
    assert envelope == {"status": "error", "kind": "validation_failed"}
