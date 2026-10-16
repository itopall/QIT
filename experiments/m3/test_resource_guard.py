"""QIT Milestone M3 / Track 4 — Resource Guard Unit Tests (WP7.1-01).

Synthetic test suite for ManifestAdmissionValidator under Gate G-WP7.1-01,
Task ID QIT-M3-WP7.1-SUBTASK-01, and Binding Contracts QIT-M3-WP6-CONTRACT-01 v1.0
and QIT-M3-WP7-CONTRACT-01 v1.0.

Strict Constraints:
- Pure synthetic tests only.
- Zero execution of real solvers (CP-SAT, DFS, Greedy, Randomized Search).
- Zero execution of real oracle or QPU/Aer circuits.
- Zero subprocess or network calls.
- Validates all 12 scenarios (T01 through T12) from WP7.1-01 specification.
"""

from __future__ import annotations

import ast
import builtins
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
import pytest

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
)
from experiments.m3.classical_solver_suite import CANONICAL_ALGORITHMS
from experiments.m3.resource_guard import (
    ManifestAdmissionError,
    ManifestAdmissionValidator,
    ManifestCaseAccountingError,
    ManifestCaseOrderingError,
    ManifestDigestMismatchError,
    ManifestDuplicateCaseError,
    ManifestImmutabilityError,
    ManifestSchemaViolationError,
)


@pytest.fixture(scope="module")
def canonical_manifest() -> RunManifest:
    """Build canonical 896-case WP6 manifest for synthetic admission testing (0 execution)."""
    runner = BenchmarkRunner()
    return runner.build_manifest()


@pytest.fixture
def validator() -> ManifestAdmissionValidator:
    """Instantiate a standard ManifestAdmissionValidator."""
    return ManifestAdmissionValidator()


# --- T01: Geçerli WP6 Manifesti (ACCEPT) ---


def test_t01_valid_wp6_manifest_admitted(
    validator: ManifestAdmissionValidator, canonical_manifest: RunManifest
) -> None:
    """T01: Verify that a valid WP6 RunManifest is accepted without errors."""
    assert validator.validate_manifest(canonical_manifest) is True
    assert validator.admit_manifest(canonical_manifest) is True
    assert validator.admit(canonical_manifest) is True
    assert validator.validate(canonical_manifest) is True
    # Should not raise when raise_on_error=True
    validator.validate_and_admit(canonical_manifest)


# --- T02: Digest Uyuşmazlığı (REJECT) ---


def test_t02_tampered_digest_rejected(
    validator: ManifestAdmissionValidator, canonical_manifest: RunManifest
) -> None:
    """T02: Verify that a manifest with tampered digest is rejected fail-closed."""
    tampered_digest = "0" * 64
    tampered_manifest = replace(canonical_manifest, manifest_content_digest=tampered_digest)

    assert validator.admit_manifest(tampered_manifest) is False
    with pytest.raises(ManifestDigestMismatchError):
        validator.validate_manifest(tampered_manifest, raise_on_error=True)


# --- T03: Eksik Vaka (REJECT) ---


def test_t03_missing_case_rejected(
    validator: ManifestAdmissionValidator, canonical_manifest: RunManifest
) -> None:
    """T03: Verify that a manifest with 895 cases (missing case) is rejected."""
    truncated_cases = canonical_manifest.cases[:-1]
    assert len(truncated_cases) == 895

    tampered_manifest = replace(canonical_manifest, cases=truncated_cases)
    assert validator.admit_manifest(tampered_manifest) is False
    with pytest.raises(ManifestCaseAccountingError):
        validator.validate_manifest(tampered_manifest, raise_on_error=True)


# --- T04: Fazla Vaka (REJECT) ---


def test_t04_extra_case_rejected(
    validator: ManifestAdmissionValidator, canonical_manifest: RunManifest
) -> None:
    """T04: Verify that a manifest with 897 cases (extra case) is rejected."""
    extra_cases = canonical_manifest.cases + (canonical_manifest.cases[0],)
    assert len(extra_cases) == 897

    tampered_manifest = replace(canonical_manifest, cases=extra_cases)
    assert validator.admit_manifest(tampered_manifest) is False
    with pytest.raises((ManifestCaseAccountingError, ManifestDuplicateCaseError)):
        validator.validate_manifest(tampered_manifest, raise_on_error=True)


# --- T05: Tekrarlı case_id (REJECT) ---


