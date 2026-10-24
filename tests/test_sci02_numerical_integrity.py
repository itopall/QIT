"""SCI-02: optimality gaps never show floating-point noise as a negative gap, and never hide real inconsistencies."""
import json
import math

import pytest

from qit_solver import benchmark
from qit_solver.lower_bound import RELATIVE_TOLERANCE, checked_gap, gap_fields


def _allocation(path, problem_id, costs, capacity):
    tasks = sorted(costs)
    path.write_text(json.dumps({"problem_id": problem_id, "problem_type": "constrained_resource_allocation",
                                "tasks": tasks, "resources": ["R"], "capacities": {"R": capacity},
                                "drop_enabled": False, "cost_matrix": {t: {"R": costs[t]} for t in tasks}}))
    return path


@pytest.mark.parametrize("objective,reference,expected", [
    (12.0, 10.0, (2.0, "COMPUTED")),
    (10.0, 10.0, (0.0, "COMPUTED")),
    (1.0 + 2 ** -52, 1.0, (2 ** -52, "COMPUTED")),          # tiny positive differences are kept, not rounded away
    (0.9999999999999999, 1.0, (0.0, "ZERO_WITHIN_TOLERANCE")),
    (1.0 - RELATIVE_TOLERANCE, 1.0, (0.0, "ZERO_WITHIN_TOLERANCE")),
    (1.0 - 2 * RELATIVE_TOLERANCE, 1.0, (None, "INCONSISTENT_NEGATIVE")),
    (9.0, 10.0, (None, "INCONSISTENT_NEGATIVE")),
    # The tolerance is relative to the reference magnitude, with an absolute floor of RELATIVE_TOLERANCE.
    (1e9 - 50.0, 1e9, (0.0, "ZERO_WITHIN_TOLERANCE")),
    (1e9 - 200.0, 1e9, (None, "INCONSISTENT_NEGATIVE")),
    (-RELATIVE_TOLERANCE / 2, 0.0, (0.0, "ZERO_WITHIN_TOLERANCE")),
    (-1e-3, 0.0, (None, "INCONSISTENT_NEGATIVE")),
    (-4.0, -5.0, (1.0, "COMPUTED")),
    (None, 1.0, (None, "UNAVAILABLE")),
    (1.0, None, (None, "UNAVAILABLE")),
    (math.nan, 1.0, (None, "NON_FINITE")),
    (1.0, math.nan, (None, "NON_FINITE")),
    (math.inf, 1.0, (None, "NON_FINITE")),
    (1.0, -math.inf, (None, "NON_FINITE")),
    (1.7e308, -1.7e308, (None, "NON_FINITE")),               # finite inputs whose difference overflows
])
def test_checked_gap_policy(objective, reference, expected):
    assert checked_gap(objective, reference) == expected


def test_gap_fields_zero_and_non_finite_references():
    assert gap_fields(0.0, {"lower_bound": 0.0}) == {"gap_to_lower_bound": 0.0, "gap_to_lower_bound_status": "COMPUTED", "gap_percent": None}
    assert gap_fields(0.9999999999999999, {"lower_bound": 1.0}) == {
        "gap_to_lower_bound": 0.0, "gap_to_lower_bound_status": "ZERO_WITHIN_TOLERANCE", "gap_percent": 0.0}
    for lower in (math.nan, math.inf):
        assert gap_fields(1.0, {"lower_bound": lower}) == {"gap_to_lower_bound": None, "gap_to_lower_bound_status": "NON_FINITE", "gap_percent": None}
    assert gap_fields(5.0, {"lower_bound": 7.0}) == {"gap_to_lower_bound": None, "gap_to_lower_bound_status": "INCONSISTENT_NEGATIVE", "gap_percent": None}


def test_float_summation_below_certified_bound_reports_zero_not_negative_gap(tmp_path):
    # L-2 reproduction: ten tasks costing 0.1 sum to 0.9999999999999999 in floats, while the certified bound is
    # rounded down from the exact rational sum (1.0000000000000000555...) to 1.0. Before SCI-02 both solvers
    # reported gap_to_lower_bound -1.11e-16 and gap_percent -1.11e-14.
    path = _allocation(tmp_path / "l2.json", "sci02-l2", {f"T{i}": 0.1 for i in range(10)}, 10)
    payload, target = benchmark.run_external(path, ["exact_reference", "classical_heuristic"], tmp_path, 1, 3, 30, 120, 768,
                                             lower_bound=True)
    bound = payload["lower_bound_result"]
    assert bound["bound_status"] == "CERTIFIED" and bound["lower_bound"] == 1.0
    summary = {s["solver"]: s for s in payload["summary"]}
    for row in summary.values():
        assert row["objective"] == 0.9999999999999999 < row["lower_bound"]
        assert row["gap_to_lower_bound"] == 0.0 and row["gap_percent"] == 0.0
        assert row["gap_to_lower_bound_status"] == "ZERO_WITHIN_TOLERANCE"
    heuristic = summary["classical_heuristic"]
    assert (heuristic["gap_to_proven_exact"], heuristic["gap_to_proven_exact_status"]) == (0.0, "COMPUTED")
    # SCI-01 evidence classes are unchanged: only the exact solver's own validated run is a proven optimum.
    assert {r["evidence_class"] for r in payload["records"] if r["solver"] == "exact_reference"} == {"VALIDATED_PROVEN_OPTIMAL"}
    assert {r["evidence_class"] for r in payload["records"] if r["solver"] == "classical_heuristic"} == {"VALIDATED_FEASIBLE_HEURISTIC"}
    assert "gap_to_proven_exact" not in summary["exact_reference"]
    # The written JSON is strict (no NaN/Infinity) and contains no negative gap.
    written = json.loads(target.read_text(), parse_constant=lambda c: pytest.fail(f"non-finite constant {c} in JSON"))
    gaps = [s[k] for s in written["summary"] for k in ("gap_to_lower_bound", "gap_percent", "gap_to_proven_exact") if s.get(k) is not None]
    assert gaps and all(g >= 0 for g in gaps)


