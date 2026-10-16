"""QIT Milestone M3 / Track 4 — Benchmark Runner Tests (WP6).

Comprehensive synthetic test suite for benchmark_runner.py under Binding Contract
QIT-M3-WP6-CONTRACT-01 v1.0 and Gate G-M3-4B preparation.

Strict Constraints:
- Pure synthetic tests only.
- Zero execution of real solvers (CP-SAT, DFS, Greedy, Randomized Search).
- Zero execution of real oracle or QPU/Aer circuits.
- Zero subprocess or network calls.
- Validates all 23 test requirements from specification.
"""

from __future__ import annotations

import ast
from dataclasses import FrozenInstanceError, replace
import hashlib
import json
from pathlib import Path
import pytest

from experiments.m3.benchmark_harness import (
    AUTHORIZED_FIXTURES,
    EXPECTED_GIT_HEAD,
    EXPECTED_PROTOCOL_SHA256,
    GROUP_A_FIXTURES,
    GROUP_B_FIXTURES,
    ProtocolGuard,
)
from experiments.m3.benchmark_runner import (
    CANONICAL_TIMEOUT_SECONDS,
    EXPECTED_DIAGNOSTIC_COUNT,
    EXPECTED_PRIMARY_COUNT,
    EXPECTED_TOTAL_CASES,
    RS_SEED_BASE,
    RS_SEED_SLOT_MULTIPLIER,
    SCHEMA_VERSION,
    BenchmarkRunner,
    ManifestIntegrityError,
    ManifestSchemaError,
    RunCaseDescriptor,
    RunManifest,
    compute_canonical_content_digest,
    compute_rs_seed,
    validate_canonical_json_value,
)
from experiments.m3.classical_solver_suite import CANONICAL_ALGORITHMS


@pytest.fixture
def runner() -> BenchmarkRunner:
    """Instantiate a valid BenchmarkRunner using canonical guard, suite, and loader."""
    return BenchmarkRunner()


# --- Requirement 1, 2, 3, 4: Counts & Structure ---


def test_01_canonical_fixture_inventory() -> None:
    """Verify that canonical fixture count is exactly 32 (16 Group A + 16 Group B)."""
    assert len(AUTHORIZED_FIXTURES) == 32
    assert len(GROUP_A_FIXTURES) == 16
    assert len(GROUP_B_FIXTURES) == 16
    assert set(GROUP_A_FIXTURES).isdisjoint(set(GROUP_B_FIXTURES))


def test_02_canonical_algorithm_inventory() -> None:
    """Verify that algorithm inventory consists strictly of the 4 canonical algorithms."""
    assert CANONICAL_ALGORITHMS == ("cp_sat", "dfs", "greedy", "randomized_search")


def test_03_manifest_total_cases_count(runner: BenchmarkRunner) -> None:
    """Verify that build_manifest produces exactly 896 cases."""
    manifest = runner.build_manifest()
    assert len(manifest.cases) == EXPECTED_TOTAL_CASES
    assert len(manifest.cases) == 896


def test_04_primary_and_diagnostic_counts(runner: BenchmarkRunner) -> None:
    """Verify primary (416) and diagnostic (480) case distributions."""
    manifest = runner.build_manifest()
    primary = [c for c in manifest.cases if c.run_type == "PRIMARY"]
    diagnostic = [c for c in manifest.cases if c.run_type == "DIAGNOSTIC"]

    assert len(primary) == EXPECTED_PRIMARY_COUNT
    assert len(primary) == 416
    assert len(diagnostic) == EXPECTED_DIAGNOSTIC_COUNT
    assert len(diagnostic) == 480

    # Algorithm specific counts in primary
    rs_primary = [c for c in primary if c.algorithm == "randomized_search"]
    cpsat_primary = [c for c in primary if c.algorithm == "cp_sat"]
    dfs_primary = [c for c in primary if c.algorithm == "dfs"]
    greedy_primary = [c for c in primary if c.algorithm == "greedy"]

    assert len(rs_primary) == 32 * 10
    assert len(cpsat_primary) == 32 * 1
    assert len(dfs_primary) == 32 * 1
    assert len(greedy_primary) == 32 * 1

    # Diagnostic counts: CP-SAT, DFS, Greedy have 160 each; RS has 0
    rs_diag = [c for c in diagnostic if c.algorithm == "randomized_search"]
    cpsat_diag = [c for c in diagnostic if c.algorithm == "cp_sat"]
    dfs_diag = [c for c in diagnostic if c.algorithm == "dfs"]
    greedy_diag = [c for c in diagnostic if c.algorithm == "greedy"]

    assert len(rs_diag) == 0
    assert len(cpsat_diag) == 32 * 5
    assert len(dfs_diag) == 32 * 5
    assert len(greedy_diag) == 32 * 5


