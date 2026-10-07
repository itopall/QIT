"""Small deterministic quality gate for local QAOA sampling."""

from __future__ import annotations

import json
import statistics
from dataclasses import dataclass
from typing import Any

from qit_solver.adapter import ClassicalHeuristicAdapter, ExactReferenceAdapter, QuantumLocalAdapter
from qit_solver.constants import DEFAULT_EXACT_SAFETY_GUARD
from qit_solver.exceptions import SolverExecutionError
from qit_solver.model import ResourceAllocationProblem
from qit_solver.quantum_decoding import decode_quantum_sample
from qit_solver.quantum_encoding import encode_problem
from qit_solver.selector import compute_exact_search_space
from qit_solver.validator import validate_candidate_solution

DECISIONS = ("PROMISING_FOR_HARDWARE_EXPERIMENT", "EXPERIMENTAL_ONLY", "REWORK_REQUIRED")


def quality_fixtures() -> list[ResourceAllocationProblem]:
    """Eight small, structurally distinct resource allocation cases."""
    def case(name, costs, capacities, *, drop=False, penalties=None, eligibility=None):
        tasks = list(costs)
        resources = list(capacities)
        return ResourceAllocationProblem(
            problem_id=name, problem_type="constrained_resource_allocation",
            tasks=tasks, resources=resources, capacities=capacities,
            cost_matrix=costs, drop_enabled=drop, drop_penalties=penalties,
            task_eligibility=eligibility,
        )
    return [
        case("easy_uncongested", {"A": {"R1": 1, "R2": 5}, "B": {"R1": 5, "R2": 1}}, {"R1": 2, "R2": 2}),
        case("capacity_constrained", {"A": {"R1": 1, "R2": 4}, "B": {"R1": 1, "R2": 2}}, {"R1": 1, "R2": 1}),
        case("eligibility_constrained", {"A": {"R1": 1, "R2": 4}, "B": {"R1": 2, "R2": 1}}, {"R1": 1, "R2": 2}, eligibility={"A": ["R1"], "B": ["R1", "R2"]}),
        case("drop_enabled", {"A": {"R1": 5}, "B": {"R1": 1}}, {"R1": 1}, drop=True, penalties={"A": 2, "B": 8}),
        case("drop_disabled", {"A": {"R1": 2, "R2": 1}, "B": {"R1": 1, "R2": 4}}, {"R1": 1, "R2": 1}),
        case("near_optimal", {"A": {"R1": 1, "R2": 1.1}, "B": {"R1": 1.1, "R2": 1}}, {"R1": 1, "R2": 1}),
        case("tied_optima", {"A": {"R1": 1, "R2": 1}, "B": {"R1": 1, "R2": 1}}, {"R1": 1, "R2": 1}),
        case("global_constraint", {"A": {"R1": 0, "R2": 5}, "B": {"R1": 0, "R2": 2}, "C": {"R1": 0, "R2": 3}}, {"R1": 2, "R2": 1}),
    ]


def optimality_gap(objective: float | None, optimum: float | None) -> dict[str, float | None]:
    if objective is None or optimum is None:
        return {"absolute": None, "relative": None}
    gap = objective - optimum
    # A percentage requires a strictly positive reference objective.
    return {"absolute": gap, "relative": gap / optimum if optimum > 0 else None}


def _summary(results: list[dict[str, Any]], label: str) -> dict[str, Any]:
    gaps = [r[label]["gap"]["absolute"] for r in results if r[label]["gap"]["absolute"] is not None]
    valid = sum(r[label]["valid_solution"] for r in results)
    hits = sum(r[label]["exact_optimum_hit"] for r in results)
    return {
        "fixtures": len(results), "valid_solution_rate": valid / len(results),
        "exact_optimum_hit_rate": hits / len(results),
        "mean_absolute_gap": statistics.mean(gaps) if gaps else None,
        "median_absolute_gap": statistics.median(gaps) if gaps else None,
        "gap_sample_count": len(gaps),
    }


def _quantum_metrics(problem, candidate, exact_objective):
    meta = candidate.metadata or {}
    report = validate_candidate_solution(problem, candidate)
    valid = report.is_feasible and report.is_structurally_valid and report.recalculated_objective is not None
    encoding = encode_problem(problem)
    optimal_hits = 0
    for counts in meta.get("sample_counts_by_configuration", []):
        for bitstring, count in counts.items():
            assignment = decode_quantum_sample(bitstring, problem, encoding)
            if assignment is None:
                continue
            checked = validate_candidate_solution(problem, assignment)
            if checked.is_feasible and checked.recalculated_objective == exact_objective:
                optimal_hits += count
    total_shots = meta.get("total_shots", 0)
    objective = report.recalculated_objective if valid else None
    return {
        "valid_solution": bool(valid), "objective": objective,
        "gap": optimality_gap(objective, exact_objective),
        "exact_optimum_hit": bool(valid and objective == exact_objective),
        "feasible_rate": meta.get("feasible_sample_rate", 0.0),
        "structurally_valid_rate": meta.get("structurally_valid_sample_rate", 0.0),
        "optimal_hit_count": optimal_hits,
        "optimal_hit_probability": optimal_hits / total_shots if total_shots else 0.0,
        "best_feasible_candidate_count": meta.get("selected_sample_count", 0),
        "best_feasible_candidate_probability": meta.get("selected_probability", 0.0),
        "unique_feasible_assignments": meta.get("unique_feasible_assignments", 0),
        "selected_gamma": meta.get("selected_gamma"), "selected_beta": meta.get("selected_beta"),
        "parameter_evaluations": meta.get("parameter_configurations_evaluated", 0),
        "total_quantum_shots": total_shots, "budget": {
            "shots_per_configuration": meta.get("shots_per_configuration"),
            "circuit_executions": meta.get("circuit_executions"),
            "max_parameter_evaluations": meta.get("max_parameter_evaluations"),
            "max_total_shots": meta.get("max_total_shots"),
        },
        "termination_reason": meta.get("termination_reason"),
        "seed": meta.get("seed"), "backend": meta.get("backend_type"),
        "validation_status": report.validation_status,
    }


