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
OLD_SHA = "f4d0b9d1e83c61b9a19180752cc339ded9da6e7beaec70f41e4e6743a103c0c3"
OLD_UNGEN = "ra_s2e_small_high_s101"
NEW_SEED = 8020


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
    assert a["by_seed_slot"] == {"42": 240, "101": 240, "20261104": 240} and a["unique_instances"] == 24
    assert a["by_seed"] == {"42": 240, "101": 225, "20261104": 240, str(NEW_SEED): 15}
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
def test_all_720_runs_generatable_and_supported(rows):
    s = r.audit_support(rows)
    assert s["ok"], (s["ungeneratable_instances"], s["unsupported_cells"], s["limit_violations"])
    assert s["ungeneratable_runs"] == 0 and s["executable_runs"] == 720 and s["generated_instances"] == 24
    assert s["max_qubits_observed"] <= 16
    assert all(i["problem_type"] == "constrained_resource_allocation" for i in s["instances"].values())
    assert s["instances"]["ra_s2e_small_high_s%d" % NEW_SEED]["pressure_band"] == "HIGH"
    assert s["instances"]["ra_s2e_small_high_s%d" % NEW_SEED]["num_variables"] <= 16


def test_old_seed_still_fails_and_new_seed_selection_is_deterministic(manifest):
    from qit_solver.scaling_generator import generate_scaling_instance
    with pytest.raises(RuntimeError):
        generate_scaling_instance(4, "HIGH", 101, "x")
    sel = d.select_replacement_seed("small_high", 101, [42, 101, 20261104])
    assert sel == manifest["design"]["seed_replacements"][0]["selection"] and sel["selected"] == NEW_SEED
    assert sel["trace"][0]["accepted"] and len(sel["trace"]) == 1


def test_only_small_high_slot101_changed(manifest, rows):
    changed = {(x["tier"], x["seed_slot"], x["seed"]) for x in rows if x["seed"] != x["seed_slot"]}
    assert changed == {("small_high", 101, NEW_SEED)}
    assert sum(1 for x in rows if x["seed"] != x["seed_slot"]) == 15      # 3 çözücü × 5 tekrar
    assert not any(x["instance_id"] == OLD_UNGEN for x in rows)
    # Aynı örnekte tüm çözücüler (eşleşen kayıtlar) birlikte güncellendi.
    assert {x["solver"] for x in rows if x["instance_id"] == "ra_s2e_small_high_s%d" % NEW_SEED} == \
        {"cp_sat", "classical_heuristic", "quantum_local"}


def test_audit_detects_seed_slot_inconsistency(manifest, rows):
    bad = [dict(x, seed=101) if x["seed"] == NEW_SEED and x["solver"] == "cp_sat" else x for x in rows]
    assert not r.audit_matrix(manifest, bad)["ok"]


def test_support_limits_reject_out_of_scope():
    n = r.negative_probes()
    assert n["all_rejected"]
    assert n["quantum_local@n10"] == "NOT_SUPPORTED" and n["adaptive_lns@n4"] == "NOT_APPLICABLE"
    assert n["lns_qaoa@shots_over_max"] == "NOT_SUPPORTED"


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


def test_checkpoint_rejects_old_manifest_and_resumes_with_new(tmp_path, manifest, rows):
    assert manifest["manifest_sha256"] != OLD_SHA
    old_rows = [dict(x) for x in rows[:6]]
    p = tmp_path / "c.jsonl"
    with r.CheckpointStore(p, OLD_SHA, r.matrix_digest(old_rows)) as s:      # eski manifestle yazılmış checkpoint
        s.add(old_rows[0]["run_key"], fake_runner(old_rows[0]))
    new = manifest["manifest_sha256"]
    with pytest.raises(r.CheckpointError, match="manifest"):
        r.CheckpointStore(p, new, r.matrix_digest(rows)).open()
    q = tmp_path / "new.jsonl"
    sub = rows[:30]
    with r.CheckpointStore(q, new, r.matrix_digest(sub)) as s:
        assert r.run_resumable(sub, s, 3, max_runs=10, runner=fake_runner)["executed"] == 10
    with r.CheckpointStore(q, new, r.matrix_digest(sub)) as s:
        rep = r.run_resumable(sub, s, 3, runner=fake_runner)
        assert rep["executed"] == 20 and rep["remaining"] == 0
    with r.CheckpointStore(q, new, r.matrix_digest(sub)) as s:
        assert r.run_resumable(sub, s, 3, runner=fake_runner)["executed"] == 0


def test_decide_ready_only_when_all_checks_pass(manifest, rows):
    pilot = json.loads(PILOT.read_text())["results"]
    est = r.estimate_resources(rows, pilot)
    a, sup = r.audit_matrix(manifest, rows), r.audit_support(rows)
    ok = dict(manifest_ok=True, matrix_audit=a, support=sup, estimate=est, rlimit_ok=True, resume_ok=True)
    assert r.decide(**ok)["decision"] == "READY"
    assert r.decide(**{**ok, "resume_ok": False})["decision"] == "BLOCKED"
    assert r.decide(**{**ok, "rlimit_ok": False})["decision"] == "BLOCKED"
    bad_sup = {**sup, "ungeneratable_instances": {"x": "e"}, "ungeneratable_runs": 1}
    assert r.decide(**{**ok, "support": bad_sup})["decision"] == "BLOCKED"
