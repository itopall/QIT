"""P6/S5/S2-c (Issue #201) — 2 koşuluk smoke planı için ağsız deterministik regresyon.

Hiçbir gerçek HTTP, Uvicorn veya çözücü çalıştırılmaz; ağ erişimi test içinde engellenir.
"""

from __future__ import annotations

import socket
import subprocess
import urllib.request
from pathlib import Path

import pytest

from scripts.run_p6_s5_cpsat_lns_108 import (
    build_108_experiment_plan,
    build_solve_payload,
    parse_solve_response,
)

REPO = Path(__file__).resolve().parents[1]
PLAN_DOC = REPO / "docs" / "reports" / "P6_S5_S2C_TWO_RUN_HTTP_SMOKE_PLAN.md"
GOLDEN_SHA = "db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1"
PAIR_ID = "cra_n20_balanced_inst101"


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def _blocked(*a, **k):
        raise AssertionError("Bu testte ağ/süreç erişimi yasaktır (NO_REAL_HTTP)")

    monkeypatch.setattr(socket.socket, "connect", _blocked)
    monkeypatch.setattr(urllib.request, "urlopen", _blocked)
    monkeypatch.setattr(subprocess, "Popen", _blocked)


@pytest.fixture(scope="module")
def plan():
    return build_108_experiment_plan()


def _pair(plan):
    return [r for r in plan["matrix"]
            if r["problem_id"] == PAIR_ID and r["solver_seed"] == 42]


def test_pair_is_derivable_from_existing_matrix(plan):
    pair = _pair(plan)
    assert [r["solver"] for r in pair] == ["cp_sat", "adaptive_lns_matched"]
    assert {r["instance_seed"] for r in pair} == {101}
    assert {r["n_tasks"] for r in pair} == {20}


def test_pair_problem_sha_matches_s1_golden(plan):
    assert plan["instances"][PAIR_ID]["sha256"] == GOLDEN_SHA


def test_pair_payloads_share_identical_problem_and_independent_seed_axes(plan):
    prob = plan["instances"][PAIR_ID]["problem_dict"]
    a = build_solve_payload(prob, "cp_sat", 42, time_limit=5.0)
    b = build_solve_payload(prob, "adaptive_lns_matched", 42, time_limit=5.0)
    assert a["problem"] == b["problem"]
    assert a["cp_sat"] == {"time_limit": 5.0, "random_seed": 42}
    assert b["adaptive_lns"]["seed"] == 42 and b["adaptive_lns"]["time_limit"] == 5.0
    # solver_seed değişimi problemi değiştirmez
    c = build_solve_payload(prob, "cp_sat", 52, time_limit=5.0)
    assert c["problem"] == a["problem"]


def test_plan_doc_states_gates_and_no_run():
    txt = PLAN_DOC.read_text(encoding="utf-8")
    for needle in (
        "PREPARED_NOT_EXECUTED / AWAITING_EXPLICIT_SMALL_SMOKE_APPROVAL",
        GOLDEN_SHA,
        "108 koşuluk pilot",
        "ayrıca onay",
        "RLIMIT_AS",
        "NOT_MEASURED",
        "AGENT_REPORTED",
        "`--smoke-pair` modu **yoktur**",
    ):
        assert needle in txt, needle
    assert "gerçek ağ kanıtı yok" in txt



def _cpsat_record(solver_status, proof_status):
    plan = {"problem_id": PAIR_ID, "n_tasks": 20, "difficulty_profile": "balanced",
            "instance_seed": 101, "solver": "cp_sat", "solver_label": "CP-SAT", "solver_seed": 42}
    body = {"validation_status": "VALID", "solver_status": solver_status,
            "objective_value": 201.0,
            "evidence": {"proof_status": proof_status, "solver_wall_seconds": 0.05}}
    return parse_solve_response(200, body, plan, {"sha256": GOLDEN_SHA}, 5.0, False)


def test_s2c01_current_runner_treats_cpsat_optimal_as_success():
    rec = _cpsat_record("OPTIMAL", "PROVEN_OPTIMAL")
    assert rec["is_feasible"] is True and rec["proof_status"] == "PROVEN_OPTIMAL"


def test_s2c01_current_runner_accepts_cpsat_feasible_none_as_feasible_result():
    """Issue #220 düzeltmesi: 108 yürütücü CP-SAT FEASIBLE/NONE sonucunu
    FEASIBLE_RESULT olarak kabul eder; optimum kanıtı (PROVEN_OPTIMAL) saymaz."""
    rec = _cpsat_record("FEASIBLE", "NONE")
    assert rec["is_feasible"] is True
    assert rec["validation_status"] == "VALID"
    assert rec["solver_status"] == "FEASIBLE"
    assert rec["proof_status"] == "NONE"
    assert rec["result_class"] == "FEASIBLE_RESULT"
    assert rec["error_code"] is None


def test_s2c01_plan_doc_defines_feasible_vs_optimal_acceptance():
    txt = PLAN_DOC.read_text(encoding="utf-8")
    for needle in (
        "S2C-01",
        "smoke-ready değildir",
        "FEASIBLE_RESULT",
        "PROVEN_OPTIMAL_RESULT",
        "INCONSISTENT_PROOF",
        "INVALID_PROOF_STATUS",
        "optimum/PROVEN_OPTIMAL/referans sayılmaz",
    ):
        assert needle in txt, needle
    assert "bu hata sayılmaz, `OPTIMAL`'dan ayrı raporlanır" not in txt
