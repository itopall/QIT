"""Solver registry for QIT Solver."""

from __future__ import annotations

from typing import Dict, List, Optional

from qit_solver.adapter import (
    ClassicalHeuristicAdapter,
    ExactReferenceAdapter,
    QuantumLocalAdapter,
    SolverAdapter,
)
from qit_solver.constants import (
    CLASSICAL_HEURISTIC_SOLVER_ID,
    EXACT_REFERENCE_SOLVER_ID,
    QUANTUM_LOCAL_SOLVER_ID,
)
from qit_solver.exceptions import SolverExecutionError


class SolverRegistry:
    """Explicit, deterministic registry for production solvers."""

    def __init__(self) -> None:
        self._solvers: Dict[str, SolverAdapter] = {}

    def register(self, adapter: SolverAdapter) -> None:
        """Register a solver adapter. Rejects duplicates."""
        sid = adapter.solver_id
        if not sid or not isinstance(sid, str):
            raise SolverExecutionError(f"Invalid solver_id: {sid}")
        if sid in self._solvers:
            raise SolverExecutionError(f"Duplicate solver registration: solver_id '{sid}' already registered.")
        self._solvers[sid] = adapter

    def get(self, solver_id: str) -> SolverAdapter:
        """Retrieve a solver adapter by id. Fails clearly on unknown solver."""
        if solver_id not in self._solvers:
            raise SolverExecutionError(
                f"Unknown solver_id '{solver_id}'. Registered solvers: {list(self.list_solver_ids())}"
            )
        return self._solvers[solver_id]

    def has(self, solver_id: str) -> bool:
        """Check if a solver is registered."""
        return solver_id in self._solvers

    def list_solver_ids(self) -> List[str]:
        """List registered solver IDs in deterministic order."""
        return sorted(self._solvers.keys())


def create_default_registry() -> SolverRegistry:
    """Create registry with standard production solvers."""
    registry = SolverRegistry()
    registry.register(ExactReferenceAdapter())
    registry.register(ClassicalHeuristicAdapter())
    registry.register(QuantumLocalAdapter())
    return registry
