"""Quality-gate evidence and production/reference separation."""

import json
from types import SimpleNamespace

import pytest

from qit_solver import QuantumLocalAdapter, solve
from qit_solver.exceptions import SolverExecutionError
from qit_solver.quantum_encoding import encode_problem
from qit_solver.quantum_quality import (
    DECISIONS, decision_gate, optimality_gap, quality_fixtures, run_quality_suite,
)
from qit_solver.quantum_search import quantum_candidate
from qit_solver.validator import validate_candidate_solution


@pytest.fixture(scope="module")
def report():
    return run_quality_suite()


def test_structural_fixture_suite():
    fixtures = quality_fixtures()
    assert len(fixtures) == 8
    assert {p.problem_id for p in fixtures} == {
        "easy_uncongested", "capacity_constrained", "eligibility_constrained",
        "drop_enabled", "drop_disabled", "near_optimal", "tied_optima", "global_constraint",
    }
    assert any(p.drop_enabled for p in fixtures)
    assert any(not p.drop_enabled for p in fixtures)
    assert any(p.task_eligibility for p in fixtures)
    global_case = fixtures[-1]
    assert sum(1 for t in global_case.tasks if min(global_case.get_eligible_options(t), key=lambda r: global_case.get_cost(t, r)) == "R1") > global_case.capacities["R1"]


def test_fixed_and_grid_are_deterministic():
    problem = quality_fixtures()[0]
    for config in ({"quantum_strategy": "fixed", "shots": 64, "seed": 21},
                   {"quantum_strategy": "parameter_search", "shots": 64, "seed": 21},
                   {"shots": 64, "seed": 21}):
        a = QuantumLocalAdapter().solve(problem, config)
        b = QuantumLocalAdapter().solve(problem, config)
        assert a.assignment == b.assignment
        assert a.solver_reported_objective == b.solver_reported_objective
        assert {k: v for k, v in a.metadata.items() if "time" not in k} == {k: v for k, v in b.metadata.items() if "time" not in k}
        assert validate_candidate_solution(problem, a).is_feasible
        assert a.metadata["selected_gamma"] is not None
        assert a.metadata["total_shots"] == a.metadata["parameter_configurations_evaluated"] * 64
        assert a.metadata["circuit_executions"] == a.metadata["parameter_configurations_evaluated"]
    assert QuantumLocalAdapter().solve(problem, {"shots": 64}).metadata["strategy"] == "parameter_search"
    assert QuantumLocalAdapter().solve(problem, {"quantum_strategy": "fixed", "shots": 64}).metadata["strategy"] == "fixed"


@pytest.mark.parametrize("config,phrase", [
    ({"quantum_strategy": "parameter_search", "max_parameter_evaluations": 3}, "parameter evaluation budget"),
    ({"quantum_strategy": "parameter_search", "shots": 100, "max_total_shots": 399}, "total quantum shot budget"),
    ({"shots": 0}, "shots must"),
    ({"quantum_strategy": "parameter_search", "gamma_grid": []}, "parameter grids"),
    ({"quantum_strategy": "parameter_search", "gamma_grid": [0.2, 0.2]}, "duplicate"),
])
def test_budget_rejected_before_execution(monkeypatch, config, phrase):
    import qit_solver.quantum_search as search
    monkeypatch.setattr(search, "execute_local_quantum_pipeline", lambda *a, **k: pytest.fail("circuit executed"))
    with pytest.raises(SolverExecutionError, match=phrase):
        quantum_candidate(quality_fixtures()[0], config)


def test_production_does_not_query_reference_solvers(monkeypatch):
    import qit_solver.adapter as adapter
    monkeypatch.setattr(adapter, "solve_exact_reference", lambda *a, **k: pytest.fail("exact called"))
    monkeypatch.setattr(adapter, "solve_classical_heuristic", lambda *a, **k: pytest.fail("classical called"))
    candidate = adapter.QuantumLocalAdapter().solve(quality_fixtures()[0], {
        "quantum_strategy": "parameter_search", "shots": 64,
    })
    assert validate_candidate_solution(quality_fixtures()[0], candidate).is_feasible
    assert "optimum" not in candidate.metadata
    assert "exact_objective" not in candidate.metadata


