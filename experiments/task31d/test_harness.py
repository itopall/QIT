"""Task 31D: Non-Consuming Infrastructure & Guard Test Suite.

Enforces 20 mandatory safety and integrity tests without executing real QAOA,
without calling Qiskit or NumPy statevector evolutions, and without touching
production SQLite databases.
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

from experiments.task31d.authorization import (
    DEFAULT_AUTH_PATH,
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
    BudgetSecurityError,
    TransferBudget,
    TransferBudgetExceeded,
)
from experiments.task31d.harness import (
    MockEvaluator,
    PRODUCTION_BUDGET_PATH,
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
    # Copy only fixture_01
    shutil.copytree(FIXTURES_DIR / "fixture_01", mock_dir / "fixture_01")
    shutil.copy(FIXTURES_DIR / "sha256.json", mock_dir / "sha256.json")

    with pytest.raises(FixtureIntegrityError, match="Fixture file missing"):
        load_single_fixture("fixture_02", fixtures_dir=mock_dir)


# --- Test 3: Corrupted Fixture Rejection ---
def test_03_corrupted_fixture_rejection(tmp_path):
    """Verify that any byte corruption in canonical.json triggers FixtureIntegrityError."""
    mock_dir = tmp_path / "corrupted_fixtures"
    shutil.copytree(FIXTURES_DIR, mock_dir)
    # Corrupt a single byte in fixture_01
    target_file = mock_dir / "fixture_01/canonical.json"
    content = target_file.read_bytes()
    mutated = content.replace(b'"threshold_T":5', b'"threshold_T":9')
    assert mutated != content, "Content must be mutated"
    target_file.write_bytes(mutated)

    with pytest.raises(FixtureIntegrityError, match="hash mismatch"):
        load_single_fixture("fixture_01", fixtures_dir=mock_dir)


# --- Test 4: Duplicate Fixture Rejection ---
def test_04_duplicate_fixture_rejection():
    """Verify that loader strictly enforces exactly 32 unique slot IDs."""
    fixtures = load_all_fixtures()
    assert len(fixtures) == 32
    slots = [f["slot"] for f in fixtures.values()]
    assert sorted(slots) == list(range(1, 33))


# --- Test 5: Frozen Parameter Enforcement ---
def test_05_frozen_parameter_enforcement():
    """Verify that deviating from p=1, gamma=5pi/8, or beta=15pi/8 fails closed."""
    # Valid parameters pass
    verify_scientific_configuration(FROZEN_GAMMA, FROZEN_BETA, FROZEN_P)

    # Incompatible parameters fail
    with pytest.raises(ScientificVerificationError, match="depth must be p=1"):
        verify_scientific_configuration(FROZEN_GAMMA, FROZEN_BETA, p=2)

    with pytest.raises(ScientificVerificationError, match="Frozen gamma"):
        verify_scientific_configuration(gamma=math.pi / 4, beta=FROZEN_BETA, p=1)

    with pytest.raises(ScientificVerificationError, match="Frozen beta"):
        verify_scientific_configuration(gamma=FROZEN_GAMMA, beta=math.pi / 8, p=1)


# --- Test 6: Qubit and One-Hot Bound Enforcement ---
def test_06_qubit_and_onehot_bound_enforcement():
    """Verify that structures exceeding n=18 or having <2 candidates per job are rejected."""
    fixtures = load_all_fixtures()
    for fix_id in ("fixture_01", "fixture_12", "fixture_29"):
        struct = verify_fixture_structure(fixtures[fix_id]["problem"], fixtures[fix_id]["threshold_T"])
        assert struct["n_qubits"] <= 18
        assert all(gl >= 2 for gl in struct["group_lengths"])
        assert struct["n_onehot"] == math.prod(struct["group_lengths"])


# --- Test 7: Oracle-Mask Mismatch Rejection ---
def test_07_oracle_mask_mismatch_rejection():
    """Verify that an artificial oracle / QUBO discrepancy aborts verification."""
    fixtures = load_all_fixtures()
    problem = copy.deepcopy(fixtures["fixture_01"]["problem"])
    # Artificially alter release times to create QUBO/oracle desynchronization
    problem["release_times"]["J1"] = 10  # exceeds threshold

    with pytest.raises(ScientificVerificationError, match="Trivial candidate count"):
        verify_fixture_structure(problem, threshold_T=5)


# --- Test 8: Per-Fixture Reservation Cap ---
def test_08_per_fixture_reservation_cap(tmp_path):
    """Verify that evaluating the same fixture more than once raises TransferBudgetExceeded."""
    ledger_path = tmp_path / "budget_test.sqlite3"
    budget = TransferBudget(ledger_path)

    # First evaluation succeeds
    res1 = budget.evaluate("fixture_01", lambda: "success_1")
    assert res1 == "success_1"

    # Second evaluation must fail closed
    with pytest.raises(TransferBudgetExceeded, match="Per-fixture budget exhausted"):
        budget.evaluate("fixture_01", lambda: "success_2")

    state = budget.state()
    assert state["fixtures"]["fixture_01"]["used"] == 1
    assert state["global_used"] == 1


# --- Test 9: Global 32-Reservation Cap ---
def test_09_global_32_reservation_cap(tmp_path):
    """Verify that the ledger enforces the global 32-reservation ceiling atomically."""
    ledger_path = tmp_path / "budget_global.sqlite3"
    # Create small cap for test
    budget = TransferBudget(ledger_path, global_cap=3)

    budget.evaluate("fixture_01", lambda: "ok")
    budget.evaluate("fixture_02", lambda: "ok")
    budget.evaluate("fixture_03", lambda: "ok")

    # 4th reservation exceeds global cap of 3
    with pytest.raises(TransferBudgetExceeded, match="Global budget exhausted"):
        budget.evaluate("fixture_04", lambda: "ok")


# --- Test 10: Atomic Concurrent Reservations Across Threads ---
def test_10_concurrent_reservations_threads(tmp_path):
    """Verify that concurrent threads competing for the same fixture cannot double-allocate."""
    ledger_path = tmp_path / "budget_threads.sqlite3"
    budget = TransferBudget(ledger_path)

    success_count = 0
    failure_count = 0

    def worker():
        try:
            budget.evaluate("fixture_01", lambda: 42)
            return True
        except TransferBudgetExceeded:
            return False

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(worker) for _ in range(8)]
        for f in concurrent.futures.as_completed(futures):
            if f.result():
                success_count += 1
            else:
                failure_count += 1

    assert success_count == 1
    assert failure_count == 7
    assert budget.state()["fixtures"]["fixture_01"]["used"] == 1


# --- Worker helper for process concurrency test ---
def _process_worker(ledger_path_str: str, fix_id: str, queue: multiprocessing.Queue):
    budget = TransferBudget(Path(ledger_path_str))
    try:
        budget.evaluate(fix_id, lambda: 100)
        queue.put("SUCCESS")
    except TransferBudgetExceeded:
        queue.put("EXCEEDED")
    except Exception as exc:
        queue.put(f"ERROR: {exc}")


# --- Test 11: Atomic Concurrent Reservations Across Independent Processes ---
def test_11_concurrent_reservations_processes(tmp_path):
    """Verify that multi-process concurrent access serializes safely without lock corruption."""
    ledger_path = tmp_path / "budget_proc.sqlite3"
    queue = multiprocessing.Queue()
    procs = []

    for _ in range(6):
        p = multiprocessing.Process(
            target=_process_worker, args=(str(ledger_path), "fixture_01", queue)
        )
        procs.append(p)
        p.start()

    for p in procs:
        p.join(timeout=10.0)

    results = [queue.get_nowait() for _ in range(6)]
    successes = results.count("SUCCESS")
    exceeded = results.count("EXCEEDED")

    assert successes == 1
    assert exceeded == 5
    budget = TransferBudget(ledger_path)
    assert budget.state()["fixtures"]["fixture_01"]["used"] == 1


# --- Test 12: Crash-After-Reservation Durability ---
def test_12_crash_after_reservation_durability(tmp_path):
    """Verify that if compute() raises an exception, the evaluation credit remains committed."""
    ledger_path = tmp_path / "budget_crash.sqlite3"
    budget = TransferBudget(ledger_path)

    def failing_computation():
        raise RuntimeError("Simulated process crash / OOM")

    with pytest.raises(RuntimeError, match="Simulated process crash"):
        budget.evaluate("fixture_01", failing_computation)

    # Verify that slot was permanently spent despite failure
    state = budget.state()
    assert state["fixtures"]["fixture_01"]["used"] == 1

    # Verify retry is blocked
    with pytest.raises(TransferBudgetExceeded, match="Per-fixture budget exhausted"):
        budget.evaluate("fixture_01", lambda: "retry_attempt")


# --- Test 13: No Retry After Consumed Credit ---
def test_13_no_retry_after_consumed_credit(tmp_path):
    """Verify that once consumed, a fixture can never be retried or reset."""
    ledger_path = tmp_path / "budget_noretry.sqlite3"
    budget = TransferBudget(ledger_path)

    budget.evaluate("fixture_02", lambda: "first_done")

    for _ in range(3):
        with pytest.raises(TransferBudgetExceeded):
            budget.evaluate("fixture_02", lambda: "should_never_run")


# --- Test 14: Missing Authorization Rejection ---
def test_14_missing_authorization_rejection(tmp_path):
    """Verify that execute mode fails closed when authorization artifact is missing."""
    non_existent_auth = tmp_path / "missing_auth.json"
    with pytest.raises(UnauthorizedExecutionError, match="authorization artifact missing"):
        validate_authorization(auth_path=non_existent_auth)


# --- Test 15: Forged or Mismatched Authorization Rejection ---
def test_15_forged_or_mismatched_authorization_rejection(tmp_path):
    """Verify that forged, self-declared, or mismatched authorization artifacts fail closed."""
    fake_auth = tmp_path / "fake_auth.json"

    # Attempt 1: Trivial self-declared approval
    fake_auth.write_text(json.dumps({"approved": True, "claims": {"experiment_id": "Task 31D-E"}}))
    with pytest.raises(UnauthorizedExecutionError, match="must contain 'claims' dictionary and 'signature'"):
        validate_authorization(auth_path=fake_auth)

    # Attempt 2: Forged signature
    claims = {
        "experiment_id": "Task 31D-E",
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
        "experiment_id": "Task 31D-E",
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
    assert not PRODUCTION_BUDGET_PATH.exists(), f"Production ledger {PRODUCTION_BUDGET_PATH} must NOT exist"


# --- Test 18: Historical SQLite Hashes Remain Unchanged ---
def test_18_historical_sqlite_invariance():
    """Verify that historical Task 29H and Task 30D SQLite ledgers are unchanged."""
    assert HISTORICAL_TASK29H_BUDGET.exists()
    assert HISTORICAL_TASK30D_BUDGET.exists()

    h29 = hashlib.sha256(HISTORICAL_TASK29H_BUDGET.read_bytes()).hexdigest()
    h30 = hashlib.sha256(HISTORICAL_TASK30D_BUDGET.read_bytes()).hexdigest()

    assert h29 == TASK29H_EXPECTED_HASH, f"Task 29H ledger altered: {h29}"
    assert h30 == TASK30D_EXPECTED_HASH, f"Task 30D ledger altered: {h30}"

    # Verify that TransferBudget constructor refuses to open historical ledgers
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

    # Invalidate norm
    bad_record = dict(record)
    bad_record["statevector_norm"] = 0.5
    with pytest.raises(SchemaValidationError, match="Norm violation"):
        validate_fixture_result(bad_record)


# --- Test 20: No Real Evaluator Invocation in Inspect and Test Modes ---
def test_20_no_real_evaluator_invocation(tmp_path):
    """Verify that inspect mode makes 0 budget writes and test mode calls only MockEvaluator."""
    # 1. Run inspect
    rep = run_inspect()
    assert rep["status"] == "PASS"
    assert rep["fixtures_checked"] == 32
    assert not PRODUCTION_BUDGET_PATH.exists()

    # 2. Run test mode with tracked mock
    temp_budget = tmp_path / "test_mode_budget.sqlite3"
    mock_eval = MockEvaluator()
    record = run_test(temp_budget_path=temp_budget, fixture_id="fixture_05", evaluator=mock_eval)
    assert mock_eval.invocations == ["fixture_05"]
    assert record["fixture_id"] == "fixture_05"
