"""P5/S3-b (Issue #166): 720 koşuluk matris denetimi, destek sınırları, kaynak tahmini ve checkpoint güvenliği.

Ana deney ÇALIŞTIRILMAZ; yürütücü sahte runner ile test edilir.
"""
import copy
import json
from pathlib import Path

import pytest

from qit_solver import p5_s2e_design as d
from qit_solver import p5_s3b_readiness as r

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "reports" / "p5_s2e_experiment_manifest.json"
PILOT = ROOT / "reports" / "p5_s3a_pilot.json"
UNGEN = "ra_s2e_small_high_s101"


@pytest.fixture(scope="module")
def manifest():
    return r.load_manifest(MANIFEST)


@pytest.fixture(scope="module")
def rows(manifest):
    return r.expand_matrix(manifest)


def fake_runner(row):
    return {"run_key": row["run_key"], "arm": row["arm"], "solver": row["solver"], "status": "OPTIMAL", "error_class": "NONE",
            "objective": 1.0}


# ---- manifest / matris ----------------------------------------------------------------
def test_manifest_sha_verified_and_tamper_detected(tmp_path, manifest):
    bad = copy.deepcopy(manifest)
    bad["design"]["repetitions"] = 6
    p = tmp_path / "m.json"
    p.write_text(json.dumps(bad))
    with pytest.raises(ValueError, match="SHA-256"):
        r.load_manifest(p)
    assert d.build_manifest()["manifest_sha256"] == manifest["manifest_sha256"]


def test_matrix_is_720_unique_consistent(manifest, rows):
    a = r.audit_matrix(manifest, rows)
    assert len(rows) == 720 and a["ok"], a["problems"]
    assert a["by_arm"] == {"A2_matched_lns": 270, "A_core": 360, "B_quantum_small": 90}
    assert a["by_seed"] == {"42": 240, "101": 240, "20261104": 240} and a["unique_instances"] == 24
    assert all(x["budget_kind"] == d.BUDGETS[x["solver"]]["kind"] for x in rows)
    assert not any(x["arm"] == "C_walltime" for x in rows)


def test_audit_detects_missing_reference_and_duplicates(manifest, rows):
    no_ref = [x for x in rows if not (x["solver"] == d.SOLVER_CP_SAT and x["arm"] == "A_core" and x["tier"] == "core_low" and x["seed"] == 42)]
    assert not r.audit_matrix(manifest, no_ref, expected_runs=len(no_ref))["ok"]
    assert not r.audit_matrix(manifest, rows + [rows[0]])["ok"]
    wrong = [dict(x, budget_kind="seconds") if x["solver"] == "lns_qaoa" else x for x in rows]
    assert not r.audit_matrix(manifest, wrong)["ok"]


def test_execution_order_deterministic_and_complete(rows):
    o1, o2 = r.execution_order(rows, 7), r.execution_order(list(reversed(rows)), 7)
    assert o1 == o2 and {x["run_key"] for x in o1} == {x["run_key"] for x in rows}


# ---- destek / uygunluk ----------------------------------------------------------------
def test_support_audit_finds_ungeneratable_small_high_s101(rows):
    s = r.audit_support(rows)
    assert set(s["ungeneratable_instances"]) == {UNGEN} and s["ungeneratable_runs"] == 15
    assert s["executable_runs"] == 705 and not s["unsupported_cells"] and not s["limit_violations"]
    assert s["max_qubits_observed"] <= 16


def test_support_limits_reject_out_of_scope():
    n = r.negative_probes()
    assert n["all_rejected"]
    assert n["quantum_local@n10"] == "NOT_SUPPORTED" and n["adaptive_lns@n4"] == "NOT_APPLICABLE"
    assert n["lns_qaoa@shots_over_max"] == "NOT_SUPPORTED"


def test_excluding_ungeneratable_gives_clean_705(manifest):
    alt = r.expand_matrix(manifest, exclude_instances=[UNGEN])
    a = r.audit_matrix(manifest, alt, expected_runs=705)
    assert a["ok"] and r.audit_support(alt)["ok"]


# ---- kaynak tahmini -------------------------------------------------------------------
def test_estimate_uses_measured_pilot_and_reports_uncertainty(rows):
    pilot = json.loads(PILOT.read_text())["results"]
    e = r.estimate_resources(rows, pilot)
    assert e["wall_seconds"]["typical"] <= e["wall_seconds"]["conservative"] <= e["wall_seconds"]["structural_worst_all_timeouts"]
    assert e["wall_seconds"]["structural_worst_all_timeouts"] == 720 * 30
    assert e["memory"]["vm_peak_max_observed_mb"] < 512 and e["cpu_cores_in_use"] == 1
    assert e["uncertainty"] and e["probe_only_solvers"] == ["adaptive_lns"]


def test_estimate_without_data_falls_back_to_timeout(rows):
    e = r.estimate_resources(rows, [])
    assert e["wall_seconds"]["typical"] == 720 * 30


# ---- checkpoint -----------------------------------------------------------------------
def mk(path, rows, **kw):
    return r.CheckpointStore(path, "a" * 64, r.matrix_digest(rows), **kw)


