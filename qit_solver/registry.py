"""Solver registry for QIT Solver."""

from __future__ import annotations

from typing import Dict, List, Optional

from qit_solver.adapter import (
    AdaptiveLNSAdapter,
    ClassicalHeuristicAdapter,
    CPSATSolverAdapter,
    ExactReferenceAdapter,
    QuantumLocalAdapter,
    RandomRawAdapter,
    RandomRepairedAdapter,
    SolverAdapter,
)
from qit_solver.constants import (
    ADAPTIVE_LNS_SOLVER_ID,
    ADAPTIVE_LNS_MATCHED_SOLVER_ID,
    CLASSICAL_HEURISTIC_SOLVER_ID,
    CP_SAT_SOLVER_ID,
    EXACT_REFERENCE_SOLVER_ID,
    QUANTUM_LOCAL_SOLVER_ID,
    QUANTUM_RAW_SOLVER_ID,
    QUANTUM_REPAIRED_SOLVER_ID,
    RANDOM_RAW_SOLVER_ID,
    RANDOM_REPAIRED_SOLVER_ID,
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


def create_default_registry(include_controls: bool = False, include_cp_sat: bool = True, include_adaptive_lns: bool = True) -> SolverRegistry:
    """Create registry with standard production solvers, optionally including control solvers or CP-SAT."""
    registry = SolverRegistry()
    registry.register(ExactReferenceAdapter())
    registry.register(ClassicalHeuristicAdapter())
    registry.register(QuantumLocalAdapter())
    if include_cp_sat:
        register_cp_sat_solver(registry)
    if include_adaptive_lns:
        register_adaptive_lns_solver(registry)
    if include_controls:
        register_control_solvers(registry)
    return registry


def register_adaptive_lns_solver(registry: SolverRegistry) -> None:
    """Register Adaptive LNS (Matched) solver adapters into an existing registry."""
    if not registry.has(ADAPTIVE_LNS_SOLVER_ID):
        registry.register(AdaptiveLNSAdapter(solver_id=ADAPTIVE_LNS_SOLVER_ID))
    if not registry.has(ADAPTIVE_LNS_MATCHED_SOLVER_ID):
        registry.register(AdaptiveLNSAdapter(solver_id=ADAPTIVE_LNS_MATCHED_SOLVER_ID))


def register_cp_sat_solver(registry: SolverRegistry) -> None:
    """Register CP-SAT solver adapter into an existing registry."""
    if not registry.has(CP_SAT_SOLVER_ID):
        registry.register(CPSATSolverAdapter())


def register_control_solvers(registry: SolverRegistry) -> None:
    """Register random sampling control adapters and quantum variants into an existing registry."""
    if not registry.has(QUANTUM_RAW_SOLVER_ID):
        registry.register(QuantumLocalAdapter(solver_id=QUANTUM_RAW_SOLVER_ID, enable_repair=False))
    if not registry.has(QUANTUM_REPAIRED_SOLVER_ID):
        registry.register(QuantumLocalAdapter(solver_id=QUANTUM_REPAIRED_SOLVER_ID, enable_repair=True))
    if not registry.has(RANDOM_RAW_SOLVER_ID):
        registry.register(RandomRawAdapter())
    if not registry.has(RANDOM_REPAIRED_SOLVER_ID):
        registry.register(RandomRepairedAdapter())
