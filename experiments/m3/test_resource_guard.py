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


# =====================================================================
# WP7.1-02: Isolated Worker & Startup Handshake Tests (W01 through W10)
# =====================================================================

import io
import json
from experiments.m3.worker import (
    ERR_CGROUP_SELF_CHECK_FAILED,
    ERR_INVALID_COMMAND,
    ERR_IPC_PAYLOAD_LIMIT_EXCEEDED,
    ERR_STARTUP_HANDSHAKE_FAILED,
    EXPECTED_MEMORY_MAX,
    EXPECTED_MEMORY_SWAP_MAX,
    MAX_IPC_PAYLOAD_BYTES,
    START_TOKEN,
    SYNTHETIC_MARKER,
    CgroupSelfCheckError,
    IPCPayloadLimitExceededError,
    StartupHandshakeError,
    SyntheticWorkloadError,
    dispatch_synthetic_workload,
    execute_allocate_ram,
    execute_emit_json,
    execute_exit,
    execute_sleep,
    run_worker,
    serialize_ipc_payload,
    verify_cgroup_isolation,
    wait_for_startup_barrier,
)


@pytest.fixture
def mock_cgroup_v2_env(tmp_path: Path) -> dict[str, Path]:
    """Create a synthetic cgroup v2 structure with expected limits."""
    proc_cgroup = tmp_path / "proc_cgroup"
    cgroup_root = tmp_path / "sys_fs_cgroup"
    slice_rel = "qit_benchmark/case_test_01"
    slice_dir = cgroup_root / slice_rel
    slice_dir.mkdir(parents=True, exist_ok=True)

    proc_cgroup.write_text(f"0::{slice_rel}\n", encoding="utf-8")
    (slice_dir / "memory.max").write_text(f"{EXPECTED_MEMORY_MAX}\n", encoding="utf-8")
    (slice_dir / "memory.swap.max").write_text(f"{EXPECTED_MEMORY_SWAP_MAX}\n", encoding="utf-8")

    return {
        "proc_cgroup": proc_cgroup,
        "cgroup_root": cgroup_root,
        "slice_dir": slice_dir,
    }


# --- W01: START gelmeden worker (İş yükü başlamaz) ---


