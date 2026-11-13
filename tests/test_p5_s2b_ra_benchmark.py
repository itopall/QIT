"""P5/S2-b (Issue #166): kaynak atama alt-süreç benchmark işçisi hedefli testleri."""
import csv
import io
import json
import sys
from dataclasses import asdict

import pytest

from qit_solver import p5_benchmark as pb
from qit_solver import p5_ra_benchmark as ra
from qit_solver.model import parse_problem_dict
from qit_solver.scaling_generator import generate_scaling_instance


def _cfg(n=4, band="LOW", seed=42):
    return ra.RAInstanceConfig(f"t_n{n}_{band.lower()}_s{seed}", "small", n, band, seed)


def _run(solver, cfg=None, budget=0.5, spec_extra=None):
    cfg = cfg or _cfg()
    spec = {"config": asdict(cfg), "solver": solver, "budget_seconds": budget}
    spec.update(spec_extra or {})
    raw = pb.run_isolated(spec, budget + 30, worker_cmd=ra._worker_cmd())
    return cfg, raw, ra.build_ra_record(cfg, solver, 1, budget, raw)


# ---- matris / destek / bütçe ---------------------------------------------------------

def test_small_matrix_scope():
    m = ra.build_small_ra_matrix()
    assert len(m) == 6 and {c.seed for c in m} == {42, 101, 20261104}
    assert {c.scale_tier for c in m} == {"small"}
    for c in m:
        p = parse_problem_dict(generate_scaling_instance(c.num_tasks, c.pressure_band, c.seed, c.instance_id))
        assert p.problem_type == "constrained_resource_allocation"
        assert sum(len(p.get_eligible_options(t)) for t in p.tasks) <= 24


def test_support_excludes_lns_quantum_and_wrong_family():
    p = parse_problem_dict(generate_scaling_instance(4, "LOW", 42))
    for s in ("quantum_local", "adaptive_lns", "lns_qaoa", "quantum_raw"):
        assert "desteklenmeyen" in ra.check_ra_solver_support(s, p)
    assert all(ra.check_ra_solver_support(s, p) is None for s in ra.RA_SOLVERS)
    assert set(ra.RA_SOLVERS) == {"cp_sat", "classical_heuristic", "exact_reference"}
    sched = parse_problem_dict(json.load(open("examples/parallel_machine_scheduling_sample.json")))
    assert "kaynak atama değil" in ra.check_ra_solver_support("cp_sat", sched)


def test_exact_support_limit(monkeypatch):
    p = parse_problem_dict(generate_scaling_instance(6, "MED", 42))
    assert ra.check_ra_solver_support("exact_reference", p) is None
    monkeypatch.setattr("qit_solver.constants.DEFAULT_EXACT_SEARCH_SPACE_LIMIT", 10)
    assert "sınırı" in ra.check_ra_solver_support("exact_reference", p)


def test_budget_kinds_not_mixed():
    assert ra.budget_descriptor("cp_sat", 0.5)[:2] == (0.5, "seconds")
    sec, kind, note = ra.budget_descriptor("classical_heuristic", 0.5)
    assert (sec, kind) == (pb.NOT_APPLICABLE, "steps") and "500" in note
    assert ra.budget_descriptor("exact_reference", 0.5)[:2] == (pb.NOT_APPLICABLE, "none")


# ---- gerçek alt-süreç koşuları ---------------------------------------------------------

