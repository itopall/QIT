"""Task 31D: Guarded Execution Harness.

Provides CLI interface with three strict execution modes:
- inspect: read-only validation of all 32 fixtures and scientific parameters.
           Zero SQLite writes, zero statevector simulations.
- test: non-consuming synthetic/mock test mode targeting an isolated temporary database.
- execute: production mode; strictly disabled and fail-closed without separate,
           cryptographically verified Task 31D-E2 authorization artifact.

Production Execution Ordering Contract:
1. Validate authorization artifact and HMAC signature against human key.
2. Validate frozen protocol and fixture hashes.
3. Validate classical oracle and scientific configuration.
4. Check static resource requirements.
5. Atomically reserve and commit fixture credit in SQLite.
6. Invoke statevector evaluator.
7. Validate numerical result.
8. Persist result transactionally to SQLite.
9. Export derived JSON from SQLite and execute preregistered statistical analysis.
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

from experiments.task31d.analysis import (
    analyze_transfer_results,
)
from experiments.task31d.resource_guard import (
    ResourceMonitorError,
    is_real_quantum_evaluator,
    run_guarded_computation,
)
from experiments.task31d.authorization import (
    DEFAULT_AUTH_PATH,
    UnauthorizedExecutionError,
    create_authorization_artifact,
    validate_authorization,
)
from experiments.task31d.budget import (
    AUTHORIZED_FIXTURES,
    PRODUCTION_LEDGER_PATH,
    TransferBudget,
    TransferBudgetExceeded,
    validate_safe_export_path,
)
from experiments.task31d.evaluator import (
    execute_quantum_evolution,
    get_evaluator_metadata,
    prepare_classical_structures,
)
from experiments.task31d.loader import (
    FixtureIntegrityError,
    load_all_fixtures,
)
from experiments.task31d.schema import (
    validate_campaign_results,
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

DEFAULT_EXECUTE_EXPORT_PATH: Path = (ROOT / "experiments/task31d/transfer_results.json").resolve()


class MockEvaluator:
    """Mock statevector evaluator for testing harness flow without quantum simulations."""

    def __init__(self, name: str = "mock_evaluator"):
        self.name = name
        self.invocations: list[str] = []

    def evaluate(self, prepared: dict[str, Any], reservation_id: str) -> dict[str, Any]:
        fix_id = prepared.get("problem_id", "unknown")
        self.invocations.append(fix_id)
        p_unif = prepared["p_uniform"]
        # Synthetic mock probability slightly above uniform
        mock_pf = min(1.0, p_unif + 0.05)
        delta_p_f = mock_pf - p_unif
        return {
            "p_feasible_qaoa": mock_pf,
            "delta_p_f": delta_p_f,
            "transfer_sign": "POSITIVE" if delta_p_f > 0 else "NEGATIVE",
            "enrichment_ratio": mock_pf / p_unif if p_unif > 0 else 0.0,
            "statevector_norm": 1.0,
            "onehot_leakage": 0.0,
            "qiskit_numpy_max_divergence": 0.0,
            "wall_time_sec": 0.001,
            "peak_rss_kib": 1024,
            "evaluator_metadata": prepared["metadata"],
            "reservation_token": reservation_id,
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
    guarded: bool = False,
    enforce_hard_limit: bool = False,
    cgroup_manager: Any = None,
) -> dict[str, Any]:
    """Execute test mode: non-consuming mock evaluation using an isolated temporary ledger."""
    print(f"[TEST] Initializing non-consuming test mode using ledger: {temp_budget_path}")
    budget = TransferBudget(temp_budget_path)
    evaluator = evaluator or MockEvaluator()

    fixtures = load_all_fixtures()
    if fixture_id not in fixtures:
        raise ValueError(f"Unknown fixture: {fixture_id}")

    fix_data = fixtures[fixture_id]
    prepared = prepare_classical_structures(
        fix_data["problem"],
        fix_data["threshold_T"],
        gamma=FROZEN_GAMMA,
        beta=FROZEN_BETA,
        p=FROZEN_P,
    )

    def compute(res_id: str):
        if guarded:
            return run_guarded_computation(
                evaluator.evaluate,
                args=(prepared, res_id),
                enforce_hard_limit=enforce_hard_limit,
                cgroup_manager=cgroup_manager,
            )
        return evaluator.evaluate(prepared, res_id)

    ev_result = budget.evaluate(fixture_id, compute)

    record = {
        "fixture_id": fixture_id,
        "slot": fix_data["slot"],
        "group": fix_data["group"],
        "canonical_sha256": fix_data["canonical_sha256"],
        "threshold_t": fix_data["threshold_T"],
        "n_qubits": prepared["n_qubits"],
        "n_onehot": prepared["n_onehot"],
        "n_feas": prepared["n_feas"],
        "p_uniform": prepared["p_uniform"],
        "p_feasible_qaoa": ev_result["p_feasible_qaoa"],
        "delta_p_f": ev_result["delta_p_f"],
        "transfer_sign": "POSITIVE" if ev_result["delta_p_f"] > 0 else "NEGATIVE",
        "enrichment_ratio": ev_result["p_feasible_qaoa"] / prepared["p_uniform"] if prepared["p_uniform"] > 0 else 0.0,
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


def execute_campaign(
    budget_path: Path,
    auth_claims: dict[str, Any],
    evaluator_callable: Callable[[dict[str, Any], Any], dict[str, Any]],
    export_json_path: Path | None = None,
    guarded: bool | None = None,
    enforce_hard_limit: bool | None = None,
    cgroup_manager: Any = None,
    allow_custom_ledger_for_test: bool = False,
) -> dict[str, Any]:
    """Execute a guarded 32-fixture campaign following the mandatory production ordering.

    Fails closed if authorization is invalid or parameters diverge.
    Production QAOA execution strictly requires hard cgroup limits (enforce_hard_limit=True).
    """
    verify_scientific_configuration(FROZEN_GAMMA, FROZEN_BETA, FROZEN_P)
    fixtures = load_all_fixtures()

    is_real_evaluator = is_real_quantum_evaluator(evaluator_callable)
    is_production_ledger = (Path(budget_path).resolve() == PRODUCTION_LEDGER_PATH.resolve())

    # Production-mode invariant: real quantum evolution or production ledger MUST enforce hard limits with trusted manager
    if is_real_evaluator or is_production_ledger:
        if cgroup_manager is not None:
            raise ResourceMonitorError(
                "Custom cgroup_manager injection is strictly forbidden for real quantum execution or production ledger.",
                terminal_status="RESOURCE_MONITOR_ERROR",
            )
        if guarded is False:
            raise ResourceMonitorError(
                "Production quantum execution requires guarded=True; un-guarded execution is forbidden.",
                terminal_status="RESOURCE_MONITOR_ERROR",
            )
        if enforce_hard_limit is False:
            raise ResourceMonitorError(
                "Production quantum execution requires enforce_hard_limit=True; sampled-RSS fallback is forbidden.",
                terminal_status="RESOURCE_MONITOR_ERROR",
            )
        effective_guarded = True
        effective_hard_limit = True
    else:
        effective_guarded = bool(guarded) if guarded is not None else False
        effective_hard_limit = bool(enforce_hard_limit) if enforce_hard_limit is not None else False

    if export_json_path is not None:
        validate_safe_export_path(export_json_path, budget_path)

    budget = TransferBudget(
        path=budget_path,
        allow_production=True,
        authorization_claims=auth_claims,
    )

    results: dict[str, dict[str, Any]] = {}

    try:
        for fix_id in AUTHORIZED_FIXTURES:
            fix_data = fixtures[fix_id]

            # Check if already completed in authoritative SQLite store
            existing = budget.get_completed_result(fix_id)
            if existing:
                results[fix_id] = existing
                continue

            # Classical preparation (zero quantum evolution)
            prepared = prepare_classical_structures(
                fix_data["problem"],
                fix_data["threshold_T"],
                gamma=FROZEN_GAMMA,
                beta=FROZEN_BETA,
                p=FROZEN_P,
            )

            # Budget reservation commit followed by computation and result commit
            def compute_callback(res_id: str):
                # F-06: Acquire capability before worker dispatch in authorized production path
                if budget.path == PRODUCTION_LEDGER_PATH or allow_custom_ledger_for_test:
                    capability = budget.claim_execution_capability(
                        fix_id,
                        res_id,
                        allow_custom_ledger_for_test=allow_custom_ledger_for_test,
                    )
                    eval_arg = capability
                elif is_real_evaluator:
                    # Real evaluator attempted on temporary ledger without test authorization
                    # Must not pass raw string; attempting capability claim will fail closed
                    capability = budget.claim_execution_capability(fix_id, res_id)
                    eval_arg = capability
                else:
                    # Mock testing path with mock evaluator
                    eval_arg = res_id

                if effective_guarded:
                    ev_res = run_guarded_computation(
                        evaluator_callable,
                        args=(prepared, eval_arg),
                        enforce_hard_limit=effective_hard_limit,
                        cgroup_manager=cgroup_manager if not (is_real_evaluator or is_production_ledger) else None,
                    )
                else:
                    ev_res = evaluator_callable(prepared, eval_arg)
                record = {
                    "fixture_id": fix_id,
                    "slot": fix_data["slot"],
                    "group": fix_data["group"],
                    "canonical_sha256": fix_data["canonical_sha256"],
                    "threshold_t": fix_data["threshold_T"],
                    "n_qubits": prepared["n_qubits"],
                    "n_onehot": prepared["n_onehot"],
                    "n_feas": prepared["n_feas"],
                    "p_uniform": prepared["p_uniform"],
                    "p_feasible_qaoa": ev_res["p_feasible_qaoa"],
                    "delta_p_f": ev_res["delta_p_f"],
                    "transfer_sign": ev_res["transfer_sign"],
                    "enrichment_ratio": ev_res["enrichment_ratio"],
                    "statevector_norm": ev_res["statevector_norm"],
                    "onehot_leakage": ev_res["onehot_leakage"],
                    "qiskit_numpy_max_divergence": ev_res["qiskit_numpy_max_divergence"],
                    "wall_time_sec": ev_res["wall_time_sec"],
                    "peak_rss_kib": ev_res["peak_rss_kib"],
                    "budget_spent": 1,
                    "budget_limit": 1,
                    "terminal_status": "COMPLETED",
                    "evaluator_metadata": ev_res.get("evaluator_metadata", {}),
                }
                validate_fixture_result(record)
                return record

            completed_record = budget.evaluate(fix_id, compute_callback)
            results[fix_id] = completed_record
    except Exception as exc:
        if export_json_path:
            try:
                budget.export_results_json(
                    output_path=export_json_path,
                    metadata={
                        "experiment_id": auth_claims.get("experiment_id", "unknown"),
                        "evaluator_id": auth_claims.get("evaluator_id", "unknown"),
                        "export_time": time.time(),
                        "campaign_status": "FAILED",
                        "confirmatory_analysis": "INCOMPLETE_OR_UNAVAILABLE",
                        "failed_fixture_id": locals().get("fix_id", "unknown"),
                        "failure_type": type(exc).__name__,
                    },
                )
            except Exception as export_exc:
                print(
                    f"[CAMPAIGN] Partial export to {export_json_path} failed: {type(export_exc).__name__}",
                    file=sys.stderr,
                )
                setattr(exc, "export_error", f"{type(export_exc).__name__}: {export_exc}")
        raise

    # Derived JSON export from SQLite
    if export_json_path:
        budget.export_results_json(
            output_path=export_json_path,
            metadata={
                "experiment_id": auth_claims.get("experiment_id", "unknown"),
                "evaluator_id": auth_claims.get("evaluator_id", "unknown"),
                "export_time": time.time(),
            },
        )

    # Preregistered statistical analysis
    analysis_report = analyze_transfer_results(results)

    return {
        "status": "PASS",
        "fixtures": results,
        "statistical_analysis": analysis_report,
    }


def run_execute(
    auth_path: Path | None = None,
    secret: bytes | None = None,
    export_json_path: Path | None = None,
    cgroup_manager: Any = None,
    guarded: bool | None = None,
    enforce_hard_limit: bool | None = None,
    campaign_runner: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Execute production QAOA transfer experiment under cryptographic authorization.

    Fails closed immediately if Task 31D-E2 authorization artifact is missing,
    unverified, stale, forged, or scope is unapproved.
    Strictly enforces production invariants:
    - Real quantum evaluator (execute_quantum_evolution) bound to authorized capability
    - Canonical production SQLite ledger (experiments/task31d/budget.sqlite3)
    - Kernel-enforced cgroup v2 hard limit (enforce_hard_limit=True)
    - Subprocess isolation (guarded=True)
    - Rejection of caller-supplied cgroup managers
    - Zero retry on consumed reservations
    """
    if cgroup_manager is not None:
        raise ResourceMonitorError(
            "Custom cgroup_manager injection is strictly forbidden for production execution.",
            terminal_status="RESOURCE_MONITOR_ERROR",
        )
    if guarded is False:
        raise ResourceMonitorError(
            "Production quantum execution requires guarded=True; un-guarded execution is forbidden.",
            terminal_status="RESOURCE_MONITOR_ERROR",
        )
    if enforce_hard_limit is False:
        raise ResourceMonitorError(
            "Production quantum execution requires enforce_hard_limit=True; sampled-RSS fallback is forbidden.",
            terminal_status="RESOURCE_MONITOR_ERROR",
        )
    target_export_path = (
        Path(export_json_path).resolve()
        if export_json_path is not None
        else DEFAULT_EXECUTE_EXPORT_PATH
    )
    validate_safe_export_path(target_export_path, PRODUCTION_LEDGER_PATH)

    print("[EXECUTE] Validating human authorization barrier for Task 31D-E2...")
    claims = validate_authorization(auth_path=auth_path, secret=secret)

    if claims.get("scope") != "production_experiment_execution" or claims.get("production_execution_approved", True) is not True:
        raise UnauthorizedExecutionError(
            "Explicit production execution approval ('production_experiment_execution') is required."
        )

    approved_rev = claims.get("approved_revision", "unknown")
    rev_display = approved_rev[:12] if len(approved_rev) >= 12 else approved_rev
    print(f"[EXECUTE] Cryptographic authorization verified for revision {rev_display}.")
    print("[EXECUTE] Wiring production campaign with real quantum evaluator and hard limits...")

    runner = campaign_runner or execute_campaign
    try:
        return runner(
            budget_path=PRODUCTION_LEDGER_PATH,
            auth_claims=claims,
            evaluator_callable=execute_quantum_evolution,
            export_json_path=target_export_path,
            guarded=True,
            enforce_hard_limit=True,
            cgroup_manager=None,
        )
    except Exception as exc:
        term_status = getattr(exc, "terminal_status", type(exc).__name__)
        print(f"[EXECUTE] Production execution terminated with status: {term_status}: {exc}", file=sys.stderr)
        raise


