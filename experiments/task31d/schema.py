"""Task 31D: Future Result Schema and Validation.

Defines the structured schema for per-fixture evaluation outcomes and
campaign summary results for Task 31D. Validated against synthetic/mock data.
"""

from __future__ import annotations

from typing import Any


class SchemaValidationError(ValueError):
    """Raised when a result record violates the Task 31D outcome schema."""
    pass


REQUIRED_METADATA_FIELDS = (
    "task",
    "evidence_class",
    "git_head",
    "python_version",
    "platform",
    "evaluator_id",
    "evaluator_version",
    "p",
    "gamma",
    "beta",
    "task31a_manifest_sha256",
    "task31b_fixtures_sha256",
)

REQUIRED_FIXTURE_FIELDS = (
    "fixture_id",
    "slot",
    "group",
    "canonical_sha256",
    "threshold_t",
    "n_qubits",
    "n_onehot",
    "n_feas",
    "p_uniform",
    "p_feasible_qaoa",
    "delta_p_f",
    "transfer_sign",
    "enrichment_ratio",
    "statevector_norm",
    "onehot_leakage",
    "qiskit_numpy_max_divergence",
    "wall_time_sec",
    "peak_rss_kib",
    "budget_spent",
    "budget_limit",
    "terminal_status",
)


def validate_fixture_result(record: dict[str, Any]) -> None:
    """Validate a single fixture outcome against schema rules."""
    if not isinstance(record, dict):
        raise SchemaValidationError("Fixture record must be a dict")

    for field in REQUIRED_FIXTURE_FIELDS:
        if field not in record:
            raise SchemaValidationError(f"Missing required fixture field: {field}")

    # Value constraints
    if record["group"] not in ("A", "B"):
        raise SchemaValidationError(f"Invalid group: {record['group']}")
    if not (1 <= record["slot"] <= 32):
        raise SchemaValidationError(f"Slot out of range: {record['slot']}")
    if record["n_qubits"] > 18:
        raise SchemaValidationError(f"Qubit bound exceeded: {record['n_qubits']} > 18")
    if record["transfer_sign"] not in ("POSITIVE", "NEGATIVE", "ZERO"):
        raise SchemaValidationError(f"Invalid transfer sign: {record['transfer_sign']}")

    # Numerical invariants
    expected_delta = record["p_feasible_qaoa"] - record["p_uniform"]
    if abs(record["delta_p_f"] - expected_delta) > 1e-9:
        raise SchemaValidationError(
            f"delta_p_f discrepancy: {record['delta_p_f']} vs {expected_delta}"
        )

    if record["budget_spent"] != 1 or record["budget_limit"] != 1:
        raise SchemaValidationError("Budget fields must reflect exactly 1 spent / 1 limit")

    if abs(record["statevector_norm"] - 1.0) > 1e-10:
        raise SchemaValidationError(f"Norm violation: {record['statevector_norm']}")
    if record["onehot_leakage"] > 1e-12:
        raise SchemaValidationError(f"Leakage violation: {record['onehot_leakage']}")
    if record["qiskit_numpy_max_divergence"] > 1e-12:
        raise SchemaValidationError(
            f"Divergence violation: {record['qiskit_numpy_max_divergence']}"
        )


def validate_campaign_results(results: dict[str, Any]) -> None:
    """Validate full Task 31D results document structure."""
    if not isinstance(results, dict):
        raise SchemaValidationError("Results document must be a dict")

    for section in ("metadata", "fixtures", "summary"):
        if section not in results:
            raise SchemaValidationError(f"Missing section: {section}")

    # Metadata validation
    meta = results["metadata"]
    for field in REQUIRED_METADATA_FIELDS:
        if field not in meta:
            raise SchemaValidationError(f"Missing required metadata field: {field}")

    # Fixture dictionary validation
    fixtures = results["fixtures"]
    if len(fixtures) != 32:
        raise SchemaValidationError(f"Expected exactly 32 fixture results, got {len(fixtures)}")

    for fix_id, f_data in fixtures.items():
        validate_fixture_result(f_data)

    # Summary validation
    summary = results["summary"]
    for s_field in (
        "total_fixtures",
        "total_evaluations_used",
        "positive_transfer_count",
        "negative_transfer_count",
        "zero_transfer_count",
        "sign_test_statistic_s",
        "primary_hypothesis_rejected",
    ):
        if s_field not in summary:
            raise SchemaValidationError(f"Missing required summary field: {s_field}")

    if summary["total_fixtures"] != 32 or summary["total_evaluations_used"] != 32:
        raise SchemaValidationError("Summary evaluation accounting mismatch")

    s = summary["sign_test_statistic_s"]
    pos_count = summary["positive_transfer_count"]
    if s != pos_count:
        raise SchemaValidationError(f"Sign test statistic S ({s}) must equal positive count ({pos_count})")
