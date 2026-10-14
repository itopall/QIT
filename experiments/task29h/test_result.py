"""Tests for Task 29H transfer experiment results."""

import hashlib
import json
from pathlib import Path

RESULT_PATH = Path(__file__).with_name("result.json")
EXPECTED_SHA256 = "e6ee2f45a07de6bd9cffd8f63e0ec7f1c615cd6d836a5d4ed9c5528bbd7b906b"


def test_result_sha256_and_metadata():
    raw = RESULT_PATH.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    assert digest == EXPECTED_SHA256, f"Result digest {digest} != expected {EXPECTED_SHA256}"

    data = json.loads(raw.decode("utf-8"))
    meta = data["metadata"]
    assert meta["starting_head"] == "fc9460ff72de51a8016f811a575ceef402c5ab22"
    assert meta["p"] == 1
    assert meta["evidence_class"] == "IDEAL_STATEVECTOR"


def test_result_invariants_and_metrics():
    data = json.loads(RESULT_PATH.read_text(encoding="utf-8"))
    fixtures = data["fixtures"]
    assert set(fixtures.keys()) == {"heldout_alpha", "heldout_beta"}

    alpha = fixtures["heldout_alpha"]
    assert alpha["n_qubits"] == 15
    assert alpha["onehot_state_count"] == 126
    assert alpha["oracle_feasible_count"] == 1
    assert alpha["p_uniform"] == 1 / 126
    assert alpha["delta_p_f"] > 0
    assert abs(alpha["statevector_norm"] - 1.0) < 1e-10
    assert alpha["onehot_leakage"] < 1e-12
    assert alpha["transfer_verdict"] == "TRANSFER_OBSERVED"

    beta = fixtures["heldout_beta"]
    assert beta["n_qubits"] == 15
    assert beta["onehot_state_count"] == 144
    assert beta["oracle_feasible_count"] == 10
    assert beta["p_uniform"] == 10 / 144
    assert beta["delta_p_f"] > 0
    assert abs(beta["statevector_norm"] - 1.0) < 1e-10
    assert beta["onehot_leakage"] < 1e-12
    assert beta["transfer_verdict"] == "TRANSFER_OBSERVED"

    summary = data["summary"]
    assert summary["overall_transfer_verdict"] == "TRANSFER_OBSERVED"
    assert summary["budget_state"]["heldout_alpha"]["used"] == 1
    assert summary["budget_state"]["heldout_beta"]["used"] == 1
