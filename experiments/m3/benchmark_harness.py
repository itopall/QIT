"""QIT Milestone M3 / Track 4 — Benchmark Harness Foundation (WP1 & WP2).

This module implements the minimal ProtocolGuard (WP1) and FixtureLoader (WP2)
under Gate G-M3-4B preparation, following the frozen Track 4 comparison protocol:
`docs/m3/TRACK4_COMPARISON_PROTOCOL.md` (SHA-256: a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d).

Strict Constraints & Boundaries:
- Fail-closed execution boundary: Execution permission is DENIED by default.
- Gate separation: Protocol freeze under Gate G-M3-4A does NOT authorize benchmark execution.
- Zero execution: No CP-SAT, DFS, Greedy, Randomized Search, QAOA circuits, Aer simulation,
  shot consumption, QPU calls, or transpilation exist in this module.
- Zero secret access: No reading, creating, modifying, or staging of authorization files or HMAC keys.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import time
from typing import Any

# Canonical repository root resolution
ROOT_DIR = Path(__file__).resolve().parents[2]

# WP1 Protocol Guard Constants
EXPECTED_PROTOCOL_REL_PATH = "docs/m3/TRACK4_COMPARISON_PROTOCOL.md"
EXPECTED_PROTOCOL_TARGET = "TRACK4_COMPARISON_PROTOCOL.md"
EXPECTED_PROTOCOL_PATH = ROOT_DIR / EXPECTED_PROTOCOL_REL_PATH
EXPECTED_PROTOCOL_SHA256 = (
    "a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d"
)

EXPECTED_FREEZE_RECORD_REL_PATH = "docs/m3/G_M3_4A_FREEZE_RECORD.md"
EXPECTED_FREEZE_RECORD_PATH = ROOT_DIR / EXPECTED_FREEZE_RECORD_REL_PATH
EXPECTED_GIT_HEAD = "a21f9c256a551dad2e891a82e019b650b317585f"
EXPECTED_GATE = "G-M3-4A / BENCHMARK_PROTOCOL_FREEZE"
EXPECTED_DECISION = "PROTOCOL_FROZEN"
EXPECTED_AUTHORIZATION = "HUMAN_APPROVED"

# WP2 Fixture Constants (Canonical 32 Task 31B fixtures)
DEFAULT_FIXTURES_DIR = ROOT_DIR / "fixtures/task31b"
DEFAULT_SHA256_MANIFEST_PATH = DEFAULT_FIXTURES_DIR / "sha256.json"

AUTHORIZED_FIXTURES: tuple[str, ...] = tuple(f"fixture_{i:02d}" for i in range(1, 33))
GROUP_A_FIXTURES: tuple[str, ...] = tuple(f"fixture_{i:02d}" for i in range(1, 17))
GROUP_B_FIXTURES: tuple[str, ...] = tuple(f"fixture_{i:02d}" for i in range(17, 33))


# --- Exceptions ---


class BenchmarkHarnessError(RuntimeError):
    """Base exception for benchmark harness errors."""
    pass


class ProtocolIntegrityError(BenchmarkHarnessError):
    """Raised when frozen protocol digest verification fails."""
    pass


class FreezeRecordIntegrityError(BenchmarkHarnessError):
    """Raised when freeze record verification fails or contains contradictory metadata."""
    pass


class ExecutionDeniedError(BenchmarkHarnessError):
    """Raised when execution is attempted without explicit G-M3-4B authorization."""
    pass


class FixtureIntegrityError(BenchmarkHarnessError):
    """Raised when fixture validation, hashes, or schema checks fail."""
    pass


# --- WP1: ProtocolGuard ---


def _validate_repository_contained_path(
    path: Path, error_cls: type[BenchmarkHarnessError], label: str
) -> Path:
    """Ensure path resolves strictly within the canonical repository root boundary.

    Rejects path traversal (..) and symlinks pointing outside the repository.
    """
    try:
        resolved = path.resolve()
        root_resolved = ROOT_DIR.resolve()
    except (ValueError, RuntimeError) as exc:
        raise error_cls(f"Invalid path traversal in {label}: {path}") from exc

    if not resolved.is_relative_to(root_resolved):
        raise error_cls(
            f"{label} resolves outside repository boundary: {path} -> {resolved}"
        )
    return path


class ProtocolGuard:
    """Enforces cryptographic freeze and authorization boundary for Track 4 comparison."""

    def __init__(
        self,
        protocol_path: Path | None = None,
        freeze_record_path: Path | None = None,
        expected_protocol_sha256: str = EXPECTED_PROTOCOL_SHA256,
        expected_git_head: str = EXPECTED_GIT_HEAD,
    ) -> None:
        proto = protocol_path or EXPECTED_PROTOCOL_PATH
        rec = freeze_record_path or EXPECTED_FREEZE_RECORD_PATH

        self.protocol_path = _validate_repository_contained_path(
            proto, ProtocolIntegrityError, "Protocol path"
        )
        self.freeze_record_path = _validate_repository_contained_path(
            rec, FreezeRecordIntegrityError, "Freeze record path"
        )
        self.expected_protocol_sha256 = expected_protocol_sha256.lower()
        self.expected_git_head = expected_git_head.lower()

    def verify_protocol_hash(self) -> str:
        """Compute and verify SHA-256 hash of the frozen protocol file.

        Fails closed with ProtocolIntegrityError if file is missing, empty, or hash mismatches.
        """
        if not self.protocol_path.exists():
            raise ProtocolIntegrityError(
                f"Protocol file missing: {self.protocol_path}"
            )

        raw_bytes = self.protocol_path.read_bytes()
        if not raw_bytes:
            raise ProtocolIntegrityError(
                f"Protocol file is empty: {self.protocol_path}"
            )

        computed_sha256 = hashlib.sha256(raw_bytes).hexdigest().lower()
        if computed_sha256 != self.expected_protocol_sha256:
            raise ProtocolIntegrityError(
                f"Protocol SHA-256 mismatch: expected {self.expected_protocol_sha256}, "
                f"got {computed_sha256}"
            )

        return computed_sha256

    def verify_freeze_record(self) -> dict[str, str]:
        """Verify the G-M3-4A freeze record metadata and consistency.

        Ensures that:
        1. Freeze record exists and is readable.
        2. Gate decision is PROTOCOL_FROZEN and authorization is HUMAN_APPROVED.
        3. Protocol path and approved SHA-256 match expected values.
        4. Next Gate status explicitly indicates NOT_AUTHORIZED for execution.
        5. Actual protocol file digest matches the freeze record statement.
        """
        if not self.freeze_record_path.exists():
            raise FreezeRecordIntegrityError(
                f"Freeze record missing: {self.freeze_record_path}"
            )

        content = self.freeze_record_path.read_text(encoding="utf-8")
        if not content.strip():
            raise FreezeRecordIntegrityError(
                f"Freeze record is empty: {self.freeze_record_path}"
            )

        # Parse key fields
        def _extract(pattern: str, error_msg: str) -> str:
            m = re.search(pattern, content)
            if not m:
                raise FreezeRecordIntegrityError(error_msg)
            return m.group(1).strip()

        gate = _extract(r"\*\*Gate:\*\*\s*`([^`]+)`", "Gate definition missing in freeze record")
        decision = _extract(r"\*\*Decision:\*\*\s*`([^`]+)`", "Decision missing in freeze record")
        auth = _extract(r"\*\*Authorization:\*\*\s*`([^`]+)`", "Authorization missing in freeze record")

        # R1: Approved Protocol Path validation
        path_matches = re.findall(r"\*\*Approved Protocol Path:\*\*", content)
        if len(path_matches) == 0:
            raise FreezeRecordIntegrityError(
                "Approved Protocol Path missing in freeze record"
            )
        if len(path_matches) > 1:
            raise FreezeRecordIntegrityError(
                f"Duplicate Approved Protocol Path field in freeze record (found {len(path_matches)})"
            )

        # Parse canonical markdown link: [`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`](TRACK4_COMPARISON_PROTOCOL.md)
        link_match = re.search(
            r"\*\*Approved Protocol Path:\*\*\s*\[`([^`]+)`\]\(([^)]+)\)",
            content,
        )
        if not link_match:
            raise FreezeRecordIntegrityError(
                "Approved Protocol Path field is malformed or not a valid canonical Markdown link"
            )

        rec_protocol_path = link_match.group(1).strip()
        rec_protocol_target = link_match.group(2).strip()

        if rec_protocol_path != EXPECTED_PROTOCOL_REL_PATH:
            raise FreezeRecordIntegrityError(
                f"Approved protocol visible path mismatch in freeze record: "
                f"expected '{EXPECTED_PROTOCOL_REL_PATH}', got '{rec_protocol_path}'"
            )
        if rec_protocol_target != EXPECTED_PROTOCOL_TARGET:
            raise FreezeRecordIntegrityError(
                f"Approved protocol link target mismatch in freeze record: "
                f"expected '{EXPECTED_PROTOCOL_TARGET}', got '{rec_protocol_target}'"
            )

        rec_sha256 = _extract(
            r"\*\*Approved Protocol SHA-256:\*\*\s*`([a-fA-F0-9]{64})`",
            "Approved protocol SHA-256 missing in freeze record",
        ).lower()
        rec_head = _extract(r"\*\*Git HEAD:\*\*\s*`([a-fA-F0-9]{40})`", "Git HEAD missing in freeze record").lower()

        if EXPECTED_GATE not in gate:
            raise FreezeRecordIntegrityError(
                f"Gate mismatch in freeze record: expected {EXPECTED_GATE}, got {gate}"
            )
        if decision != EXPECTED_DECISION:
            raise FreezeRecordIntegrityError(
                f"Decision mismatch in freeze record: expected {EXPECTED_DECISION}, got {decision}"
            )
        if auth != EXPECTED_AUTHORIZATION:
            raise FreezeRecordIntegrityError(
                f"Authorization mismatch in freeze record: expected {EXPECTED_AUTHORIZATION}, got {auth}"
            )
        if rec_sha256 != self.expected_protocol_sha256:
            raise FreezeRecordIntegrityError(
                f"Approved protocol SHA-256 mismatch in freeze record: "
                f"expected {self.expected_protocol_sha256}, got {rec_sha256}"
            )
        if rec_head != self.expected_git_head:
            raise FreezeRecordIntegrityError(
                f"Git HEAD mismatch in freeze record: expected {self.expected_git_head}, got {rec_head}"
            )

        # Verify next gate execution authorization is explicitly NOT_AUTHORIZED
        next_auth_match = re.search(
            r"\*\*Execution Authorization for Next Gate:\*\*\s*Strictly\s*\*\*`([^`]+)`\*\*",
            content,
        )
        if not next_auth_match or next_auth_match.group(1).strip() != "NOT_AUTHORIZED":
            raise FreezeRecordIntegrityError(
                "Freeze record does not explicitly mandate NOT_AUTHORIZED for next gate execution"
            )

        # Also confirm physical protocol file matches
        actual_protocol_sha256 = self.verify_protocol_hash()
        if actual_protocol_sha256 != rec_sha256:
            raise FreezeRecordIntegrityError(
                f"Physical protocol hash ({actual_protocol_sha256}) differs from "
                f"freeze record hash ({rec_sha256})"
            )

        return {
            "gate": gate,
            "decision": decision,
            "authorization": auth,
            "approved_protocol_path": rec_protocol_path,
            "approved_protocol_sha256": rec_sha256,
            "git_head": rec_head,
            "next_gate_authorization": "NOT_AUTHORIZED",
        }

    def verify_all(self) -> dict[str, Any]:
        """Perform full protocol and freeze integrity verification."""
        protocol_hash = self.verify_protocol_hash()
        record_info = self.verify_freeze_record()
        return {
            "status": "PASS",
            "protocol_sha256": protocol_hash,
            "freeze_record": record_info,
        }

    def check_execution_authorization(self, capability: Any | None = None) -> None:
        """Enforce default-deny execution boundary.

        Protocol freeze under G-M3-4A does NOT grant benchmark execution authorization.
        Without valid G-M3-4B capability, always raises ExecutionDeniedError.
        """
        if capability is None:
            raise ExecutionDeniedError(
                "Benchmark execution is DENIED by default. Gate G-M3-4A (PROTOCOL_FROZEN) "
                "authorizes protocol definition only. Actual benchmark, solver, Aer, or QPU "
                "execution strictly requires separate human authorization under Gate G-M3-4B."
            )
        # In WP1/WP2, execution authorization is not yet wired or granted
        raise ExecutionDeniedError(
            "Benchmark execution capability verification not yet active in WP1/WP2 scope."
        )


class IsolatedTestProtocolGuard(ProtocolGuard):
    """Narrow test-helper interface for isolated negative/mock testing ONLY.

    Permits temporary test-directory paths (such as pytest tmp_path) to test
    tampering, malformed metadata, and failure modes while preserving 100% of
    cryptographic SHA-256 verification, freeze record consistency checks, and
    fail-closed execution denial.

    Strict Security Boundaries:
    - Strictly cannot grant execution authorization (check_execution_authorization
      unconditionally raises ExecutionDeniedError).
    - Never accesses or creates production authorization.json or HMAC keys.
    - Does not alter production ProtocolGuard path containment.
    """

    def __init__(
        self,
        protocol_path: Path | None = None,
        freeze_record_path: Path | None = None,
        expected_protocol_sha256: str = EXPECTED_PROTOCOL_SHA256,
        expected_git_head: str = EXPECTED_GIT_HEAD,
    ) -> None:
        self.protocol_path = protocol_path or EXPECTED_PROTOCOL_PATH
        self.freeze_record_path = freeze_record_path or EXPECTED_FREEZE_RECORD_PATH
        self.expected_protocol_sha256 = expected_protocol_sha256.lower()
        self.expected_git_head = expected_git_head.lower()


# --- WP2: FixtureLoader & C1 Measurement ---


@dataclass(frozen=True)
class SolverInput:
    """Isolated, read-only problem data presented to classical solvers.

    Strictly excludes optimization solutions, oracle results, seeds,
    and metadata that could leak feasibility or search direction.
    """
    fixture_id: str
    problem: dict[str, Any]
    threshold_T: int


@dataclass(frozen=True)
class C1Measurement:
    """Monotonic wall-clock measurement for C1 data loading and preparation.

    Follows Track 4 Cost Accounting:
    C1 = Problem Loading & Representation (parsing JSON fixtures, building
         internal data structures).
    """
    fixture_id: str
    duration_ns: int
    duration_s: float
    time_unit: str
    timestamp_monotonic_start_ns: int
    timestamp_monotonic_end_ns: int
    solver_input: SolverInput


class FixtureLoader:
    """Loads and validates frozen Task 31B fixtures without mutation or oracle leakage."""

    def __init__(
        self,
        fixtures_dir: Path | None = None,
        manifest_path: Path | None = None,
    ) -> None:
        self.fixtures_dir = fixtures_dir or DEFAULT_FIXTURES_DIR
        self.manifest_path = manifest_path or (
            self.fixtures_dir / "sha256.json"
            if fixtures_dir
            else DEFAULT_SHA256_MANIFEST_PATH
        )

    def load_manifest(self) -> dict[str, Any]:
        """Load and validate sha256.json manifest."""
        if not self.manifest_path.exists():
            raise FixtureIntegrityError(f"Manifest missing: {self.manifest_path}")

        try:
            content = self.manifest_path.read_text(encoding="utf-8")
            manifest = json.loads(content)
        except Exception as exc:
            raise FixtureIntegrityError(
                f"Manifest JSON corrupt at {self.manifest_path}: {exc}"
            ) from exc

        if not isinstance(manifest, dict):
            raise FixtureIntegrityError(f"Manifest must be a JSON object: {self.manifest_path}")

        return manifest

    def load_single_fixture(self, fixture_id: str) -> dict[str, Any]:
        """Load and validate a single canonical fixture against manifest.

        Performs:
        - Fixture ID authorization check.
        - File existence check.
        - Raw byte SHA-256 verification against manifest.
        - Canonical JSON serialization SHA-256 verification against manifest.
        - Schema check (problem, threshold_T, metadata).
        - Group and slot consistency check.
        """
        if fixture_id not in AUTHORIZED_FIXTURES:
            raise FixtureIntegrityError(f"Unauthorized fixture requested: {fixture_id}")

        cpath = self.fixtures_dir / fixture_id / "canonical.json"
        if not cpath.exists():
            raise FixtureIntegrityError(f"Fixture canonical file missing: {cpath}")

        raw_bytes = cpath.read_bytes()
        raw_hash = hashlib.sha256(raw_bytes).hexdigest()

        try:
            payload = json.loads(raw_bytes.decode("utf-8"))
        except Exception as exc:
            raise FixtureIntegrityError(f"Corrupted JSON in {fixture_id}: {exc}") from exc

        if not isinstance(payload, dict):
            raise FixtureIntegrityError(f"Payload for {fixture_id} must be a dict")

        for req_key in ("problem", "threshold_T", "metadata"):
            if req_key not in payload:
                raise FixtureIntegrityError(f"Missing required key '{req_key}' in {fixture_id}")

        if not isinstance(payload["problem"], dict):
            raise FixtureIntegrityError(f"Key 'problem' must be a dict in {fixture_id}")
        if not isinstance(payload["threshold_T"], (int, float)):
            raise FixtureIntegrityError(f"Key 'threshold_T' must be numeric in {fixture_id}")
        if not isinstance(payload["metadata"], dict):
            raise FixtureIntegrityError(f"Key 'metadata' must be a dict in {fixture_id}")

        # Compute canonical serialization hash
        canonical_bytes = json.dumps(
            payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        canonical_hash = hashlib.sha256(canonical_bytes).hexdigest()

        manifest = self.load_manifest()
        if fixture_id not in manifest:
            raise FixtureIntegrityError(f"Fixture {fixture_id} missing from manifest")

        expected_file_hash = manifest[fixture_id].get("files", {}).get("canonical.json")
        expected_canonical_hash = manifest[fixture_id].get("canonical_sha256")

        if raw_hash != expected_file_hash:
            raise FixtureIntegrityError(
                f"File hash mismatch for {fixture_id}: expected {expected_file_hash}, got {raw_hash}"
            )
        if canonical_hash != expected_canonical_hash:
            raise FixtureIntegrityError(
                f"Canonical hash mismatch for {fixture_id}: expected {expected_canonical_hash}, got {canonical_hash}"
            )

        meta = payload["metadata"]
        slot = meta.get("slot")
        group = meta.get("group")
        if fixture_id in GROUP_A_FIXTURES:
            if group != "A" or slot not in range(1, 17):
                raise FixtureIntegrityError(
                    f"Group A metadata mismatch in {fixture_id}: group={group}, slot={slot}"
                )
        elif fixture_id in GROUP_B_FIXTURES:
            if group != "B" or slot not in range(17, 33):
                raise FixtureIntegrityError(
                    f"Group B metadata mismatch in {fixture_id}: group={group}, slot={slot}"
                )

        return copy.deepcopy(payload)

    def get_solver_input(self, fixture_id: str) -> SolverInput:
        """Extract sanitized problem instance for classical solvers.

        Leaves out metadata and oracle solutions to prevent any data leakage.
        """
        payload = self.load_single_fixture(fixture_id)
        return SolverInput(
            fixture_id=fixture_id,
            problem=copy.deepcopy(payload["problem"]),
            threshold_T=int(payload["threshold_T"]),
        )

    def measure_c1_loading(self, fixture_id: str) -> C1Measurement:
        """Measure C1 data loading and representation time using monotonic clock."""
        start_ns = time.perf_counter_ns()
        solver_input = self.get_solver_input(fixture_id)
        end_ns = time.perf_counter_ns()

        duration_ns = end_ns - start_ns
        duration_s = duration_ns / 1_000_000_000.0

        return C1Measurement(
            fixture_id=fixture_id,
            duration_ns=duration_ns,
            duration_s=duration_s,
            time_unit="nanoseconds",
            timestamp_monotonic_start_ns=start_ns,
            timestamp_monotonic_end_ns=end_ns,
            solver_input=solver_input,
        )

    def load_all_fixtures(self) -> dict[str, SolverInput]:
        """Load and validate all 32 canonical fixtures in strict canonical order."""
        manifest = self.load_manifest()

        # Check for unexpected or missing fixtures in manifest
        manifest_keys = set(manifest.keys())
        authorized_set = set(AUTHORIZED_FIXTURES)
        if manifest_keys != authorized_set:
            unexpected = manifest_keys - authorized_set
            missing = authorized_set - manifest_keys
            raise FixtureIntegrityError(
                f"Manifest fixture set mismatch: unexpected={unexpected}, missing={missing}"
            )

        fixtures: dict[str, SolverInput] = {}
        for fixture_id in AUTHORIZED_FIXTURES:
            fixtures[fixture_id] = self.get_solver_input(fixture_id)

        if len(fixtures) != 32:
            raise FixtureIntegrityError(
                f"Expected exactly 32 fixtures, successfully loaded {len(fixtures)}"
            )

        return fixtures
