"""External JSON problem support for the isolated offline benchmark."""
import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

from qit_solver import benchmark
from qit_solver.exceptions import ProblemValidationError, SolverExecutionError

ROOT = Path(__file__).resolve().parents[1]
ALLOCATION = ROOT / "examples" / "resource_allocation_sample.json"
SCHEDULING = ROOT / "examples" / "parallel_machine_scheduling_sample.json"


def _cli(*args):
    return subprocess.run([sys.executable, "-m", "qit_solver.benchmark", *args], cwd=ROOT,
                          capture_output=True, text=True, timeout=120)


def test_cli_e2e_real_allocation_example_classical_and_quantum(tmp_path):
    out = tmp_path / "benchmark_result.json"
    proc = _cli("--problem", str(ALLOCATION), "--solvers", "exact_reference,classical_heuristic,quantum_local",
                "--repeats", "3", "--output", str(out))
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(out.read_text())
    raw = json.loads(ALLOCATION.read_text())
    assert payload["instance_sha256"] == hashlib.sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()
    assert len(payload["records"]) == 9
    for row in payload["records"]:
        for key in ("instance_sha256", "solver", "objective", "feasible", "wall_seconds", "seed", "evidence_class", "status", "reason"):
            assert key in row
    summary = {s["solver"]: s for s in payload["summary"]}
    assert summary["exact_reference"]["success_rate"] == 1.0
    assert summary["classical_heuristic"]["success_rate"] == 1.0
    assert all(r["evidence_class"] == "VALIDATED_PROVEN_OPTIMAL" for r in payload["records"] if r["solver"] == "exact_reference")
    assert summary["classical_heuristic"]["gap_to_proven_exact"] == 0.0
    quantum = [r for r in payload["records"] if r["solver"] == "quantum_local"]
    assert len(quantum) == 3
    # A weaker quantum objective must surface as a positive gap rather than be hidden.
    if summary["quantum_local"]["objective"] is not None:
        assert summary["quantum_local"]["gap_to_proven_exact"] == summary["quantum_local"]["objective"] - summary["exact_reference"]["objective"]
        assert all(r["evidence_class"] == "VALIDATED_FEASIBLE_LOCAL_SIMULATOR" for r in quantum if r["status"] == "SUCCESS")
    assert all(s["deterministic"] for s in payload["summary"])


def test_same_seed_and_config_reproduce_results(tmp_path):
    def outcome(name):
        payload, _ = benchmark.run_external(ALLOCATION, ["classical_heuristic", "quantum_local"], tmp_path / name,
                                            20261008, 3, 30, 120, 768)
        return [(r["solver"], r["status"], r["objective"], r["signature"]) for r in payload["records"]]
    assert outcome("a.json") == outcome("b.json")


def test_scheduling_example_reports_quantum_as_unsupported(tmp_path):
    payload, target = benchmark.run_external(SCHEDULING, ["classical_heuristic", "quantum_local"], tmp_path, 1, 3, 30, 120, 768)
    assert target == tmp_path / "external_benchmark.json"
    statuses = {r["solver"]: r["status"] for r in payload["records"]}
    assert statuses == {"classical_heuristic": "SUCCESS", "quantum_local": "UNSUPPORTED"}
    assert all(r["evidence_class"] == "NO_VALID_SOLUTION" for r in payload["records"] if r["solver"] == "quantum_local")


@pytest.mark.parametrize("content", ["{not json", "[1, 2]",
                                     json.dumps({"problem_id": "x", "problem_type": "constrained_resource_allocation",
                                                 "tasks": ["A"], "resources": ["R"], "capacities": {"R": -1},
                                                 "cost_matrix": {"A": {"R": 1}}}),
                                     json.dumps({"problem_id": "x", "problem_type": "unknown_family"})])
def test_malformed_problem_is_rejected_without_output(tmp_path, content):
    bad = tmp_path / "bad.json"
    bad.write_text(content)
    out = tmp_path / "out.json"
    with pytest.raises(ProblemValidationError):
        benchmark.run_external(bad, ["classical_heuristic"], out, 1, 3, 5, 10, 256)
    proc = _cli("--problem", str(bad), "--output", str(out))
    assert proc.returncode == 2 and "error:" in proc.stderr
    assert not out.exists()


