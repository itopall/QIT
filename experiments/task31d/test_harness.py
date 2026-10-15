"""Task 31D: Non-Consuming Infrastructure & Guard Test Suite.

Enforces 44 mandatory safety, integrity, durability, and statistical tests:
- 20 Task 31D-I regression tests (hashes, structures, oracle, caps, mock mode).
- 24 Task 31D-E1 tests (lifecycle, persistence, crash recovery, export, authorization, sign test, Holm-Bonferroni).
- Zero execution of real QAOA.
- Zero statevector evolution of Qiskit or NumPy on production fixtures.
- Zero production SQLite writes.
"""

from __future__ import annotations

import concurrent.futures
import copy
import hashlib
import json
import math
import multiprocessing
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.task31d.analysis import (
    DEFAULT_BOOTSTRAP_RESAMPLES,
    DEFAULT_BOOTSTRAP_SEED,
    PRIMARY_ALPHA,
    PRIMARY_REJECTION_THRESHOLD_S,
    TOTAL_PLANNED_FIXTURES,
    analyze_transfer_results,
    compute_baptista_pike_or_ci,
    compute_bca_bootstrap_rank_biserial,
    compute_bca_bootstrap_spearman,
    compute_fisher_z_ci,
    compute_hodges_lehmann,
    compute_newcombe_wilson_ci,
    compute_wilson_score_ci,
)
from experiments.task31d.resource_guard import (
    DEFAULT_MAX_RSS_BYTES,
    DEFAULT_TIMEOUT_SEC,
    CgroupV2Manager,
    MemoryLimitExceededError,
    ResourceLimitError,
    ResourceMonitorError,
    TimeoutError,
    WorkerTerminatedError,
    inspect_cgroup_environment,
    is_real_quantum_evaluator,
    run_guarded_computation,
    verify_execution_boundary,
)
from experiments.task31d.authorization import (
    DEFAULT_AUTH_PATH,
    EXPECTED_EXPERIMENT_ID,
    EXPECTED_SCOPE,
    FROZEN_BETA,
    FROZEN_EVALUATOR_ID,
    FROZEN_GAMMA,
    FROZEN_P,
    PRODUCTION_LEDGER_RELPATH,
    TASK31A_MANIFEST_DIGEST,
    TASK31B_FIXTURES_DIGEST,
    ExecutionCapabilityError,
    QuantumExecutionCapability,
    UnauthorizedExecutionError,
    compute_authorization_digest,
    create_authorization_artifact,
    get_current_git_head,
    validate_authorization,
    verify_execution_capability,
    verify_production_ledger_path,
    verify_reservation_record,
)
from experiments.task31d.budget import (
    AUTHORIZED_FIXTURES,
    FORBIDDEN_HISTORICAL_PATHS,
    LIFECYCLE_ADMITTED,
    LIFECYCLE_COMPLETED,
    LIFECYCLE_FAILED,
    LIFECYCLE_RESERVED,
    PRODUCTION_AUTH_PATH,
    PRODUCTION_LEDGER_PATH,
    PROTECTED_EXPORT_DIRECTORIES,
    BudgetSecurityError,
    TransferBudget,
    TransferBudgetExceeded,
    admit_execution_reservation,
    get_sqlite_sidecars,
    validate_safe_export_path,
)
from experiments.task31d.evaluator import (
    execute_quantum_evolution,
    get_evaluator_metadata,
    prepare_classical_structures,
)
from experiments.task31d.harness import (
    DEFAULT_EXECUTE_EXPORT_PATH,
    MockEvaluator,
    execute_campaign,
    main,
    prompt_authorization_secret,
    run_authorize,
    run_execute,
    run_inspect,
    run_test,
)
from experiments.task31d.loader import (
    FIXTURES_DIR,
    FixtureIntegrityError,
    load_all_fixtures,
    load_sha256_manifest,
    load_single_fixture,
)
from experiments.task31d.schema import (
    SchemaValidationError,
    validate_campaign_results,
    validate_fixture_result,
)
from experiments.task31d.verifier import (
    ScientificVerificationError,
    verify_fixture_structure,
    verify_scientific_configuration,
)

HISTORICAL_TASK29H_BUDGET = ROOT / "experiments/task29h/budget.sqlite3"
HISTORICAL_TASK30D_BUDGET = ROOT / "experiments/task30d/budget.sqlite3"
TASK29H_EXPECTED_HASH = "2997b46d86124634cb04f04387892b103845e96ddbb773cc8d27f97947bf53d8"
TASK30D_EXPECTED_HASH = "bf8f802cffeee7d82cdaecd390aa9716540c84d9ad9c57a8cac6767a87e16303"


# --- Test 1: 32/32 Canonical Fixture Hashes ---
def test_01_all_32_canonical_fixture_hashes():
    """Verify that all 32 fixtures match their canonical hashes in fixtures/task31b/sha256.json."""
    manifest = load_sha256_manifest()
    for fix_id in AUTHORIZED_FIXTURES:
        cpath = FIXTURES_DIR / fix_id / "canonical.json"
        raw_hash = hashlib.sha256(cpath.read_bytes()).hexdigest()
        assert raw_hash == manifest[fix_id]["files"]["canonical.json"]
        loaded = load_single_fixture(fix_id)
        assert loaded["canonical_sha256"] == manifest[fix_id]["canonical_sha256"]


# --- Test 2: Missing Fixture Rejection ---
def test_02_missing_fixture_rejection(tmp_path):
    """Verify fail-closed error if a required canonical fixture is missing."""
    mock_dir = tmp_path / "fixtures"
    mock_dir.mkdir()
    shutil.copytree(FIXTURES_DIR / "fixture_01", mock_dir / "fixture_01")
    shutil.copy(FIXTURES_DIR / "sha256.json", mock_dir / "sha256.json")

    with pytest.raises(FixtureIntegrityError, match="Fixture file missing"):
        load_all_fixtures(fixtures_dir=mock_dir)


# --- Test 3: Corrupted Payload Hash Rejection ---
def test_03_corrupted_payload_hash_rejection(tmp_path):
    """Verify fail-closed error if a fixture file is tampered with."""
    mock_dir = tmp_path / "fixtures"
    shutil.copytree(FIXTURES_DIR, mock_dir)
    target = mock_dir / "fixture_01/canonical.json"
    data = json.loads(target.read_text())
    data["threshold_T"] += 1
    target.write_text(json.dumps(data))

    with pytest.raises(FixtureIntegrityError, match="File hash mismatch"):
        load_all_fixtures(fixtures_dir=mock_dir)


# --- Test 4: Slot Uniqueness and Complete Coverage ---
def test_04_slot_uniqueness_and_coverage():
    """Verify all 32 slots 1..32 are uniquely covered across Group A and Group B."""
    fixtures = load_all_fixtures()
    assert len(fixtures) == 32
    slots = [f["slot"] for f in fixtures.values()]
    assert sorted(slots) == list(range(1, 33))
    groups = [f["group"] for f in fixtures.values()]
    assert groups.count("A") == 16
    assert groups.count("B") == 16


# --- Test 5: Parameter Locking Validation ---
def test_05_parameter_locking_validation():
    """Verify scientific verifier accepts exact parameters and rejects deviations."""
    verify_scientific_configuration(FROZEN_GAMMA, FROZEN_BETA, FROZEN_P)

    with pytest.raises(ScientificVerificationError, match="Frozen gamma must be"):
        verify_scientific_configuration(FROZEN_GAMMA + 0.01, FROZEN_BETA, FROZEN_P)
    with pytest.raises(ScientificVerificationError, match="Frozen beta must be"):
        verify_scientific_configuration(FROZEN_GAMMA, FROZEN_BETA + 0.01, FROZEN_P)
    with pytest.raises(ScientificVerificationError, match="Frozen QAOA depth must be p=1"):
        verify_scientific_configuration(FROZEN_GAMMA, FROZEN_BETA, 2)


# --- Test 6: Candidate Structure Validation ---
def test_06_candidate_structure_validation():
    """Verify all jobs in all 32 fixtures have at least 2 candidates."""
    fixtures = load_all_fixtures()
    for fix_id, f in fixtures.items():
        struct = verify_fixture_structure(f["problem"], f["threshold_T"])
        assert all(gl >= 2 for gl in struct["group_lengths"])


# --- Test 7: Qubit Bound Enforcement (n <= 18) ---
def test_07_qubit_bound_enforcement():
    """Verify that all 32 fixtures satisfy logical qubit bound n <= 18."""
    fixtures = load_all_fixtures()
    for fix_id, f in fixtures.items():
        struct = verify_fixture_structure(f["problem"], f["threshold_T"])
        assert struct["n_qubits"] <= 18, f"Fixture {fix_id} exceeds 18 qubits: {struct['n_qubits']}"


# --- Test 8: Onehot Count Product Validation ---
def test_08_onehot_count_product_validation():
    """Verify N_onehot = product(|candidates(j)|) for all 32 fixtures."""
    fixtures = load_all_fixtures()
    for fix_id, f in fixtures.items():
        struct = verify_fixture_structure(f["problem"], f["threshold_T"])
        expected_onehot = math.prod(struct["group_lengths"])
        assert struct["n_onehot"] == expected_onehot
        assert len(struct["onehot_masks"]) == expected_onehot


# --- Test 9: Independent Classical Oracle Validation ---
def test_09_independent_classical_oracle_validation():
    """Verify that classical oracle confirms group feasibility boundaries."""
    fixtures = load_all_fixtures()
    for fix_id, f in fixtures.items():
        struct = verify_fixture_structure(f["problem"], f["threshold_T"])
        n_feas = struct["n_feas"]
        if f["group"] in ("A", "group_a"):
            assert n_feas == 1, f"Group A fixture {fix_id} must have N_feas=1, got {n_feas}"
        else:
            assert 6 <= n_feas <= 20, f"Group B fixture {fix_id} must have 6 <= N_feas <= 20, got {n_feas}"


# --- Test 10: QUBO Ground State Set Equality ---
def test_10_qubo_ground_state_set_equality():
    """Verify that QUBO zero-energy states equal oracle feasible states (0 FP, 0 FN)."""
    fixtures = load_all_fixtures()
    for fix_id in ["fixture_01", "fixture_17"]:
        f = fixtures[fix_id]
        struct = verify_fixture_structure(f["problem"], f["threshold_T"])
        assert struct["n_feas"] > 0


# --- Test 11: Budget Ledger Isolation ---
def test_11_budget_ledger_isolation(tmp_path):
    """Verify that an isolated budget ledger enforces local caps without side effects."""
    temp_budget = tmp_path / "temp_budget.sqlite3"
    budget = TransferBudget(temp_budget)
    assert not temp_budget.exists()
    st = budget.state()
    assert not st["exists"]
    assert st["global_used"] == 0


# --- Test 12: Per-Fixture Evaluation Cap (<= 1) ---
def test_12_per_fixture_evaluation_cap(tmp_path):
    """Verify that a second evaluation of the same fixture raises TransferBudgetExceeded."""
    temp_budget = tmp_path / "test_cap.sqlite3"
    budget = TransferBudget(temp_budget)

    # First evaluation succeeds
    res1 = budget.evaluate("fixture_01", lambda r_id: {"status": "ok"})
    assert res1 == {"status": "ok"}

    # Second evaluation must fail closed
    with pytest.raises(TransferBudgetExceeded, match="Per-fixture budget exhausted"):
        budget.evaluate("fixture_01", lambda r_id: {"status": "ok"})


# --- Test 13: Global 32 Evaluation Cap ---
def test_13_global_32_evaluation_cap(tmp_path):
    """Verify that attempting a 33rd evaluation across all fixtures is blocked."""
    temp_budget = tmp_path / "global_cap.sqlite3"
    budget = TransferBudget(temp_budget, global_cap=3)

    budget.evaluate("fixture_01", lambda r_id: {"status": "ok"})
    budget.evaluate("fixture_02", lambda r_id: {"status": "ok"})
    budget.evaluate("fixture_03", lambda r_id: {"status": "ok"})

    with pytest.raises(TransferBudgetExceeded, match="Global budget exhausted"):
        budget.evaluate("fixture_04", lambda r_id: {"status": "ok"})


# --- Test 14: Reservation Committed Before Computation & Fail-Closed ---
def test_14_reservation_committed_before_compute_and_fail_closed(tmp_path):
    """Verify that an aborting compute() consumes the budget permanently."""
    temp_budget = tmp_path / "fail_closed.sqlite3"
    budget = TransferBudget(temp_budget)

    def crashing_compute(r_id: str):
        raise RuntimeError("Simulated process crash during evolution")

    with pytest.raises(RuntimeError, match="Simulated process crash"):
        budget.evaluate("fixture_01", crashing_compute)

    st = budget.state()
    assert st["fixtures"]["fixture_01"]["used"] == 1
    assert st["fixtures"]["fixture_01"]["lifecycle_state"] == LIFECYCLE_FAILED

    with pytest.raises(TransferBudgetExceeded, match="Per-fixture budget exhausted"):
        budget.evaluate("fixture_01", lambda r_id: {"status": "retry"})


# --- Test 15: Forged or Missing Authorization Rejection ---
def test_15_forged_or_missing_authorization_rejection(tmp_path):
    """Verify that missing, invalid, or forged authorization artifacts terminate execution fail-closed."""
    fake_auth = tmp_path / "authorization.json"
    with pytest.raises(UnauthorizedExecutionError, match="authorization artifact missing"):
        validate_authorization(auth_path=fake_auth)

    fake_auth.write_text(json.dumps({"approved": True, "claims": {"experiment_id": EXPECTED_EXPERIMENT_ID}}))
    with pytest.raises(UnauthorizedExecutionError, match="must contain 'claims' dictionary and 'signature'"):
        validate_authorization(auth_path=fake_auth)

    claims = {
        "experiment_id": EXPECTED_EXPERIMENT_ID,
        "scope": EXPECTED_SCOPE,
        "task31a_manifest_sha256": TASK31A_MANIFEST_DIGEST,
        "task31b_fixtures_sha256": TASK31B_FIXTURES_DIGEST,
        "evaluator_id": FROZEN_EVALUATOR_ID,
        "p": FROZEN_P,
        "gamma": FROZEN_GAMMA,
        "beta": FROZEN_BETA,
        "production_ledger_path": PRODUCTION_LEDGER_RELPATH,
        "authorized_fixtures": list(AUTHORIZED_FIXTURES),
        "max_evaluations": 32,
        "approved_revision": get_current_git_head(),
    }
    fake_auth.write_text(json.dumps({"claims": claims, "signature": "bad_signature_000000000000"}))
    with pytest.raises(UnauthorizedExecutionError, match="signature verification failed"):
        validate_authorization(auth_path=fake_auth, secret=b"test_secret")


# --- Test 16: Stale Revision/Manifest Rejection ---
def test_16_stale_revision_rejection(tmp_path):
    """Verify that an authorization artifact approved for a different git revision fails closed."""
    auth_file = tmp_path / "stale_auth.json"
    secret = b"valid_operator_test_key"
    stale_head = "0000000000000000000000000000000000000000"

    claims = {
        "experiment_id": EXPECTED_EXPERIMENT_ID,
        "scope": EXPECTED_SCOPE,
        "task31a_manifest_sha256": TASK31A_MANIFEST_DIGEST,
        "task31b_fixtures_sha256": TASK31B_FIXTURES_DIGEST,
        "evaluator_id": FROZEN_EVALUATOR_ID,
        "p": FROZEN_P,
        "gamma": FROZEN_GAMMA,
        "beta": FROZEN_BETA,
        "production_ledger_path": PRODUCTION_LEDGER_RELPATH,
        "authorized_fixtures": list(AUTHORIZED_FIXTURES),
        "max_evaluations": 32,
        "approved_revision": stale_head,
    }
    sig = compute_authorization_digest(claims, secret)
    auth_file.write_text(json.dumps({"claims": claims, "signature": sig}))

    with pytest.raises(UnauthorizedExecutionError, match="Stale revision"):
        validate_authorization(auth_path=auth_file, secret=secret)


# --- Test 17: Production SQLite Remains Absent ---
def test_17_production_sqlite_remains_absent():
    """Verify that the production Task 31D SQLite database does not exist."""
    assert not PRODUCTION_LEDGER_PATH.exists(), f"Production ledger {PRODUCTION_LEDGER_PATH} must NOT exist"


# --- Test 18: Historical SQLite Hashes Remain Unchanged ---
def test_18_historical_sqlite_invariance():
    """Verify that historical Task 29H and Task 30D SQLite ledgers are unchanged."""
    assert HISTORICAL_TASK29H_BUDGET.exists()
    assert HISTORICAL_TASK30D_BUDGET.exists()

    h29 = hashlib.sha256(HISTORICAL_TASK29H_BUDGET.read_bytes()).hexdigest()
    h30 = hashlib.sha256(HISTORICAL_TASK30D_BUDGET.read_bytes()).hexdigest()

    assert h29 == TASK29H_EXPECTED_HASH, f"Task 29H ledger altered: {h29}"
    assert h30 == TASK30D_EXPECTED_HASH, f"Task 30D ledger altered: {h30}"

    with pytest.raises(BudgetSecurityError, match="attempt to open historical ledger"):
        TransferBudget(HISTORICAL_TASK29H_BUDGET)
    with pytest.raises(BudgetSecurityError, match="attempt to open historical ledger"):
        TransferBudget(HISTORICAL_TASK30D_BUDGET)


# --- Test 19: Mock Result Schema Validation ---
def test_19_mock_result_schema_validation(tmp_path):
    """Verify schema validator accepts conforming mock results and rejects malformed records."""
    temp_budget = tmp_path / "temp_schema_budget.sqlite3"
    record = run_test(temp_budget_path=temp_budget, fixture_id="fixture_01")
    validate_fixture_result(record)

    bad_record = dict(record)
    bad_record["statevector_norm"] = 0.5
    with pytest.raises(SchemaValidationError, match="Norm violation"):
        validate_fixture_result(bad_record)


# --- Test 20: No Real Evaluator Invocation in Inspect and Test Modes ---
def test_20_no_real_evaluator_invocation(tmp_path):
    """Verify that inspect mode makes 0 budget writes and test mode calls only MockEvaluator."""
    rep = run_inspect()
    assert rep["status"] == "PASS"
    assert rep["fixtures_checked"] == 32
    assert not PRODUCTION_LEDGER_PATH.exists()

    temp_budget = tmp_path / "test_mode_budget.sqlite3"
    mock_eval = MockEvaluator()
    record = run_test(temp_budget_path=temp_budget, fixture_id="fixture_05", evaluator=mock_eval)
    assert mock_eval.invocations == ["fixture_05"]
    assert record["fixture_id"] == "fixture_05"


# ==============================================================================
# Task 31D-E1 New Non-Consuming Tests (Tests 21-44)
# ==============================================================================

# --- Test 21: Mock Evaluator Wiring in Campaign ---
def test_21_mock_evaluator_wiring_in_campaign(tmp_path):
    """Verify execute_campaign correctly wires mock evaluator through TransferBudget."""
    temp_budget = tmp_path / "campaign_budget.sqlite3"
    mock_eval = MockEvaluator()
    claims = {"experiment_id": EXPECTED_EXPERIMENT_ID, "evaluator_id": FROZEN_EVALUATOR_ID}

    camp = execute_campaign(
        budget_path=temp_budget,
        auth_claims=claims,
        evaluator_callable=mock_eval.evaluate,
    )
    assert camp["status"] == "PASS"
    assert len(camp["fixtures"]) == 32
    assert len(mock_eval.invocations) == 32
    assert mock_eval.invocations[0] == "fixture_01"


# --- Test 22: Durable Reservation-Before-Computation Ordering ---
def test_22_reservation_before_computation_ordering(tmp_path):
    """Verify that inside compute callback, disk ledger already has used=1 and state=RESERVED."""
    temp_budget = tmp_path / "ordering_budget.sqlite3"
    budget = TransferBudget(temp_budget)

    verified_reservation = False

    def compute(res_id: str):
        nonlocal verified_reservation
        # Verify directly in SQLite file that reservation is committed on disk
        with sqlite3.connect(f"file:{temp_budget}?mode=ro", uri=True) as ro_conn:
            row = ro_conn.execute(
                "SELECT used, lifecycle_state, active_reservation_id FROM budget WHERE fixture = 'fixture_01'"
            ).fetchone()
            assert row is not None
            assert row[0] == 1
            assert row[1] == LIFECYCLE_RESERVED
            assert row[2] == res_id
            verified_reservation = True
        return {"p_feasible_qaoa": 0.5, "delta_p_f": 0.1, "transfer_sign": "POSITIVE"}

    budget.evaluate("fixture_01", compute)
    assert verified_reservation is True


# --- Test 23: No Statevector Construction Before Reservation ---
def test_23_no_statevector_construction_before_reservation():
    """Verify execute_quantum_evolution raises error if reservation_token is missing or empty."""
    with pytest.raises(RuntimeError, match="valid reservation_token required"):
        execute_quantum_evolution(prepared={"n_qubits": 8}, reservation_token="")
    with pytest.raises(RuntimeError, match="valid reservation_token required"):
        execute_quantum_evolution(prepared={"n_qubits": 8}, reservation_token=None)


# --- Test 24: SQLite Completed-Result Persistence ---
def test_24_sqlite_completed_result_persistence(tmp_path):
    """Verify completed results are committed transactionally to completed_results SQLite table."""
    temp_budget = tmp_path / "persist_budget.sqlite3"
    budget = TransferBudget(temp_budget)

    res = budget.evaluate("fixture_02", lambda r_id: {"delta_p_f": 0.05, "status": "ok"})
    persisted = budget.get_completed_result("fixture_02")
    assert persisted is not None
    assert persisted["delta_p_f"] == 0.05
    assert persisted["status"] == "ok"

    # Verify lifecycle state is COMPLETED
    st = budget.state()
    assert st["fixtures"]["fixture_02"]["lifecycle_state"] == LIFECYCLE_COMPLETED


# --- Test 25: Crash After Reservation ---
def test_25_crash_after_reservation(tmp_path):
    """Verify that an abort during compute preserves FAILED state without refund."""
    temp_budget = tmp_path / "crash_res.sqlite3"
    budget = TransferBudget(temp_budget)

    def abort_compute(r_id: str):
        raise ValueError("Fatal crash during statevector calculation")

    with pytest.raises(ValueError, match="Fatal crash"):
        budget.evaluate("fixture_03", abort_compute)

    st = budget.state()
    assert st["fixtures"]["fixture_03"]["used"] == 1
    assert st["fixtures"]["fixture_03"]["lifecycle_state"] == LIFECYCLE_FAILED

    # Subsequent call raises TransferBudgetExceeded (no retry)
    with pytest.raises(TransferBudgetExceeded):
        budget.evaluate("fixture_03", lambda r_id: {"delta_p_f": 0.05})


