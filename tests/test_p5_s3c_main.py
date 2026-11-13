import pytest

from qit_solver import p5_s3b_readiness as r
from qit_solver import p5_s3c_main as m


def _rec(key, status="FEASIBLE", err="NONE", val="VALID", obj=1.0, solver="cp_sat", arm="A", inst="i1", msg=None):
    return {"run_key": key, "arm": arm, "instance_id": inst, "solver": solver, "status": status, "error_class": err,
            "validation_status": val, "objective": obj, "error_message": msg, "scale_tier": "t", "seed": 1, "repetition": 1,
            "wall_seconds": 0.1, "peak_rss_mb": 10.0, "peak_vm_mb": 20.0, "budget_kind": "seconds"}


def _rows(n):
    return [{"run_key": f"k{i}"} for i in range(n)]


def test_halt_reasons():
    assert m.halt_reason(_rec("a")) is None
    assert m.halt_reason(_rec("a", err="OOM"))
    assert m.halt_reason(_rec("a", val="INVALID"))
    assert m.halt_reason(_rec("a", status="ERROR", err="TIMEOUT", val="NOT_MEASURED")) is None
    assert m.halt_reason(_rec("a", status="ERROR", err="SOLVER_ERROR", msg="NO_FEASIBLE_SAMPLE")) is None


def test_run_main_resume_and_halt(tmp_path, monkeypatch):
    rows = _rows(5)
    monkeypatch.setattr(r, "execution_order", lambda rs, s: list(rs))
    calls = []

    def runner(row, problem_cache=None):
        calls.append(row["run_key"])
        return _rec(row["run_key"], err="OOM" if row["run_key"] == "k2" else "NONE")

    with r.CheckpointStore(tmp_path / "c.jsonl", "m", "x") as s:
        with pytest.raises(m.HaltExperiment):
            m.run_main(rows, s, 1, runner=runner)
        assert set(s.records) == {"k0", "k1", "k2"}      # halt kaydı yazıldı
    calls.clear()
    with r.CheckpointStore(tmp_path / "c.jsonl", "m", "x") as s:
        s.records["k2"]["error_class"] = "NONE"
        res = m.run_main(rows, s, 1, runner=lambda row, problem_cache=None: calls.append(row["run_key"]) or _rec(row["run_key"]))
    assert calls == ["k3", "k4"] and res["remaining"] == 0     # tamamlananlar tekrarlanmadı


def test_rlimit_fatal_not_recorded(tmp_path, monkeypatch):
    monkeypatch.setattr(r, "execution_order", lambda rs, s: list(rs))
    with r.CheckpointStore(tmp_path / "c.jsonl", "m", "x") as s:
        with pytest.raises(m.HaltExperiment):
            m.run_main(_rows(2), s, 1, runner=lambda row, problem_cache=None: _rec(row["run_key"], err=r.CHILD_ERROR_FATAL))
        assert not s.records


def test_summary_counts_failures_and_nfs():
    recs = [_rec("a"), _rec("b", status="ERROR", err="SOLVER_ERROR", val="NOT_MEASURED", obj=None, msg="NO_FEASIBLE_SAMPLE", solver="quantum_local")]
    a = m.analyze_main(recs, _rows(0) + [{"run_key": "a"}, {"run_key": "b"}])
    assert a["completeness"]["ok"] and a["distribution"]["no_feasible_sample"] == ["b"]
    q = [s for s in a["per_solver"] if s["solver"] == "quantum_local"][0]
    assert q["success_rate"] == 0 and q["failures"]
    assert a["independence"]["unique_instances"] == 1
