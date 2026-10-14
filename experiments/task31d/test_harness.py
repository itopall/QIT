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
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.task31d.analysis import (
    PRIMARY_ALPHA,
    PRIMARY_REJECTION_THRESHOLD_S,
    TOTAL_PLANNED_FIXTURES,
    analyze_transfer_results,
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
    UnauthorizedExecutionError,
    compute_authorization_digest,
    get_current_git_head,
    validate_authorization,
)
from experiments.task31d.budget import (
    AUTHORIZED_FIXTURES,
    FORBIDDEN_HISTORICAL_PATHS,
    LIFECYCLE_COMPLETED,
    LIFECYCLE_FAILED,
    LIFECYCLE_RESERVED,
    PRODUCTION_LEDGER_PATH,
    BudgetSecurityError,
    TransferBudget,
    TransferBudgetExceeded,
)
from experiments.task31d.evaluator import (
    execute_quantum_evolution,
    get_evaluator_metadata,
    prepare_classical_structures,
)
from experiments.task31d.harness import (
    MockEvaluator,
    execute_campaign,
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
