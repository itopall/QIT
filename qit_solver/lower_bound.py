"""Certified LP-relaxation lower bound for constrained resource allocation.

Relaxation of: min sum c[t,o] x[t,o]  s.t.  sum_o x[t,o] = 1 (every task, eligible options only),
sum_t x[t,r] <= capacity[r] (every resource; DROP is uncapacitated), x in {0,1} -> 0 <= x <= 1.

The LP value from HiGHS is not reported directly. Its capacity duals lambda >= 0 are used as Lagrange
multipliers and the weak-duality bound
    L(lambda) = sum_t min_o (c[t,o] + lambda[o]) - sum_r lambda[r] * capacity[r]
is recomputed in exact rational arithmetic, so it is a valid lower bound for any lambda >= 0 even if the
LP solve was numerically imprecise. A gap between L(lambda) and the LP value is reported, not hidden.
"""
from __future__ import annotations

import math
from fractions import Fraction
from typing import Any, Dict, Optional, Tuple

from qit_solver.model import ResourceAllocationProblem

METHOD = "lp_relaxation_highs_lagrangian_certificate"
RELATIVE_TOLERANCE = 1e-7


def _options(problem: ResourceAllocationProblem, task: str):
    allowed = set(problem.all_options)
    return [o for o in problem.get_eligible_options(task) if o in allowed]


def _round_down(value: Fraction) -> float:
    result = float(value)
    return math.nextafter(result, -math.inf) if Fraction(result) > value else result


def lagrangian_bound(problem: ResourceAllocationProblem, multipliers: Dict[str, float]) -> Fraction:
    """Exact weak-duality bound for nonnegative capacity multipliers (missing resources mean 0)."""
    lam = {r: Fraction(max(0.0, float(multipliers.get(r, 0.0)))) for r in problem.resources}
    total = Fraction(0)
    for task in problem.tasks:
        total += min(Fraction(problem.get_cost(task, o)) + lam.get(o, Fraction(0)) for o in _options(problem, task))
    return total - sum(lam[r] * problem.capacities[r] for r in problem.resources)


def lp_lower_bound(problem: ResourceAllocationProblem, time_limit: float | None = None) -> Dict[str, Any]:
    """Return {"bound_status", "lower_bound", "lower_bound_method", ...}; lower_bound is None unless certified."""
    import numpy as np
    from scipy.optimize import linprog
    from scipy.sparse import coo_matrix

    base: Dict[str, Any] = {"lower_bound": None, "lower_bound_method": METHOD, "lp_objective": None,
                            "certificate_gap": None, "reason": None}
    if problem.problem_type != "constrained_resource_allocation":
        return base | {"bound_status": "UNSUPPORTED", "reason": f"no LP relaxation for {problem.problem_type}"}
    columns = [(t, o) for t in problem.tasks for o in _options(problem, t)]
    if any(not _options(problem, t) for t in problem.tasks):
        return base | {"bound_status": "LP_INFEASIBLE", "reason": "a task has no eligible option"}
    task_row = {t: i for i, t in enumerate(problem.tasks)}
    capped = [r for r in problem.resources if any(o == r for _, o in columns)]
    res_row = {r: i for i, r in enumerate(capped)}
    eq = ([], [], [])
    ub = ([], [], [])
    for j, (t, o) in enumerate(columns):
        eq[0].append(task_row[t]); eq[1].append(j); eq[2].append(1.0)
        if o in res_row:
            ub[0].append(res_row[o]); ub[1].append(j); ub[2].append(1.0)
    cost = np.array([problem.get_cost(t, o) for t, o in columns], dtype=float)
    a_eq = coo_matrix((eq[2], (eq[0], eq[1])), shape=(len(problem.tasks), len(columns))).tocsr()
    a_ub = coo_matrix((ub[2], (ub[0], ub[1])), shape=(len(capped), len(columns))).tocsr() if capped else None
    b_ub = np.array([problem.capacities[r] for r in capped], dtype=float) if capped else None
    options = {"time_limit": float(time_limit)} if time_limit else {}
    result = linprog(cost, A_ub=a_ub, b_ub=b_ub, A_eq=a_eq, b_eq=np.ones(len(problem.tasks)),
                     bounds=(0, 1), method="highs", options=options)
    status = {1: "TIMEOUT", 2: "LP_INFEASIBLE", 3: "LP_UNBOUNDED", 4: "NUMERICAL_ERROR"}.get(result.status)
    if status is not None or not result.success:
        return base | {"bound_status": status or "ERROR", "reason": f"HiGHS status {result.status}: {result.message}"}
    duals = result.ineqlin.marginals if capped else []
    # HiGHS reports <= marginals as nonpositive for minimization; the Lagrange multiplier is their negation.
    certified = lagrangian_bound(problem, {r: -float(duals[i]) for r, i in res_row.items()})
    lp_value = float(result.fun)
    certificate_gap = lp_value - float(certified)
    tolerance = RELATIVE_TOLERANCE * max(1.0, abs(lp_value))
    return base | {"bound_status": "CERTIFIED" if abs(certificate_gap) <= tolerance else "CERTIFIED_WEAKER_THAN_LP",
                   "lower_bound": _round_down(certified), "lp_objective": lp_value,
                   "certificate_gap": certificate_gap}


GAP_COMPUTED = "COMPUTED"
GAP_ZERO_WITHIN_TOLERANCE = "ZERO_WITHIN_TOLERANCE"
GAP_INCONSISTENT_NEGATIVE = "INCONSISTENT_NEGATIVE"
GAP_NON_FINITE = "NON_FINITE"
GAP_UNAVAILABLE = "UNAVAILABLE"


def checked_gap(objective, reference) -> Tuple[Optional[float], str]:
    """Minimization gap objective - reference, where reference (proven optimum or certified bound) must not exceed objective.

    Objectives are float sums of costs, so a valid objective can sit a few ulps below a reference computed
    differently (e.g. a bound rounded down from exact rationals). A negative difference within the same
    RELATIVE_TOLERANCE * max(1, |reference|) used for bound contradiction is that noise and is reported as
    0.0 with status ZERO_WITHIN_TOLERANCE; a larger one is an inconsistency: no gap, status INCONSISTENT_NEGATIVE.
    """
    if objective is None or reference is None:
        return None, GAP_UNAVAILABLE
    if not (math.isfinite(objective) and math.isfinite(reference)):
        return None, GAP_NON_FINITE
    gap = objective - reference
    if not math.isfinite(gap):
        return None, GAP_NON_FINITE
    if gap >= 0:
        return gap, GAP_COMPUTED
    if -gap <= RELATIVE_TOLERANCE * max(1.0, abs(reference)):
        return 0.0, GAP_ZERO_WITHIN_TOLERANCE
    return None, GAP_INCONSISTENT_NEGATIVE


def gap_fields(objective, bound: Dict[str, Any]) -> Dict[str, Any]:
    """Optional benchmark fields; gaps only for a certified bound and a validated objective."""
    lower = bound.get("lower_bound")
    gap, status = checked_gap(objective, lower)
    return {"gap_to_lower_bound": gap, "gap_to_lower_bound_status": status,
            "gap_percent": 100.0 * gap / lower if gap is not None and lower > 0 else None}