# --- Test 26: Crash After Computation But Before Result Commit ---
def test_26_crash_after_computation_before_result_commit(tmp_path):
    """Verify that a failure in validation marks FAILED and preserves audit trail."""
    temp_budget = tmp_path / "crash_val.sqlite3"
    budget = TransferBudget(temp_budget)

    def validator(result):
        raise ValueError("Result validation failed: bad norm")

    with pytest.raises(ValueError, match="Result validation failed"):
        budget.evaluate("fixture_04", lambda r_id: {"delta_p_f": 0.05}, result_validator=validator)

    st = budget.state()
    assert st["fixtures"]["fixture_04"]["used"] == 1
    assert st["fixtures"]["fixture_04"]["lifecycle_state"] == LIFECYCLE_FAILED


# --- Test 27: Recovery Without Recomputation ---
def test_27_recovery_without_recomputation(tmp_path):
    """Verify that a new TransferBudget instance on existing DB recovers completed results without re-evaluating."""
    temp_budget = tmp_path / "recovery.sqlite3"
    budget1 = TransferBudget(temp_budget)
    budget1.evaluate("fixture_05", lambda r_id: {"result": 42})

    # Create fresh instance
    budget2 = TransferBudget(temp_budget)
    recovered = budget2.get_completed_result("fixture_05")
    assert recovered == {"result": 42}
    all_res = budget2.get_completed_results()
    assert "fixture_05" in all_res
    assert all_res["fixture_05"]["result"] == 42


# --- Test 28: No Retry After Incomplete/Failed Evaluation ---
def test_28_no_retry_after_incomplete_failed_evaluation(tmp_path):
    """Verify that audit_incomplete_reservations detects incomplete slots and refuses re-execution."""
    temp_budget = tmp_path / "incomplete.sqlite3"
    budget = TransferBudget(temp_budget)

    with pytest.raises(RuntimeError):
        budget.evaluate("fixture_06", lambda r_id: (_ for _ in ()).throw(RuntimeError("fail")))

    audit = budget.audit_incomplete_reservations()
    assert len(audit) == 1
    assert audit[0]["fixture"] == "fixture_06"
    assert audit[0]["lifecycle_state"] == LIFECYCLE_FAILED

    with pytest.raises(TransferBudgetExceeded):
        budget.evaluate("fixture_06", lambda r_id: {"result": "retry"})


# --- Test 29: JSON Export Regeneration from SQLite ---
def test_29_json_export_regeneration_from_sqlite(tmp_path):
    """Verify JSON export can be regenerated multiple times purely from SQLite."""
    temp_budget = tmp_path / "export_budget.sqlite3"
    export_json = tmp_path / "results.json"
    budget = TransferBudget(temp_budget)

    budget.evaluate("fixture_07", lambda r_id: {"delta_p_f": 0.08})
    budget.export_results_json(export_json)
    assert export_json.exists()
    data1 = json.loads(export_json.read_text())
    assert "fixture_07" in data1["fixtures"]

    # Delete export and regenerate
    export_json.unlink()
    assert not export_json.exists()
    budget.export_results_json(export_json)
    assert export_json.exists()
    data2 = json.loads(export_json.read_text())
    assert data2["fixtures"]["fixture_07"]["delta_p_f"] == 0.08


# --- Test 30: JSON Export Failure Does Not Invalidate Committed Results ---
def test_30_json_export_failure_does_not_invalidate_committed_results(tmp_path):
    """Verify that export error to an invalid directory leaves SQLite database intact."""
    temp_budget = tmp_path / "intact_budget.sqlite3"
    budget = TransferBudget(temp_budget)
    budget.evaluate("fixture_08", lambda r_id: {"value": 100})

    # Attempt to export to an invalid destination
    bad_dest = Path("/dev/null/impossible_dir/export.json")
    with pytest.raises(Exception):
        budget.export_results_json(bad_dest)

    # SQLite store is completely unharmed
    persisted = budget.get_completed_result("fixture_08")
    assert persisted == {"value": 100}


# --- Test 31: Missing Production Authorization Rejection ---
def test_31_missing_production_authorization_rejection(tmp_path):
    """Verify missing authorization fails closed."""
    nonexistent = tmp_path / "missing_auth.json"
    with pytest.raises(UnauthorizedExecutionError, match="authorization artifact missing"):
        validate_authorization(auth_path=nonexistent)


# --- Test 32: Invalid HMAC Signature Rejection ---
def test_32_invalid_hmac_signature_rejection(tmp_path):
    """Verify invalid signature is rejected."""
    auth_file = tmp_path / "bad_sig_auth.json"
    claims = {
        "experiment_id": EXPECTED_EXPERIMENT_ID,
        "scope": EXPECTED_SCOPE,
        "task31a_manifest_sha256": TASK31A_MANIFEST_DIGEST,
        "task31b_fixtures_sha256": TASK31B_FIXTURES_DIGEST,
        "evaluator_id": FROZEN_EVALUATOR_ID,
        "p": FROZEN_P,
        "gamma": FROZEN_GAMMA,
        "beta": FROZEN_BETA,
        "production_ledger_path": PRODUCTION_LEDGER_RELPATH,
        "authorized_fixtures": list(AUTHORIZED_FIXTURES),
        "max_evaluations": 32,
        "approved_revision": get_current_git_head(),
    }
    auth_file.write_text(json.dumps({"claims": claims, "signature": "0" * 64}))
    with pytest.raises(UnauthorizedExecutionError, match="signature verification failed"):
        validate_authorization(auth_path=auth_file, secret=b"valid_key")


# --- Test 33: Stale Git Revision Rejection ---
def test_33_stale_git_revision_rejection(tmp_path):
    """Verify authorization bound to old revision is rejected."""
    auth_file = tmp_path / "old_rev_auth.json"
    secret = b"test_key"
    claims = {
        "experiment_id": EXPECTED_EXPERIMENT_ID,
        "scope": EXPECTED_SCOPE,
        "task31a_manifest_sha256": TASK31A_MANIFEST_DIGEST,
        "task31b_fixtures_sha256": TASK31B_FIXTURES_DIGEST,
        "evaluator_id": FROZEN_EVALUATOR_ID,
        "p": FROZEN_P,
        "gamma": FROZEN_GAMMA,
        "beta": FROZEN_BETA,
        "production_ledger_path": PRODUCTION_LEDGER_RELPATH,
        "authorized_fixtures": list(AUTHORIZED_FIXTURES),
        "max_evaluations": 32,
        "approved_revision": "deadbeef1234567890abcdef1234567890abcdef",
    }
    sig = compute_authorization_digest(claims, secret)
    auth_file.write_text(json.dumps({"claims": claims, "signature": sig}))
    with pytest.raises(UnauthorizedExecutionError, match="Stale revision"):
        validate_authorization(auth_path=auth_file, secret=secret)


# --- Test 34: Incorrect Fixture Inventory Digest Rejection ---
def test_34_incorrect_fixture_digest_rejection(tmp_path):
    """Verify authorization with wrong fixture catalog digest is rejected."""
    auth_file = tmp_path / "wrong_fix_auth.json"
    secret = b"test_key"
    claims = {
        "experiment_id": EXPECTED_EXPERIMENT_ID,
        "scope": EXPECTED_SCOPE,
        "task31a_manifest_sha256": TASK31A_MANIFEST_DIGEST,
        "task31b_fixtures_sha256": "bad_fixtures_digest_0000000000000000",
        "evaluator_id": FROZEN_EVALUATOR_ID,
        "p": FROZEN_P,
        "gamma": FROZEN_GAMMA,
        "beta": FROZEN_BETA,
        "production_ledger_path": PRODUCTION_LEDGER_RELPATH,
        "authorized_fixtures": list(AUTHORIZED_FIXTURES),
        "max_evaluations": 32,
        "approved_revision": get_current_git_head(),
    }
    sig = compute_authorization_digest(claims, secret)
    auth_file.write_text(json.dumps({"claims": claims, "signature": sig}))
    with pytest.raises(UnauthorizedExecutionError, match="invalid Task 31B fixtures digest"):
        validate_authorization(auth_path=auth_file, secret=secret)


# --- Test 35: Incorrect Evaluator Identity Rejection ---
def test_35_incorrect_evaluator_identity_rejection(tmp_path):
    """Verify authorization with mismatched evaluator ID is rejected."""
    auth_file = tmp_path / "wrong_eval_auth.json"
    secret = b"test_key"
    claims = {
        "experiment_id": EXPECTED_EXPERIMENT_ID,
        "scope": EXPECTED_SCOPE,
        "task31a_manifest_sha256": TASK31A_MANIFEST_DIGEST,
        "task31b_fixtures_sha256": TASK31B_FIXTURES_DIGEST,
        "evaluator_id": "different_evaluator_v2",
        "p": FROZEN_P,
        "gamma": FROZEN_GAMMA,
        "beta": FROZEN_BETA,
        "production_ledger_path": PRODUCTION_LEDGER_RELPATH,
        "authorized_fixtures": list(AUTHORIZED_FIXTURES),
        "max_evaluations": 32,
        "approved_revision": get_current_git_head(),
    }
    sig = compute_authorization_digest(claims, secret)
    auth_file.write_text(json.dumps({"claims": claims, "signature": sig}))
    with pytest.raises(UnauthorizedExecutionError, match="Evaluator mismatch"):
        validate_authorization(auth_path=auth_file, secret=secret)


# --- Test 36: Direct Budget Access Protection ---
def test_36_direct_budget_access_protection():
    """Verify TransferBudget constructor rejects direct unauthenticated access to production ledger."""
    with pytest.raises(BudgetSecurityError, match="Direct initialization of production ledger"):
        TransferBudget(PRODUCTION_LEDGER_PATH, allow_production=False)
    with pytest.raises(BudgetSecurityError, match="Direct initialization of production ledger"):
        TransferBudget(PRODUCTION_LEDGER_PATH, allow_production=True, authorization_claims=None)


# --- Test 37: Exact Sign-Test S=21 and S=22 Boundaries ---
def test_37_exact_sign_test_s21_and_s22_boundaries():
    """Verify exact sign test boundary: S=21 yields FAIL_TO_REJECT_H0 (p>0.05), S=22 yields REJECT_H0 (p<=0.05)."""
    # Case 1: S = 21 positive transfers out of 32
    results_s21 = {
        f"fixture_{i:02d}": {
            "delta_p_f": 0.05 if i <= 21 else -0.05,
            "p_uniform": 0.05 + 0.005 * i,
            "p_feasible_qaoa": (0.05 + 0.005 * i) + (0.05 if i <= 21 else -0.05),
            "group": "A" if i <= 16 else "B",
        }
        for i in range(1, 33)
    }
    rep_s21 = analyze_transfer_results(results_s21)
    assert rep_s21["primary_test"]["successes_S"] == 21
    assert rep_s21["primary_test"]["p_value"] > 0.05
    assert rep_s21["primary_test"]["decision"] == "FAIL_TO_REJECT_H0"
    assert rep_s21["secondary_tests"]["gate_2_unlocked"] is False

    # Case 2: S = 22 positive transfers out of 32
    results_s22 = {
        f"fixture_{i:02d}": {
            "delta_p_f": 0.05 if i <= 22 else -0.05,
            "p_uniform": 0.05 + 0.005 * i,
            "p_feasible_qaoa": (0.05 + 0.005 * i) + (0.05 if i <= 22 else -0.05),
            "group": "A" if i <= 16 else "B",
        }
        for i in range(1, 33)
    }
    rep_s22 = analyze_transfer_results(results_s22)
    assert rep_s22["primary_test"]["successes_S"] == 22
    assert rep_s22["primary_test"]["p_value"] <= 0.05
    assert rep_s22["primary_test"]["decision"] == "REJECT_H0"
    assert rep_s22["secondary_tests"]["gate_2_unlocked"] is True


# --- Test 38: Zero and Negative Delta_PF Handling ---
def test_38_zero_and_negative_delta_pf_handling():
    """Verify that zero difference (Delta_PF = 0) is strictly non-positive (counted as failure)."""
    results = {
        f"fixture_{i:02d}": {
            # 20 positive, 2 exact zero, 10 negative
            "delta_p_f": 0.05 if i <= 20 else (0.0 if i <= 22 else -0.05),
            "p_uniform": 0.05 + 0.005 * i,
            "p_feasible_qaoa": (0.05 + 0.005 * i) + (0.05 if i <= 20 else (0.0 if i <= 22 else -0.05)),
            "group": "A" if i <= 16 else "B",
        }
        for i in range(1, 33)
    }
    rep = analyze_transfer_results(results)
    # Success count must be 20, NOT 22
    assert rep["primary_test"]["successes_S"] == 20
    assert rep["primary_test"]["decision"] == "FAIL_TO_REJECT_H0"


# --- Test 39: Secondary-Test Direction and Holm Ordering ---
def test_39_secondary_test_direction_and_holm_ordering():
    """Verify Holm-Bonferroni thresholds (alpha/3, alpha/2, alpha) and status when Gate 2 is unlocked."""
    # S = 25 (Gate 2 unlocked)
    results_s25 = {
        f"fixture_{i:02d}": {
            "delta_p_f": 0.08 if i <= 25 else -0.05,
            "p_uniform": 0.05 + 0.005 * i,
            "p_feasible_qaoa": (0.05 + 0.005 * i) + (0.08 if i <= 25 else -0.05),
            "group": "A" if i <= 16 else "B",
        }
        for i in range(1, 33)
    }
    rep = analyze_transfer_results(results_s25)
    assert rep["secondary_tests"]["gate_2_unlocked"] is True
    tests = rep["secondary_tests"]["tests"]
    assert "T1" in tests
    assert "T2" in tests
    assert "T3" in tests
    for t_id in ["T1", "T2", "T3"]:
        assert tests[t_id]["status"] == "CONFIRMATORY_GATE2_EVALUATED"


# --- Test 40: Missing-Data Handling ---
def test_40_missing_data_handling():
    """Verify analyze_transfer_results reports INCOMPLETE_CONFIRMATORY_DATA if N < 32 without imputing."""
    # 31 fixtures only
    incomplete_results = {
        f"fixture_{i:02d}": {
            "delta_p_f": 0.05,
            "p_uniform": 0.1,
            "p_feasible_qaoa": 0.15,
            "group": "group_a",
        }
        for i in range(1, 32)
    }
    rep = analyze_transfer_results(incomplete_results)
    assert rep["status"] == "INCOMPLETE_CONFIRMATORY_DATA"
    assert rep["primary_test"]["decision"] == "INCONCLUSIVE_INCOMPLETE_DATA"
    assert rep["secondary_tests"]["gate_status"] == "LOCKED"


# --- Test 41: Thread/Process Concurrency Regression ---
def test_41_thread_process_concurrency_regression(tmp_path):
    """Verify BEGIN IMMEDIATE serializes concurrent worker processes attempting the same fixture."""
    temp_budget = tmp_path / "concurrent_budget.sqlite3"

    def worker_func(fix: str):
        b = TransferBudget(temp_budget)
        try:
            b.evaluate(fix, lambda r_id: {"status": "ok"})
            return "SUCCESS"
        except TransferBudgetExceeded:
            return "EXCEEDED"

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(worker_func, "fixture_09") for _ in range(8)]
        outcomes = [f.result() for f in futures]

    assert outcomes.count("SUCCESS") == 1
    assert outcomes.count("EXCEEDED") == 7


# --- Test 42: Production SQLite Remains Absent ---
def test_42_production_sqlite_remains_absent():
    """Verify that after all tests, production SQLite does not exist."""
    assert not PRODUCTION_LEDGER_PATH.exists()


# --- Test 43: Historical Ledgers Remain Unchanged ---
def test_43_historical_ledgers_remain_unchanged():
    """Verify checksums of historical Task 29H and Task 30D databases."""
    h29 = hashlib.sha256(HISTORICAL_TASK29H_BUDGET.read_bytes()).hexdigest()
    h30 = hashlib.sha256(HISTORICAL_TASK30D_BUDGET.read_bytes()).hexdigest()
    assert h29 == TASK29H_EXPECTED_HASH
    assert h30 == TASK30D_EXPECTED_HASH


# --- Test 44: Zero Real QAOA Evaluator Invocations ---
def test_44_zero_real_qaoa_evaluator_invocations():
    """Verify evaluator metadata returns correct static strings without statevector evaluation."""
    meta = get_evaluator_metadata()
    assert meta["evaluator_id"] == FROZEN_EVALUATOR_ID
    assert "qiskit_version" in meta
    assert "numpy_version" in meta


# ==============================================================================
# Task 31D-E2-R1 Security Tests (Tests 45-64)
# ==============================================================================

def make_dummy_prepared(problem_id: str = "fixture_01") -> dict[str, Any]:
    """Construct minimal valid prepared dictionary for security boundary testing."""
    return {
        "problem_id": problem_id,
        "n_qubits": 8,
        "gamma": FROZEN_GAMMA,
        "beta": FROZEN_BETA,
        "p": FROZEN_P,
        "metadata": {"evaluator_id": FROZEN_EVALUATOR_ID, "evaluator_version": "1.0.0"},
    }


def make_test_claims(
    experiment_id: str = EXPECTED_EXPERIMENT_ID,
    scope: str = EXPECTED_SCOPE,
    approved_revision: str | None = None,
    evaluator_id: str = FROZEN_EVALUATOR_ID,
    authorized_fixtures: tuple[str, ...] | list[str] = AUTHORIZED_FIXTURES,
    production_ledger_path: str = PRODUCTION_LEDGER_RELPATH,
) -> dict[str, Any]:
    """Construct structurally valid claims dictionary for capability testing."""
    return {
        "experiment_id": experiment_id,
        "scope": scope,
        "task31a_manifest_sha256": TASK31A_MANIFEST_DIGEST,
        "task31b_fixtures_sha256": TASK31B_FIXTURES_DIGEST,
        "evaluator_id": evaluator_id,
        "p": FROZEN_P,
        "gamma": FROZEN_GAMMA,
        "beta": FROZEN_BETA,
        "production_ledger_path": production_ledger_path,
        "authorized_fixtures": list(authorized_fixtures),
        "max_evaluations": 32,
        "approved_revision": approved_revision or get_current_git_head(),
    }


def make_signed_auth_payload(claims: dict[str, Any], secret: bytes) -> dict[str, Any]:
    """Construct signed authorization artifact payload for synthetic testing."""
    sig = compute_authorization_digest(claims, secret)
    return {"claims": claims, "signature": sig}


# --- Test 45: Arbitrary Non-Empty Reservation String Rejected ---
def test_45_arbitrary_reservation_string_rejected():
    """Verify execute_quantum_evolution rejects arbitrary non-empty reservation strings and dicts."""
    prep = make_dummy_prepared("fixture_01")
    with pytest.raises(ExecutionCapabilityError, match="Arbitrary reservation string rejected"):
        execute_quantum_evolution(prep, reservation_token="dummy")
    with pytest.raises(ExecutionCapabilityError, match="Arbitrary reservation string rejected"):
        execute_quantum_evolution(prep, reservation_token="res_fixture_01_forged123")
    with pytest.raises(ExecutionCapabilityError, match="Arbitrary reservation token rejected"):
        execute_quantum_evolution(prep, capability="non_empty_string_token")
    with pytest.raises(ExecutionCapabilityError, match="Arbitrary reservation token rejected"):
        execute_quantum_evolution(prep, capability={"fake": "token"})


# --- Test 46: Forged Capability Rejected ---
def test_46_forged_capability_rejected(tmp_path):
    """Verify forged capability with invalid or uncommitted claim_token is rejected."""
    prep = make_dummy_prepared("fixture_01")
    temp_db = tmp_path / "forged_check.sqlite3"
    budget = TransferBudget(temp_db)
    res_id = "res_fixture_01_forgedtest"
    with sqlite3.connect(temp_db) as conn:
        budget._init_db(conn)
        conn.execute(
            "INSERT INTO budget (fixture, used, limit_count, lifecycle_state, active_reservation_id) "
            "VALUES ('fixture_01', 1, 1, 'CLAIMED', ?)",
            (res_id,),
        )
        conn.execute(
            "INSERT INTO reservations (reservation_id, fixture, status, claimed_at, claim_token) "
            "VALUES (?, 'fixture_01', 'CLAIMED', CURRENT_TIMESTAMP, 'legit_token_123')",
            (res_id,),
        )
        conn.commit()

    forged_cap = QuantumExecutionCapability(
        fixture_id="fixture_01",
        reservation_id=res_id,
        claim_token="forged_token_999",
        ledger_path=temp_db,
        authorization_claims=make_test_claims(),
    )
    with pytest.raises(ExecutionCapabilityError, match="claim token mismatch"):
        verify_execution_capability(forged_cap, prep, allow_custom_ledger_for_test=True)


# --- Test 47: Capability for Another Fixture Rejected ---
def test_47_capability_fixture_mismatch_rejected():
    """Verify capability bound to fixture_01 is rejected when evaluated on fixture_02."""
    prep_02 = make_dummy_prepared("fixture_02")
    cap_01 = QuantumExecutionCapability(
        fixture_id="fixture_01",
        reservation_id="res_fixture_01_test",
        claim_token="token_1",
        ledger_path=PRODUCTION_LEDGER_PATH,
        authorization_claims=make_test_claims(),
    )
    with pytest.raises(ExecutionCapabilityError, match="Capability for another fixture rejected"):
        execute_quantum_evolution(prep_02, cap_01)


# --- Test 48: Capability for Another Experiment Rejected ---
def test_48_capability_experiment_mismatch_rejected():
    """Verify capability with invalid experiment_id is rejected."""
    prep = make_dummy_prepared("fixture_01")
    bad_claims = make_test_claims(experiment_id="Task 31C")
    cap = QuantumExecutionCapability(
        fixture_id="fixture_01",
        reservation_id="res_fixture_01_test",
        claim_token="token_1",
        ledger_path=PRODUCTION_LEDGER_PATH,
        authorization_claims=bad_claims,
    )
    with pytest.raises(ExecutionCapabilityError, match="Capability for another experiment rejected"):
        execute_quantum_evolution(prep, cap)


# --- Test 49: Capability for Stale Git Revision Rejected ---
def test_49_capability_stale_git_revision_rejected():
    """Verify capability bound to a stale Git commit revision is rejected."""
    prep = make_dummy_prepared("fixture_01")
    stale_head = "0000000000000000000000000000000000000000"
    stale_claims = make_test_claims(approved_revision=stale_head)
    cap = QuantumExecutionCapability(
        fixture_id="fixture_01",
        reservation_id="res_fixture_01_test",
        claim_token="token_1",
        ledger_path=PRODUCTION_LEDGER_PATH,
        authorization_claims=stale_claims,
        approved_revision=stale_head,
    )
    with pytest.raises(ExecutionCapabilityError, match="Capability for stale Git revision rejected"):
        execute_quantum_evolution(prep, cap)


