"""Deterministic N=3 Resource Allocation fixture and exact classical reference.

Instance Definition:
- 3 Tasks: T0, T1, T2
- 3 Resources: R1, R2, R3, plus DROP
- Choices per task: {R1, R2, R3, DROP}
- Capacities: C(R1)=1, C(R2)=1, C(R3)=1, C(DROP)=inf
- Heterogeneous Costs:
    T0: R1=2, R2=5, R3=7, DROP=10
    T1: R1=3, R2=4, R3=6, DROP=9
    T2: R1=5, R2=3, R3=2, DROP=8
- Genuine capacity competition:
    T0 and T1 both have minimal cost on R1 (2 and 3 respectively).
    Since C(R1)=1, both cannot be assigned to R1 simultaneously.
    Unconstrained minimum assignment ('R1', 'R1', 'R3') has raw cost 7,
    which is strictly infeasible.
    Constrained optimum assignment is ('R1', 'R2', 'R3') with raw cost 8.
- No resource-permutation symmetry:
    Cost profiles and task affinities are strictly asymmetric across resources.
"""

from __future__ import annotations

import hashlib
import itertools
import json
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

OPTIONS = ("R1", "R2", "R3", "DROP")
RESOURCES = ("R1", "R2", "R3")

COST_MATRIX: Dict[int, Dict[str, int]] = {
    0: {"R1": 2, "R2": 5, "R3": 7, "DROP": 10},
    1: {"R1": 3, "R2": 4, "R3": 6, "DROP": 9},
    2: {"R1": 5, "R2": 3, "R3": 2, "DROP": 8},
}

CAPACITIES: Dict[str, int] = {
    "R1": 1,
    "R2": 1,
    "R3": 1,
}

P_CAP = 10.0
P_STRUCT = 15.0


@dataclass(frozen=True)
class ClassicalEvaluationResult:
    assignment: Tuple[str, str, str]
    raw_cost: int
    capacity_violations: int
    is_feasible: bool
    penalized_cost: float


def evaluate_assignment(
    assignment: Tuple[str, str, str],
    p_cap: float = P_CAP,
) -> ClassicalEvaluationResult:
    """Evaluate raw cost, capacity violations, feasibility, and penalized cost."""
    raw_cost = sum(COST_MATRIX[t][assignment[t]] for t in range(3))
    counts = {r: 0 for r in RESOURCES}
    for opt in assignment:
        if opt in counts:
            counts[opt] += 1

    capacity_violations = 0
    for r in RESOURCES:
        c = counts[r]
        if c > CAPACITIES[r]:
            capacity_violations += c * (c - 1) // 2

    is_feasible = (capacity_violations == 0)
    penalized_cost = float(raw_cost) + p_cap * float(capacity_violations)

    return ClassicalEvaluationResult(
        assignment=assignment,
        raw_cost=raw_cost,
        capacity_violations=capacity_violations,
        is_feasible=is_feasible,
        penalized_cost=penalized_cost,
    )


def enumerate_all_assignments() -> List[ClassicalEvaluationResult]:
    """Enumerate all 4^3 = 64 assignments classically."""
    results: List[ClassicalEvaluationResult] = []
    for a in itertools.product(OPTIONS, repeat=3):
        results.append(evaluate_assignment(a))
    return results


def get_fixture_metadata() -> dict:
    """Return canonical metadata and fixture digest."""
    all_evals = enumerate_all_assignments()
    feasible_evals = [e for e in all_evals if e.is_feasible]
    infeasible_evals = [e for e in all_evals if not e.is_feasible]

    feasible_evals.sort(key=lambda e: (e.raw_cost, e.assignment))
    optimum = feasible_evals[0]

    data = {
        "problem_id": "resource-allocation-n3",
        "num_tasks": 3,
        "resources": list(RESOURCES),
        "options": list(OPTIONS),
        "cost_matrix": COST_MATRIX,
        "capacities": CAPACITIES,
        "p_cap": P_CAP,
        "p_struct": P_STRUCT,
        "total_assignments": len(all_evals),
        "feasible_count": len(feasible_evals),
        "infeasible_count": len(infeasible_evals),
        "feasible_fraction": len(feasible_evals) / len(all_evals),
        "optimum_assignment": list(optimum.assignment),
        "optimum_cost": optimum.raw_cost,
    }
    canonical_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
    fixture_digest = hashlib.sha256(canonical_bytes).hexdigest()
    data["fixture_digest"] = fixture_digest
    return data
