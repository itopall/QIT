"""Independent Classical Evaluator and Exact Reference Engine.

Provides:
- Independent decoding of candidate assignment bitstrings/tuples.
- Exact capacity feasibility and objective calculation.
- Exhaustive enumeration to verify exact optimum, unique assignment, degeneracy, and feasible fraction.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

OPTIONS = ("R1", "R2", "R3", "DROP")
RESOURCES = ("R1", "R2", "R3")


@dataclass(frozen=True)
class AssignmentEvaluation:
    assignment: Tuple[str, ...]
    raw_cost: int
    resource_usage: Dict[str, int]
    violations_by_resource: Dict[str, int]
    total_violations: int
    is_structurally_valid: bool
    is_feasible: bool
    penalized_cost: float


def decode_one_hot_bitstring_general(bitstring: str, num_tasks: int) -> Optional[Tuple[str, ...]]:
    """Decode general N-task one-hot bitstring into assignment tuple.

    Qiskit bitstring order is |q_{4N-1} ... q_0>.
    Returns None if structurally invalid.
    """
    expected_bits = 4 * num_tasks
    if len(bitstring) != expected_bits:
        raise ValueError(f"Expected {expected_bits}-bit string, got {len(bitstring)}")

    # Reverse so bits[q] is value of qubit q
    bits = [int(b) for b in reversed(bitstring)]

    assignment: List[str] = []
    for t in range(num_tasks):
        block = bits[4 * t : 4 * t + 4]
        if sum(block) != 1:
            return None  # Structurally invalid
        opt_idx = block.index(1)
        assignment.append(OPTIONS[opt_idx])

    return tuple(assignment)


def evaluate_assignment_general(
    assignment: Tuple[str, ...],
    num_tasks: int,
    costs: Dict[int, Dict[str, int]],
    capacities: Dict[str, int],
    p_cap: float = 10.0,
) -> AssignmentEvaluation:
    """Independently evaluate an assignment tuple."""
    if len(assignment) != num_tasks:
        raise ValueError(f"Expected {num_tasks} assignments, got {len(assignment)}")

    raw_cost = 0
    usage = {r: 0 for r in RESOURCES}
    for t in range(num_tasks):
        opt = assignment[t]
        raw_cost += costs[t][opt]
        if opt in usage:
            usage[opt] += 1

    violations = {}
    total_v = 0
    for r in RESOURCES:
        v = max(0, usage[r] - capacities[r])
        violations[r] = v
        total_v += v

    is_feasible = (total_v == 0)
    penalized_cost = float(raw_cost) + p_cap * float(total_v)

    return AssignmentEvaluation(
        assignment=assignment,
        raw_cost=raw_cost,
        resource_usage=usage,
        violations_by_resource=violations,
        total_violations=total_v,
        is_structurally_valid=True,
        is_feasible=is_feasible,
        penalized_cost=penalized_cost,
    )


def compute_exact_classical_reference(
    num_tasks: int,
    costs: Dict[int, Dict[str, int]],
    capacities: Dict[str, int],
    p_cap: float = 10.0,
) -> Dict[str, Any]:
    """Perform exhaustive classical search over all 4^N assignments."""
    all_evaluations: List[AssignmentEvaluation] = []
    feasible_evaluations: List[AssignmentEvaluation] = []

    for combo in itertools.product(OPTIONS, repeat=num_tasks):
        res = evaluate_assignment_general(combo, num_tasks, costs, capacities, p_cap)
        all_evaluations.append(res)
        if res.is_feasible:
            feasible_evaluations.append(res)

    total_states = len(all_evaluations)
    feasible_count = len(feasible_evaluations)
    phi_f = feasible_count / total_states

    if feasible_count == 0:
        raise RuntimeError("No feasible assignment found.")

    min_feas_cost = min(e.raw_cost for e in feasible_evaluations)
    optimal_evals = [e for e in feasible_evaluations if e.raw_cost == min_feas_cost]
    degeneracy = len(optimal_evals)
    best_opt_assignment = list(optimal_evals[0].assignment)

    return {
        "num_tasks": num_tasks,
        "total_states": total_states,
        "feasible_count": feasible_count,
        "feasible_fraction": phi_f,
        "exact_optimum_cost": min_feas_cost,
        "exact_optimum_assignment": best_opt_assignment,
        "optimum_degeneracy": degeneracy,
        "all_optimal_assignments": [list(e.assignment) for e in optimal_evals],
    }