@dataclass(frozen=True)
class QuantumQualityReport:
    benchmark_id: str
    fixtures: list[dict[str, Any]]
    aggregate: dict[str, Any]
    decision: str
    reproducibility: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {"benchmark_id": self.benchmark_id, "fixtures": self.fixtures,
                "aggregate": self.aggregate, "decision": self.decision,
                "reproducibility": self.reproducibility}


def decision_gate(aggregate: dict[str, Any]) -> str:
    if aggregate.get("quantum_execution_failures", 0):
        return "REWORK_REQUIRED"
    optimized = aggregate["optimized_quantum"]
    classical = aggregate["classical"]
    if (optimized["valid_solution_rate"] == 1.0
            and optimized["exact_optimum_hit_rate"] >= 0.875
            and optimized["mean_absolute_gap"] <= classical["mean_absolute_gap"]
            and aggregate["regressions"] == 0
            and aggregate["improvements"] >= 1):
        return "PROMISING_FOR_HARDWARE_EXPERIMENT"
    return "EXPERIMENTAL_ONLY"


def run_quality_suite(fixtures=None, *, shots=128, seed=20261005, gamma_grid=(0.2, 0.7), beta_grid=(0.4, 0.8)) -> QuantumQualityReport:
    fixtures = list(quality_fixtures() if fixtures is None else fixtures)
    if not fixtures:
        raise ValueError("quality suite needs at least one fixture")
    quantum = QuantumLocalAdapter()
    rows = []
    for problem in fixtures:
        if compute_exact_search_space(problem) > DEFAULT_EXACT_SAFETY_GUARD:
            raise SolverExecutionError("benchmark exact safety guard exceeded")
        if not quantum.can_solve(problem).can_solve:
            raise SolverExecutionError("benchmark quantum qubit limit exceeded")
        common = {"shots": shots, "seed": seed}
        # Both quantum candidates exist before reference solvers can be invoked.
        fixed = quantum.solve(problem, {**common, "quantum_strategy": "fixed"})
        optimized = quantum.solve(problem, {**common, "quantum_strategy": "parameter_search",
                                            "gamma_grid": gamma_grid, "beta_grid": beta_grid})
        exact = ExactReferenceAdapter().solve(problem)
        classical = ClassicalHeuristicAdapter().solve(problem)
        exact_report = validate_candidate_solution(problem, exact)
        classical_report = validate_candidate_solution(problem, classical)
        if not exact_report.is_feasible or exact_report.recalculated_objective is None:
            raise SolverExecutionError("exact benchmark reference failed independent validation")
        optimum = exact_report.recalculated_objective
        classical_valid = classical_report.is_feasible and classical_report.recalculated_objective is not None
        classical_obj = classical_report.recalculated_objective if classical_valid else None
        rows.append({
            "problem_id": problem.problem_id,
            "exact": {"valid_solution": True, "objective": optimum, "gap": optimality_gap(optimum, optimum),
                      "exact_optimum_hit": True, "budget": exact.metadata},
            "classical": {"valid_solution": bool(classical_valid), "objective": classical_obj,
                          "gap": optimality_gap(classical_obj, optimum),
                          "exact_optimum_hit": bool(classical_valid and classical_obj == optimum),
                          "budget": classical.metadata},
            "fixed_quantum": _quantum_metrics(problem, fixed, optimum),
            "optimized_quantum": _quantum_metrics(problem, optimized, optimum),
        })
    aggregate = {name: _summary(rows, name) for name in ("classical", "fixed_quantum", "optimized_quantum")}
    aggregate["quantum_execution_failures"] = sum(
        item["termination_reason"] in ("partial_execution_failure", "all_executions_failed")
        for row in rows for item in (row["fixed_quantum"], row["optimized_quantum"])
    )
    changes = []
    for row in rows:
        a, b = row["fixed_quantum"]["objective"], row["optimized_quantum"]["objective"]
        changes.append("tie" if a == b else "improvement" if b is not None and (a is None or b < a) else "regression")
    aggregate.update({"improvements": changes.count("improvement"), "regressions": changes.count("regression"),
                      "ties": changes.count("tie")})
    return QuantumQualityReport(
        benchmark_id="qit-local-qaoa-quality-v1", fixtures=rows, aggregate=aggregate,
        decision=decision_gate(aggregate),
        reproducibility={"seed": seed, "shots_per_configuration": shots,
                         "gamma_grid": list(gamma_grid), "beta_grid": list(beta_grid),
                         "simulator_semantics": "AerSimulator seeded counts are reproducible with the same Qiskit Aer version and environment"},
    )


if __name__ == "__main__":
    print(json.dumps(run_quality_suite().to_dict(), indent=2))