# --- Requirement 5, 6, 7: Seed Contract D-WP6-01 ---


def test_05_seed_formula_slot_and_repeat_boundaries() -> None:
    """Verify D-WP6-01 formula: seed = 20271101 + 10000 * slot + repeat."""
    # Slot 1, repeat 0 -> 20281101
    assert compute_rs_seed(1, 0) == 20281101
    # Slot 1, repeat 9 -> 20281110
    assert compute_rs_seed(1, 9) == 20281110
    # Slot 32, repeat 0 -> 20591101
    assert compute_rs_seed(32, 0) == 20591101
    # Slot 32, repeat 9 -> 20591110
    assert compute_rs_seed(32, 9) == 20591110


def test_06_seed_uniqueness_across_all_rs_cases(runner: BenchmarkRunner) -> None:
    """Verify that all 320 Randomized Search cases have distinct PRNG seeds."""
    manifest = runner.build_manifest()
    rs_seeds = [c.seed for c in manifest.cases if c.algorithm == "randomized_search"]
    assert len(rs_seeds) == 320
    assert len(set(rs_seeds)) == 320
    assert None not in rs_seeds

    # Non-RS cases must strictly have seed=None
    non_rs_seeds = [c.seed for c in manifest.cases if c.algorithm != "randomized_search"]
    assert len(non_rs_seeds) == 896 - 320
    assert all(s is None for s in non_rs_seeds)


def test_07_seed_computation_bounds_validation() -> None:
    """Verify fail-closed rejection of out-of-bounds or non-integer slot/repeat."""
    with pytest.raises(ValueError):
        compute_rs_seed(0, 0)  # slot < 1
    with pytest.raises(ValueError):
        compute_rs_seed(33, 0)  # slot > 32
    with pytest.raises(ValueError):
        compute_rs_seed(1, -1)  # repeat < 0
    with pytest.raises(ValueError):
        compute_rs_seed(1, 10)  # repeat > 9

    with pytest.raises(TypeError):
        compute_rs_seed(True, 0)  # bool rejected
    with pytest.raises(TypeError):
        compute_rs_seed(1, False)  # bool rejected
    with pytest.raises(TypeError):
        compute_rs_seed(1.0, 0)  # float rejected


# --- Requirement 8, 9, 10: Canonical Ordering & Serialization ---


def test_08_canonical_ordering_determinism(runner: BenchmarkRunner) -> None:
    """Verify that cases are sorted canonically by (fixture_id, algorithm, run_type, repeat_index)."""
    manifest = runner.build_manifest()
    prev_key = None
    for c in manifest.cases:
        type_order = 0 if c.run_type == "PRIMARY" else 1
        curr_key = (c.fixture_id, c.algorithm, type_order, c.repeat_index)
        if prev_key is not None:
            assert curr_key > prev_key
        prev_key = curr_key


def test_09_content_digest_reproducibility(runner: BenchmarkRunner) -> None:
    """Verify that multiple builds of the manifest yield bit-identical manifest_content_digest."""
    m1 = runner.build_manifest()
    m2 = runner.build_manifest()

    assert m1.manifest_content_digest == m2.manifest_content_digest
    assert len(m1.manifest_content_digest) == 64
    # Envelope fields may differ in time/id
    assert m1.schema_version == m2.schema_version
    assert m1.fixtures_sha256 == m2.fixtures_sha256
    assert m1.git_head == m2.git_head
    assert m1.protocol_sha256 == m2.protocol_sha256


