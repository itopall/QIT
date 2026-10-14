"""Task 30D: Comprehensive Test Suite for Ideal QAOA Transfer.

Verifies:
1. Protocol and fixture manifest hash integrity
2. Task 30D budget ledger completeness (10/10 spent, 0 exceeded, 0 retries)
3. Task 29H budget isolation (untouched at 2/2)
4. Statevector norm preservation (|norm - 1| <= 1e-10)
5. Zero one-hot subspace leakage (leakage <= 1e-12)
6. Independent NumPy vs Qiskit verification divergence (< 1e-12)
7. QUBO ground state set equality with exact oracle feasible set
8. Mathematical accuracy of Delta P_F and enrichment ratio
9. Resource ceilings compliance (wall time <= 30.0s, RSS <= 1024 MiB)
10. Preservation of negative transfer result (fixture_04)
"""

import json
import sqlite3
from pathlib import Path
import pytest

from experiments.task30d.qaoa_transfer import (
    ROOT,
    EXPECTED_HASHES,
    AUTHORIZED_FIXTURES,
    verify_integrity,
    TransferBudget,
    TransferBudgetExceeded,
    OUTPUT_DIR,
)

RESULTS_PATH = OUTPUT_DIR / "transfer_results.json"
BUDGET_PATH = OUTPUT_DIR / "budget.sqlite3"
TASK29H_BUDGET_PATH = ROOT / "experiments/task29h/budget.sqlite3"


@pytest.fixture(scope="module")
def transfer_data():
    assert RESULTS_PATH.exists(), f"Results file {RESULTS_PATH} does not exist"
    return json.loads(RESULTS_PATH.read_text(encoding="utf-8"))


def test_01_protocol_and_manifest_hash_integrity():
    """Verify SHA-256 hashes of protocol, addenda, and canonical fixtures."""
    digests = verify_integrity()
    assert digests["protocol.md"] == EXPECTED_HASHES["protocol.md"]
    assert digests["shortfall_addendum_v1.md"] == EXPECTED_HASHES["shortfall_addendum_v1.md"]
    assert digests["randomized_search_addendum_v1.md"] == EXPECTED_HASHES["randomized_search_addendum_v1.md"]
    for fix_id in AUTHORIZED_FIXTURES:
        assert f"{fix_id}_canonical_sha256" in digests


def test_02_budget_ledger_completeness():
    """Verify Task 30D budget ledger: exactly 10/10 spent, fail-closed guard active."""
    assert BUDGET_PATH.exists()
    with sqlite3.connect(f"file:{BUDGET_PATH}?mode=ro", uri=True) as conn:
        rows = conn.execute("SELECT fixture, used, limit_count FROM budget ORDER BY fixture").fetchall()
        assert len(rows) == 10
        for fix_id, used, limit_count in rows:
            assert fix_id in AUTHORIZED_FIXTURES
            assert used == 1
            assert limit_count == 1

    # Verify that further evaluation is blocked
    budget = TransferBudget(BUDGET_PATH)
    with pytest.raises(TransferBudgetExceeded):
        budget.evaluate("fixture_01", lambda: None)


def test_03_task29h_budget_isolation():
    """Verify that Task 29H budget was never touched."""
    assert TASK29H_BUDGET_PATH.exists()
    with sqlite3.connect(f"file:{TASK29H_BUDGET_PATH}?mode=ro", uri=True) as conn:
        rows = conn.execute("SELECT fixture, used, limit_count FROM budget ORDER BY fixture").fetchall()
        assert rows == [("heldout_alpha", 1, 1), ("heldout_beta", 1, 1)]


def test_04_norm_preservation(transfer_data):
    """Verify statevector norm is preserved to within 1e-10 for all 10 fixtures."""
    for fix_id in AUTHORIZED_FIXTURES:
        f_res = transfer_data["fixtures"][fix_id]
        norm = f_res["statevector_norm"]
        assert abs(norm - 1.0) <= 1e-10, f"{fix_id} norm violation: {norm}"


def test_05_zero_subspace_leakage(transfer_data):
    """Verify leakage outside one-hot subspace is zero (<= 1e-12) for all 10 fixtures."""
    for fix_id in AUTHORIZED_FIXTURES:
        f_res = transfer_data["fixtures"][fix_id]
        leakage = f_res["onehot_leakage"]
        assert leakage <= 1e-12, f"{fix_id} leakage violation: {leakage}"


def test_06_independent_numpy_qiskit_equivalence(transfer_data):
    """Verify Qiskit vs NumPy statevector divergence is < 1e-12 for all 10 fixtures."""
    for fix_id in AUTHORIZED_FIXTURES:
        f_res = transfer_data["fixtures"][fix_id]
        div = f_res["qiskit_numpy_max_divergence"]
        assert div < 1e-12, f"{fix_id} divergence: {div}"


def test_07_qubo_oracle_set_equality(transfer_data):
    """Verify QUBO ground states match oracle feasible masks with 0 FP and 0 FN."""
    for fix_id in AUTHORIZED_FIXTURES:
        f_res = transfer_data["fixtures"][fix_id]
        assert f_res["oracle_set_equality"] is True
        assert f_res["false_positives"] == 0
        assert f_res["false_negatives"] == 0
        assert f_res["oracle_feasible_count"] > 0


def test_08_delta_p_f_and_enrichment_accuracy(transfer_data):
    """Verify mathematical calculation of Delta P_F and enrichment ratio."""
    for fix_id in AUTHORIZED_FIXTURES:
        f_res = transfer_data["fixtures"][fix_id]
        p_f = f_res["p_feasible_qaoa"]
        p_unif = f_res["p_uniform"]
        expected_delta = p_f - p_unif
        assert abs(f_res["delta_p_f"] - expected_delta) < 1e-9
        expected_ratio = p_f / p_unif
        assert abs(f_res["transfer_enrichment_ratio"] - expected_ratio) < 1e-9


def test_09_resource_ceilings_compliance(transfer_data):
    """Verify wall time <= 30.0s and memory RSS <= 1024 MiB for all 10 fixtures."""
    for fix_id in AUTHORIZED_FIXTURES:
        f_res = transfer_data["fixtures"][fix_id]
        assert f_res["qaoa_evolution_wall_time_sec"] <= 30.0
        assert f_res["peak_rss_kib"] <= 1024 * 1024


def test_10_negative_transfer_preservation(transfer_data):
    """Verify that fixture_04 exhibits negative transfer and is preserved without filtering."""
    f04 = transfer_data["fixtures"]["fixture_04"]
    assert f04["transfer_sign"] == "NEGATIVE"
    assert f04["delta_p_f"] < 0.0
    assert f04["transfer_enrichment_ratio"] < 1.0

    # Summary counts
    summary = transfer_data["summary"]
    assert summary["positive_transfer_count"] == 9
    assert summary["negative_transfer_count"] == 1
    assert summary["total_fixtures"] == 10
