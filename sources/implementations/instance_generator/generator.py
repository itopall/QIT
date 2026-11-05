"""M2 Stage 2 — Deterministic Instance Generator and Independent Classical Validator.

Implements the canonical Stage 1 protocol rules:
- Problem family: Constrained Resource Allocation
- 3 real resources (R1, R2, R3) + DROP alternative (C(r) >= 1, C(DROP) = infinity)
- PRNG draw: c(t, r) in [1, 10], Delta_t in [3, 8], d_t = max_r c(t, r) + Delta_t
- Sequential acceptance gates G1-G5
- Deterministic reseeding rule: S_(k+1) = (S_k + 10000) mod (2^31 - 1)
- Strict separation between generation and independent validation
"""

from __future__ import annotations

import itertools
import random
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple

OPTIONS = ("R1", "R2", "R3", "DROP")
RESOURCES = ("R1", "R2", "R3")
PRNG_MODULUS = 2**31 - 1
RESEED_STEP = 10000


@dataclass(frozen=True)
class AttemptRecord:
    slot_id: str
    attempt_index: int
    candidate_seed: int
    g1_passed: bool
    g2_passed: bool
    g3_passed: bool
    g4_passed: bool
    g5_passed: bool
    status: str  # "ACCEPTED" or "REJECTED"
    rejection_gate: Optional[str]
    rejection_reason: Optional[str]


@dataclass(frozen=True)
class AcceptedInstancePayload:
    slot_id: str
    N: int
    target_pressure_band: str
    capacities: Dict[str, int]
    initial_candidate_seed: int
    accepted_seed: int
    num_attempts: int
    assignment_costs: Dict[int, Dict[str, int]]
    drop_penalties: Dict[int, int]
    exact_feasible_fraction: float
    exact_feasible_count: int
    total_states: int
    exact_optimum_cost: int
    exact_optimum_assignment: List[str]
    optimum_degeneracy: int
    all_drop_cost: int
    unconstrained_assignment: List[str]
    unconstrained_violations: Dict[str, int]


def compute_exact_feasible_fraction(n: int, capacities: Tuple[int, int, int]) -> Tuple[float, int, int]:
    """Compute exact combinatorial feasible fraction phi_F = |F| / 4^N via polynomial multinomial counting."""
    c1_max, c2_max, c3_max = capacities
    total_states = 4**n
    if n <= 4:
        feasible_count = 0
        for p in itertools.product(range(4), repeat=n):
            u1 = sum(1 for x in p if x == 0)
            u2 = sum(1 for x in p if x == 1)
            u3 = sum(1 for x in p if x == 2)
            if u1 <= c1_max and u2 <= c2_max and u3 <= c3_max:
                feasible_count += 1
    else:
        import math
        fact = math.factorial
        n_fact = fact(n)
        feasible_count = 0
        for u1 in range(c1_max + 1):
            for u2 in range(c2_max + 1):
                if u1 + u2 > n:
                    break
                max_u3 = min(c3_max, n - u1 - u2)
                for u3 in range(max_u3 + 1):
                    u_drop = n - u1 - u2 - u3
                    feasible_count += n_fact // (fact(u1) * fact(u2) * fact(u3) * fact(u_drop))

    phi_f = feasible_count / total_states
    return phi_f, feasible_count, total_states


def classify_pressure_band(phi_f: float) -> str:
    """Classify pressure band strictly from exact feasible fraction."""
    if phi_f <= 0.30:
        return "HIGH"
    elif phi_f <= 0.60:
        return "MEDIUM"
    else:
        return "LOW"


def generate_candidate_costs(n: int, seed: int) -> Tuple[Dict[int, Dict[str, int]], Dict[int, int]]:
    """Deterministically generate cost matrix and DROP penalties using Python random.Random(seed)."""
    rng = random.Random(seed)
    costs: Dict[int, Dict[str, int]] = {}
    drop_penalties: Dict[int, int] = {}
    for t in range(n):
        costs[t] = {}
        for r in RESOURCES:
            costs[t][r] = rng.randint(1, 10)
        delta_t = rng.randint(3, 8)
        d_t = max(costs[t][r] for r in RESOURCES) + delta_t
        costs[t]["DROP"] = d_t
        drop_penalties[t] = d_t
    return costs, drop_penalties