def test_10_canonical_json_serialization_rules() -> None:
    """Verify strict JSON serialization: sort_keys=True, separators=(',', ':'), UTF-8."""
    payload = {"b": 2, "a": 1, "nested": {"d": 4, "c": 3}}
    digest = compute_canonical_content_digest(payload)
    expected_json = '{"a":1,"b":2,"nested":{"c":3,"d":4}}'
    expected_digest = hashlib.sha256(expected_json.encode("utf-8")).hexdigest()
    assert digest == expected_digest

    # Rejection of NaN and Infinity
    with pytest.raises(ManifestSchemaError):
        validate_canonical_json_value(float("nan"))
    with pytest.raises(ManifestSchemaError):
        validate_canonical_json_value(float("inf"))


# --- Requirement 11, 12, 13, 14: Tampering & Integrity Verification ---


def test_11_tampered_manifest_fails_verification(runner: BenchmarkRunner) -> None:
    """Verify that changing any case attribute causes verify_manifest to return False."""
    manifest = runner.build_manifest()
    assert runner.verify_manifest(manifest) is True

    # Tamper with seed of first RS case
    tampered_cases = list(manifest.cases)
    first_rs_idx = next(i for i, c in enumerate(tampered_cases) if c.algorithm == "randomized_search")
    original_c = tampered_cases[first_rs_idx]
    tampered_c = RunCaseDescriptor(
        case_id=original_c.case_id,
        fixture_id=original_c.fixture_id,
        fixture_sha256=original_c.fixture_sha256,
        algorithm=original_c.algorithm,
        run_type=original_c.run_type,
        repeat_index=original_c.repeat_index,
        seed=original_c.seed + 1,  # Tampered!
        timeout_seconds=original_c.timeout_seconds,
    )
    tampered_cases[first_rs_idx] = tampered_c

    tampered_manifest = RunManifest(
        manifest_id=manifest.manifest_id,
        manifest_content_digest=manifest.manifest_content_digest,  # Old digest!
        created_at_utc=manifest.created_at_utc,
        schema_version=manifest.schema_version,
        git_head=manifest.git_head,
        protocol_sha256=manifest.protocol_sha256,
        fixtures_sha256=manifest.fixtures_sha256,
        algorithm_inventory=manifest.algorithm_inventory,
        cases=tuple(tampered_cases),
    )

    assert runner.verify_manifest(tampered_manifest) is False


def test_12_fake_content_digest_rejected(runner: BenchmarkRunner) -> None:
    """Verify that a manifest with a forged/corrupted manifest_content_digest is rejected."""
    manifest = runner.build_manifest()
    fake_digest = "0" * 64
    fake_manifest = RunManifest(
        manifest_id=manifest.manifest_id,
        manifest_content_digest=fake_digest,
        created_at_utc=manifest.created_at_utc,
        schema_version=manifest.schema_version,
        git_head=manifest.git_head,
        protocol_sha256=manifest.protocol_sha256,
        fixtures_sha256=manifest.fixtures_sha256,
        algorithm_inventory=manifest.algorithm_inventory,
        cases=manifest.cases,
    )
    assert runner.verify_manifest(fake_manifest) is False


def test_13_case_injection_or_removal_fails_verification(runner: BenchmarkRunner) -> None:
    """Verify that adding or removing a case causes verify_manifest to return False."""
    manifest = runner.build_manifest()

    # Drop one case (895 cases)
    fewer_manifest = RunManifest(
        manifest_id=manifest.manifest_id,
        manifest_content_digest=manifest.manifest_content_digest,
        created_at_utc=manifest.created_at_utc,
        schema_version=manifest.schema_version,
        git_head=manifest.git_head,
        protocol_sha256=manifest.protocol_sha256,
        fixtures_sha256=manifest.fixtures_sha256,
        algorithm_inventory=manifest.algorithm_inventory,
        cases=manifest.cases[:-1],
    )
    assert runner.verify_manifest(fewer_manifest) is False


