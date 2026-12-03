"""
QIT P6/S5 #335 — süre bütçesi bağlayıcı CP-SAT / Adaptive LNS koşucusu için odak testleri.

Ön kayıt taslağı: docs/reports/P6_S5_335_LNS_WALL_BINDING_PROTOCOL.md.

Testlerin çoğu gerçek çözücü, Uvicorn sunucusu veya ağ isteği ÇALIŞTIRMAZ; HTTP yanıtları enjekte
edilen sahte `http_post_fn` ile üretilir. Tek istisna #334 uyum testidir: FastAPI TestClient ve izole
worker ile `budget=3` olan küçük bir LNS çözümü yapar. Bu bir deney koşusu değildir; değerlendirme
örneklerini (104–106) kullanmaz.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from qit_solver.constants import ADAPTIVE_LNS_MATCHED_SOLVER_ID, CP_SAT_SOLVER_ID
from qit_solver.p6_s5_generator import P6_S5_S2_INSTANCE_SEEDS
import scripts.run_p6_s5_335_lns_wall_binding as r335
from scripts.analyze_p6_s5_s2_108_primary import analyze
from scripts.run_p6_s5_cpsat_lns_108 import ExperimentAuthorizationError, build_solve_payload

STUB_PROVENANCE = {"git_head_sha": "0" * 40, "started_at_utc": "2026-12-02T00:00:00Z"}

WALL_EVIDENCE = {
    "stop_reason": "WALL_BUDGET",
    "steps_evaluated": 2100,
    "step_budget": r335.LNS_STEP_BUDGET_CEILING,
    "wall_budget_seconds": 5.0,
    "step_budget_exhausted": False,
    "stopped_by_conservative_guard": False,
}


def _fake_post_factory(
    calls: List[Dict[str, Any]],
    lns_evidence: Optional[Dict[str, Any]] = None,
    lns_proof: str = "NONE",
):
    """Sahte /v1/solve: CP-SAT kanıtlı optimum, LNS +1 maliyetli FEASIBLE döner."""

    def _post(url: str, payload: Dict[str, Any], timeout: float):
        calls.append(payload)
        n = len(payload["problem"]["tasks"])
        if payload["solver"] == CP_SAT_SOLVER_ID:
            body = {
                "validation_status": "VALID",
                "solver_status": "OPTIMAL",
                "objective_value": 100.0 + n,
                "evidence": {"proof_status": "PROVEN_OPTIMAL", "solver_wall_seconds": 0.05},
            }
        else:
            evidence = {"proof_status": lns_proof, "solver_wall_seconds": 4.9}
            evidence.update(WALL_EVIDENCE if lns_evidence is None else lns_evidence)
            body = {
                "validation_status": "VALID",
                "solver_status": "FEASIBLE",
                "objective_value": 101.0 + n,
                "evidence": evidence,
            }
        return 200, body, 30.0, False, None

    return _post


def _run(calls: List[Dict[str, Any]], **fake_kwargs) -> Dict[str, Any]:
    return r335.run_335_benchmark(
        authorize_run=True,
        confirm_real_run=True,
        server_url="http://127.0.0.1:8000",
        http_post_fn=_fake_post_factory(calls, **fake_kwargs),
        provenance_fn=lambda: dict(STUB_PROVENANCE),
    )


def _lns(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [r for r in records if r["solver"] == ADAPTIVE_LNS_MATCHED_SOLVER_ID]


# --- Ön kayıt sabitleri ---------------------------------------------------------------------


def test_instance_seeds_are_disjoint_from_108_run():
    assert set(r335.INSTANCE_SEEDS_335).isdisjoint(P6_S5_S2_INSTANCE_SEEDS)


def test_plan_is_108_runs_over_27_new_instances_and_shas_match_frozen_table():
    plan = r335.build_335_plan()
    assert plan["total_instances"] == 27
    assert plan["total_runs"] == 108
    assert r335.verify_frozen_instance_shas(plan) == []


def test_protocol_sha_table_matches_runner_frozen_table():
    """Ön kayıt belgesindeki 16 haneli SHA tablosu koşucudaki tam değerlerle aynı olmalı."""
    import re

    doc = (Path(__file__).resolve().parent.parent / r335.PROTOCOL_PATH).read_text(encoding="utf-8")
    profiles = {"balanced": "balanced", "tight": "tight_constrained", "hetero": "heterogeneous_bottleneck"}
    row = re.compile(r"^\| (balanced|tight|hetero)/(\d+) \| `(\w+)` \| `(\w+)` \| `(\w+)` \|$", re.M)
    seen = 0
    for m in row.finditer(doc):
        for scale, prefix in zip((20, 40, 60), m.groups()[2:]):
            pid = f"cra_n{scale}_{profiles[m.group(1)]}_inst{m.group(2)}"
            assert r335.FROZEN_INSTANCE_SHA256[pid][:16] == prefix, pid
            seen += 1
    assert seen == 27


def test_sha_gate_reports_mismatch():
    plan = r335.build_335_plan()
    pid = "cra_n20_balanced_inst104"
    plan["instances"][pid] = {**plan["instances"][pid], "sha256": "f" * 64}
    errors = r335.verify_frozen_instance_shas(plan)
    assert len(errors) == 1 and pid in errors[0]


def test_lns_payload_uses_step_budget_ceiling_not_50():
    problem = r335.build_335_plan()["instances"]["cra_n20_balanced_inst104"]["problem_dict"]
    payload = r335.build_solve_payload_335(problem, ADAPTIVE_LNS_MATCHED_SOLVER_ID, 42)
    assert payload["adaptive_lns"] == {
        "budget": r335.LNS_STEP_BUDGET_CEILING,
        "time_limit": 5.0,
        "mode": "adaptive_k4_k6",
        "policy": "high_cost_priority",
        "seed": 42,
    }
    assert r335.LNS_STEP_BUDGET_CEILING > 5000  # adapter varsayılanı keşif koşusunda bağlayıcıydı


def test_cpsat_payload_matches_108_runner():
    problem = r335.build_335_plan()["instances"]["cra_n20_balanced_inst104"]["problem_dict"]
    assert r335.build_solve_payload_335(problem, CP_SAT_SOLVER_ID, 52) == build_solve_payload(
        problem, CP_SAT_SOLVER_ID, 52, time_limit=5.0
    )


def test_completed_108_runner_payload_is_unchanged():
    """Geriye dönük değişiklik yasağı: tamamlanmış 108 koşucusu LNS'e hâlâ budget=50 gönderir."""
    problem = r335.build_335_plan()["instances"]["cra_n20_balanced_inst104"]["problem_dict"]
    assert build_solve_payload(problem, ADAPTIVE_LNS_MATCHED_SOLVER_ID, 42)["adaptive_lns"]["budget"] == 50


