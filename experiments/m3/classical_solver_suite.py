"""QIT Milestone M3 / Track 4 — Classical Solver Suite Registry (WP5).

Defines an immutable factory registry for classical solver adapters (CP-SAT, DFS,
Greedy, Randomized Search) under Track 4:
`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`.

Architecture: Option A+ (Immutable Factory Registry).

Strict Boundaries & Constraints:
- Factory / Registry only: Defines, validates, inspects, and instantiates adapters.
- Zero execution: Does NOT execute solvers, benchmark runs, repetitions, or oracles.
- Zero authorization: Does NOT create guards, capabilities, or bypass mock boundaries.
- Zero accounting: Does NOT measure wall time or compute/modify C4/C5/C6 timings.
- Zero seed generation: Does NOT generate PRNG seeds (passes caller seed as-is).
- Zero solver/oracle imports: Does NOT import OR-Tools, Qiskit, Aer, or real oracle modules.
- Immutable registry: Read-only mapping via types.MappingProxyType; no public mutation API.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Any, Mapping

from experiments.m3.classical_adapters import (
    CPSATAdapter,
    ClassicalSolverAdapter,
    DFSAdapter,
)
from experiments.m3.heuristic_adapters import (
    GreedyAdapter,
    RandomizedSearchAdapter,
)

CANONICAL_ALGORITHMS: tuple[str, ...] = (
    "cp_sat",
    "dfs",
    "greedy",
    "randomized_search",
)

REGISTRY: Mapping[str, type[ClassicalSolverAdapter]] = MappingProxyType(
    {
        "cp_sat": CPSATAdapter,
        "dfs": DFSAdapter,
        "greedy": GreedyAdapter,
        "randomized_search": RandomizedSearchAdapter,
    }
)


class ClassicalSolverSuite:
    """Immutable factory registry for Milestone M3 classical solver adapters."""

    @property
    def registry(self) -> Mapping[str, type[ClassicalSolverAdapter]]:
        """Return the immutable mapping proxy of canonical solver adapters."""
        return REGISTRY

    def supported_algorithms(self) -> tuple[str, ...]:
        """Return canonical deterministic tuple of supported algorithm identifiers."""
        return CANONICAL_ALGORITHMS

    def get_adapter_class(self, algorithm: str) -> type[ClassicalSolverAdapter]:
        """Return the adapter class registered for the given canonical algorithm identifier.

        Raises:
            TypeError: If algorithm is not a string.
            KeyError: If algorithm is unknown or not registered.
        """
        if not isinstance(algorithm, str):
            raise TypeError(
                f"algorithm identifier must be a string, got {type(algorithm).__name__}"
            )
        if algorithm not in REGISTRY:
            raise KeyError(f"Unsupported or unregistered algorithm: {algorithm!r}")
        return REGISTRY[algorithm]

    def create_adapter(self, algorithm: str, **kwargs: Any) -> ClassicalSolverAdapter:
        """Instantiate and return a new adapter instance for the specified algorithm.

        Args:
            algorithm: Canonical algorithm identifier ('cp_sat', 'dfs', 'greedy', 'randomized_search').
            **kwargs: Adapter-specific initialization keyword arguments.

        Returns:
            A new instance of the corresponding ClassicalSolverAdapter subclass.

        Raises:
            TypeError: If algorithm is not a string, or if unsupported kwargs are supplied.
            KeyError: If algorithm is not recognized.
            ValueError: If kwargs contain invalid values (e.g. non-positive max_draws).
        """
        adapter_cls = self.get_adapter_class(algorithm)

        if algorithm in ("cp_sat", "dfs", "greedy"):
            if kwargs:
                unsupported = sorted(kwargs.keys())
                raise TypeError(
                    f"Algorithm {algorithm!r} does not accept keyword arguments; got: {unsupported}"
                )
            return adapter_cls()

        if algorithm == "randomized_search":
            allowed_keys = {"seed", "max_draws"}
            extra_keys = set(kwargs.keys()) - allowed_keys
            if extra_keys:
                raise TypeError(
                    f"Algorithm 'randomized_search' got unsupported keyword arguments: {sorted(extra_keys)}"
                )
            return adapter_cls(**kwargs)

        raise KeyError(f"Unsupported algorithm: {algorithm!r}")