def test_14_case_reordering_fails_verification(runner: BenchmarkRunner) -> None:
    """Verify that reordering cases breaks canonical sort requirement and fails verification."""
    manifest = runner.build_manifest()
    reordered_cases = list(manifest.cases)
    # Swap first two cases
    reordered_cases[0], reordered_cases[1] = reordered_cases[1], reordered_cases[0]

    reordered_manifest = RunManifest(
        manifest_id=manifest.manifest_id,
        manifest_content_digest=manifest.manifest_content_digest,
        created_at_utc=manifest.created_at_utc,
        schema_version=manifest.schema_version,
        git_head=manifest.git_head,
        protocol_sha256=manifest.protocol_sha256,
        fixtures_sha256=manifest.fixtures_sha256,
        algorithm_inventory=manifest.algorithm_inventory,
        cases=tuple(reordered_cases),
    )
    assert runner.verify_manifest(reordered_manifest) is False


# --- Requirement 15, 16: Immutability, Equality & Hash ---


def test_15_deep_immutability(runner: BenchmarkRunner) -> None:
    """Verify that RunManifest and RunCaseDescriptor are strictly frozen."""
    manifest = runner.build_manifest()
    case = manifest.cases[0]

    with pytest.raises(FrozenInstanceError):
        manifest.manifest_id = "mutated"  # type: ignore

    with pytest.raises(FrozenInstanceError):
        manifest.cases = ()  # type: ignore

    with pytest.raises(FrozenInstanceError):
        case.seed = 999  # type: ignore

    # Verify cases container is tuple
    assert isinstance(manifest.cases, tuple)
    assert isinstance(manifest.algorithm_inventory, tuple)


def test_16_object_equality_and_hash_consistency(runner: BenchmarkRunner) -> None:
    """Verify that two manifests with identical canonical content are equal and hash identical (BC-04)."""
    m1 = runner.build_manifest()
    m2 = runner.build_manifest()

    assert m1 == m2
    assert hash(m1) == hash(m2)

    s = {m1}
    assert m2 in s

    # Different canonical content (cases) means not equal
    m_diff = replace(m1, cases=m1.cases[:-1])
    assert m1 != m_diff
    assert hash(m1) != hash(m_diff)


# --- Requirement 17, 18, 19, 20: Safety, Non-Execution & Zero Dependencies ---


def test_17_no_execution_api_present(runner: BenchmarkRunner) -> None:
    """Verify that BenchmarkRunner exposes ZERO execution API methods (BC-01)."""
    assert not hasattr(runner, "execute")
    assert not hasattr(runner, "solve")
    assert not hasattr(runner, "run_campaign")
    assert not hasattr(runner, "run_benchmark")
    assert not hasattr(runner, "run_mock")


def test_18_no_arbitrary_callable_api(runner: BenchmarkRunner) -> None:
    """Verify that BenchmarkRunner does not accept arbitrary callables (BC-01)."""
    assert not hasattr(runner, "simulate_mock_plan")
    assert not hasattr(runner, "mock_adapter_callable")


def test_19_ast_inspection_zero_solver_or_oracle_imports() -> None:
    """Verify via static AST parsing that benchmark_runner.py contains no forbidden imports."""
    runner_path = Path(__file__).parent / "benchmark_runner.py"
    tree = ast.parse(runner_path.read_text(encoding="utf-8"), filename=str(runner_path))

    forbidden_modules = {
        "ortools",
        "qiskit",
        "qiskit_aer",
        "scipy",
        "numpy",
        "subprocess",
        "socket",
        "http",
        "urllib",
        "requests",
    }

    imported_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_names.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imported_names.add(node.module.split(".")[0])

    intersection = imported_names.intersection(forbidden_modules)
    assert not intersection, f"Forbidden modules imported in benchmark_runner.py: {intersection}"


def test_20_no_wp7_resource_guard_dependency() -> None:
    """Verify that benchmark_runner.py does not import WP7 ResourceGuard or cgroup utilities."""
    runner_path = Path(__file__).parent / "benchmark_runner.py"
    content = runner_path.read_text(encoding="utf-8")

    assert "ResourceGuard" not in content
    assert "cgroup" not in content
    assert "resource_guard" not in content
    assert "SIGKILL" not in content
    assert "os.killpg" not in content


