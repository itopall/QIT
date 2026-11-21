"""Synthetic, in-memory acceptance matrix; no host access."""
import pytest

from qit_solver.p6_s5_stage1a_acceptance import CONDITIONS, Evidence, MOCK, PRIMARY, evaluate, historical_219


def complete():
    return {name: Evidence(PRIMARY, True, "synthetic://fixture") for name in CONDITIONS}


@pytest.mark.parametrize("missing", [
    "atomic_host_claim", "unit_identity", "invocation_id", "same_leaf_populated_zero",
    "job_removed", "artifact_hashes", "artifact_completeness", "collection_deadline",
])
def test_missing_or_conflicting_evidence_blocks(missing):
    items = complete()
    items[missing] = Evidence(PRIMARY, False, "synthetic://conflict", contrary_observed=True)
    report = evaluate(items)
    assert report["checks"][missing]["status"] == "CONTRADICTED"
    assert (report["verdict"], report["stage1a"], report["retry"]) == (
        "BLOCKED", "STAGE1A_NOT_PASSED", "NO_RETRY")


def test_missing_claim_and_evidence_are_unknown():
    items = complete()
    del items["atomic_host_claim"]
    del items["artifact_completeness"]
    report = evaluate(items)
    assert report["checks"]["atomic_host_claim"]["status"] == "UNKNOWN"
    assert report["checks"]["artifact_completeness"]["status"] == "UNKNOWN"


def test_mock_success_never_passes():
    report = evaluate({name: Evidence(MOCK, True, "synthetic://fixture") for name in CONDITIONS})
    assert all(x["status"] == "UNKNOWN" for x in report["checks"].values())
    assert report["verdict"] == "BLOCKED"


def test_unobserved_report_is_not_contradiction():
    report = evaluate({"same_leaf_populated_zero": Evidence("AGENT_REPORTED_HOST_OUTPUT", False, "synthetic://lost-leaf")})
    assert report["checks"]["same_leaf_populated_zero"]["status"] == "UNKNOWN"
    assert report["verdict"] == "BLOCKED"


def test_even_asserted_primary_data_cannot_mint_offline_pass():
    report = evaluate(complete())
    assert all(x["status"] == "UNVERIFIED_PRIMARY_CLAIM" for x in report["checks"].values())
    assert report["verdict"] == "BLOCKED"


def test_historical_219_gap_register_is_fail_closed():
    report = historical_219()
    assert report["checks"]["same_leaf_populated_zero"]["status"] == "UNKNOWN"
    assert report["checks"]["same_leaf_populated_zero"]["provenance"] == "NOT_OBSERVED"
    assert report["checks"]["atomic_host_claim"]["status"] == "UNKNOWN"
    assert report["historical_attempt"] == "HISTORICAL_ATTEMPT_CONSUMED"