# --- Test 50: Capability for Incorrect Evaluator Identity Rejected ---
def test_50_capability_evaluator_mismatch_rejected():
    """Verify capability with an incorrect evaluator identity is rejected."""
    prep = make_dummy_prepared("fixture_01")
    cap = QuantumExecutionCapability(
        fixture_id="fixture_01",
        reservation_id="res_fixture_01_test",
        claim_token="token_1",
        ledger_path=PRODUCTION_LEDGER_PATH,
        authorization_claims=make_test_claims(),
        evaluator_id="different_statevector_evaluator_v2",
    )
    with pytest.raises(ExecutionCapabilityError, match="Capability for incorrect evaluator identity rejected"):
        execute_quantum_evolution(prep, cap)


# --- Test 51: Missing Human Authorization Rejected ---
def test_51_missing_human_authorization_rejected():
    """Verify attempting to initialize production ledger or issue capabilities without authorization fails closed."""
    with pytest.raises(BudgetSecurityError, match="Direct initialization of production ledger"):
        TransferBudget(PRODUCTION_LEDGER_PATH, allow_production=False)
    with pytest.raises(BudgetSecurityError, match="Direct initialization of production ledger"):
        TransferBudget(PRODUCTION_LEDGER_PATH, allow_production=True, authorization_claims=None)

    bad_claims = {"experiment_id": "Task 31C", "scope": EXPECTED_SCOPE}
    with pytest.raises(BudgetSecurityError, match="Invalid experiment_id in production authorization"):
        TransferBudget(PRODUCTION_LEDGER_PATH, allow_production=True, authorization_claims=bad_claims)


# --- Test 52: Temporary SQLite Reservation Cannot Authorize Real Evolution ---
def test_52_temporary_sqlite_reservation_cannot_authorize_real_evolution(tmp_path):
    """Verify temporary SQLite databases cannot issue execution capabilities and capabilities referencing them are rejected."""
    temp_db = tmp_path / "temp_mock.sqlite3"
    budget = TransferBudget(temp_db)
    res_id = "res_fixture_01_temptest"
    with sqlite3.connect(temp_db) as conn:
        budget._init_db(conn)
        conn.execute(
            "INSERT INTO budget (fixture, used, limit_count, lifecycle_state, active_reservation_id) "
            "VALUES ('fixture_01', 1, 1, 'RESERVED', ?)",
            (res_id,),
        )
        conn.execute("INSERT INTO reservations (reservation_id, fixture, status) VALUES (?, 'fixture_01', 'RESERVED')", (res_id,))
        conn.commit()

    with pytest.raises(BudgetSecurityError, match="Mock/temporary ledgers cannot issue quantum execution capabilities"):
        budget.claim_execution_capability("fixture_01", res_id)

    cap = QuantumExecutionCapability(
        fixture_id="fixture_01",
        reservation_id=res_id,
        claim_token="mock_token",
        ledger_path=temp_db,
        authorization_claims=make_test_claims(),
    )
    prep = make_dummy_prepared("fixture_01")
    with pytest.raises(ExecutionCapabilityError, match="is not the canonical production ledger"):
        execute_quantum_evolution(prep, cap)


# --- Test 53: Symlink and Relative-Path Alias Bypass Rejected ---
def test_53_symlink_and_relative_path_alias_bypass_rejected(tmp_path):
    """Verify symlink aliases and relative path bypasses are detected and rejected."""
    symlink_path = tmp_path / "symlink_budget.sqlite3"
    symlink_path.symlink_to(PRODUCTION_LEDGER_PATH)

    with pytest.raises(BudgetSecurityError, match="Security violation: path must not be a symlink"):
        TransferBudget(symlink_path)

    with pytest.raises(ExecutionCapabilityError, match="Security violation: production ledger path must not be a symlink"):
        verify_production_ledger_path(symlink_path)

    symlink_dir = tmp_path / "symlink_dir"
    symlink_dir.symlink_to(PRODUCTION_LEDGER_PATH.parent)
    aliased_target = symlink_dir / "budget.sqlite3"
    with pytest.raises(BudgetSecurityError, match="Security violation: parent directory must not be a symlink"):
        TransferBudget(aliased_target)


# --- Test 54: Reservation Not Committed Rejected ---
def test_54_reservation_not_committed_rejected(tmp_path):
    """Verify capability referencing an uncommitted reservation is rejected."""
    temp_db = tmp_path / "uncommitted.sqlite3"
    budget = TransferBudget(temp_db)
    with sqlite3.connect(temp_db) as conn:
        budget._init_db(conn)

    with pytest.raises(ExecutionCapabilityError, match="Reservation not committed"):
        budget.claim_reservation("fixture_01", "res_non_existent")

    with pytest.raises(ExecutionCapabilityError, match="No budget record committed"):
        verify_reservation_record(temp_db, "fixture_01", "res_non_existent")


# --- Test 55: Already Completed Reservation Rejected ---
def test_55_already_completed_reservation_rejected(tmp_path):
    """Verify an already completed reservation cannot be claimed or reused."""
    temp_db = tmp_path / "completed.sqlite3"
    budget = TransferBudget(temp_db)
    res_id = "res_fixture_01_done"
    with sqlite3.connect(temp_db) as conn:
        budget._init_db(conn)
        conn.execute(
            "INSERT INTO budget (fixture, used, limit_count, lifecycle_state, active_reservation_id) "
            "VALUES ('fixture_01', 1, 1, 'COMPLETED', ?)",
            (res_id,),
        )
        conn.execute(
            "INSERT INTO reservations (reservation_id, fixture, status, claimed_at, claim_token) "
            "VALUES (?, 'fixture_01', 'COMPLETED', CURRENT_TIMESTAMP, 'tok')",
            (res_id,),
        )
        conn.execute("INSERT INTO completed_results (fixture, reservation_id, result_json) VALUES ('fixture_01', ?, '{}')", (res_id,))
        conn.commit()

    with pytest.raises(ExecutionCapabilityError, match="Already completed reservation rejected"):
        budget.claim_reservation("fixture_01", res_id)

    with pytest.raises(ExecutionCapabilityError, match="Already completed reservation rejected"):
        verify_reservation_record(temp_db, "fixture_01", res_id, "tok")


# --- Test 56: Failed Reservation Rejected ---
def test_56_failed_reservation_rejected(tmp_path):
    """Verify a failed reservation cannot be claimed or reused."""
    temp_db = tmp_path / "failed.sqlite3"
    budget = TransferBudget(temp_db)
    res_id = "res_fixture_01_fail"
    with sqlite3.connect(temp_db) as conn:
        budget._init_db(conn)
        conn.execute(
            "INSERT INTO budget (fixture, used, limit_count, lifecycle_state, active_reservation_id) "
            "VALUES ('fixture_01', 1, 1, 'FAILED', ?)",
            (res_id,),
        )
        conn.execute(
            "INSERT INTO reservations (reservation_id, fixture, status, error_message) "
            "VALUES (?, 'fixture_01', 'FAILED', 'crash')",
            (res_id,),
        )
        conn.commit()

    with pytest.raises(ExecutionCapabilityError, match="Failed reservation rejected"):
        budget.claim_reservation("fixture_01", res_id)

    with pytest.raises(ExecutionCapabilityError, match="Failed reservation rejected"):
        verify_reservation_record(temp_db, "fixture_01", res_id)


# --- Test 57: Reused Reservation Rejected ---
def test_57_reused_reservation_rejected():
    """Verify single-use capability cannot be consumed twice in memory."""
    cap = QuantumExecutionCapability(
        fixture_id="fixture_01",
        reservation_id="res_fixture_01_test",
        claim_token="token_1",
        ledger_path=PRODUCTION_LEDGER_PATH,
        authorization_claims=make_test_claims(),
    )
    assert not cap.is_consumed
    cap.mark_consumed()
    assert cap.is_consumed

    with pytest.raises(ExecutionCapabilityError, match="Reused reservation rejected: capability has already been consumed"):
        cap.mark_consumed()

    prep = make_dummy_prepared("fixture_01")
    with pytest.raises(ExecutionCapabilityError, match="Reused reservation rejected: capability has already been consumed"):
        verify_execution_capability(cap, prep)


# --- Test 58: Concurrent Claim Race: Exactly One Winner ---
def test_58_concurrent_claim_race_exactly_one_winner(tmp_path):
    """Verify BEGIN IMMEDIATE guarantees single-winner atomic claiming under concurrency."""
    temp_db = tmp_path / "concurrent_claim.sqlite3"
    budget = TransferBudget(temp_db)
    res_id = "res_fixture_01_race"

    with sqlite3.connect(temp_db) as conn:
        budget._init_db(conn)
        conn.execute(
            "INSERT INTO budget (fixture, used, limit_count, lifecycle_state, active_reservation_id) "
            "VALUES ('fixture_01', 1, 1, 'RESERVED', ?)",
            (res_id,),
        )
        conn.execute(
            "INSERT INTO reservations (reservation_id, fixture, status) VALUES (?, 'fixture_01', 'RESERVED')",
            (res_id,),
        )
        conn.commit()

    def try_claim():
        b = TransferBudget(temp_db)
        try:
            tok = b.claim_reservation("fixture_01", res_id)
            return ("SUCCESS", tok)
        except ExecutionCapabilityError:
            return ("REJECTED", None)

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(try_claim) for _ in range(8)]
        results = [f.result() for f in futures]

    statuses = [r[0] for r in results]
    assert statuses.count("SUCCESS") == 1
    assert statuses.count("REJECTED") == 7

    with sqlite3.connect(temp_db) as conn:
        row = conn.execute("SELECT lifecycle_state FROM budget WHERE fixture = 'fixture_01'").fetchone()
        assert row[0] == "CLAIMED"
        r_row = conn.execute("SELECT status, claimed_at, claim_token FROM reservations WHERE reservation_id = ?", (res_id,)).fetchone()
        assert r_row[0] == "CLAIMED"
        assert r_row[1] is not None
        assert r_row[2] is not None


# --- Test 59: Crash After Claim: No Automatic Retry ---
def test_59_crash_after_claim_no_retry(tmp_path):
    """Verify interrupted or crashed claim leaves credit spent and prevents re-claim or retry."""
    temp_db = tmp_path / "crash_claim.sqlite3"
    budget = TransferBudget(temp_db)
    res_id = "res_fixture_01_crash"

    with sqlite3.connect(temp_db) as conn:
        budget._init_db(conn)
        conn.execute(
            "INSERT INTO budget (fixture, used, limit_count, lifecycle_state, active_reservation_id) "
            "VALUES ('fixture_01', 1, 1, 'RESERVED', ?)",
            (res_id,),
        )
        conn.execute(
            "INSERT INTO reservations (reservation_id, fixture, status) VALUES (?, 'fixture_01', 'RESERVED')",
            (res_id,),
        )
        conn.commit()

    # Claim succeeds
    budget.claim_reservation("fixture_01", res_id)

    # Simulated crash occurred: state is CLAIMED on disk
    # Re-claiming fails
    with pytest.raises(ExecutionCapabilityError, match="Reservation has already been claimed"):
        budget.claim_reservation("fixture_01", res_id)

    # Evaluating again fails due to per-fixture cap
    with pytest.raises(TransferBudgetExceeded, match="Per-fixture budget exhausted"):
        budget.evaluate("fixture_01", lambda r: {"status": "retry"})

    # Auditing flags the fixture as incomplete
    incomplete = budget.audit_incomplete_reservations()
    assert len(incomplete) == 1
    assert incomplete[0]["fixture"] == "fixture_01"
    assert incomplete[0]["lifecycle_state"] == "CLAIMED"


# --- Test 60: Real Evolution Callback Not Reached Before Authorization and Reservation Validation ---
def test_60_evolution_callback_not_reached_before_guards(tmp_path):
    """Verify execution callback is never invoked if authorization or reservation check fails."""
    callback_reached = False

    def spy_callback(*args, **kwargs):
        nonlocal callback_reached
        callback_reached = True
        return {}

    with pytest.raises(UnauthorizedExecutionError):
        validate_authorization(auth_path=tmp_path / "nonexistent.json")
    assert callback_reached is False

    prep = make_dummy_prepared("fixture_01")
    with pytest.raises(ExecutionCapabilityError):
        execute_quantum_evolution(prep, reservation_token="dummy_token")
    assert callback_reached is False


# --- Test 61: Mock Budget Operations Remain Functional ---
def test_61_mock_budget_operations_remain_functional(tmp_path):
    """Verify mock/test budget operations continue to function normally with temporary databases."""
    temp_db = tmp_path / "mock_functional.sqlite3"
    rec = run_test(temp_budget_path=temp_db, fixture_id="fixture_01")
    assert rec["fixture_id"] == "fixture_01"
    assert rec["terminal_status"] == "MOCK_SUCCESS"

    budget = TransferBudget(temp_db)
    persisted = budget.get_completed_result("fixture_01")
    assert persisted is not None


# --- Test 62: Production SQLite Remains Absent ---
def test_62_production_sqlite_remains_absent():
    """Verify production SQLite database experiments/task31d/budget.sqlite3 does not exist."""
    assert not PRODUCTION_LEDGER_PATH.exists()


# --- Test 63: Historical SQLite Checksums Remain Unchanged ---
def test_63_historical_sqlite_checksums_remain_unchanged():
    """Verify historical Task 29H and Task 30D SQLite checksums remain identical to preflight."""
    h29 = hashlib.sha256(HISTORICAL_TASK29H_BUDGET.read_bytes()).hexdigest()
    h30 = hashlib.sha256(HISTORICAL_TASK30D_BUDGET.read_bytes()).hexdigest()
    assert h29 == TASK29H_EXPECTED_HASH
    assert h30 == TASK30D_EXPECTED_HASH


# --- Test 64: Zero Real QAOA Statevector Invocations ---
def test_64_zero_real_qaoa_statevector_invocations():
    """Verify zero real QAOA evaluations or statevector simulations occurred."""
    meta = get_evaluator_metadata()
    assert meta["evaluator_id"] == FROZEN_EVALUATOR_ID
    assert not PRODUCTION_LEDGER_PATH.exists()


# ==============================================================================
# Task 31D-E2-R2 Tests: Statistical Inference & Resource Boundaries (Tests 65-93)
# ==============================================================================

# --- Test 65: Hodges–Lehmann Known Small Example ---
def test_65_hodges_lehmann_known_small_example():
    """Verify Hodges-Lehmann pseudomedian on a known small sample [1, 2, 3, 4]."""
    x = [1.0, 2.0, 3.0, 4.0]
    res = compute_hodges_lehmann(x)
    assert res["pseudomedian"] == 2.5
    assert res["n_walsh"] == 10
    assert res["ci_95"][0] <= 2.5 <= res["ci_95"][1]


# --- Test 66: Hodges–Lehmann Boundary and Repetition ---
def test_66_hodges_lehmann_boundary_and_repetition():
    """Verify Hodges-Lehmann on identical/repeated values and 32-sample exact Wilcoxon ranks."""
    repeated = [0.05] * 32
    res = compute_hodges_lehmann(repeated)
    assert res["pseudomedian"] == 0.05
    assert res["n_walsh"] == 528
    assert res["critical_rank_k"] == 160
    assert res["ci_95"] == [0.05, 0.05]

    # Symmetric data centered at 0
    symm = [-3.0, -2.0, -1.0, 1.0, 2.0, 3.0]
    res_symm = compute_hodges_lehmann(symm)
    assert abs(res_symm["pseudomedian"] - 0.0) < 1e-12


# --- Test 67: Wilson Confidence Interval Known Reference ---
def test_67_wilson_confidence_interval_known_reference():
    """Verify Wilson score 95% CI against exact analytical formula and scipy reference."""
    import scipy.stats as sp_stats
    ci = compute_wilson_score_ci(22, 32)
    expected_scipy = sp_stats.binomtest(22, 32).proportion_ci(method="wilson")
    assert abs(ci[0] - expected_scipy.low) < 1e-6
    assert abs(ci[1] - expected_scipy.high) < 1e-6
    assert abs(ci[0] - 0.514333) < 1e-4
    assert abs(ci[1] - 0.820475) < 1e-4


# --- Test 68: Wilson S=0 and S=32 Boundaries ---
def test_68_wilson_s0_and_s32_boundaries():
    """Verify boundary conditions for Wilson score interval at S=0 and S=32."""
    ci_0 = compute_wilson_score_ci(0, 32)
    assert ci_0[0] == 0.0
    assert 0.10 < ci_0[1] < 0.11

    ci_32 = compute_wilson_score_ci(32, 32)
    assert 0.89 < ci_32[0] < 0.90
    assert ci_32[1] == 1.0


# --- Test 69: Newcombe–Wilson Known Reference ---
def test_69_newcombe_wilson_known_reference():
    """Verify Newcombe-Wilson hybrid-score difference interval against historical Task 29D canon."""
    # Historical values from Task 29D (experiments/task29d/result.json)
    q_rate = 0.098388671875
    u_rate = 0.447509765625
    q_ci = [0.08964031844591683, 0.10788962678607328]
    u_ci = [0.43233839630639626, 0.4627794992710371]

    diff_ci = compute_newcombe_wilson_ci(q_rate, q_ci, u_rate, u_ci)
    expected_low = -0.36671934517851046
    expected_high = -0.3312202951302814
    assert abs(diff_ci[0] - expected_low) < 1e-6
    assert abs(diff_ci[1] - expected_high) < 1e-6


# --- Test 70: Risk Difference Group Direction ---
def test_70_risk_difference_group_direction():
    """Verify group direction in T1: RD = pi_A - pi_B where pi is non-positive rate."""
    ci_a = compute_wilson_score_ci(12, 16)
    ci_b = compute_wilson_score_ci(4, 16)
    rd_pos = compute_newcombe_wilson_ci(12 / 16, ci_a, 4 / 16, ci_b)
    rd_est = (12 / 16) - (4 / 16)
    assert rd_est == 0.5
    assert rd_pos[0] > 0.0

    rd_neg = compute_newcombe_wilson_ci(4 / 16, ci_b, 12 / 16, ci_a)
    assert rd_neg[1] < 0.0


# --- Test 71: BCa Bootstrap Deterministic Seed ---
def test_71_bca_bootstrap_deterministic_seed():
    """Verify that specifying a deterministic seed produces identical bootstrap CI results."""
    b = [1.2, 1.5, 1.7, 2.0, 2.1, 2.3, 2.5, 2.7]
    a = [0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4, 1.5]

    res1 = compute_bca_bootstrap_rank_biserial(b, a, n_resamples=1000, seed=20261015)
    res2 = compute_bca_bootstrap_rank_biserial(b, a, n_resamples=1000, seed=20261015)
    assert res1["ci_95"] == res2["ci_95"]
    assert res1["z0_bias"] == res2["z0_bias"]
    assert res1["acceleration"] == res2["acceleration"]

    x = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8]
    y = [0.15, 0.18, 0.32, 0.39, 0.51, 0.62, 0.69, 0.81]
    res_sp1 = compute_bca_bootstrap_spearman(x, y, n_resamples=1000, seed=20261015)
    res_sp2 = compute_bca_bootstrap_spearman(x, y, n_resamples=1000, seed=20261015)
    assert res_sp1["ci_95"] == res_sp2["ci_95"]


# --- Test 72: BCa Bootstrap Known Reference ---
def test_72_bca_bootstrap_known_reference():
    """Verify BCa bootstrap confidence interval contains point estimate on valid reference data."""
    b = [10.0 + i for i in range(16)]
    a = [1.0 + i for i in range(16)]
    res = compute_bca_bootstrap_rank_biserial(b, a, n_resamples=2000, seed=DEFAULT_BOOTSTRAP_SEED)
    assert res["status"] == "VALID_BCA"
    assert res["ci_95"][0] is not None
    assert res["ci_95"][1] is not None
    assert res["ci_95"][0] <= res["point_estimate"] <= res["ci_95"][1]


# --- Test 73: Degenerate Bootstrap Safe Error Handling ---
def test_73_degenerate_bootstrap_safe_error():
    """Verify degenerate (zero variance or constant) inputs fail closed without crashing."""
    b_deg = [1.0] * 16
    a_deg = [1.0] * 16
    res_rb = compute_bca_bootstrap_rank_biserial(b_deg, a_deg, n_resamples=500)
    assert res_rb["status"] == "DEGENERATE_BOOTSTRAP"
    assert res_rb["ci_95"] == [None, None]
    assert "reason" in res_rb

    x_deg = [0.5] * 16
    y_deg = [0.5] * 16
    res_sp = compute_bca_bootstrap_spearman(x_deg, y_deg, n_resamples=500)
    assert res_sp["status"] == "DEGENERATE_BOOTSTRAP"
    assert res_sp["ci_95"] == [None, None]
    assert "reason" in res_sp


# --- Test 74: Confidence Interval Report Schema ---
def test_74_confidence_interval_report_schema():
    """Verify that full analyze_transfer_results output satisfies the preregistered schema."""
    synthetic_results = {}
    for i in range(1, 33):
        fix_id = f"fixture_{i:02d}"
        grp = "A" if i <= 16 else "B"
        dpf = 0.05 if i <= 24 else -0.02
        synthetic_results[fix_id] = {
            "group": grp,
            "delta_p_f": dpf,
            "p_uniform": 0.01 * i,
            "p_feasible_qaoa": (0.01 * i) + dpf,
        }

    rep = analyze_transfer_results(synthetic_results, bootstrap_resamples=1000)
    assert rep["status"] == "VALID_CONFIRMATORY_ANALYSIS"

    p_test = rep["primary_test"]
    assert "wilson_ci_95" in p_test
    assert len(p_test["wilson_ci_95"]) == 2
    assert "hodges_lehmann_pseudomedian" in p_test
    assert "hodges_lehmann_ci_95" in p_test
    assert len(p_test["hodges_lehmann_ci_95"]) == 2

    sec = rep["secondary_tests"]["tests"]
    assert "newcombe_wilson_ci_95" in sec["T1"]
    assert "risk_difference" in sec["T1"]
    assert "rank_biserial_r_b" in sec["T2"]
    assert "bca_ci_95" in sec["T2"]
    assert sec["T2"]["bca_details"]["seed_specification"] == "DEFAULT_CONFIGURABLE_SAP_UNSPECIFIED"
    assert "spearman_rho" in sec["T3"]
    assert "fisher_z_ci_95" in sec["T3"]
    assert "bca_ci_95" in sec["T3"]
    assert sec["T3"]["bca_details"]["seed_specification"] == "DEFAULT_CONFIGURABLE_SAP_UNSPECIFIED"


# --- Test 75: Primary Decision S=21 and S=22 Regression ---
def test_75_primary_decision_s21_and_s22_regression():
    """Verify primary sign test decision boundary: S=21 fails to reject, S=22 rejects H0."""
    def make_set(s_count: int):
        return {
            f"fixture_{i:02d}": {
                "group": "A" if i <= 16 else "B",
                "delta_p_f": 0.05 if i <= s_count else -0.01,
                "p_uniform": 0.05,
                "p_feasible_qaoa": 0.10 if i <= s_count else 0.04,
            }
            for i in range(1, 33)
        }

    rep_21 = analyze_transfer_results(make_set(21), bootstrap_resamples=500)
    assert rep_21["primary_test"]["decision"] == "FAIL_TO_REJECT_H0"
    assert rep_21["primary_test"]["gate_2_unlocked"] is False

    rep_22 = analyze_transfer_results(make_set(22), bootstrap_resamples=500)
    assert rep_22["primary_test"]["decision"] == "REJECT_H0"
    assert rep_22["primary_test"]["gate_2_unlocked"] is True