def test_w01_dormant_worker_does_not_execute_workload_before_start(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """W01: Worker stays dormant and never initiates synthetic workload prior to valid START."""
    dispatch_called = False

    def spy_dispatch(cmd: dict[str, Any]) -> dict[str, Any] | None:
        nonlocal dispatch_called
        dispatch_called = True
        return None

    monkeypatch.setattr("experiments.m3.worker.dispatch_synthetic_workload", spy_dispatch)

    # Empty stream (no START token provided)
    in_s = io.StringIO("")
    err_s = io.StringIO()

    with pytest.raises(SystemExit) as exc:
        run_worker(stdin_stream=in_s, stderr_stream=err_s)

    assert exc.value.code == ERR_STARTUP_HANDSHAKE_FAILED
    assert dispatch_called is False
    assert "ERR_STARTUP_HANDSHAKE_FAILED" in err_s.getvalue()


# --- W02: Geçerli START, cgroup yok (Exit 91) ---


def test_w02_valid_start_missing_cgroup_exits_91(tmp_path: Path) -> None:
    """W02: Valid START with missing cgroup hierarchy exits with code 91."""
    non_existent_proc = tmp_path / "non_existent_proc_cgroup"
    in_s = io.StringIO("START\n")
    out_s = io.StringIO()
    err_s = io.StringIO()

    with pytest.raises(SystemExit) as exc:
        run_worker(
            stdin_stream=in_s,
            stdout_stream=out_s,
            stderr_stream=err_s,
            proc_cgroup_path=non_existent_proc,
            cgroup_root=tmp_path / "sys_cgroup",
        )

    assert exc.value.code == ERR_CGROUP_SELF_CHECK_FAILED
    assert exc.value.code == 91
    assert "ERR_CGROUP_SELF_CHECK_FAILED" in err_s.getvalue()
    assert out_s.getvalue() == ""  # Zero workload output


# --- W03: Yanlış memory.max (Exit 91) ---


def test_w03_invalid_memory_max_exits_91(mock_cgroup_v2_env: dict[str, Path]) -> None:
    """W03: Mismatched or missing memory.max triggers exit code 91."""
    slice_dir = mock_cgroup_v2_env["slice_dir"]
    proc_cgroup = mock_cgroup_v2_env["proc_cgroup"]
    cgroup_root = mock_cgroup_v2_env["cgroup_root"]

    # 1. Incorrect value (512 MiB instead of 1024 MiB)
    (slice_dir / "memory.max").write_text("536870912\n", encoding="utf-8")

    in_s = io.StringIO("START\n")
    out_s = io.StringIO()
    err_s = io.StringIO()

    with pytest.raises(SystemExit) as exc:
        run_worker(
            stdin_stream=in_s,
            stdout_stream=out_s,
            stderr_stream=err_s,
            proc_cgroup_path=proc_cgroup,
            cgroup_root=cgroup_root,
        )

    assert exc.value.code == ERR_CGROUP_SELF_CHECK_FAILED
    assert exc.value.code == 91
    assert "memory.max limit mismatch" in err_s.getvalue()
    assert out_s.getvalue() == ""

    # 2. Missing memory.max file
    (slice_dir / "memory.max").unlink()
    in_s2 = io.StringIO("START\n")
    err_s2 = io.StringIO()

    with pytest.raises(SystemExit) as exc2:
        run_worker(
            stdin_stream=in_s2,
            stderr_stream=err_s2,
            proc_cgroup_path=proc_cgroup,
            cgroup_root=cgroup_root,
        )

    assert exc2.value.code == 91
    assert "'memory.max' missing" in err_s2.getvalue()


# --- W04: Yanlış memory.swap.max (Exit 91) ---


def test_w04_invalid_memory_swap_max_exits_91(mock_cgroup_v2_env: dict[str, Path]) -> None:
    """W04: Mismatched or missing memory.swap.max triggers exit code 91."""
    slice_dir = mock_cgroup_v2_env["slice_dir"]
    proc_cgroup = mock_cgroup_v2_env["proc_cgroup"]
    cgroup_root = mock_cgroup_v2_env["cgroup_root"]

    # 1. Non-zero swap (swap enabled)
    (slice_dir / "memory.swap.max").write_text("1048576\n", encoding="utf-8")

    in_s = io.StringIO("START\n")
    out_s = io.StringIO()
    err_s = io.StringIO()

    with pytest.raises(SystemExit) as exc:
        run_worker(
            stdin_stream=in_s,
            stdout_stream=out_s,
            stderr_stream=err_s,
            proc_cgroup_path=proc_cgroup,
            cgroup_root=cgroup_root,
        )

    assert exc.value.code == ERR_CGROUP_SELF_CHECK_FAILED
    assert exc.value.code == 91
    assert "memory.swap.max limit mismatch" in err_s.getvalue()
    assert out_s.getvalue() == ""

    # 2. Missing memory.swap.max file
    (slice_dir / "memory.swap.max").unlink()
    in_s2 = io.StringIO("START\n")
    err_s2 = io.StringIO()

    with pytest.raises(SystemExit) as exc2:
        run_worker(
            stdin_stream=in_s2,
            stderr_stream=err_s2,
            proc_cgroup_path=proc_cgroup,
            cgroup_root=cgroup_root,
        )

    assert exc2.value.code == 91
    assert "'memory.swap.max' missing" in err_s2.getvalue()


# --- W05: Bozuk START belirteci (Fail-closed) ---


@pytest.mark.parametrize(
    "corrupted_token",
    [
        "INVALID_TOKEN\n",
        "start\n",
        "START_EXECUTION\n",
        "1\n",
        "  \n",
        "START EXTRA\n",
    ],
)
def test_w05_corrupted_start_token_fails_closed(
    corrupted_token: str, mock_cgroup_v2_env: dict[str, Path]
) -> None:
    """W05: Corrupted or invalid start token fails closed with non-zero exit."""
    in_s = io.StringIO(corrupted_token)
    out_s = io.StringIO()
    err_s = io.StringIO()

    with pytest.raises(SystemExit) as exc:
        run_worker(
            stdin_stream=in_s,
            stdout_stream=out_s,
            stderr_stream=err_s,
            proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
            cgroup_root=mock_cgroup_v2_env["cgroup_root"],
        )

    assert exc.value.code == ERR_STARTUP_HANDSHAKE_FAILED
    assert exc.value.code != 0
    assert "ERR_STARTUP_HANDSHAKE_FAILED" in err_s.getvalue()
    assert out_s.getvalue() == ""


# --- W06: stdin EOF (Fail-closed) ---


def test_w06_stdin_eof_fails_closed(mock_cgroup_v2_env: dict[str, Path]) -> None:
    """W06: Immediate EOF on stdin fails closed with non-zero exit."""
    in_s = io.StringIO("")
    out_s = io.StringIO()
    err_s = io.StringIO()

    with pytest.raises(SystemExit) as exc:
        run_worker(
            stdin_stream=in_s,
            stdout_stream=out_s,
            stderr_stream=err_s,
            proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
            cgroup_root=mock_cgroup_v2_env["cgroup_root"],
        )

    assert exc.value.code == ERR_STARTUP_HANDSHAKE_FAILED
    assert exc.value.code != 0
    assert "Unexpected EOF" in err_s.getvalue()
    assert out_s.getvalue() == ""


# --- W07: Geçerli sentetik JSON (Şema uyumlu) ---


def test_w07_valid_synthetic_json_schema(mock_cgroup_v2_env: dict[str, Path]) -> None:
    """W07: Successful synthetic workload emits schema-compliant JSON <= 1 MiB."""
    in_s = io.StringIO("START\n")
    out_s = io.StringIO()
    err_s = io.StringIO()

    code = run_worker(
        stdin_stream=in_s,
        stdout_stream=out_s,
        stderr_stream=err_s,
        proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
        cgroup_root=mock_cgroup_v2_env["cgroup_root"],
    )

    assert code == 0
    assert err_s.getvalue() == ""

    raw_output = out_s.getvalue()
    assert len(raw_output.encode("utf-8")) <= MAX_IPC_PAYLOAD_BYTES

    payload = json.loads(raw_output.strip())
    assert isinstance(payload, dict)

    # Required contract schema fields
    assert payload["status"] == "COMPLETED"
    assert payload["is_synthetic"] is True
    assert payload["synthetic_marker"] == SYNTHETIC_MARKER
    assert payload["is_feasible"] == 1
    assert isinstance(payload["c4_duration_ns"], int)
    assert isinstance(payload["c5_duration_ns"], int)
    assert payload["makespan"] == 10
    assert isinstance(payload["schedule"], list)
    assert payload["command"] == "emit_json"


# --- W08: 1 MiB üstü JSON (Reddedilir) ---


def test_w08_oversized_json_payload_rejected(mock_cgroup_v2_env: dict[str, Path]) -> None:
    """W08: JSON payload exceeding 1 MiB is rejected fail-closed with exit code 93."""
    huge_command = {
        "command": "emit_json",
        "payload": {
            "status": "COMPLETED",
            "blob": "X" * (MAX_IPC_PAYLOAD_BYTES + 1024),
        },
    }
    in_s = io.StringIO(f"START\n{json.dumps(huge_command)}\n")
    out_s = io.StringIO()
    err_s = io.StringIO()

    with pytest.raises(SystemExit) as exc:
        run_worker(
            stdin_stream=in_s,
            stdout_stream=out_s,
            stderr_stream=err_s,
            proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
            cgroup_root=mock_cgroup_v2_env["cgroup_root"],
        )

    assert exc.value.code == ERR_IPC_PAYLOAD_LIMIT_EXCEEDED
    assert exc.value.code == 93
    assert "ERR_IPC_PAYLOAD_LIMIT_EXCEEDED" in err_s.getvalue()
    assert out_s.getvalue() == ""  # Zero oversized leak on stdout

    # Direct serializer test
    with pytest.raises(IPCPayloadLimitExceededError):
        serialize_ipc_payload({"large": "A" * (MAX_IPC_PAYLOAD_BYTES + 1)})


# --- W09: Solver/oracle import denetimi (Sıfır) ---


def test_w09_ast_inspection_zero_solver_or_oracle_imports() -> None:
    """W09: Inspect AST of worker.py to verify 0 imports of solver, oracle, or quantum packages."""
    worker_path = Path(__file__).parent / "worker.py"
    source = worker_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(worker_path))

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
        "sqlite3",
        "classical_adapters",
        "heuristic_adapters",
        "classical_solver_suite",
        "campaign_track1_shots",
        "benchmark_harness",
        "check_schedule",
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
                imported == forbidden
                or imported.startswith(forbidden + ".")
                or f".{forbidden}" in imported
            ), f"Forbidden import detected in worker.py: {imported!r}"


