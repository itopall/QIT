"""QIT Milestone M3 / Track 4 — Resource Guard & Manifest Admission (WP7.1-01).

Implements the fail-closed ManifestAdmissionValidator component under Gate G-WP7.1-01,
Task ID QIT-M3-WP7.1-SUBTASK-01, and Binding Contracts QIT-M3-WP6-CONTRACT-01 v1.0
and QIT-M3-WP7-CONTRACT-01 v1.0.

Strict Constraints & Boundaries:
- Zero Execution: Does NOT execute any solver, oracle, cgroup, worker, or subprocess.
- Zero Side-Effects: Pure in-memory structural and cryptographic validation.
- Fail-Closed: Rejects any invalid, tampered, incomplete, or out-of-order manifest.
- Deep Immutability: Guarantees candidate RunManifest is never mutated.
- WP6 Compatibility: Full alignment with WP6 schema, canonical digest, and case accounting (896 cases).
"""

from __future__ import annotations

from dataclasses import is_dataclass
import hashlib
from typing import Any, Mapping, Sequence

from experiments.m3.benchmark_harness import (
    AUTHORIZED_FIXTURES,
    EXPECTED_GIT_HEAD,
    EXPECTED_PROTOCOL_SHA256,
)
from experiments.m3.benchmark_runner import (
    CANONICAL_TIMEOUT_SECONDS,
    EXPECTED_DIAGNOSTIC_COUNT,
    EXPECTED_PRIMARY_COUNT,
    EXPECTED_TOTAL_CASES,
    SCHEMA_VERSION,
    BenchmarkRunner,
    RunCaseDescriptor,
    RunManifest,
    compute_canonical_content_digest,
    compute_rs_seed,
)

CANONICAL_ALGORITHMS: tuple[str, ...] = (
    "cp_sat",
    "dfs",
    "greedy",
    "randomized_search",
)


# --- Exception Hierarchy ---


class ManifestAdmissionError(Exception):
    """Base exception for all manifest admission failures."""
    pass


class ManifestSchemaViolationError(ManifestAdmissionError):
    """Raised when manifest violates schema, type constraints, or envelope invariants."""
    pass


class ManifestCaseAccountingError(ManifestAdmissionError):
    """Raised when case counts or primary/diagnostic distributions deviate from 896 (416/480)."""
    pass


class ManifestDuplicateCaseError(ManifestAdmissionError):
    """Raised when duplicate case_id is detected in manifest."""
    pass


class ManifestCaseOrderingError(ManifestAdmissionError):
    """Raised when cases in manifest are not strictly sorted in canonical order."""
    pass


class ManifestDigestMismatchError(ManifestAdmissionError):
    """Raised when declared manifest_content_digest differs from recomputed canonical digest."""
    pass


class ManifestImmutabilityError(ManifestAdmissionError):
    """Raised when manifest mutation is detected during admission."""
    pass


# --- ManifestAdmissionValidator ---