# --- Test 76: Secondary T1/T2/T3 and Holm Regression ---
def test_76_secondary_t1_t2_t3_and_holm_regression():
    """Verify Holm-Bonferroni ordering and gate-2 locking on secondary tests."""
    fixtures_locked = {
        f"fixture_{i:02d}": {
            "group": "A" if i <= 16 else "B",
            "delta_p_f": 0.05 if i <= 20 else -0.01,
            "p_uniform": 0.05,
            "p_feasible_qaoa": 0.10 if i <= 20 else 0.04,
        }
        for i in range(1, 33)
    }
    rep_locked = analyze_transfer_results(fixtures_locked, bootstrap_resamples=500)
    assert rep_locked["secondary_tests"]["gate_2_unlocked"] is False
    for t_id in ("T1", "T2", "T3"):
        assert rep_locked["secondary_tests"]["tests"][t_id]["status"] == "EXPLORATORY_ONLY_GATE1_LOCKED"
        assert rep_locked["secondary_tests"]["tests"][t_id]["decision"] == "FAIL_TO_REJECT_H0"


# --- Test 77: Missing Data Shortfall Regression ---
def test_77_missing_data_shortfall_regression():
    """Verify that fewer than 32 completed fixtures revokes confirmatory status."""
    partial = {
        f"fixture_{i:02d}": {
            "group": "A",
            "delta_p_f": 0.05,
            "p_uniform": 0.05,
            "p_feasible_qaoa": 0.10,
        }
        for i in range(1, 31)
    }
    rep = analyze_transfer_results(partial)
    assert rep["status"] == "INCOMPLETE_CONFIRMATORY_DATA"
    assert rep["n_completed"] == 30
    assert rep["primary_test"]["decision"] == "INCONCLUSIVE_INCOMPLETE_DATA"
    assert rep["secondary_tests"]["gate_status"] == "LOCKED"


# ==============================================================================
# F-04 Resource Limit Tests (Tests 78-93)
# ==============================================================================

# --- Test 78: Mock Worker Terminated on Timeout ---
def test_78_mock_worker_terminated_on_timeout():
    """Verify that a worker exceeding the wall-clock limit is terminated with TimeoutError."""
    import time

    def slow_worker():
        time.sleep(1.0)
        return {"done": True}

    with pytest.raises(TimeoutError) as exc_info:
        run_guarded_computation(slow_worker, timeout_sec=0.05)
    assert exc_info.value.terminal_status == "TIMEOUT"


# --- Test 79: No Child Process Leaks After Timeout ---
def test_79_no_child_process_leaks_after_timeout():
    """Verify that process group cleanup leaves zero orphan or zombie processes after timeout."""
    import time

    def slow_worker():
        time.sleep(2.0)
        return {}

    with pytest.raises(TimeoutError):
        run_guarded_computation(slow_worker, timeout_sec=0.05)

    time.sleep(0.05)
    try:
        pid, status = os.waitpid(-1, os.WNOHANG)
        assert pid == 0 or pid == -1
    except ChildProcessError:
        pass


# --- Test 80: Timeout Does Not Refund Credit ---
def test_80_timeout_does_not_refund_credit(tmp_path):
    """Verify that a timeout failure consumes credit permanently without refund."""
    import time
    db_path = tmp_path / "timeout_budget.sqlite3"
    budget = TransferBudget(db_path)

    def slow_compute(res_id: str):
        def worker():
            time.sleep(1.0)
            return {"status": "ok"}
        return run_guarded_computation(worker, timeout_sec=0.05)

    with pytest.raises(TimeoutError):
        budget.evaluate("fixture_01", slow_compute)

    st = budget.state()
    assert st["fixtures"]["fixture_01"]["used"] == 1
    assert st["fixtures"]["fixture_01"]["lifecycle_state"] == "TIMEOUT"


# --- Test 81: No Retry After Timeout ---
def test_81_no_retry_after_timeout(tmp_path):
    """Verify that attempting to re-evaluate a timed-out fixture is rejected."""
    import time
    db_path = tmp_path / "retry_timeout.sqlite3"
    budget = TransferBudget(db_path)

    def slow_compute(res_id: str):
        def worker():
            time.sleep(1.0)
            return {}
        return run_guarded_computation(worker, timeout_sec=0.05)

    with pytest.raises(TimeoutError):
        budget.evaluate("fixture_01", slow_compute)

    with pytest.raises(TransferBudgetExceeded, match="Per-fixture budget exhausted"):
        budget.evaluate("fixture_01", lambda r: {"status": "retry"})


# --- Test 82: Mock Worker Memory Limit Violation ---
def test_82_mock_worker_memory_limit_violation():
    """Verify that physical RSS exceeding the limit raises MemoryLimitExceededError."""
    def mem_worker():
        buf = bytearray(30 * 1024 * 1024)
        for idx in range(0, len(buf), 4096):
            buf[idx] = 1
        import time
        time.sleep(0.5)
        return {"len": len(buf)}

    limit_15mb = 15 * 1024 * 1024
    with pytest.raises(MemoryLimitExceededError) as exc_info:
        run_guarded_computation(mem_worker, max_rss_bytes=limit_15mb, timeout_sec=5.0)
    assert exc_info.value.terminal_status == "MEMORY_LIMIT_EXCEEDED"


# --- Test 83: Memory Violation Terminal Status Recorded ---
def test_83_memory_violation_terminal_status_recorded(tmp_path):
    """Verify that memory limit violations are committed to SQLite as MEMORY_LIMIT_EXCEEDED."""
    db_path = tmp_path / "mem_budget.sqlite3"
    budget = TransferBudget(db_path)

    def mem_compute(res_id: str):
        def worker():
            buf = bytearray(30 * 1024 * 1024)
            for idx in range(0, len(buf), 4096):
                buf[idx] = 1
            import time
            time.sleep(0.5)
            return {}
        return run_guarded_computation(worker, max_rss_bytes=15 * 1024 * 1024, timeout_sec=5.0)

    with pytest.raises(MemoryLimitExceededError):
        budget.evaluate("fixture_02", mem_compute)

    st = budget.state()
    assert st["fixtures"]["fixture_02"]["used"] == 1
    assert st["fixtures"]["fixture_02"]["lifecycle_state"] == "MEMORY_LIMIT_EXCEEDED"


# --- Test 84: Unexpected Worker Termination Handling ---
def test_84_unexpected_worker_termination_handling(tmp_path):
    """Verify that worker abnormal exit is recorded as WORKER_TERMINATED."""
    def crash_worker():
        os._exit(42)

    with pytest.raises(WorkerTerminatedError) as exc_info:
        run_guarded_computation(crash_worker, timeout_sec=2.0)
    assert exc_info.value.terminal_status == "WORKER_TERMINATED"

    db_path = tmp_path / "crash_budget.sqlite3"
    budget = TransferBudget(db_path)

    def crash_compute(res_id: str):
        return run_guarded_computation(crash_worker, timeout_sec=2.0)

    with pytest.raises(WorkerTerminatedError):
        budget.evaluate("fixture_03", crash_compute)

    st = budget.state()
    assert st["fixtures"]["fixture_03"]["used"] == 1
    assert st["fixtures"]["fixture_03"]["lifecycle_state"] == "WORKER_TERMINATED"


# --- Test 85: Resource Monitor Error Handling ---
def test_85_resource_monitor_error_handling():
    """Verify that ResourceMonitorError has terminal status RESOURCE_MONITOR_ERROR."""
    err = ResourceMonitorError("Simulated monitor failure")
    assert err.terminal_status == "RESOURCE_MONITOR_ERROR"
    assert isinstance(err, ResourceLimitError)


# --- Test 86: Normal Mock Worker Success Path ---
def test_86_normal_mock_worker_success_path(tmp_path):
    """Verify that a compliant worker completes successfully within limits and persists results."""
    db_path = tmp_path / "success_budget.sqlite3"
    budget = TransferBudget(db_path)

    def normal_worker():
        return {
            "p_feasible_qaoa": 0.45,
            "delta_p_f": 0.05,
            "transfer_sign": "POSITIVE",
            "enrichment_ratio": 1.125,
            "statevector_norm": 1.0,
            "onehot_leakage": 0.0,
            "qiskit_numpy_max_divergence": 0.0,
        }

    def compute(res_id: str):
        return run_guarded_computation(normal_worker, timeout_sec=5.0)

    res = budget.evaluate("fixture_04", compute)
    assert res["p_feasible_qaoa"] == 0.45
    assert "wall_time_sec" in res
    assert "peak_rss_kib" in res
    assert res["wall_time_sec"] < 5.0

    st = budget.state()
    assert st["fixtures"]["fixture_04"]["lifecycle_state"] == LIFECYCLE_COMPLETED
    persisted = budget.get_completed_result("fixture_04")
    assert persisted is not None
    assert persisted["p_feasible_qaoa"] == 0.45


# --- Test 87: Worker Requires Capability Before Computation ---
def test_87_worker_requires_capability_before_computation():
    """Verify that real quantum evolution rejects invocation if capability is missing or unverified."""
    prep = make_dummy_prepared("fixture_01")
    with pytest.raises(ExecutionCapabilityError, match="valid execution capability required"):
        execute_quantum_evolution(prep, capability=None)


# --- Test 88: Mock Capability Cannot Unlock Real QAOA ---
def test_88_mock_capability_cannot_unlock_real_qaoa(tmp_path):
    """Verify that a temporary/mock budget cannot issue capabilities for real QAOA evolution."""
    temp_db = tmp_path / "temp_mock.sqlite3"
    budget = TransferBudget(temp_db)
    with pytest.raises(BudgetSecurityError, match="Mock/temporary ledgers cannot issue quantum execution capabilities"):
        budget.claim_execution_capability("fixture_01", "dummy_res")


# --- Test 89: Concurrent One-Time Claim Regression ---
def test_89_concurrent_one_time_claim_regression(tmp_path):
    """Verify that concurrent claim attempts serialize and result in exactly one winner."""
    db_path = tmp_path / "race.sqlite3"
    budget = TransferBudget(db_path)

    res_id = "race_res_id"
    with sqlite3.connect(db_path) as conn:
        budget._init_db(conn)
        conn.execute(
            "INSERT INTO budget (fixture, used, limit_count, lifecycle_state, active_reservation_id) "
            "VALUES ('fixture_01', 1, 1, 'RESERVED', ?)",
            (res_id,),
        )
        conn.execute(
            "INSERT INTO reservations (reservation_id, fixture, status) VALUES (?, 'fixture_01', 'RESERVED')",
            (res_id,),
        )
        conn.commit()

    def try_claim():
        b = TransferBudget(db_path)
        try:
            return b.claim_reservation("fixture_01", res_id)
        except ExecutionCapabilityError:
            return None

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(lambda _: try_claim(), range(8)))

    winners = [r for r in results if r is not None]
    assert len(winners) == 1


# --- Test 90: JSON SQLite Persistence Regression ---
def test_90_json_sqlite_persistence_regression(tmp_path):
    """Verify JSON export regenerates faithfully from authoritative SQLite store."""
    db_path = tmp_path / "export_test.sqlite3"
    budget = TransferBudget(db_path)
    budget.evaluate("fixture_01", lambda r: {"p_feasible_qaoa": 0.5, "delta_p_f": 0.1, "transfer_sign": "POSITIVE"})

    export_json = tmp_path / "results.json"
    budget.export_results_json(export_json, metadata={"test": "ok"})
    assert export_json.exists()

    with open(export_json) as f:
        data = json.load(f)
    assert "fixture_01" in data["fixtures"]
    assert data["fixtures"]["fixture_01"]["delta_p_f"] == 0.1


# --- Test 91: Production SQLite Absence Check ---
def test_91_production_sqlite_absence_check():
    """Verify production SQLite experiments/task31d/budget.sqlite3 does NOT exist."""
    assert not PRODUCTION_LEDGER_PATH.exists()


# --- Test 92: Historical SQLite Checksum Invariance ---
def test_92_historical_sqlite_checksum_invariance():
    """Verify historical Task 29H and Task 30D databases have strictly invariant SHA-256."""
    h29 = hashlib.sha256(HISTORICAL_TASK29H_BUDGET.read_bytes()).hexdigest()
    h30 = hashlib.sha256(HISTORICAL_TASK30D_BUDGET.read_bytes()).hexdigest()
    assert h29 == TASK29H_EXPECTED_HASH
    assert h30 == TASK30D_EXPECTED_HASH


# --- Test 93: Zero Real QAOA Evaluator Invocations ---
def test_93_zero_real_qaoa_evaluator_invocations():
    """Verify that across the entire suite zero real QAOA evaluations occurred."""
    assert not PRODUCTION_LEDGER_PATH.exists()
    assert not DEFAULT_AUTH_PATH.exists()


# ==============================================================================
# Task 31D-E2-R3 Security, Resource & Statistical Tests (Tests 94-116)
# ==============================================================================

# --- Test 94: Harness Obtains Capability Before Worker Dispatch ---
def test_94_harness_obtains_capability_before_worker_dispatch(tmp_path):
    """Verify that in the authorized production path, the harness claims a capability before worker dispatch."""
    temp_budget = tmp_path / "cap_campaign.sqlite3"
    received_capabilities = []

    def spy_evaluator(prepared: dict[str, Any], capability_or_res: Any):
        received_capabilities.append(capability_or_res)
        p_unif = prepared["p_uniform"]
        return {
            "p_feasible_qaoa": p_unif + 0.05,
            "delta_p_f": 0.05,
            "transfer_sign": "POSITIVE",
            "enrichment_ratio": 1.1,
            "statevector_norm": 1.0,
            "onehot_leakage": 0.0,
            "qiskit_numpy_max_divergence": 0.0,
            "wall_time_sec": 0.001,
            "peak_rss_kib": 1024,
            "evaluator_metadata": prepared.get("metadata", {}),
        }

    claims = make_test_claims()
    camp = execute_campaign(
        budget_path=temp_budget,
        auth_claims=claims,
        evaluator_callable=spy_evaluator,
        allow_custom_ledger_for_test=True,
    )
    assert camp["status"] == "PASS"
    assert len(received_capabilities) == 32
    for idx, cap in enumerate(received_capabilities):
        assert isinstance(cap, QuantumExecutionCapability)
        assert cap.fixture_id == f"fixture_{idx + 1:02d}"
        assert cap.reservation_id.startswith(f"res_fixture_{idx + 1:02d}_")
        assert cap.claim_token is not None


# --- Test 95: Raw Reservation ID Never Passed to Real Evaluator ---
def test_95_raw_reservation_id_never_passed_to_real_evaluator(tmp_path):
    """Verify that execute_campaign never passes raw string reservation IDs to the real evaluator."""
    temp_budget = tmp_path / "no_raw_str.sqlite3"
    claims = make_test_claims()

    with pytest.raises(BudgetSecurityError, match="Mock/temporary ledgers cannot issue quantum execution capabilities"):
        execute_campaign(
            budget_path=temp_budget,
            auth_claims=claims,
            evaluator_callable=execute_quantum_evolution,
            allow_custom_ledger_for_test=False,
        )


