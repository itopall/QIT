"""Adversarial benchmark candidate generator for Constrained Resource Allocation.

Generates reproducible problem instances engineered with specific mathematical structures
(cyclic permutation traps, deceptive displacement chains, four-way exchange cycles, and
interleaved bottleneck cliffs) where 1-opt and 2-opt local search neighborhoods cannot escape
sub-optimal local minima, exposing certified optimality gaps against CP-SAT.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from qit_solver.exceptions import ProblemValidationError
from qit_solver.model import ResourceAllocationProblem, validate_resource_allocation_problem
from qit_solver.scaling_generator import count_feasible_dp, classify_pressure_band, construct_feasibility_witness
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

ADVERSARIAL_GENERATOR_VERSION = "1.0.0-adversarial"
CANONICAL_RESOURCES = ("R1", "R2", "R3")
DEFAULT_DROP_OPTION = "DROP"
ALL_CANONICAL_OPTIONS = ("R1", "R2", "R3", "DROP")

SUPPORTED_ADVERSARIAL_FAMILIES = (
    "cyclic_permutation_trap",
    "deceptive_chasing_chain",
    "four_way_exchange_cycle",
    "interleaved_bottleneck_cliff",
)


def _generate_cyclic_permutation_trap(
    tasks: List[str],
    seed: int,
) -> Tuple[Dict[str, int], Dict[str, Dict[str, float]], Dict[str, float], Dict[str, List[str]]]:
    """Family 1: Cyclic Permutation Trap.

    Mathematical mechanism:
    - Saturated tight resource capacities: sum(C(r)) == N.
    - Tasks partitioned into 3 cyclic groups S0, S1, S2.
    - Greedy places S0 in R1, S1 in R2, S2 in R3.
    - 1-opt moves violate capacity; 2-opt swaps hit prohibitive off-diagonal costs.
    - True global optimum requires simultaneous 3-cycle shift: S1 -> R1, S2 -> R2, S0 -> R3.
    """
    n = len(tasks)
    rng = random.Random(seed + 101)

    c1 = n // 3
    c2 = n // 3
    c3 = n - c1 - c2
    capacities = {"R1": c1, "R2": c2, "R3": c3}

    costs: Dict[str, Dict[str, float]] = {}
    drop_penalties: Dict[str, float] = {}
    eligibility: Dict[str, List[str]] = {t: list(ALL_CANONICAL_OPTIONS) for t in tasks}

    for i, t in enumerate(tasks):
        jit = float(rng.choice([0.0, 0.5]))
        drop_penalties[t] = 100.0
        if i < c1:
            costs[t] = {
                "R1": 4.0 + jit,
                "R2": 40.0,
                "R3": 6.0 + jit,
                "DROP": 100.0,
            }
        elif i < c1 + c2:
            costs[t] = {
                "R1": 1.0 + jit,
                "R2": 4.0 + jit,
                "R3": 40.0,
                "DROP": 100.0,
            }
        else:
            costs[t] = {
                "R1": 40.0,
                "R2": 1.0 + jit,
                "R3": 4.0 + jit,
                "DROP": 100.0,
            }

    return capacities, costs, drop_penalties, eligibility


def _generate_deceptive_chasing_chain(
    tasks: List[str],
    seed: int,
) -> Tuple[Dict[str, int], Dict[str, Dict[str, float]], Dict[str, float], Dict[str, List[str]]]:
    """Family 2: Deceptive Displacement Chain.

    Mathematical mechanism:
    - Scarce bottleneck R1 contested by Decoys (greedy priority) and Victims (high drop penalty).
    - Decoys take R1, pushing Victims to DROP.
    - Escaping requires a 3-task chained displacement (DROP -> R1, R1 -> R2, R2 -> R3).
    - 1-opt is locally non-improving; 2-opt swaps with DROP or filler incur massive penalties.
    """
    n = len(tasks)
    rng = random.Random(seed + 202)

    n_d = max(1, int(n * 0.20))
    n_v = max(1, int(n * 0.20))
    c1 = n_v
    c2 = int(n * 0.40)
    c3 = n - c1 - c2
    capacities = {"R1": c1, "R2": c2, "R3": c3}

    costs: Dict[str, Dict[str, float]] = {}
    drop_penalties: Dict[str, float] = {}
    eligibility: Dict[str, List[str]] = {t: list(ALL_CANONICAL_OPTIONS) for t in tasks}

    for i, t in enumerate(tasks):
        jit = float(rng.choice([0.0, 0.5]))
        if i < n_d:
            # Decoy: greedily takes R1 (cost 2.0), but can take R2 (cost 5.0)
            costs[t] = {"R1": 2.0 + jit, "R2": 5.0 + jit, "R3": 50.0, "DROP": 100.0}
            drop_penalties[t] = 100.0
        elif i < n_d + n_v:
            # Victim: wants R1 (cost 2.0), detests R2/R3 (50.0), DROP (cost 40.0)
            costs[t] = {"R1": 2.0 + jit, "R2": 50.0, "R3": 50.0, "DROP": 40.0 + jit}
            drop_penalties[t] = 40.0 + jit
        elif i < n_d + n_v + c2:
            # Filler R2: flexible to R3 (+1 cost)
            costs[t] = {"R1": 50.0, "R2": 3.0 + jit, "R3": 4.0 + jit, "DROP": 100.0}
            drop_penalties[t] = 100.0
        else:
            # Filler R3
            costs[t] = {"R1": 50.0, "R2": 50.0, "R3": 3.0 + jit, "DROP": 100.0}
            drop_penalties[t] = 100.0

    return capacities, costs, drop_penalties, eligibility


def _generate_four_way_exchange_cycle(
    tasks: List[str],
    seed: int,
) -> Tuple[Dict[str, int], Dict[str, Dict[str, float]], Dict[str, float], Dict[str, List[str]]]:
    """Family 3: Four-Way Exchange Cycle.

    Mathematical mechanism:
    - 4-way cyclic exchange spanning all 3 physical resources and the DROP option.
    - S0 -> R1, S1 -> R2, S2 -> R3, S3 -> DROP in greedy local attractor.
    - Optimum requires coordinated 4-way shift: S3 -> R1, S0 -> R2, S1 -> R3, S2 -> DROP.
    - All 1-opt moves and all pairwise 2-opt swaps are blocked by hostile off-diagonal costs.
    """
    n = len(tasks)
    rng = random.Random(seed + 303)

    c1 = n // 4
    c2 = n // 4
    c3 = n // 4
    capacities = {"R1": c1, "R2": c2, "R3": c3}

    costs: Dict[str, Dict[str, float]] = {}
    drop_penalties: Dict[str, float] = {}
    eligibility: Dict[str, List[str]] = {t: list(ALL_CANONICAL_OPTIONS) for t in tasks}

    for i, t in enumerate(tasks):
        jit = float(rng.choice([0.0, 0.5]))
        if i < c1:
            costs[t] = {"R1": 2.0 + jit, "R2": 4.0 + jit, "R3": 40.0, "DROP": 80.0}
            drop_penalties[t] = 80.0
        elif i < c1 + c2:
            costs[t] = {"R1": 40.0, "R2": 2.0 + jit, "R3": 4.0 + jit, "DROP": 80.0}
            drop_penalties[t] = 80.0
        elif i < c1 + c2 + c3:
            costs[t] = {"R1": 40.0, "R2": 40.0, "R3": 2.0 + jit, "DROP": 15.0 + jit}
            drop_penalties[t] = 15.0 + jit
        else:
            costs[t] = {"R1": 1.0 + jit, "R2": 40.0, "R3": 40.0, "DROP": 50.0 + jit}
            drop_penalties[t] = 50.0 + jit

    return capacities, costs, drop_penalties, eligibility


def _generate_interleaved_bottleneck_cliff(
    tasks: List[str],
    seed: int,
) -> Tuple[Dict[str, int], Dict[str, Dict[str, float]], Dict[str, float], Dict[str, List[str]]]:
    """Family 4: Interleaved Bottleneck Cliff.

    Mathematical mechanism:
    - Interleaved multi-resource bottleneck cliff with cross-cutting preference cycles.
    - Combines cycle trapping with asymmetric drop release.
    - Greedy allocates decoys to physical resources, leaving tasks with high DROP penalties stranded.
    - Reallocating requires simultaneous multi-resource cyclic shifts.
    """
    n = len(tasks)
    rng = random.Random(seed + 404)

    c1 = n // 3
    c2 = n // 3
    c3 = n - c1 - c2
    capacities = {"R1": c1, "R2": c2, "R3": c3}

    costs: Dict[str, Dict[str, float]] = {}
    drop_penalties: Dict[str, float] = {}
    eligibility: Dict[str, List[str]] = {t: list(ALL_CANONICAL_OPTIONS) for t in tasks}

    for i, t in enumerate(tasks):
        jit = float(rng.choice([0.0, 0.5]))
        if i < c1:
            costs[t] = {"R1": 3.0 + jit, "R2": 40.0, "R3": 5.0 + jit, "DROP": 100.0}
            drop_penalties[t] = 100.0
        elif i < c1 + c2:
            costs[t] = {"R1": 1.0 + jit, "R2": 3.0 + jit, "R3": 40.0, "DROP": 100.0}
            drop_penalties[t] = 100.0
        elif i < c1 + c2 + (c3 // 2):
            costs[t] = {"R1": 40.0, "R2": 1.0 + jit, "R3": 3.0 + jit, "DROP": 100.0}
            drop_penalties[t] = 100.0
        else:
            costs[t] = {"R1": 40.0, "R2": 4.0 + jit, "R3": 40.0, "DROP": 10.0 + jit}
            drop_penalties[t] = 10.0 + jit

    return capacities, costs, drop_penalties, eligibility


def generate_adversarial_instance(
    family: str,
    n: int,
    seed: int,
    instance_id: Optional[str] = None,
    metadata_extra: Optional[Dict[str, Any]] = None,
    fast_path: bool = False,
) -> Dict[str, Any]:
    """Generate a reproducible adversarial candidate instance for constrained_resource_allocation.

    Args:
        family: Structural difficulty family name.
        n: Number of tasks (e.g. 10, 25, 50, 100, 200, 500, 1000).
        seed: Deterministic integer seed.
        instance_id: Optional explicit instance identifier.
        metadata_extra: Optional additional metadata fields.
        fast_path: If True, bypass expensive O(N^4) exact combinatorial state counting
            (recommended for N >= 200). Feasibility is verified via an independently
            validated witness and exact_feasible_count is recorded as 'NOT_COMPUTED'.

    Returns:
        Canonical JSON-serializable dictionary payload with SHA-256 digest.
    """
    if family not in SUPPORTED_ADVERSARIAL_FAMILIES:
        raise ValueError(
            f"Unsupported adversarial family '{family}'. Allowed: {SUPPORTED_ADVERSARIAL_FAMILIES}"
        )
    if not isinstance(n, int) or n < 4:
        raise ValueError(f"Task count n must be an integer >= 4, got {n}")

    task_format = f"T{{:0{len(str(n))}d}}" if n >= 10 else "T{:02d}"
    tasks = [task_format.format(i + 1) for i in range(n)]

    if family == "cyclic_permutation_trap":
        capacities, costs, drop_penalties, eligibility = _generate_cyclic_permutation_trap(tasks, seed)
    elif family == "deceptive_chasing_chain":
        capacities, costs, drop_penalties, eligibility = _generate_deceptive_chasing_chain(tasks, seed)
    elif family == "four_way_exchange_cycle":
        capacities, costs, drop_penalties, eligibility = _generate_four_way_exchange_cycle(tasks, seed)
    elif family == "interleaved_bottleneck_cliff":
        capacities, costs, drop_penalties, eligibility = _generate_interleaved_bottleneck_cliff(tasks, seed)
    else:
        raise ValueError(f"Unhandled family {family}")

    # Combinatorial state space size
    total_states = 1
    for t in tasks:
        total_states *= len(eligibility[t])

    if fast_path:
        feas_cnt_str = "NOT_COMPUTED"
        phi_f: Optional[float] = None
        actual_band = "NOT_COMPUTED"
    else:
        feas_cnt = count_feasible_dp(tasks, capacities, eligibility)
        feas_cnt_str = str(feas_cnt)
        phi_f = feas_cnt / total_states
        actual_band = classify_pressure_band(phi_f)

    inst_id = instance_id or f"ra_adv_{family}_n{n}_s{seed}"
    num_variables = sum(len(eligibility[t]) for t in tasks)

    # Validate problem invariants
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
            "generator_version": ADVERSARIAL_GENERATOR_VERSION,
            "adversarial_family": family,
            "seed": seed,
            "pressure_band": actual_band,
            "exact_feasible_fraction": phi_f,
            "exact_feasible_count": feas_cnt_str,
            "total_states": str(total_states),
            "fast_path": fast_path,
        },
    )
    validate_resource_allocation_problem(problem)

    # Construct and independently validate feasibility witness
    witness = construct_feasibility_witness(problem)
    val_report = validate_candidate_solution(problem, witness)
    if not val_report.is_feasible or not val_report.is_structurally_valid:
        raise RuntimeError(
            f"Adversarial instance failed independent feasibility validation: {val_report.error_messages}"
        )

    meta = {
        "generator_version": ADVERSARIAL_GENERATOR_VERSION,
        "adversarial_family": family,
        "seed": seed,
        "pressure_band": actual_band,
        "exact_feasible_fraction": phi_f,
        "exact_feasible_count": feas_cnt_str,
        "total_states": str(total_states),
        "fast_path": fast_path,
        "feasible_witness_verified": True,
    }
    if metadata_extra:
        meta.update(metadata_extra)

    raw_payload: Dict[str, Any] = {
        "problem_id": inst_id,
        "problem_type": "constrained_resource_allocation",
        "family": family,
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
        "exact_feasible_count": feas_cnt_str,
        "total_states": str(total_states),
        "feasibility_witness": {
            "assignment": witness.assignment,
            "objective": val_report.recalculated_objective,
            "validation_status": val_report.validation_status,
        },
        "generator_version": ADVERSARIAL_GENERATOR_VERSION,
        "seed": seed,
        "status": "CANDIDATE",
        "metadata": meta,
        "known_limitations": [
            "Generated to probe 1-opt and 2-opt local search limitations against CP-SAT.",
            "Certified optimality gaps apply only when CP-SAT proves mathematical optimality.",
            "Heuristic optimality gaps do not imply quantum superiority.",
            "Simulated gate-level quantum solvers (> 16 logical variables) cannot directly execute these instances.",
        ],
    }

    serialized = json.dumps(raw_payload, sort_keys=True)
    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    raw_payload["sha256"] = digest

    return raw_payload