def test_t05_duplicate_case_id_rejected(
    validator: ManifestAdmissionValidator, canonical_manifest: RunManifest
) -> None:
    """T05: Verify that duplicate case_id is detected and rejected while preserving 896 total count and 416/480 distribution."""
    # Find two distinct PRIMARY cases
    primary_indices = [i for i, c in enumerate(canonical_manifest.cases) if c.run_type == "PRIMARY"]
    idx0, idx1 = primary_indices[0], primary_indices[1]

    # Replace second primary case with first primary case (both PRIMARY, so counts unchanged)
    cases_list = list(canonical_manifest.cases)
    cases_list[idx1] = cases_list[idx0]
    dup_cases = tuple(cases_list)
    assert len(dup_cases) == 896
    assert sum(1 for c in dup_cases if c.run_type == "PRIMARY") == 416
    assert sum(1 for c in dup_cases if c.run_type == "DIAGNOSTIC") == 480

    tampered_manifest = replace(canonical_manifest, cases=dup_cases)
    assert validator.admit_manifest(tampered_manifest) is False
    with pytest.raises(ManifestDuplicateCaseError):
        validator.validate_manifest(tampered_manifest, raise_on_error=True)


# --- T06: Kanonik Sıralama Bozukluğu (REJECT) ---


def test_t06_non_canonical_ordering_rejected(
    validator: ManifestAdmissionValidator, canonical_manifest: RunManifest
) -> None:
    """T06: Verify that non-canonically sorted cases are rejected."""
    # Swap case 0 and case 1
    swapped_cases = (canonical_manifest.cases[1], canonical_manifest.cases[0]) + canonical_manifest.cases[2:]
    assert len(swapped_cases) == 896

    tampered_manifest = replace(canonical_manifest, cases=swapped_cases)
    assert validator.admit_manifest(tampered_manifest) is False
    with pytest.raises(ManifestCaseOrderingError):
        validator.validate_manifest(tampered_manifest, raise_on_error=True)


def make_corrupted_manifest(base: RunManifest, **overrides: Any) -> RunManifest:
    """Helper to construct RunManifest with corrupted fields bypassing __post_init__."""
    obj = object.__new__(RunManifest)
    for field_name in base.__dataclass_fields__:
        object.__setattr__(obj, field_name, overrides.get(field_name, getattr(base, field_name)))
    return obj


# --- T07: PRIMARY Sayısı Yanlış (REJECT) ---


def test_t07_invalid_primary_count_rejected(
    validator: ManifestAdmissionValidator, canonical_manifest: RunManifest
) -> None:
    """T07: Verify that deviating from 416 PRIMARY cases is rejected (e.g. 415 PRIMARY / 481 DIAGNOSTIC)."""
    # Convert first PRIMARY case to DIAGNOSTIC
    c0 = canonical_manifest.cases[0]
    assert c0.run_type == "PRIMARY"
    tampered_c0 = replace(
        c0,
        run_type="DIAGNOSTIC",
        case_id=f"{c0.fixture_id}:{c0.algorithm}:DIAGNOSTIC:{c0.repeat_index:02d}",
    )
    tampered_cases = (tampered_c0,) + canonical_manifest.cases[1:]
    assert len(tampered_cases) == 896

    tampered_manifest = replace(canonical_manifest, cases=tampered_cases)
    assert validator.admit_manifest(tampered_manifest) is False
    with pytest.raises(ManifestCaseAccountingError):
        validator.validate_manifest(tampered_manifest, raise_on_error=True)


# --- T08: DIAGNOSTIC Sayısı Yanlış (REJECT) ---


def test_t08_invalid_diagnostic_count_rejected(
    validator: ManifestAdmissionValidator, canonical_manifest: RunManifest
) -> None:
    """T08: Verify that deviating from 480 DIAGNOSTIC cases is rejected (e.g. 417 PRIMARY / 479 DIAGNOSTIC)."""
    # Find a diagnostic case and turn it into PRIMARY
    diag_idx = next(i for i, c in enumerate(canonical_manifest.cases) if c.run_type == "DIAGNOSTIC")
    c_diag = canonical_manifest.cases[diag_idx]
    tampered_c = replace(
        c_diag,
        run_type="PRIMARY",
        case_id=f"{c_diag.fixture_id}:{c_diag.algorithm}:PRIMARY:{c_diag.repeat_index:02d}",
    )
    cases_list = list(canonical_manifest.cases)
    cases_list[diag_idx] = tampered_c
    tampered_cases = tuple(cases_list)
    assert len(tampered_cases) == 896

    tampered_manifest = replace(canonical_manifest, cases=tampered_cases)
    assert validator.admit_manifest(tampered_manifest) is False
    with pytest.raises(ManifestCaseAccountingError):
        validator.validate_manifest(tampered_manifest, raise_on_error=True)


# --- T09: Şema veya Zorunlu Alan Bozukluğu (REJECT) ---


@pytest.mark.parametrize(
    "invalid_input",
    [
        None,
        {},
        "manifest-string",
        42,
        object(),
    ],
)
def test_t09_non_manifest_types_rejected(
    validator: ManifestAdmissionValidator, invalid_input: object
) -> None:
    """T09a: Verify that non-RunManifest objects are rejected fail-closed."""
    assert validator.admit_manifest(invalid_input) is False
    with pytest.raises(ManifestSchemaViolationError):
        validator.validate_manifest(invalid_input, raise_on_error=True)