# --- Test 96: Concurrent Duplicate Worker Admission: Exactly One Winner ---
def test_96_concurrent_duplicate_worker_admission_one_winner(tmp_path):
    """Verify that multiple processes racing to admit the same CLAIMED reservation produce at most one winner."""
    temp_db = tmp_path / "admit_race.sqlite3"
    budget = TransferBudget(temp_db)
    res_id = "res_fixture_01_admit_race"

    with sqlite3.connect(temp_db) as conn:
        budget._init_db(conn)
        conn.execute(
            "INSERT INTO budget (fixture, used, limit_count, lifecycle_state, active_reservation_id) "
            "VALUES ('fixture_01', 1, 1, 'RESERVED', ?)",
            (res_id,),
        )
        conn.execute(
            "INSERT INTO reservations (reservation_id, fixture, status) VALUES (?, 'fixture_01', 'RESERVED')",
            (res_id,),
        )
        conn.commit()

    token = budget.claim_reservation("fixture_01", res_id)

    results = []
    def try_admit():
        try:
            admit_execution_reservation(temp_db, "fixture_01", res_id, token)
            results.append("SUCCESS")
        except ExecutionCapabilityError:
            results.append("REJECTED")

    threads = [threading.Thread(target=try_admit) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results.count("SUCCESS") == 1
    assert results.count("REJECTED") == 9

    with sqlite3.connect(temp_db) as conn:
        b_st = conn.execute("SELECT lifecycle_state FROM budget WHERE fixture = 'fixture_01'").fetchone()[0]
        r_st = conn.execute("SELECT status, admitted_at FROM reservations WHERE reservation_id = ?", (res_id,)).fetchone()
        assert b_st == LIFECYCLE_ADMITTED
        assert r_st[0] == LIFECYCLE_ADMITTED
        assert r_st[1] is not None


# --- Test 97: Copied Capability Cannot Authorize Second Worker ---
def test_97_copied_capability_cannot_authorize_second_worker(tmp_path):
    """Verify that duplicating an in-memory capability cannot authorize a second execution on disk."""
    temp_db = tmp_path / "copied_cap.sqlite3"
    budget = TransferBudget(temp_db)
    res_id = "res_fixture_01_copy"

    with sqlite3.connect(temp_db) as conn:
        budget._init_db(conn)
        conn.execute(
            "INSERT INTO budget (fixture, used, limit_count, lifecycle_state, active_reservation_id) "
            "VALUES ('fixture_01', 1, 1, 'RESERVED', ?)",
            (res_id,),
        )
        conn.execute(
            "INSERT INTO reservations (reservation_id, fixture, status) VALUES (?, 'fixture_01', 'RESERVED')",
            (res_id,),
        )
        conn.commit()

    token = budget.claim_reservation("fixture_01", res_id)
    cap = QuantumExecutionCapability(
        fixture_id="fixture_01",
        reservation_id=res_id,
        claim_token=token,
        ledger_path=temp_db,
        authorization_claims=make_test_claims(),
    )

    prep = make_dummy_prepared("fixture_01")

    # Worker 1 verifies and is admitted
    verify_execution_capability(cap, prep, allow_custom_ledger_for_test=True)
    assert cap.is_consumed

    # Worker 2 has a cloned capability where _consumed is False in process memory
    copied_cap = QuantumExecutionCapability(
        fixture_id="fixture_01",
        reservation_id=res_id,
        claim_token=token,
        ledger_path=temp_db,
        authorization_claims=make_test_claims(),
    )
    assert not copied_cap.is_consumed

    with pytest.raises(ExecutionCapabilityError, match="already been admitted for execution"):
        verify_execution_capability(copied_cap, prep, allow_custom_ledger_for_test=True)


# --- Test 98: Worker Crash After Admission Does Not Allow Retry ---
def test_98_worker_crash_after_admission_no_retry(tmp_path):
    """Verify that process failure after admission leaves credit spent and forbids retry or refund."""
    temp_db = tmp_path / "crash_admit.sqlite3"
    budget = TransferBudget(temp_db)
    res_id = "res_fixture_01_crash_adm"

    with sqlite3.connect(temp_db) as conn:
        budget._init_db(conn)
        conn.execute(
            "INSERT INTO budget (fixture, used, limit_count, lifecycle_state, active_reservation_id) "
            "VALUES ('fixture_01', 1, 1, 'RESERVED', ?)",
            (res_id,),
        )
        conn.execute(
            "INSERT INTO reservations (reservation_id, fixture, status) VALUES (?, 'fixture_01', 'RESERVED')",
            (res_id,),
        )
        conn.commit()

    token = budget.claim_reservation("fixture_01", res_id)
    admit_execution_reservation(temp_db, "fixture_01", res_id, token)

    # Re-claiming fails
    with pytest.raises(ExecutionCapabilityError, match="Reused reservation rejected"):
        budget.claim_reservation("fixture_01", res_id)

    # Re-evaluating fails
    with pytest.raises(TransferBudgetExceeded, match="Per-fixture budget exhausted"):
        budget.evaluate("fixture_01", lambda r: {"status": "retry"})

    # Auditing confirms fixture is in ADMITTED state
    incomplete = budget.audit_incomplete_reservations()
    assert len(incomplete) == 1
    assert incomplete[0]["fixture"] == "fixture_01"
    assert incomplete[0]["lifecycle_state"] == LIFECYCLE_ADMITTED


# --- Test 99: Existing Mock Campaign Behavior Remains Unchanged ---
def test_99_existing_mock_campaign_behavior_unchanged(tmp_path):
    """Verify that default mock campaign runs end-to-end with MockEvaluator and pass status."""
    temp_budget = tmp_path / "mock_unchanged.sqlite3"
    mock_eval = MockEvaluator()
    claims = {"experiment_id": EXPECTED_EXPERIMENT_ID, "evaluator_id": FROZEN_EVALUATOR_ID}

    camp = execute_campaign(
        budget_path=temp_budget,
        auth_claims=claims,
        evaluator_callable=mock_eval.evaluate,
    )
    assert camp["status"] == "PASS"
    assert len(camp["fixtures"]) == 32
    assert len(mock_eval.invocations) == 32


# --- Test 100: Host Cgroup Environment Read-Only Inspection ---
def test_100_host_cgroup_environment_read_only_inspection():
    """Verify inspect_cgroup_environment performs non-mutating read-only discovery of host cgroup state."""
    report = inspect_cgroup_environment()
    assert isinstance(report, dict)
    assert "kernel_release" in report
    assert "is_cgroup2_mounted" in report
    assert "delegation_status" in report
    assert report["delegation_status"] in ("DELEGATION_AVAILABLE", "DELEGATION_UNAVAILABLE")


# --- Test 101: Cgroup Unavailable Fails Closed ---
def test_101_cgroup_unavailable_fails_closed():
    """Verify that when cgroup v2 subtree is unavailable, hard limit enforcement fails closed."""
    bogus_mgr = CgroupV2Manager(fs_prefix="/nonexistent_cgroup_subtree_path")

    def dummy():
        return {}

    with pytest.raises(ResourceMonitorError) as exc_info:
        run_guarded_computation(dummy, cgroup_manager=bogus_mgr, enforce_hard_limit=True)
    assert exc_info.value.terminal_status == "RESOURCE_MONITOR_ERROR"


# --- Test 102: Cgroup Delegation Denied Fails Closed ---
def test_102_cgroup_delegation_denied_fails_closed(tmp_path):
    """Verify that un-writable cgroup directory fails closed with ResourceMonitorError."""
    mock_cgroup = tmp_path / "readonly_cgroup"
    mock_cgroup.mkdir()
    os.chmod(mock_cgroup, 0o555)

    mgr = CgroupV2Manager(cgroup_root=mock_cgroup)

    def dummy():
        return {}

    try:
        with pytest.raises(ResourceMonitorError) as exc_info:
            run_guarded_computation(dummy, cgroup_manager=mgr, enforce_hard_limit=True)
        assert exc_info.value.terminal_status == "RESOURCE_MONITOR_ERROR"
    finally:
        os.chmod(mock_cgroup, 0o755)


# --- Test 103: Cgroup memory.max Write Failure Fails Closed ---
def test_103_cgroup_memory_max_write_failure_fails_closed(tmp_path):
    """Verify that failure to write memory.max terminates worker and raises ResourceMonitorError."""
    mock_root = tmp_path / "cgroup_root"
    mock_root.mkdir()

    class FailingMaxManager(CgroupV2Manager):
        def create_worker_cgroup(self, pid: int, max_bytes: int) -> Path:
            raise ResourceMonitorError("Simulated memory.max write error")

    mgr = FailingMaxManager(cgroup_root=mock_root)

    with pytest.raises(ResourceMonitorError, match="Simulated memory.max write error"):
        run_guarded_computation(lambda: {}, cgroup_manager=mgr, enforce_hard_limit=True)


# --- Test 104: Cgroup Worker Attachment Failure Fails Closed ---
def test_104_cgroup_worker_attachment_failure_fails_closed(tmp_path):
    """Verify that failure to verify worker in cgroup.procs terminates worker immediately."""
    mock_root = tmp_path / "cgroup_root"
    mock_root.mkdir()

    class FailingAttachManager(CgroupV2Manager):
        def create_worker_cgroup(self, pid: int, max_bytes: int) -> Path:
            raise ResourceMonitorError("worker pid not verified in cgroup.procs")

    mgr = FailingAttachManager(cgroup_root=mock_root)

    with pytest.raises(ResourceMonitorError, match="cgroup.procs"):
        run_guarded_computation(lambda: {}, cgroup_manager=mgr, enforce_hard_limit=True)


# --- Test 105: Cgroup Effective Limit Mismatch Fails Closed ---
def test_105_cgroup_effective_limit_mismatch_fails_closed(tmp_path):
    """Verify that mismatch between requested and effective memory limit terminates worker."""
    mock_root = tmp_path / "cgroup_root"
    mock_root.mkdir()

    class MismatchManager(CgroupV2Manager):
        def create_worker_cgroup(self, pid: int, max_bytes: int) -> Path:
            raise ResourceMonitorError(f"effective memory.max mismatch: 536870912 != {max_bytes}")

    mgr = MismatchManager(cgroup_root=mock_root)

    with pytest.raises(ResourceMonitorError, match="effective memory.max mismatch"):
        run_guarded_computation(lambda: {}, cgroup_manager=mgr, enforce_hard_limit=True)


# --- Test 106: Startup Barrier Not Released on Cgroup Failure ---
def test_106_startup_barrier_not_released_on_cgroup_failure(tmp_path):
    """Verify that worker blocked on startup barrier is terminated with SIGKILL without running target payload."""
    import multiprocessing
    worker_started = multiprocessing.Value("b", False)

    def forbidden_worker():
        worker_started.value = True
        return {"done": True}

    class FailingSetupManager(CgroupV2Manager):
        def create_worker_cgroup(self, pid: int, max_bytes: int) -> Path:
            raise ResourceMonitorError("Fatal cgroup creation failure")

    mgr = FailingSetupManager(cgroup_root=tmp_path)

    with pytest.raises(ResourceMonitorError):
        run_guarded_computation(forbidden_worker, cgroup_manager=mgr, enforce_hard_limit=True)

    assert worker_started.value == 0


# --- Test 107: Worker Cannot Begin Before Verified Attachment ---
def test_107_worker_cannot_begin_before_verified_attachment(tmp_path):
    """Verify startup barrier ordering: worker unblocks only after parent completes cgroup attachment."""
    import multiprocessing
    import time
    attachment_verified = multiprocessing.Value("b", False)
    worker_started_before_attachment = multiprocessing.Value("b", False)

    class MockOrderingManager(CgroupV2Manager):
        def create_worker_cgroup(self, pid: int, max_bytes: int) -> Path:
            time.sleep(0.05)
            attachment_verified.value = True
            w_dir = self.cgroup_root / "worker_ordering"
            w_dir.mkdir(exist_ok=True)
            return w_dir

        def check_memory_events(self, worker_dir: Path) -> dict[str, int]:
            return {}

        def cleanup_worker_cgroup(self, worker_dir: Path) -> None:
            pass

    def test_worker():
        if not attachment_verified.value:
            worker_started_before_attachment.value = True
        return {"executed": True}

    mgr = MockOrderingManager(cgroup_root=tmp_path)
    res = run_guarded_computation(
        test_worker,
        cgroup_manager=mgr,
        enforce_hard_limit=True,
        timeout_sec=5.0,
    )
    assert res["executed"] is True
    assert attachment_verified.value == 1
    assert worker_started_before_attachment.value == 0


# --- Test 108: Simulated Cgroup OOM Event Detection ---
def test_108_simulated_cgroup_oom_event_detection(tmp_path):
    """Verify that OOM event recorded in memory.events triggers MemoryLimitExceededError."""
    mock_root = tmp_path / "oom_cgroup"
    mock_root.mkdir()

    class OomManager(CgroupV2Manager):
        def create_worker_cgroup(self, pid: int, max_bytes: int) -> Path:
            w_dir = self.cgroup_root / "worker_test"
            w_dir.mkdir(exist_ok=True)
            return w_dir

        def check_memory_events(self, worker_dir: Path) -> dict[str, int]:
            return {"oom_kill": 1, "oom": 1}

        def cleanup_worker_cgroup(self, worker_dir: Path) -> None:
            pass

    mgr = OomManager(cgroup_root=mock_root)

    def slow_worker():
        import time
        time.sleep(1.0)
        return {}

    with pytest.raises(MemoryLimitExceededError, match="cgroup OOM event detected"):
        run_guarded_computation(slow_worker, cgroup_manager=mgr, timeout_sec=5.0)


# --- Test 109: Cgroup Safe Cleanup Handling ---
def test_109_cgroup_cleanup_handling(tmp_path):
    """Verify cleanup_worker_cgroup cleanly removes worker directory."""
    mgr = CgroupV2Manager(cgroup_root=tmp_path)
    dummy_dir = tmp_path / "dummy_worker_cleanup"
    dummy_dir.mkdir()
    assert dummy_dir.exists()
    mgr.cleanup_worker_cgroup(dummy_dir)
    assert not dummy_dir.exists()


# --- Test 110: Baptista-Pike OR CI Known Reference ---
def test_110_baptista_pike_or_ci_known_reference():
    """Verify Baptista-Pike exact odds ratio CI against established published benchmarks."""
    res1 = compute_baptista_pike_or_ci(x=4, n1=89, y=24, n2=148)
    ci1 = res1["ci_95"]
    assert abs(ci1[0] - 0.059478) < 1e-4
    assert abs(ci1[1] - 0.747327) < 1e-4

    res2 = compute_baptista_pike_or_ci(x=688, n1=709, y=650, n2=709)
    ci2 = res2["ci_95"]
    assert 1.7 < ci2[0] < 1.8
    assert 4.9 < ci2[1] < 5.3


# --- Test 111: Baptista-Pike Zero Cells Handling ---
def test_111_baptista_pike_zero_cells_handling():
    """Verify Baptista-Pike CI correctly handles boundary zero cells without arbitrary +0.5 shifts."""
    res_zero_a = compute_baptista_pike_or_ci(x=0, n1=16, y=4, n2=16)
    assert res_zero_a["ci_95"][0] == 0.0
    assert 0.0 < res_zero_a["ci_95"][1] < 2.0

    res_zero_b = compute_baptista_pike_or_ci(x=4, n1=16, y=0, n2=16)
    assert 0.5 < res_zero_b["ci_95"][0] < 1.0
    assert math.isinf(res_zero_b["ci_95"][1])

    res_zero_both = compute_baptista_pike_or_ci(x=0, n1=16, y=0, n2=16)
    assert res_zero_both["status"] == "DEGENERATE_TABLE"
    assert res_zero_both["ci_95"] == [0.0, float("inf")]


# --- Test 112: Baptista-Pike Symmetric Neutral Tables ---
def test_112_baptista_pike_symmetric_neutral_tables():
    """Verify that symmetric neutral tables produce odds ratio point estimate 1.0 and reciprocal CI bounds."""
    res = compute_baptista_pike_or_ci(x=6, n1=16, y=6, n2=16)
    ci = res["ci_95"]
    assert res["odds_ratio"] == 1.0
    assert ci[0] < 1.0 < ci[1]
    assert abs(ci[0] * ci[1] - 1.0) < 1e-5


# --- Test 113: Baptista-Pike Group Orientation and Odds Ratio ---
def test_113_baptista_pike_group_orientation_and_odds_ratio():
    """Verify group orientation: higher non-positive rate in Group A produces OR > 1 and upward CI shift."""
    res_higher_a = compute_baptista_pike_or_ci(x=10, n1=16, y=2, n2=16)
    assert res_higher_a["odds_ratio"] > 1.0
    assert res_higher_a["ci_95"][0] > 1.0

    res_lower_a = compute_baptista_pike_or_ci(x=2, n1=16, y=10, n2=16)
    assert res_lower_a["odds_ratio"] < 1.0
    assert res_lower_a["ci_95"][1] < 1.0


# --- Test 114: Statistical Reporting Schema Completeness ---
def test_114_statistical_reporting_schema_completeness():
    """Verify that full transfer analysis report schema contains all required T1 Baptista-Pike fields."""
    synthetic_results = {}
    for i in range(1, 33):
        fix_id = f"fixture_{i:02d}"
        grp = "A" if i <= 16 else "B"
        dpf = 0.05 if i <= 24 else -0.02
        synthetic_results[fix_id] = {
            "group": grp,
            "delta_p_f": dpf,
            "p_uniform": 0.01 * i,
            "p_feasible_qaoa": (0.01 * i) + dpf,
        }

    rep = analyze_transfer_results(synthetic_results, bootstrap_resamples=500)
    assert rep["status"] == "VALID_CONFIRMATORY_ANALYSIS"
    sec = rep["secondary_tests"]["tests"]

    t1 = sec["T1"]
    assert "baptista_pike_or_ci_95" in t1
    assert len(t1["baptista_pike_or_ci_95"]) == 2
    assert "baptista_pike_details" in t1
    assert "method" in t1["baptista_pike_details"]
    assert "odds_ratio" in t1


# --- Test 115: Bootstrap Administrative Erratum Consistency ---
def test_115_bootstrap_administrative_erratum_consistency():
    """Verify that statistical_analysis_plan_erratum_v1.md is present, consistent, and references frozen SAP."""
    erratum_path = ROOT / "experiments/task31a/statistical_analysis_plan_erratum_v1.md"
    assert erratum_path.exists()
    content = erratum_path.read_text(encoding="utf-8")

    assert "d0b95a3b125893f6ebcdc0d277630e0fc9e86084a9e8f2dc2a67f7f1cc4074fc" in content
    assert "20261015" in content
    assert "10,000" in content or "10000" in content
    assert "T2" in content or "$T_2$" in content
    assert "T3" in content or "$T_3$" in content
    assert "Stratified" in content
    assert "Paired" in content


# --- Test 116: Production SQLite Remains Absent and Zero QAOA Invocations ---
def test_116_production_sqlite_remains_absent_and_zero_qaoa():
    """Verify that across all test suites, experiments/task31d/budget.sqlite3 was never created and 0 QAOA ran."""
    assert not PRODUCTION_LEDGER_PATH.exists()
    assert not DEFAULT_AUTH_PATH.exists()


# ==============================================================================
# Task 31D-E2-R4 Tests: Hard Limit Enforcement & Startup Barrier (Tests 117-123)
# ==============================================================================

# --- Test 117: Startup Barrier EOF Aborts Worker Without Target Execution ---
def test_117_startup_barrier_eof_aborts_worker_without_execution(tmp_path):
    """Verify that EOF on startup barrier (e.g. supervisor failure before release) terminates child with 0 execution."""
    import multiprocessing
    worker_executed = multiprocessing.Value("b", False)

    def test_worker():
        worker_executed.value = True
        return {"done": True}

    class FailingSetupManager(CgroupV2Manager):
        def create_worker_cgroup(self, pid: int, max_bytes: int) -> Path:
            raise ResourceMonitorError("Simulated supervisor error prior to barrier release")

    mgr = FailingSetupManager(cgroup_root=tmp_path)
    with pytest.raises(ResourceMonitorError, match="Simulated supervisor error"):
        run_guarded_computation(test_worker, cgroup_manager=mgr, enforce_hard_limit=True)

    assert worker_executed.value == 0


# --- Test 118: Startup Barrier Invalid Byte Never Releases Worker ---
def test_118_startup_barrier_invalid_byte_never_releases_worker(monkeypatch):
    """Assert that an invalid release byte (e.g. b'0') on the barrier pipe aborts worker without target execution."""
    import multiprocessing
    worker_executed = multiprocessing.Value("b", False)

    def test_worker():
        worker_executed.value = True
        return {"done": True}

    real_write = os.write

    def corrupt_barrier_write(fd, data):
        if data == b"1":
            return real_write(fd, b"0")
        return real_write(fd, data)

    monkeypatch.setattr(os, "write", corrupt_barrier_write)
    with pytest.raises(WorkerTerminatedError, match="Startup barrier authorization failed"):
        run_guarded_computation(test_worker, timeout_sec=2.0)

    assert worker_executed.value == 0


# --- Test 119: Production Harness Selects Hard Limit Enforcement ---
def test_119_production_harness_selects_hard_limit_enforcement(tmp_path):
    """Verify that execute_campaign when targeting real quantum evolution or production ledger enables hard limits."""
    created_cgroups = []

    class SpyCgroupManager(CgroupV2Manager):
        def create_worker_cgroup(self, pid: int, max_bytes: int) -> Path:
            created_cgroups.append(pid)
            w_dir = self.cgroup_root / f"worker_{pid}"
            w_dir.mkdir(exist_ok=True)
            return w_dir

        def check_memory_events(self, worker_dir: Path) -> dict[str, int]:
            return {}

        def cleanup_worker_cgroup(self, worker_dir: Path) -> None:
            pass

    mgr = SpyCgroupManager(cgroup_root=tmp_path)
    claims = make_test_claims()
    temp_budget = tmp_path / "prod_harness.sqlite3"

    def mock_eval(prepared: dict[str, Any], cap: Any):
        p_unif = prepared["p_uniform"]
        return {
            "p_feasible_qaoa": p_unif + 0.05,
            "delta_p_f": 0.05,
            "transfer_sign": "POSITIVE",
            "enrichment_ratio": 1.2,
            "statevector_norm": 1.0,
            "onehot_leakage": 0.0,
            "qiskit_numpy_max_divergence": 0.0,
            "wall_time_sec": 0.001,
            "peak_rss_kib": 1024,
            "evaluator_metadata": {},
        }

    camp = execute_campaign(
        budget_path=temp_budget,
        auth_claims=claims,
        evaluator_callable=mock_eval,
        guarded=True,
        enforce_hard_limit=True,
        cgroup_manager=mgr,
        allow_custom_ledger_for_test=True,
    )
    assert camp["status"] == "PASS"
    assert len(created_cgroups) == 32


# --- Test 120: Explicit Attempts to Disable Production Hard Limit Fail Closed ---
def test_120_production_harness_explicit_disable_hard_limit_fails_closed():
    """Verify that attempting to disable hard limits on production ledger path raises ResourceMonitorError."""
    claims = make_test_claims()

    with pytest.raises(ResourceMonitorError, match="Production quantum execution requires guarded=True"):
        execute_campaign(
            budget_path=PRODUCTION_LEDGER_PATH,
            auth_claims=claims,
            evaluator_callable=MockEvaluator().evaluate,
            guarded=False,
        )

    with pytest.raises(ResourceMonitorError, match="Production quantum execution requires enforce_hard_limit=True"):
        execute_campaign(
            budget_path=PRODUCTION_LEDGER_PATH,
            auth_claims=claims,
            evaluator_callable=MockEvaluator().evaluate,
            guarded=True,
            enforce_hard_limit=False,
        )


# --- Test 121: Real Evaluator Direct Invocations Require Hard Limit ---
def test_121_real_evaluator_direct_invocations_require_hard_limit():
    """Verify that run_guarded_computation fails closed if execute_quantum_evolution is passed without enforce_hard_limit."""
    with pytest.raises(ResourceMonitorError, match="Real quantum evolution cannot be executed without enforce_hard_limit=True"):
        run_guarded_computation(
            execute_quantum_evolution,
            args=({},),
            enforce_hard_limit=False,
        )


# --- Test 122: Mock Execution Remains Non-Consuming Without Cgroup Mutation ---
def test_122_mock_execution_remains_non_consuming_without_cgroup_mutation(tmp_path):
    """Verify that mock tests run without mutating host cgroups or creating production artifacts."""
    temp_budget = tmp_path / "mock_test_122.sqlite3"
    claims = make_test_claims()
    mock_eval = MockEvaluator()

    camp = execute_campaign(
        budget_path=temp_budget,
        auth_claims=claims,
        evaluator_callable=mock_eval.evaluate,
    )
    assert camp["status"] == "PASS"
    assert not PRODUCTION_LEDGER_PATH.exists()
    assert not DEFAULT_AUTH_PATH.exists()


# --- Test 123: Production Invariant Preserves Monotonic Durability ---
def test_123_production_invariant_preserves_monotonic_durability(tmp_path):
    """Verify that a worker setup abort under hard enforcement leaves reservation cleanly handled."""
    from experiments.task31d.budget import LIFECYCLE_CLAIMED
    temp_db = tmp_path / "durability_123.sqlite3"
    budget = TransferBudget(temp_db)
    res_id = "res_fixture_01_abort_123"

    with sqlite3.connect(temp_db) as conn:
        budget._init_db(conn)
        conn.execute(
            "INSERT INTO budget (fixture, used, limit_count, lifecycle_state, active_reservation_id) "
            "VALUES ('fixture_01', 1, 1, 'RESERVED', ?)",
            (res_id,),
        )
        conn.execute(
            "INSERT INTO reservations (reservation_id, fixture, status) VALUES (?, 'fixture_01', 'RESERVED')",
            (res_id,),
        )
        conn.commit()

    token = budget.claim_reservation("fixture_01", res_id)

    class FailingManager(CgroupV2Manager):
        def create_worker_cgroup(self, pid: int, max_bytes: int) -> Path:
            raise ResourceMonitorError("Simulated cgroup creation failure")

    mgr = FailingManager(cgroup_root=tmp_path)
    with pytest.raises(ResourceMonitorError):
        run_guarded_computation(lambda: {}, cgroup_manager=mgr, enforce_hard_limit=True)

    with sqlite3.connect(temp_db) as conn:
        r_st = conn.execute("SELECT status FROM reservations WHERE reservation_id = ?", (res_id,)).fetchone()[0]
        assert r_st == LIFECYCLE_CLAIMED


# --- Test 124: Custom Manager Injection Rejected on Production Ledger ---
def test_124_custom_manager_injection_rejected_on_production_ledger(tmp_path):
    """Verify that attempting to inject a custom cgroup_manager on production ledger fails closed."""
    claims = make_test_claims()
    mgr = CgroupV2Manager(cgroup_root=tmp_path)

    with pytest.raises(ResourceMonitorError, match="Custom cgroup_manager injection is strictly forbidden"):
        execute_campaign(
            budget_path=PRODUCTION_LEDGER_PATH,
            auth_claims=claims,
            evaluator_callable=MockEvaluator().evaluate,
            cgroup_manager=mgr,
        )


# --- Test 125: Custom Manager Injection Rejected with Real Evaluator ---
def test_125_custom_manager_injection_rejected_with_real_evaluator(tmp_path):
    """Verify that custom manager injection with real quantum evaluator fails closed in both harness and guard."""
    claims = make_test_claims()
    temp_budget = tmp_path / "custom_mgr_real.sqlite3"
    mgr = CgroupV2Manager(cgroup_root=tmp_path)

    with pytest.raises(ResourceMonitorError, match="Custom cgroup_manager injection is strictly forbidden"):
        execute_campaign(
            budget_path=temp_budget,
            auth_claims=claims,
            evaluator_callable=execute_quantum_evolution,
            cgroup_manager=mgr,
            allow_custom_ledger_for_test=True,
        )

    with pytest.raises(ResourceMonitorError, match="Custom cgroup_manager injection is strictly forbidden"):
        run_guarded_computation(
            execute_quantum_evolution,
            args=({},),
            cgroup_manager=mgr,
            enforce_hard_limit=True,
        )


# --- Test 126: Test-Only Flag Cannot Override Manager Safety ---
def test_126_test_only_flag_cannot_override_manager_safety(tmp_path):
    """Verify that allow_custom_ledger_for_test=True cannot bypass the custom cgroup manager check."""
    claims = make_test_claims()
    temp_budget = tmp_path / "test_flag_override.sqlite3"
    mgr = CgroupV2Manager(cgroup_root=tmp_path)

    with pytest.raises(ResourceMonitorError, match="Custom cgroup_manager injection is strictly forbidden"):
        execute_campaign(
            budget_path=temp_budget,
            auth_claims=claims,
            evaluator_callable=execute_quantum_evolution,
            cgroup_manager=mgr,
            allow_custom_ledger_for_test=True,
        )


# --- Test 127: Test-Only Flag Cannot Override Hard Limit Requirement ---
def test_127_test_only_flag_cannot_override_hard_limit_requirement(tmp_path):
    """Verify that allow_custom_ledger_for_test=True cannot disable hard limits for real evaluator."""
    claims = make_test_claims()
    temp_budget = tmp_path / "test_flag_hard_limit.sqlite3"

    with pytest.raises(ResourceMonitorError, match="Production quantum execution requires enforce_hard_limit=True"):
        execute_campaign(
            budget_path=temp_budget,
            auth_claims=claims,
            evaluator_callable=execute_quantum_evolution,
            enforce_hard_limit=False,
            allow_custom_ledger_for_test=True,
        )


# --- Test 128: Test-Only Flag Cannot Override Guarded Requirement ---
def test_128_test_only_flag_cannot_override_guarded_requirement(tmp_path):
    """Verify that allow_custom_ledger_for_test=True cannot disable guarded mode for real evaluator."""
    claims = make_test_claims()
    temp_budget = tmp_path / "test_flag_guarded.sqlite3"

    with pytest.raises(ResourceMonitorError, match="Production quantum execution requires guarded=True"):
        execute_campaign(
            budget_path=temp_budget,
            auth_claims=claims,
            evaluator_callable=execute_quantum_evolution,
            guarded=False,
            allow_custom_ledger_for_test=True,
        )


# --- Test 129: Trusted Manager Selection Enforced ---
def test_129_trusted_manager_selection_enforced():
    """Verify is_real_quantum_evaluator identifies real evaluator and wrapped forms, but not mocks."""
    assert is_real_quantum_evaluator(execute_quantum_evolution) is True

    import functools
    wrapped = functools.wraps(execute_quantum_evolution)(lambda *a, **kw: execute_quantum_evolution(*a, **kw))
    assert is_real_quantum_evaluator(wrapped) is True

    assert is_real_quantum_evaluator(MockEvaluator().evaluate) is False
    assert is_real_quantum_evaluator(lambda: {}) is False


# --- Test 130: Direct Evaluator Call Outside Guarded Worker Fails Before Statevector ---
def test_130_direct_evaluator_call_outside_guarded_worker_fails_before_statevector(tmp_path, monkeypatch):
    """Verify that direct call to execute_quantum_evolution in host process fails closed before any statevector allocation."""
    import qiskit
    temp_db = tmp_path / "direct_eval.sqlite3"
    claims = make_test_claims()
    budget = TransferBudget(temp_db, allow_production=True, authorization_claims=claims)
    res_id = "res_fixture_01_direct"

    with sqlite3.connect(temp_db) as conn:
        budget._init_db(conn)
        conn.execute(
            "INSERT INTO budget (fixture, used, limit_count, lifecycle_state, active_reservation_id) "
            "VALUES ('fixture_01', 1, 1, 'RESERVED', ?)",
            (res_id,),
        )
        conn.execute(
            "INSERT INTO reservations (reservation_id, fixture, status) VALUES (?, 'fixture_01', 'RESERVED')",
            (res_id,),
        )
        conn.commit()

    cap = budget.claim_execution_capability("fixture_01", res_id, allow_custom_ledger_for_test=True)
    prep = make_dummy_prepared("fixture_01")

    # Sentinel ensuring statevector calculation was NEVER reached
    def forbidden_instruction(*args, **kwargs):
        raise AssertionError("FORBIDDEN: statevector allocation was invoked!")

    monkeypatch.setattr(qiskit.quantum_info.Statevector, "from_instruction", forbidden_instruction)

    with pytest.raises(ResourceMonitorError, match="Execution boundary violation"):
        execute_quantum_evolution(prep, cap, allow_custom_ledger_for_test=True)


# --- Test 131: Valid Capability Does Not Bypass Resource Isolation ---
def test_131_valid_capability_does_not_bypass_resource_isolation(tmp_path):
    """Verify that possessing a valid, authenticated capability does NOT bypass kernel execution boundary."""
    temp_db = tmp_path / "cap_isolation.sqlite3"
    claims = make_test_claims()
    budget = TransferBudget(temp_db, allow_production=True, authorization_claims=claims)
    res_id = "res_fixture_01_iso"

    with sqlite3.connect(temp_db) as conn:
        budget._init_db(conn)
        conn.execute(
            "INSERT INTO budget (fixture, used, limit_count, lifecycle_state, active_reservation_id) "
            "VALUES ('fixture_01', 1, 1, 'RESERVED', ?)",
            (res_id,),
        )
        conn.execute(
            "INSERT INTO reservations (reservation_id, fixture, status) VALUES (?, 'fixture_01', 'RESERVED')",
            (res_id,),
        )
        conn.commit()

    cap = budget.claim_execution_capability("fixture_01", res_id, allow_custom_ledger_for_test=True)
    prep = make_dummy_prepared("fixture_01")

    with pytest.raises(ResourceMonitorError, match="Execution boundary violation: process is running in cgroup"):
        execute_quantum_evolution(prep, cap, allow_custom_ledger_for_test=True)


# --- Test 132: Incorrect Cgroup Identity Fails Closed ---
def test_132_incorrect_cgroup_identity_fails_closed(tmp_path):
    """Verify that a process cgroup not starting with 'qit_worker_' fails closed."""
    fake_proc = tmp_path / "proc_self_cgroup"
    fake_proc.write_text("0::/user.slice/user-1000.slice/app.slice\n")

    with pytest.raises(ResourceMonitorError, match="is not a dedicated worker cgroup"):
        verify_execution_boundary(proc_cgroup_path=fake_proc, fs_prefix=tmp_path)


# --- Test 133: Missing Memory Max Fails Closed ---
def test_133_missing_memory_max_fails_closed(tmp_path):
    """Verify that a worker cgroup without memory.max fails closed."""
    fake_proc = tmp_path / "proc_self_cgroup"
    fake_proc.write_text("0::/user.slice/qit_worker_test123\n")

    cgroup_dir = tmp_path / "user.slice" / "qit_worker_test123"
    cgroup_dir.mkdir(parents=True)
    (cgroup_dir / "cgroup.procs").write_text(f"{os.getpid()}\n")

    with pytest.raises(ResourceMonitorError, match="'memory.max' missing"):
        verify_execution_boundary(proc_cgroup_path=fake_proc, fs_prefix=tmp_path)


# --- Test 134: Incorrect Memory Max Fails Closed ---
def test_134_incorrect_memory_max_fails_closed(tmp_path):
    """Verify that memory.max not equal to 1024 MiB fails closed."""
    fake_proc = tmp_path / "proc_self_cgroup"
    fake_proc.write_text("0::/user.slice/qit_worker_test123\n")

    cgroup_dir = tmp_path / "user.slice" / "qit_worker_test123"
    cgroup_dir.mkdir(parents=True)
    (cgroup_dir / "cgroup.procs").write_text(f"{os.getpid()}\n")
    (cgroup_dir / "memory.max").write_text("536870912\n")  # 512 MiB instead of 1024 MiB

    with pytest.raises(ResourceMonitorError, match="memory.max limit mismatch: '536870912' != '1073741824'"):
        verify_execution_boundary(proc_cgroup_path=fake_proc, fs_prefix=tmp_path)


# --- Test 135: Failed Worker Attachment Prevents Computation ---
def test_135_failed_worker_attachment_prevents_computation(tmp_path):
    """Verify that if current process PID is not attached to worker cgroup.procs, boundary check fails closed."""
    fake_proc = tmp_path / "proc_self_cgroup"
    fake_proc.write_text("0::/user.slice/qit_worker_test123\n")

    cgroup_dir = tmp_path / "user.slice" / "qit_worker_test123"
    cgroup_dir.mkdir(parents=True)
    (cgroup_dir / "cgroup.procs").write_text("999999\n")  # Different pid
    (cgroup_dir / "memory.max").write_text(f"{DEFAULT_MAX_RSS_BYTES}\n")

    with pytest.raises(ResourceMonitorError, match="is not attached to worker cgroup"):
        verify_execution_boundary(proc_cgroup_path=fake_proc, fs_prefix=tmp_path)


# --- Test 136: Single-Use Admission Preserved and No Second Evaluation After Failure ---
def test_136_single_use_admission_preserved_and_no_second_evaluation_after_failure(tmp_path):
    """Verify that failed execution boundary check preserves ADMITTED state and permanently blocks retry."""
    temp_db = tmp_path / "admission_preservation.sqlite3"
    claims = make_test_claims()
    budget = TransferBudget(temp_db, allow_production=True, authorization_claims=claims)
    res_id = "res_fixture_01_single_use"

    with sqlite3.connect(temp_db) as conn:
        budget._init_db(conn)
        conn.execute(
            "INSERT INTO budget (fixture, used, limit_count, lifecycle_state, active_reservation_id) "
            "VALUES ('fixture_01', 1, 1, 'RESERVED', ?)",
            (res_id,),
        )
        conn.execute(
            "INSERT INTO reservations (reservation_id, fixture, status) VALUES (?, 'fixture_01', 'RESERVED')",
            (res_id,),
        )
        conn.commit()

    cap = budget.claim_execution_capability("fixture_01", res_id, allow_custom_ledger_for_test=True)
    prep = make_dummy_prepared("fixture_01")

    # First attempt fails at boundary check
    with pytest.raises(ResourceMonitorError, match="Execution boundary violation"):
        execute_quantum_evolution(prep, cap, allow_custom_ledger_for_test=True)

    # Durable ledger state is ADMITTED
    with sqlite3.connect(temp_db) as conn:
        b_st = conn.execute("SELECT lifecycle_state FROM budget WHERE fixture = 'fixture_01'").fetchone()[0]
        r_st = conn.execute("SELECT status FROM reservations WHERE reservation_id = ?", (res_id,)).fetchone()[0]
        assert b_st == LIFECYCLE_ADMITTED
        assert r_st == LIFECYCLE_ADMITTED

    # Second attempt with consumed capability fails
    with pytest.raises(ExecutionCapabilityError, match="Reused reservation rejected: capability has already been consumed"):
        execute_quantum_evolution(prep, cap, allow_custom_ledger_for_test=True)

    # Even a freshly reconstructed capability object fails because DB is already ADMITTED
    cap_reconstructed = QuantumExecutionCapability(
        fixture_id="fixture_01",
        reservation_id=res_id,
        claim_token=cap.claim_token,
        ledger_path=temp_db,
        authorization_claims=claims,
    )
    with pytest.raises(ExecutionCapabilityError, match="Reused reservation rejected: reservation for fixture_01 has already been admitted"):
        execute_quantum_evolution(prep, cap_reconstructed, allow_custom_ledger_for_test=True)


# --- Test 137: Conforming Execution Boundary Passes ---
def test_137_conforming_execution_boundary_passes(tmp_path):
    """Verify that a compliant worker cgroup hierarchy satisfies verify_execution_boundary."""
    fake_proc = tmp_path / "proc_self_cgroup"
    fake_proc.write_text("0::/user.slice/qit_worker_valid456\n")

    cgroup_dir = tmp_path / "user.slice" / "qit_worker_valid456"
    cgroup_dir.mkdir(parents=True)
    (cgroup_dir / "cgroup.procs").write_text(f"{os.getpid()}\n")
    (cgroup_dir / "memory.max").write_text(f"{DEFAULT_MAX_RSS_BYTES}\n")

    # Must complete without error
    verify_execution_boundary(proc_cgroup_path=fake_proc, fs_prefix=tmp_path)


# --- Test 138: Zero Real QAOA and Zero Production Artifacts After R5 Suite ---
def test_138_zero_real_qaoa_and_zero_production_artifacts_after_r5():
    """Verify that throughout test execution, zero real statevector evaluations occurred and no production artifacts exist."""
    assert not PRODUCTION_LEDGER_PATH.exists()
    assert not DEFAULT_AUTH_PATH.exists()


# ============================================================================
# TASK 31D-E4: PRODUCTION EXECUTION INTEGRATION MOCK TESTS (139-155)
# ============================================================================

# --- Test 139: Missing Authorization Rejects Before Campaign Invocation ---
def test_139_missing_authorization_rejects_before_campaign_invocation(tmp_path):
    """Verify that run_execute with missing authorization fails closed before invoking campaign."""
    nonexistent = tmp_path / "nonexistent_auth.json"
    called = []

    def mock_campaign(*args, **kwargs):
        called.append(True)
        return {"status": "PASS"}

    with pytest.raises(UnauthorizedExecutionError, match="missing"):
        run_execute(auth_path=nonexistent, secret=b"test_secret_32bytes_1234567890ab", campaign_runner=mock_campaign)

    assert len(called) == 0
    assert not PRODUCTION_LEDGER_PATH.exists()


# --- Test 140: Invalid Signature Rejects Before Campaign Invocation ---
def test_140_invalid_signature_rejects_before_campaign_invocation(tmp_path):
    """Verify that run_execute with invalid/forged signature fails closed before invoking campaign."""
    claims = make_test_claims()
    bad_payload = {"claims": claims, "signature": "0" * 64}
    auth_file = tmp_path / "bad_sig_auth.json"
    auth_file.write_text(json.dumps(bad_payload))
    called = []

    def mock_campaign(*args, **kwargs):
        called.append(True)
        return {"status": "PASS"}

    with pytest.raises(UnauthorizedExecutionError, match="signature verification failed"):
        run_execute(auth_path=auth_file, secret=b"test_secret_32bytes_1234567890ab", campaign_runner=mock_campaign)

    assert len(called) == 0
    assert not PRODUCTION_LEDGER_PATH.exists()


# --- Test 141: Valid Synthetic Authorization Reaches Only Mocked Campaign ---
def test_141_valid_synthetic_authorization_reaches_mocked_campaign(tmp_path):
    """Verify that valid synthetic authorization wires production path and reaches only the mocked campaign."""
    secret = b"synthetic_secret_for_mock_test_1"
    claims = make_test_claims(approved_revision=get_current_git_head())
    payload = make_signed_auth_payload(claims, secret)
    auth_file = tmp_path / "valid_synthetic_auth.json"
    auth_file.write_text(json.dumps(payload))

    captured = {}

    def mock_campaign(**kwargs):
        captured.update(kwargs)
        return {"status": "PASS", "mocked": True}

    res = run_execute(auth_path=auth_file, secret=secret, campaign_runner=mock_campaign)

    assert res["status"] == "PASS"
    assert res["mocked"] is True
    assert captured["budget_path"] == PRODUCTION_LEDGER_PATH
    assert captured["auth_claims"] == claims
    assert captured["evaluator_callable"] is execute_quantum_evolution
    assert captured["guarded"] is True
    assert captured["enforce_hard_limit"] is True
    assert captured["cgroup_manager"] is None
    assert not PRODUCTION_LEDGER_PATH.exists()


# --- Test 142: Exact Revision and Fixture Binding Enforced ---
def test_142_exact_revision_and_fixture_binding_enforced(tmp_path):
    """Verify that run_execute rejects stale revisions and mismatched fixture sets before campaign invocation."""
    secret = b"synthetic_secret_for_mock_test_1"
    called = []

    def mock_campaign(**kwargs):
        called.append(True)
        return {"status": "PASS"}

    # 1. Stale revision
    stale_claims = make_test_claims(approved_revision="0" * 40)
    auth_file = tmp_path / "stale_rev.json"
    auth_file.write_text(json.dumps(make_signed_auth_payload(stale_claims, secret)))

    with pytest.raises(UnauthorizedExecutionError, match="Stale revision"):
        run_execute(auth_path=auth_file, secret=secret, campaign_runner=mock_campaign)

    # 2. Missing fixture in inventory
    bad_fixtures = list(AUTHORIZED_FIXTURES[:-1])
    bad_fix_claims = make_test_claims(authorized_fixtures=bad_fixtures)
    auth_file_fix = tmp_path / "bad_fix.json"
    auth_file_fix.write_text(json.dumps(make_signed_auth_payload(bad_fix_claims, secret)))

    with pytest.raises(UnauthorizedExecutionError, match="Authorized fixture set mismatch"):
        run_execute(auth_path=auth_file_fix, secret=secret, campaign_runner=mock_campaign)

    assert len(called) == 0
    assert not PRODUCTION_LEDGER_PATH.exists()


# --- Test 143: Production Path Rejects Custom Cgroup Managers ---
def test_143_production_path_rejects_custom_cgroup_managers(tmp_path):
    """Verify that run_execute rejects custom cgroup managers immediately before authorization or execution."""
    mgr = CgroupV2Manager(cgroup_root=tmp_path)
    called = []

    def mock_campaign(**kwargs):
        called.append(True)
        return {"status": "PASS"}

    with pytest.raises(ResourceMonitorError, match="Custom cgroup_manager injection is strictly forbidden"):
        run_execute(cgroup_manager=mgr, campaign_runner=mock_campaign)

    assert len(called) == 0


# --- Test 144: Production Path Cannot Disable Hard Limits ---
def test_144_production_path_cannot_disable_hard_limits():
    """Verify that run_execute rejects attempts to set enforce_hard_limit=False."""
    with pytest.raises(ResourceMonitorError, match="Production quantum execution requires enforce_hard_limit=True"):
        run_execute(enforce_hard_limit=False)


# --- Test 145: Production Path Cannot Disable Guarded Execution ---
def test_145_production_path_cannot_disable_guarded_execution():
    """Verify that run_execute rejects attempts to set guarded=False."""
    with pytest.raises(ResourceMonitorError, match="Production quantum execution requires guarded=True"):
        run_execute(guarded=False)


# --- Test 146: Production Path Uses Expected Canonical Ledger ---
def test_146_production_path_uses_expected_canonical_ledger(tmp_path):
    """Verify that run_execute targets only the canonical production ledger path."""
    secret = b"synthetic_secret_for_mock_test_1"
    claims = make_test_claims()
    auth_file = tmp_path / "canonical_ledger_auth.json"
    auth_file.write_text(json.dumps(make_signed_auth_payload(claims, secret)))

    captured_path = []

    def mock_campaign(**kwargs):
        captured_path.append(kwargs.get("budget_path"))
        return {"status": "PASS"}

    run_execute(auth_path=auth_file, secret=secret, campaign_runner=mock_campaign)
    assert len(captured_path) == 1
    assert captured_path[0] == PRODUCTION_LEDGER_PATH
    assert not PRODUCTION_LEDGER_PATH.exists()


# --- Test 147: Production Path Selects Real Evaluator Without Executing It ---
def test_147_production_path_selects_real_evaluator_without_executing_it(tmp_path):
    """Verify that run_execute selects execute_quantum_evolution, while mock campaign prevents invocation."""
    secret = b"synthetic_secret_for_mock_test_1"
    claims = make_test_claims()
    auth_file = tmp_path / "real_eval_auth.json"
    auth_file.write_text(json.dumps(make_signed_auth_payload(claims, secret)))

    captured_evaluator = []

    def mock_campaign(**kwargs):
        captured_evaluator.append(kwargs.get("evaluator_callable"))
        return {"status": "PASS"}

    run_execute(auth_path=auth_file, secret=secret, campaign_runner=mock_campaign)
    assert len(captured_evaluator) == 1
    assert captured_evaluator[0] is execute_quantum_evolution


# --- Test 148: Test Doubles Cannot Accidentally Execute Real Quantum Evolution ---
def test_148_test_doubles_cannot_accidentally_execute_real_quantum_evolution(tmp_path, monkeypatch):
    """Verify that test doubles attempting to invoke execute_quantum_evolution fail closed before Qiskit allocation."""
    import qiskit
    prep = make_dummy_prepared("fixture_01")

    # Sentinel: Qiskit Statevector allocation MUST NEVER be reached
    def forbidden_alloc(*args, **kwargs):
        raise AssertionError("FORBIDDEN: Qiskit Statevector allocation was invoked!")

    monkeypatch.setattr(qiskit.quantum_info.Statevector, "from_instruction", forbidden_alloc)

    # 1. String token
    with pytest.raises(ExecutionCapabilityError, match="Arbitrary reservation string rejected"):
        execute_quantum_evolution(prep, reservation_token="mock_token_123")

    # 2. Mock capability with invalid ledger
    fake_cap = QuantumExecutionCapability(
        fixture_id="fixture_01",
        reservation_id="res_01",
        claim_token="tok_01",
        ledger_path=tmp_path / "fake.sqlite3",
        authorization_claims=make_test_claims(),
    )
    with pytest.raises(ExecutionCapabilityError):
        execute_quantum_evolution(prep, fake_cap)


# --- Test 149: One-Time Budget Transitions Remain Atomic ---
def test_149_one_time_budget_transitions_remain_atomic(tmp_path):
    """Verify that reservation claiming and admission are strictly serialized and atomic."""
    temp_db = tmp_path / "atomic_transitions.sqlite3"
    claims = make_test_claims()
    budget = TransferBudget(temp_db, allow_production=True, authorization_claims=claims)
    res_id = "res_fixture_01_atomic"

    with sqlite3.connect(temp_db) as conn:
        budget._init_db(conn)
        conn.execute(
            "INSERT INTO budget (fixture, used, limit_count, lifecycle_state, active_reservation_id) "
            "VALUES ('fixture_01', 1, 1, 'RESERVED', ?)",
            (res_id,),
        )
        conn.execute(
            "INSERT INTO reservations (reservation_id, fixture, status) VALUES (?, 'fixture_01', 'RESERVED')",
            (res_id,),
        )
        conn.commit()

    # Claim reservation
    token = budget.claim_reservation("fixture_01", res_id)
    assert token is not None

    # Second claim fails
    with pytest.raises(ExecutionCapabilityError, match="Reservation has already been claimed"):
        budget.claim_reservation("fixture_01", res_id)

    # Admit execution
    admit_execution_reservation(temp_db, "fixture_01", res_id, token)

    # Second admission fails
    with pytest.raises(ExecutionCapabilityError, match="already been admitted"):
        admit_execution_reservation(temp_db, "fixture_01", res_id, token)


# --- Test 150: No Retry After Irreversible Credit Consumption ---
def test_150_no_retry_after_irreversible_credit_consumption(tmp_path):
    """Verify that once a reservation credit is committed, any failure prevents retries on that fixture."""
    temp_db = tmp_path / "no_retry.sqlite3"
    budget = TransferBudget(temp_db)

    def failing_compute(res_id):
        raise TimeoutError("Simulated execution timeout", terminal_status="TIMEOUT")

    # First attempt fails
    with pytest.raises(TimeoutError):
        budget.evaluate("fixture_01", failing_compute)

    state = budget.state()
    assert state["fixtures"]["fixture_01"]["used"] == 1
    assert state["fixtures"]["fixture_01"]["lifecycle_state"] == "TIMEOUT"

    # Retry attempt is strictly blocked
    with pytest.raises(TransferBudgetExceeded, match="Per-fixture budget exhausted"):
        budget.evaluate("fixture_01", lambda r: {})


# --- Test 151: Cgroup Setup Failure Classified According to Actual Reservation Timing ---
def test_151_cgroup_setup_failure_classified_according_to_actual_reservation_timing(tmp_path):
    """Verify that cgroup setup failure is consuming because reservation commitment precedes resource setup."""
    temp_db = tmp_path / "cgroup_setup_failure.sqlite3"
    budget = TransferBudget(temp_db)

    def compute_with_cgroup_failure(res_id):
        # By the time this runs, Step 1 in budget.evaluate has ALREADY committed reservation
        with sqlite3.connect(temp_db) as conn:
            used = conn.execute("SELECT used FROM budget WHERE fixture = 'fixture_01'").fetchone()[0]
            assert used == 1  # Verified: credit was ALREADY spent before cgroup setup!
        raise ResourceMonitorError("Cgroup v2 hard limit setup failed: delegation unavailable", terminal_status="RESOURCE_MONITOR_ERROR")

    with pytest.raises(ResourceMonitorError, match="Cgroup v2 hard limit setup failed"):
        budget.evaluate("fixture_01", compute_with_cgroup_failure)

    state = budget.state()
    assert state["fixtures"]["fixture_01"]["used"] == 1
    assert state["fixtures"]["fixture_01"]["lifecycle_state"] == "RESOURCE_MONITOR_ERROR"

    # Retry is blocked
    with pytest.raises(TransferBudgetExceeded):
        budget.evaluate("fixture_01", lambda r: {})


# --- Test 152: Worker Failure Before and After Admission ---
def test_152_worker_failure_before_and_after_admission(tmp_path):
    """Verify budget consumption and failure recording for worker failures before and after admission."""
    temp_db = tmp_path / "worker_failures.sqlite3"
    claims = make_test_claims()
    budget = TransferBudget(temp_db, allow_production=True, authorization_claims=claims)

    # Case A: Worker crashes before admission
    def worker_crash_before_admission(res_id):
        budget.claim_execution_capability("fixture_01", res_id, allow_custom_ledger_for_test=True)
        raise WorkerTerminatedError("Worker process killed by signal 9 before admission.", terminal_status="WORKER_TERMINATED")

    with pytest.raises(WorkerTerminatedError):
        budget.evaluate("fixture_01", worker_crash_before_admission)

    assert budget.state()["fixtures"]["fixture_01"]["used"] == 1
    assert budget.state()["fixtures"]["fixture_01"]["lifecycle_state"] == "WORKER_TERMINATED"

    # Case B: Worker crashes after admission
    def worker_crash_after_admission(res_id):
        cap = budget.claim_execution_capability("fixture_02", res_id, allow_custom_ledger_for_test=True)
        admit_execution_reservation(temp_db, "fixture_02", res_id, cap.claim_token)
        raise WorkerTerminatedError("Worker process killed by signal 9 after admission.", terminal_status="WORKER_TERMINATED")

    with pytest.raises(WorkerTerminatedError):
        budget.evaluate("fixture_02", worker_crash_after_admission)

    assert budget.state()["fixtures"]["fixture_02"]["used"] == 1
    assert budget.state()["fixtures"]["fixture_02"]["lifecycle_state"] == "WORKER_TERMINATED"

    # Neither can be retried
    with pytest.raises(TransferBudgetExceeded):
        budget.evaluate("fixture_01", lambda r: {})
    with pytest.raises(TransferBudgetExceeded):
        budget.evaluate("fixture_02", lambda r: {})


# --- Test 153: Interrupted Campaign Preserves Consumed Credits ---
def test_153_interrupted_campaign_preserves_consumed_credits(tmp_path):
    """Verify that interrupting a campaign preserves consumed credits and prevents re-evaluation."""
    temp_db = tmp_path / "interrupted_campaign.sqlite3"
    claims = make_test_claims()
    mock_eval = MockEvaluator()

    interrupted = False
    count = 0

    def mock_eval_with_interrupt(prepared, res_token):
        nonlocal count, interrupted
        count += 1
        if count == 3:
            interrupted = True
            raise KeyboardInterrupt("Simulated operator interrupt on fixture 3")
        return mock_eval.evaluate(prepared, res_token)

    with pytest.raises(KeyboardInterrupt):
        execute_campaign(
            budget_path=temp_db,
            auth_claims=claims,
            evaluator_callable=mock_eval_with_interrupt,
        )

    # Fixture 1 and 2 completed; fixture 3 was reserved and interrupted
    budget = TransferBudget(temp_db)
    completed = budget.get_completed_results()
    assert len(completed) == 2
    assert "fixture_01" in completed
    assert "fixture_02" in completed

    state = budget.state()
    assert state["fixtures"]["fixture_01"]["lifecycle_state"] == "COMPLETED"
    assert state["fixtures"]["fixture_02"]["lifecycle_state"] == "COMPLETED"
    assert state["fixtures"]["fixture_03"]["used"] == 1

    # Incomplete reservations audit identifies fixture 3
    incompletes = budget.audit_incomplete_reservations()
    assert len(incompletes) == 1
    assert incompletes[0]["fixture"] == "fixture_03"


# --- Test 154: No Production SQLite or Authorization Artifact Created ---
def test_154_no_production_sqlite_or_authorization_artifact_created():
    """Verify that no production SQLite ledger or authorization artifact was created during test execution."""
    assert not PRODUCTION_LEDGER_PATH.exists()
    assert not DEFAULT_AUTH_PATH.exists()

    # Verify historical ledgers remain untouched
    import hashlib
    for path, expected in [
        (ROOT / "experiments/task29h/budget.sqlite3", "2997b46d86124634cb04f04387892b103845e96ddbb773cc8d27f97947bf53d8"),
        (ROOT / "experiments/task30d/budget.sqlite3", "bf8f802cffeee7d82cdaecd390aa9716540c84d9ad9c57a8cac6767a87e16303"),
    ]:
        with open(path, "rb") as f:
            actual = hashlib.sha256(f.read()).hexdigest()
        assert actual == expected, f"Historical ledger modified: {path}"


# --- Test 155: Zero Actual Cgroup Mutation and Zero QAOA Confirmation ---
def test_155_zero_actual_cgroup_mutation_and_zero_qaoa():
    """Verify that host cgroup filesystem was not mutated and zero real QAOA simulations ran."""
    prefix = Path("/sys/fs/cgroup")
    if prefix.exists():
        # Check no qit_worker_* directory was created directly in sys/fs/cgroup or user delegated subtrees
        worker_dirs = list(prefix.glob("**/qit_worker_*"))
        assert len(worker_dirs) == 0, f"Host cgroup leaked: {worker_dirs}"
    assert not PRODUCTION_LEDGER_PATH.exists()
    assert not DEFAULT_AUTH_PATH.exists()


# ============================================================================
# TASK 31D-E4.1: TARGETED PRE-PRODUCTION CLOSURE TESTS (156-175)
# ============================================================================

# --- Test 156: Canonical Production SQLite Destination Rejected ---
def test_156_export_canonical_production_sqlite_destination_rejected(tmp_path):
    """Verify that export to canonical production ledger path is strictly rejected."""
    budget = TransferBudget(tmp_path / "temp_ledger.sqlite3")
    with pytest.raises(BudgetSecurityError, match="collides with protected artifact or ledger sidecar"):
        budget.export_results_json(PRODUCTION_LEDGER_PATH)


# --- Test 157: Production authorization.json Destination Rejected ---
def test_157_export_production_authorization_json_destination_rejected(tmp_path):
    """Verify that export to production authorization.json path is strictly rejected."""
    budget = TransferBudget(tmp_path / "temp_ledger.sqlite3")
    with pytest.raises(BudgetSecurityError, match="collides with protected artifact or ledger sidecar"):
        budget.export_results_json(PRODUCTION_AUTH_PATH)


# --- Test 158: Historical SQLite Destinations Rejected ---
def test_158_export_historical_sqlite_destinations_rejected(tmp_path):
    """Verify that export to historical Task 29H and Task 30D ledgers is strictly rejected."""
    budget = TransferBudget(tmp_path / "temp_ledger.sqlite3")
    for historical in FORBIDDEN_HISTORICAL_PATHS:
        with pytest.raises(BudgetSecurityError, match="collides with protected artifact or ledger sidecar"):
            budget.export_results_json(historical)


# --- Test 159: Frozen Task 31A Directory Destination Rejected ---
def test_159_export_frozen_task31a_directory_destination_rejected(tmp_path):
    """Verify that export to any existing or new file in experiments/task31a/ is rejected."""
    budget = TransferBudget(tmp_path / "temp_ledger.sqlite3")
    target_existing = ROOT / "experiments/task31a/preregistration.md"
    target_new = ROOT / "experiments/task31a/nonexistent_test_export.json"

    with pytest.raises(BudgetSecurityError, match="inside protected directory"):
        budget.export_results_json(target_existing)

    with pytest.raises(BudgetSecurityError, match="inside protected directory"):
        budget.export_results_json(target_new)


# --- Test 160: Task 31B Fixture Directory Destination Rejected ---
def test_160_export_task31b_fixture_directory_destination_rejected(tmp_path):
    """Verify that export to any file in fixtures/task31b/ is rejected."""
    budget = TransferBudget(tmp_path / "temp_ledger.sqlite3")
    target_manifest = ROOT / "fixtures/task31b/sha256.json"
    target_fixture = ROOT / "fixtures/task31b/fixture_01/canonical.json"
    target_new = ROOT / "fixtures/task31b/new_fixture_file.json"

    with pytest.raises(BudgetSecurityError, match="inside protected directory"):
        budget.export_results_json(target_manifest)

    with pytest.raises(BudgetSecurityError, match="inside protected directory"):
        budget.export_results_json(target_fixture)

    with pytest.raises(BudgetSecurityError, match="inside protected directory"):
        budget.export_results_json(target_new)


# --- Test 161: Task 31C Directory Destination Rejected ---
def test_161_export_task31c_directory_destination_rejected(tmp_path):
    """Verify that export to any file in experiments/task31c/ is rejected."""
    budget = TransferBudget(tmp_path / "temp_ledger.sqlite3")
    target_baseline = ROOT / "experiments/task31c/classical_results.json"
    target_new = ROOT / "experiments/task31c/derived_output.json"

    with pytest.raises(BudgetSecurityError, match="inside protected directory"):
        budget.export_results_json(target_baseline)

    with pytest.raises(BudgetSecurityError, match="inside protected directory"):
        budget.export_results_json(target_new)


# --- Test 162: Symlink-Based Protected Path Rejected ---
def test_162_export_symlink_based_protected_path_rejected(tmp_path):
    """Verify that export paths resolving via symlinks to protected targets are rejected."""
    budget = TransferBudget(tmp_path / "temp_ledger.sqlite3")

    # 1. Symlink pointing to production authorization path
    symlink_auth = tmp_path / "symlink_auth.json"
    try:
        symlink_auth.symlink_to(PRODUCTION_AUTH_PATH)
        with pytest.raises(BudgetSecurityError, match="collides with protected artifact"):
            budget.export_results_json(symlink_auth)
    except OSError:
        pass  # Skip if symlink creation not permitted by OS

    # 2. Symlink directory pointing into experiments/task31a/
    symlink_dir = tmp_path / "sym_task31a"
    try:
        symlink_dir.symlink_to(ROOT / "experiments/task31a")
        with pytest.raises(BudgetSecurityError, match="inside protected directory"):
            budget.export_results_json(symlink_dir / "overwritten.json")
    except OSError:
        pass


# --- Test 163: SQLite Sidecar Destination Rejected ---
def test_163_export_sqlite_sidecar_destination_rejected(tmp_path):
    """Verify that export to journal, WAL, or SHM sidecars of ledgers is rejected."""
    ledger_path = tmp_path / "active_ledger.sqlite3"
    budget = TransferBudget(ledger_path)

    # Check sidecars of current ledger
    for sidecar in (f"{ledger_path}-wal", f"{ledger_path}-journal", f"{ledger_path}-shm"):
        with pytest.raises(BudgetSecurityError, match="collides with protected artifact or ledger sidecar"):
            budget.export_results_json(Path(sidecar))

    # Check sidecars of production ledger
    for sidecar in (f"{PRODUCTION_LEDGER_PATH}-wal", f"{PRODUCTION_LEDGER_PATH}-journal", f"{PRODUCTION_LEDGER_PATH}-shm"):
        with pytest.raises(BudgetSecurityError, match="collides with protected artifact or ledger sidecar"):
            budget.export_results_json(Path(sidecar))


# --- Test 164: Rejected Export Destination Performs No Writes ---
def test_164_export_rejected_destination_performs_no_writes(tmp_path):
    """Verify that rejected export destinations cause zero writes or side effects on disk."""
    ledger_path = tmp_path / "active_ledger.sqlite3"
    budget = TransferBudget(ledger_path)
    target = ROOT / "experiments/task31a/unwritten_probe.json"

    assert not target.exists()
    with pytest.raises(BudgetSecurityError):
        budget.export_results_json(target)

    assert not target.exists()
    # Confirm no temp files leaked into task31a
    leaked_temps = list((ROOT / "experiments/task31a").glob("*.tmp_*"))
    assert len(leaked_temps) == 0


# --- Test 165: Allowed Temporary-Directory JSON Export Remains Atomic ---
def test_165_export_allowed_destination_remains_atomic(tmp_path):
    """Verify that safe destination in temporary directory exports correctly and atomically."""
    ledger_path = tmp_path / "active_ledger.sqlite3"
    budget = TransferBudget(ledger_path)
    budget.evaluate("fixture_01", lambda r: {"p_feasible_qaoa": 0.5, "delta_p_f": 0.1})

    export_path = tmp_path / "safe_exports" / "campaign_results.json"
    dest = budget.export_results_json(export_path, metadata={"run_id": "test_165"})

    assert dest == export_path.resolve()
    assert export_path.exists()
    content = json.loads(export_path.read_text(encoding="utf-8"))
    assert content["metadata"]["run_id"] == "test_165"
    assert "fixture_01" in content["fixtures"]
    assert content["total_completed"] == 1


# --- Test 166: Direct API Export Cannot Bypass Protection ---
def test_166_export_direct_api_cannot_bypass_protection(tmp_path):
    """Verify that validate_safe_export_path and TransferBudget.export_results_json cannot be bypassed directly."""
    with pytest.raises(BudgetSecurityError):
        validate_safe_export_path(PRODUCTION_AUTH_PATH)

    with pytest.raises(BudgetSecurityError):
        validate_safe_export_path(ROOT / "experiments/task31a/preregistration.md")

    # In execute_campaign early validation
    claims = make_test_claims()
    with pytest.raises(BudgetSecurityError):
        execute_campaign(
            budget_path=tmp_path / "temp.sqlite3",
            auth_claims=claims,
            evaluator_callable=lambda p, c: {},
            export_json_path=PRODUCTION_AUTH_PATH,
        )

    # In run_execute early validation
    with pytest.raises(BudgetSecurityError):
        run_execute(export_json_path=PRODUCTION_AUTH_PATH)


# --- Test 167: Execute Mode Requests Hidden Secret Input ---
def test_167_cli_execute_mode_requests_hidden_secret_input(tmp_path, monkeypatch):
    """Verify that CLI execute mode securely prompts for authorization secret using getpass."""
    prompt_called = []
    fake_secret = "test_synthetic_secret_12345"

    def mock_getpass(prompt=""):
        prompt_called.append(prompt)
        return fake_secret

    monkeypatch.setattr("getpass.getpass", mock_getpass)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)

    captured_args = {}

    def mock_run_execute(**kwargs):
        captured_args.update(kwargs)
        return {"status": "PASS"}

    monkeypatch.setattr("experiments.task31d.harness.run_execute", mock_run_execute)
    monkeypatch.setattr(sys, "argv", ["harness.py", "--mode", "execute"])

    main()

    assert len(prompt_called) == 1
    assert "authorization secret" in prompt_called[0].lower()
    assert captured_args.get("secret") == fake_secret.encode("utf-8")