# --- Yetki kapısı -----------------------------------------------------------------------------


def test_run_requires_both_authorization_flags():
    with pytest.raises(ExperimentAuthorizationError):
        r335.run_335_benchmark(authorize_run=True, confirm_real_run=False)
    with pytest.raises(ExperimentAuthorizationError):
        r335.run_335_benchmark(authorize_run=False, confirm_real_run=True)


def test_main_refuses_without_flags_and_without_env(monkeypatch):
    def _boom(**_kwargs):  # pragma: no cover - çağrılırsa test başarısız olur
        raise AssertionError("gerçek koşu başlatılmamalı")

    monkeypatch.setattr(r335, "run_335_benchmark", _boom)
    monkeypatch.delenv(r335.REAL_RUN_ENV_KEY, raising=False)
    assert r335.main([]) == 2
    assert r335.main(["--authorize-run"]) == 2
    assert r335.main(["--authorize-run", "--confirm-real-run"]) == 1


def test_main_dry_run_passes_sha_gate(capsys):
    assert r335.main(["--dry-run"]) == 0
    assert "27 SHA ön kayıtla eşleşti" in capsys.readouterr().out


# --- Enjekte HTTP ile yürütme ---------------------------------------------------------------------


def test_injected_run_records_stop_reason_and_wall_binding_holds():
    calls: List[Dict[str, Any]] = []
    result = _run(calls)
    meta, records = result["metadata"], result["records"]

    assert len(calls) == 108 and len(records) == 108
    assert meta["status"] == "MOCK_VERIFIED"
    assert meta["evidence_class"] == r335.SYNTHETIC_MOCK_EVIDENCE_CLASS
    assert meta["instance_seeds"] == [104, 105, 106]
    assert meta["lns_config"]["budget"] == r335.LNS_STEP_BUDGET_CEILING
    assert set(meta["host_load_average"]) == {"start", "finish"}
    lns_calls = [c for c in calls if c["solver"] == ADAPTIVE_LNS_MATCHED_SOLVER_ID]
    assert all(c["adaptive_lns"]["budget"] == r335.LNS_STEP_BUDGET_CEILING for c in lns_calls)

    for r in _lns(records):
        assert r["lns_stop_reason"] == "WALL_BUDGET"
        assert r["lns_steps_evaluated"] == 2100
        assert r["lns_step_budget_requested"] == r335.LNS_STEP_BUDGET_CEILING
        assert r["proof_status"] == "NONE"
    for r in records:
        if r["solver"] == CP_SAT_SOLVER_ID:
            assert r["lns_stop_reason"] == r335.STOP_REASON_NOT_APPLICABLE

    wb = meta["wall_binding"]
    assert wb["lns_valid_runs"] == 54
    assert wb["wall_binding_runs"] == 54
    assert wb["step_budget_runs"] == 0
    assert wb["wall_binding_holds"] is True


