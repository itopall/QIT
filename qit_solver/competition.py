"""Candidate record, pool, competition diagnostics and winner selection for QIT Solver."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from qit_solver.execution_plan import ExecutionPlan
from qit_solver.validator import ValidationReport

# Explicit deterministic solver tie-breaking priority.
# Lower integer means higher priority.
# Priority: 1. exact_reference, 2. classical_heuristic, 3. quantum_local.
SOLVER_PRIORITY: Dict[str, int] = {
    "exact_reference": 0,
    "classical_heuristic": 1,
    "quantum_local": 2,
}
DEFAULT_SOLVER_PRIORITY = 99



@dataclass(frozen=True)
class CandidateRecord:
    """Structured candidate record retaining immutable solver provenance and independent validation outcomes."""

    solver_id: str
    solver_status: str
    assignment: Optional[Dict[str, str]]
    solver_reported_objective: Optional[float]
    solver_metadata: Optional[Dict[str, Any]]
    validation_report: Optional[ValidationReport]
    recalculated_objective: Optional[float]
    objective_integrity_status: str
    is_accepted: bool
    rejection_reason: Optional[str]
    is_execution_failure: bool = False
    execution_error: Optional[str] = None
    execution_exception: Any = field(default=None, repr=False, compare=False)
    # Process-local exact execution proof (qit_solver.optimality); never serialized, compared or shown.
    execution_proof: Any = field(default=None, repr=False, compare=False)

    def to_dict(self) -> Dict[str, Any]:
        d: Dict[str, Any] = {
            "solver_id": self.solver_id,
            "solver_status": self.solver_status,
            "assignment": dict(self.assignment) if self.assignment is not None else None,
            "solver_reported_objective": self.solver_reported_objective,
            "recalculated_objective": self.recalculated_objective,
            "objective_integrity_status": self.objective_integrity_status,
            "is_accepted": self.is_accepted,
            "rejection_reason": self.rejection_reason,
            "is_execution_failure": self.is_execution_failure,
            "execution_error": self.execution_error,
        }
        if self.solver_metadata is not None:
            d["solver_metadata"] = dict(self.solver_metadata)
        if self.validation_report is not None:
            d["validation_report"] = self.validation_report.to_dict()
        return d


@dataclass(frozen=True)
class CandidatePool:
    """Collection of candidate records evaluated during multi-solver competition."""

    records: List[CandidateRecord] = field(default_factory=list)

    @property
    def total_candidates(self) -> int:
        """Total records generated (excluding pure solver launch exceptions if tracked separately, or all)."""
        return len(self.records)

    @property
    def accepted_candidates(self) -> List[CandidateRecord]:
        return [r for r in self.records if r.is_accepted]

    @property
    def rejected_candidates(self) -> List[CandidateRecord]:
        return [r for r in self.records if not r.is_accepted and not r.is_execution_failure]

    @property
    def execution_failures(self) -> List[CandidateRecord]:
        return [r for r in self.records if r.is_execution_failure]

    def to_dict(self) -> List[Dict[str, Any]]:
        return [r.to_dict() for r in self.records]


@dataclass(frozen=True)
class CompetitionResult:
    """Structured result of multi-solver competition execution."""

    problem_id: str
    problem_type: str
    requested_mode: str
    execution_plan: ExecutionPlan
    candidate_count: int
    accepted_candidate_count: int
    rejected_candidate_count: int
    skipped_solver_count: int
    execution_failure_count: int
    winner_solver: Optional[str]
    winner_assignment: Optional[Dict[str, str]]
    winner_recalculated_objective: Optional[float]
    winner_validation_status: Optional[str]
    candidates: List[CandidateRecord]
    diagnostics: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "problem_id": self.problem_id,
            "problem_type": self.problem_type,
            "requested_mode": self.requested_mode,
            "requested_solver_mode": self.requested_mode,
            "selected_solver": self.winner_solver,
            "validation_status": self.winner_validation_status or "INVALID",
            "objective_name": "total_cost",
            "objective_value": self.winner_recalculated_objective,
            "solution": dict(self.winner_assignment) if self.winner_assignment is not None else None,
            "metadata": {"execution_plan": self.execution_plan.to_dict()},
            "execution_plan": self.execution_plan.to_dict(),
            "candidate_count": self.candidate_count,
            "accepted_candidate_count": self.accepted_candidate_count,
            "rejected_candidate_count": self.rejected_candidate_count,
            "skipped_solver_count": self.skipped_solver_count,
            "execution_failure_count": self.execution_failure_count,
            "winner_solver": self.winner_solver,
            "winner_assignment": dict(self.winner_assignment) if self.winner_assignment is not None else None,
            "winner_recalculated_objective": self.winner_recalculated_objective,
            "winner_validation_status": self.winner_validation_status,
            "candidates": [c.to_dict() for c in self.candidates],
            "diagnostics": dict(self.diagnostics),
        }


def make_deterministic_assignment_key(assignment: Optional[Dict[str, str]]) -> Tuple[Tuple[str, str], ...]:
    """Sort assignment by task key to guarantee deterministic string comparison."""
    if assignment is None:
        return ()
    return tuple(sorted(assignment.items()))


def select_best_valid_candidate(candidates: List[CandidateRecord]) -> Optional[CandidateRecord]:
    """Deterministically select the best candidate among accepted valid candidates.

    Rules:
    - ONLY accepted candidates (is_accepted == True) are eligible.
    - NEVER rank candidates by solver-reported objective.
    - Primary ranking: lowest independently recalculated objective.
    - Tie-break 1: explicit solver priority (lower integer has priority).
    - Tie-break 2: deterministic sorted assignment representation.

    Returns:
        Best CandidateRecord or None if no accepted candidates exist.
    """
    accepted = [c for c in candidates if c.is_accepted]
    if not accepted:
        return None

    def candidate_sort_key(c: CandidateRecord) -> Tuple[float, int, Tuple[Tuple[str, str], ...]]:
        # recalculated_objective is guaranteed to be a float for accepted candidates
        obj = c.recalculated_objective if c.recalculated_objective is not None else float("inf")
        priority = SOLVER_PRIORITY.get(c.solver_id, DEFAULT_SOLVER_PRIORITY)
        assign_key = make_deterministic_assignment_key(c.assignment)
        return (obj, priority, assign_key)

    accepted_sorted = sorted(accepted, key=candidate_sort_key)
    return accepted_sorted[0]