def test_unknown_or_misplaced_solvers_are_rejected(tmp_path):
    with pytest.raises(SolverExecutionError):
        benchmark.run_external(ALLOCATION, ["missing_solver"], tmp_path / "o.json", 1, 3, 5, 10, 256)
    assert _cli("--solvers", "exact_reference").returncode == 2


def test_worker_never_records_invalid_solver_output_as_success(monkeypatch, capsys):
    raw = json.loads(ALLOCATION.read_text())

    class Tampered:
        def to_dict(self):
            # Over-capacity assignment with a fabricated objective.
            return {"assignment": {t: "Worker2" for t in raw["tasks"]}, "solver_reported_objective": 0.0,
                    "solver_status": "SUCCESS"}

    monkeypatch.setattr(benchmark, "solve", lambda *args, **kwargs: Tampered())
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"problem": raw, "solver": "classical_heuristic", "seed": 7})))
    benchmark.worker()
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "INVALID"
    assert result["objective"] is None and result["signature"] is None
    assert result["feasible"] is False
    assert benchmark.evidence_class("classical_heuristic", result | {"proof_status": "NONE"}) == "NO_VALID_SOLUTION"


def test_problem_set_combines_instances_into_json_and_markdown(tmp_path):
    fixture = tmp_path / "global_constraint.json"
    from qit_solver.quantum_quality import quality_fixtures
    fixture.write_text(json.dumps(next(p for p in quality_fixtures() if p.problem_id == "global_constraint").to_dict()))
    out = tmp_path / "set.json"
    proc = _cli("--problem", str(fixture), "--problem", str(ALLOCATION),
                "--solvers", "exact_reference,classical_heuristic,quantum_local", "--output", str(out))
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(out.read_text())
    assert [i["problem_id"] for i in payload["instances"]] == ["global_constraint", "example_resource_allocation_01"]
    first, second = payload["instances"]
    assert (first["tasks"], first["logical_variables"], first["feasible_assignment_count"]) == (3, 6, 3)
    assert (second["tasks"], second["logical_variables"], second["feasible_assignment_count"]) == (4, 11, 20)
    for inst in payload["instances"]:
        assert len(inst["records"]) == 9
        assert {s["solver"]: s for s in inst["summary"]}["classical_heuristic"]["gap_to_proven_exact"] == 0.0
    markdown = out.with_suffix(".md").read_text()
    assert markdown.count("| global_constraint |") == 3 and markdown.count("| example_resource_allocation_01 |") == 3
    assert "VALIDATED_PROVEN_OPTIMAL" in markdown


def test_problem_set_rejects_bad_member_before_running_anything(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    out = tmp_path / "set.json"
    proc = _cli("--problem", str(ALLOCATION), "--problem", str(bad), "--output", str(out))
    assert proc.returncode == 2 and "error:" in proc.stderr
    assert not out.exists() and not out.with_suffix(".md").exists()


def test_large_instance_skips_exact_and_quantum_without_counting_success(tmp_path):
    raw = next(raw for raw, _, _ in benchmark.datasets(benchmark.SEED) if raw["problem_id"].startswith("allocation-25-10"))
    path = tmp_path / "large.json"
    path.write_text(json.dumps(raw))
    payload, _ = benchmark.run_external(path, ["exact_reference", "classical_heuristic", "quantum_local"], tmp_path, 1, 3, 30, 120, 768)
    assert payload["feasible_assignment_count"] is None
    status = {s["solver"]: s["success_rate"] for s in payload["summary"]}
    assert status == {"exact_reference": 0.0, "classical_heuristic": 1.0, "quantum_local": 0.0}
    assert all(r["status"] == "UNSUPPORTED" and r["evidence_class"] == "NO_VALID_SOLUTION"
               for r in payload["records"] if r["solver"] != "classical_heuristic")
    assert {s["solver"]: s for s in payload["summary"]}["classical_heuristic"]["gap_to_proven_exact"] is None