def test_execution_order_is_counterbalanced_by_solver_seed():
    calls: List[Dict[str, Any]] = []
    _run(calls)
    # İlk örnek: tohum 42'de CP-SAT önce, 52'de LNS önce.
    def _seed(call: Dict[str, Any]) -> int:
        return call["cp_sat"]["random_seed"] if "cp_sat" in call else call["adaptive_lns"]["seed"]

    assert [(c["solver"], _seed(c)) for c in calls[:4]] == [
        (CP_SAT_SOLVER_ID, 42),
        (ADAPTIVE_LNS_MATCHED_SOLVER_ID, 42),
        (ADAPTIVE_LNS_MATCHED_SOLVER_ID, 52),
        (CP_SAT_SOLVER_ID, 52),
    ]


def test_step_budget_stop_keeps_run_valid_but_fails_wall_binding_check():
    calls: List[Dict[str, Any]] = []
    ev = {**WALL_EVIDENCE, "stop_reason": "STEP_BUDGET", "step_budget_exhausted": True}
    result = _run(calls, lns_evidence=ev)
    wb = result["metadata"]["wall_binding"]
    assert result["metadata"]["status"] == "MOCK_VERIFIED"
    assert wb["step_budget_runs"] == 54
    assert wb["wall_binding_holds"] is False


def test_missing_stop_reason_fails_closed_and_blocks_remaining_runs():
    """#334 birleşmeden HTTP evidence'ta durma nedeni yoktur; koşu varsayımla ilerlemez."""
    calls: List[Dict[str, Any]] = []
    result = _run(calls, lns_evidence={})
    records = result["records"]

    assert len(records) == 108  # hiçbir kayıt atılmaz
    assert result["metadata"]["status"] == "MOCK_FAIL"
    failed = [r for r in records if r["error_code"] == r335.ERROR_STOP_REASON_MISSING]
    assert len(failed) == 1
    assert failed[0]["validation_status"] == "ERROR" and failed[0]["is_feasible"] is False
    blocked = [r for r in records if r["error_code"] == "BLOCKED_BY_PREVIOUS_FAILURE"]
    assert len(blocked) == 108 - len(calls)
    assert result["metadata"]["wall_binding"]["wall_binding_holds"] is False


def test_unknown_stop_reason_fails_closed():
    calls: List[Dict[str, Any]] = []
    result = _run(calls, lns_evidence={**WALL_EVIDENCE, "stop_reason": "CONVERGED"})
    assert any(r["error_code"] == r335.ERROR_STOP_REASON_INVALID for r in result["records"])
    assert result["metadata"]["status"] == "MOCK_FAIL"


