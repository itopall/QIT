"""Structured execution plan for QIT multi-solver orchestration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from qit_solver.constants import (
    AUTO_SOLVER_ID,
    CLASSICAL_HEURISTIC_SOLVER_ID,
    COMPARE_MODE,
    DEFAULT_EXACT_SAFETY_GUARD,
    DEFAULT_EXACT_SEARCH_SPACE_LIMIT,
    DEFAULT_QUANTUM_MAX_QUBITS,
    EXACT_REFERENCE_SOLVER_ID,
    QUANTUM_LOCAL_SOLVER_ID,
)
from qit_solver.model import ResourceAllocationProblem
from qit_solver.selector import compute_exact_search_space, select_solver


@dataclass(frozen=True)
class PlannedSolver:
    """A solver included in the execution plan."""

    solver_id: str
    is_skipped: bool = False
    skip_reason: Optional[str] = None


@dataclass(frozen=True)
class ExecutionPlan:
    """Structured plan identifying solvers to execute or skip."""

    requested_mode: str
    solvers_to_execute: List[str]
    skipped_solvers: Dict[str, str]  # solver_id -> skip_reason
    reason: str
    estimated_exact_search_space: int
    selection_threshold: int
    safety_guard: int
    allow_unsafe_exact: bool
    include_quantum: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "requested_mode": self.requested_mode,
            "solvers_to_execute": list(self.solvers_to_execute),
            "skipped_solvers": dict(self.skipped_solvers),
            "reason": self.reason,
            "estimated_exact_search_space": self.estimated_exact_search_space,
            "selection_threshold": self.selection_threshold,
            "safety_guard": self.safety_guard,
            "allow_unsafe_exact": self.allow_unsafe_exact,
            "include_quantum": self.include_quantum,
        }


def build_execution_plan(
    problem: ResourceAllocationProblem,
    requested_mode: str = AUTO_SOLVER_ID,
    threshold: int = DEFAULT_EXACT_SEARCH_SPACE_LIMIT,
    safety_guard: int = DEFAULT_EXACT_SAFETY_GUARD,
    allow_unsafe_exact: bool = False,
    include_quantum: bool = False,
    max_quantum_qubits: int = DEFAULT_QUANTUM_MAX_QUBITS,
    prefer_cp_sat: bool = True,
) -> ExecutionPlan:
    """Build structured execution plan separating selection policy from execution.

    Policies:
    1. 'auto':
       - small search space (<= threshold): [exact_reference]
       - large search space (> threshold): [classical_heuristic]
    2. 'exact_reference':
       - if search space > safety_guard and not allow_unsafe_exact:
         can either fail at execution or plan. For explicit requested exact_reference,
         it is included in solvers_to_execute (and execution will enforce guard / error).
    3. 'classical_heuristic':
       - [classical_heuristic]
    4. 'quantum_local':
       - [quantum_local]
    5. 'compare':
       - Solvers considered: [exact_reference, classical_heuristic] (+ [quantum_local] if include_quantum=True).
       - If search space <= safety_guard or allow_unsafe_exact:
         solvers_to_execute includes exact_reference and classical_heuristic.
       - If search space > safety_guard and not allow_unsafe_exact:
         classical_heuristic executes; exact_reference is skipped with explicit reason.
       - If include_quantum is True:
         checks quantum capability (logical variables <= max_quantum_qubits).
         If capable, includes quantum_local.
         If incapable, records quantum_local in skipped_solvers with explicit reason.
    """
    estimated_search_space = compute_exact_search_space(problem)

    solvers_to_execute: List[str] = []
    skipped_solvers: Dict[str, str] = {}
    reason: str

    if requested_mode == AUTO_SOLVER_ID:
        decision = select_solver(problem, threshold=threshold, prefer_cp_sat=prefer_cp_sat)
        target_solver = decision.selected_solver
        solvers_to_execute.append(target_solver)
        reason = decision.selection_reason

    elif requested_mode == COMPARE_MODE:
        # Classical heuristic is always safe to run
        solvers_to_execute.append(CLASSICAL_HEURISTIC_SOLVER_ID)

        # Check exact safety guard
        if estimated_search_space <= safety_guard or allow_unsafe_exact:
            # Deterministic ordering: exact_reference, classical_heuristic
            solvers_to_execute = [EXACT_REFERENCE_SOLVER_ID, CLASSICAL_HEURISTIC_SOLVER_ID]
            if allow_unsafe_exact and estimated_search_space > safety_guard:
                reason = (
                    f"Comparison mode executing both {EXACT_REFERENCE_SOLVER_ID} and "
                    f"{CLASSICAL_HEURISTIC_SOLVER_ID} (unsafe exact explicitly allowed)."
                )
            else:
                reason = (
                    f"Comparison mode executing both {EXACT_REFERENCE_SOLVER_ID} and "
                    f"{CLASSICAL_HEURISTIC_SOLVER_ID} within safety guard ({estimated_search_space} <= {safety_guard})."
                )
        else:
            skip_msg = (
                f"Estimated search space ({estimated_search_space}) exceeds safety guard ({safety_guard}). "
                f"Skipped exact_reference by default to prevent massive exhaustive enumeration."
            )
            skipped_solvers[EXACT_REFERENCE_SOLVER_ID] = skip_msg
            reason = (
                f"Comparison mode executing {CLASSICAL_HEURISTIC_SOLVER_ID}; "
                f"{EXACT_REFERENCE_SOLVER_ID} skipped due to safety guard."
            )

        # Check quantum participation if requested
        if include_quantum:
            total_vars = sum(len(problem.get_eligible_options(t)) for t in problem.tasks)
            if total_vars <= max_quantum_qubits:
                solvers_to_execute.append(QUANTUM_LOCAL_SOLVER_ID)
                reason += f" Including {QUANTUM_LOCAL_SOLVER_ID} ({total_vars} <= {max_quantum_qubits} qubits)."
            else:
                q_skip_msg = (
                    f"Problem requires {total_vars} logical qubits/variables, exceeding quantum-local "
                    f"capability limit of {max_quantum_qubits} qubits. Skipped quantum_local."
                )
                skipped_solvers[QUANTUM_LOCAL_SOLVER_ID] = q_skip_msg
                reason += f" {QUANTUM_LOCAL_SOLVER_ID} skipped due to size limit ({total_vars} > {max_quantum_qubits})."

    else:
        # Explicit solver ID requested (e.g., EXACT_REFERENCE_SOLVER_ID, CLASSICAL_HEURISTIC_SOLVER_ID, QUANTUM_LOCAL_SOLVER_ID)
        solvers_to_execute.append(requested_mode)
        reason = f"Explicitly requested solver '{requested_mode}'."

    return ExecutionPlan(
        requested_mode=requested_mode,
        solvers_to_execute=solvers_to_execute,
        skipped_solvers=skipped_solvers,
        reason=reason,
        estimated_exact_search_space=estimated_search_space,
        selection_threshold=threshold,
        safety_guard=safety_guard,
        allow_unsafe_exact=allow_unsafe_exact,
        include_quantum=include_quantum,
    )