# --- Requirement 21, 22, 23: Results, Accounting & Repository Boundary ---


def test_21_no_validated_result_produced(runner: BenchmarkRunner) -> None:
    """Verify that manifest compilation produces RunManifest, never ValidatedResult or SolverResult."""
    manifest = runner.build_manifest()
    assert isinstance(manifest, RunManifest)
    for c in manifest.cases:
        assert isinstance(c, RunCaseDescriptor)
        assert not hasattr(c, "status")
        assert not hasattr(c, "is_feasible")
        assert not hasattr(c, "makespan")


def test_22_unmeasured_costs_not_misrepresented(runner: BenchmarkRunner) -> None:
    """Verify that descriptors contain only timeout_seconds and zero fake elapsed runtime values."""
    manifest = runner.build_manifest()
    for c in manifest.cases:
        assert c.timeout_seconds == CANONICAL_TIMEOUT_SECONDS
        assert not hasattr(c, "c1_duration_s")
        assert not hasattr(c, "c4_duration_s")
        assert not hasattr(c, "c5_duration_s")
        assert not hasattr(c, "c6_duration_s")
        assert not hasattr(c, "total_dynamic_wall_s")


def test_23_envelope_dictionary_format(runner: BenchmarkRunner) -> None:
    """Verify envelope dictionary separation between envelope metadata and canonical payload."""
    manifest = runner.build_manifest()
    envelope_dict = manifest.to_envelope_dict()

    assert "envelope" in envelope_dict
    assert "payload" in envelope_dict

    env = envelope_dict["envelope"]
    assert env["manifest_content_digest"] == manifest.manifest_content_digest
    assert env["manifest_id"] == manifest.manifest_id
    assert env["created_at_utc"] == manifest.created_at_utc

    payload = envelope_dict["payload"]
    assert payload["schema_version"] == SCHEMA_VERSION
    assert payload["git_head"] == EXPECTED_GIT_HEAD
    assert payload["protocol_sha256"] == EXPECTED_PROTOCOL_SHA256
    assert len(payload["cases"]) == EXPECTED_TOTAL_CASES


# --- Mandatory BC-04 Dedicated Regression Tests (QIT-M3-WP6-CONTRACT-01) ---


def test_24_same_fake_digest_different_cases_not_equal(runner: BenchmarkRunner) -> None:
    """1. Same fake digest + different cases -> NOT equal (BC-04)."""
    m1 = runner.build_manifest()
    fake_digest = "0" * 64

    # Create m_fake1 with original cases but fake digest
    m_fake1 = replace(m1, manifest_content_digest=fake_digest)
    # Create m_fake2 with different cases and same fake digest
    m_fake2 = replace(m1, cases=m1.cases[:-1], manifest_content_digest=fake_digest)

    # They share the exact same fake digest string, but have different cases
    assert m_fake1.manifest_content_digest == m_fake2.manifest_content_digest
    assert m_fake1 != m_fake2


def test_25_same_fake_digest_different_metadata_not_equal(runner: BenchmarkRunner) -> None:
    """2. Same fake digest + different canonical metadata -> NOT equal (BC-04)."""
    m1 = runner.build_manifest()
    fake_digest = "f" * 64

    m_fake1 = replace(m1, manifest_content_digest=fake_digest)
    m_fake_meta = replace(
        m1,
        git_head="b" * 40,
        manifest_content_digest=fake_digest,
    )

    assert m_fake1.manifest_content_digest == m_fake_meta.manifest_content_digest
    assert m_fake1 != m_fake_meta


def test_26_same_content_different_manifest_id_are_equal(runner: BenchmarkRunner) -> None:
    """3. Same canonical content + different manifest_id -> EQUAL (BC-04)."""
    m1 = runner.build_manifest()
    m2 = replace(m1, manifest_id="custom-manifest-id-999")

    assert m1.manifest_id != m2.manifest_id
    assert m1 == m2
    assert hash(m1) == hash(m2)