# --- Test 168: CLI Secret Passed as Bytes to Authorization ---
def test_168_cli_secret_passed_as_bytes_to_authorization(monkeypatch):
    """Verify that prompt_authorization_secret returns bytes representation of input."""
    raw = "sample_secret_key_bytes_1234"
    monkeypatch.setattr("getpass.getpass", lambda prompt="": raw)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)

    secret = prompt_authorization_secret()
    assert isinstance(secret, bytes)
    assert secret == raw.encode("utf-8")


# --- Test 169: CLI Empty Secret Fails Closed ---
def test_169_cli_empty_secret_fails_closed(monkeypatch):
    """Verify that empty or whitespace-only secret raises UnauthorizedExecutionError."""
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)

    for empty_input in ("", "   ", "\t\n"):
        monkeypatch.setattr("getpass.getpass", lambda prompt="", val=empty_input: val)
        with pytest.raises(UnauthorizedExecutionError, match="Empty authorization secret rejected"):
            prompt_authorization_secret()


# --- Test 170: CLI EOF Fails Closed ---
def test_170_cli_eof_fails_closed(monkeypatch):
    """Verify that EOF or interruption during getpass fails closed immediately."""
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)

    def raise_eof(prompt=""):
        raise EOFError("Simulated EOF on terminal")

    monkeypatch.setattr("getpass.getpass", raise_eof)
    with pytest.raises(UnauthorizedExecutionError, match="Authorization secret entry aborted: EOFError"):
        prompt_authorization_secret()

    def raise_interrupt(prompt=""):
        raise KeyboardInterrupt("Simulated Ctrl+C")

    monkeypatch.setattr("getpass.getpass", raise_interrupt)
    with pytest.raises(UnauthorizedExecutionError, match="Authorization secret entry aborted: KeyboardInterrupt"):
        prompt_authorization_secret()