# --- W10: Worker'ın manifest/benchmark başlatmaması (Doğrulanır) ---


def test_w10_worker_never_invokes_manifest_or_benchmark(
    mock_cgroup_v2_env: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """W10: Worker never invokes BenchmarkRunner or benchmark manifest generation."""
    # Guard against BenchmarkRunner access
    def poison_runner(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("Illegal BenchmarkRunner invocation inside worker!")

    monkeypatch.setattr("experiments.m3.benchmark_runner.BenchmarkRunner", poison_runner, raising=False)

    # AST check: no references to BenchmarkRunner
    worker_path = Path(__file__).parent / "worker.py"
    source = worker_path.read_text(encoding="utf-8")
    assert "BenchmarkRunner" not in source
    assert "build_manifest" not in source
    assert "verify_manifest" not in source

    # Runtime check: worker executes nominal workload without touching BenchmarkRunner
    in_s = io.StringIO("START\n")
    out_s = io.StringIO()
    err_s = io.StringIO()

    code = run_worker(
        stdin_stream=in_s,
        stdout_stream=out_s,
        stderr_stream=err_s,
        proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
        cgroup_root=mock_cgroup_v2_env["cgroup_root"],
    )
    assert code == 0


# --- W11: Sentetik komut - sleep ---


def test_w11_synthetic_command_sleep(mock_cgroup_v2_env: dict[str, Path]) -> None:
    """W11: Test sleep command with bounded duration and parameter validation."""
    # Valid bounded sleep
    in_s = io.StringIO('START\n{"command": "sleep", "duration_s": 0.001}\n')
    out_s = io.StringIO()
    code = run_worker(
        stdin_stream=in_s,
        stdout_stream=out_s,
        proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
        cgroup_root=mock_cgroup_v2_env["cgroup_root"],
    )
    assert code == 0
    payload = json.loads(out_s.getvalue().strip())
    assert payload["command"] == "sleep"
    assert payload["command_result"]["executed"] is True

    # Negative duration rejected
    in_s2 = io.StringIO('START\n{"command": "sleep", "duration_s": -1.0}\n')
    err_s2 = io.StringIO()
    with pytest.raises(SystemExit) as exc:
        run_worker(
            stdin_stream=in_s2,
            stderr_stream=err_s2,
            proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
            cgroup_root=mock_cgroup_v2_env["cgroup_root"],
        )
    assert exc.value.code == ERR_INVALID_COMMAND

    # Duration exceeding 35.0s policy limit rejected
    in_s3 = io.StringIO('START\n{"command": "sleep", "duration_s": 40.0}\n')
    err_s3 = io.StringIO()
    with pytest.raises(SystemExit) as exc3:
        run_worker(
            stdin_stream=in_s3,
            stderr_stream=err_s3,
            proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
            cgroup_root=mock_cgroup_v2_env["cgroup_root"],
        )
    assert exc3.value.code == ERR_INVALID_COMMAND


# --- W12: Sentetik komut - allocate_ram ---


def test_w12_synthetic_command_allocate_ram(mock_cgroup_v2_env: dict[str, Path]) -> None:
    """W12: Test allocate_ram command with bounded allocation and validation."""
    # Valid small RAM allocation (4 KiB)
    in_s = io.StringIO('START\n{"command": "allocate_ram", "size_bytes": 4096}\n')
    out_s = io.StringIO()
    code = run_worker(
        stdin_stream=in_s,
        stdout_stream=out_s,
        proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
        cgroup_root=mock_cgroup_v2_env["cgroup_root"],
    )
    assert code == 0
    payload = json.loads(out_s.getvalue().strip())
    assert payload["command"] == "allocate_ram"
    assert payload["command_result"]["allocated_bytes"] == 4096

    # Negative size rejected
    in_s2 = io.StringIO('START\n{"command": "allocate_ram", "size_bytes": -10}\n')
    err_s2 = io.StringIO()
    with pytest.raises(SystemExit) as exc:
        run_worker(
            stdin_stream=in_s2,
            stderr_stream=err_s2,
            proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
            cgroup_root=mock_cgroup_v2_env["cgroup_root"],
        )
    assert exc.value.code == ERR_INVALID_COMMAND

    # Excessive allocation rejected (> 1.5 GiB)
    in_s3 = io.StringIO('START\n{"command": "allocate_ram", "size_bytes": 2000000000}\n')
    err_s3 = io.StringIO()
    with pytest.raises(SystemExit) as exc3:
        run_worker(
            stdin_stream=in_s3,
            stderr_stream=err_s3,
            proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
            cgroup_root=mock_cgroup_v2_env["cgroup_root"],
        )
    assert exc3.value.code == ERR_INVALID_COMMAND


# --- W13: Sentetik komut - exit ---


def test_w13_synthetic_command_exit(mock_cgroup_v2_env: dict[str, Path]) -> None:
    """W13: Test exit command terminates immediately with specified exit code."""
    in_s = io.StringIO('START\n{"command": "exit", "code": 42}\n')
    with pytest.raises(SystemExit) as exc:
        run_worker(
            stdin_stream=in_s,
            proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
            cgroup_root=mock_cgroup_v2_env["cgroup_root"],
        )
    assert exc.value.code == 42

    # Invalid exit code (> 255) rejected
    in_s2 = io.StringIO('START\n{"command": "exit", "code": 999}\n')
    err_s2 = io.StringIO()
    with pytest.raises(SystemExit) as exc2:
        run_worker(
            stdin_stream=in_s2,
            stderr_stream=err_s2,
            proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
            cgroup_root=mock_cgroup_v2_env["cgroup_root"],
        )
    assert exc2.value.code == ERR_INVALID_COMMAND


# --- W14: CLI argümanları ile komut çalıştırma ---


def test_w14_cli_arguments_dispatch(mock_cgroup_v2_env: dict[str, Path]) -> None:
    """W14: Verify CLI arguments dispatch synthetic workload after START token."""
    in_s = io.StringIO("START\n")
    out_s = io.StringIO()
    argv = ["--command", "sleep", "--duration", "0.001"]

    code = run_worker(
        stdin_stream=in_s,
        stdout_stream=out_s,
        argv=argv,
        proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
        cgroup_root=mock_cgroup_v2_env["cgroup_root"],
    )
    assert code == 0
    payload = json.loads(out_s.getvalue().strip())
    assert payload["command"] == "sleep"


# --- W15: Root cgroup tespiti ve reddi ---


def test_w15_root_cgroup_rejected(tmp_path: Path) -> None:
    """W15: Process in root cgroup (0::/) is rejected with code 91."""
    proc_cgroup = tmp_path / "proc_cgroup"
    proc_cgroup.write_text("0::/\n", encoding="utf-8")
    cgroup_root = tmp_path / "sys_cgroup"
    cgroup_root.mkdir(parents=True, exist_ok=True)

    in_s = io.StringIO("START\n")
    err_s = io.StringIO()

    with pytest.raises(SystemExit) as exc:
        run_worker(
            stdin_stream=in_s,
            stderr_stream=err_s,
            proc_cgroup_path=proc_cgroup,
            cgroup_root=cgroup_root,
        )

    assert exc.value.code == ERR_CGROUP_SELF_CHECK_FAILED
    assert exc.value.code == 91
    assert "root cgroup" in err_s.getvalue()

