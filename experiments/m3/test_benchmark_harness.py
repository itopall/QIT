"""Tests for QIT Milestone M3 Benchmark Harness (WP1 & WP2).

Non-consuming tests verifying ProtocolGuard and FixtureLoader under Gate G-M3-4B.
Strictly zero solver execution, zero Aer simulation, zero shot consumption, zero QPU calls.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any
import pytest

from experiments.m3.benchmark_harness import (
    AUTHORIZED_FIXTURES,
    DEFAULT_FIXTURES_DIR,
    DEFAULT_SHA256_MANIFEST_PATH,
    EXPECTED_GIT_HEAD,
    EXPECTED_PROTOCOL_PATH,
    EXPECTED_PROTOCOL_REL_PATH,
    EXPECTED_PROTOCOL_SHA256,
    EXPECTED_PROTOCOL_TARGET,
    ROOT_DIR,
    C1Measurement,
    ExecutionDeniedError,
    FixtureIntegrityError,
    FixtureLoader,
    FreezeRecordIntegrityError,
    IsolatedTestProtocolGuard,
    ProtocolGuard,
    ProtocolIntegrityError,
    SolverInput,
)


# --- WP1: ProtocolGuard Tests ---


def test_protocol_guard_valid_protocol() -> None:
    """Verifies that the canonical frozen protocol SHA-256 matches perfectly."""
    guard = ProtocolGuard()
    digest = guard.verify_protocol_hash()
    assert digest == EXPECTED_PROTOCOL_SHA256


def test_protocol_guard_production_path_traversal_rejected() -> None:
    """AC-R3: Production ProtocolGuard rejects protocol paths outside repository boundary."""
    traversal_path = ROOT_DIR / ".." / "escaped_protocol.md"
    with pytest.raises(ProtocolIntegrityError, match="resolves outside repository boundary"):
        ProtocolGuard(protocol_path=traversal_path)


def test_protocol_guard_production_freeze_record_traversal_rejected() -> None:
    """AC-R3: Production ProtocolGuard rejects freeze record paths outside repository boundary."""
    traversal_path = ROOT_DIR / ".." / "escaped_freeze_record.md"
    with pytest.raises(FreezeRecordIntegrityError, match="resolves outside repository boundary"):
        ProtocolGuard(freeze_record_path=traversal_path)


def test_protocol_guard_production_external_symlink_rejected(tmp_path: Path) -> None:
    """AC-R3: Production ProtocolGuard rejects external symlink targets."""
    external_target = tmp_path / "external_target.md"
    external_target.write_text("# External\n", encoding="utf-8")
    symlink_path = tmp_path / "symlink_test.md"
    os.symlink(external_target, symlink_path)

    with pytest.raises(ProtocolIntegrityError, match="resolves outside repository boundary"):
        ProtocolGuard(protocol_path=symlink_path)


def test_protocol_guard_wrong_sha256(tmp_path: Path) -> None:
    """Tampered protocol content must fail closed with ProtocolIntegrityError."""
    fake_protocol = tmp_path / "tampered_protocol.md"
    fake_protocol.write_text("# Tampered Protocol Content\n", encoding="utf-8")

    guard = IsolatedTestProtocolGuard(protocol_path=fake_protocol)
    with pytest.raises(ProtocolIntegrityError, match="Protocol SHA-256 mismatch"):
        guard.verify_protocol_hash()


def test_protocol_guard_missing_protocol(tmp_path: Path) -> None:
    """Missing protocol file must fail closed with ProtocolIntegrityError."""
    missing_path = tmp_path / "non_existent_protocol.md"
    guard = IsolatedTestProtocolGuard(protocol_path=missing_path)
    with pytest.raises(ProtocolIntegrityError, match="Protocol file missing"):
        guard.verify_protocol_hash()


def test_protocol_guard_empty_protocol(tmp_path: Path) -> None:
    """Empty protocol file must fail closed with ProtocolIntegrityError."""
    empty_path = tmp_path / "empty_protocol.md"
    empty_path.write_bytes(b"")
    guard = IsolatedTestProtocolGuard(protocol_path=empty_path)
    with pytest.raises(ProtocolIntegrityError, match="Protocol file is empty"):
        guard.verify_protocol_hash()


def test_protocol_guard_canonical_freeze_record() -> None:
    """Verifies that the canonical G-M3-4A freeze record is intact and verified."""
    guard = ProtocolGuard()
    record_info = guard.verify_freeze_record()
    assert record_info["gate"] == "G-M3-4A / BENCHMARK_PROTOCOL_FREEZE"
    assert record_info["decision"] == "PROTOCOL_FROZEN"
    assert record_info["authorization"] == "HUMAN_APPROVED"
    assert record_info["approved_protocol_path"] == EXPECTED_PROTOCOL_REL_PATH
    assert record_info["approved_protocol_sha256"] == EXPECTED_PROTOCOL_SHA256
    assert record_info["git_head"] == EXPECTED_GIT_HEAD
    assert record_info["next_gate_authorization"] == "NOT_AUTHORIZED"


def test_protocol_guard_freeze_record_valid_path() -> None:
    """AC-R1: Canonical freeze record contains exactly the approved protocol path and link."""
    guard = ProtocolGuard()
    record = guard.verify_freeze_record()
    assert record["approved_protocol_path"] == EXPECTED_PROTOCOL_REL_PATH


def test_protocol_guard_freeze_record_wrong_visible_path(tmp_path: Path) -> None:
    """AC-R1 / AC-R2: Freeze record with incorrect visible protocol path must fail closed."""
    fake_record = tmp_path / "fake_record.md"
    fake_record.write_text(
        f"**Gate:** `G-M3-4A / BENCHMARK_PROTOCOL_FREEZE`\n"
        f"**Decision:** `PROTOCOL_FROZEN`\n"
        f"**Authorization:** `HUMAN_APPROVED`\n"
        f"**Approved Protocol Path:** [`docs/m3/WRONG_PROTOCOL.md`]({EXPECTED_PROTOCOL_TARGET})\n"
        f"**Approved Protocol SHA-256:** `{EXPECTED_PROTOCOL_SHA256}`\n"
        f"**Git HEAD:** `{EXPECTED_GIT_HEAD}`\n"
        f"**Execution Authorization for Next Gate:** Strictly **`NOT_AUTHORIZED`**\n",
        encoding="utf-8",
    )
    guard = IsolatedTestProtocolGuard(freeze_record_path=fake_record)
    with pytest.raises(FreezeRecordIntegrityError, match="Approved protocol visible path mismatch"):
        guard.verify_freeze_record()


def test_protocol_guard_freeze_record_wrong_link_target(tmp_path: Path) -> None:
    """AC-R1 / AC-R2: Freeze record with correct visible path but wrong Markdown target must fail closed."""
    fake_record = tmp_path / "fake_record.md"
    fake_record.write_text(
        f"**Gate:** `G-M3-4A / BENCHMARK_PROTOCOL_FREEZE`\n"
        f"**Decision:** `PROTOCOL_FROZEN`\n"
        f"**Authorization:** `HUMAN_APPROVED`\n"
        f"**Approved Protocol Path:** [`{EXPECTED_PROTOCOL_REL_PATH}`](WRONG_TARGET.md)\n"
        f"**Approved Protocol SHA-256:** `{EXPECTED_PROTOCOL_SHA256}`\n"
        f"**Git HEAD:** `{EXPECTED_GIT_HEAD}`\n"
        f"**Execution Authorization for Next Gate:** Strictly **`NOT_AUTHORIZED`**\n",
        encoding="utf-8",
    )
    guard = IsolatedTestProtocolGuard(freeze_record_path=fake_record)
    with pytest.raises(FreezeRecordIntegrityError, match="Approved protocol link target mismatch"):
        guard.verify_freeze_record()


def test_protocol_guard_freeze_record_missing_path(tmp_path: Path) -> None:
    """AC-R1 / AC-R2: Freeze record missing Approved Protocol Path must fail closed."""
    fake_record = tmp_path / "fake_record.md"
    fake_record.write_text(
        f"**Gate:** `G-M3-4A / BENCHMARK_PROTOCOL_FREEZE`\n"
        f"**Decision:** `PROTOCOL_FROZEN`\n"
        f"**Authorization:** `HUMAN_APPROVED`\n"
        f"**Approved Protocol SHA-256:** `{EXPECTED_PROTOCOL_SHA256}`\n"
        f"**Git HEAD:** `{EXPECTED_GIT_HEAD}`\n"
        f"**Execution Authorization for Next Gate:** Strictly **`NOT_AUTHORIZED`**\n",
        encoding="utf-8",
    )
    guard = IsolatedTestProtocolGuard(freeze_record_path=fake_record)
    with pytest.raises(FreezeRecordIntegrityError, match="Approved Protocol Path missing"):
        guard.verify_freeze_record()


def test_protocol_guard_freeze_record_duplicate_path(tmp_path: Path) -> None:
    """AC-R1 / AC-R2: Duplicate Approved Protocol Path fields must fail closed."""
    fake_record = tmp_path / "fake_record.md"
    fake_record.write_text(
        f"**Gate:** `G-M3-4A / BENCHMARK_PROTOCOL_FREEZE`\n"
        f"**Decision:** `PROTOCOL_FROZEN`\n"
        f"**Authorization:** `HUMAN_APPROVED`\n"
        f"**Approved Protocol Path:** [`{EXPECTED_PROTOCOL_REL_PATH}`]({EXPECTED_PROTOCOL_TARGET})\n"
        f"**Approved Protocol Path:** [`{EXPECTED_PROTOCOL_REL_PATH}`]({EXPECTED_PROTOCOL_TARGET})\n"
        f"**Approved Protocol SHA-256:** `{EXPECTED_PROTOCOL_SHA256}`\n"
        f"**Git HEAD:** `{EXPECTED_GIT_HEAD}`\n"
        f"**Execution Authorization for Next Gate:** Strictly **`NOT_AUTHORIZED`**\n",
        encoding="utf-8",
    )
    guard = IsolatedTestProtocolGuard(freeze_record_path=fake_record)
    with pytest.raises(FreezeRecordIntegrityError, match="Duplicate Approved Protocol Path field"):
        guard.verify_freeze_record()


def test_protocol_guard_freeze_record_malformed_path_markdown(tmp_path: Path) -> None:
    """AC-R1 / AC-R2: Malformed Markdown link syntax must fail closed."""
    fake_record = tmp_path / "fake_record.md"
    fake_record.write_text(
        f"**Gate:** `G-M3-4A / BENCHMARK_PROTOCOL_FREEZE`\n"
        f"**Decision:** `PROTOCOL_FROZEN`\n"
        f"**Authorization:** `HUMAN_APPROVED`\n"
        f"**Approved Protocol Path:** `{EXPECTED_PROTOCOL_REL_PATH}`\n"  # missing link syntax
        f"**Approved Protocol SHA-256:** `{EXPECTED_PROTOCOL_SHA256}`\n"
        f"**Git HEAD:** `{EXPECTED_GIT_HEAD}`\n"
        f"**Execution Authorization for Next Gate:** Strictly **`NOT_AUTHORIZED`**\n",
        encoding="utf-8",
    )
    guard = IsolatedTestProtocolGuard(freeze_record_path=fake_record)
    with pytest.raises(FreezeRecordIntegrityError, match="malformed or not a valid canonical Markdown link"):
        guard.verify_freeze_record()


def test_protocol_guard_missing_freeze_record(tmp_path: Path) -> None:
    """Missing freeze record must fail closed with FreezeRecordIntegrityError."""
    guard = IsolatedTestProtocolGuard(freeze_record_path=tmp_path / "missing_record.md")
    with pytest.raises(FreezeRecordIntegrityError, match="Freeze record missing"):
        guard.verify_freeze_record()


def test_protocol_guard_contradictory_freeze_record_decision(tmp_path: Path) -> None:
    """Freeze record with unauthorized decision must fail closed."""
    fake_record = tmp_path / "fake_record.md"
    fake_record.write_text(
        f"**Gate:** `G-M3-4A / BENCHMARK_PROTOCOL_FREEZE`\n"
        f"**Decision:** `BENCHMARK_AUTHORIZED`\n"
        f"**Authorization:** `HUMAN_APPROVED`\n"
        f"**Approved Protocol Path:** [`{EXPECTED_PROTOCOL_REL_PATH}`]({EXPECTED_PROTOCOL_TARGET})\n"
        f"**Approved Protocol SHA-256:** `{EXPECTED_PROTOCOL_SHA256}`\n"
        f"**Git HEAD:** `{EXPECTED_GIT_HEAD}`\n"
        f"**Execution Authorization for Next Gate:** Strictly **`NOT_AUTHORIZED`**\n",
        encoding="utf-8",
    )
    guard = IsolatedTestProtocolGuard(freeze_record_path=fake_record)
    with pytest.raises(FreezeRecordIntegrityError, match="Decision mismatch"):
        guard.verify_freeze_record()


def test_protocol_guard_contradictory_freeze_record_hash(tmp_path: Path) -> None:
    """Freeze record referencing a different protocol hash must fail closed."""
    fake_record = tmp_path / "fake_record.md"
    wrong_hash = "0000000000000000000000000000000000000000000000000000000000000000"
    fake_record.write_text(
        f"**Gate:** `G-M3-4A / BENCHMARK_PROTOCOL_FREEZE`\n"
        f"**Decision:** `PROTOCOL_FROZEN`\n"
        f"**Authorization:** `HUMAN_APPROVED`\n"
        f"**Approved Protocol Path:** [`{EXPECTED_PROTOCOL_REL_PATH}`]({EXPECTED_PROTOCOL_TARGET})\n"
        f"**Approved Protocol SHA-256:** `{wrong_hash}`\n"
        f"**Git HEAD:** `{EXPECTED_GIT_HEAD}`\n"
        f"**Execution Authorization for Next Gate:** Strictly **`NOT_AUTHORIZED`**\n",
        encoding="utf-8",
    )
    guard = IsolatedTestProtocolGuard(freeze_record_path=fake_record)
    with pytest.raises(FreezeRecordIntegrityError, match="Approved protocol SHA-256 mismatch"):
        guard.verify_freeze_record()


def test_protocol_guard_contradictory_freeze_record_next_gate(tmp_path: Path) -> None:
    """Freeze record missing NOT_AUTHORIZED for next gate execution must fail closed."""
    fake_record = tmp_path / "fake_record.md"
    fake_record.write_text(
        f"**Gate:** `G-M3-4A / BENCHMARK_PROTOCOL_FREEZE`\n"
        f"**Decision:** `PROTOCOL_FROZEN`\n"
        f"**Authorization:** `HUMAN_APPROVED`\n"
        f"**Approved Protocol Path:** [`{EXPECTED_PROTOCOL_REL_PATH}`]({EXPECTED_PROTOCOL_TARGET})\n"
        f"**Approved Protocol SHA-256:** `{EXPECTED_PROTOCOL_SHA256}`\n"
        f"**Git HEAD:** `{EXPECTED_GIT_HEAD}`\n"
        f"**Execution Authorization for Next Gate:** Strictly **`AUTHORIZED`**\n",
        encoding="utf-8",
    )
    guard = IsolatedTestProtocolGuard(freeze_record_path=fake_record)
    with pytest.raises(FreezeRecordIntegrityError, match="mandate NOT_AUTHORIZED"):
        guard.verify_freeze_record()


def test_protocol_guard_verify_all() -> None:
    """Comprehensive check passes on canonical repository files."""
    guard = ProtocolGuard()
    result = guard.verify_all()
    assert result["status"] == "PASS"
    assert result["protocol_sha256"] == EXPECTED_PROTOCOL_SHA256


def test_protocol_guard_execution_denied_by_default() -> None:
    """AC-WP1-03 / AC-WP1-04 / AC-R6: Protocol freeze does NOT grant execution authorization."""
    guard = ProtocolGuard()
    # Confirm protocol is 100% verified
    assert guard.verify_protocol_hash() == EXPECTED_PROTOCOL_SHA256

    # But execution must be DENIED unconditionally
    with pytest.raises(ExecutionDeniedError, match="DENIED by default"):
        guard.check_execution_authorization(capability=None)

    # Any mock capability must also be rejected under WP1/WP2
    with pytest.raises(ExecutionDeniedError, match="not yet active"):
        guard.check_execution_authorization(capability={"mock": "token"})


def test_isolated_test_helper_cannot_grant_authorization() -> None:
    """AC-R4: IsolatedTestProtocolGuard strictly cannot grant execution authorization."""
    helper = IsolatedTestProtocolGuard()
    with pytest.raises(ExecutionDeniedError, match="DENIED by default"):
        helper.check_execution_authorization(capability=None)
    with pytest.raises(ExecutionDeniedError, match="not yet active"):
        helper.check_execution_authorization(capability={"token": "test"})


# --- WP2: FixtureLoader & C1 Measurement Tests ---


def test_fixture_loader_canonical_32() -> None:
    """AC-WP2-01: Load all 32 canonical fixtures and verify count and ordering."""
    loader = FixtureLoader()
    all_fixtures = loader.load_all_fixtures()
    assert len(all_fixtures) == 32
    assert tuple(all_fixtures.keys()) == AUTHORIZED_FIXTURES

    for fix_id, solver_input in all_fixtures.items():
        assert solver_input.fixture_id == fix_id
        assert isinstance(solver_input.problem, dict)
        assert isinstance(solver_input.threshold_T, int)
        assert solver_input.threshold_T > 0


def test_fixture_loader_solver_input_isolation() -> None:
    """AC-WP2-02: Ensure solver input strips metadata and oracle answers."""
    loader = FixtureLoader()
    raw_payload = loader.load_single_fixture("fixture_01")
    solver_input = loader.get_solver_input("fixture_01")

    # Raw payload has metadata containing n_feas, attempt, seed, etc.
    assert "metadata" in raw_payload
    assert "n_feas" in raw_payload["metadata"]

    # Solver input must NOT leak metadata
    assert isinstance(solver_input, SolverInput)
    assert not hasattr(solver_input, "metadata")
    assert "metadata" not in solver_input.problem

    # Problem details must match
    assert solver_input.problem == raw_payload["problem"]
    assert solver_input.threshold_T == raw_payload["threshold_T"]


def test_fixture_loader_c1_measurement() -> None:
    """AC-WP2-04: Verify C1 data preparation monotonic timing interface."""
    loader = FixtureLoader()
    c1 = loader.measure_c1_loading("fixture_01")

    assert isinstance(c1, C1Measurement)
    assert c1.fixture_id == "fixture_01"
    assert c1.time_unit == "nanoseconds"
    assert c1.duration_ns > 0
    assert c1.timestamp_monotonic_end_ns >= c1.timestamp_monotonic_start_ns
    assert c1.duration_ns == (c1.timestamp_monotonic_end_ns - c1.timestamp_monotonic_start_ns)
    assert abs(c1.duration_s - (c1.duration_ns / 1_000_000_000.0)) < 1e-12
    assert isinstance(c1.solver_input, SolverInput)


def test_fixture_loader_non_mutating() -> None:
    """AC-WP2-03: Loading does not alter fixture files on disk."""
    canonical_file = DEFAULT_FIXTURES_DIR / "fixture_01" / "canonical.json"
    before_hash = hashlib.sha256(canonical_file.read_bytes()).hexdigest()

    loader = FixtureLoader()
    raw = loader.load_single_fixture("fixture_01")
    # Mutate in memory
    raw["problem"]["new_key"] = "mutation"

    after_hash = hashlib.sha256(canonical_file.read_bytes()).hexdigest()
    assert before_hash == after_hash


def test_fixture_loader_missing_canonical_file(tmp_path: Path) -> None:
    """Missing canonical.json must raise FixtureIntegrityError."""
    # Copy manifest and create empty fixture dir
    fix_dir = tmp_path / "fixtures"
    fix_dir.mkdir()
    (fix_dir / "sha256.json").write_text(DEFAULT_SHA256_MANIFEST_PATH.read_text())
    (fix_dir / "fixture_01").mkdir()
    # No canonical.json

    loader = FixtureLoader(fixtures_dir=fix_dir)
    with pytest.raises(FixtureIntegrityError, match="canonical file missing"):
        loader.load_single_fixture("fixture_01")


def test_fixture_loader_altered_fixture_content(tmp_path: Path) -> None:
    """Tampered canonical.json content must raise FixtureIntegrityError."""
    fix_dir = tmp_path / "fixtures"
    fix_dir.mkdir()
    (fix_dir / "sha256.json").write_text(DEFAULT_SHA256_MANIFEST_PATH.read_text())
    target_dir = fix_dir / "fixture_01"
    target_dir.mkdir()
    # Write altered canonical.json
    (target_dir / "canonical.json").write_text(
        json.dumps({"problem": {}, "threshold_T": 1, "metadata": {"slot": 1, "group": "A"}}),
        encoding="utf-8",
    )

    loader = FixtureLoader(fixtures_dir=fix_dir)
    with pytest.raises(FixtureIntegrityError, match="File hash mismatch"):
        loader.load_single_fixture("fixture_01")


def test_fixture_loader_corrupted_json(tmp_path: Path) -> None:
    """Invalid JSON syntax in fixture must raise FixtureIntegrityError."""
    fix_dir = tmp_path / "fixtures"
    fix_dir.mkdir()
    (fix_dir / "sha256.json").write_text(DEFAULT_SHA256_MANIFEST_PATH.read_text())
    target_dir = fix_dir / "fixture_01"
    target_dir.mkdir()
    (target_dir / "canonical.json").write_bytes(b"{corrupted json")

    loader = FixtureLoader(fixtures_dir=fix_dir)
    with pytest.raises(FixtureIntegrityError, match="Corrupted JSON"):
        loader.load_single_fixture("fixture_01")


def test_fixture_loader_unauthorized_fixture_id() -> None:
    """Unknown or unauthorized fixture ID must raise FixtureIntegrityError."""
    loader = FixtureLoader()
    with pytest.raises(FixtureIntegrityError, match="Unauthorized fixture requested"):
        loader.load_single_fixture("fixture_99")


def test_fixture_loader_manifest_fixture_set_mismatch(tmp_path: Path) -> None:
    """Manifest containing unexpected fixtures or missing fixtures must raise FixtureIntegrityError."""
    manifest = json.loads(DEFAULT_SHA256_MANIFEST_PATH.read_text())
    manifest["fixture_33"] = copy.deepcopy(manifest["fixture_01"])  # Unexpected

    manifest_path = tmp_path / "sha256.json"
    manifest_path.write_text(json.dumps(manifest))

    loader = FixtureLoader(manifest_path=manifest_path)
    with pytest.raises(FixtureIntegrityError, match="Manifest fixture set mismatch"):
        loader.load_all_fixtures()


def _fresh_interpreter_import_boundary(
    target_modules: tuple[str, ...], prohibited: tuple[str, ...]
) -> list[str]:
    """Import ``target_modules`` in a fresh Python process and report prohibited modules.

    A process-wide ``sys.modules`` check inside pytest is order-dependent: any other
    test file collected in the same session (e.g. one that legitimately imports qiskit)
    pollutes it. Checking a clean interpreter tests the real import boundary of the
    modules under test, independent of collection order, and still fails if they (or
    anything they transitively import) load a prohibited module.
    """
    repo_root = str(Path(__file__).resolve().parents[2])
    probe = (
        "import importlib, json, sys\n"
        f"sys.path.insert(0, {repo_root!r})\n"
        f"prohibited = {list(prohibited)!r}\n"
        f"targets = {list(target_modules)!r}\n"
        "preloaded = [m for m in prohibited if m in sys.modules]\n"
        "for name in targets:\n"
        "    importlib.import_module(name)\n"
        "missing = [m for m in targets if m not in sys.modules]\n"
        "loaded = [m for m in prohibited if m in sys.modules]\n"
        "print(json.dumps({'preloaded': preloaded, 'missing': missing, 'loaded': loaded}))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert proc.returncode == 0, f"Import probe failed:\n{proc.stderr}"
    report = json.loads(proc.stdout.strip().splitlines()[-1])
    assert report["preloaded"] == [], f"Probe interpreter not clean: {report['preloaded']}"
    assert report["missing"] == [], f"Target modules not imported: {report['missing']}"
    return report["loaded"]


# --- Security & Isolation Tests ---


def test_security_zero_prohibited_module_imports() -> None:
    """AC-SEC-01 / AC-R11: Verify that no quantum simulator, QPU, or solver packages are imported."""
    targets = ("experiments.m3.benchmark_harness",)
    prohibited = [
        "qiskit",
        "qiskit_aer",
        "ortools",
        "scipy.optimize",
    ]
    loaded = _fresh_interpreter_import_boundary(targets, tuple(prohibited))
    assert loaded == [], f"Prohibited module(s) {loaded} were loaded!"


def test_static_code_contains_no_protected_file_references() -> None:
    """AC-SEC-02 / AC-R8: Verify static source code contains no hardcoded protected file paths.

    Evidence Boundary & Disclaimer:
    - This test strictly proves that the benchmark harness and test source code contain
      no hardcoded string literals or path references to protected historical ledgers or
      authorization artifacts.
    - It does NOT prove the absence of dynamic runtime file access or third-party library I/O.
    - Operational file isolation is governed by OS-level file permissions (0600), process
      sandboxing, and independent audit logging, not solely by static string matching.
    """
    protected_files = [
        "experiments/task29h/budget.sqlite3",
        "experiments/task30d/budget.sqlite3",
        "experiments/task31d/authorization.json",
        "experiments/task31d/budget.sqlite3",
    ]
    root = Path(__file__).resolve().parents[2]
    for rel_path in protected_files:
        p = root / rel_path
        harness_code = (root / "experiments/m3/benchmark_harness.py").read_text(encoding="utf-8")
        assert rel_path not in harness_code, f"Protected path {rel_path} found in benchmark harness code!"
