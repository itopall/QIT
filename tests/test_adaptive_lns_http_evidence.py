"""Issue #334: Adaptive LNS durma nedeni HTTP `evidence` yanıtına taşınır.

Kapsam:
1. `/v1/solve` (`include_evidence: true`) Adaptive LNS ve `adaptive_lns_matched` için
   `evidence.stop_reason == "STEP_BUDGET"` döner (küçük `budget`, uzun `time_limit`).
2. Alanlar yalnız Adaptive LNS evidence'ında bulunur; CP-SAT evidence şeması değişmez.
3. `include_evidence` verilmezse yanıtta `evidence` yoktur.
4. Anti-elevation: LNS evidence'ı `PROVEN_OPTIMAL` iddia etmez.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from qit_solver.api import app
from qit_solver.constants import ADAPTIVE_LNS_MATCHED_SOLVER_ID, ADAPTIVE_LNS_SOLVER_ID, CP_SAT_SOLVER_ID
from qit_solver.http_worker import ADAPTIVE_LNS_STOP_EVIDENCE_KEYS
from qit_solver.p6_s5_generator import make_cra_two_axis_problem

BUDGET = 3
TIME_LIMIT = 30.0


@pytest.fixture(scope="module")
def client():
    with TestClient(app, base_url="http://127.0.0.1") as c:
        yield c


def _problem():
    return make_cra_two_axis_problem(num_tasks=20, profile="tight_constrained", instance_seed=101)


def _solve(client, solver, **extra):
    payload = {"problem": _problem(), "solver": solver, "include_evidence": True}
    if solver in (ADAPTIVE_LNS_SOLVER_ID, ADAPTIVE_LNS_MATCHED_SOLVER_ID):
        payload["adaptive_lns"] = {"budget": BUDGET, "time_limit": TIME_LIMIT, "seed": 42}
    payload.update(extra)
    return client.post("/v1/solve", json=payload)


@pytest.mark.parametrize("solver", [ADAPTIVE_LNS_SOLVER_ID, ADAPTIVE_LNS_MATCHED_SOLVER_ID])
def test_lns_evidence_carries_step_budget_stop_reason(client, solver):
    resp = _solve(client, solver)
    assert resp.status_code == 200, resp.text
    ev = resp.json()["evidence"]
    assert ev["solver"] == solver
    assert ev["stop_reason"] == "STEP_BUDGET"
    assert ev["step_budget_exhausted"] is True
    assert ev["stopped_by_conservative_guard"] is False
    assert ev["steps_evaluated"] == BUDGET
    assert ev["step_budget"] == BUDGET
    assert ev["wall_budget_seconds"] == TIME_LIMIT
    assert set(ADAPTIVE_LNS_STOP_EVIDENCE_KEYS) <= set(ev)


@pytest.mark.parametrize("solver", [ADAPTIVE_LNS_SOLVER_ID, ADAPTIVE_LNS_MATCHED_SOLVER_ID])
def test_lns_evidence_does_not_claim_proven_optimal(client, solver):
    ev = _solve(client, solver).json()["evidence"]
    assert ev["proof_status"] != "PROVEN_OPTIMAL"
    assert ev["evidence_class"] == "VALIDATED_FEASIBLE_HEURISTIC"


def test_cp_sat_evidence_has_no_lns_stop_fields(client):
    resp = _solve(client, CP_SAT_SOLVER_ID, cp_sat={"time_limit": 5.0})
    assert resp.status_code == 200, resp.text
    ev = resp.json()["evidence"]
    assert ev["solver"] == CP_SAT_SOLVER_ID
    for key in ADAPTIVE_LNS_STOP_EVIDENCE_KEYS:
        assert key not in ev


def test_lns_without_include_evidence_has_no_evidence(client):
    resp = _solve(client, ADAPTIVE_LNS_MATCHED_SOLVER_ID, include_evidence=False)
    assert resp.status_code == 200, resp.text
    assert "evidence" not in resp.json()