def _fake_worker(objectives):
    def run(request, limit, memory_mb):
        solver = request["solver"]
        return {"status": "SUCCESS", "solver_status": "OPTIMAL" if solver == "exact_reference" else "FEASIBLE",
                "validator_status": "VALID", "objective": objectives[solver], "feasible": True,
                "signature": f"{solver}-sig", "reason": None, "wall_seconds": 0.001, "cpu_seconds": 0.001,
                "peak_memory_mb": 1.0, "process_wall_seconds": 0.01,
                "proof_status": "PROVEN_OPTIMAL" if solver == "exact_reference" else "NONE"}
    return run


def test_real_negative_gap_to_proven_exact_is_reported_as_inconsistency(tmp_path, monkeypatch):
    path = _allocation(tmp_path / "p.json", "sci02-neg", {"A": 1.0, "B": 2.0}, 2)
    monkeypatch.setattr(benchmark, "_run_worker", _fake_worker({"exact_reference": 10.0, "classical_heuristic": 9.0}))
    payload, target = benchmark.run_external_set([path], ["exact_reference", "classical_heuristic"], tmp_path, 1, 3, 30, 120, 768)
    heuristic = next(s for s in payload["instances"][0]["summary"] if s["solver"] == "classical_heuristic")
    assert heuristic["gap_to_proven_exact"] is None
    assert heuristic["gap_to_proven_exact_status"] == "INCONSISTENT_NEGATIVE"
    assert "INCONSISTENT (objective below proven optimum)" in target.with_suffix(".md").read_text()


def test_noise_below_proven_exact_is_zero_but_large_differences_are_not(tmp_path, monkeypatch):
    path = _allocation(tmp_path / "p.json", "sci02-noise", {"A": 1.0, "B": 2.0}, 2)
    monkeypatch.setattr(benchmark, "_run_worker", _fake_worker({"exact_reference": 3.0, "classical_heuristic": 3.0 - 4e-16}))
    payload, _ = benchmark.run_external(path, ["exact_reference", "classical_heuristic"], tmp_path, 1, 3, 30, 120, 768)
    heuristic = next(s for s in payload["summary"] if s["solver"] == "classical_heuristic")
    assert (heuristic["gap_to_proven_exact"], heuristic["gap_to_proven_exact_status"]) == (0.0, "ZERO_WITHIN_TOLERANCE")


def test_no_exact_optimum_means_no_gap_to_exact(tmp_path, monkeypatch):
    path = _allocation(tmp_path / "p.json", "sci02-noexact", {"A": 1.0, "B": 2.0}, 2)
    payload, _ = benchmark.run_external(path, ["classical_heuristic", "quantum_local"], tmp_path, 1, 3, 30, 120, 768)
    for row in payload["summary"]:
        assert (row["gap_to_proven_exact"], row["gap_to_proven_exact_status"]) == (None, "UNAVAILABLE")
    # An exact row without a PROVEN_OPTIMAL proof is not an optimum either.
    fake = _fake_worker({"exact_reference": 3.0, "classical_heuristic": 4.0})
    monkeypatch.setattr(benchmark, "_run_worker", lambda *a: fake(*a) | {"proof_status": "NONE"})
    payload, _ = benchmark.run_external(path, ["exact_reference", "classical_heuristic"], tmp_path, 1, 3, 30, 120, 768)
    heuristic = next(s for s in payload["summary"] if s["solver"] == "classical_heuristic")
    assert (heuristic["gap_to_proven_exact"], heuristic["gap_to_proven_exact_status"]) == (None, "UNAVAILABLE")


def test_objective_overflow_is_never_a_valid_result(tmp_path):
    path = _allocation(tmp_path / "huge.json", "sci02-huge", {"A": 1e308, "B": 1e308}, 2)
    payload, target = benchmark.run_external(path, ["exact_reference", "classical_heuristic"], tmp_path, 1, 3, 30, 120, 768,
                                             lower_bound=True)
    assert all(r["status"] != "SUCCESS" and r["objective"] is None for r in payload["records"])
    assert all(r["evidence_class"] == "NO_VALID_SOLUTION" for r in payload["records"])
    assert payload["lower_bound_result"]["lower_bound"] is None
    for row in payload["summary"]:
        assert row["gap_to_lower_bound"] is None and row["gap_percent"] is None and row.get("gap_to_proven_exact") is None
    json.loads(target.read_text(), parse_constant=lambda c: pytest.fail(f"non-finite constant {c} in JSON"))