def test_invalid_samples_excluded_and_validator_ranks(monkeypatch):
    import qit_solver.quantum_search as search
    problem = quality_fixtures()[0]
    encoding = encode_problem(problem)
    def bits(assignment):
        values = ["0"] * encoding.num_logical_variables
        for i, pair in enumerate(encoding.var_map):
            if assignment.get(pair[0]) == pair[1]:
                values[i] = "1"
        return "".join(reversed(values))
    best = bits({"A": "R1", "B": "R2"})
    worse = bits({"A": "R2", "B": "R1"})
    invalid = "0" * encoding.num_logical_variables
    monkeypatch.setattr(search, "execute_local_quantum_pipeline", lambda *a, **k: SimpleNamespace(
        backend_type="fake", counts={invalid: 50, worse: 40, best: 10}))
    candidate = quantum_candidate(problem, {"quantum_strategy": "fixed", "shots": 100})
    assert candidate.assignment == {"A": "R1", "B": "R2"}
    assert candidate.solver_reported_objective == 2.0
    assert candidate.metadata["strategy"] == "fixed"
    assert candidate.metadata["structurally_valid_samples"] == 50
    assert candidate.metadata["independently_feasible_candidates"] == 50
    assert candidate.metadata["selected_sample_count"] == 10

    candidate_default = quantum_candidate(problem, {"shots": 100})
    assert candidate_default.assignment == {"A": "R1", "B": "R2"}
    assert candidate_default.solver_reported_objective == 2.0
    assert candidate_default.metadata["strategy"] == "parameter_search"
    assert candidate_default.metadata["structurally_valid_samples"] == 200
    assert candidate_default.metadata["independently_feasible_candidates"] == 200


def test_failed_configuration_is_visible(monkeypatch):
    import qit_solver.quantum_search as search
    original = search.execute_local_quantum_pipeline
    def sometimes_fails(*args, **kwargs):
        if kwargs["gamma"] == 0.7:
            raise RuntimeError("simulator failure")
        return original(*args, **kwargs)
    monkeypatch.setattr(search, "execute_local_quantum_pipeline", sometimes_fails)
    candidate = quantum_candidate(quality_fixtures()[0], {"quantum_strategy": "parameter_search", "shots": 64})
    meta = candidate.metadata
    assert meta["failed_parameter_configurations"] == 2
    assert meta["total_shots"] == 128
    assert meta["requested_total_shots"] == 256
    assert [x["termination_reason"] for x in meta["parameter_results"]] == [
        "completed", "completed", "execution_failed", "execution_failed",
    ]


def test_failed_quantum_fixture_remains_in_report(monkeypatch):
    import qit_solver.quantum_search as search
    monkeypatch.setattr(search, "execute_local_quantum_pipeline",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("simulator failure")))
    result = run_quality_suite(quality_fixtures()[:1], shots=16)
    row = result.fixtures[0]
    assert row["fixed_quantum"]["objective"] is None
    assert row["optimized_quantum"]["objective"] is None
    assert row["fixed_quantum"]["gap"]["absolute"] is None
    assert result.decision == "REWORK_REQUIRED"


def test_gap_zero_and_negative():
    assert optimality_gap(4, 2) == {"absolute": 2, "relative": 1}
    assert optimality_gap(2, 0) == {"absolute": 2, "relative": None}
    assert optimality_gap(-2, -4) == {"absolute": 2, "relative": None}


def test_reference_runs_after_quantum(monkeypatch):
    import qit_solver.quantum_quality as quality
    order = []
    original_quantum = quality.QuantumLocalAdapter.solve
    original_exact = quality.ExactReferenceAdapter.solve
    original_classical = quality.ClassicalHeuristicAdapter.solve
    def q(self, *a, **k):
        order.append("quantum")
        return original_quantum(self, *a, **k)
    def e(self, *a, **k):
        order.append("exact")
        return original_exact(self, *a, **k)
    def c(self, *a, **k):
        order.append("classical")
        return original_classical(self, *a, **k)
    monkeypatch.setattr(quality.QuantumLocalAdapter, "solve", q)
    monkeypatch.setattr(quality.ExactReferenceAdapter, "solve", e)
    monkeypatch.setattr(quality.ClassicalHeuristicAdapter, "solve", c)
    run_quality_suite(quality_fixtures()[:1], shots=32)
    assert order == ["quantum", "quantum", "exact", "classical"]


