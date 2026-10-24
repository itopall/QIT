"""Certified LP lower bound: soundness, failure statuses and benchmark integration."""
import json
import random
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import scipy.optimize

from qit_solver import benchmark
from qit_solver.exceptions import ProblemValidationError, SolverExecutionError
from qit_solver.lower_bound import RELATIVE_TOLERANCE, gap_fields, lagrangian_bound, lp_lower_bound
from qit_solver.model import ResourceAllocationProblem, parse_problem_dict
from qit_solver.quantum_quality import quality_fixtures
from qit_solver.service import solve

ROOT = Path(__file__).resolve().parents[1]
ALLOCATION = ROOT / "examples" / "resource_allocation_sample.json"
SCHEDULING = ROOT / "examples" / "parallel_machine_scheduling_sample.json"


def _random_problem(rng, index):
    """Draw until the canonical model accepts the instance (it rejects some trivially impossible ones)."""
    while True:
        try:
            return _draw_problem(rng, index)
        except ProblemValidationError:
            continue


def _draw_problem(rng, index):
    tasks = [f"T{i}" for i in range(rng.randint(2, 6))]
    resources = [f"R{i}" for i in range(rng.randint(1, 3))]
    drop = rng.random() < 0.5
    options = resources + (["DROP"] if drop else [])
    eligibility = {t: sorted(rng.sample(options, rng.randint(1, len(options)))) for t in tasks}
    costs = {t: {o: round(rng.uniform(-5, 50), 3) for o in eligibility[t]} for t in tasks}
    capacities = {r: rng.randint(0, len(tasks)) for r in resources}
    return ResourceAllocationProblem(problem_id=f"random-{index}", problem_type="constrained_resource_allocation",
                                     tasks=tasks, resources=resources, capacities=capacities, cost_matrix=costs,
                                     drop_enabled=drop, task_eligibility=eligibility)


def _exact(problem):
    try:
        return solve(problem, solver_id="exact_reference").recalculated_objective
    except Exception:
        return None


def _small_problems():
    yield from quality_fixtures()
    yield parse_problem_dict(json.loads(ALLOCATION.read_text()))
    yield parse_problem_dict(next(raw for raw, _, _ in benchmark.datasets(benchmark.SEED) if raw["problem_id"].startswith("allocation-10-5")))
    rng = random.Random(20261023)
    for index in range(60):
        yield _random_problem(rng, index)


def test_lp_bound_never_exceeds_exact_optimum_on_small_instances():
    checked = infeasible = 0
    for problem in _small_problems():
        optimum = _exact(problem)
        bound = lp_lower_bound(problem)
        if optimum is None:
            # No integer solution: the bound may be infeasible or a finite value, but must not invent gaps.
            assert bound["bound_status"] in ("LP_INFEASIBLE", "CERTIFIED"), bound
            infeasible += 1
            continue
        assert bound["bound_status"] == "CERTIFIED", (problem.problem_id, bound)
        assert bound["lower_bound"] <= optimum + RELATIVE_TOLERANCE * max(1.0, abs(optimum)), problem.problem_id
        checked += 1
    assert checked >= 40


def test_lagrangian_certificate_is_sound_for_arbitrary_multipliers():
    rng = random.Random(7)
    for index in range(40):
        problem = _random_problem(rng, index)
        optimum = _exact(problem)
        if optimum is None:
            continue
        multipliers = {r: rng.uniform(0, 30) for r in problem.resources}
        assert float(lagrangian_bound(problem, multipliers)) <= optimum + 1e-9
        # Negative multipliers are clipped, never used to inflate the bound.
        assert lagrangian_bound(problem, {r: -1e6 for r in problem.resources}) == lagrangian_bound(problem, {})


def test_infeasible_and_unsupported_problems_report_no_bound():
    raw = next(raw for raw, expected, _ in benchmark.datasets(benchmark.SEED) if expected == "INFEASIBLE")
    bound = lp_lower_bound(parse_problem_dict(raw))
    assert bound["bound_status"] == "LP_INFEASIBLE" and bound["lower_bound"] is None
    assert gap_fields(100.0, bound) == {"gap_to_lower_bound": None, "gap_to_lower_bound_status": "UNAVAILABLE", "gap_percent": None}
    schedule = lp_lower_bound(parse_problem_dict(json.loads(SCHEDULING.read_text())))
    assert schedule["bound_status"] == "UNSUPPORTED" and schedule["lower_bound"] is None


@pytest.mark.parametrize("status,expected", [(1, "TIMEOUT"), (2, "LP_INFEASIBLE"), (3, "LP_UNBOUNDED"), (4, "NUMERICAL_ERROR")])
def test_highs_failure_statuses_are_reported_separately(monkeypatch, status, expected):
    monkeypatch.setattr(scipy.optimize, "linprog", lambda *a, **k: SimpleNamespace(status=status, success=False, message="forced"))
    bound = lp_lower_bound(parse_problem_dict(json.loads(ALLOCATION.read_text())))
    assert bound["bound_status"] == expected and bound["lower_bound"] is None


