"""TASK_OPT_21A: Independent verification oracle for pilot validation.

Implements an independent test oracle for pilot-specific invariants that does
NOT call the internal solver-side helper functions, ensuring independent verification.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

from qit_solver.model import ResourceAllocationProblem


@dataclass
class OracleAuditResult:
    """Result of independent verification oracle audit."""

    is_valid: bool
    is_optimal_claim_valid: bool
    violations: List[str] = field(default_factory=list)
    calculated_objective: float = 0.0
    task_count: int = 0
    assigned_count: int = 0
    dropped_count: int = 0
    resource_task_counts: Dict[str, int] = field(default_factory=dict)
    resource_workloads: Dict[str, int] = field(default_factory=dict)
    skill_violations: int = 0
    capacity_violations: int = 0
    min_workload_violations: int = 0
    max_workload_violations: int = 0
    objective_match: bool = False
    details: Dict[str, Any] = field(default_factory=dict)


def verify_pilot_solution(
    problem: ResourceAllocationProblem,
    assignment: Dict[str, str],
    solver_reported_objective: Optional[float] = None,
    solver_status: Optional[str] = None,
    proven_optimality_status: Optional[str] = None,
    best_objective_bound: Optional[float] = None,
    optimality_gap: Optional[float] = None,
) -> OracleAuditResult:
    """Independently audit a solution against all problem constraints and proof claims."""
    violations: List[str] = []

    # 1. Assignment type and completeness
    if not isinstance(assignment, dict):
        violations.append(f"Assignment must be a dictionary, got {type(assignment).__name__}")
        return OracleAuditResult(is_valid=False, is_optimal_claim_valid=False, violations=violations)

    expected_tasks = set(problem.tasks)
    assigned_tasks = set(assignment.keys())

    missing = expected_tasks - assigned_tasks
    if missing:
        violations.append(f"Missing {len(missing)} task assignments: {sorted(missing)[:5]}...")

    unknown = assigned_tasks - expected_tasks
    if unknown:
        violations.append(f"Unknown {len(unknown)} tasks in assignment: {sorted(unknown)[:5]}...")

    # 2. Valid target options
    allowed_targets: Set[str] = set(problem.resources)
    if problem.drop_enabled:
        allowed_targets.add(problem.drop_option)

    for t, opt in assignment.items():
        if opt not in allowed_targets:
            violations.append(f"Task '{t}' assigned to invalid option '{opt}'")

    # 3. Check skill compatibility independently
    skill_violations = 0
    req_skills_map = problem.required_skills or {}
    avail_skills_map = problem.available_skills or {}

    for t, opt in assignment.items():
        if opt == problem.drop_option and problem.drop_enabled:
            continue
        if opt in problem.resources:
            t_req = set(req_skills_map.get(t, []))
            r_avail = set(avail_skills_map.get(opt, []))
            if not t_req.issubset(r_avail):
                skill_violations += 1
                violations.append(
                    f"Skill violation: task '{t}' requires {sorted(t_req)} but resource '{opt}' has {sorted(r_avail)}"
                )

    # 4. Resource count capacity
    resource_counts = {r: 0 for r in problem.resources}
    dropped_count = 0
    assigned_count = 0

    for t, opt in assignment.items():
        if opt == problem.drop_option and problem.drop_enabled:
            dropped_count += 1
        elif opt in resource_counts:
            resource_counts[opt] += 1
            assigned_count += 1

    capacity_violations = 0
    for r, count in resource_counts.items():
        cap = problem.capacities.get(r, 0)
        if count > cap:
            capacity_violations += (count - cap)
            violations.append(f"Capacity violation: resource '{r}' usage {count} exceeds capacity {cap}")

    # 5. Resource weighted workloads
    resource_workloads = {r: 0 for r in problem.resources}
    task_workload_map = problem.task_workload or {}

    for t, opt in assignment.items():
        if opt in resource_workloads:
            w = task_workload_map.get(t, 1)
            resource_workloads[opt] += w

    min_workload_violations = 0
    max_workload_violations = 0
    min_w_map = problem.min_workload or {}
    max_w_map = problem.max_workload or {}

    for r, load in resource_workloads.items():
        if r in min_w_map and min_w_map[r] is not None:
            min_w = min_w_map[r]
            if load < min_w:
                min_workload_violations += (min_w - load)
                violations.append(
                    f"Min workload violation: resource '{r}' load {load} < min_workload {min_w}"
                )
        if r in max_w_map and max_w_map[r] is not None:
            max_w = max_w_map[r]
            if load > max_w:
                max_workload_violations += (load - max_w)
                violations.append(
                    f"Max workload violation: resource '{r}' load {load} > max_workload {max_w}"
                )

    # 6. Independent objective recomputation
    calculated_obj = 0.0
    for t, opt in assignment.items():
        if opt == problem.drop_option and problem.drop_enabled:
            if problem.drop_penalties and t in problem.drop_penalties:
                calculated_obj += float(problem.drop_penalties[t])
            elif t in problem.cost_matrix and opt in problem.cost_matrix[t]:
                calculated_obj += float(problem.cost_matrix[t][opt])
            else:
                violations.append(f"No drop cost specified for task '{t}'")
        else:
            if t in problem.cost_matrix and opt in problem.cost_matrix[t]:
                calculated_obj += float(problem.cost_matrix[t][opt])
            else:
                violations.append(f"No cost specified for task '{t}' on resource '{opt}'")

    objective_match = False
    if solver_reported_objective is not None and math.isfinite(solver_reported_objective):
        objective_match = math.isclose(calculated_obj, solver_reported_objective, rel_tol=1e-9, abs_tol=1e-12)
        if not objective_match:
            violations.append(
                f"Objective integrity mismatch: solver reported {solver_reported_objective}, "
                f"oracle computed {calculated_obj} (diff={abs(calculated_obj - solver_reported_objective)})"
            )

    is_valid = (len(violations) == 0)

    # 7. Proof claim audit
    is_optimal_claim_valid = True
    if proven_optimality_status in ("PROVEN_OPTIMAL", "VALIDATED_PROVEN_OPTIMAL"):
        if not is_valid:
            is_optimal_claim_valid = False
            violations.append("Proof violation: PROVEN_OPTIMAL claimed on invalid solution.")
        if solver_status != "OPTIMAL":
            is_optimal_claim_valid = False
            violations.append(f"Proof violation: PROVEN_OPTIMAL claimed but solver_status is '{solver_status}'.")
        if not objective_match:
            is_optimal_claim_valid = False
            violations.append("Proof violation: PROVEN_OPTIMAL claimed but objective does not match.")
        if best_objective_bound is not None:
            if not math.isclose(calculated_obj, best_objective_bound, rel_tol=1e-4, abs_tol=1e-4):
                is_optimal_claim_valid = False
                violations.append(
                    f"Proof violation: duality gap > 1e-4 (obj={calculated_obj}, bound={best_objective_bound})."
                )

    if solver_status == "FEASIBLE" and proven_optimality_status == "PROVEN_OPTIMAL":
        is_optimal_claim_valid = False
        violations.append("Proof violation: FEASIBLE solver status upgraded to PROVEN_OPTIMAL.")

    return OracleAuditResult(
        is_valid=is_valid,
        is_optimal_claim_valid=is_optimal_claim_valid,
        violations=violations,
        calculated_objective=calculated_obj,
        task_count=len(problem.tasks),
        assigned_count=assigned_count,
        dropped_count=dropped_count,
        resource_task_counts=resource_counts,
        resource_workloads=resource_workloads,
        skill_violations=skill_violations,
        capacity_violations=capacity_violations,
        min_workload_violations=min_workload_violations,
        max_workload_violations=max_workload_violations,
        objective_match=objective_match,
        details={
            "solver_reported_objective": solver_reported_objective,
            "calculated_objective": calculated_obj,
            "solver_status": solver_status,
            "proven_optimality_status": proven_optimality_status,
            "best_objective_bound": best_objective_bound,
            "optimality_gap": optimality_gap,
        },
    )