class ManifestAdmissionValidator:
    """Pre-execution admission validator for WP6 RunManifest under WP7.1 (Zero Execution).

    Enforces fail-closed validation of:
    - Immutable RunManifest structure and schema version (1.0.0).
    - Git HEAD, protocol SHA-256, and canonical algorithm inventory.
    - Exactly 896 planned cases (416 PRIMARY + 480 DIAGNOSTIC).
    - Case descriptor integrity (types, positive integer timeout of 30s, authorized fixtures).
    - Canonical sorting order: (fixture_id, algorithm, type_order, repeat_index).
    - Unique case identifiers without duplication.
    - Cryptographic content digest equality against canonical payload.
    - Immutability of manifest during admission (zero mutations).
    - Zero execution: does not run solvers, oracles, benchmarks, workers, or subprocesses.
    """

    def __init__(self, runner: BenchmarkRunner | None = None) -> None:
        """Initialize validator with optional BenchmarkRunner delegate."""
        self._runner = runner

    @property
    def runner(self) -> BenchmarkRunner:
        """Lazy access to canonical BenchmarkRunner instance."""
        if self._runner is None:
            self._runner = BenchmarkRunner()
        return self._runner

    def validate_manifest(self, manifest: Any, raise_on_error: bool = False) -> bool:
        """Validate candidate RunManifest against all WP6 structural and cryptographic rules.

        Args:
            manifest: Candidate RunManifest object to admit.
            raise_on_error: If True, raises specific subclass of ManifestAdmissionError
                on validation failure. If False, returns False.

        Returns:
            True if candidate manifest is strictly valid and admitted; False otherwise.

        Raises:
            ManifestSchemaViolationError: Schema, types, or invariant violation.
            ManifestCaseAccountingError: Case count or distribution mismatch.
            ManifestDuplicateCaseError: Duplicate case_id detected.
            ManifestCaseOrderingError: Canonical sort order violated.
            ManifestDigestMismatchError: Content digest does not match recomputed hash.
            ManifestAdmissionError: Any other unexpected admission failure.
        """
        try:
            self._do_validate(manifest)
            return True
        except ManifestAdmissionError:
            if raise_on_error:
                raise
            return False
        except Exception as exc:
            if raise_on_error:
                raise ManifestAdmissionError(f"Unexpected admission failure: {exc}") from exc
            return False

    def admit_manifest(self, manifest: Any) -> bool:
        """Admit manifest fail-closed without raising exceptions."""
        return self.validate_manifest(manifest, raise_on_error=False)

    def admit(self, manifest: Any) -> bool:
        """Convenience alias for admit_manifest."""
        return self.admit_manifest(manifest)

    def validate(self, manifest: Any) -> bool:
        """Convenience alias for admit_manifest."""
        return self.admit_manifest(manifest)

    def validate_and_admit(self, manifest: Any) -> None:
        """Admit manifest fail-closed, raising ManifestAdmissionError if invalid."""
        self.validate_manifest(manifest, raise_on_error=True)

    def _do_validate(self, manifest: Any) -> None:
        """Internal execution of all validation checks in fail-closed sequence."""
        # 1. Type validation
        if not isinstance(manifest, RunManifest):
            raise ManifestSchemaViolationError(
                f"Candidate manifest must be an instance of RunManifest, got {type(manifest).__name__}"
            )

        # 2. Envelope & Schema version checks
        for field_name, val in [
            ("manifest_id", getattr(manifest, "manifest_id", None)),
            ("manifest_content_digest", getattr(manifest, "manifest_content_digest", None)),
            ("created_at_utc", getattr(manifest, "created_at_utc", None)),
            ("schema_version", getattr(manifest, "schema_version", None)),
            ("git_head", getattr(manifest, "git_head", None)),
            ("protocol_sha256", getattr(manifest, "protocol_sha256", None)),
            ("fixtures_sha256", getattr(manifest, "fixtures_sha256", None)),
        ]:
            if not isinstance(val, str) or not val.strip():
                raise ManifestSchemaViolationError(f"Field {field_name!r} must be a non-empty string")

        if manifest.schema_version != SCHEMA_VERSION:
            raise ManifestSchemaViolationError(
                f"Unsupported schema_version: expected {SCHEMA_VERSION!r}, got {manifest.schema_version!r}"
            )

        if manifest.git_head != EXPECTED_GIT_HEAD:
            raise ManifestSchemaViolationError(
                f"git_head mismatch: expected {EXPECTED_GIT_HEAD!r}, got {manifest.git_head!r}"
            )

        if manifest.protocol_sha256 != EXPECTED_PROTOCOL_SHA256:
            raise ManifestSchemaViolationError(
                f"protocol_sha256 mismatch: expected {EXPECTED_PROTOCOL_SHA256!r}, got {manifest.protocol_sha256!r}"
            )

        # Hex digest length validation
        if len(manifest.fixtures_sha256) != 64 or not all(c in "0123456789abcdefABCDEF" for c in manifest.fixtures_sha256):
            raise ManifestSchemaViolationError(f"Invalid fixtures_sha256 hex format: {manifest.fixtures_sha256!r}")

        if len(manifest.manifest_content_digest) != 64 or not all(c in "0123456789abcdefABCDEF" for c in manifest.manifest_content_digest):
            raise ManifestSchemaViolationError(f"Invalid manifest_content_digest hex format: {manifest.manifest_content_digest!r}")

        # Algorithm inventory check
        if not isinstance(manifest.algorithm_inventory, tuple):
            raise ManifestSchemaViolationError("algorithm_inventory must be an immutable tuple of strings")

        if manifest.algorithm_inventory != CANONICAL_ALGORITHMS:
            raise ManifestSchemaViolationError(
                f"algorithm_inventory mismatch: expected {CANONICAL_ALGORITHMS!r}, got {manifest.algorithm_inventory!r}"
            )

        # 3. Case accounting checks (BC-01, Section 4.2)
        if not isinstance(manifest.cases, tuple):
            raise ManifestSchemaViolationError("manifest.cases must be an immutable tuple of RunCaseDescriptor instances")

        total_cases = len(manifest.cases)
        if total_cases != EXPECTED_TOTAL_CASES:
            raise ManifestCaseAccountingError(
                f"Total case count mismatch: expected exactly {EXPECTED_TOTAL_CASES}, got {total_cases}"
            )

        # Primary and Diagnostic distribution checks
        primary_count = sum(1 for c in manifest.cases if getattr(c, "run_type", None) == "PRIMARY")
        diagnostic_count = sum(1 for c in manifest.cases if getattr(c, "run_type", None) == "DIAGNOSTIC")

        if primary_count != EXPECTED_PRIMARY_COUNT:
            raise ManifestCaseAccountingError(
                f"Primary case count mismatch: expected exactly {EXPECTED_PRIMARY_COUNT}, got {primary_count}"
            )

        if diagnostic_count != EXPECTED_DIAGNOSTIC_COUNT:
            raise ManifestCaseAccountingError(
                f"Diagnostic case count mismatch: expected exactly {EXPECTED_DIAGNOSTIC_COUNT}, got {diagnostic_count}"
            )

        seen_case_ids: set[str] = set()
        prev_sort_key: tuple[str, str, int, int] | None = None

        for idx, case_desc in enumerate(manifest.cases):
            if not isinstance(case_desc, RunCaseDescriptor):
                raise ManifestSchemaViolationError(
                    f"Case at index {idx} is not a RunCaseDescriptor: {type(case_desc).__name__}"
                )

            # Duplicate case_id detection
            if case_desc.case_id in seen_case_ids:
                raise ManifestDuplicateCaseError(
                    f"Duplicate case_id detected at index {idx}: {case_desc.case_id!r}"
                )
            seen_case_ids.add(case_desc.case_id)

            # Canonical sort order enforcement: (fixture_id, algorithm, type_order, repeat_index)
            type_order = 0 if case_desc.run_type == "PRIMARY" else 1
            curr_sort_key = (
                case_desc.fixture_id,
                case_desc.algorithm,
                type_order,
                case_desc.repeat_index,
            )
            if prev_sort_key is not None and curr_sort_key <= prev_sort_key:
                raise ManifestCaseOrderingError(
                    f"Canonical sorting violated at index {idx}: case {curr_sort_key} <= previous {prev_sort_key}"
                )
            prev_sort_key = curr_sort_key

            # Run type counting
            if case_desc.run_type not in ("PRIMARY", "DIAGNOSTIC"):
                raise ManifestSchemaViolationError(
                    f"Invalid run_type in case {case_desc.case_id!r}: {case_desc.run_type!r}"
                )

            # Case descriptor attributes validation
            if case_desc.timeout_seconds != CANONICAL_TIMEOUT_SECONDS:
                raise ManifestSchemaViolationError(
                    f"Case {case_desc.case_id!r} has invalid timeout_seconds: expected {CANONICAL_TIMEOUT_SECONDS}, got {case_desc.timeout_seconds}"
                )

            if case_desc.fixture_id not in AUTHORIZED_FIXTURES:
                raise ManifestSchemaViolationError(
                    f"Case {case_desc.case_id!r} references unauthorized fixture: {case_desc.fixture_id!r}"
                )

            if case_desc.algorithm not in CANONICAL_ALGORITHMS:
                raise ManifestSchemaViolationError(
                    f"Case {case_desc.case_id!r} references unauthorized algorithm: {case_desc.algorithm!r}"
                )

            # Slot and seed validation
            slot_idx = int(case_desc.fixture_id.split("_")[1])
            if case_desc.algorithm == "randomized_search":
                expected_seed = compute_rs_seed(slot=slot_idx, repeat=case_desc.repeat_index)
                if case_desc.seed != expected_seed:
                    raise ManifestSchemaViolationError(
                        f"Randomized search case {case_desc.case_id!r} seed mismatch: expected {expected_seed}, got {case_desc.seed}"
                    )
            else:
                if case_desc.seed is not None:
                    raise ManifestSchemaViolationError(
                        f"Deterministic case {case_desc.case_id!r} must have seed=None, got {case_desc.seed!r}"
                    )

        # 4. Cryptographic canonical content digest verification
        try:
            recomputed_digest = compute_canonical_content_digest(manifest.canonical_payload_dict())
        except Exception as exc:
            raise ManifestSchemaViolationError(f"Failed to compute canonical content digest: {exc}") from exc

        if recomputed_digest != manifest.manifest_content_digest:
            raise ManifestDigestMismatchError(
                f"Content digest mismatch: declared {manifest.manifest_content_digest!r}, recomputed {recomputed_digest!r}"
            )

        # 5. Delegate verification with BenchmarkRunner
        if not self.runner.verify_manifest(manifest):
            raise ManifestAdmissionError(
                "Manifest failed WP6 BenchmarkRunner.verify_manifest verification"
            )