def test_resume_and_rerun_safe(tmp_path, rows):
    sub = rows[:40]
    calls = []

    def runner(row):
        calls.append(row["run_key"])
        return fake_runner(row)

    with mk(tmp_path / "c.jsonl", sub) as s:
        rep = r.run_resumable(sub, s, 1, max_runs=15, runner=runner)
    assert rep["executed"] == 15 and rep["remaining"] == 25
    with mk(tmp_path / "c.jsonl", sub) as s:   # kesinti sonrası yeniden aç
        assert len(s.records) == 15
        rep = r.run_resumable(sub, s, 1, runner=runner)
    assert rep["executed"] == 25 and rep["remaining"] == 0 and len(set(calls)) == 40 == len(calls)
    with mk(tmp_path / "c.jsonl", sub) as s:   # tekrar çalıştırma: hiçbir şey koşmaz
        assert r.run_resumable(sub, s, 1, runner=runner)["executed"] == 0
    assert len(calls) == 40


def test_duplicate_record_ignored(tmp_path, rows):
    sub = rows[:3]
    with mk(tmp_path / "c.jsonl", sub) as s:
        assert s.add("k", {"v": 1}) and not s.add("k", {"v": 2})
        assert s.records["k"] == {"v": 1}
    with mk(tmp_path / "c.jsonl", sub) as s:
        assert s.records == {"k": {"v": 1}}


def test_manifest_or_matrix_mismatch_refused(tmp_path, rows):
    with mk(tmp_path / "c.jsonl", rows[:3]):
        pass
    with pytest.raises(r.CheckpointError, match="manifest"):
        r.CheckpointStore(tmp_path / "c.jsonl", "b" * 64, r.matrix_digest(rows[:3])).open()
    with pytest.raises(r.CheckpointError, match="matris"):
        r.CheckpointStore(tmp_path / "c.jsonl", "a" * 64, r.matrix_digest(rows[:4])).open()
    with pytest.raises(r.CheckpointError, match="matris"):
        mk(tmp_path / "c.jsonl", rows[:3], exclusions=["x"]).open()


def test_torn_tail_recovered_but_middle_corruption_fails_closed(tmp_path, rows):
    p = tmp_path / "c.jsonl"
    with mk(p, rows[:3]) as s:
        s.add("k1", {"v": 1})
        s.add("k2", {"v": 2})
    good = p.read_bytes()
    p.write_bytes(good + b'{"k": "k3", "sha": "zz", "r": {"v"')   # yırtık kuyruk (kesinti)
    with mk(p, rows[:3]) as s:
        assert set(s.records) == {"k1", "k2"} and s.truncated_tail
        s.add("k3", {"v": 3})
    with mk(p, rows[:3]) as s:
        assert set(s.records) == {"k1", "k2", "k3"}
    lines = p.read_bytes().split(b"\n")
    lines[1] = lines[1].replace(b'"v": 1', b'"v": 9')   # ortada içerik değişti → SHA uyuşmaz
    p.write_bytes(b"\n".join(lines))
    with pytest.raises(r.CheckpointError, match="bozuk"):
        mk(p, rows[:3]).open()


def test_single_writer_lock(tmp_path, rows):
    with mk(tmp_path / "c.jsonl", rows[:3]):
        with pytest.raises(r.CheckpointError, match="kilitli"):
            mk(tmp_path / "c.jsonl", rows[:3]).open()
    with mk(tmp_path / "c.jsonl", rows[:3]):   # kilit serbest kalınca yeniden açılır
        pass


def test_rlimit_unapplied_is_fail_closed_and_not_recorded(tmp_path, rows):
    sub = rows[:3]
    with mk(tmp_path / "c.jsonl", sub) as s:
        with pytest.raises(r.CheckpointError, match="RLIMIT"):
            r.run_resumable(sub, s, 1, runner=lambda row: {**fake_runner(row), "error_class": "RLIMIT_UNAPPLIED"})
        assert s.records == {}


def test_run_one_rejects_bad_rlimit_without_starting_worker(rows):
    row = next(x for x in rows if x["solver"] == "cp_sat" and x["tier"] == "core_low")
    rec = r.run_one(row, rlimit_as_mb=0, worker_cmd=["/nonexistent-worker"])
    assert rec["error_class"] == "RLIMIT_UNAPPLIED" and rec["run_key"] == row["run_key"]


def test_decide_blocked_on_ungeneratable_and_ready_when_clean(manifest, rows):
    pilot = json.loads(PILOT.read_text())["results"]
    est = r.estimate_resources(rows, pilot)
    a = r.audit_matrix(manifest, rows)
    sup = r.audit_support(rows)
    v = r.decide(manifest_ok=True, matrix_audit=a, support=sup, estimate=est, rlimit_ok=True, resume_ok=True)
    assert v["decision"] == "BLOCKED" and any(UNGEN in b for b in v["blockers"])
    alt = r.expand_matrix(manifest, exclude_instances=[UNGEN])
    v2 = r.decide(manifest_ok=True, matrix_audit=r.audit_matrix(manifest, alt, expected_runs=705), support=r.audit_support(alt),
                  estimate=r.estimate_resources(alt, pilot), rlimit_ok=True, resume_ok=True)
    assert v2["decision"] == "READY", v2["blockers"]
