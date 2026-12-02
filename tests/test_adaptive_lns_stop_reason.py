"""Issue #330: Adaptive LNS durma nedeni metadata'da görünür, `policy` anahtarı yok sayılmaz.

Kapsam:
1. Adım bütçesi süre bütçesinden önce bağlayıcı olduğunda `stop_reason == "STEP_BUDGET"` ve
   `step_budget_exhausted is True` (P6/S5/S2 108 koşusundaki erken durmanın imzası).
2. `stop_reason` türetimi bayraklardan saf olarak yapılır (zamanlamadan bağımsız birim test).
3. API/adapter `policy` anahtarını `base_policy` olarak uygular; çelişen iki anahtar 400 döner.
4. Anti-elevation: LNS sonucu `FEASIBLE` kalır, `PROVEN_OPTIMAL` iddia etmez.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from qit_solver.adapter import (
    ADAPTIVE_LNS_STOP_CONSERVATIVE_GUARD,
    ADAPTIVE_LNS_STOP_STEP_BUDGET,
    ADAPTIVE_LNS_STOP_WALL_BUDGET,
    AdaptiveLNSAdapter,
    adaptive_lns_stop_reason,
)
from qit_solver.api import app
from qit_solver.constants import ADAPTIVE_LNS_MATCHED_SOLVER_ID
from qit_solver.model import parse_problem_dict
from qit_solver.p6_s5_generator import make_cra_two_axis_problem


def _p6_s5_problem():
    """P6/S5/S2 108 koşusundaki en büyük açıklı profilin n=20 örneği."""
    return parse_problem_dict(make_cra_two_axis_problem(num_tasks=20, profile="tight_constrained", instance_seed=101))


def test_step_budget_binds_before_wall_budget_is_reported():
    """108 koşusunun imzası: küçük adım bütçesi, uzun süre bütçesinden önce biter ve bu görünür."""
    adapter = AdaptiveLNSAdapter(solver_id=ADAPTIVE_LNS_MATCHED_SOLVER_ID)
    cand = adapter.solve(
        _p6_s5_problem(),
        config={"budget": 5, "time_limit": 30.0, "mode": "adaptive_k4_k6", "policy": "high_cost_priority", "seed": 42},
    )
    md = cand.metadata
    assert md["steps_evaluated"] == 5
    assert md["step_budget"] == 5
    assert md["wall_budget_seconds"] == 30.0
    assert md["step_budget_exhausted"] is True
    assert md["stopped_by_wall_budget"] is False
    assert md["stopped_by_conservative_guard"] is False
    assert md["stop_reason"] == ADAPTIVE_LNS_STOP_STEP_BUDGET
    # Anti-elevation korunur
    assert cand.solver_status == "FEASIBLE"


@pytest.mark.parametrize(
    "flags,expected",
    [
        ({"step_budget_exhausted": True, "stopped_by_wall_budget": False, "stopped_by_conservative_guard": False},
         ADAPTIVE_LNS_STOP_STEP_BUDGET),
        ({"step_budget_exhausted": False, "stopped_by_wall_budget": True, "stopped_by_conservative_guard": False},
         ADAPTIVE_LNS_STOP_WALL_BUDGET),
        ({"step_budget_exhausted": False, "stopped_by_wall_budget": True, "stopped_by_conservative_guard": True},
         ADAPTIVE_LNS_STOP_CONSERVATIVE_GUARD),
    ],
)
def test_stop_reason_derivation(flags, expected):
    assert adaptive_lns_stop_reason(SimpleNamespace(**flags)) == expected


def test_stop_reason_rejects_inconsistent_flags():
    """Hiçbir bayrak yoksa veya adım ve süre birlikte işaretliyse durum bilinmez; sessizce uydurulmaz."""
    with pytest.raises(ValueError):
        adaptive_lns_stop_reason(SimpleNamespace(
            step_budget_exhausted=False, stopped_by_wall_budget=False, stopped_by_conservative_guard=False))
    with pytest.raises(ValueError):
        adaptive_lns_stop_reason(SimpleNamespace(
            step_budget_exhausted=True, stopped_by_wall_budget=True, stopped_by_conservative_guard=False))


def test_policy_key_is_applied_as_base_policy():
    """API'nin kabul ettiği `policy` anahtarı adapter'da yok sayılmamalı."""
    adapter = AdaptiveLNSAdapter(solver_id=ADAPTIVE_LNS_MATCHED_SOLVER_ID)
    cand = adapter.solve(
        _p6_s5_problem(),
        config={"budget": 3, "time_limit": 30.0, "policy": "pseudo_random_sample", "seed": 42},
    )
    assert cand.metadata["base_policy"] == "pseudo_random_sample"


def test_conflicting_policy_keys_rejected_by_adapter():
    adapter = AdaptiveLNSAdapter(solver_id=ADAPTIVE_LNS_MATCHED_SOLVER_ID)
    with pytest.raises(ValueError, match="policy"):
        adapter.solve(
            _p6_s5_problem(),
            config={"budget": 3, "policy": "pseudo_random_sample", "base_policy": "high_cost_priority"},
        )


def test_conflicting_policy_keys_rejected_by_api():
    client = TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)
    payload = {
        "problem": make_cra_two_axis_problem(num_tasks=20, profile="tight_constrained", instance_seed=101),
        "solver": ADAPTIVE_LNS_MATCHED_SOLVER_ID,
        "adaptive_lns": {"budget": 3, "policy": "pseudo_random_sample", "base_policy": "high_cost_priority"},
    }
    resp = client.post("/v1/solve", json=payload)
    assert resp.status_code == 400, resp.text
    body = resp.json()
    assert body["error"]["code"] == "INVALID_REQUEST"
    assert "adaptive_lns.policy" in body["error"]["message"]
