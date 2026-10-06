"""Heuristic solver and selector policy constants."""

from __future__ import annotations

# Solver IDs and Modes
EXACT_REFERENCE_SOLVER_ID = "exact_reference"
CLASSICAL_HEURISTIC_SOLVER_ID = "classical_heuristic"
QUANTUM_LOCAL_SOLVER_ID = "quantum_local"
AUTO_SOLVER_ID = "auto"
COMPARE_MODE = "compare"

SUPPORTED_SOLVER_IDS = (
    AUTO_SOLVER_ID,
    EXACT_REFERENCE_SOLVER_ID,
    CLASSICAL_HEURISTIC_SOLVER_ID,
    QUANTUM_LOCAL_SOLVER_ID,
    COMPARE_MODE,
)

# Deterministic threshold for exact enumeration search space
# product(len(eligible_options_for_task)) <= EXACT_SEARCH_SPACE_LIMIT selects exact_reference.
# 10,000 provides instant unit/integration test execution while cleanly routing
# realistic instances to classical_heuristic.
DEFAULT_EXACT_SEARCH_SPACE_LIMIT: int = 10_000

# Safety guard against accidental massive exhaustive enumeration.
# If caller requests exact_reference on an instance whose search space exceeds this guard,
# execution is blocked unless allow_unsafe_exact=True (or --allow-unsafe-exact on CLI).
DEFAULT_EXACT_SAFETY_GUARD: int = 50_000

# Quantum local simulator capability limit (maximum logical variables / simulated qubits)
DEFAULT_QUANTUM_MAX_QUBITS: int = 16