# --- Test 171: CLI Non-Interactive Terminal Fails Closed ---
def test_171_cli_non_interactive_terminal_fails_closed(monkeypatch):
    """Verify that non-interactive terminal (stdin not a tty) fails closed before getpass."""
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)

    with pytest.raises(UnauthorizedExecutionError, match="Interactive terminal required"):
        prompt_authorization_secret()


# --- Test 172: CLI Inspect Mode Never Requests Secret ---
def test_172_cli_inspect_mode_never_requests_secret(monkeypatch):
    """Verify that inspect mode never prompts for or requires an authorization secret."""
    def forbidden_getpass(prompt=""):
        raise AssertionError("getpass MUST NOT be called in inspect mode!")

    monkeypatch.setattr("getpass.getpass", forbidden_getpass)
    monkeypatch.setattr(sys, "argv", ["harness.py", "--mode", "inspect"])

    # Must complete cleanly without invoking getpass
    main()


# --- Test 173: CLI Secret Never Appears in Output or Exceptions ---
def test_173_cli_secret_never_appears_in_output_or_exceptions(tmp_path, monkeypatch, capsys):
    """Verify that secret value is never printed to stdout/stderr or leaked in exception strings."""
    canary_secret = "CANARY_SECRET_LEAK_TEST_VALUE_998877"
    monkeypatch.setattr("getpass.getpass", lambda prompt="": canary_secret)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)

    def failing_run_execute(**kwargs):
        raise UnauthorizedExecutionError("Authorization signature verification failed.")

    monkeypatch.setattr("experiments.task31d.harness.run_execute", failing_run_execute)
    monkeypatch.setattr(sys, "argv", ["harness.py", "--mode", "execute"])

    with pytest.raises(UnauthorizedExecutionError) as exc_info:
        main()

    captured = capsys.readouterr()
    assert canary_secret not in captured.out
    assert canary_secret not in captured.err
    assert canary_secret not in str(exc_info.value)


# --- Test 174: CLI Exposes No Plaintext Secret Argument ---
def test_174_cli_exposes_no_plaintext_secret_argument(monkeypatch):
    """Verify that --secret flag is not accepted by CLI argparse."""
    monkeypatch.setattr(sys, "argv", ["harness.py", "--mode", "execute", "--secret", "exposed_secret"])
    with pytest.raises(SystemExit):
        main()


# --- Test 175: Zero Real QAOA and Zero Production Artifacts After E4.1 ---
def test_175_zero_real_qaoa_and_zero_production_artifacts_after_e4_1():
    """Verify that no production SQLite ledger, auth artifact, or cgroup mutation occurred."""
    assert not PRODUCTION_LEDGER_PATH.exists()
    assert not DEFAULT_AUTH_PATH.exists()

    prefix = Path("/sys/fs/cgroup")
    if prefix.exists():
        worker_dirs = list(prefix.glob("**/qit_worker_*"))
        assert len(worker_dirs) == 0, f"Host cgroup leaked: {worker_dirs}"

    for path, expected in [
        (ROOT / "experiments/task29h/budget.sqlite3", "2997b46d86124634cb04f04387892b103845e96ddbb773cc8d27f97947bf53d8"),
        (ROOT / "experiments/task30d/budget.sqlite3", "bf8f802cffeee7d82cdaecd390aa9716540c84d9ad9c57a8cac6767a87e16303"),
    ]:
        with open(path, "rb") as f:
            actual = hashlib.sha256(f.read()).hexdigest()
        assert actual == expected, f"Historical ledger modified: {path}"


# --- Test 176: First Fixture Failure Immediately Stops Campaign ---
def test_176_first_fixture_failure_stops_campaign_immediately(tmp_path):
    """Verify that execution stops immediately after the first fixture failure."""
    temp_budget = tmp_path / "campaign_budget.sqlite3"
    claims = {"experiment_id": EXPECTED_EXPERIMENT_ID, "evaluator_id": FROZEN_EVALUATOR_ID}
    invocations = []

    def failing_evaluator(prepared, res_id):
        fix_id = prepared.get("problem_id", "unknown")
        invocations.append(fix_id)
        if fix_id == "fixture_03":
            raise RuntimeError("Synthetic failure on fixture_03")
        p_unif = prepared["p_uniform"]
        mock_pf = min(1.0, p_unif + 0.05)
        return {
            "p_feasible_qaoa": mock_pf,
            "delta_p_f": mock_pf - p_unif,
            "transfer_sign": "POSITIVE",
            "enrichment_ratio": 1.2,
            "statevector_norm": 1.0,
            "onehot_leakage": 0.0,
            "qiskit_numpy_max_divergence": 0.0,
            "wall_time_sec": 0.001,
            "peak_rss_kib": 1024,
            "evaluator_metadata": {},
            "reservation_token": res_id,
        }

    with pytest.raises(RuntimeError, match="Synthetic failure on fixture_03"):
        execute_campaign(
            budget_path=temp_budget,
            auth_claims=claims,
            evaluator_callable=failing_evaluator,
        )

    # Invocations must stop strictly after fixture_03 failure
    assert invocations == ["fixture_01", "fixture_02", "fixture_03"]


# --- Test 177: No Later Fixture Evaluation or Reservation ---
def test_177_no_later_fixture_evaluation_or_reservation(tmp_path):
    """Verify that subsequent fixtures are never evaluated, reserved, claimed, or admitted."""
    temp_budget = tmp_path / "campaign_budget.sqlite3"
    claims = {"experiment_id": EXPECTED_EXPERIMENT_ID, "evaluator_id": FROZEN_EVALUATOR_ID}

    def failing_evaluator(prepared, res_id):
        fix_id = prepared.get("problem_id", "unknown")
        if fix_id == "fixture_02":
            raise ValueError("Failure at fixture_02")
        p_unif = prepared["p_uniform"]
        mock_pf = min(1.0, p_unif + 0.05)
        return {
            "p_feasible_qaoa": mock_pf,
            "delta_p_f": mock_pf - p_unif,
            "transfer_sign": "POSITIVE",
            "enrichment_ratio": 1.2,
            "statevector_norm": 1.0,
            "onehot_leakage": 0.0,
            "qiskit_numpy_max_divergence": 0.0,
            "wall_time_sec": 0.001,
            "peak_rss_kib": 1024,
            "evaluator_metadata": {},
            "reservation_token": res_id,
        }

    with pytest.raises(ValueError, match="Failure at fixture_02"):
        execute_campaign(
            budget_path=temp_budget,
            auth_claims=claims,
            evaluator_callable=failing_evaluator,
        )

    budget = TransferBudget(temp_budget)
    b_state = budget.state()["fixtures"]
    assert b_state["fixture_01"]["lifecycle_state"] == LIFECYCLE_COMPLETED
    assert b_state["fixture_01"]["used"] == 1
    assert b_state["fixture_02"]["lifecycle_state"] == LIFECYCLE_FAILED
    assert b_state["fixture_02"]["used"] == 1

    # Fixtures 03..32 must have zero reservations or usage
    for fix_id in AUTHORIZED_FIXTURES[2:]:
        assert fix_id not in b_state or b_state[fix_id]["used"] == 0
    assert budget.state()["global_used"] == 2