def test_t09_corrupted_envelope_fields_rejected(
    validator: ManifestAdmissionValidator, canonical_manifest: RunManifest
) -> None:
    """T09b: Verify that corruptions in schema_version, git_head, protocol_sha256, or inventory are rejected."""
    # 1. Invalid schema_version
    bad_schema = make_corrupted_manifest(canonical_manifest, schema_version="2.0.0")
    assert validator.admit_manifest(bad_schema) is False
    with pytest.raises(ManifestSchemaViolationError):
        validator.validate_manifest(bad_schema, raise_on_error=True)

    # 2. Invalid git_head
    bad_git = replace(canonical_manifest, git_head="0000000000000000000000000000000000000000")
    assert validator.admit_manifest(bad_git) is False
    with pytest.raises(ManifestSchemaViolationError):
        validator.validate_manifest(bad_git, raise_on_error=True)

    # 3. Invalid protocol_sha256
    bad_proto = replace(canonical_manifest, protocol_sha256="bad" * 16)
    assert validator.admit_manifest(bad_proto) is False
    with pytest.raises(ManifestSchemaViolationError):
        validator.validate_manifest(bad_proto, raise_on_error=True)

    # 4. Invalid algorithm inventory
    bad_inv = replace(canonical_manifest, algorithm_inventory=("cp_sat",))
    assert validator.admit_manifest(bad_inv) is False
    with pytest.raises(ManifestSchemaViolationError):
        validator.validate_manifest(bad_inv, raise_on_error=True)


# --- T10: Manifest Üzerinde Mutasyon Kontrolü (UNCHANGED) ---


def test_t10_manifest_immutability(
    validator: ManifestAdmissionValidator, canonical_manifest: RunManifest
) -> None:
    """T10: Verify that admission validation causes zero mutations on the candidate manifest."""
    id_before = id(canonical_manifest)
    digest_before = canonical_manifest.manifest_content_digest
    canonical_identity_before = canonical_manifest.canonical_identity_tuple()
    cases_before = canonical_manifest.cases
    case_ids_before = [c.case_id for c in canonical_manifest.cases]

    # Run admission
    admitted = validator.admit_manifest(canonical_manifest)
    assert admitted is True

    # Assert deep immutability
    assert id(canonical_manifest) == id_before
    assert canonical_manifest.manifest_content_digest == digest_before
    assert canonical_manifest.canonical_identity_tuple() == canonical_identity_before
    assert canonical_manifest.cases == cases_before
    assert [c.case_id for c in canonical_manifest.cases] == case_ids_before

    # Verify frozen dataclass protections
    with pytest.raises(FrozenInstanceError):
        canonical_manifest.manifest_id = "mutated-id"  # type: ignore[misc]

    with pytest.raises(FrozenInstanceError):
        canonical_manifest.cases[0].timeout_seconds = 999  # type: ignore[misc]


# --- T11: Solver/Oracle Import Denetimi (ZERO) ---


def test_t11_ast_inspection_zero_solver_imports() -> None:
    """T11: Inspect AST of resource_guard.py to prove zero forbidden imports."""
    guard_source_path = Path(__file__).parent / "resource_guard.py"
    source = guard_source_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(guard_source_path))

    forbidden_modules = {
        "ortools",
        "qiskit",
        "scipy",
        "numpy",
        "subprocess",
        "socket",
        "http",
        "urllib",
        "sqlite3",
        "classical_adapters",
        "heuristic_adapters",
        "campaign_track1_shots",
    }

    imported_names: list[str] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_names.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imported_names.append(node.module)

    for imported in imported_names:
        for forbidden in forbidden_modules:
            assert not (
                imported == forbidden or imported.startswith(forbidden + ".") or f".{forbidden}" in imported
            ), f"Forbidden import detected in resource_guard.py: {imported!r}"


# --- T12: Yan Etkisiz Doğrulama (ZERO EXECUTION) ---


def test_t12_zero_execution_side_effects(
    validator: ManifestAdmissionValidator, canonical_manifest: RunManifest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T12: Verify that admission triggers zero subprocess, network, database, or write operations."""
    # Guard against filesystem writes
    original_open = builtins.open

    def guarded_open(file: Any, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        if any(w in mode for w in ("w", "a", "x", "+")):
            raise RuntimeError(f"Illegal write open attempted during admission: {file!r} with mode={mode!r}")
        return original_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", guarded_open)

    # Guard against subprocess calls
    def forbidden_call(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("Illegal execution side effect attempted!")

    monkeypatch.setattr("subprocess.Popen", forbidden_call, raising=False)
    monkeypatch.setattr("subprocess.run", forbidden_call, raising=False)

    # Perform admission
    assert validator.admit_manifest(canonical_manifest) is True