def test_inaccurate_lp_duals_still_yield_a_valid_but_flagged_bound(monkeypatch):
    problem = parse_problem_dict(json.loads(ALLOCATION.read_text()))
    # Fabricated LP value far above the optimum with useless duals: the certificate must not trust it.
    monkeypatch.setattr(scipy.optimize, "linprog", lambda *a, **k: SimpleNamespace(
        status=0, success=True, message="ok", fun=1000.0, ineqlin=SimpleNamespace(marginals=[5.0, 5.0])))
    bound = lp_lower_bound(problem)
    assert bound["bound_status"] == "CERTIFIED_WEAKER_THAN_LP"
    assert bound["lower_bound"] <= _exact(problem)
    assert bound["certificate_gap"] > 0


def test_gap_fields_only_when_meaningful():
    assert gap_fields(None, {"lower_bound": 10.0}) == {"gap_to_lower_bound": None, "gap_to_lower_bound_status": "UNAVAILABLE", "gap_percent": None}
    assert gap_fields(12.0, {"lower_bound": 10.0}) == {"gap_to_lower_bound": 2.0, "gap_to_lower_bound_status": "COMPUTED", "gap_percent": 20.0}
    assert gap_fields(3.0, {"lower_bound": 0.0}) == {"gap_to_lower_bound": 3.0, "gap_to_lower_bound_status": "COMPUTED", "gap_percent": None}
    assert gap_fields(-1.0, {"lower_bound": -4.0})["gap_percent"] is None


def test_benchmark_lower_bound_fields_for_large_instance(tmp_path):
    raw = next(raw for raw, _, _ in benchmark.datasets(benchmark.SEED) if raw["problem_id"].startswith("allocation-25-10"))
    path = tmp_path / "large.json"
    path.write_text(json.dumps(raw))
    payload, _ = benchmark.run_external(path, ["exact_reference", "classical_heuristic"], tmp_path, 1, 3, 30, 120, 768, lower_bound=True)
    bound = payload["lower_bound_result"]
    assert bound["bound_status"] == "CERTIFIED" and bound["process_wall_seconds"] is not None
    summary = {s["solver"]: s for s in payload["summary"]}
    heuristic = summary["classical_heuristic"]
    assert heuristic["objective"] >= heuristic["lower_bound"]
    assert heuristic["gap_to_lower_bound"] == heuristic["objective"] - heuristic["lower_bound"]
    assert heuristic["gap_percent"] == pytest.approx(100 * heuristic["gap_to_lower_bound"] / heuristic["lower_bound"])
    # The bound is never presented as an exact optimum.
    assert summary["exact_reference"]["objective"] is None and summary["exact_reference"]["gap_to_lower_bound"] is None
    assert heuristic["gap_to_proven_exact"] is None


def test_bound_above_validated_objective_is_flagged_and_produces_no_gap(tmp_path, monkeypatch):
    monkeypatch.setattr(benchmark, "_isolated_lower_bound", lambda raw, timeout, memory_mb: {
        "lower_bound": 999.0, "lower_bound_method": "test", "bound_status": "CERTIFIED", "reason": None})
    payload, _ = benchmark.run_external(ALLOCATION, ["classical_heuristic"], tmp_path, 1, 3, 30, 120, 768, lower_bound=True)
    assert payload["lower_bound_result"]["bound_status"] == "CONTRADICTED"
    assert payload["lower_bound_result"]["rejected_lower_bound"] == 999.0
    row = payload["summary"][0]
    assert row["lower_bound"] is None and row["gap_to_lower_bound"] is None and row["gap_percent"] is None


def test_bound_worker_timeout_is_reported_without_bound():
    raw = json.loads(ALLOCATION.read_text())
    bound = benchmark._isolated_lower_bound(raw, 0.001, 256)
    assert bound["bound_status"] == "TIMEOUT" and bound["lower_bound"] is None


def test_lower_bound_is_opt_in_and_requires_problem(tmp_path):
    payload, _ = benchmark.run_external(ALLOCATION, ["classical_heuristic"], tmp_path, 1, 3, 30, 120, 768)
    assert "lower_bound_result" not in payload and "bound_status" not in payload["summary"][0]
    proc = subprocess.run([sys.executable, "-m", "qit_solver.benchmark", "--lower-bound"], cwd=ROOT,
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 2 and "require --problem" in proc.stderr


def test_lower_bound_rejects_insufficient_memory_mb_512(tmp_path):
    out = tmp_path / "out_512.json"
    with pytest.raises(SolverExecutionError, match="--lower-bound requires memory_mb >= 768"):
        benchmark.run_external(ALLOCATION, ["classical_heuristic"], out, 1, 3, 5, 20, 512, lower_bound=True)
    proc = subprocess.run([sys.executable, "-m", "qit_solver.benchmark", "--problem", str(ALLOCATION),
                          "--lower-bound", "--memory-mb", "512", "--output", str(out)],
                          cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 2 and "--lower-bound requires --memory-mb >= 768" in proc.stderr
    assert not out.exists()


def test_lower_bound_accepts_protective_memory_mb_768(tmp_path):
    out = tmp_path / "out_768.json"
    proc = subprocess.run([sys.executable, "-m", "qit_solver.benchmark", "--problem", str(ALLOCATION),
                          "--solvers", "classical_heuristic", "--lower-bound", "--memory-mb", "768",
                          "--repeats", "3", "--timeout", "30", "--total", "120", "--output", str(out)],
                          cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(out.read_text())
    assert payload["lower_bound_result"]["bound_status"] == "CERTIFIED"
    assert payload["lower_bound_result"]["lower_bound"] == 14.0