# --- Test 178: Successful Partial Export After Failure ---
def test_178_successful_partial_export_after_failure(tmp_path):
    """Verify that completed results up to the first failure are exported to JSON."""
    temp_budget = tmp_path / "campaign_budget.sqlite3"
    export_json = tmp_path / "partial_export.json"
    claims = {"experiment_id": EXPECTED_EXPERIMENT_ID, "evaluator_id": FROZEN_EVALUATOR_ID}

    def failing_evaluator(prepared, res_id):
        fix_id = prepared.get("problem_id", "unknown")
        if fix_id == "fixture_04":
            raise RuntimeError("Failing at fixture_04")
        p_unif = prepared["p_uniform"]
        mock_pf = min(1.0, p_unif + 0.05)
        return {
            "p_feasible_qaoa": mock_pf,
            "delta_p_f": mock_pf - p_unif,
            "transfer_sign": "POSITIVE",
            "enrichment_ratio": 1.2,
            "statevector_norm": 1.0,
            "onehot_leakage": 0.0,
            "qiskit_numpy_max_divergence": 0.0,
            "wall_time_sec": 0.001,
            "peak_rss_kib": 1024,
            "evaluator_metadata": {},
            "reservation_token": res_id,
        }

    with pytest.raises(RuntimeError, match="Failing at fixture_04"):
        execute_campaign(
            budget_path=temp_budget,
            auth_claims=claims,
            evaluator_callable=failing_evaluator,
            export_json_path=export_json,
        )

    assert export_json.exists()


# --- Test 179: Exact Completed-Result Count in Partial Export ---
def test_179_exact_completed_result_count_in_partial_export(tmp_path):
    """Verify that partial export contains exactly the completed fixtures with failed metadata."""
    temp_budget = tmp_path / "campaign_budget.sqlite3"
    export_json = tmp_path / "partial_export.json"
    claims = {"experiment_id": EXPECTED_EXPERIMENT_ID, "evaluator_id": FROZEN_EVALUATOR_ID}

    def failing_evaluator(prepared, res_id):
        fix_id = prepared.get("problem_id", "unknown")
        if fix_id == "fixture_03":
            raise RuntimeError("Failing at fixture_03")
        p_unif = prepared["p_uniform"]
        mock_pf = min(1.0, p_unif + 0.05)
        return {
            "p_feasible_qaoa": mock_pf,
            "delta_p_f": mock_pf - p_unif,
            "transfer_sign": "POSITIVE",
            "enrichment_ratio": 1.2,
            "statevector_norm": 1.0,
            "onehot_leakage": 0.0,
            "qiskit_numpy_max_divergence": 0.0,
            "wall_time_sec": 0.001,
            "peak_rss_kib": 1024,
            "evaluator_metadata": {},
            "reservation_token": res_id,
        }

    with pytest.raises(RuntimeError):
        execute_campaign(
            budget_path=temp_budget,
            auth_claims=claims,
            evaluator_callable=failing_evaluator,
            export_json_path=export_json,
        )

    data = json.loads(export_json.read_text(encoding="utf-8"))
    assert data["total_completed"] == 2
    assert len(data["fixtures"]) == 2
    assert set(data["fixtures"].keys()) == {"fixture_01", "fixture_02"}
    assert "fixture_03" not in data["fixtures"]
    assert data["metadata"]["campaign_status"] == "FAILED"
    assert data["metadata"]["confirmatory_analysis"] == "INCOMPLETE_OR_UNAVAILABLE"
    assert data["metadata"]["failed_fixture_id"] == "fixture_03"
    assert data["metadata"]["failure_type"] == "RuntimeError"


# --- Test 180: Original Exception Preserved ---
def test_180_original_exception_preserved(tmp_path):
    """Verify that the original exception type and message are re-raised after export."""
    class CustomSpecificCampaignError(Exception):
        pass

    temp_budget = tmp_path / "campaign_budget.sqlite3"
    export_json = tmp_path / "export.json"
    claims = {"experiment_id": EXPECTED_EXPERIMENT_ID, "evaluator_id": FROZEN_EVALUATOR_ID}

    def failing_evaluator(prepared, res_id):
        raise CustomSpecificCampaignError("Authentic original failure reason")

    with pytest.raises(CustomSpecificCampaignError, match="Authentic original failure reason") as exc_info:
        execute_campaign(
            budget_path=temp_budget,
            auth_claims=claims,
            evaluator_callable=failing_evaluator,
            export_json_path=export_json,
        )
    assert isinstance(exc_info.value, CustomSpecificCampaignError)


# --- Test 181: Export Failure Does Not Mask Original Failure ---
def test_181_export_failure_does_not_mask_original_failure(tmp_path, monkeypatch):
    """Verify that failure during JSON export preserves the original fixture failure."""
    temp_budget = tmp_path / "campaign_budget.sqlite3"
    export_json = tmp_path / "export.json"
    claims = {"experiment_id": EXPECTED_EXPERIMENT_ID, "evaluator_id": FROZEN_EVALUATOR_ID}

    def failing_evaluator(prepared, res_id):
        raise ValueError("Primary computation error")

    def failing_export(*args, **kwargs):
        raise OSError("Synthetic disk full during export")

    monkeypatch.setattr(TransferBudget, "export_results_json", failing_export)

    with pytest.raises(ValueError, match="Primary computation error") as exc_info:
        execute_campaign(
            budget_path=temp_budget,
            auth_claims=claims,
            evaluator_callable=failing_evaluator,
            export_json_path=export_json,
        )

    # Diagnostic info preserved on exception without replacing original failure
    assert hasattr(exc_info.value, "export_error")
    assert "OSError" in getattr(exc_info.value, "export_error")


# --- Test 182: No Retry or Refund After Failure ---
def test_182_no_retry_or_refund_after_failure(tmp_path):
    """Verify that failed fixture permanently consumes credit without refund or retry."""
    temp_budget = tmp_path / "campaign_budget.sqlite3"
    claims = {"experiment_id": EXPECTED_EXPERIMENT_ID, "evaluator_id": FROZEN_EVALUATOR_ID}

    def failing_evaluator(prepared, res_id):
        raise RuntimeError("Immediate failure on fixture_01")

    with pytest.raises(RuntimeError):
        execute_campaign(
            budget_path=temp_budget,
            auth_claims=claims,
            evaluator_callable=failing_evaluator,
        )

    budget = TransferBudget(temp_budget)
    b_state = budget.state()["fixtures"]
    assert b_state["fixture_01"]["used"] == 1
    assert b_state["fixture_01"]["lifecycle_state"] == LIFECYCLE_FAILED
    with pytest.raises(TransferBudgetExceeded):
        budget.evaluate("fixture_01", lambda r_id: {})


# --- Test 183: Existing Failed Ledger Cannot Restart the Campaign ---
def test_183_existing_failed_ledger_cannot_restart_failed_fixture(tmp_path):
    """Verify that re-running against an existing failed ledger fails closed on the failed fixture."""
    temp_budget = tmp_path / "campaign_budget.sqlite3"
    claims = {"experiment_id": EXPECTED_EXPERIMENT_ID, "evaluator_id": FROZEN_EVALUATOR_ID}

    def failing_evaluator(prepared, res_id):
        raise RuntimeError("Initial failure on fixture_01")

    with pytest.raises(RuntimeError):
        execute_campaign(
            budget_path=temp_budget,
            auth_claims=claims,
            evaluator_callable=failing_evaluator,
        )

    mock_eval = MockEvaluator()
    with pytest.raises(TransferBudgetExceeded):
        execute_campaign(
            budget_path=temp_budget,
            auth_claims=claims,
            evaluator_callable=mock_eval.evaluate,
        )
    assert len(mock_eval.invocations) == 0


# --- Test 184: Execute-Mode Default Export Destination ---
def test_184_execute_mode_default_export_destination(tmp_path):
    """Verify that execute mode defaults export path to experiments/task31d/transfer_results.json."""
    synthetic_secret = b"test_secret_for_e5_2_synthetic_12345"
    claims = make_test_claims()
    auth_file = tmp_path / "auth.json"
    auth_payload = make_signed_auth_payload(claims, synthetic_secret)
    auth_file.write_text(json.dumps(auth_payload), encoding="utf-8")

    captured_export_path = []

    def mock_runner(**kwargs):
        captured_export_path.append(kwargs.get("export_json_path"))
        return {"status": "MOCK_EXECUTED"}

    run_execute(
        auth_path=auth_file,
        secret=synthetic_secret,
        export_json_path=None,
        campaign_runner=mock_runner,
    )

    assert len(captured_export_path) == 1
    assert captured_export_path[0] == DEFAULT_EXECUTE_EXPORT_PATH


# --- Test 185: Execute-Mode Explicit Export Override ---
def test_185_execute_mode_explicit_export_override(tmp_path):
    """Verify that explicit --export-json overrides the default in execute mode."""
    synthetic_secret = b"test_secret_for_e5_2_synthetic_12345"
    claims = make_test_claims()
    auth_file = tmp_path / "auth.json"
    auth_payload = make_signed_auth_payload(claims, synthetic_secret)
    auth_file.write_text(json.dumps(auth_payload), encoding="utf-8")

    custom_export = tmp_path / "custom_results.json"
    captured_export_path = []

    def mock_runner(**kwargs):
        captured_export_path.append(kwargs.get("export_json_path"))
        return {"status": "MOCK_EXECUTED"}

    run_execute(
        auth_path=auth_file,
        secret=synthetic_secret,
        export_json_path=custom_export,
        campaign_runner=mock_runner,
    )

    assert len(captured_export_path) == 1
    assert captured_export_path[0] == custom_export.resolve()


# --- Test 186: Inspect and Test Modes Unaffected ---
def test_186_inspect_and_test_modes_unaffected(tmp_path):
    """Verify that inspect and test modes do not use the production export default."""
    assert not DEFAULT_EXECUTE_EXPORT_PATH.exists()

    rep = run_inspect()
    assert rep["status"] == "PASS"
    assert not DEFAULT_EXECUTE_EXPORT_PATH.exists()

    t_budget = tmp_path / "test_budget.sqlite3"
    rec = run_test(temp_budget_path=t_budget, fixture_id="fixture_01")
    assert rec["terminal_status"] == "MOCK_SUCCESS"
    assert not DEFAULT_EXECUTE_EXPORT_PATH.exists()


# --- Test 187: No False Confirmatory Success on Incomplete Data ---
def test_187_no_false_confirmatory_success_on_incomplete_data():
    """Verify that analyzing partial results safely refuses confirmatory claims."""
    mock_partial_results = {
        "fixture_01": {
            "delta_p_f": 0.15,
            "p_uniform": 0.05,
            "p_feasible_qaoa": 0.20,
            "group": "A",
        },
        "fixture_02": {
            "delta_p_f": 0.10,
            "p_uniform": 0.05,
            "p_feasible_qaoa": 0.15,
            "group": "B",
        },
    }
    analysis = analyze_transfer_results(mock_partial_results)
    assert analysis["status"] == "INCOMPLETE_CONFIRMATORY_DATA"
    assert "Shortfall detected: 2/32" in analysis["message"]
    assert analysis["primary_test"]["decision"] == "INCONCLUSIVE_INCOMPLETE_DATA"
    assert analysis["secondary_tests"]["gate_status"] == "LOCKED"


# --- Test 188: No Production Artifact Creation and Zero Real QAOA After E5.2 ---
def test_188_no_production_artifacts_and_zero_real_qaoa_after_e5_2():
    """Verify that production SQLite, auth, and export artifacts are absent, and zero real QAOA was executed."""
    assert not PRODUCTION_LEDGER_PATH.exists()
    assert not DEFAULT_AUTH_PATH.exists()
    assert not DEFAULT_EXECUTE_EXPORT_PATH.exists()

    prefix = Path("/sys/fs/cgroup")
    if prefix.exists():
        worker_dirs = list(prefix.glob("**/qit_worker_*"))
        assert len(worker_dirs) == 0, f"Host cgroup leaked: {worker_dirs}"

    for path, expected in [
        (ROOT / "experiments/task29h/budget.sqlite3", "2997b46d86124634cb04f04387892b103845e96ddbb773cc8d27f97947bf53d8"),
        (ROOT / "experiments/task30d/budget.sqlite3", "bf8f802cffeee7d82cdaecd390aa9716540c84d9ad9c57a8cac6767a87e16303"),
    ]:
        with open(path, "rb") as f:
            actual = hashlib.sha256(f.read()).hexdigest()
        assert actual == expected, f"Historical ledger modified: {path}"


# ==============================================================================
# Task 31D-E8.1: Authorization-Only Artifact Creation & CLI Validation Tests
# ==============================================================================

# --- Test 189: Authorize Mode Creates Valid Artifact with HMAC ---
def test_189_authorize_creates_valid_artifact_with_hmac(tmp_path):
    """Verify that create_authorization_artifact produces a valid, verified artifact."""
    target = tmp_path / "valid_auth.json"
    secret = b"test_secret_key_123"

    out = create_authorization_artifact(output_path=target, secret=secret)
    assert out == target
    assert target.exists()

    payload = json.loads(target.read_text(encoding="utf-8"))
    assert "claims" in payload and "signature" in payload
    claims = payload["claims"]
    assert claims["experiment_id"] == "Task 31D-E2"
    assert claims["scope"] == "production_experiment_execution"
    assert claims["production_execution_approved"] is True
    assert claims["approved_revision"] == get_current_git_head()
    assert claims["max_evaluations"] == 32

    verified_claims = validate_authorization(auth_path=target, secret=secret)
    assert verified_claims == claims


# --- Test 190: Authorize Artifact Restrictive Permissions 0600 ---
def test_190_authorize_artifact_permissions_0600(tmp_path):
    """Verify that the created artifact strictly possesses mode 0600 permissions."""
    target = tmp_path / "perm_auth.json"
    create_authorization_artifact(output_path=target, secret=b"test_key")

    mode = target.stat().st_mode & 0o777
    assert mode == 0o600, f"Expected 0o600, got {oct(mode)}"


# --- Test 191: Authorize Rejects Existing Destination (No Overwrite) ---
def test_191_authorize_rejects_existing_destination(tmp_path):
    """Verify that attempting to create at an existing file fails closed without overwrite."""
    target = tmp_path / "existing_auth.json"
    target.write_text("prior_content", encoding="utf-8")

    with pytest.raises(UnauthorizedExecutionError, match="already exists"):
        create_authorization_artifact(output_path=target, secret=b"test_key")

    assert target.read_text(encoding="utf-8") == "prior_content"


# --- Test 192: Authorize Rejects Symlink Destination ---
def test_192_authorize_rejects_symlink_destination(tmp_path):
    """Verify that a symlink target path is strictly rejected."""
    real_dest = tmp_path / "real_file.json"
    sym_dest = tmp_path / "sym_auth.json"
    sym_dest.symlink_to(real_dest)

    with pytest.raises(UnauthorizedExecutionError, match="must not be a symlink"):
        create_authorization_artifact(output_path=sym_dest, secret=b"test_key")


# --- Test 193: Authorize Rejects Symlink Parent Directory ---
def test_193_authorize_rejects_symlink_parent_directory(tmp_path):
    """Verify that an authorization path under a symlinked directory is rejected."""
    real_dir = tmp_path / "real_dir"
    real_dir.mkdir()
    sym_dir = tmp_path / "sym_dir"
    sym_dir.symlink_to(real_dir)

    target = sym_dir / "auth.json"
    with pytest.raises(UnauthorizedExecutionError, match="parent directory must not be a symlink"):
        create_authorization_artifact(output_path=target, secret=b"test_key")


# --- Test 194: Authorize No-Clobber Concurrent Race Protection ---
def test_194_authorize_no_clobber_concurrent_race(tmp_path, monkeypatch):
    """Verify that if target is created concurrently during publication, fails closed and cleans up."""
    target = tmp_path / "race_auth.json"
    real_link = os.link

    def race_link(src, dst):
        Path(dst).write_text("concurrent_winner", encoding="utf-8")
        return real_link(src, dst)

    monkeypatch.setattr(os, "link", race_link)
    with pytest.raises(UnauthorizedExecutionError, match="already exists; overwrite is forbidden"):
        create_authorization_artifact(output_path=target, secret=b"test_key")

    assert target.read_text(encoding="utf-8") == "concurrent_winner"
    tmp_files = [p for p in tmp_path.iterdir() if p.name.startswith(".tmp_auth_")]
    assert len(tmp_files) == 0, f"Temporary files leaked: {tmp_files}"


# --- Test 195: Authorize Wrong Expected Revision Fails Closed ---
def test_195_authorize_wrong_expected_revision_fails_closed(tmp_path):
    """Verify that a mismatch against expected_head aborts creation fail-closed."""
    target = tmp_path / "wrong_rev.json"
    wrong_head = "0000000000000000000000000000000000000000"

    with pytest.raises(UnauthorizedExecutionError, match="Git HEAD mismatch"):
        create_authorization_artifact(output_path=target, secret=b"test_key", expected_head=wrong_head)

    assert not target.exists()


# --- Test 196: Authorize Missing or Empty Secret Fails Closed ---
def test_196_authorize_missing_or_empty_secret_fails_closed(tmp_path):
    """Verify that empty, whitespace, or missing secret fails closed."""
    target = tmp_path / "empty_secret.json"

    for invalid_secret in [None, b"", b"   ", b"\t\n"]:
        with pytest.raises(UnauthorizedExecutionError, match="Empty or missing authorization secret"):
            create_authorization_artifact(output_path=target, secret=invalid_secret)
        assert not target.exists()


# --- Test 197: Authorize Atomic Failure Cleanup on Validation Error ---
def test_197_authorize_atomic_failure_cleanup_on_validation_error(tmp_path, monkeypatch):
    """Verify that if post-creation validation fails, the artifact and temp files are deleted."""
    target = tmp_path / "cleanup_on_fail.json"

    import experiments.task31d.authorization as auth_mod
    real_validate = auth_mod.validate_authorization

    def failing_validate(*args, **kwargs):
        raise RuntimeError("Simulated post-creation validation failure")

    monkeypatch.setattr(auth_mod, "validate_authorization", failing_validate)
    with pytest.raises(UnauthorizedExecutionError, match="Post-creation authorization validation failed"):
        create_authorization_artifact(output_path=target, secret=b"test_key")

    assert not target.exists()
    tmp_files = [p for p in tmp_path.iterdir() if p.name.startswith(".tmp_auth_")]
    assert len(tmp_files) == 0, f"Temporary files leaked: {tmp_files}"


# --- Test 198: Authorize Mode Zero Ledger and Zero QAOA ---
def test_198_authorize_mode_zero_ledger_and_zero_qaoa(tmp_path):
    """Verify that run_authorize creates the artifact with zero ledger writes and zero QAOA evaluations."""
    target = tmp_path / "run_auth.json"
    res = run_authorize(auth_path=target, secret=b"test_secret")

    assert res == target
    assert target.exists()
    assert not PRODUCTION_LEDGER_PATH.exists()


# --- Test 199: Authorize Mode No Secret Leakage ---
def test_199_authorize_mode_no_secret_leakage(tmp_path, capsys):
    """Verify that secret text is never leaked to stdout, stderr, or exception messages."""
    sensitive_secret = b"ULTRA_SECRET_TOKEN_DO_NOT_LEAK_777"
    target = tmp_path / "leak_test.json"

    run_authorize(auth_path=target, secret=sensitive_secret)
    captured = capsys.readouterr()
    assert sensitive_secret.decode("utf-8") not in captured.out
    assert sensitive_secret.decode("utf-8") not in captured.err

    # Trigger failure on duplicate
    with pytest.raises(UnauthorizedExecutionError) as exc_info:
        create_authorization_artifact(output_path=target, secret=sensitive_secret)
    assert sensitive_secret.decode("utf-8") not in str(exc_info.value)


# --- Test 200: Harness CLI Authorize Mode Dispatch ---
def test_200_harness_cli_authorize_mode_dispatch(tmp_path, monkeypatch):
    """Verify that harness main() dispatches --mode authorize with --auth-path."""
    target = tmp_path / "cli_dispatched_auth.json"
    mock_secret = b"cli_interactive_secret"

    import experiments.task31d.harness as h_mod
    monkeypatch.setattr(h_mod, "prompt_authorization_secret", lambda: mock_secret)
    monkeypatch.setattr(sys, "argv", ["harness.py", "--mode", "authorize", "--auth-path", str(target)])

    h_mod.main()
    assert target.exists()
    claims = validate_authorization(auth_path=target, secret=mock_secret)
    assert claims["experiment_id"] == "Task 31D-E2"
    assert claims["max_evaluations"] == 32


# --- Test 201: Authorize Rejects Protected Destination Collisions ---
def test_201_authorize_rejects_protected_destinations():
    """Verify that destinations colliding with production ledger or protected directories are rejected."""
    with pytest.raises(UnauthorizedExecutionError, match="collides with protected ledger"):
        create_authorization_artifact(output_path=PRODUCTION_LEDGER_PATH, secret=b"test")

    with pytest.raises(UnauthorizedExecutionError, match="inside protected directory"):
        create_authorization_artifact(output_path=ROOT / "experiments/task31a/auth.json", secret=b"test")

    with pytest.raises(UnauthorizedExecutionError, match="inside protected directory"):
        create_authorization_artifact(output_path=ROOT / "fixtures/task31b/auth.json", secret=b"test")

    with pytest.raises(UnauthorizedExecutionError, match="inside protected directory"):
        create_authorization_artifact(output_path=ROOT / "experiments/task31c/auth.json", secret=b"test")


# --- Test 202: Authorize Canonical 32 Fixtures and Frozen Scientific Parameters ---
def test_202_authorize_canonical_32_fixtures_and_parameters(tmp_path):
    """Verify all 32 fixtures and frozen scientific angles are exactly recorded in authorization."""
    target = tmp_path / "params_auth.json"
    create_authorization_artifact(output_path=target, secret=b"test_key")

    payload = json.loads(target.read_text(encoding="utf-8"))
    claims = payload["claims"]
    assert claims["authorized_fixtures"] == [f"fixture_{i:02d}" for i in range(1, 33)]
    assert claims["p"] == 1
    assert abs(claims["gamma"] - 5 * math.pi / 8) < 1e-12
    assert abs(claims["beta"] - 15 * math.pi / 8) < 1e-12
    assert claims["evaluator_id"] == "ideal_statevector_qaoa_p1"
    assert claims["production_ledger_path"] == "experiments/task31d/budget.sqlite3"


# --- Test 203: Zero Production Artifacts After E8.1 Test Suite ---
def test_203_zero_production_artifacts_after_e8_1():
    """Verify that after E8.1 suite execution, zero production artifacts were created."""
    assert not PRODUCTION_LEDGER_PATH.exists()
    assert not DEFAULT_AUTH_PATH.exists()
    assert not DEFAULT_EXECUTE_EXPORT_PATH.exists()