def test_lns_proven_optimal_is_anti_elevation_failure():
    calls: List[Dict[str, Any]] = []
    result = _run(calls, lns_proof="PROVEN_OPTIMAL")
    assert any(r["error_code"] == "ANTI_ELEVATION_VIOLATION" for r in _lns(result["records"]))
    assert all(r["proof_status"] == "NONE" for r in _lns(result["records"]))


def test_primary_analysis_runs_on_package_unchanged():
    calls: List[Dict[str, Any]] = []
    out = analyze(_run(calls))
    assert out["units"] == 27 and out["excluded"] == []
    assert out["mean_gap"] > 0  # sahte LNS her örnekte +1 maliyetli
    assert out["verdict"] in ("SUPPORTED", "NOT_SUPPORTED")


# --- #334 uyumu (PR #337) ---------------------------------------------------------------------------


def test_stop_evidence_keys_match_http_worker():
    from qit_solver.http_worker import ADAPTIVE_LNS_STOP_EVIDENCE_KEYS

    assert tuple(r335.LNS_STOP_EVIDENCE_KEYS) == tuple(ADAPTIVE_LNS_STOP_EVIDENCE_KEYS)


def test_real_http_evidence_is_parsed_into_stop_fields():
    """Gerçek /v1/solve yanıtı koşucunun ayrıştırıcısından geçer; durma nedeni kayda yazılır."""
    from fastapi.testclient import TestClient

    from qit_solver.api import app
    from qit_solver.p6_s5_generator import make_cra_two_axis_problem
    from scripts.run_p6_s5_cpsat_lns_108 import parse_solve_response

    problem = make_cra_two_axis_problem(num_tasks=20, profile="tight_constrained", instance_seed=101)
    assert problem["instance_seed"] not in r335.INSTANCE_SEEDS_335
    payload = r335.build_solve_payload_335(problem, ADAPTIVE_LNS_MATCHED_SOLVER_ID, 42)
    payload["adaptive_lns"].update({"budget": 3, "time_limit": 30.0})

    with TestClient(app, base_url="http://127.0.0.1") as client:
        resp = client.post("/v1/solve", json=payload)
    assert resp.status_code == 200, resp.text
    body = resp.json()

    plan = {
        "problem_id": problem["problem_id"],
        "n_tasks": 20,
        "difficulty_profile": "tight_constrained",
        "instance_seed": 101,
        "solver": ADAPTIVE_LNS_MATCHED_SOLVER_ID,
        "solver_label": "Adaptive LNS (Matched)",
        "solver_seed": 42,
    }
    rec = parse_solve_response(200, body, plan, problem, latency_ms=1.0, timed_out=False, is_mock=True)
    rec = r335.attach_lns_stop_evidence(rec, body)

    assert rec["validation_status"] == "VALID" and rec["is_feasible"] is True
    assert rec["proof_status"] == "NONE"
    assert rec["lns_stop_reason"] == r335.STOP_REASON_STEP_BUDGET
    assert rec["lns_steps_evaluated"] == 3
    assert rec["lns_step_budget"] == 3
    assert rec["lns_wall_budget_seconds"] == 30.0
    assert rec["lns_step_budget_exhausted"] is True
    assert r335.summarize_wall_binding([rec])["wall_binding_holds"] is False


# --- Paket yazımı -------------------------------------------------------------------------------


def test_failed_package_is_written_and_never_overwritten(tmp_path: Path):
    calls: List[Dict[str, Any]] = []
    result = _run(calls, lns_evidence={})
    target = r335.save_335_package(result, tmp_path, run_id="run_test_1")
    saved = (target / r335.PACKAGE_JSON).read_text(encoding="utf-8")
    assert '"status": "MOCK_FAIL"' in saved and '"run_id": "run_test_1"' in saved
    with pytest.raises(FileExistsError):
        r335.save_335_package(result, tmp_path, run_id="run_test_1")
