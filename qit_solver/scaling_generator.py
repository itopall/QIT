"""Scalable, reproducible resource-allocation instance generator for large problem instances.

Computes exact combinatorial feasible counts and fractions using polynomial-time
Dynamic Programming over bounded capacity spaces, avoiding exponential enumeration.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from qit_solver.exceptions import ProblemValidationError
from qit_solver.model import ResourceAllocationProblem, validate_resource_allocation_problem
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

GENERATOR_VERSION = "1.0.0-scaling"
CANONICAL_RESOURCES = ("R1", "R2", "R3")
DEFAULT_DROP_OPTION = "DROP"
ALL_CANONICAL_OPTIONS = ("R1", "R2", "R3", "DROP")

SUPPORTED_PRESSURE_BANDS = ("LOW", "MED", "HIGH")
PRESSURE_BAND_THRESHOLDS = {
    "HIGH": (0.0, 0.30),
    "MED": (0.30, 0.60),
    "LOW": (0.60, 1.0),
}


def count_feasible_multinomial(n: int, c1: int, c2: int, c3: int) -> int:
    """Exact combinatorial feasible assignment count under uniform 4-option eligibility.

    Formula:
        |F| = sum_{u1=0}^{c1} sum_{u2=0}^{c2} sum_{u3=0}^{min(c3, n-u1-u2)}
              n! / (u1! * u2! * u3! * (n - u1 - u2 - u3)!)

    Complexity:
        Time: O(c1 * c2 * c3) <= O(N^3) terms.
        Space: O(1) auxiliary memory.
    """
    total = 0
    fact = math.factorial
    n_fact = fact(n)
    for u1 in range(c1 + 1):
        for u2 in range(c2 + 1):
            if u1 + u2 > n:
                break
            max_u3 = min(c3, n - u1 - u2)
            for u3 in range(max_u3 + 1):
                u_drop = n - u1 - u2 - u3
                total += n_fact // (fact(u1) * fact(u2) * fact(u3) * fact(u_drop))
    return total


def count_feasible_dp(
    tasks: Sequence[str],
    capacities: Mapping[str, int],
    task_eligibility: Mapping[str, Sequence[str]],
) -> int:
    """Exact combinatorial feasible assignment count under heterogeneous per-task eligibility.

    DP State:
        dp[u1][u2][u3]: number of valid assignments of prefix tasks {0..t-1}
        achieving resource usage vector (u1, u2, u3) with 0 <= ur <= capacities[r].

    Complexity:
        Time: O(N * (c1 + 1) * (c2 + 1) * (c3 + 1)) <= O(N^4) operations for fixed M=3.
        Space: O((c1 + 1) * (c2 + 1) * (c3 + 1)) <= O(N^3) memory using rolling table.
    """
    c1 = capacities.get("R1", 0)
    c2 = capacities.get("R2", 0)
    c3 = capacities.get("R3", 0)

    # 3D table initialized for t=0 (empty assignment)
    dp = [[[0] * (c3 + 1) for _ in range(c2 + 1)] for _ in range(c1 + 1)]
    dp[0][0][0] = 1

    for task in tasks:
        new_dp = [[[0] * (c3 + 1) for _ in range(c2 + 1)] for _ in range(c1 + 1)]
        opts = set(task_eligibility.get(task, ALL_CANONICAL_OPTIONS))
        has_drop = DEFAULT_DROP_OPTION in opts
        has_r1 = "R1" in opts
        has_r2 = "R2" in opts
        has_r3 = "R3" in opts

        for u1 in range(c1 + 1):
            dp_u1 = dp[u1]
            new_dp_u1 = new_dp[u1]
            new_dp_u1_next = new_dp[u1 + 1] if (has_r1 and u1 + 1 <= c1) else None

            for u2 in range(c2 + 1):
                dp_u1_u2 = dp_u1[u2]
                new_dp_u1_u2 = new_dp_u1[u2]
                new_dp_u1_u2_next = new_dp_u1[u2 + 1] if (has_r2 and u2 + 1 <= c2) else None

                for u3 in range(c3 + 1):
                    val = dp_u1_u2[u3]
                    if not val:
                        continue
                    if has_drop:
                        new_dp_u1_u2[u3] += val
                    if new_dp_u1_next is not None:
                        new_dp_u1_next[u2][u3] += val
                    if new_dp_u1_u2_next is not None:
                        new_dp_u1_u2_next[u3] += val
                    if has_r3 and u3 + 1 <= c3:
                        new_dp_u1_u2[u3 + 1] += val

        dp = new_dp

    return sum(dp[u1][u2][u3] for u1 in range(c1 + 1) for u2 in range(c2 + 1) for u3 in range(c3 + 1))


def classify_pressure_band(phi_f: float) -> str:
    """Classify constraint pressure band strictly from exact feasible fraction."""
    if phi_f <= 0.30:
        return "HIGH"
    elif phi_f <= 0.60:
        return "MED"
    else:
        return "LOW"


def generate_heterogeneous_eligibility(
    tasks: Sequence[str],
    seed: int,
    restriction_fraction: float = 0.20,
) -> Dict[str, List[str]]:
    """Deterministically generate nontrivial task eligibility constraints.

    Ensures:
    - DROP is ALWAYS eligible for every task (guarantees problem is never trivially infeasible).
    - A controlled fraction of tasks (~20%) have one real resource excluded.
    - Remaining tasks can access all resources.
    """
    rng = random.Random(seed + 1000)
    eligibility: Dict[str, List[str]] = {}
    for task in tasks:
        if rng.random() < restriction_fraction:
            # Exclude one random real resource
            excluded = rng.choice(CANONICAL_RESOURCES)
            opts = sorted([o for o in ALL_CANONICAL_OPTIONS if o != excluded])
        else:
            opts = list(ALL_CANONICAL_OPTIONS)
        eligibility[task] = opts
    return eligibility


def calibrate_capacities(
    tasks: Sequence[str],
    target_pressure_band: str,
    seed: int,
    task_eligibility: Dict[str, List[str]],
    max_steps: int = 50,
) -> Tuple[Dict[str, int], float, int, int]:
    """Deterministically calibrate resource capacities (c1, c2, c3) to match target pressure band.

    Returns:
        (capacities_dict, exact_feasible_fraction, exact_feasible_count, total_states)
    """
    n = len(tasks)
    norm_band = "MED" if target_pressure_band in ("MED", "MEDIUM") else target_pressure_band
    if norm_band not in SUPPORTED_PRESSURE_BANDS:
        raise ValueError(f"Unsupported pressure band '{target_pressure_band}'. Allowed: {SUPPORTED_PRESSURE_BANDS}")

    total_states = 1
    for t in tasks:
        total_states *= len(task_eligibility[t])

    # Initial capacity seed based on target band
    if norm_band == "LOW":
        c_base = max(2, int(round(n * 0.35)))
    elif norm_band == "MED":
        c_base = max(2, int(round(n * 0.28)))
    else:  # HIGH
        c_base = max(1, int(round(n * 0.20)))

    c1, c2, c3 = c_base, c_base, c_base

    for _ in range(max_steps):
        caps = {"R1": c1, "R2": c2, "R3": c3}
        feas = count_feasible_dp(tasks, caps, task_eligibility)
        phi = feas / total_states

        if norm_band == "LOW" and phi > 0.60:
            return caps, phi, feas, total_states
        elif norm_band == "MED" and 0.30 < phi <= 0.60:
            return caps, phi, feas, total_states
        elif norm_band == "HIGH" and phi <= 0.30:
            return caps, phi, feas, total_states

        # Monotonic capacity adjustments
        if norm_band == "LOW" and phi <= 0.60:
            c1 += 1
            if c1 > c2 + 1:
                c2 += 1
            if c2 > c3 + 1:
                c3 += 1
        elif norm_band == "MED":
            if phi <= 0.30:
                c1 += 1
                if c1 > c2 + 1:
                    c2 += 1
                if c2 > c3 + 1:
                    c3 += 1
            else:
                c3 = max(1, c3 - 1)
                if c2 > c3 + 1:
                    c2 = max(1, c2 - 1)
                if c1 > c2 + 1:
                    c1 = max(1, c1 - 1)
        elif norm_band == "HIGH" and phi > 0.30:
            c3 = max(1, c3 - 1)
            if c2 > c3 + 1:
                c2 = max(1, c2 - 1)
            if c1 > c2 + 1:
                c1 = max(1, c1 - 1)

    raise RuntimeError(
        f"Failed to calibrate capacities for N={n}, target_band={norm_band} within {max_steps} steps."
    )


def generate_candidate_costs(
    tasks: Sequence[str],
    seed: int,
) -> Tuple[Dict[str, Dict[str, float]], Dict[str, float]]:
    """Deterministically generate cost matrix and DROP penalties using Python random.Random(seed).

    Canonical cost distribution:
    - Real resource cost: c(t, r) in [1, 10]
    - Drop penalty: d_t = max_r c(t, r) + Delta_t with Delta_t in [3, 8]
    """
    rng = random.Random(seed)
    costs: Dict[str, Dict[str, float]] = {}
    drop_penalties: Dict[str, float] = {}

    for t in tasks:
        costs[t] = {}
        for r in CANONICAL_RESOURCES:
            costs[t][r] = float(rng.randint(1, 10))
        delta_t = rng.randint(3, 8)
        d_t = float(max(costs[t][r] for r in CANONICAL_RESOURCES) + delta_t)
        costs[t][DEFAULT_DROP_OPTION] = d_t
        drop_penalties[t] = d_t

    return costs, drop_penalties


def construct_feasibility_witness(
    problem: ResourceAllocationProblem,
) -> CandidateAssignment:
    """Construct an explicit, guaranteed feasible candidate assignment for an instance.

    Uses a greedy priority assignment that respects capacities and falls back to DROP.
    """
    assignment: Dict[str, str] = {}
    usage: Dict[str, int] = {r: 0 for r in problem.resources}

    for task in problem.tasks:
        eligible = problem.get_eligible_options(task)
        feasible_opts: List[Tuple[float, str]] = []
        drop_opt: Optional[Tuple[float, str]] = None

        for opt in eligible:
            cost = problem.get_cost(task, opt)
            if opt == problem.drop_option:
                drop_opt = (cost, opt)
            elif usage[opt] < problem.capacities[opt]:
                feasible_opts.append((cost, opt))

        feasible_opts.sort(key=lambda x: (x[0], x[1]))

        if feasible_opts:
            if drop_opt is not None and drop_opt[0] < feasible_opts[0][0]:
                chosen = drop_opt[1]
            else:
                chosen = feasible_opts[0][1]
        elif drop_opt is not None:
            chosen = drop_opt[1]
        else:
            chosen = sorted(eligible)[0]

        assignment[task] = chosen
        if chosen in usage:
            usage[chosen] += 1

    cost = sum(problem.get_cost(t, assignment[t]) for t in problem.tasks)
    return CandidateAssignment(
        assignment=assignment,
        solver_reported_objective=cost,
        solver_id="feasibility_witness_greedy",
        solver_status="FEASIBLE_WITNESS",
    )


def generate_scaling_instance(
    n: int,
    target_pressure_band: str,
    seed: int,
    instance_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Generate a canonical large-scale resource-allocation instance with exact polynomial DP feasibility counting."""
    if not isinstance(n, int) or n < 1:
        raise ValueError(f"Task count n must be a positive integer, got {n}")

    norm_band = "MED" if target_pressure_band in ("MED", "MEDIUM") else target_pressure_band
    if norm_band not in SUPPORTED_PRESSURE_BANDS:
        raise ValueError(f"Unsupported pressure band '{target_pressure_band}'. Allowed: {SUPPORTED_PRESSURE_BANDS}")

    task_format = f"T{{:0{len(str(n))}d}}" if n >= 10 else "T{:02d}"
    tasks = [task_format.format(i + 1) for i in range(n)]

    # 1. Deterministic eligibility constraints
    eligibility = generate_heterogeneous_eligibility(tasks, seed)

    # 2. Calibrate capacities to exact pressure band using polynomial DP
    capacities, phi_f, feas_cnt, tot_states = calibrate_capacities(tasks, norm_band, seed, eligibility)

    # 3. Generate costs and drop penalties
    costs, drop_penalties = generate_candidate_costs(tasks, seed)

    actual_band = classify_pressure_band(phi_f)
    inst_id = instance_id or f"ra_n{n}_{actual_band.lower()}_s{seed}"

    # Total logical assignment variables: sum of option count per task
    num_variables = sum(len(eligibility[t]) for t in tasks)

    # Build ResourceAllocationProblem object and validate schema
    problem = ResourceAllocationProblem(
        problem_id=inst_id,
        problem_type="constrained_resource_allocation",
        tasks=tasks,
        resources=list(CANONICAL_RESOURCES),
        capacities=capacities,
        cost_matrix=costs,
        drop_enabled=True,
        drop_option=DEFAULT_DROP_OPTION,
        drop_penalties=drop_penalties,
        task_eligibility=eligibility,
        metadata={
            "generator_version": GENERATOR_VERSION,
            "seed": seed,
            "target_pressure_band": norm_band,
            "pressure_band": actual_band,
            "exact_feasible_fraction": phi_f,
            "exact_feasible_count": str(feas_cnt),
            "total_states": str(tot_states),
        },
    )
    validate_resource_allocation_problem(problem)

    # 4. Construct and validate independent feasibility witness
    witness = construct_feasibility_witness(problem)
    val_report = validate_candidate_solution(problem, witness)
    if not val_report.is_feasible or not val_report.is_structurally_valid:
        raise RuntimeError(f"Generated instance failed independent feasibility validation: {val_report.error_messages}")

    # 5. Canonical dictionary payload and SHA-256 digest
    raw_payload: Dict[str, Any] = {
        "problem_id": inst_id,
        "problem_type": "constrained_resource_allocation",
        "tasks": tasks,
        "num_tasks": n,
        "num_variables": num_variables,
        "resources": list(CANONICAL_RESOURCES),
        "options": list(ALL_CANONICAL_OPTIONS),
        "capacities": capacities,
        "cost_matrix": costs,
        "drop_penalties": drop_penalties,
        "task_eligibility": eligibility,
        "pressure_band": actual_band,
        "exact_feasible_fraction": phi_f,
        "exact_feasible_count": str(feas_cnt),
        "total_states": str(tot_states),
        "feasibility_witness": {
            "assignment": witness.assignment,
            "objective": val_report.recalculated_objective,
            "validation_status": val_report.validation_status,
        },
        "generator_version": GENERATOR_VERSION,
        "seed": seed,
        "status": "CANDIDATE",
        "known_limitations": [
            "Exact global optimum is unverified without certified solver proof or LP certificate.",
            "Optimum degeneracy g* is unproven for large instances (exhaustive search prohibited).",
            "Simulated quantum solvers (> 16 logical variables) are incapable and must be skipped.",
        ],
    }

    serialized = json.dumps(raw_payload, sort_keys=True)
    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    raw_payload["sha256"] = digest

    return raw_payload
