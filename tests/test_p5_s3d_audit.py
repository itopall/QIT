import json
from pathlib import Path

import pytest

from qit_solver import p5_s3b_readiness as r
from qit_solver import p5_s3c_main as m
from qit_solver import p5_s3d_audit as a

REP = Path(__file__).resolve().parents[1] / "reports"


def _rec(arm, inst, solver, obj, status="FEASIBLE"):
    return {"arm": arm, "instance_id": inst, "solver": solver, "objective": obj, "status": status}


def test_sign_test_exact():
    assert a.sign_test_two_sided([0, 0]) is None
    assert a.sign_test_two_sided([1, 1, 1, 1, 1]) == pytest.approx(0.0625)
    assert a.sign_test_two_sided([1, 1, 1, 1, 1, 1]) == pytest.approx(0.03125)
    assert a.sign_test_two_sided([1, -1]) == 1.0
    assert a.sign_test_two_sided([0, 0, 1]) == 1.0


def test_holm_monotone_and_capped():
    out = a.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert out["a"] == pytest.approx(0.03) and out["c"] == pytest.approx(0.06) and out["b"] == pytest.approx(0.06)
    assert all(v <= 1.0 for v in a.holm({"x": 0.9, "y": 0.8}).values())


def test_paired_reports_dropped_instances():
    recs = [_rec("A", i, "cp_sat", 10.0, "OPTIMAL") for i in "123"]
    recs += [_rec("A", "1", "q", 12.0), _rec("A", "2", "q", 15.0), _rec("A", "3", "q", None, "ERROR")]
    p = a.paired(recs)[0]
    assert p["pairs"] == 2 and p["dropped_instances"] == ["3"] and p["worse"] == 2
    assert p["sign_p"] == pytest.approx(0.5) and p["sign_p_dropped_as_worse"] == pytest.approx(0.25)


def test_load_checkpoint_rejects_tampering(tmp_path):
    f = tmp_path / "c.jsonl"
    f.write_text(json.dumps({"schema": "x"}) + "\n" + json.dumps({"k": "a", "r": {"run_key": "b"}}) + "\n")
    with pytest.raises(ValueError):
        a.load_checkpoint(f)


@pytest.mark.skipif(not (REP / "p5_s3c_checkpoint.jsonl").exists(), reason="S3-c kanıtı yok")
def test_s3c_evidence_independent_recompute():
    head, recs, keys = a.load_checkpoint(REP / "p5_s3c_checkpoint.jsonl")
    man = r.load_manifest(REP / "p5_s2e_experiment_manifest.json")
    rows = r.expand_matrix(man)
    order = [x["run_key"] for x in r.execution_order(rows, man["design"]["order_seed"])]
    res = a.audit(head, recs, keys, [x["run_key"] for x in rows], order, m.PINNED_MANIFEST_SHA256)
    assert res["records"] == res["unique_keys"] == res["planned"] == 720 and res["set_equal"]
    assert res["file_order_equals_deterministic_order"] and res["manifest_sha_pinned_equal"]
    assert head["matrix_sha256"] == r.matrix_digest(rows)
    assert res["status"] == {"OPTIMAL": 210, "FEASIBLE": 505, "ERROR": 5}
    assert res["validation"] == {"VALID": 715, "NOT_MEASURED": 5} and res["rlimit_as_mb"] == {"512": 720} or res["rlimit_as_mb"] == {512: 720}
    assert res["unique_instances"] == 24 and res["cells"] == res["cells_identical"] == 144
    assert res["max_vmpeak_mb"] < 512
    q = next(p for p in res["paired"] if p["solver"] == "quantum_local")
    assert q["pairs"] == 5 and q["worse"] == 5 and q["sign_p"] == pytest.approx(0.0625) and q["holm_p"] > 0.05
    assert all(p["holm_p"] > 0.05 for p in res["paired"])