def run_authorize(
    auth_path: Path | None = None,
    secret: bytes | None = None,
    expected_head: str | None = None,
) -> Path:
    """Execute authorize mode: create and validate production authorization artifact without execution.

    Zero budget ledger initialization, zero QAOA execution.
    """
    print("[AUTHORIZE] Validating preflight conditions and constructing authorization artifact...")
    created_path = create_authorization_artifact(
        output_path=auth_path,
        secret=secret,
        expected_head=expected_head,
    )
    print(f"[AUTHORIZE] Success: Cryptographically valid authorization artifact created at {created_path}")
    print("[AUTHORIZE] Mode 0600 permissions verified. Zero scientific evaluations executed.")
    return created_path


def prompt_authorization_secret() -> bytes:
    """Prompt securely for the Task 31D authorization secret via terminal getpass.

    Fails closed if:
    - Terminal is non-interactive (stdin not a tty)
    - getpass falls back to visible terminal input (GetPassWarning)
    - Input is aborted via EOFError or KeyboardInterrupt
    - Secret is empty or whitespace-only
    """
    import getpass
    import warnings

    if not hasattr(sys.stdin, "isatty") or not sys.stdin.isatty():
        raise UnauthorizedExecutionError(
            "Interactive terminal required for secure authorization secret entry. "
            "Non-interactive execution is forbidden."
        )

    try:
        with warnings.catch_warnings():
            warnings.filterwarnings("error", category=getpass.GetPassWarning)
            raw_secret = getpass.getpass("Enter Task 31D authorization secret: ")
    except getpass.GetPassWarning as warn:
        raise UnauthorizedExecutionError(
            f"Secure terminal input unavailable (echo fallback forbidden): {warn}"
        ) from warn
    except (EOFError, KeyboardInterrupt) as err:
        raise UnauthorizedExecutionError(
            f"Authorization secret entry aborted: {type(err).__name__}"
        ) from err
    except Exception as exc:
        raise UnauthorizedExecutionError(
            f"Failed to read authorization secret: {exc}"
        ) from exc

    if not raw_secret or not raw_secret.strip():
        raise UnauthorizedExecutionError(
            "Empty authorization secret rejected. Valid human authorization required."
        )

    return raw_secret.encode("utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Task 31D QAOA Execution Harness")
    parser.add_argument(
        "--mode",
        choices=["inspect", "test", "execute", "authorize"],
        required=True,
        help="Execution mode: inspect (read-only), test (mock/temporary), execute (fail-closed production), authorize (artifact creation only)",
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
    parser.add_argument(
        "--auth-path",
        type=Path,
        default=None,
        help="Path to authorization JSON artifact for execute/authorize mode (default: experiments/task31d/authorization.json)",
    )
    parser.add_argument(
        "--export-json",
        type=Path,
        default=None,
        help="Path to export derived campaign results JSON (default in execute mode: experiments/task31d/transfer_results.json)",
    )
    args = parser.parse_args()

    if args.mode == "inspect":
        run_inspect()
    elif args.mode == "test":
        if not args.temp_budget:
            parser.error("--temp-budget is required when --mode test is specified.")
        run_test(temp_budget_path=args.temp_budget, fixture_id=args.fixture)
    elif args.mode == "execute":
        secret = prompt_authorization_secret()
        run_execute(auth_path=args.auth_path, secret=secret, export_json_path=args.export_json)
    elif args.mode == "authorize":
        secret = prompt_authorization_secret()
        run_authorize(auth_path=args.auth_path, secret=secret)


if __name__ == "__main__":
    main()