def test_27_same_content_different_created_at_are_equal(runner: BenchmarkRunner) -> None:
    """4. Same canonical content + different created_at_utc -> EQUAL (BC-04)."""
    m1 = runner.build_manifest()
    m2 = replace(m1, created_at_utc="1970-01-01T00:00:00Z")

    assert m1.created_at_utc != m2.created_at_utc
    assert m1 == m2
    assert hash(m1) == hash(m2)


def test_28_same_content_different_declared_digest_are_equal(runner: BenchmarkRunner) -> None:
    """5. Same canonical content + different declared digest -> EQUAL and identical hash (BC-04)."""
    m1 = runner.build_manifest()
    m_tampered_digest = replace(m1, manifest_content_digest="9" * 64)

    # Declared digests differ, but canonical plan contents are identical
    assert m1.manifest_content_digest != m_tampered_digest.manifest_content_digest
    assert m1 == m_tampered_digest
    assert hash(m1) == hash(m_tampered_digest)


def test_29_fake_digest_rejected_by_verify_manifest(runner: BenchmarkRunner) -> None:
    """6. Fake digest -> verify_manifest() returns False (BC-04)."""
    m1 = runner.build_manifest()
    m_fake = replace(m1, manifest_content_digest="0" * 64)

    assert runner.verify_manifest(m1) is True
    assert runner.verify_manifest(m_fake) is False


def test_30_equal_manifests_guarantee_identical_hash(runner: BenchmarkRunner) -> None:
    """7. Equal manifests -> identical hash guaranteed by Python contract (BC-04)."""
    m1 = runner.build_manifest()
    m2 = runner.build_manifest()

    assert m1 == m2
    assert hash(m1) == hash(m2)


def test_31_different_contents_remain_separate_in_set_and_dict(runner: BenchmarkRunner) -> None:
    """8. Different contents -> remain separate keys in set/dict, even with identical fake digest (BC-04)."""
    m1 = runner.build_manifest()
    fake_digest = "e" * 64

    m_a = replace(m1, manifest_content_digest=fake_digest)
    m_b = replace(m1, cases=m1.cases[:-1], manifest_content_digest=fake_digest)
    m_c = replace(m1, git_head="c" * 40, manifest_content_digest=fake_digest)

    assert m_a != m_b
    assert m_a != m_c
    assert m_b != m_c

    s = {m_a, m_b, m_c}
    assert len(s) == 3

    d = {m_a: "plan_a", m_b: "plan_b", m_c: "plan_c"}
    assert len(d) == 3
    assert d[m_a] == "plan_a"
    assert d[m_b] == "plan_b"
    assert d[m_c] == "plan_c"


def test_32_canonical_896_case_accounting_preserved(runner: BenchmarkRunner) -> None:
    """9. Canonical 896 cases -> 416 PRIMARY + 480 DIAGNOSTIC preserved (BC-04)."""
    manifest = runner.build_manifest()
    primary = [c for c in manifest.cases if c.run_type == "PRIMARY"]
    diag = [c for c in manifest.cases if c.run_type == "DIAGNOSTIC"]

    assert len(manifest.cases) == 896
    assert len(primary) == 416
    assert len(diag) == 480


def test_33_randomized_search_seed_formula_and_uniqueness_preserved(runner: BenchmarkRunner) -> None:
    """10. Randomized Search seed formula and uniqueness unchanged (D-WP6-01)."""
    manifest = runner.build_manifest()
    rs_cases = [c for c in manifest.cases if c.algorithm == "randomized_search"]

    assert len(rs_cases) == 320
    assert len(set(c.seed for c in rs_cases)) == 320

    # Test slot 1 and slot 32 endpoints
    slot1_cases = [c for c in rs_cases if c.fixture_id == "fixture_01"]
    slot32_cases = [c for c in rs_cases if c.fixture_id == "fixture_32"]

    assert [c.seed for c in slot1_cases] == [20281101 + r for r in range(10)]
    assert [c.seed for c in slot32_cases] == [20591101 + r for r in range(10)]

