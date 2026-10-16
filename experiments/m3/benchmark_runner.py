"""QIT Milestone M3 / Track 4 — Benchmark Runner & Execution Engine Foundation (WP6).

This module implements the deterministic experiment manifest builder and verifier
under Gate G-M3-4B preparation and Binding Contract QIT-M3-WP6-CONTRACT-01 v1.0,
following the frozen Track 4 comparison protocol:
`docs/m3/TRACK4_COMPARISON_PROTOCOL.md` (SHA-256: a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d).

Strict Constraints & Boundaries (BC-01 through BC-05):
- BC-01 (Zero Execution): No execute(), solve(), run_campaign(), simulate_mock_plan(),
  or arbitrary Callable injection. Only build_manifest() and verify_manifest() exist.
- BC-02 (Canonical Hash Scope): manifest_content_digest covers schema_version,
  algorithm_inventory, cases, fixtures_sha256, git_head, and protocol_sha256.
  Envelope fields (manifest_id, created_at_utc, manifest_content_digest) are excluded.
- BC-03 (Deep Immutability): RunManifest and RunCaseDescriptor are frozen dataclasses.
  Cases are stored in immutable tuples; no live SolverInput or mutable collections are retained.
  timeout_seconds is strictly a positive integer (canonical: 30).
- BC-04 (Identity vs Verification vs Equality): Integrity verification recomputes digest from
  canonical payload. Objects compare equal based on content digest.
- BC-05 (Structural Safety): Zero solver/oracle imports or calls; zero subprocess or network calls;
  zero file writing; ProtocolGuard default-deny boundary is preserved.
- D-WP6-01 (Approved Seed Contract): Randomized Search seed = 20271101 + 10000 * slot + repeat;
  deterministic algorithms have seed = None.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Mapping
import uuid

from experiments.m3.benchmark_harness import (
    AUTHORIZED_FIXTURES,
    BenchmarkHarnessError,
    EXPECTED_GIT_HEAD,
    EXPECTED_PROTOCOL_SHA256,
    FixtureIntegrityError,
    FixtureLoader,
    GROUP_A_FIXTURES,
    GROUP_B_FIXTURES,
    ProtocolGuard,
    ProtocolIntegrityError,
)
from experiments.m3.classical_solver_suite import (
    CANONICAL_ALGORITHMS,
    ClassicalSolverSuite,
)

# Canonical schema and planning constants
SCHEMA_VERSION: str = "1.0.0"
CANONICAL_TIMEOUT_SECONDS: int = 30
RS_SEED_BASE: int = 20271101
RS_SEED_SLOT_MULTIPLIER: int = 10000

EXPECTED_PRIMARY_COUNT: int = 416
EXPECTED_DIAGNOSTIC_COUNT: int = 480
EXPECTED_TOTAL_CASES: int = 896


# --- Exceptions ---


class BenchmarkRunnerError(BenchmarkHarnessError):
    """Base exception for benchmark runner errors."""
    pass


class ManifestIntegrityError(BenchmarkRunnerError):
    """Raised when manifest verification, hash computation, or structure check fails."""
    pass


class ManifestTamperedError(ManifestIntegrityError):
    """Raised when manifest content hash does not match recomputed canonical digest."""
    pass


class ManifestSchemaError(BenchmarkRunnerError):
    """Raised when manifest payload violates schema, types, or range boundaries."""
    pass


# --- Pure Helper Functions ---


def compute_rs_seed(slot: int, repeat: int) -> int:
    """Compute deterministic PRNG seed for Randomized Search under approved decision D-WP6-01.

    Formula: seed = 20271101 + 10000 * slot + repeat
    Rules:
    - slot: 1..32 from canonical fixture metadata.
    - repeat: 0..9 (0-indexed integer).
    """
    if type(slot) is bool or not isinstance(slot, int):
        raise TypeError(f"slot must be an integer, got {type(slot).__name__}")
    if type(repeat) is bool or not isinstance(repeat, int):
        raise TypeError(f"repeat must be an integer, got {type(repeat).__name__}")

    if not (1 <= slot <= 32):
        raise ValueError(f"slot must be in range [1, 32], got {slot}")
    if not (0 <= repeat <= 9):
        raise ValueError(f"repeat must be in range [0, 9], got {repeat}")

    return RS_SEED_BASE + RS_SEED_SLOT_MULTIPLIER * slot + repeat


def validate_canonical_json_value(val: Any) -> None:
    """Validate that value contains only JSON-safe, non-NaN, non-infinite primitive types."""
    if isinstance(val, bool):
        return
    if isinstance(val, (int, str)) or val is None:
        return
    if isinstance(val, float):
        if math.isnan(val) or math.isinf(val):
            raise ManifestSchemaError(f"Non-finite float value rejected in canonical JSON: {val}")
        return
    if isinstance(val, (list, tuple)):
        for elem in val:
            validate_canonical_json_value(elem)
        return
    if isinstance(val, (dict, Mapping)):
        for k, v in val.items():
            if not isinstance(k, str):
                raise ManifestSchemaError(f"Dictionary keys must be strings, got {type(k).__name__}")
            validate_canonical_json_value(v)
        return

    raise ManifestSchemaError(f"Unsupported type in canonical JSON payload: {type(val).__name__}")


def compute_canonical_content_digest(payload: Mapping[str, Any]) -> str:
    """Serialize payload to canonical JSON and compute SHA-256 digest.

    Enforces:
    - UTF-8 encoding.
    - sort_keys=True.
    - separators=(",", ":") (no trailing or leading whitespace).
    - ensure_ascii=False.
    - Rejection of NaN, Infinity, and non-primitive types.
    """
    validate_canonical_json_value(payload)
    try:
        raw_json = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    except Exception as exc:
        raise ManifestSchemaError(f"Failed to serialize canonical payload: {exc}") from exc

    return hashlib.sha256(raw_json.encode("utf-8")).hexdigest()


# --- Dataclasses ---


@dataclass(frozen=True)
class RunCaseDescriptor:
    """Immutable logical descriptor of a single planned benchmark case (BC-03).

    Contains strictly primitive, validated immutable values.
    """
    case_id: str
    fixture_id: str
    fixture_sha256: str
    algorithm: str
    run_type: str
    repeat_index: int
    seed: int | None
    timeout_seconds: int = CANONICAL_TIMEOUT_SECONDS

    def __post_init__(self) -> None:
        # String validations
        for field_name, val in [
            ("case_id", self.case_id),
            ("fixture_id", self.fixture_id),
            ("fixture_sha256", self.fixture_sha256),
            ("algorithm", self.algorithm),
            ("run_type", self.run_type),
        ]:
            if not isinstance(val, str) or not val.strip():
                raise ManifestSchemaError(f"{field_name} must be a non-empty string")

        if self.fixture_id not in AUTHORIZED_FIXTURES:
            raise ManifestSchemaError(f"Unauthorized fixture_id: {self.fixture_id!r}")

        if len(self.fixture_sha256) != 64 or not all(c in "0123456789abcdefABCDEF" for c in self.fixture_sha256):
            raise ManifestSchemaError(f"Invalid fixture_sha256 hex digest: {self.fixture_sha256!r}")

        if self.algorithm not in CANONICAL_ALGORITHMS:
            raise ManifestSchemaError(f"Unauthorized algorithm: {self.algorithm!r}")

        if self.run_type not in ("PRIMARY", "DIAGNOSTIC"):
            raise ManifestSchemaError(f"run_type must be 'PRIMARY' or 'DIAGNOSTIC', got {self.run_type!r}")

        # Integer validations (rejecting bool)
        if type(self.repeat_index) is bool or not isinstance(self.repeat_index, int) or self.repeat_index < 0:
            raise ManifestSchemaError(
                f"repeat_index must be a non-negative integer (not bool), got {self.repeat_index!r}"
            )

        if type(self.timeout_seconds) is bool or not isinstance(self.timeout_seconds, int) or self.timeout_seconds <= 0:
            raise ManifestSchemaError(
                f"timeout_seconds must be a positive integer (not bool), got {self.timeout_seconds!r}"
            )

        # Expected case_id format: fixture_id:algorithm:run_type:repeat_index:02d
        expected_case_id = f"{self.fixture_id}:{self.algorithm}:{self.run_type}:{self.repeat_index:02d}"
        if self.case_id != expected_case_id:
            raise ManifestSchemaError(
                f"case_id mismatch: expected {expected_case_id!r}, got {self.case_id!r}"
            )

        # Seed policy
        if self.algorithm == "randomized_search":
            if type(self.seed) is bool or not isinstance(self.seed, int):
                raise ManifestSchemaError(
                    f"Randomized Search requires an integer seed (not bool), got {self.seed!r}"
                )
            if self.seed < RS_SEED_BASE:
                raise ManifestSchemaError(f"Randomized Search seed out of expected range: {self.seed}")
        else:
            if self.seed is not None:
                raise ManifestSchemaError(
                    f"Algorithm {self.algorithm!r} must have seed=None, got {self.seed!r}"
                )

    def to_dict(self) -> dict[str, Any]:
        """Convert descriptor to canonical dictionary representation for hashing and JSON export."""
        return {
            "algorithm": self.algorithm,
            "case_id": self.case_id,
            "fixture_id": self.fixture_id,
            "fixture_sha256": self.fixture_sha256,
            "repeat_index": self.repeat_index,
            "run_type": self.run_type,
            "seed": self.seed,
            "timeout_seconds": self.timeout_seconds,
        }


@dataclass(frozen=True)
class RunManifest:
    """Immutable plan manifest for Track 4 benchmark campaign (BC-02, BC-03, BC-04).

    Separates deterministic canonical payload from non-hashed envelope fields.
    """
    manifest_id: str
    manifest_content_digest: str
    created_at_utc: str
    schema_version: str
    git_head: str
    protocol_sha256: str
    fixtures_sha256: str
    algorithm_inventory: tuple[str, ...]
    cases: tuple[RunCaseDescriptor, ...]

    def __post_init__(self) -> None:
        # String envelope validations
        for field_name, val in [
            ("manifest_id", self.manifest_id),
            ("manifest_content_digest", self.manifest_content_digest),
            ("created_at_utc", self.created_at_utc),
            ("schema_version", self.schema_version),
            ("git_head", self.git_head),
            ("protocol_sha256", self.protocol_sha256),
            ("fixtures_sha256", self.fixtures_sha256),
        ]:
            if not isinstance(val, str) or not val.strip():
                raise ManifestSchemaError(f"{field_name} must be a non-empty string")

        if self.schema_version != SCHEMA_VERSION:
            raise ManifestSchemaError(
                f"Unsupported schema_version: expected {SCHEMA_VERSION!r}, got {self.schema_version!r}"
            )

        if not isinstance(self.algorithm_inventory, tuple):
            raise ManifestSchemaError("algorithm_inventory must be an immutable tuple of strings")
        for alg in self.algorithm_inventory:
            if not isinstance(alg, str) or alg not in CANONICAL_ALGORITHMS:
                raise ManifestSchemaError(f"Invalid algorithm in inventory: {alg!r}")

        if not isinstance(self.cases, tuple):
            raise ManifestSchemaError("cases must be an immutable tuple of RunCaseDescriptor instances")
        for c in self.cases:
            if not isinstance(c, RunCaseDescriptor):
                raise ManifestSchemaError(f"Element in cases is not a RunCaseDescriptor: {type(c).__name__}")

    def canonical_payload_dict(self) -> dict[str, Any]:
        """Construct the authoritative canonical payload dictionary covered by manifest_content_digest.

        Excludes manifest_id, created_at_utc, and manifest_content_digest.
        """
        return {
            "algorithm_inventory": list(self.algorithm_inventory),
            "cases": [c.to_dict() for c in self.cases],
            "fixtures_sha256": self.fixtures_sha256,
            "git_head": self.git_head,
            "protocol_sha256": self.protocol_sha256,
            "schema_version": self.schema_version,
        }

    def to_envelope_dict(self) -> dict[str, Any]:
        """Export complete manifest as structured dictionary with envelope and payload."""
        return {
            "envelope": {
                "created_at_utc": self.created_at_utc,
                "manifest_content_digest": self.manifest_content_digest,
                "manifest_id": self.manifest_id,
            },
            "payload": self.canonical_payload_dict(),
        }

    def canonical_identity_tuple(self) -> tuple[Any, ...]:
        """Construct the immutable tuple of canonical plan contents defining logical identity (BC-04).

        Strictly excludes envelope metadata: manifest_id, created_at_utc, and declared manifest_content_digest.
        """
        return (
            self.schema_version,
            self.git_head,
            self.protocol_sha256,
            self.fixtures_sha256,
            self.algorithm_inventory,
            self.cases,
        )

    def __eq__(self, other: object) -> bool:
        """Evaluate equality based strictly on canonical plan content, ignoring envelope fields (BC-04)."""
        if not isinstance(other, RunManifest):
            return False
        return self.canonical_identity_tuple() == other.canonical_identity_tuple()

    def __hash__(self) -> int:
        """Return hash based strictly on canonical plan content (BC-04)."""
        return hash(self.canonical_identity_tuple())


# --- BenchmarkRunner ---


class BenchmarkRunner:
    """Mock-only benchmark planner and manifest verification engine (BC-01).

    Exposes STRICTLY:
    - build_manifest() -> RunManifest
    - verify_manifest(manifest: RunManifest) -> bool

    Zero execution API: No execute(), solve(), run_campaign(), or arbitrary callables.
    """

    def __init__(
        self,
        guard: ProtocolGuard | None = None,
        suite: ClassicalSolverSuite | None = None,
        loader: FixtureLoader | None = None,
    ) -> None:
        """Initialize runner under strict ProtocolGuard validation."""
        self.guard = guard or ProtocolGuard()
        self.suite = suite or ClassicalSolverSuite()
        self.loader = loader or FixtureLoader()

        # Fail closed immediately if ProtocolGuard or freeze record is invalid
        try:
            self.guard.verify_all()
        except Exception as exc:
            raise ProtocolIntegrityError(f"BenchmarkRunner rejected unverified protocol guard: {exc}") from exc

        # Verify suite algorithms match canonical definition
        suite_algs = tuple(self.suite.supported_algorithms())
        if suite_algs != CANONICAL_ALGORITHMS:
            raise ManifestSchemaError(
                f"ClassicalSolverSuite algorithms {suite_algs} mismatch canonical {CANONICAL_ALGORITHMS}"
            )

    def build_manifest(self) -> RunManifest:
        """Compile and deterministically sort all 896 canonical benchmark cases.

        Applies:
        - Canonical 32 Task 31B fixtures verification against sha256.json.
        - D-WP6-01 seed contract: seed = 20271101 + 10000 * slot + repeat.
        - Primary (416) and Diagnostic (480) cases separation.
        - Canonical ordering: (fixture_id, algorithm, run_type, repeat_index).
        - SHA-256 canonical payload digest computation.
        """
        # 1. Re-verify guard
        guard_info = self.guard.verify_all()
        protocol_sha256 = guard_info["protocol_sha256"]
        git_head = guard_info["freeze_record"]["git_head"]

        # 2. Verify and load fixtures manifest
        fixtures_manifest = self.loader.load_manifest()
        manifest_raw_bytes = self.loader.manifest_path.read_bytes()
        fixtures_sha256 = hashlib.sha256(manifest_raw_bytes).hexdigest()

        # 3. Generate 896 cases in canonical order
        cases_list: list[RunCaseDescriptor] = []
        seen_case_ids: set[str] = set()

        for fixture_id in AUTHORIZED_FIXTURES:
            if fixture_id not in fixtures_manifest:
                raise FixtureIntegrityError(f"Fixture {fixture_id} missing from fixtures manifest")

            fixture_entry = fixtures_manifest[fixture_id]
            expected_canonical_sha256 = fixture_entry.get("canonical_sha256")
            if not expected_canonical_sha256:
                raise FixtureIntegrityError(f"Fixture {fixture_id} missing canonical_sha256 in manifest")

            # Extract slot from fixture metadata (Slot 1..16 for Group A, 17..32 for Group B)
            # We determine slot deterministically from fixture index: fixture_01 -> 1, fixture_32 -> 32
            slot_idx = int(fixture_id.split("_")[1])
            if fixture_id in GROUP_A_FIXTURES:
                if not (1 <= slot_idx <= 16):
                    raise FixtureIntegrityError(f"Group A fixture {fixture_id} has invalid slot {slot_idx}")
            elif fixture_id in GROUP_B_FIXTURES:
                if not (17 <= slot_idx <= 32):
                    raise FixtureIntegrityError(f"Group B fixture {fixture_id} has invalid slot {slot_idx}")
            else:
                raise FixtureIntegrityError(f"Fixture {fixture_id} outside authorized groups")

            for algorithm in CANONICAL_ALGORITHMS:
                # Primary Cases
                if algorithm == "randomized_search":
                    # RS has R=10 primary repeats, K=4096
                    for r in range(10):
                        rs_seed = compute_rs_seed(slot=slot_idx, repeat=r)
                        case_id = f"{fixture_id}:{algorithm}:PRIMARY:{r:02d}"
                        if case_id in seen_case_ids:
                            raise ManifestIntegrityError(f"Duplicate case_id generated: {case_id}")
                        seen_case_ids.add(case_id)

                        cases_list.append(
                            RunCaseDescriptor(
                                case_id=case_id,
                                fixture_id=fixture_id,
                                fixture_sha256=expected_canonical_sha256,
                                algorithm=algorithm,
                                run_type="PRIMARY",
                                repeat_index=r,
                                seed=rs_seed,
                                timeout_seconds=CANONICAL_TIMEOUT_SECONDS,
                            )
                        )
                else:
                    # Deterministic solvers (CP-SAT, DFS, Greedy) have R=1 primary repeat, seed=None
                    case_id = f"{fixture_id}:{algorithm}:PRIMARY:00"
                    if case_id in seen_case_ids:
                        raise ManifestIntegrityError(f"Duplicate case_id generated: {case_id}")
                    seen_case_ids.add(case_id)

                    cases_list.append(
                        RunCaseDescriptor(
                            case_id=case_id,
                            fixture_id=fixture_id,
                            fixture_sha256=expected_canonical_sha256,
                            algorithm=algorithm,
                            run_type="PRIMARY",
                            repeat_index=0,
                            seed=None,
                            timeout_seconds=CANONICAL_TIMEOUT_SECONDS,
                        )
                    )

                # Diagnostic Cases (CP-SAT, DFS, Greedy have R_diag=5; RS has 0)
                if algorithm in ("cp_sat", "dfs", "greedy"):
                    for r in range(5):
                        case_id = f"{fixture_id}:{algorithm}:DIAGNOSTIC:{r:02d}"
                        if case_id in seen_case_ids:
                            raise ManifestIntegrityError(f"Duplicate case_id generated: {case_id}")
                        seen_case_ids.add(case_id)

                        cases_list.append(
                            RunCaseDescriptor(
                                case_id=case_id,
                                fixture_id=fixture_id,
                                fixture_sha256=expected_canonical_sha256,
                                algorithm=algorithm,
                                run_type="DIAGNOSTIC",
                                repeat_index=r,
                                seed=None,
                                timeout_seconds=CANONICAL_TIMEOUT_SECONDS,
                            )
                        )

        # 4. Validate total case accounting
        primary_cases = [c for c in cases_list if c.run_type == "PRIMARY"]
        diagnostic_cases = [c for c in cases_list if c.run_type == "DIAGNOSTIC"]

        if len(primary_cases) != EXPECTED_PRIMARY_COUNT:
            raise ManifestIntegrityError(
                f"Primary cases count mismatch: expected {EXPECTED_PRIMARY_COUNT}, got {len(primary_cases)}"
            )
        if len(diagnostic_cases) != EXPECTED_DIAGNOSTIC_COUNT:
            raise ManifestIntegrityError(
                f"Diagnostic cases count mismatch: expected {EXPECTED_DIAGNOSTIC_COUNT}, got {len(diagnostic_cases)}"
            )
        if len(cases_list) != EXPECTED_TOTAL_CASES:
            raise ManifestIntegrityError(
                f"Total cases count mismatch: expected {EXPECTED_TOTAL_CASES}, got {len(cases_list)}"
            )

        # 5. Canonical Sort: by (fixture_id, algorithm, run_type, repeat_index)
        # Note: 'PRIMARY' < 'DIAGNOSTIC' alphabetically, but we want PRIMARY before DIAGNOSTIC
        def canonical_sort_key(c: RunCaseDescriptor) -> tuple[str, str, int, int]:
            type_order = 0 if c.run_type == "PRIMARY" else 1
            return (c.fixture_id, c.algorithm, type_order, c.repeat_index)

        sorted_cases = tuple(sorted(cases_list, key=canonical_sort_key))

        # 6. Build canonical payload dictionary and compute content digest
        payload_dict = {
            "algorithm_inventory": list(CANONICAL_ALGORITHMS),
            "cases": [c.to_dict() for c in sorted_cases],
            "fixtures_sha256": fixtures_sha256,
            "git_head": git_head,
            "protocol_sha256": protocol_sha256,
            "schema_version": SCHEMA_VERSION,
        }

        content_digest = compute_canonical_content_digest(payload_dict)

        # 7. Construct and return immutable RunManifest
        manifest_id = f"manifest-track4-{content_digest[:16]}"
        created_at_utc = datetime.now(timezone.utc).isoformat()

        return RunManifest(
            manifest_id=manifest_id,
            manifest_content_digest=content_digest,
            created_at_utc=created_at_utc,
            schema_version=SCHEMA_VERSION,
            git_head=git_head,
            protocol_sha256=protocol_sha256,
            fixtures_sha256=fixtures_sha256,
            algorithm_inventory=CANONICAL_ALGORITHMS,
            cases=sorted_cases,
        )

    def verify_manifest(self, manifest: RunManifest) -> bool:
        """Verify the integrity, case inventory, and cryptographic content digest of a manifest.

        Fails closed (returns False or raises) if:
        - manifest is not an instance of RunManifest.
        - Schema version, git head, protocol sha256, or algorithm inventory mismatches.
        - Case count or distribution differs from 896 (416 primary, 480 diagnostic).
        - Any case violates D-WP6-01 seed rules, slot bounds, or repeat ranges.
        - Case ordering is non-canonical.
        - Recomputed SHA-256 digest differs from manifest_content_digest.
        """
        if not isinstance(manifest, RunManifest):
            return False

        if manifest.schema_version != SCHEMA_VERSION:
            return False

        if manifest.git_head != EXPECTED_GIT_HEAD:
            return False

        if manifest.protocol_sha256 != EXPECTED_PROTOCOL_SHA256:
            return False

        if manifest.algorithm_inventory != CANONICAL_ALGORITHMS:
            return False

        if len(manifest.cases) != EXPECTED_TOTAL_CASES:
            return False

        # Verify case distributions
        primary_cases = [c for c in manifest.cases if c.run_type == "PRIMARY"]
        diagnostic_cases = [c for c in manifest.cases if c.run_type == "DIAGNOSTIC"]

        if len(primary_cases) != EXPECTED_PRIMARY_COUNT or len(diagnostic_cases) != EXPECTED_DIAGNOSTIC_COUNT:
            return False

        # Verify case-by-case rules and canonical sorting
        seen_case_ids: set[str] = set()
        prev_key = None

        for c in manifest.cases:
            if not isinstance(c, RunCaseDescriptor):
                return False

            if c.case_id in seen_case_ids:
                return False
            seen_case_ids.add(c.case_id)

            # Check sort order
            type_order = 0 if c.run_type == "PRIMARY" else 1
            curr_key = (c.fixture_id, c.algorithm, type_order, c.repeat_index)
            if prev_key is not None and curr_key <= prev_key:
                return False
            prev_key = curr_key

            # Check timeout
            if c.timeout_seconds != CANONICAL_TIMEOUT_SECONDS:
                return False

            # Check slot and seed
            slot_idx = int(c.fixture_id.split("_")[1])
            if c.algorithm == "randomized_search":
                expected_seed = compute_rs_seed(slot=slot_idx, repeat=c.repeat_index)
                if c.seed != expected_seed:
                    return False
            else:
                if c.seed is not None:
                    return False

        # Recompute digest from canonical payload
        recomputed_digest = compute_canonical_content_digest(manifest.canonical_payload_dict())
        if recomputed_digest != manifest.manifest_content_digest:
            return False

        return True
