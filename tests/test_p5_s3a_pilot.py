"""P5/S3-a (Issue #166): pilot matrisi, preflight kapısı, eşleştirme denetimi ve BLOCKED davranışı."""
import json
from pathlib import Path

import pytest

from qit_solver import p5_s3a_pilot as p

SMOKE = Path(__file__).resolve().parent.parent / "reports" / "p5_s2f_smoke.json"


def _smoke():
    return json.loads(SMOKE.read_text(encoding="utf-8"))["results"]


def test_matrix_is_80_deterministic_balanced():
    m = p.build_matrix()
    assert len(m) == 80 and m == p.build_matrix()
    v = p.validate_matrix(m)
    assert v["ok"], v["problems"]
    assert v["by_repetition"] == {"1": 20, "2": 20, "3": 20, "4": 20}
    assert v["by_solver"]["cp_sat"] == 24 and v["by_solver"]["quantum_local"] == 16


def test_matrix_validation_detects_missing_pair():
    m = p.build_matrix()
    broken = [r for r in m if not (r["solver"] == "lns_qaoa" and r["repetition"] == 2 and r["seed"] == 42)]
    v = p.validate_matrix(broken)
    assert not v["ok"] and any("lns_qaoa" in x or "80" in x for x in v["problems"])


def test_quantum_only_in_small_arm_within_16_qubits():
    m = p.build_matrix()
    assert {r["n_tasks"] for r in m if r["solver"] == "quantum_local"} == {4}
    assert p.unsupported_cells(m) == []


def test_preflight_runs_and_estimates_under_cap():
    pf = p.preflight(p.build_matrix(), _smoke())
    assert pf["decision"] == "RUN", pf["blockers"]
    assert pf["estimate"]["conservative_seconds"] <= p.TOTAL_WALL_CAP_SECONDS
    assert pf["estimate"]["max_vm_peak_mb_observed"] < 512


def test_preflight_blocks_when_estimate_exceeds_cap():
    slow = [dict(r, wall_seconds=10.0) for r in _smoke()]
    pf = p.preflight(p.build_matrix(), slow)
    assert pf["decision"] == "BLOCKED" and any("süre" in b for b in pf["blockers"])
    with pytest.raises(RuntimeError):
        p.run_pilot(pf, p.build_matrix(), runner=lambda **k: pytest.fail("çalıştırılmamalı"))
    assert p.blocked_report(pf, p.build_matrix())["results"] == []


def test_pairing_and_repeatability_on_synthetic_records():
    m = p.build_matrix(repetitions=2)
    recs = [{"instance_id": r["instance_id"], "solver": r["solver"], "repetition": r["repetition"], "seed": r["seed"],
             "status": "FEASIBLE", "objective": 1.0, "budget_detail": {"alignment": {
                 "initial_assignment_sha256": "a", "neighborhood_trace_sha256": "b", "steps_executed": 8}}} for r in m]
    assert p.validate_pairing(recs, m)["ok"]
    assert p.repeatability(recs)["identical"] == p.repeatability(recs)["cells"]
    bad = [dict(r) for r in recs]
    for r in bad:
        if r["solver"] == "lns_qaoa":
            r["budget_detail"] = {"alignment": {"initial_assignment_sha256": "a", "neighborhood_trace_sha256": "X", "steps_executed": 8}}
    assert not p.validate_pairing(bad, m)["ok"]
    assert not p.validate_pairing(recs[:-1], m)["ok"]


def test_report_has_no_advantage_claim_and_blocked_markdown():
    pf = p.preflight(p.build_matrix(), _smoke())
    md = p.generate_markdown(p.blocked_report(pf, p.build_matrix()))
    assert "ÇALIŞTIRILMADI" in md and "üstünlüğü" in md