@pytest.mark.parametrize("solver,status,evidence,kind", [
    ("cp_sat", "OPTIMAL", "PROVEN_MODEL_OPTIMUM", "seconds"),
    ("exact_reference", "OPTIMAL", "EXHAUSTIVE_REFERENCE_OPTIMUM", "none"),
    ("classical_heuristic", "FEASIBLE", "NOT_PROVEN", "steps"),
])
def test_real_subprocess_record(solver, status, evidence, kind):
    cfg, raw, rec = _run(solver)
    assert raw["exit_code"] == 0 and rec.error_class == "NONE"
    assert rec.schema_version == "p5_s2.v1" and rec.problem_family == "constrained_resource_allocation"
    assert rec.objective_name == "total_cost" and rec.seed == 42 and rec.qubits == pb.NOT_APPLICABLE
    assert (rec.status, rec.optimality_evidence, rec.budget_kind) == (status, evidence, kind)
    assert rec.validation_status == "VALID" and isinstance(rec.objective, float)
    assert rec.memory_scope == "CHILD_PROCESS_VMHWM"
    assert rec.peak_rss_mb > 1 and rec.peak_vm_mb >= rec.peak_rss_mb
    assert rec.exit_code == 0 and f"seed={cfg.seed}" in rec.notes


def test_common_objective_matches_across_solvers():
    objs = {s: _run(s)[2].objective for s in ra.RA_SOLVERS}
    assert len(set(objs.values())) == 1  # küçük örnekte üçü de aynı total_cost


def test_input_rejected_is_classified():
    bad = {"problem_id": "bad", "problem_type": "constrained_resource_allocation", "tasks": []}
    _, raw, rec = _run("cp_sat", spec_extra={"problem_dict": bad})
    assert rec.status == "VALIDATION_ERROR" and rec.error_class == "INPUT_REJECTED"
    assert rec.objective == pb.NOT_MEASURED and rec.validation_status == pb.NOT_MEASURED
    assert rec.exit_code == 0


def test_validation_mismatch_in_worker(monkeypatch, capsys):
    from qit_solver import validator as v
    real = v.validate_candidate_solution

    def fake(problem, cand):
        r = real(problem, cand)
        import dataclasses
        return dataclasses.replace(r, validation_status="INVALID", error_messages=["zorla"])

    monkeypatch.setattr(v, "validate_candidate_solution", fake)
    spec = {"config": asdict(_cfg()), "solver": "cp_sat", "budget_seconds": 0.5}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(spec)))
    assert ra._worker_main() == 0
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["status"] == "VALIDATION_ERROR" and out["error_class"] == "VALIDATION_MISMATCH"
    assert out["optimality_evidence"] == "NOT_PROVEN"


def test_objective_inconsistency_is_rejected(monkeypatch, capsys):
    from qit_solver import adapter as ad
    from qit_solver.validator import CandidateAssignment
    real = ad.CPSATSolverAdapter.solve

    def lying(self, problem, config=None):
        c = real(self, problem, config)
        return CandidateAssignment(c.assignment, c.solver_reported_objective + 1.0, c.solver_id, "OPTIMAL", c.metadata)

    monkeypatch.setattr(ad.CPSATSolverAdapter, "solve", lying)
    spec = {"config": asdict(_cfg()), "solver": "cp_sat", "budget_seconds": 0.5}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(spec)))
    ra._worker_main()
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["status"] == "VALIDATION_ERROR" and out["error_class"] == "VALIDATION_MISMATCH"


# ---- timeout / çıkış kodu --------------------------------------------------------------

def test_timeout_is_killed_and_classified():
    cfg = _cfg()
    raw = pb.run_isolated({}, 0.3, worker_cmd=[sys.executable, "-c", "import time; time.sleep(30)"])
    rec = ra.build_ra_record(cfg, "cp_sat", 1, 0.5, raw)
    assert raw["timed_out"] and raw["signal"] == 9
    assert (rec.status, rec.error_class, rec.exit_code) == ("ERROR", "TIMEOUT", "SIGNAL_9")
    assert rec.objective == pb.NOT_MEASURED and rec.peak_vm_mb == pb.NOT_MEASURED
    assert rec.budget_kind == "seconds" and rec.wall_seconds < 10