def evaluate_gate_g1(n: int, capacities: Tuple[int, int, int], target_pressure_band: str) -> Tuple[bool, float, int, int]:
    """G1: Combinatorial fraction matches slot target pressure band."""
    phi_f, feas_cnt, tot_states = compute_exact_feasible_fraction(n, capacities)
    band = classify_pressure_band(phi_f)
    return (band == target_pressure_band), phi_f, feas_cnt, tot_states


def evaluate_gate_g2(n: int, costs: Dict[int, Dict[str, int]]) -> Tuple[bool, Optional[str]]:
    """G2: Resource asymmetry across all pairs of real resources."""
    for i in range(len(RESOURCES)):
        for j in range(i + 1, len(RESOURCES)):
            r1, r2 = RESOURCES[i], RESOURCES[j]
            diff = sum(abs(costs[t][r1] - costs[t][t_r2 if False else r2]) for t in range(n))
            if diff == 0:
                return False, f"Resources {r1} and {r2} have identical costs across all tasks"
    return True, None


def evaluate_gates_g3_g4_g5(
    n: int,
    capacities: Tuple[int, int, int],
    costs: Dict[int, Dict[str, int]],
    target_pressure_band: str,
) -> Tuple[bool, bool, bool, int, int, List[str], List[str], Dict[str, int]]:
    """Evaluate G3, G4, and G5 using exhaustive search.

    Returns:
        (g3_pass, g4_pass, g5_pass, opt_cost, degeneracy, opt_assignment, unconstrained_assignment, unconstrained_violations)
    """
    c1_max, c2_max, c3_max = capacities

    # 1. Unconstrained optimum
    unconstrained_assignment: List[str] = []
    for t in range(n):
        cheapest_opt = min(OPTIONS, key=lambda o: costs[t][o])
        unconstrained_assignment.append(cheapest_opt)

    u1 = sum(1 for o in unconstrained_assignment if o == "R1")
    u2 = sum(1 for o in unconstrained_assignment if o == "R2")
    u3 = sum(1 for o in unconstrained_assignment if o == "R3")
    unconstrained_violations = {
        "R1": max(0, u1 - c1_max),
        "R2": max(0, u2 - c2_max),
        "R3": max(0, u3 - c3_max),
    }
    unconstrained_infeasible = (u1 > c1_max or u2 > c2_max or u3 > c3_max)

    if target_pressure_band in ("HIGH", "MEDIUM"):
        g4_pass = unconstrained_infeasible
    else:
        g4_pass = True  # LOW pressure: unconstrained may be feasible or infeasible

    # 2. Feasible space search
    all_drop_cost = sum(costs[t]["DROP"] for t in range(n))
    min_feas_cost: Optional[int] = None
    degeneracy = 0
    opt_assignment: Optional[List[str]] = None

    for p in itertools.product(range(4), repeat=n):
        cu1 = sum(1 for x in p if x == 0)
        cu2 = sum(1 for x in p if x == 1)
        cu3 = sum(1 for x in p if x == 2)
        if cu1 <= c1_max and cu2 <= c2_max and cu3 <= c3_max:
            cost = sum(costs[t][OPTIONS[p[t]]] for t in range(n))
            if min_feas_cost is None or cost < min_feas_cost:
                min_feas_cost = cost
                degeneracy = 1
                opt_assignment = [OPTIONS[p[t]] for t in range(n)]
            elif cost == min_feas_cost:
                degeneracy += 1

    assert min_feas_cost is not None
    assert opt_assignment is not None

    # G3: all-DROP is not optimal
    g3_pass = (min_feas_cost < all_drop_cost)

    # G5: unique optimum
    g5_pass = (degeneracy == 1)

    return (
        g3_pass,
        g4_pass,
        g5_pass,
        min_feas_cost,
        degeneracy,
        opt_assignment,
        unconstrained_assignment,
        unconstrained_violations,
    )


def reseed(seed: int) -> int:
    """Canonical deterministic reseeding rule S_(k+1) = (S_k + 10000) mod (2^31 - 1)."""
    return (seed + RESEED_STEP) % PRNG_MODULUS


