"""Deterministic, provenance-aware classical repair for invalid quantum samples."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from qit_solver.model import ResourceAllocationProblem
from qit_solver.quantum_decoding import decode_quantum_sample
from qit_solver.quantum_encoding import QuantumEncoding, encode_problem
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

PROVENANCE_RAW_QUANTUM_FEASIBLE = "RAW_QUANTUM_FEASIBLE"
PROVENANCE_CLASSICAL_REPAIRED = "CLASSICAL_REPAIRED"
PROVENANCE_REPAIR_FAILED = "REPAIR_FAILED"

DEFAULT_MAX_REPAIR_NODES = 10000


@dataclass(frozen=True)
class RepairResult:
    """Outcome and provenance tracking of a classical repair operation."""

    status: str  # PROVENANCE_RAW_QUANTUM_FEASIBLE, PROVENANCE_CLASSICAL_REPAIRED, PROVENANCE_REPAIR_FAILED
    original_bitstring: str
    repaired_bitstring: Optional[str]
    repaired_assignment: Optional[Dict[str, str]]
    repair_distance: Optional[int]
    recalculated_objective: Optional[float]
    repair_steps: int
    execution_time: float
    error_message: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "original_bitstring": self.original_bitstring,
            "repaired_bitstring": self.repaired_bitstring,
            "repaired_assignment": dict(self.repaired_assignment) if self.repaired_assignment else None,
            "repair_distance": self.repair_distance,
            "recalculated_objective": self.recalculated_objective,
            "repair_steps": self.repair_steps,
            "execution_time": self.execution_time,
            "error_message": self.error_message,
        }


def assignment_to_bitstring(assignment: Dict[str, str], encoding: QuantumEncoding) -> str:
    """Encode an assignment mapping into a computational basis bitstring.

    Qiskit bitstring order is |q_{n-1} ... q_0>, so reversed(bitstring)[q] gives the state of qubit q.
    """
    n = encoding.num_logical_variables
    bits = [0] * n
    for q, (task, option) in enumerate(encoding.var_map):
        if assignment.get(task) == option:
            bits[q] = 1
    return "".join(str(b) for b in reversed(bits))


def bitstring_hamming_distance(s1: str, s2: str) -> int:
    """Compute Hamming distance between two bitstrings of equal length."""
    if len(s1) != len(s2):
        raise ValueError(f"Bitstring length mismatch: {len(s1)} != {len(s2)}")
    return sum(1 for a, b in zip(s1, s2) if a != b)


def repair_quantum_sample(
    bitstring: str,
    problem: ResourceAllocationProblem,
    encoding: QuantumEncoding,
    max_search_nodes: int = DEFAULT_MAX_REPAIR_NODES,
) -> RepairResult:
    """Deterministically repair an invalid quantum bitstring sample into a feasible assignment.

    Handles:
    - Missing task assignments (zero active options)
    - Multiple active options per task (>1 active options)
    - Resource capacity conflicts (oversubscribed resources)
    - Ineligible assignments (bits corresponding to invalid or disallowed options)

    Uses original task costs and problem eligibility rules.
    If no feasible assignment exists or search bounds are exceeded, returns REPAIR_FAILED.
    """
    start_time = time.perf_counter()

    # 1. Structural bitstring validation
    if not isinstance(bitstring, str) or len(bitstring) != encoding.num_logical_variables or not all(c in "01" for c in bitstring):
        return RepairResult(
            status=PROVENANCE_REPAIR_FAILED,
            original_bitstring=bitstring,
            repaired_bitstring=None,
            repaired_assignment=None,
            repair_distance=None,
            recalculated_objective=None,
            repair_steps=0,
            execution_time=time.perf_counter() - start_time,
            error_message="Invalid bitstring format or length mismatch",
        )

    # 2. Check if already raw feasible without any repair
    raw_decoded = decode_quantum_sample(bitstring, problem, encoding)
    if raw_decoded is not None:
        raw_cand = CandidateAssignment(assignment=raw_decoded, solver_id="quantum_local")
        raw_rep = validate_candidate_solution(problem, raw_cand)
        if raw_rep.is_structurally_valid and raw_rep.is_feasible and raw_rep.recalculated_objective is not None:
            return RepairResult(
                status=PROVENANCE_RAW_QUANTUM_FEASIBLE,
                original_bitstring=bitstring,
                repaired_bitstring=bitstring,
                repaired_assignment=raw_decoded,
                repair_distance=0,
                recalculated_objective=raw_rep.recalculated_objective,
                repair_steps=0,
                execution_time=time.perf_counter() - start_time,
                error_message=None,
            )

    # 3. Extract active options from bitstring and structure candidate options
    bits = [int(b) for b in reversed(bitstring)]
    tasks = list(problem.tasks)
    num_tasks = len(tasks)

    # Early rejection if total physical capacity is strictly less than task count when drop is disabled
    total_capacity = sum(problem.capacities.values())
    if not problem.drop_enabled and total_capacity < num_tasks:
        return RepairResult(
            status=PROVENANCE_REPAIR_FAILED,
            original_bitstring=bitstring,
            repaired_bitstring=None,
            repaired_assignment=None,
            repair_distance=None,
            recalculated_objective=None,
            repair_steps=0,
            execution_time=time.perf_counter() - start_time,
            error_message="Total physical capacity is less than the number of tasks and DROP is disabled",
        )

    qubit_for_opt = {(t, opt): q for q, (t, opt) in enumerate(encoding.var_map)}
    task_qubits = {t: [q for q, (t_name, _) in enumerate(encoding.var_map) if t_name == t] for t in tasks}
    active_bits = {t: sum(bits[q] for q in task_qubits[t]) for t in tasks}

    ordered_options: Dict[str, List[str]] = {}
    task_option_dist: Dict[str, Dict[str, int]] = {}
    min_h: Dict[str, int] = {}

    for t in tasks:
        eligible = set(problem.get_eligible_options(t))
        if not eligible:
            return RepairResult(
                status=PROVENANCE_REPAIR_FAILED,
                original_bitstring=bitstring,
                repaired_bitstring=None,
                repaired_assignment=None,
                repair_distance=None,
                recalculated_objective=None,
                repair_steps=0,
                execution_time=time.perf_counter() - start_time,
                error_message=f"Task '{t}' has no eligible options",
            )

        task_option_dist[t] = {}
        for opt in eligible:
            q = qubit_for_opt.get((t, opt))
            is_active = (bits[q] == 1) if q is not None else False
            task_option_dist[t][opt] = (active_bits[t] - 1) if is_active else (active_bits[t] + 1)

        min_h[t] = min(task_option_dist[t].values())
        # Sort options primarily by Hamming distance contribution, then problem cost, then option name
        ordered_options[t] = sorted(
            eligible,
            key=lambda opt: (task_option_dist[t][opt], problem.get_cost(t, opt), opt),
        )

    # Suffix lower bound on remaining Hamming distance for branch-and-bound pruning
    suffix_min_dist = [0] * (num_tasks + 1)
    for i in range(num_tasks - 1, -1, -1):
        suffix_min_dist[i] = suffix_min_dist[i + 1] + min_h[tasks[i]]

    # 4. Deterministic bounded backtracking search
    # Ordering:
    # 1. Feasibility is mandatory (capacity & eligibility enforced during search)
    # 2. Minimize Hamming distance to original bitstring
    # 3. Minimize original problem objective
    # 4. Deterministic tie-breaking on assignment tuple
    current_assignment: Dict[str, str] = {}
    current_usage: Dict[str, int] = {r: 0 for r in problem.resources}
    best_assignment: Optional[Dict[str, str]] = None
    best_key: Optional[Tuple[int, float, Tuple[str, ...]]] = None
    node_count = 0
    budget_exhausted = False

    def backtrack(task_idx: int, current_dist: int, current_cost: float) -> None:
        nonlocal node_count, best_assignment, best_key, budget_exhausted
        node_count += 1
        if node_count > max_search_nodes:
            budget_exhausted = True
            return

        if best_key is not None and (current_dist + suffix_min_dist[task_idx]) > best_key[0]:
            return

        if task_idx == num_tasks:
            cost = round(current_cost, 9)
            key = (current_dist, cost, tuple(current_assignment[t] for t in tasks))
            if best_key is None or key < best_key:
                best_key = key
                best_assignment = dict(current_assignment)
            return

        t = tasks[task_idx]
        rem_tasks = num_tasks - 1 - task_idx

        for opt in ordered_options[t]:
            opt_dist = task_option_dist[t][opt]
            opt_cost = problem.get_cost(t, opt)

            if opt in problem.resources:
                if current_usage[opt] >= problem.capacities[opt]:
                    continue
                if not problem.drop_enabled:
                    rem_physical_cap = sum(problem.capacities[r] - current_usage[r] for r in problem.resources) - 1
                    if rem_physical_cap < rem_tasks:
                        continue
                current_usage[opt] += 1
                current_assignment[t] = opt
                backtrack(task_idx + 1, current_dist + opt_dist, current_cost + opt_cost)
                current_usage[opt] -= 1
                del current_assignment[t]
            else:
                if not problem.drop_enabled and opt == problem.drop_option:
                    continue
                current_assignment[t] = opt
                backtrack(task_idx + 1, current_dist + opt_dist, current_cost + opt_cost)
                del current_assignment[t]

            if budget_exhausted:
                return

    backtrack(0, 0, 0.0)

    if budget_exhausted:
        return RepairResult(
            status=PROVENANCE_REPAIR_FAILED,
            original_bitstring=bitstring,
            repaired_bitstring=None,
            repaired_assignment=None,
            repair_distance=None,
            recalculated_objective=None,
            repair_steps=node_count,
            execution_time=time.perf_counter() - start_time,
            error_message="Search budget exhausted before proving optimal repair distance",
        )

    if best_assignment is None:
        return RepairResult(
            status=PROVENANCE_REPAIR_FAILED,
            original_bitstring=bitstring,
            repaired_bitstring=None,
            repaired_assignment=None,
            repair_distance=None,
            recalculated_objective=None,
            repair_steps=node_count,
            execution_time=time.perf_counter() - start_time,
            error_message="No feasible assignment found within search bounds",
        )

    # 5. Independent validation gate
    cand = CandidateAssignment(
        assignment=best_assignment,
        solver_reported_objective=best_key[1],
        solver_id="quantum_local",
    )
    rep = validate_candidate_solution(problem, cand)

    if (
        not rep.is_structurally_valid
        or not rep.is_feasible
        or rep.total_capacity_violations > 0
        or rep.is_objective_consistent is False
        or rep.recalculated_objective is None
    ):
        return RepairResult(
            status=PROVENANCE_REPAIR_FAILED,
            original_bitstring=bitstring,
            repaired_bitstring=None,
            repaired_assignment=None,
            repair_distance=None,
            recalculated_objective=None,
            repair_steps=node_count,
            execution_time=time.perf_counter() - start_time,
            error_message="Repaired candidate failed independent validation: " + "; ".join(rep.error_messages),
        )

    repaired_bitstring = assignment_to_bitstring(best_assignment, encoding)
    dist = bitstring_hamming_distance(bitstring, repaired_bitstring)
    assert dist == best_key[0], f"Distance mismatch: computed {dist} != tracked {best_key[0]}"

    return RepairResult(
        status=PROVENANCE_CLASSICAL_REPAIRED,
        original_bitstring=bitstring,
        repaired_bitstring=repaired_bitstring,
        repaired_assignment=best_assignment,
        repair_distance=dist,
        recalculated_objective=rep.recalculated_objective,
        repair_steps=node_count,
        execution_time=time.perf_counter() - start_time,
        error_message=None,
    )


def repair_assignment(
    assignment: Dict[str, str],
    problem: ResourceAllocationProblem,
    encoding: Optional[QuantumEncoding] = None,
    max_search_nodes: int = DEFAULT_MAX_REPAIR_NODES,
) -> RepairResult:
    """Repair an assignment mapping by encoding to bitstring and applying repair."""
    enc = encoding or encode_problem(problem)
    bitstring = assignment_to_bitstring(assignment, enc)
    return repair_quantum_sample(bitstring, problem, enc, max_search_nodes=max_search_nodes)