def test_nonzero_exit_without_output_is_crash():
    cfg = _cfg()
    raw = pb.run_isolated({}, 20, worker_cmd=[sys.executable, "-c", "import sys; sys.exit(3)"])
    rec = ra.build_ra_record(cfg, "classical_heuristic", 1, 0.5, raw)
    assert raw["exit_code"] == 3 and raw["returncode"] == 3
    assert (rec.error_class, rec.exit_code, rec.status) == ("CRASH", 3, "ERROR")
    assert rec.peak_vm_mb == pb.NOT_MEASURED and rec.budget_kind == "steps"
    assert rec.budget_seconds == pb.NOT_APPLICABLE


def test_signal_exit_is_crash():
    cfg = _cfg()
    code = "import os, signal; os.kill(os.getpid(), signal.SIGSEGV)"
    raw = pb.run_isolated({}, 20, worker_cmd=[sys.executable, "-c", code])
    rec = ra.build_ra_record(cfg, "exact_reference", 1, 0.5, raw)
    assert raw["signal"] == 11 and raw["returncode"] == -11
    assert rec.error_class == "CRASH" and rec.exit_code == "SIGNAL_11" and rec.budget_kind == "none"


def test_memory_error_in_stderr_is_oom():
    cfg = _cfg()
    code = "import sys; sys.stderr.write('MemoryError'); sys.exit(1)"
    raw = pb.run_isolated({}, 20, worker_cmd=[sys.executable, "-c", code])
    assert ra.build_ra_record(cfg, "cp_sat", 1, 0.5, raw).error_class == "OOM"


# ---- uçtan uca, dışa aktarım, S1 uyumu ------------------------------------------------

def test_end_to_end_tiny_run_and_exports(tmp_path):
    cfgs = [_cfg(4, "LOW", 42)]
    res = ra.run_ra_benchmark(cfgs, repetitions=2, budget_seconds=0.5)
    recs = res["results"]
    assert len(recs) == 6 and {r["schema_version"] for r in recs} == {"p5_s2.v1"}
    assert sorted(r["execution_order"] for r in recs) == list(range(1, 7))
    assert res["repeatability"]["pairs_compared"] == 3 and not res["repeatability"]["differing"]
    assert res["reference_comparison"]["optimal_claim_mismatches"] == []
    assert not any(r["status"] == "OPTIMAL" and r["solver"] == "classical_heuristic" for r in recs)
    ra.export_json(res, tmp_path / "r.json")
    ra.export_csv(recs, tmp_path / "r.csv")
    md = ra.generate_markdown_report(res)
    assert "LNS ve quantum_local bu çalışmada ÇALIŞTIRILMADI" in md and "kuantum avantajı" not in md.lower()
    rows = list(csv.DictReader(open(tmp_path / "r.csv", encoding="utf-8")))
    assert tuple(rows[0].keys()) == pb.CSV_COLUMNS_S2
    assert json.load(open(tmp_path / "r.json"))["metadata"]["schema_version"] == "p5_s2.v1"


def test_unsupported_record_and_csv_formula_guard(tmp_path):
    cfg = _cfg()
    rec = ra.build_ra_unsupported_record(cfg, "exact_reference", 1, 0.5, "=tehlikeli")
    assert rec.status == pb.NOT_SUPPORTED and rec.problem_family == "constrained_resource_allocation"
    ra.export_csv([rec.to_dict()], tmp_path / "u.csv")
    row = next(csv.DictReader(open(tmp_path / "u.csv", encoding="utf-8")))
    assert row["notes"].startswith("'=")


def test_s1_schema_and_scheduling_path_unchanged():
    assert pb.SCHEMA_VERSION == "p5_s1.v1"
    assert pb.CSV_COLUMNS_S2[: len(pb.CSV_COLUMNS)] == pb.CSV_COLUMNS
    assert pb.RunRecord.__dataclass_fields__.keys() < pb.RunRecordS2.__dataclass_fields__.keys()
    assert pb.SOLVER_CP_SAT == ra.SOLVER_CP_SAT