def generate_slot(
    slot: Dict[str, Any],
    max_attempts: int = 1000,
) -> Tuple[AcceptedInstancePayload, List[AttemptRecord]]:
    """Execute deterministic instance generation and G1-G5 evaluation for a single matrix slot."""
    slot_id = slot["slot_id"]
    n = slot["N"]
    caps = tuple(slot["capacities"])
    band = slot["target_pressure_band"]
    initial_seed = slot["initial_candidate_seed"]

    # Evaluate G1 (invariant for slot)
    g1_pass, phi_f, feas_cnt, tot_states = evaluate_gate_g1(n, caps, band)
    if not g1_pass:
        raise ValueError(f"Slot {slot_id} failed G1: phi_F={phi_f} does not match {band}")

    attempts: List[AttemptRecord] = []
    current_seed = initial_seed

    for attempt_idx in range(1, max_attempts + 1):
        costs, drop_penalties = generate_candidate_costs(n, current_seed)

        # G2
        g2_pass, g2_reason = evaluate_gate_g2(n, costs)
        if not g2_pass:
            attempts.append(
                AttemptRecord(
                    slot_id=slot_id,
                    attempt_index=attempt_idx,
                    candidate_seed=current_seed,
                    g1_passed=True,
                    g2_passed=False,
                    g3_passed=False,
                    g4_passed=False,
                    g5_passed=False,
                    status="REJECTED",
                    rejection_gate="G2",
                    rejection_reason=g2_reason,
                )
            )
            current_seed = reseed(current_seed)
            continue

        # G3, G4, G5
        (
            g3_pass,
            g4_pass,
            g5_pass,
            opt_cost,
            degeneracy,
            opt_assignment,
            uncon_assignment,
            uncon_violations,
        ) = evaluate_gates_g3_g4_g5(n, caps, costs, band)

        if not g3_pass:
            attempts.append(
                AttemptRecord(
                    slot_id=slot_id,
                    attempt_index=attempt_idx,
                    candidate_seed=current_seed,
                    g1_passed=True,
                    g2_passed=True,
                    g3_passed=False,
                    g4_passed=g4_pass,
                    g5_passed=g5_pass,
                    status="REJECTED",
                    rejection_gate="G3",
                    rejection_reason="All-DROP assignment is optimal",
                )
            )
            current_seed = reseed(current_seed)
            continue

        if not g4_pass:
            attempts.append(
                AttemptRecord(
                    slot_id=slot_id,
                    attempt_index=attempt_idx,
                    candidate_seed=current_seed,
                    g1_passed=True,
                    g2_passed=True,
                    g3_passed=True,
                    g4_passed=False,
                    g5_passed=g5_pass,
                    status="REJECTED",
                    rejection_gate="G4",
                    rejection_reason=f"Unconstrained optimum is capacity-feasible under {band} pressure",
                )
            )
            current_seed = reseed(current_seed)
            continue

        if not g5_pass:
            attempts.append(
                AttemptRecord(
                    slot_id=slot_id,
                    attempt_index=attempt_idx,
                    candidate_seed=current_seed,
                    g1_passed=True,
                    g2_passed=True,
                    g3_passed=True,
                    g4_passed=True,
                    g5_passed=False,
                    status="REJECTED",
                    rejection_gate="G5",
                    rejection_reason=f"Optimal solution degeneracy g* = {degeneracy} > 1",
                )
            )
            current_seed = reseed(current_seed)
            continue

        # All passed
        attempts.append(
            AttemptRecord(
                slot_id=slot_id,
                attempt_index=attempt_idx,
                candidate_seed=current_seed,
                g1_passed=True,
                g2_passed=True,
                g3_passed=True,
                g4_passed=True,
                g5_passed=True,
                status="ACCEPTED",
                rejection_gate=None,
                rejection_reason=None,
            )
        )

        all_drop_cost = sum(costs[t]["DROP"] for t in range(n))
        payload = AcceptedInstancePayload(
            slot_id=slot_id,
            N=n,
            target_pressure_band=band,
            capacities={"R1": caps[0], "R2": caps[1], "R3": caps[2]},
            initial_candidate_seed=initial_seed,
            accepted_seed=current_seed,
            num_attempts=attempt_idx,
            assignment_costs=costs,
            drop_penalties=drop_penalties,
            exact_feasible_fraction=phi_f,
            exact_feasible_count=feas_cnt,
            total_states=tot_states,
            exact_optimum_cost=opt_cost,
            exact_optimum_assignment=opt_assignment,
            optimum_degeneracy=degeneracy,
            all_drop_cost=all_drop_cost,
            unconstrained_assignment=uncon_assignment,
            unconstrained_violations=uncon_violations,
        )
        return payload, attempts

    raise RuntimeError(f"Slot {slot_id} failed to resolve within {max_attempts} attempts")