def test_report_metrics_and_aggregate(report):
    data = report.to_dict()
    json.dumps(data)
    assert len(data["fixtures"]) == 8
    for row in data["fixtures"]:
        assert row["exact"]["valid_solution"]
        for name in ("classical", "fixed_quantum", "optimized_quantum"):
            item = row[name]
            assert item["gap"]["absolute"] == item["objective"] - row["exact"]["objective"]
        for name, evaluations in (("fixed_quantum", 1), ("optimized_quantum", 4)):
            item = row[name]
            assert item["parameter_evaluations"] == evaluations
            assert item["total_quantum_shots"] == evaluations * 128
            assert 0 <= item["optimal_hit_probability"] <= item["feasible_rate"] <= 1
    for name in ("classical", "fixed_quantum", "optimized_quantum"):
        summary = data["aggregate"][name]
        rows = [x[name] for x in data["fixtures"]]
        assert summary["valid_solution_rate"] == sum(x["valid_solution"] for x in rows) / 8
        assert summary["exact_optimum_hit_rate"] == sum(x["exact_optimum_hit"] for x in rows) / 8
        assert summary["mean_absolute_gap"] == 0
        assert summary["median_absolute_gap"] == 0
    assert sum(data["aggregate"][k] for k in ("improvements", "regressions", "ties")) == 8


def test_report_reproducible(report):
    assert report.to_dict() == run_quality_suite().to_dict()


def test_gate_is_evidence_driven(report):
    assert report.decision in DECISIONS
    assert report.decision == "EXPERIMENTAL_ONLY"
    aggregate = dict(report.aggregate)
    aggregate.update(improvements=1, regressions=0)
    assert decision_gate(aggregate) == "PROMISING_FOR_HARDWARE_EXPERIMENT"
    aggregate["optimized_quantum"] = dict(aggregate["optimized_quantum"], valid_solution_rate=0.5)
    assert decision_gate(aggregate) == "EXPERIMENTAL_ONLY"
    aggregate["quantum_execution_failures"] = 1
    assert decision_gate(aggregate) == "REWORK_REQUIRED"


def test_synthetic_aggregate_gap_and_change_counts(monkeypatch):
    import qit_solver.quantum_quality as quality
    original = quality._quantum_metrics
    calls = iter([4.0, 3.0, 3.0, 4.0, 3.0, 3.0])
    def metrics(*args):
        item = original(*args)
        objective = next(calls)
        item["objective"] = objective
        item["gap"] = quality.optimality_gap(objective, args[2])
        item["exact_optimum_hit"] = objective == args[2]
        return item
    monkeypatch.setattr(quality, "_quantum_metrics", metrics)
    result = quality.run_quality_suite(quality_fixtures()[:3], shots=16)
    assert result.aggregate["improvements"] == 1
    assert result.aggregate["regressions"] == 1
    assert result.aggregate["ties"] == 1
    # Exact objectives are 2, 3, 2, so fixed gaps are 2, 0, 1.
    assert result.aggregate["fixed_quantum"]["mean_absolute_gap"] == 1
    assert result.aggregate["fixed_quantum"]["median_absolute_gap"] == 1


def test_explicit_strategy_through_service():
    result = solve(quality_fixtures()[0], solver_id="quantum_local", quantum_config={
        "quantum_strategy": "parameter_search", "shots": 64,
    })
    assert result.metadata["strategy"] == "parameter_search"
    assert result.metadata["parameter_configurations_evaluated"] == 4


def test_default_strategy_is_parameter_search():
    result = solve(quality_fixtures()[0], solver_id="quantum_local", quantum_config={"shots": 64})
    assert result.metadata["strategy"] == "parameter_search"
    assert result.metadata["parameter_configurations_evaluated"] == 4


def test_explicit_fixed_strategy_through_service():
    result = solve(quality_fixtures()[0], solver_id="quantum_local", quantum_config={
        "quantum_strategy": "fixed", "shots": 64,
    })
    assert result.metadata["strategy"] == "fixed"
    assert result.metadata["parameter_configurations_evaluated"] == 1
