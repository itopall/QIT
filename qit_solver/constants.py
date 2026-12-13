"""Heuristic solver and selector policy constants."""

from __future__ import annotations

# Solver IDs and Modes
EXACT_REFERENCE_SOLVER_ID = "exact_reference"
CLASSICAL_HEURISTIC_SOLVER_ID = "classical_heuristic"
CP_SAT_SOLVER_ID = "cp_sat"
ADAPTIVE_LNS_SOLVER_ID = "adaptive_lns"
ADAPTIVE_LNS_MATCHED_SOLVER_ID = "adaptive_lns_matched"
QUANTUM_LOCAL_SOLVER_ID = "quantum_local"
QUANTUM_RAW_SOLVER_ID = "quantum_raw"
QUANTUM_REPAIRED_SOLVER_ID = "quantum_repaired"
RANDOM_RAW_SOLVER_ID = "random_raw"
RANDOM_REPAIRED_SOLVER_ID = "random_repaired"
AUTO_SOLVER_ID = "auto"
COMPARE_MODE = "compare"

CONTROL_SOLVER_IDS = (
    QUANTUM_RAW_SOLVER_ID,
    QUANTUM_REPAIRED_SOLVER_ID,
    RANDOM_RAW_SOLVER_ID,
    RANDOM_REPAIRED_SOLVER_ID,
)

STOCHASTIC_SOLVER_IDS = (
    QUANTUM_LOCAL_SOLVER_ID,
    QUANTUM_RAW_SOLVER_ID,
    QUANTUM_REPAIRED_SOLVER_ID,
    RANDOM_RAW_SOLVER_ID,
    RANDOM_REPAIRED_SOLVER_ID,
)

BENCHMARK_SOLVER_MODES = (
    EXACT_REFERENCE_SOLVER_ID,
    CLASSICAL_HEURISTIC_SOLVER_ID,
    QUANTUM_RAW_SOLVER_ID,
    QUANTUM_REPAIRED_SOLVER_ID,
    RANDOM_RAW_SOLVER_ID,
    RANDOM_REPAIRED_SOLVER_ID,
)

SUPPORTED_SOLVER_IDS = (
    AUTO_SOLVER_ID,
    EXACT_REFERENCE_SOLVER_ID,
    CLASSICAL_HEURISTIC_SOLVER_ID,
    CP_SAT_SOLVER_ID,
    ADAPTIVE_LNS_SOLVER_ID,
    ADAPTIVE_LNS_MATCHED_SOLVER_ID,
    QUANTUM_LOCAL_SOLVER_ID,
    QUANTUM_RAW_SOLVER_ID,
    QUANTUM_REPAIRED_SOLVER_ID,
    RANDOM_RAW_SOLVER_ID,
    RANDOM_REPAIRED_SOLVER_ID,
    COMPARE_MODE,
)

CANONICAL_SCALING_MATRIX_SLOTS = (
    "SLOT-EVAL-N3-LOW-01",
    "SLOT-EVAL-N3-MED-01",
    "SLOT-EVAL-N4-LOW-01",
    "SLOT-EVAL-N4-MED-01",
    "SLOT-EVAL-N4-HIGH-01",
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

# CP-SAT classical solver defaults
DEFAULT_CP_SAT_TIME_LIMIT: float = 30.0
DEFAULT_CP_SAT_WORKERS: int = 1
# Scheduling CP-SAT default (#430): 2 workers lift the setup-time model above the dispatching floor. Two workers
# peak at ~605 MiB of address space (one worker ~305 MiB), so they abort under a 512 MiB RLIMIT_AS (#448); the HTTP
# solver child default is 1 GiB since then. The generic CP-SAT default stays 1.
DEFAULT_SCHEDULING_CP_SAT_WORKERS: int = 2
DEFAULT_CP_SAT_SEED: int = 20261015

# Adaptive LNS defaults
DEFAULT_ADAPTIVE_LNS_BUDGET: int = 5000
DEFAULT_ADAPTIVE_LNS_TIME_LIMIT: float = 30.0
DEFAULT_ADAPTIVE_LNS_MODE: str = "fixed_k4"
DEFAULT_ADAPTIVE_LNS_POLICY: str = "high_cost_priority"
DEFAULT_ADAPTIVE_LNS_SEED: int = 20261015
