"""M2 Stage 2 — Independent Classical Feasibility & Optimum Validator.

This module provides an independent reference validator to verify generated
instances from scratch without relying on generator internals:
- Recomputes exact feasible fraction and pressure band
- Verifies asymmetry gate G2
- Verifies DROP anti-trivialization gate G3
- Verifies unconstrained contention gate G4
- Re-solves exact optimum objective, unique assignment, and degeneracy g*=1 (gate G5)
- Cross-checks with scipy.optimize.milp for exact ILP consistency
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

OPTIONS = ("R1", "R2", "R3", "DROP")
RESOURCES = ("R1", "R2", "R3")


@dataclass(frozen=True)
class IndependentValidationReport:
    slot_id: str
    n: int
    capacities: Dict[str, int]
    target_pressure_band: str
    is_valid: bool
    g1_valid: bool
    g2_valid: bool
    g3_valid: bool
    g4_valid: bool
    g5_valid: bool
    recomputed_phi_f: float
    recomputed_feas_count: int
    recomputed_opt_cost: int
    recomputed_opt_assignment: List[str]
    recomputed_degeneracy: int
    ilp_opt_cost: int
    ilp_opt_assignment: List[str]
    ilp_agrees_with_exhaustive: bool
    error_message: Optional[str]


def independently_validate_instance(
    slot_id: str,
    n: int,
    capacities: Dict[str, int],
    target_pressure_band: str,
    costs: Dict[int, Dict[str, int]],
    drop_penalties: Dict[int, int],
    claimed_opt_cost: int,
    claimed_opt_assignment: List[str],
    claimed_degeneracy: int,
) -> IndependentValidationReport:
    """Independently validate all properties and G1-G5 gates of a generated instance."""
    c_r1 = capacities["R1"]
    c_r2 = capacities["R2"]
    c_r3 = capacities["R3"]

    # 1. Independent exact combinatorial count & G1
    feas_cnt = 0
    tot_states = 4**n
    for p in itertools.product(range(4), repeat=n):
        u1 = sum(1 for x in p if x == 0)
        u2 = sum(1 for x in p if x == 1)
        u3 = sum(1 for x in p if x == 2)
        if u1 <= c_r1 and u2 <= c_r2 and u3 <= c_r3:
            feas_cnt += 1
    phi_f = feas_cnt / tot_states

    if phi_f <= 0.30:
        band = "HIGH"
    elif phi_f <= 0.60:
        band = "MEDIUM"
    else:
        band = "LOW"
    g1_valid = (band == target_pressure_band)

    # 2. G2: Resource asymmetry
    g2_valid = True
    for i in range(len(RESOURCES)):
        for j in range(i + 1, len(RESOURCES)):
            r1, r2 = RESOURCES[i], RESOURCES[j]
            diff = sum(abs(costs[t][r1] - costs[t][r2]) for t in range(n))
            if diff == 0:
                g2_valid = False

    # 3. G4: Unconstrained contention
    uncon_assignment = [min(OPTIONS, key=lambda o: costs[t][o]) for t in range(n)]
    u1 = sum(1 for o in uncon_assignment if o == "R1")
    u2 = sum(1 for o in uncon_assignment if o == "R2")
    u3 = sum(1 for o in uncon_assignment if o == "R3")
    uncon_infeasible = (u1 > c_r1 or u2 > c_r2 or u3 > c_r3)
    if target_pressure_band in ("HIGH", "MEDIUM"):
        g4_valid = uncon_infeasible
    else:
        g4_valid = True

    # 4. G3 & G5: Exhaustive search
    all_drop_cost = sum(drop_penalties[t] for t in range(n))
    min_feas_cost: Optional[int] = None
    degeneracy = 0
    opt_assignment: Optional[List[str]] = None

    for p in itertools.product(range(4), repeat=n):
        cu1 = sum(1 for x in p if x == 0)
        cu2 = sum(1 for x in p if x == 1)
        cu3 = sum(1 for x in p if x == 2)
        if cu1 <= c_r1 and cu2 <= c_r2 and cu3 <= c_r3:
            cost = sum(costs[t][OPTIONS[p[t]]] for t in range(n))
            if min_feas_cost is None or cost < min_feas_cost:
                min_feas_cost = cost
                degeneracy = 1
                opt_assignment = [OPTIONS[p[t]] for t in range(n)]
            elif cost == min_feas_cost:
                degeneracy += 1

    assert min_feas_cost is not None
    assert opt_assignment is not None

    # G3 check: d_t strictly > max_r c(t, r) for each task, and all_drop not optimal
    g3_valid = True
    for t in range(n):
        max_real = max(costs[t][r] for r in RESOURCES)
        if drop_penalties[t] <= max_real:
            g3_valid = False
    if min_feas_cost >= all_drop_cost:
        g3_valid = False

    # G5 check:
    g5_valid = (degeneracy == 1)

    # 5. Independent ILP solver via SciPy HiGHS engine
    c_vec = np.zeros(4 * n)
    for t in range(n):
        for o_idx, opt in enumerate(OPTIONS):
            c_vec[4 * t + o_idx] = costs[t][opt]

    A_rows = []
    b_l = []
    b_u = []
    # Structural validity: sum_o x_{t, o} == 1
    for t in range(n):
        row = np.zeros(4 * n)
        for o_idx in range(4):
            row[4 * t + o_idx] = 1.0
        A_rows.append(row)
        b_l.append(1.0)
        b_u.append(1.0)
    # Capacity constraints: sum_t x_{t, r} <= C(r)
    caps_tuple = (c_r1, c_r2, c_r3)
    for r_idx in range(3):
        row = np.zeros(4 * n)
        for t in range(n):
            row[4 * t + r_idx] = 1.0
        A_rows.append(row)
        b_l.append(0.0)
        b_u.append(float(caps_tuple[r_idx]))

    A = np.array(A_rows)
    constraints = LinearConstraint(A, b_l, b_u)
    integrality = np.ones(4 * n)
    bounds = Bounds(lb=np.zeros(4 * n), ub=np.ones(4 * n))

    milp_res = milp(c=c_vec, integrality=integrality, constraints=constraints, bounds=bounds)
    assert milp_res.success, f"MILP failed: {milp_res.status}"
    ilp_opt_cost = int(round(milp_res.fun))
    ilp_assignment: List[str] = []
    for t in range(n):
        for o_idx in range(4):
            if round(milp_res.x[4 * t + o_idx]) == 1:
                ilp_assignment.append(OPTIONS[o_idx])

    ilp_agrees = (ilp_opt_cost == min_feas_cost) and (ilp_assignment == opt_assignment)

    # Check claim agreement
    claim_matches = (
        (claimed_opt_cost == min_feas_cost)
        and (claimed_opt_assignment == opt_assignment)
        and (claimed_degeneracy == degeneracy)
    )

    all_valid = g1_valid and g2_valid and g3_valid and g4_valid and g5_valid and ilp_agrees and claim_matches
    error_msg = None
    if not all_valid:
        error_msg = f"Validation failed: g1={g1_valid}, g2={g2_valid}, g3={g3_valid}, g4={g4_valid}, g5={g5_valid}, ilp={ilp_agrees}, claims={claim_matches}"

    return IndependentValidationReport(
        slot_id=slot_id,
        n=n,
        capacities=capacities,
        target_pressure_band=target_pressure_band,
        is_valid=all_valid,
        g1_valid=g1_valid,
        g2_valid=g2_valid,
        g3_valid=g3_valid,
        g4_valid=g4_valid,
        g5_valid=g5_valid,
        recomputed_phi_f=phi_f,
        recomputed_feas_count=feas_cnt,
        recomputed_opt_cost=min_feas_cost,
        recomputed_opt_assignment=opt_assignment,
        recomputed_degeneracy=degeneracy,
        ilp_opt_cost=ilp_opt_cost,
        ilp_opt_assignment=ilp_assignment,
        ilp_agrees_with_exhaustive=ilp_agrees,
        error_message=error_msg,
    )
