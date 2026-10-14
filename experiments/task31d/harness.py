"""Task 31D: Guarded Execution Harness.

Provides CLI interface with three strict execution modes:
- inspect: read-only validation of all 32 fixtures and scientific parameters.
           Zero SQLite writes, zero statevector simulations.
- test: non-consuming synthetic/mock test mode targeting an isolated temporary database.
- execute: production mode; strictly disabled and fail-closed without separate,
           cryptographically verified Task 31D-E authorization artifact.
"""

from __future__ import annotations

import argparse
import json
import math
import platform
import sys
import time
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.task31d.authorization import (
    UnauthorizedExecutionError,
    validate_authorization,
)
from experiments.task31d.budget import (
    TransferBudget,
    TransferBudgetExceeded,
)
from experiments.task31d.loader import (
    AUTHORIZED_FIXTURES,
    FixtureIntegrityError,
    load_all_fixtures,
)
from experiments.task31d.schema import (
    validate_fixture_result,
)
from experiments.task31d.verifier import (
    FROZEN_BETA,
    FROZEN_GAMMA,
    FROZEN_P,
    ScientificVerificationError,
    verify_fixture_structure,
    verify_scientific_configuration,
)

PRODUCTION_BUDGET_PATH = ROOT / "experiments/task31d/budget.sqlite3"


class MockEvaluator:
    """Mock statevector evaluator for testing harness flow without quantum simulations."""

    def __init__(self, name: str = "mock_evaluator"):
        self.name = name
        self.invocations: list[str] = []

    def evaluate(self, fixture_id: str, struct: dict[str, Any]) -> dict[str, Any]:
        self.invocations.append(fixture_id)
        # Synthetic mock probability: slightly above uniform for testing
        p_unif = struct["p_uniform"]
        mock_pf = min(1.0, p_unif + 0.05)
        delta_p_f = mock_pf - p_unif
        return {
            "p_feasible_qaoa": mock_pf,
            "delta_p_f": delta_p_f,
            "statevector_norm": 1.0,
            "onehot_leakage": 0.0,
            "qiskit_numpy_max_divergence": 0.0,
            "wall_time_sec": 0.001,
            "peak_rss_kib": 1024,
        }


def run_inspect() -> dict[str, Any]:
    """Execute inspect mode: full read-only preflight on all 32 fixtures.

    Zero budget writes, zero statevector evolutions.
    """
    print("[INSPECT] Verifying frozen scientific parameters (p=1, gamma=5pi/8, beta=15pi/8)...")
    verify_scientific_configuration(FROZEN_GAMMA, FROZEN_BETA, FROZEN_P)

    print("[INSPECT] Loading and hashing all 32 canonical fixtures from fixtures/task31b/...")
    fixtures = load_all_fixtures()

    report: dict[str, Any] = {
        "status": "PASS",
        "mode": "inspect",
        "fixtures_checked": len(fixtures),
        "details": {},
    }

    print("[INSPECT] Verifying combinatorial structures, qubit bounds, and QUBO-oracle equality...")
    for fix_id, fix_data in fixtures.items():
        struct = verify_fixture_structure(fix_data["problem"], fix_data["threshold_T"])
        report["details"][fix_id] = {
            "slot": fix_data["slot"],
            "group": fix_data["group"],
            "qubits": struct["n_qubits"],
            "n_onehot": struct["n_onehot"],
            "n_feas": struct["n_feas"],
            "p_uniform": struct["p_uniform"],
            "oracle_qubo_equality": True,
        }

    print(f"[INSPECT] Success: All {len(fixtures)} fixtures verified with zero errors and zero budget writes.")
    return report


def run_test(
    temp_budget_path: Path,
    fixture_id: str = "fixture_01",
    evaluator: MockEvaluator | None = None,
) -> dict[str, Any]:
    """Execute test mode: non-consuming mock evaluation using an isolated temporary ledger."""
    print(f"[TEST] Initializing non-consuming test mode using ledger: {temp_budget_path}")
    budget = TransferBudget(temp_budget_path)
    evaluator = evaluator or MockEvaluator()

    fixtures = load_all_fixtures()
    if fixture_id not in fixtures:
        raise ValueError(f"Unknown fixture: {fixture_id}")

    fix_data = fixtures[fixture_id]
    struct = verify_fixture_structure(fix_data["problem"], fix_data["threshold_T"])

    def compute():
        return evaluator.evaluate(fixture_id, struct)

    ev_result = budget.evaluate(fixture_id, compute)

    record = {
        "fixture_id": fixture_id,
        "slot": fix_data["slot"],
        "group": fix_data["group"],
        "canonical_sha256": fix_data["canonical_sha256"],
        "threshold_t": fix_data["threshold_T"],
        "n_qubits": struct["n_qubits"],
        "n_onehot": struct["n_onehot"],
        "n_feas": struct["n_feas"],
        "p_uniform": struct["p_uniform"],
        "p_feasible_qaoa": ev_result["p_feasible_qaoa"],
        "delta_p_f": ev_result["delta_p_f"],
        "transfer_sign": "POSITIVE" if ev_result["delta_p_f"] > 0 else "NEGATIVE",
        "enrichment_ratio": ev_result["p_feasible_qaoa"] / struct["p_uniform"] if struct["p_uniform"] > 0 else 0.0,
        "statevector_norm": ev_result["statevector_norm"],
        "onehot_leakage": ev_result["onehot_leakage"],
        "qiskit_numpy_max_divergence": ev_result["qiskit_numpy_max_divergence"],
        "wall_time_sec": ev_result["wall_time_sec"],
        "peak_rss_kib": ev_result["peak_rss_kib"],
        "budget_spent": 1,
        "budget_limit": 1,
        "terminal_status": "MOCK_SUCCESS",
    }
    validate_fixture_result(record)
    print(f"[TEST] Successfully validated mock outcome for {fixture_id}.")
    return record


def run_execute(auth_path: Path | None = None, secret: bytes | None = None) -> None:
    """Execute production QAOA transfer experiment.

    Fails closed immediately if Task 31D-E authorization artifact is missing,
    unverified, stale, or forged.
    """
    print("[EXECUTE] Validating human authorization barrier for Task 31D-E...")
    # This call terminates execution before any SQLite database is touched or any circuit evaluated
    validate_authorization(auth_path=auth_path, secret=secret)
    raise NotImplementedError(
        "Production QAOA statevector executor is NOT implemented in Task 31D-I. "
        "Task 31D-E requires separate authorization."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Task 31D QAOA Execution Harness")
    parser.add_argument(
        "--mode",
        choices=["inspect", "test", "execute"],
        required=True,
        help="Execution mode: inspect (read-only), test (mock/temporary), execute (fail-closed production)",
    )
    parser.add_argument(
        "--fixture",
        default="fixture_01",
        help="Fixture ID for test mode (default: fixture_01)",
    )
    parser.add_argument(
        "--temp-budget",
        type=Path,
        default=None,
        help="Path to temporary SQLite budget ledger for test mode",
    )
    args = parser.parse_args()

    if args.mode == "inspect":
        run_inspect()
    elif args.mode == "test":
        if not args.temp_budget:
            parser.error("--temp-budget is required when --mode test is specified.")
        run_test(temp_budget_path=args.temp_budget, fixture_id=args.fixture)
    elif args.mode == "execute":
        run_execute()


if __name__ == "__main__":
    main()
