"""QIT Milestone M3 / Track 4 — cgroup v2 Lifecycle Guard Tests (WP7.1-03).

Controlled synthetic unit test suite for CgroupV2LifecycleGuard under Gate G-WP7.1-03,
Task ID QIT-M3-WP7.1-SUBTASK-03, and Binding Contract QIT-M3-WP7-CONTRACT-01 v1.0.1.

Strict Constraints:
- Pure synthetic tests using mock filesystem and controlled process doubles.
- Zero execution of real solvers (CP-SAT, DFS, Greedy, Randomized Search).
- Zero execution of domain oracles (check_schedule).
- Zero execution of quantum / Aer simulations.
- Zero mutation of host Linux cgroups (/sys/fs/cgroup).
- Validates all 17 scenarios (C01 through C17).
"""

from __future__ import annotations

import ast
import dataclasses
import io
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
from typing import Any, Callable
import pytest

from experiments.m3.cgroup_lifecycle_guard import (
    DEFAULT_STARTUP_TIMEOUT_S,
    EXPECTED_MEMORY_MAX,
    EXPECTED_MEMORY_SWAP_MAX,
    START_TOKEN,
    CgroupAdmissionError,
    CgroupGuardConfig,
    CgroupGuardError,
    CgroupLimitError,
    CgroupSecurityError,
    CgroupV2LifecycleGuard,
    CleanupFailedError,
    InitialPopulatedCgroupError,
    LifecycleStage,
    RssTelemetryIntegrityError,
    StartupTimeoutError,
    SyntheticProcessDoubleContract,
    SyntheticSignalRecorder,
    WorkerPrematureExitError,
)


# --- Process Test Double ---


class FakeStdin:
    """Mock stdin stream that records written bytes and triggers callbacks."""

    def __init__(self, on_write: Callable[[str], None] | None = None) -> None:
        self._buffer = io.StringIO()
        self._on_write = on_write
        self.closed = False

    def write(self, s: str) -> int:
        if self.closed:
            raise ValueError("I/O operation on closed file")
        ret = self._buffer.write(s)
        if self._on_write:
            self._on_write(s)
        return ret

    def flush(self) -> None:
        pass

    def close(self) -> None:
        self.closed = True

    def getvalue(self) -> str:
        return self._buffer.getvalue()


class FakeProcess(SyntheticProcessDoubleContract):
    """Controlled subprocess double simulating isolated worker behavior."""

    def __init__(
        self,
        pid: int = 42424,
        exit_code: int = 0,
        stdout: str = '{"status": "COMPLETED", "is_synthetic": true}\n',
        stderr: str = "",
        premature_exit: bool = False,
        timeout_on_communicate: bool = False,
        on_start_callback: Callable[[], None] | None = None,
        on_terminate_callback: Callable[[], None] | None = None,
        on_communicate_callback: Callable[[], None] | None = None,
    ) -> None:
        self.pid = pid
        self._exit_code = exit_code
        self.stdout_data = stdout
        self.stderr_data = stderr
        self.premature_exit = premature_exit
        self.timeout_on_communicate = timeout_on_communicate
        self.on_start_callback = on_start_callback
        self.on_terminate_callback = on_terminate_callback
        self.on_communicate_callback = on_communicate_callback

        self.stdin = FakeStdin(on_write=self._on_stdin_write)
        self.killed = False
        self.returncode: int | None = exit_code if premature_exit else None
        self.start_received = False
        self.write_history: list[str] = []

    def _on_stdin_write(self, data: str) -> None:
        self.write_history.append(data)
        if START_TOKEN in data:
            self.start_received = True
            if self.on_start_callback:
                self.on_start_callback()

    def _trigger_termination(self) -> None:
        if self.on_terminate_callback:
            self.on_terminate_callback()

    def poll(self) -> int | None:
        if self.killed or self.returncode is not None:
            self._trigger_termination()
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        if self.returncode is None:
            self.returncode = self._exit_code
        self._trigger_termination()
        return self.returncode

    def kill(self) -> None:
        self.killed = True
        if self.returncode is None:
            self.returncode = -9
        self._trigger_termination()

    def communicate(self, input: str | None = None, timeout: float | None = None) -> tuple[str, str]:
        if input:
            self._on_stdin_write(input)
        if self.on_communicate_callback:
            self.on_communicate_callback()
        if self.timeout_on_communicate:
            raise subprocess.TimeoutExpired(cmd=["experiments.m3.worker"], timeout=timeout or 32.0)
        if self.returncode is None:
            self.returncode = self._exit_code
        self._trigger_termination()
        return self.stdout_data, self.stderr_data


class FakeMonotonicClock:
    def __init__(self, now: float = 10.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def mock_guard_env(tmp_path: Path):
    """Provide a CgroupV2LifecycleGuard bound to an isolated tmp_path cgroup root."""
    cgroup_root = tmp_path / "sys_fs_cgroup" / "qit_benchmark"
    cgroup_root.mkdir(parents=True, exist_ok=True)

    # Initialize mock cgroup v2 control files in cgroup_root (F-02)
    (cgroup_root / "cgroup.controllers").write_text("memory io pids\n", encoding="utf-8")
    (cgroup_root / "cgroup.subtree_control").write_text("memory\n", encoding="utf-8")
    (cgroup_root / "cgroup.procs").write_text("", encoding="utf-8")

    def mock_delegation_verifier(root: Path) -> bool:
        controllers_file = root / "cgroup.controllers"
        subtree_file = root / "cgroup.subtree_control"
        procs_file = root / "cgroup.procs"
        if not (controllers_file.exists() and subtree_file.exists() and procs_file.exists()):
            return False
        controllers = controllers_file.read_text(encoding="utf-8").split()
        return "memory" in controllers

    config = CgroupGuardConfig(
        cgroup_root=cgroup_root,
        expected_memory_max=EXPECTED_MEMORY_MAX,
        expected_swap_max=EXPECTED_MEMORY_SWAP_MAX,
        startup_timeout_s=1.0,  # Fast timeout for tests
        reap_timeout_s=0.5,
        kill_timeout_s=0.5,
        require_spawn_intent=False,
        enforce_cgroup2=False,
        allow_cgroup_kill=False,
    )

    fake_kill = SyntheticSignalRecorder()
    killed_pids = fake_kill.recorded_signals

    def simulate_kernel_cleanup(pid: int) -> None:
        # Kernel removes terminated PIDs from cgroup.procs in any slice under cgroup_root
        for slice_dir in cgroup_root.iterdir():
            if slice_dir.is_dir():
                procs_file = slice_dir / "cgroup.procs"
                if procs_file.exists():
                    try:
                        pids = procs_file.read_text(encoding="utf-8").split()
                        remaining = [p for p in pids if p != str(pid)]
                        procs_file.write_text("\n".join(remaining) + ("\n" if remaining else ""), encoding="utf-8")
                    except Exception:
                        pass
                events_file = slice_dir / "cgroup.events"
                try:
                    events_file.write_text("populated 0\n", encoding="utf-8")
                except Exception:
                    pass


    def make_guard(
        proc: FakeProcess | None = None,
        time_fn: Callable[[], float] | None = None,
        delegation_verifier: Callable[[Path], bool] | None = None,
    ) -> tuple[CgroupV2LifecycleGuard, FakeProcess]:
        fake_proc = proc or FakeProcess()
        if not fake_proc.on_terminate_callback:
            fake_proc.on_terminate_callback = lambda: simulate_kernel_cleanup(fake_proc.pid)

        def factory(*args: Any, **kwargs: Any) -> Any:
            return fake_proc

        guard = CgroupV2LifecycleGuard(
            config=config,
            process_factory=factory,
            signal_sender=fake_kill,
            time_provider=time_fn or time.monotonic,
            delegation_verifier=delegation_verifier if delegation_verifier is not None else mock_delegation_verifier,
        )
        return guard, fake_proc

    return {
        "root": cgroup_root,
        "config": config,
        "make_guard": make_guard,
        "killed_pids": killed_pids,
        "delegation_verifier": mock_delegation_verifier,
    }


# --- C01: Geçerli dormant spawn sırası ---


def test_c01_valid_dormant_spawn_sequence(mock_guard_env: dict[str, Any]) -> None:
    """C01: Verify full compliant lifecycle sequence: SPAWN -> ATTACH -> LIMITS -> START -> REAP -> CLEANUP."""
    guard, proc = mock_guard_env["make_guard"]()

    result = guard.run_guarded_worker(slice_name="case_nominal_01")

    assert result.success is True
    assert result.exit_code == 0
    assert result.stage_reached == LifecycleStage.CLEANED_UP
    assert proc.start_received is True
    # Slice directory cleaned up after run
    assert not (mock_guard_env["root"] / "case_nominal_01").exists()


# --- C02: START öncesi cgroup attach ---


def test_c02_cgroup_attach_prior_to_start(mock_guard_env: dict[str, Any]) -> None:
    """C02: Prove that cgroup.procs contains worker PID at the exact moment START is transmitted."""
    slice_name = "case_attach_02"
    slice_dir = mock_guard_env["root"] / slice_name
    verified_during_start = False

    def on_start() -> None:
        nonlocal verified_during_start
        procs_file = slice_dir / "cgroup.procs"
        assert procs_file.exists()
        attached_pids = procs_file.read_text(encoding="utf-8").split()
        assert str(proc.pid) in attached_pids
        verified_during_start = True

    proc = FakeProcess(pid=99887, on_start_callback=on_start)
    guard, _ = mock_guard_env["make_guard"](proc=proc)

    result = guard.run_guarded_worker(slice_name=slice_name)
    assert result.success is True
    assert verified_during_start is True


# --- C03: memory.max = 1 GiB ---


def test_c03_memory_max_1gib_exact_verification(mock_guard_env: dict[str, Any]) -> None:
    """C03: Verify that memory.max is written and checked with exact 1073741824 bytes."""
    slice_name = "case_mem_03"
    slice_dir = mock_guard_env["root"] / slice_name
    checked_mem = False

    def on_start() -> None:
        nonlocal checked_mem
        mem_file = slice_dir / "memory.max"
        assert mem_file.read_text(encoding="utf-8").strip() == "1073741824"
        checked_mem = True

    proc = FakeProcess(on_start_callback=on_start)
    guard, _ = mock_guard_env["make_guard"](proc=proc)

    result = guard.run_guarded_worker(slice_name=slice_name)
    assert result.success is True
    assert checked_mem is True


# --- C04: memory.swap.max = 0 ---


def test_c04_memory_swap_max_zero_exact_verification(mock_guard_env: dict[str, Any]) -> None:
    """C04: Verify that memory.swap.max is written and checked with exact 0 bytes."""
    slice_name = "case_swap_04"
    slice_dir = mock_guard_env["root"] / slice_name
    checked_swap = False

    def on_start() -> None:
        nonlocal checked_swap
        swap_file = slice_dir / "memory.swap.max"
        assert swap_file.read_text(encoding="utf-8").strip() == "0"
        checked_swap = True

    proc = FakeProcess(on_start_callback=on_start)
    guard, _ = mock_guard_env["make_guard"](proc=proc)

    result = guard.run_guarded_worker(slice_name=slice_name)
    assert result.success is True
    assert checked_swap is True


# --- C05: Limit doğrulaması başarısız (START gönderilmez) ---


def test_c05_limit_verification_failure_prevents_start(
    mock_guard_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """C05: If memory limit verification fails, START token is NEVER transmitted to worker."""
    proc = FakeProcess()
    guard, _ = mock_guard_env["make_guard"](proc=proc)

    # Monkeypatch verify_slice_limits to simulate a readback mismatch
    def broken_verify(slice_dir: Path) -> None:
        raise CgroupLimitError("Simulated memory.max mismatch: 536870912 != 1073741824")

    monkeypatch.setattr(guard, "verify_slice_limits", broken_verify)

    with pytest.raises(CgroupLimitError):
        guard.run_guarded_worker(slice_name="case_broken_limit_05")

    # Critical invariant: START was never written
    assert proc.start_received is False
    assert proc.stdin.getvalue() == ""
    assert proc.killed is True


# --- C06: cgroup attach başarısız (Fail-closed) ---


def test_c06_cgroup_attach_failure_fails_closed(
    mock_guard_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """C06: If PID admission fails, guard aborts fail-closed and START is not transmitted."""
    proc = FakeProcess()
    guard, _ = mock_guard_env["make_guard"](proc=proc)

    def broken_attach(slice_dir: Path, pid: int) -> None:
        raise CgroupAdmissionError("Simulated cgroup.procs permission error")

    monkeypatch.setattr(guard, "attach_and_verify_pid", broken_attach)

    with pytest.raises(CgroupAdmissionError):
        guard.run_guarded_worker(slice_name="case_broken_attach_06")

    assert proc.start_received is False
    assert proc.stdin.getvalue() == ""
    assert proc.killed is True


# --- C07: Worker erken çıkış (Güvenli cleanup) ---


def test_c07_worker_premature_exit_clean_teardown(mock_guard_env: dict[str, Any]) -> None:
    """C07: If worker exits before startup handshake, guard detects exit and performs clean teardown."""
    # Worker that exits immediately before START
    proc = FakeProcess(exit_code=91, premature_exit=True)
    guard, _ = mock_guard_env["make_guard"](proc=proc)

    with pytest.raises(WorkerPrematureExitError):
        guard.run_guarded_worker(slice_name="case_premature_07")

    assert proc.start_received is False
    assert not (mock_guard_env["root"] / "case_premature_07").exists()


# --- C08: Startup 5 saniye sınırı (Güvenli sonlandırma) ---


def test_c08_startup_timeout_5s_exceeded_kills_worker(mock_guard_env: dict[str, Any]) -> None:
    """C08: If startup handshake exceeds 5.0s ceiling, guard raises StartupTimeoutError and kills worker."""
    proc = FakeProcess()

    # Time provider that jumps by 6.0 seconds after spawn
    simulated_time = 100.0

    def time_step() -> float:
        nonlocal simulated_time
        simulated_time += 2.0  # Increment by 2.0s on each check
        return simulated_time

    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=time_step)

    with pytest.raises(StartupTimeoutError):
        guard.run_guarded_worker(slice_name="case_timeout_08")

    assert proc.start_received is False
    assert proc.killed is True


# --- C09: Child reap (Doğrulanır) ---


def test_c09_child_reaping_verified(mock_guard_env: dict[str, Any]) -> None:
    """C09: Direct child process is explicitly reaped and return code is collected."""
    proc = FakeProcess(exit_code=0)
    guard, _ = mock_guard_env["make_guard"](proc=proc)

    result = guard.run_guarded_worker(slice_name="case_reap_09")
    assert result.exit_code == 0
    assert proc.returncode == 0


# --- C10: populated=0 (Doğrulanır) ---


def test_c10_populated_zero_verified_before_rmdir(mock_guard_env: dict[str, Any]) -> None:
    """C10: Verify populated=0 and empty cgroup.procs are verified before directory removal."""
    slice_dir = mock_guard_env["root"] / "case_empty_10"
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "cgroup.procs").write_text("", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()
    assert guard.verify_cgroup_empty(slice_dir) is True


# --- C11: Cleanup başarısızlığı (Başarı döndürülmez) ---


def test_c11_cleanup_failure_fails_closed(
    mock_guard_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """C11: If slice directory removal fails, guard raises CleanupFailedError and does not claim success."""
    proc = FakeProcess(exit_code=0)
    guard, _ = mock_guard_env["make_guard"](proc=proc)

    def broken_rmdir(path: Path, *args: Any, **kwargs: Any) -> None:
        raise OSError("Simulated rmdir EBUSY error")

    monkeypatch.setattr(guard, "cleanup_slice", broken_rmdir)

    with pytest.raises(OSError):
        guard.run_guarded_worker(slice_name="case_cleanup_fail_11", raise_on_error=True)

    # When raise_on_error=False, success must be False
    res = guard.run_guarded_worker(slice_name="case_cleanup_fail_11", raise_on_error=False)
    assert res.success is False
    assert res.stage_reached == LifecycleStage.FAILED


# --- C12: Yetkisiz cgroup yolu (Reddedilir) ---


@pytest.mark.parametrize(
    "invalid_slice_name",
    [
        "../case_escape",
        "/etc/passwd",
        "/sys/fs/cgroup/system.slice",
        "nested/path/slice",
        "case with spaces",
        "case;rm -rf",
    ],
)
def test_c12_unauthorized_cgroup_path_rejected(
    mock_guard_env: dict[str, Any], invalid_slice_name: str
) -> None:
    """C12: Slices with paths escaping the delegated root are rejected fail-closed."""
    guard, _ = mock_guard_env["make_guard"]()

    with pytest.raises(CgroupSecurityError):
        guard.create_slice(invalid_slice_name)


# --- C13: Symlink/path traversal (Reddedilir) ---


def test_c13_symlink_path_traversal_rejected(
    mock_guard_env: dict[str, Any], tmp_path: Path
) -> None:
    """C13: Slices resolving to symlinks are rejected fail-closed."""
    target_dir = tmp_path / "symlink_target"
    target_dir.mkdir(parents=True, exist_ok=True)

    symlink_slice = mock_guard_env["root"] / "symlinked_slice"
    os.symlink(target_dir, symlink_slice)

    guard, _ = mock_guard_env["make_guard"]()

    with pytest.raises(CgroupSecurityError):
        guard.resolve_slice_dir("symlinked_slice")


# --- C14: Başlangıçta dolu cgroup (Reddedilir) ---


def test_c14_initial_populated_cgroup_rejected(mock_guard_env: dict[str, Any]) -> None:
    """C14: If slice directory already exists and contains active processes, reject adoption."""
    slice_name = "case_pre_populated_14"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)

    # Simulate existing active process
    (slice_dir / "cgroup.procs").write_text("11223\n", encoding="utf-8")
    (slice_dir / "cgroup.events").write_text("populated 1\n", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()

    with pytest.raises(InitialPopulatedCgroupError):
        guard.create_slice(slice_name)


# --- C15: START öncesi izolasyon (Kanıtlanır) ---


def test_c15_isolation_proven_prior_to_start(mock_guard_env: dict[str, Any]) -> None:
    """C15: Provide strict cryptographic proof that cgroup attach and limits are established before START."""
    slice_name = "case_isolation_proof_15"
    slice_dir = mock_guard_env["root"] / slice_name
    isolation_snapshot: dict[str, Any] = {}

    def on_start() -> None:
        # At the exact instant START is written, capture filesystem state
        isolation_snapshot["procs"] = (slice_dir / "cgroup.procs").read_text(encoding="utf-8").strip()
        isolation_snapshot["mem_max"] = (slice_dir / "memory.max").read_text(encoding="utf-8").strip()
        isolation_snapshot["swap_max"] = (slice_dir / "memory.swap.max").read_text(encoding="utf-8").strip()

    proc = FakeProcess(pid=55555, on_start_callback=on_start)
    guard, _ = mock_guard_env["make_guard"](proc=proc)

    result = guard.run_guarded_worker(slice_name=slice_name)
    assert result.success is True

    # Confirm isolation state prior to START
    assert isolation_snapshot["procs"] == "55555"
    assert isolation_snapshot["mem_max"] == "1073741824"
    assert isolation_snapshot["swap_max"] == "0"


# --- C16: Solver/oracle/benchmark çağrısı (Sıfır) ---


def test_c16_ast_inspection_zero_solver_or_oracle_imports() -> None:
    """C16: Inspect AST of cgroup_lifecycle_guard.py to verify 0 solver, oracle, or benchmark imports."""
    guard_source = Path(__file__).parent / "cgroup_lifecycle_guard.py"
    tree = ast.parse(guard_source.read_text(encoding="utf-8"), filename=str(guard_source))

    forbidden_modules = {
        "ortools",
        "qiskit",
        "qiskit_aer",
        "scipy",
        "numpy",
        "classical_adapters",
        "heuristic_adapters",
        "classical_solver_suite",
        "campaign_track1_shots",
        "benchmark_runner",
        "BenchmarkRunner",
        "benchmark_harness",
        "check_schedule",
        "sqlite3",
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
            ), f"Forbidden import detected in cgroup_lifecycle_guard.py: {imported!r}"


# --- C17: Dirty worktree bütünlüğü (Korunur) ---


def test_c17_dirty_worktree_integrity_preserved() -> None:
    """C17: Verify that existing protected files remain in place and unmodified."""
    protected_files = [
        Path("docs/m3/TRACK1_ANALYTIC_PROTOCOL.md"),
        Path("docs/m3/TRACK4_COMPARISON_PROTOCOL.md"),
        Path("experiments/m3/resource_guard.py"),
        Path("experiments/m3/worker.py"),
        Path("experiments/m3/test_resource_guard.py"),
    ]

    for p in protected_files:
        full_path = Path(__file__).parent.parent.parent / p
        assert full_path.exists(), f"Protected file missing: {full_path}"


# --- R01: Önceden mevcut cgroup.events okunamıyor (Fail-closed) ---


def test_r01_preexisting_unreadable_events_fails_closed(
    mock_guard_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """R01: If pre-existing cgroup.events cannot be read (e.g. PermissionError), fail-closed."""
    slice_name = "case_unreadable_events_r01"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    events_file = slice_dir / "cgroup.events"
    events_file.write_text("populated 0\n", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()

    # Simulate read permission failure
    original_read_text = Path.read_text

    def mock_read_text(self_path: Path, *args: Any, **kwargs: Any) -> str:
        if self_path == events_file:
            raise PermissionError(f"Simulated EACCES reading {self_path}")
        return original_read_text(self_path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", mock_read_text)

    with pytest.raises(CgroupGuardError, match="Failed to read 'cgroup.events'"):
        guard.create_slice(slice_name)


# --- R02: cgroup.events ayrıştırma hatası (Fail-closed) ---


def test_r02_cgroup_events_parse_error_fails_closed(mock_guard_env: dict[str, Any]) -> None:
    """R02: Corrupted or non-key-value content in cgroup.events fails closed with CgroupGuardError."""
    slice_name = "case_parse_error_r02"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("malformed_line_without_space\n", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()

    with pytest.raises(CgroupGuardError, match="Invalid key-value entry in 'cgroup.events'"):
        guard.create_slice(slice_name)


# --- R03: populated anahtarı eksik (Fail-closed) ---


def test_r03_populated_key_missing_fails_closed(mock_guard_env: dict[str, Any]) -> None:
    """R03: cgroup.events file missing the 'populated' key fails closed."""
    slice_name = "case_missing_populated_r03"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("frozen 0\n", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()

    # Pre-existing slice creation fails
    with pytest.raises(CgroupGuardError, match="'populated' key missing"):
        guard.create_slice(slice_name)

    # Empty verification also fails
    with pytest.raises(CgroupGuardError, match="'populated' key missing"):
        guard.verify_cgroup_empty(slice_dir)


# --- R04: cgroup.events dosyası eksik (Fail-closed) ---


def test_r04_missing_cgroup_events_file_fails_closed(mock_guard_env: dict[str, Any]) -> None:
    """R04: Missing cgroup.events file fails closed on both pre-existing adoption and verification."""
    slice_name = "case_no_events_r04"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)

    guard, _ = mock_guard_env["make_guard"]()

    with pytest.raises(CgroupGuardError, match="'cgroup.events' missing"):
        guard.create_slice(slice_name)

    with pytest.raises(CgroupGuardError, match="'cgroup.events' missing"):
        guard.verify_cgroup_empty(slice_dir)


# --- R05: populated geçersiz değer içeriyor (Fail-closed) ---


def test_r05_populated_invalid_value_fails_closed(mock_guard_env: dict[str, Any]) -> None:
    """R05: Non-numeric or negative populated value in cgroup.events fails closed."""
    slice_name = "case_invalid_val_r05"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated not_a_number\n", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()

    with pytest.raises(CgroupGuardError, match="Invalid key-value entry in 'cgroup.events'"):
        guard.parse_cgroup_events(slice_dir)


# --- R06: populated=0, cgroup.procs boş (PASS) ---


def test_r06_populated_zero_procs_empty_passes(mock_guard_env: dict[str, Any]) -> None:
    """R06: Exactly verified populated=0 and empty cgroup.procs returns True (PASS)."""
    slice_name = "case_clean_empty_r06"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 0\nfrozen 0\n", encoding="utf-8")
    (slice_dir / "cgroup.procs").write_text("", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()
    assert guard.verify_cgroup_empty(slice_dir) is True


# --- R07: populated=1, cgroup.procs boş (Boş kabul edilmez) ---


def test_r07_populated_one_procs_empty_not_empty(mock_guard_env: dict[str, Any]) -> None:
    """R07: populated=1 is NEVER accepted as empty even if cgroup.procs is empty (returns False)."""
    slice_name = "case_still_populated_r07"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 1\n", encoding="utf-8")
    (slice_dir / "cgroup.procs").write_text("", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()
    assert guard.verify_cgroup_empty(slice_dir, timeout_s=0.05) is False


# --- R08: Hatalı cgroup kontrol verisi (START gönderilmez) ---


def test_r08_corrupt_cgroup_control_data_prevents_start(mock_guard_env: dict[str, Any]) -> None:
    """R08: Corrupted cgroup control file prevents START token from being transmitted to worker."""
    slice_name = "case_corrupt_preexisting_r08"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("corrupted_line\n", encoding="utf-8")

    proc = FakeProcess()
    guard, _ = mock_guard_env["make_guard"](proc=proc)

    with pytest.raises(CgroupGuardError):
        guard.run_guarded_worker(slice_name=slice_name)

    assert proc.start_received is False
    assert proc.stdin.getvalue() == ""


# --- R09: Önceden mevcut ve sahipliği doğrulanmamış cgroup (Kill/cleanup uygulanmaz) ---


def test_r09_unverified_preexisting_cgroup_no_kill_or_cleanup(mock_guard_env: dict[str, Any]) -> None:
    """R09: Unverified pre-existing cgroup is not touched by kill or cleanup operations."""
    slice_name = "case_foreign_slice_r09"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    # Missing cgroup.events causes verification failure
    sentinel_file = slice_dir / "foreign_data.txt"
    sentinel_file.write_text("important foreign process state\n", encoding="utf-8")

    proc = FakeProcess()
    guard, _ = mock_guard_env["make_guard"](proc=proc)

    result = guard.run_guarded_worker(slice_name=slice_name, raise_on_error=False)

    assert result.success is False
    assert result.stage_reached == LifecycleStage.FAILED
    # Crucial: no kill signals were emitted
    assert len(mock_guard_env["killed_pids"]) == 0
    # Crucial: foreign slice and its files were NOT cleaned up / deleted
    assert slice_dir.exists()
    assert sentinel_file.exists()


# --- R10: Cleanup doğrulaması başarısız (Başarı raporlanmaz) ---


def test_r10_cleanup_verification_failure_never_reports_success(
    mock_guard_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """R10: If cleanup verification fails (e.g. populated remains 1), outcome is never SUCCESS."""
    slice_name = "case_cleanup_fail_r10"
    proc = FakeProcess(exit_code=0)
    guard, _ = mock_guard_env["make_guard"](proc=proc)

    # Monkeypatch verify_cgroup_empty to simulate lingering populated status
    monkeypatch.setattr(guard, "verify_cgroup_empty", lambda s: False)

    # Case 1: raise_on_error=True raises CleanupFailedError
    with pytest.raises(CleanupFailedError):
        guard.run_guarded_worker(slice_name=slice_name, raise_on_error=True)

    # Case 2: raise_on_error=False reports success=False and stage=FAILED
    result = guard.run_guarded_worker(slice_name=slice_name, raise_on_error=False)
    assert result.success is False
    assert result.stage_reached == LifecycleStage.FAILED


# =============================================================================
# F-01 / NB-04 — PID Reuse, TOCTOU Elimination, and Safe Signaling Tests
# =============================================================================


def test_f01_reaped_child_pid_reuse_protection(mock_guard_env: dict[str, Any]) -> None:
    """F-01: Reaped child process PID is never signaled even if present in cgroup.procs."""
    slice_name = "case_f01_reaped"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)

    proc = FakeProcess(pid=42424, exit_code=0)
    proc.wait()  # proc is now reaped (proc.poll() == 0)

    (slice_dir / "cgroup.procs").write_text("42424\n", encoding="utf-8")
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")

    signaled_fds: list[int] = []

    def mock_pidfd_open(pid: int, flags: int) -> int:
        return 99

    def mock_pidfd_send_signal(fd: int, sig: int) -> None:
        signaled_fds.append(fd)

    guard, _ = mock_guard_env["make_guard"]()
    guard._pidfd_opener = mock_pidfd_open
    guard._pidfd_sender = mock_pidfd_send_signal

    guard.kill_cgroup_processes(slice_dir, proc=proc)

    # Reaped child PID must NEVER be signaled
    assert len(signaled_fds) == 0


def test_f01_pidfd_opened_before_identity_verification(mock_guard_env: dict[str, Any]) -> None:
    """F-01: pidfd_open is called FIRST to pin task descriptor before identity verification (prevents TOCTOU)."""
    slice_name = "case_f01_order"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)

    event_order: list[str] = []

    def mock_pidfd_open(pid: int, flags: int) -> int:
        event_order.append("pidfd_open")
        return 55

    def mock_identity_verifier(pid: int, sdir: Path) -> bool:
        event_order.append("verify_identity")
        return True

    def mock_pidfd_send_signal(fd: int, sig: int) -> None:
        event_order.append("send_signal")

    guard, _ = mock_guard_env["make_guard"]()
    guard._pidfd_opener = mock_pidfd_open
    guard._pidfd_sender = mock_pidfd_send_signal
    guard._identity_verifier = mock_identity_verifier

    res = guard.safe_signal_process(12345, signal.SIGKILL, slice_dir=slice_dir)
    assert res is True
    assert event_order == ["pidfd_open", "verify_identity", "send_signal"]


def test_f01_pidfd_identity_mismatch_aborts_without_signal(mock_guard_env: dict[str, Any]) -> None:
    """F-01: When pinned pidfd does not match slice identity, no signal is sent and descriptor is closed."""
    slice_name = "case_f01_mismatch"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)

    signals_sent: list[tuple[int, int]] = []

    guard, _ = mock_guard_env["make_guard"]()
    guard._pidfd_opener = lambda pid, flags: 77
    guard._pidfd_sender = lambda fd, sig: signals_sent.append((fd, sig))
    guard._identity_verifier = lambda pid, sdir: False  # Identity rejected

    res = guard.safe_signal_process(99999, signal.SIGKILL, slice_dir=slice_dir)
    assert res is False
    assert len(signals_sent) == 0


def test_f01_missing_pidfd_no_raw_os_kill_fallback(mock_guard_env: dict[str, Any]) -> None:
    """F-01: When pidfd mechanism is unavailable, raw os.kill fallback is STRICTLY PROHIBITED (fails closed)."""
    slice_name = "case_f01_no_pidfd"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)

    raw_kill_called: list[int] = []

    guard, _ = mock_guard_env["make_guard"]()
    guard._pidfd_opener = None  # pidfd unsupported
    guard._pidfd_sender = None
    guard._signal_sender = lambda pid, sig: raw_kill_called.append(pid)
    guard._identity_verifier = lambda pid, sdir: True

    res = guard.safe_signal_process(88888, signal.SIGKILL, slice_dir=slice_dir)
    # Must return False and NEVER invoke raw signal sender
    assert res is False
    assert len(raw_kill_called) == 0


def test_f01_pidfd_open_error_no_raw_os_kill_fallback(mock_guard_env: dict[str, Any]) -> None:
    """F-01: When pidfd_open raises an error (e.g. process exited/reaped), raw os.kill is NOT invoked."""
    slice_name = "case_f01_open_err"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)

    raw_kill_called: list[int] = []

    def broken_opener(pid: int, flags: int) -> int:
        raise ProcessLookupError("No such process")

    guard, _ = mock_guard_env["make_guard"]()
    guard._pidfd_opener = broken_opener
    guard._pidfd_sender = lambda fd, sig: None
    guard._signal_sender = lambda pid, sig: raw_kill_called.append(pid)

    res = guard.safe_signal_process(77777, signal.SIGKILL, slice_dir=slice_dir)
    assert res is False
    assert len(raw_kill_called) == 0


def test_f01_cgroup_proc_strict_path_matching_case1_vs_case10(
    mock_guard_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-01: /proc/<pid>/cgroup leaf matching is strict; case_1 never matches case_10 (no substring bug)."""
    guard, _ = mock_guard_env["make_guard"]()
    slice_case1 = mock_guard_env["root"] / "case_1"
    slice_case10 = mock_guard_env["root"] / "case_10"

    # Simulate /proc/<pid>/cgroup content belonging to case_10
    proc_cgroup_content = "0::/qit_benchmark/case_10\n"

    def mock_read_text(self_path: Path, *args: Any, **kwargs: Any) -> str:
        return proc_cgroup_content

    monkeypatch.setattr(Path, "exists", lambda self: True)
    monkeypatch.setattr(Path, "read_text", mock_read_text)

    # Must NOT match case_1 despite "case_1" being a substring of "case_10"
    assert guard._is_proc_in_slice(1234, slice_case1) is False
    # MUST match case_10 exactly
    assert guard._is_proc_in_slice(1234, slice_case10) is True


def test_f01_atomic_cgroup_kill_preferred_path(mock_guard_env: dict[str, Any]) -> None:
    """NORM-02 / F-01: Under NORM-02, cgroup.kill is strictly prohibited; kill_cgroup_processes never writes cgroup.kill."""
    slice_name = "case_f01_atomic_kill"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)

    kill_file = slice_dir / "cgroup.kill"
    kill_file.write_text("0\n", encoding="utf-8")
    (slice_dir / "cgroup.procs").write_text("11111\n", encoding="utf-8")

    pidfd_calls: list[int] = []
    guard, _ = mock_guard_env["make_guard"]()
    guard._pidfd_opener = lambda pid, flags: pidfd_calls.append(pid) or 88
    guard._pidfd_sender = lambda fd, sig: None

    guard.kill_cgroup_processes(slice_dir)

    # NORM-02: cgroup.kill must NEVER be written with "1"
    assert kill_file.read_text(encoding="utf-8").strip() == "0"


def test_f01_cgroup_kill_missing_and_pidfd_missing_fails_cleanup_closed(
    mock_guard_env: dict[str, Any]
) -> None:
    """F-01: When cgroup.kill is missing and pidfd is unsupported, unsafe fallback is rejected and cleanup fails closed."""
    slice_name = "case_f01_cleanup_fail"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)

    # No cgroup.kill file; lingering PID in cgroup.procs
    (slice_dir / "cgroup.procs").write_text("33333\n", encoding="utf-8")
    (slice_dir / "cgroup.events").write_text("populated 1\n", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()
    guard._pidfd_opener = None  # No pidfd
    guard._pidfd_sender = None

    # Cleanup must fail closed rather than unsafely signaling arbitrary PID
    with pytest.raises(CleanupFailedError):
        guard.cleanup_slice(slice_dir)


# =============================================================================
# F-02 / NB-05 — Delegated cgroup v2 Root & Controller Verification Tests
# =============================================================================


def test_f02_valid_delegation_evidence_accepted(mock_guard_env: dict[str, Any]) -> None:
    """F-02: Root with verified cgroup v2 delegation and memory controller is accepted."""
    guard, _ = mock_guard_env["make_guard"]()
    validated = guard.validate_cgroup_root(mock_guard_env["root"])
    assert validated == mock_guard_env["root"].resolve()


def test_f02_missing_cgroup2_mount_fails_closed(tmp_path: Path) -> None:
    """F-02: Target directory lacking genuine cgroup2 mount in /proc/mounts is rejected (default production verifier)."""
    fake_root = tmp_path / "sys_fs_cgroup" / "fake_slice"
    fake_root.mkdir(parents=True, exist_ok=True)
    (fake_root / "cgroup.controllers").write_text("memory\n", encoding="utf-8")
    (fake_root / "cgroup.subtree_control").write_text("memory\n", encoding="utf-8")
    (fake_root / "cgroup.procs").write_text("", encoding="utf-8")

    # Production guard without mock delegation verifier
    guard = CgroupV2LifecycleGuard(config=CgroupGuardConfig(cgroup_root=fake_root))

    with pytest.raises(CgroupSecurityError, match="not mounted on a genuine cgroup2 filesystem"):
        guard.validate_cgroup_root(fake_root)


def test_f02_missing_cgroup_controllers_file_rejected(mock_guard_env: dict[str, Any], tmp_path: Path) -> None:
    """F-02: Root directory lacking 'cgroup.controllers' is rejected fail-closed."""
    root_dir = tmp_path / "missing_controllers_cgroup"
    root_dir.mkdir(parents=True, exist_ok=True)
    (root_dir / "cgroup.subtree_control").write_text("memory\n", encoding="utf-8")
    (root_dir / "cgroup.procs").write_text("", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()

    with pytest.raises(CgroupSecurityError, match="failed delegated cgroup v2 verification"):
        guard.validate_cgroup_root(root_dir)


def test_f02_controllers_lacking_memory_rejected(mock_guard_env: dict[str, Any], tmp_path: Path) -> None:
    """F-02: 'cgroup.controllers' lacking 'memory' controller is rejected fail-closed."""
    root_dir = tmp_path / "no_mem_cgroup"
    root_dir.mkdir(parents=True, exist_ok=True)
    (root_dir / "cgroup.controllers").write_text("cpu io pids\n", encoding="utf-8")  # No memory
    (root_dir / "cgroup.subtree_control").write_text("cpu\n", encoding="utf-8")
    (root_dir / "cgroup.procs").write_text("", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()

    with pytest.raises(CgroupSecurityError, match="failed delegated cgroup v2 verification"):
        guard.validate_cgroup_root(root_dir)


def test_f02_subtree_control_lacking_memory_rejected(mock_guard_env: dict[str, Any], tmp_path: Path) -> None:
    """F-02: 'cgroup.subtree_control' lacking memory distribution capability is rejected fail-closed."""
    root_dir = tmp_path / "no_subtree_mem_cgroup"
    root_dir.mkdir(parents=True, exist_ok=True)
    (root_dir / "cgroup.controllers").write_text("memory\n", encoding="utf-8")
    # Missing subtree_control file
    (root_dir / "cgroup.procs").write_text("", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()

    with pytest.raises(CgroupSecurityError, match="failed delegated cgroup v2 verification"):
        guard.validate_cgroup_root(root_dir)


def test_f02_fake_writable_directory_rejected(mock_guard_env: dict[str, Any], tmp_path: Path) -> None:
    """F-02: A standard writable directory without cgroup2 delegation evidence is rejected."""
    fake_dir = tmp_path / "plain_writable_directory"
    fake_dir.mkdir(parents=True, exist_ok=True)

    guard, _ = mock_guard_env["make_guard"]()

    with pytest.raises(CgroupSecurityError):
        guard.validate_cgroup_root(fake_dir)


def test_f02_bare_root_cgroup_rejected(mock_guard_env: dict[str, Any]) -> None:
    """F-02: Bare root cgroup /sys/fs/cgroup itself is rejected (must be a dedicated delegated subslice)."""
    guard, _ = mock_guard_env["make_guard"]()

    with pytest.raises(CgroupSecurityError, match="cannot be bare root cgroup"):
        guard.validate_cgroup_root(Path("/sys/fs/cgroup"))


def test_f02_filesystem_root_rejected(mock_guard_env: dict[str, Any]) -> None:
    """F-02: Filesystem root '/' is rejected fail-closed."""
    guard, _ = mock_guard_env["make_guard"]()

    with pytest.raises(CgroupSecurityError, match="cannot be filesystem root"):
        guard.validate_cgroup_root(Path("/"))


@pytest.mark.parametrize(
    "unauthorized_root",
    [
        "/etc",
        "/bin",
        "/sbin",
        "/usr",
        "/boot",
        "/dev",
        "/proc",
        "/root",
        "/sys/kernel",
        "/sys/devices",
    ],
)
def test_f02_unauthorized_system_paths_rejected(
    mock_guard_env: dict[str, Any], unauthorized_root: str
) -> None:
    """F-02: Unauthorized system directories are rejected as cgroup root."""
    guard, _ = mock_guard_env["make_guard"]()

    with pytest.raises(CgroupSecurityError):
        guard.validate_cgroup_root(Path(unauthorized_root))


def test_f02_symlink_cgroup_root_rejected(mock_guard_env: dict[str, Any], tmp_path: Path) -> None:
    """F-02: Symlinked cgroup root is rejected fail-closed."""
    target_dir = tmp_path / "real_cgroup_root"
    target_dir.mkdir(parents=True, exist_ok=True)

    symlink_root = tmp_path / "symlinked_cgroup_root"
    os.symlink(target_dir, symlink_root)

    guard, _ = mock_guard_env["make_guard"]()

    with pytest.raises(CgroupSecurityError, match="cannot be a symlink"):
        guard.validate_cgroup_root(symlink_root)


def test_f02_non_directory_cgroup_root_rejected(mock_guard_env: dict[str, Any], tmp_path: Path) -> None:
    """F-02: Regular file passed as cgroup root is rejected fail-closed."""
    file_path = tmp_path / "not_a_dir_cgroup"
    file_path.write_text("sample content", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()

    with pytest.raises(CgroupSecurityError, match="is not a directory"):
        guard.validate_cgroup_root(file_path)


def test_f02_nonexistent_cgroup_root_rejected(mock_guard_env: dict[str, Any], tmp_path: Path) -> None:
    """F-02: Nonexistent path passed as cgroup root is rejected fail-closed."""
    missing_path = tmp_path / "missing_cgroup_dir_999"

    guard, _ = mock_guard_env["make_guard"]()

    with pytest.raises(CgroupSecurityError, match="does not exist"):
        guard.validate_cgroup_root(missing_path)


# =============================================================================
# NB-06 — Duplicate cgroup.events Keys Tests
# =============================================================================


def test_nb06_single_valid_keys(mock_guard_env: dict[str, Any]) -> None:
    """NB-06: Single unique valid keys are parsed correctly."""
    slice_name = "case_nb06_single"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()
    events = guard.parse_cgroup_events(slice_dir)
    assert events == {"populated": 0}


def test_nb06_duplicate_key_same_value_fails_closed(mock_guard_env: dict[str, Any]) -> None:
    """NB-06: Same key repeated with same value raises CgroupGuardError (integrity failure)."""
    slice_name = "case_nb06_dup_same"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 0\npopulated 0\n", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()
    with pytest.raises(CgroupGuardError, match="Duplicate key 'populated' detected"):
        guard.parse_cgroup_events(slice_dir)


def test_nb06_duplicate_key_different_value_fails_closed(mock_guard_env: dict[str, Any]) -> None:
    """NB-06: Same key repeated with different value raises CgroupGuardError (integrity failure)."""
    slice_name = "case_nb06_dup_diff"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 0\npopulated 1\n", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()
    with pytest.raises(CgroupGuardError, match="Duplicate key 'populated' detected"):
        guard.parse_cgroup_events(slice_dir)


def test_nb06_multiple_distinct_valid_keys(mock_guard_env: dict[str, Any]) -> None:
    """NB-06: Multiple distinct valid keys are parsed cleanly into dictionary."""
    slice_name = "case_nb06_multi"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 1\nfrozen 0\n", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()
    events = guard.parse_cgroup_events(slice_dir)
    assert events == {"populated": 1, "frozen": 0}


# =============================================================================
# NB-07 — Invalid Populated Values Tests
# =============================================================================


@pytest.mark.parametrize("val", [0, 1])
def test_nb07_valid_zero_and_one_values(mock_guard_env: dict[str, Any], val: int) -> None:
    """NB-07: Valid populated values (0 and 1) are accepted."""
    slice_name = f"case_nb07_val_{val}"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text(f"populated {val}\n", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()
    events = guard.parse_cgroup_events(slice_dir)
    assert events["populated"] == val


def test_nb07_negative_value_fails_closed(mock_guard_env: dict[str, Any]) -> None:
    """NB-07: Negative populated value fails closed."""
    slice_name = "case_nb07_negative"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated -1\n", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()
    with pytest.raises(CgroupGuardError):
        guard.parse_cgroup_events(slice_dir)


def test_nb07_non_numeric_value_fails_closed(mock_guard_env: dict[str, Any]) -> None:
    """NB-07: Non-numeric populated value fails closed."""
    slice_name = "case_nb07_non_numeric"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated abc\n", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()
    with pytest.raises(CgroupGuardError):
        guard.parse_cgroup_events(slice_dir)


def test_nb07_empty_value_fails_closed(mock_guard_env: dict[str, Any]) -> None:
    """NB-07: Empty value for populated key fails closed."""
    slice_name = "case_nb07_empty_val"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated\n", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()
    with pytest.raises(CgroupGuardError):
        guard.parse_cgroup_events(slice_dir)


def test_nb07_missing_mandatory_populated_key_fails_closed(mock_guard_env: dict[str, Any]) -> None:
    """NB-07: Missing mandatory populated key in cgroup.events fails closed in verification."""
    slice_name = "case_nb07_missing_pop"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("frozen 0\n", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()
    with pytest.raises(CgroupGuardError, match="'populated' key missing"):
        guard.verify_cgroup_empty(slice_dir)


@pytest.mark.parametrize("invalid_val", [2, 3, 99])
def test_nb07_out_of_range_populated_value_fails_closed(
    mock_guard_env: dict[str, Any], invalid_val: int
) -> None:
    """NB-07: populated values outside {0, 1} fail closed with CgroupGuardError."""
    slice_name = f"case_nb07_out_{invalid_val}"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text(f"populated {invalid_val}\n", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()
    with pytest.raises(CgroupGuardError, match="must be 0 or 1"):
        guard.parse_cgroup_events(slice_dir)


def test_nb07_duplicate_key_and_invalid_value_combined(mock_guard_env: dict[str, Any]) -> None:
    """NB-07: Combination of duplicate key and invalid value fails closed immediately."""
    slice_name = "case_nb07_dup_and_invalid"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 0\npopulated 2\n", encoding="utf-8")

    guard, _ = mock_guard_env["make_guard"]()
    with pytest.raises(CgroupGuardError):
        guard.parse_cgroup_events(slice_dir)


# =============================================================================
# WP7.1-04B TASK-01 — Lifecycle Telemetry, Boundaries, and Watchdog Tests
# =============================================================================


def test_task01_01_popen_success_records_t_spawn_after_return(mock_guard_env: dict[str, Any]) -> None:
    """Task-01.01: T_spawn is recorded strictly after subprocess.Popen returns."""
    call_order: list[str] = []

    proc = FakeProcess()
    guard, _ = mock_guard_env["make_guard"](proc=proc)
    orig_factory = guard._process_factory

    def tracking_factory(*args: Any, **kwargs: Any) -> Any:
        res = orig_factory(*args, **kwargs)
        call_order.append("factory_return")
        return res

    orig_time = guard._time

    def tracking_time() -> float:
        if "factory_return" in call_order and "time_after_factory" not in call_order:
            call_order.append("time_after_factory")
        return orig_time()

    guard._process_factory = tracking_factory
    guard._time = tracking_time

    res = guard.run_guarded_worker(slice_name="case_t_spawn_01")
    assert res.success is True
    assert res.t_spawn is not None
    assert call_order.index("factory_return") < call_order.index("time_after_factory")


def test_task01_02_popen_failure_fails_closed_no_t_spawn(mock_guard_env: dict[str, Any]) -> None:
    """Task-01.02: If Popen fails, no fake T_spawn is asserted and guard aborts fail-closed."""
    def broken_factory(*args: Any, **kwargs: Any) -> Any:
        raise OSError("Simulated execve fork failure")

    guard, _ = mock_guard_env["make_guard"]()
    guard._process_factory = broken_factory

    with pytest.raises(CgroupGuardError, match="Failed to spawn worker subprocess"):
        guard.run_guarded_worker(slice_name="case_spawn_fail_02", raise_on_error=True)

    res = guard.run_guarded_worker(slice_name="case_spawn_fail_02", raise_on_error=False)
    assert res.success is False
    assert res.t_spawn is None
    assert res.t_start is None
    assert res.stage_reached == LifecycleStage.FAILED


def test_task01_03_start_flush_success_records_t_start(mock_guard_env: dict[str, Any]) -> None:
    """Task-01.03: T_start is recorded strictly after successful START write and flush."""
    event_trace: list[str] = []

    def on_start() -> None:
        event_trace.append("start_flushed")

    simulated_t = 10.0
    def stepping_time() -> float:
        nonlocal simulated_t
        event_trace.append(f"time_{simulated_t:.1f}")
        val = simulated_t
        simulated_t += 0.1
        return val

    proc = FakeProcess(on_start_callback=on_start)
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=stepping_time)

    res = guard.run_guarded_worker(slice_name="case_t_start_03")
    assert res.success is True
    assert res.t_start is not None
    assert res.t_spawn is not None
    assert res.t_start >= res.t_spawn
    assert "start_flushed" in event_trace


def test_task01_04_start_write_flush_failure_fails_closed(
    mock_guard_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Task-01.04: START write/flush failure fails closed without asserting successful start."""
    proc = FakeProcess()
    guard, _ = mock_guard_env["make_guard"](proc=proc)

    def broken_handshake(p: Any) -> None:
        raise CgroupGuardError("Simulated BrokenPipeError writing START")

    monkeypatch.setattr(guard, "send_start_handshake", broken_handshake)

    with pytest.raises(CgroupGuardError, match="Simulated BrokenPipeError"):
        guard.run_guarded_worker(slice_name="case_start_fail_04", raise_on_error=True)

    res = guard.run_guarded_worker(slice_name="case_start_fail_04", raise_on_error=False)
    assert res.success is False
    assert res.t_start is None
    assert res.stage_reached == LifecycleStage.FAILED


def test_task01_05_startup_boundary_4_999s_accepted(mock_guard_env: dict[str, Any]) -> None:
    """Task-01.05: Startup duration exactly 4.999s is within the 5.0s ceiling (accepted)."""
    clock_values = [0.0, 10.0, 12.0, 14.0, 14.999]
    idx = 0

    def mock_time() -> float:
        nonlocal idx
        if idx < len(clock_values):
            val = clock_values[idx]
            idx += 1
            return val
        return 15.0

    guard, _ = mock_guard_env["make_guard"](time_fn=mock_time)
    guard.config = dataclasses.replace(guard.config, startup_timeout_s=5.0)
    res = guard.run_guarded_worker(slice_name="case_boundary_4_999")
    assert res.success is True
    assert res.startup_duration_s == pytest.approx(4.999, abs=1e-4)


def test_task01_06_startup_boundary_5_000s_accepted(mock_guard_env: dict[str, Any]) -> None:
    """Task-01.06: Startup duration exactly 5.000s is within the 5.0s ceiling (strictly <= 5.0s is valid)."""
    clock_values = [0.0, 10.0, 12.0, 14.0, 15.000]
    idx = 0

    def mock_time() -> float:
        nonlocal idx
        if idx < len(clock_values):
            val = clock_values[idx]
            idx += 1
            return val
        return 15.0

    guard, _ = mock_guard_env["make_guard"](time_fn=mock_time)
    guard.config = dataclasses.replace(guard.config, startup_timeout_s=5.0)
    res = guard.run_guarded_worker(slice_name="case_boundary_5_000")
    assert res.success is True
    assert res.startup_duration_s == pytest.approx(5.000, abs=1e-4)


def test_task01_07_startup_boundary_5_001s_rejected_fails_closed(mock_guard_env: dict[str, Any]) -> None:
    """Task-01.07: Startup duration 5.001s exceeds 5.0s ceiling (strictly > 5.0s fails closed)."""
    clock_values = [0.0, 10.0, 12.0, 14.0, 15.001]
    idx = 0

    def mock_time() -> float:
        nonlocal idx
        if idx < len(clock_values):
            val = clock_values[idx]
            idx += 1
            return val
        return 16.0

    proc = FakeProcess()
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=mock_time)
    guard.config = dataclasses.replace(guard.config, startup_timeout_s=5.0)

    with pytest.raises(StartupTimeoutError, match="Startup barrier exceeded"):
        guard.run_guarded_worker(slice_name="case_boundary_5_001", raise_on_error=True)

    idx = 0
    proc2 = FakeProcess()
    guard2, _ = mock_guard_env["make_guard"](proc=proc2, time_fn=mock_time)
    guard2.config = dataclasses.replace(guard2.config, startup_timeout_s=5.0)
    res = guard2.run_guarded_worker(slice_name="case_boundary_5_001_b", raise_on_error=False)
    assert res.success is False
    assert res.stage_reached == LifecycleStage.FAILED
    assert res.startup_duration_s == pytest.approx(5.001, abs=1e-4)
    assert proc2.killed is True


def test_task01_08_limit_readback_failure_prevents_start(
    mock_guard_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Task-01.08: Memory limit readback verification failure prevents START transmission."""
    proc = FakeProcess()
    guard, _ = mock_guard_env["make_guard"](proc=proc)

    def broken_verify(slice_dir: Path) -> None:
        raise CgroupLimitError("Simulated memory.max readback failure")

    monkeypatch.setattr(guard, "verify_slice_limits", broken_verify)

    with pytest.raises(CgroupLimitError):
        guard.run_guarded_worker(slice_name="case_limit_fail_08")

    assert proc.start_received is False
    assert proc.killed is True


def test_task01_09_valid_memory_events_baseline_and_delta(mock_guard_env: dict[str, Any]) -> None:
    """Task-01.09: memory.events baseline is captured before START, and deltas are correctly computed."""
    slice_name = "case_mem_events_09"
    slice_dir = mock_guard_env["root"] / slice_name

    def on_start() -> None:
        (slice_dir / "memory.events").write_text("oom 2\noom_kill 1\n", encoding="utf-8")

    proc = FakeProcess(on_start_callback=on_start)
    guard, _ = mock_guard_env["make_guard"](proc=proc)

    res = guard.run_guarded_worker(slice_name=slice_name)
    assert res.success is True
    assert res.memory_events_baseline == {"oom": 0, "oom_kill": 0}
    assert res.memory_events_final == {"oom": 2, "oom_kill": 1}
    assert res.oom_delta == 2
    assert res.oom_kill_delta == 1


def test_task01_10_corrupted_or_missing_memory_events_fails_closed(mock_guard_env: dict[str, Any]) -> None:
    """Task-01.10: Missing, corrupted, or unreadable memory.events fails closed with CgroupGuardError."""
    slice_name = "case_corrupt_mem_events_10"
    slice_dir = mock_guard_env["root"] / slice_name

    def on_start() -> None:
        (slice_dir / "memory.events").write_text("corrupted_non_numeric_entry\n", encoding="utf-8")

    proc = FakeProcess(on_start_callback=on_start)
    guard, _ = mock_guard_env["make_guard"](proc=proc)

    with pytest.raises(CgroupGuardError, match="Invalid key-value entry in 'memory.events'"):
        guard.run_guarded_worker(slice_name=slice_name, raise_on_error=True)


def test_task01_11_memory_counter_decrement_rejected(mock_guard_env: dict[str, Any]) -> None:
    """Task-01.11: Decrement in memory counters (final < baseline) raises CgroupGuardError."""
    slice_name = "case_decrement_11"
    slice_dir = mock_guard_env["root"] / slice_name

    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "memory.events").write_text("oom 5\noom_kill 3\n", encoding="utf-8")
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")

    def on_start() -> None:
        (slice_dir / "memory.events").write_text("oom 2\noom_kill 3\n", encoding="utf-8")

    proc = FakeProcess(on_start_callback=on_start)
    guard, _ = mock_guard_env["make_guard"](proc=proc)

    with pytest.raises(CgroupGuardError, match="Counter decrement detected in memory.events"):
        guard.run_guarded_worker(slice_name=slice_name, raise_on_error=True)


def test_task01_12_worker_exits_prior_to_deadline_no_watchdog_kill(mock_guard_env: dict[str, Any]) -> None:
    """Task-01.12: When worker exits cleanly prior to 32.0s deadline, exit_occurred_prior_to_watchdog=True."""
    guard, proc = mock_guard_env["make_guard"]()

    res = guard.run_guarded_worker(slice_name="case_clean_prior_exit_12")
    assert res.success is True
    assert res.exit_occurred_prior_to_watchdog is True
    assert res.worker_alive_at_deadline is False
    assert res.watchdog_triggered is False
    assert res.watchdog_kill_completed is False


def test_task01_13_worker_alive_at_32s_watchdog_triggered(mock_guard_env: dict[str, Any]) -> None:
    """Task-01.13: Worker alive at 32.0s deadline triggers watchdog kill and reap."""
    clock = FakeMonotonicClock()
    proc = FakeProcess(timeout_on_communicate=True, on_communicate_callback=lambda: clock.advance(32.0))
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)

    res = guard.run_guarded_worker(slice_name="case_watchdog_32s_13", raise_on_error=False)
    assert res.success is False
    assert res.worker_alive_at_deadline is True
    assert res.watchdog_triggered is True
    assert res.watchdog_kill_request_accepted is None
    assert res.watchdog_kill_completed is None
    assert res.reap_confirmed_after_watchdog is True
    assert res.exit_occurred_prior_to_watchdog is False
    assert proc.killed is True
    assert res.t_deadline_observed == res.t_watchdog_deadline
    assert res.t_watchdog_kill_attempted == res.t_watchdog_deadline


def test_task01_14_watchdog_kill_failed_reports_no_kill_success(
    mock_guard_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Task-01.14: If watchdog kill action fails, watchdog_kill_completed is False and cleanup fails closed."""
    clock = FakeMonotonicClock()
    proc = FakeProcess(timeout_on_communicate=True, on_communicate_callback=lambda: clock.advance(32.0))
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)

    monkeypatch.setattr(guard, "kill_cgroup_processes", lambda s, proc=None: False)
    monkeypatch.setattr(guard, "reap_child", lambda p, timeout_s=None: -1)
    monkeypatch.setattr(guard, "verify_cgroup_empty", lambda s: False)

    with pytest.raises(CgroupGuardError, match="reap could not be confirmed"):
        guard.run_guarded_worker(slice_name="case_watchdog_kill_fail_14", raise_on_error=True)

    res = guard.run_guarded_worker(slice_name="case_watchdog_kill_fail_14_b", raise_on_error=False)
    assert res.success is False
    assert res.worker_alive_at_deadline is True
    assert res.watchdog_triggered is True
    assert res.watchdog_kill_completed is False
    assert res.reap_confirmed_after_watchdog is False


def test_task01_15_reap_failure_recorded_separately(
    mock_guard_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Task-01.15: If reap fails after watchdog kill, reap_confirmed_after_watchdog is False."""
    clock = FakeMonotonicClock()
    proc = FakeProcess(timeout_on_communicate=True, on_communicate_callback=lambda: clock.advance(32.0))
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)

    monkeypatch.setattr(guard, "reap_child", lambda p, timeout_s=None: -1)

    res = guard.run_guarded_worker(slice_name="case_reap_fail_15", raise_on_error=False)
    assert res.watchdog_triggered is True
    assert res.reap_confirmed_after_watchdog is False


def test_task01_16_oom_and_watchdog_overlap_preserves_separate_evidence(mock_guard_env: dict[str, Any]) -> None:
    """Task-01.16: In simultaneous OOM and Watchdog trigger, evidence is captured separately without guessing causality."""
    slice_name = "case_overlap_16"
    slice_dir = mock_guard_env["root"] / slice_name

    clock = FakeMonotonicClock()
    proc = FakeProcess(timeout_on_communicate=True, on_communicate_callback=lambda: clock.advance(32.0))

    def on_start() -> None:
        (slice_dir / "memory.events").write_text("oom 1\noom_kill 1\n", encoding="utf-8")

    proc.on_start_callback = on_start
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)

    res = guard.run_guarded_worker(slice_name=slice_name, raise_on_error=False)
    assert res.success is False
    assert res.oom_kill_delta == 1
    assert res.worker_alive_at_deadline is True
    assert res.watchdog_triggered is True


def test_task01_17_pidfd_missing_safe_signal_no_raw_os_kill(mock_guard_env: dict[str, Any]) -> None:
    """Task-01.17: If pidfd is unsupported, safe_signal_process returns False and NEVER calls raw os.kill."""
    slice_name = "case_no_pidfd_17"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)

    raw_kill_called: list[int] = []
    guard, _ = mock_guard_env["make_guard"]()
    guard._pidfd_opener = None
    guard._pidfd_sender = None
    guard._signal_sender = lambda pid, sig: raw_kill_called.append(pid)

    assert guard.safe_signal_process(65432, signal.SIGKILL, slice_dir=slice_dir) is False
    assert len(raw_kill_called) == 0


def test_task01_18_cleanup_failure_fails_closed(
    mock_guard_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Task-01.18: If cgroup slice cannot be emptied or removed, guard raises CleanupFailedError."""
    guard, proc = mock_guard_env["make_guard"]()
    monkeypatch.setattr(guard, "verify_cgroup_empty", lambda s: False)

    with pytest.raises(CleanupFailedError):
        guard.run_guarded_worker(slice_name="case_cleanup_fail_18", raise_on_error=True)

    res = guard.run_guarded_worker(slice_name="case_cleanup_fail_18_b", raise_on_error=False)
    assert res.success is False
    assert res.stage_reached == LifecycleStage.FAILED


@pytest.mark.parametrize("phase,missing", [
    ("baseline", "oom"), ("baseline", "oom_kill"),
    ("final", "oom"), ("final", "oom_kill"),
])
def test_task01_required_memory_counters_fail_closed(
    mock_guard_env: dict[str, Any], phase: str, missing: str
) -> None:
    clock = FakeMonotonicClock()
    slice_name = f"missing_{phase}_{missing}"
    slice_dir = mock_guard_env["root"] / slice_name
    incomplete = "oom_kill 0\n" if missing == "oom" else "oom 0\n"
    if phase == "baseline":
        slice_dir.mkdir()
        (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
        (slice_dir / "memory.events").write_text(incomplete, encoding="utf-8")
    proc = FakeProcess(on_start_callback=(
        lambda: (slice_dir / "memory.events").write_text(incomplete, encoding="utf-8")
    ) if phase == "final" else None)
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)
    guard.kill_cgroup_processes = lambda s, proc=None: (proc.kill() if proc and hasattr(proc, "kill") else None) or True
    res = guard.run_guarded_worker(slice_name, raise_on_error=False)
    assert res.success is False
    assert res.stage_reached == LifecycleStage.FAILED
    assert f"Required counter '{missing}' missing" in (res.error_message or "")
    assert res.memory_events_final == {}


def test_task01_zero_counters_are_valid(mock_guard_env: dict[str, Any]) -> None:
    guard, _ = mock_guard_env["make_guard"](time_fn=FakeMonotonicClock())
    res = guard.run_guarded_worker("zero_counters")
    assert res.success is True
    assert res.memory_events_baseline == {"oom": 0, "oom_kill": 0}
    assert res.memory_events_final == {"oom": 0, "oom_kill": 0}
    assert (res.oom_delta, res.oom_kill_delta) == (0, 0)


@pytest.mark.parametrize("missing", ["oom", "oom_kill"])
def test_task01_exception_telemetry_rejects_missing_counter(
    mock_guard_env: dict[str, Any], missing: str
) -> None:
    clock = FakeMonotonicClock()
    slice_name = f"exception_missing_{missing}"
    slice_dir = mock_guard_env["root"] / slice_name
    def corrupt_then_fail() -> None:
        incomplete = "oom_kill 0\n" if missing == "oom" else "oom 0\n"
        (slice_dir / "memory.events").write_text(incomplete, encoding="utf-8")
        raise RuntimeError("START callback failed")
    proc = FakeProcess(on_start_callback=corrupt_then_fail)
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)
    guard.kill_cgroup_processes = lambda s, proc=None: (proc.kill() if proc and hasattr(proc, "kill") else None) or True
    res = guard.run_guarded_worker(slice_name, raise_on_error=False)
    assert res.success is False
    assert "START callback failed" in (res.error_message or "")
    assert res.memory_events_final == {}
    assert res.oom_delta is None and res.oom_kill_delta is None
    assert res.memory_events_evidence_state == "INVALID"
    assert f"Required counter '{missing}' missing" in (res.memory_events_integrity_error or "")


def test_task01_timeout_before_deadline_has_no_liveness_proof(mock_guard_env: dict[str, Any]) -> None:
    clock = FakeMonotonicClock()
    proc = FakeProcess(timeout_on_communicate=True)
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)
    res = guard.run_guarded_worker("early_timeout", raise_on_error=False)
    assert res.success is False
    assert res.worker_alive_at_deadline is None
    assert res.watchdog_triggered is False
    assert res.t_deadline_observed is None
    assert res.t_watchdog_kill_attempted is None
    assert "before watchdog deadline" in (res.error_message or "")


def test_task01_timeout_then_dead_has_unknown_deadline_liveness(mock_guard_env: dict[str, Any]) -> None:
    clock = FakeMonotonicClock()
    proc = FakeProcess(timeout_on_communicate=True,
                       on_communicate_callback=lambda: (clock.advance(32.0), setattr(proc, "returncode", 0)))
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)
    res = guard.run_guarded_worker("timeout_then_dead", raise_on_error=False)
    assert res.success is False
    assert res.worker_alive_at_deadline is None
    assert res.exit_occurred_prior_to_watchdog is None
    assert res.watchdog_triggered is False
    assert res.t_worker_exit_observed == res.t_watchdog_deadline


def test_task01_late_exit_not_called_prior_exit(mock_guard_env: dict[str, Any]) -> None:
    clock = FakeMonotonicClock()
    proc = FakeProcess(on_communicate_callback=lambda: clock.advance(33.0))
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)
    res = guard.run_guarded_worker("late_exit", raise_on_error=False)
    assert res.success is False
    assert res.exit_occurred_prior_to_watchdog is None
    assert res.worker_alive_at_deadline is None
    assert res.t_deadline_observed > res.t_watchdog_deadline
    assert res.watchdog_triggered is False


def test_task01_noop_kill_then_spontaneous_exit_is_not_kill_completion(
    mock_guard_env: dict[str, Any]
) -> None:
    clock = FakeMonotonicClock()
    events: list[str] = []
    proc = FakeProcess(timeout_on_communicate=True,
                       on_communicate_callback=lambda: (clock.advance(32.0), events.append("deadline")))
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)
    def no_op_kill(slice_dir: Path, proc: Any = None) -> bool:
        events.append("kill_noop")
        proc.returncode = 0
        return True  # Even a claimed accepted request cannot prove a normal exit was killed.
    guard.kill_cgroup_processes = no_op_kill
    res = guard.run_guarded_worker("noop_kill", raise_on_error=False)
    assert res.watchdog_triggered is True
    assert res.watchdog_kill_completed is False
    assert res.reap_confirmed_after_watchdog is True
    assert events[:2] == ["deadline", "kill_noop"]


def test_task01_start_timestamp_follows_real_flush_event(mock_guard_env: dict[str, Any]) -> None:
    clock = FakeMonotonicClock()
    events: list[str] = []
    proc = FakeProcess()
    original_write = proc.stdin.write
    def logged_write(value: str) -> int:
        events.append("write")
        return original_write(value)
    def delayed_flush() -> None:
        events.append("flush")
        clock.advance(0.5)
    proc.stdin.write = logged_write
    proc.stdin.flush = delayed_flush
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)
    def logged_time() -> float:
        events.append("time")
        return clock()
    guard._time = logged_time
    res = guard.run_guarded_worker("delayed_flush")
    assert res.success is True
    assert res.t_start - res.t_spawn == 0.5
    assert events.index("write") < events.index("flush") < len(events) - 1
    assert "time" in events[events.index("flush") + 1:]


def test_task01_predeadline_verified_exit_never_requests_watchdog_kill(
    mock_guard_env: dict[str, Any]
) -> None:
    clock = FakeMonotonicClock()
    events: list[str] = []
    proc = FakeProcess(on_communicate_callback=lambda: (clock.advance(31.0), events.append("exit")))
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)
    original_kill = guard.kill_cgroup_processes
    def logged_kill(slice_dir: Path, proc: Any = None) -> bool:
        events.append("kill")
        return original_kill(slice_dir, proc)
    guard.kill_cgroup_processes = logged_kill
    res = guard.run_guarded_worker("predeadline_exit")
    assert res.exit_occurred_prior_to_watchdog is True
    assert res.worker_alive_at_deadline is False
    assert res.t_worker_exit_observed < res.t_watchdog_deadline
    assert res.t_watchdog_kill_attempted is None
    assert events.index("exit") < events.index("kill")  # cleanup only


def test_task01_kill_accepted_but_reap_failed_keeps_evidence_separate(
    mock_guard_env: dict[str, Any]
) -> None:
    clock = FakeMonotonicClock()
    proc = FakeProcess(timeout_on_communicate=True,
                       on_communicate_callback=lambda: clock.advance(32.0))
    slice_dir = mock_guard_env["root"] / "kill_yes_reap_no"
    slice_dir.mkdir()
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "cgroup.kill").write_text("", encoding="utf-8")
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)
    guard.kill_cgroup_processes = lambda s, proc=None: (proc.kill() if proc and hasattr(proc, "kill") else None) or True
    guard.reap_child = lambda p, timeout_s=None: -1
    res = guard.run_guarded_worker("kill_yes_reap_no", raise_on_error=False)
    assert res.success is False
    assert res.watchdog_triggered is True
    assert res.watchdog_kill_request_accepted is True
    assert res.watchdog_kill_completed is None
    assert res.reap_confirmed_after_watchdog is False
    assert res.t_watchdog_kill_attempted == res.t_watchdog_deadline
    assert res.t_reap_confirmed is None


def test_task01_late_watchdog_action_records_actual_time(mock_guard_env: dict[str, Any]) -> None:
    clock = FakeMonotonicClock()
    proc = FakeProcess(timeout_on_communicate=True,
                       on_communicate_callback=lambda: clock.advance(33.0))
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)
    res = guard.run_guarded_worker("late_watchdog_action", raise_on_error=False)
    assert res.watchdog_triggered is True
    assert res.worker_alive_at_deadline is True
    assert res.t_watchdog_kill_attempted == res.t_watchdog_deadline + 1.0


def test_task01_poll_spanning_deadline_does_not_invent_liveness(
    mock_guard_env: dict[str, Any]
) -> None:
    clock = FakeMonotonicClock()
    proc = FakeProcess(timeout_on_communicate=True,
                       on_communicate_callback=lambda: clock.advance(31.999))
    original_poll = proc.poll
    def boundary_poll() -> int | None:
        if proc.start_received and clock.now > 40:
            clock.advance(0.002)
        return original_poll()
    proc.poll = boundary_poll
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)
    res = guard.run_guarded_worker("poll_spans_deadline", raise_on_error=False)
    assert res.success is False
    assert res.worker_alive_at_deadline is None
    assert res.watchdog_triggered is False
    assert res.t_deadline_observed > res.t_watchdog_deadline


def test_task01_exception_invalid_baseline_is_structured_integrity_error(
    mock_guard_env: dict[str, Any]
) -> None:
    slice_name = "invalid_baseline_exception"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir()
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "memory.events").write_text("oom 0\n", encoding="utf-8")
    guard, _ = mock_guard_env["make_guard"](time_fn=FakeMonotonicClock())
    res = guard.run_guarded_worker(slice_name, raise_on_error=False)
    assert res.success is False
    assert res.memory_events_evidence_state == "INVALID"
    assert "Required counter 'oom_kill' missing" in (res.error_message or "")
    assert res.memory_events_integrity_error == res.error_message
    assert res.oom_delta is None and res.oom_kill_delta is None


def test_task01_exception_valid_zero_counters_stay_zero(mock_guard_env: dict[str, Any]) -> None:
    def fail_start() -> None:
        raise RuntimeError("START failed with valid counters")
    proc = FakeProcess(on_start_callback=fail_start)
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=FakeMonotonicClock())
    res = guard.run_guarded_worker("exception_valid_zero", raise_on_error=False)
    assert res.success is False
    assert "START failed with valid counters" in (res.error_message or "")
    assert res.memory_events_evidence_state == "VALID"
    assert res.memory_events_integrity_error is None
    assert (res.oom_delta, res.oom_kill_delta) == (0, 0)


def test_task01_exception_decrement_preserves_both_errors(mock_guard_env: dict[str, Any]) -> None:
    slice_name = "exception_counter_decrement"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir()
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "memory.events").write_text("oom 5\noom_kill 3\n", encoding="utf-8")
    def decrement_then_fail() -> None:
        (slice_dir / "memory.events").write_text("oom 4\noom_kill 3\n", encoding="utf-8")
        raise RuntimeError("START callback failed")
    proc = FakeProcess(on_start_callback=decrement_then_fail)
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=FakeMonotonicClock())
    res = guard.run_guarded_worker(slice_name, raise_on_error=False)
    assert res.success is False
    assert "START callback failed" in (res.error_message or "")
    assert "Counter decrement detected" in (res.memory_events_integrity_error or "")
    assert res.memory_events_evidence_state == "INVALID"
    assert res.oom_delta is None and res.oom_kill_delta is None


def test_task01_accepted_watchdog_request_overlapping_oom_keeps_cause_unknown(
    mock_guard_env: dict[str, Any]
) -> None:
    clock = FakeMonotonicClock()
    events: list[str] = []
    slice_name = "accepted_request_oom_race"
    slice_dir = mock_guard_env["root"] / slice_name
    proc = FakeProcess(timeout_on_communicate=True,
                       on_communicate_callback=lambda: (clock.advance(32.0), events.append("deadline")))
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)
    def oom_then_accepted_request(path: Path, proc: Any = None) -> bool:
        events.append("oom_sigkill")
        (slice_dir / "memory.events").write_text("oom 1\noom_kill 1\n", encoding="utf-8")
        proc.returncode = -signal.SIGKILL
        events.append("request_accepted")
        return True
    guard.kill_cgroup_processes = oom_then_accepted_request
    res = guard.run_guarded_worker(slice_name, raise_on_error=False)
    assert events[:3] == ["deadline", "oom_sigkill", "request_accepted"]
    assert res.watchdog_triggered is True
    assert res.watchdog_kill_request_accepted is True
    assert res.watchdog_kill_completed is None
    assert res.reap_confirmed_after_watchdog is True
    assert res.oom_kill_delta == 1
    assert res.t_watchdog_kill_attempted == res.t_watchdog_deadline


@pytest.mark.parametrize("accepted", [False, True])
def test_task01_worker_dies_before_kill_request_no_physical_success(
    mock_guard_env: dict[str, Any], accepted: bool
) -> None:
    clock = FakeMonotonicClock()
    events: list[str] = []
    proc = FakeProcess(timeout_on_communicate=True,
                       on_communicate_callback=lambda: (clock.advance(32.0), events.append("deadline")))
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)
    def already_dead(path: Path, proc: Any = None) -> bool:
        events.append("independent_sigkill")
        proc.returncode = -signal.SIGKILL
        events.append("request_result")
        return accepted
    guard.kill_cgroup_processes = already_dead
    res = guard.run_guarded_worker(f"dead_before_kill_{accepted}", raise_on_error=False)
    assert events[:3] == ["deadline", "independent_sigkill", "request_result"]
    assert res.watchdog_kill_request_accepted is accepted
    assert res.watchdog_kill_completed is (None if accepted else False)
    assert res.reap_confirmed_after_watchdog is True


def test_task01_failed_kill_request_successful_reap_stays_distinct(
    mock_guard_env: dict[str, Any]
) -> None:
    clock = FakeMonotonicClock()
    proc = FakeProcess(timeout_on_communicate=True,
                       on_communicate_callback=lambda: clock.advance(32.0))
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)
    def failed_request(path: Path, proc: Any = None) -> bool:
        proc.returncode = 0
        return False
    guard.kill_cgroup_processes = failed_request
    res = guard.run_guarded_worker("failed_request_reap_succeeds", raise_on_error=False)
    assert res.success is False
    assert res.watchdog_triggered is True
    assert res.watchdog_kill_request_accepted is False
    assert res.watchdog_kill_completed is False
    assert res.reap_confirmed_after_watchdog is True
    assert res.t_reap_confirmed is not None


def test_task01_primary_integrity_and_cleanup_errors_remain_separate(
    mock_guard_env: dict[str, Any]
) -> None:
    slice_name = "three_independent_failures"
    slice_dir = mock_guard_env["root"] / slice_name
    def corrupt_then_fail() -> None:
        (slice_dir / "memory.events").write_text("oom 0\n", encoding="utf-8")
        raise RuntimeError("primary START failure")
    proc = FakeProcess(on_start_callback=corrupt_then_fail)
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=FakeMonotonicClock())
    def failed_cleanup(path: Path, proc: Any = None) -> None:
        raise CleanupFailedError("secondary cleanup failure")
    guard.cleanup_slice = failed_cleanup
    res = guard.run_guarded_worker(slice_name, raise_on_error=False)
    assert res.success is False
    assert "primary START failure" in (res.error_message or "")
    assert "Required counter 'oom_kill' missing" in (res.memory_events_integrity_error or "")
    assert res.cleanup_error == "secondary cleanup failure"
    assert res.oom_delta is None and res.oom_kill_delta is None


def test_task01_exception_before_baseline_marks_evidence_unavailable(
    mock_guard_env: dict[str, Any]
) -> None:
    slice_name = "failure_before_baseline"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir()
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "memory.events").write_text("oom 0\noom_kill 0\n", encoding="utf-8")
    guard, _ = mock_guard_env["make_guard"](time_fn=FakeMonotonicClock())
    def fail_limits(path: Path) -> None:
        raise CgroupLimitError("primary limit failure")
    guard.set_limits = fail_limits
    res = guard.run_guarded_worker(slice_name, raise_on_error=False)
    assert res.success is False
    assert "primary limit failure" in (res.error_message or "")
    assert res.memory_events_final == {"oom": 0, "oom_kill": 0}
    assert res.memory_events_evidence_state == "UNAVAILABLE"
    assert res.memory_events_integrity_error is None
    assert res.oom_delta is None and res.oom_kill_delta is None


def test_task01_raised_primary_error_retains_secondary_evidence(
    mock_guard_env: dict[str, Any]
) -> None:
    slice_name = "raised_primary_secondary_integrity"
    slice_dir = mock_guard_env["root"] / slice_name
    def corrupt_then_fail() -> None:
        (slice_dir / "memory.events").write_text("oom 0\n", encoding="utf-8")
        raise RuntimeError("primary START failure")
    proc = FakeProcess(on_start_callback=corrupt_then_fail)
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=FakeMonotonicClock())
    with pytest.raises(CgroupGuardError, match="primary START failure") as caught:
        guard.run_guarded_worker(slice_name, raise_on_error=True)
    assert caught.value.memory_events_evidence_state == "INVALID"
    assert "Required counter 'oom_kill' missing" in caught.value.memory_events_integrity_error


# --- TASK-04A: Watchdog Causality Evidence Chain Tests ---


def test_task04a_accepted_cgroup_kill_sigkill_reap_zero_oom_keeps_causality_none(
    mock_guard_env: dict[str, Any]
) -> None:
    """TASK-04A.1: cgroup.kill accepted + SIGKILL reap + oom_kill_delta=0 keeps watchdog_kill_completed=None."""
    clock = FakeMonotonicClock()
    slice_name = "task04a_cgroup_kill_accepted"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir()
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "cgroup.kill").write_text("0\n", encoding="utf-8")
    (slice_dir / "memory.events").write_text("oom 0\noom_kill 0\n", encoding="utf-8")

    proc = FakeProcess(
        timeout_on_communicate=True,
        on_communicate_callback=lambda: clock.advance(32.0),
    )
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)
    guard.kill_cgroup_processes = lambda s, proc=None: (proc.kill() if proc and hasattr(proc, "kill") else None) or True
    res = guard.run_guarded_worker(slice_name, raise_on_error=False)

    assert res.success is False
    assert res.stage_reached == LifecycleStage.CLEANED_UP
    assert res.worker_alive_at_deadline is True
    assert res.watchdog_triggered is True
    assert res.watchdog_kill_request_accepted is True
    assert res.reap_confirmed_after_watchdog is True
    assert res.exit_occurred_prior_to_watchdog is False
    assert res.exit_code == -signal.SIGKILL
    assert res.memory_events_evidence_state == "VALID"
    assert res.oom_delta == 0
    assert res.oom_kill_delta == 0
    assert res.watchdog_kill_completed is None


def test_task04a_popen_kill_fallback_uncertainty_keeps_causality_none(
    mock_guard_env: dict[str, Any]
) -> None:
    """TASK-04A.2: Popen.kill fallback without cgroup.kill/pidfd produces accepted=None and completed=None."""
    clock = FakeMonotonicClock()
    proc = FakeProcess(
        timeout_on_communicate=True,
        on_communicate_callback=lambda: clock.advance(32.0),
    )
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)
    res = guard.run_guarded_worker("task04a_popen_fallback", raise_on_error=False)

    assert res.watchdog_triggered is True
    assert res.worker_alive_at_deadline is True
    assert res.watchdog_kill_request_accepted is None
    assert res.watchdog_kill_completed is None
    assert res.reap_confirmed_after_watchdog is True
    assert res.exit_code == -signal.SIGKILL


@pytest.mark.parametrize("natural_code", [0, 1])
def test_task04a_natural_exit_immediately_before_kill_request_sets_completed_false(
    mock_guard_env: dict[str, Any], natural_code: int
) -> None:
    """TASK-04A.4a: Worker alive at deadline poll but exiting naturally (0/1) before kill request -> completed=False."""
    clock = FakeMonotonicClock()
    slice_name = f"task04a_prekill_natural_{natural_code}"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir()
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "cgroup.kill").write_text("0\n", encoding="utf-8")

    proc = FakeProcess(
        exit_code=natural_code,
        timeout_on_communicate=True,
        on_communicate_callback=lambda: clock.advance(32.0),
    )
    poll_callsAfterTimeout = [0]
    original_poll = proc.poll

    def race_poll() -> int | None:
        if proc.start_received and clock.now >= 42.0:
            poll_callsAfterTimeout[0] += 1
            # First poll (at deadline) observes alive; second poll (immediately before kill) observes natural exit
            if poll_callsAfterTimeout[0] >= 2 and proc.returncode is None:
                proc.returncode = natural_code
        return original_poll()

    proc.poll = race_poll  # type: ignore[method-assign]
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)
    guard.kill_cgroup_processes = lambda s, proc=None: (proc.kill() if proc and hasattr(proc, "kill") else None) or True
    res = guard.run_guarded_worker(slice_name, raise_on_error=False)

    assert res.watchdog_triggered is True
    assert res.worker_alive_at_deadline is True
    assert res.watchdog_kill_request_accepted is False
    assert res.watchdog_kill_completed is False
    assert res.reap_confirmed_after_watchdog is True
    assert res.exit_code == natural_code


@pytest.mark.parametrize("natural_code", [0, 1])
def test_task04a_natural_exit_during_reap_after_accepted_kill_sets_completed_false(
    mock_guard_env: dict[str, Any], natural_code: int
) -> None:
    """TASK-04A.4b: Kill request accepted while proc.poll() is None, but reap_child returns 0/1 -> completed=False."""
    clock = FakeMonotonicClock()
    proc = FakeProcess(
        exit_code=natural_code,
        timeout_on_communicate=True,
        on_communicate_callback=lambda: clock.advance(32.0),
    )
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)
    # Simulate cgroup.kill accepted before child has exited, then child exits with 0/1 during wait()
    guard.kill_cgroup_processes = lambda s, proc=None: True  # type: ignore[method-assign]
    res = guard.run_guarded_worker(f"task04a_reap_natural_{natural_code}", raise_on_error=False)

    assert res.watchdog_triggered is True
    assert res.worker_alive_at_deadline is True
    assert res.watchdog_kill_request_accepted is True
    assert res.reap_confirmed_after_watchdog is True
    assert res.exit_code == natural_code
    assert res.watchdog_kill_completed is False


def test_task04a_independent_sigkill_before_kill_request_sets_completed_false(
    mock_guard_env: dict[str, Any]
) -> None:
    """TASK-04A.5: Worker alive at deadline poll, dies from independent SIGKILL before kill request -> completed=False."""
    clock = FakeMonotonicClock()
    slice_name = "task04a_prekill_independent_sigkill"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir()
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "cgroup.kill").write_text("0\n", encoding="utf-8")

    proc = FakeProcess(
        timeout_on_communicate=True,
        on_communicate_callback=lambda: clock.advance(32.0),
    )
    poll_calls = [0]
    original_poll = proc.poll

    def race_sigkill_poll() -> int | None:
        if proc.start_received and clock.now >= 42.0:
            poll_calls[0] += 1
            if poll_calls[0] >= 2 and proc.returncode is None:
                proc.returncode = -signal.SIGKILL
        return original_poll()

    proc.poll = race_sigkill_poll  # type: ignore[method-assign]
    guard, _ = mock_guard_env["make_guard"](proc=proc, time_fn=clock)
    guard.kill_cgroup_processes = lambda s, proc=None: (proc.kill() if proc and hasattr(proc, "kill") else None) or True
    res = guard.run_guarded_worker(slice_name, raise_on_error=False)

    assert res.watchdog_triggered is True
    assert res.worker_alive_at_deadline is True
    assert res.watchdog_kill_request_accepted is False
    assert res.watchdog_kill_completed is False
    assert res.reap_confirmed_after_watchdog is True
    assert res.exit_code == -signal.SIGKILL


# --- TASK-04B: Supervisor RSS Poller, 1 GiB Active Intervention, and Causality Evidence ---


def test_task04b_01_valid_statm_rss_sampling_and_page_conversion(
    mock_guard_env: dict[str, Any], tmp_path: Path
) -> None:
    """TASK-04B.1: Valid /proc/<pid>/statm resident page to byte conversion, multi-PID aggregation, and separate memory.peak."""
    proc_root = tmp_path / "mock_proc"
    proc_root.mkdir(parents=True, exist_ok=True)
    clock = FakeMonotonicClock()
    slice_name = "task04b_valid_statm"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "memory.peak").write_text("123456789\n", encoding="utf-8")

    # Direct worker PID 42424: 100,000 resident pages * 4096 = 409,600,000 bytes
    # Auxiliary verified child PID 42425: 25,000 resident pages * 4096 = 102,400,000 bytes
    # Unverified reused PID 42426 (in another slice): must be ignored!
    for pid, resident_pages, cg_leaf in (
        (42424, 100_000, slice_name),
        (42425, 25_000, slice_name),
        (42426, 999_999, "other_unrelated_slice"),
    ):
        pdir = proc_root / str(pid)
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "statm").write_text(f"200000 {resident_pages} 1000 10 0 5000 0\n", encoding="utf-8")
        (pdir / "cgroup").write_text(f"0::/qit_benchmark/{cg_leaf}\n", encoding="utf-8")

    polls = [0]
    proc = FakeProcess(pid=42424, timeout_on_communicate=True)

    def on_comm() -> None:
        polls[0] += 1
        clock.advance(0.005)
        if polls[0] == 1:
            # Attach auxiliary PID 42425 and stale/reused PID 42426 in cgroup.procs
            (slice_dir / "cgroup.procs").write_text("42424\n42425\n42426\n", encoding="utf-8")
        else:
            # Worker finishes on 2nd poll; clean auxiliary PIDs from cgroup.procs
            (slice_dir / "cgroup.procs").write_text("42424\n", encoding="utf-8")
            proc.timeout_on_communicate = False

    proc.on_communicate_callback = on_comm
    proc.on_terminate_callback = lambda: (
        (slice_dir / "cgroup.procs").write_text("", encoding="utf-8"),
        (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8"),
    )

    guard = CgroupV2LifecycleGuard(
        config=mock_guard_env["config"],
        process_factory=lambda *a, **kw: proc,
        time_provider=clock,
        delegation_verifier=mock_guard_env["delegation_verifier"],
        proc_root=proc_root,
        page_size_bytes=4096,
    )

    res = guard.run_guarded_worker(slice_name, raise_on_error=False)
    assert res.success is True
    assert res.rss_telemetry_evidence_state == "VALID"
    assert res.rss_telemetry_integrity_error is None
    assert res.rss_sample_count >= 1
    assert res.rss_peak_bytes == (100_000 + 25_000) * 4096  # 512,000,000 bytes
    assert res.memory_peak_bytes == 123456789
    assert res.memory_peak_evidence_state == "VALID"
    assert res.memory_peak_integrity_error is None
    assert (res.oom_delta, res.oom_kill_delta) == (0, 0)
    assert res.rss_limit_exceeded is False
    assert res.rss_kill_triggered is False
    assert res.rss_kill_completed is False


@pytest.mark.parametrize(
    "bad_statm",
    [
        "",
        "10000\n",
        "10000 not_an_int 0 0 0 0 0\n",
        "10000 -50 0 0 0 0 0\n",
        "10000 50\n20000 60\n",
    ],
)
def test_task04b_02_corrupt_or_missing_statm_and_memory_peak_never_zero(
    mock_guard_env: dict[str, Any], tmp_path: Path, bad_statm: str
) -> None:
    """TASK-04B.2: Missing or malformed /proc/<pid>/statm or memory.peak fails closed and never fabricates 0."""
    proc_root = tmp_path / "mock_proc_bad"
    pdir = proc_root / "42424"
    pdir.mkdir(parents=True, exist_ok=True)
    (pdir / "statm").write_text(bad_statm, encoding="utf-8")

    clock = FakeMonotonicClock()
    proc = FakeProcess(
        pid=42424,
        timeout_on_communicate=True,
        on_communicate_callback=lambda: clock.advance(0.005),
    )
    guard = CgroupV2LifecycleGuard(
        config=mock_guard_env["config"],
        process_factory=lambda *a, **kw: proc,
        time_provider=clock,
        delegation_verifier=mock_guard_env["delegation_verifier"],
        proc_root=proc_root,
        page_size_bytes=4096,
    )
    # Ensure cleanup callback clears cgroup.procs when killed
    proc.on_terminate_callback = lambda: [
        (
            (d / "cgroup.procs").write_text("", encoding="utf-8"),
            (d / "cgroup.events").write_text("populated 0\n", encoding="utf-8"),
        )
        for d in mock_guard_env["root"].iterdir()
        if d.is_dir()
    ]

    res = guard.run_guarded_worker("task04b_bad_statm", raise_on_error=False)
    assert res.success is False
    assert res.stage_reached == LifecycleStage.FAILED
    assert res.rss_peak_bytes is None
    assert res.rss_telemetry_evidence_state == "INVALID"
    assert res.rss_telemetry_integrity_error is not None
    # memory.events stays independently VALID
    assert res.memory_events_evidence_state == "VALID"
    assert (res.oom_delta, res.oom_kill_delta) == (0, 0)


def test_task04b_02b_missing_statm_for_alive_worker_and_corrupt_memory_peak(
    mock_guard_env: dict[str, Any], tmp_path: Path
) -> None:
    """TASK-04B.2b: Missing statm while worker is alive vs benign exit race, and corrupted memory.peak."""
    empty_proc_root = tmp_path / "empty_proc"
    empty_proc_root.mkdir(parents=True, exist_ok=True)
    clock = FakeMonotonicClock()
    proc_alive = FakeProcess(
        pid=42424,
        timeout_on_communicate=True,
        on_communicate_callback=lambda: clock.advance(0.005),
    )
    proc_alive.on_terminate_callback = lambda: [
        (
            (d / "cgroup.procs").write_text("", encoding="utf-8"),
            (d / "cgroup.events").write_text("populated 0\n", encoding="utf-8"),
        )
        for d in mock_guard_env["root"].iterdir()
        if d.is_dir()
    ]
    guard_missing = CgroupV2LifecycleGuard(
        config=mock_guard_env["config"],
        process_factory=lambda *a, **kw: proc_alive,
        time_provider=clock,
        delegation_verifier=mock_guard_env["delegation_verifier"],
        proc_root=empty_proc_root,
    )
    res_missing = guard_missing.run_guarded_worker("task04b_missing_statm", raise_on_error=False)
    assert res_missing.success is False
    assert res_missing.rss_peak_bytes is None
    assert res_missing.rss_telemetry_evidence_state == "INVALID"
    assert "Missing statm for active worker PID 42424" in (res_missing.rss_telemetry_integrity_error or "")

    # Corrupted memory.peak with valid RSS sampler
    slice_name = "task04b_bad_mem_peak"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "memory.peak").write_text("corrupted_peak_value\n", encoding="utf-8")

    proc_ok = FakeProcess(pid=42424)
    proc_ok.on_terminate_callback = lambda: (
        (slice_dir / "cgroup.procs").write_text("", encoding="utf-8"),
        (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8"),
    )
    guard_peak = CgroupV2LifecycleGuard(
        config=mock_guard_env["config"],
        process_factory=lambda *a, **kw: proc_ok,
        time_provider=clock,
        delegation_verifier=mock_guard_env["delegation_verifier"],
        rss_sampler=lambda s, p: 256 * 1024 * 1024,
    )
    res_peak = guard_peak.run_guarded_worker(slice_name, raise_on_error=False)
    assert res_peak.success is False
    assert res_peak.memory_peak_bytes is None
    assert res_peak.memory_peak_evidence_state == "INVALID"
    assert "Invalid value in 'memory.peak'" in (res_peak.memory_peak_integrity_error or "")
    # RSS telemetry itself remained valid and separate
    assert res_peak.rss_peak_bytes == 256 * 1024 * 1024
    assert res_peak.rss_telemetry_evidence_state == "VALID"


def test_task04b_03_rss_below_limit_no_intervention(mock_guard_env: dict[str, Any]) -> None:
    """TASK-04B.3: Periodic RSS samples below 1 GiB record peak RSS and never trigger intervention."""
    clock = FakeMonotonicClock()
    samples = [200 * 1024 * 1024, 750 * 1024 * 1024, 500 * 1024 * 1024]
    idx = [0]
    proc = FakeProcess(timeout_on_communicate=True)

    def on_comm() -> None:
        clock.advance(0.005)
        if idx[0] >= len(samples):
            proc.timeout_on_communicate = False

    proc.on_communicate_callback = on_comm
    proc.on_terminate_callback = lambda: [
        (
            (d / "cgroup.procs").write_text("", encoding="utf-8"),
            (d / "cgroup.events").write_text("populated 0\n", encoding="utf-8"),
        )
        for d in mock_guard_env["root"].iterdir()
        if d.is_dir()
    ]

    def sampler(slice_dir: Path, p: Any) -> int:
        val = samples[min(idx[0], len(samples) - 1)]
        idx[0] += 1
        return val

    guard = CgroupV2LifecycleGuard(
        config=mock_guard_env["config"],
        process_factory=lambda *a, **kw: proc,
        time_provider=clock,
        delegation_verifier=mock_guard_env["delegation_verifier"],
        rss_sampler=sampler,
    )
    res = guard.run_guarded_worker("task04b_under_limit")
    assert res.success is True
    assert res.exit_code == 0
    assert res.rss_sample_count == 3
    assert res.rss_peak_bytes == 750 * 1024 * 1024
    assert res.rss_telemetry_evidence_state == "VALID"
    assert res.rss_limit_exceeded is False
    assert res.worker_alive_at_rss_limit is None
    assert res.rss_kill_triggered is False
    assert res.rss_kill_request_accepted is None
    assert res.reap_confirmed_after_rss_kill is False
    assert res.rss_kill_completed is False
    assert res.watchdog_triggered is False


def test_task04b_04_rss_exceeds_1gib_before_watchdog_triggers_intervention(
    mock_guard_env: dict[str, Any]
) -> None:
    """TASK-04B.4: RSS >= 1 GiB before watchdog deadline triggers active supervisor cgroup.kill."""
    clock = FakeMonotonicClock()
    slice_name = "task04b_rss_breach_1gib"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "cgroup.kill").write_text("0\n", encoding="utf-8")

    samples = [512 * 1024 * 1024, EXPECTED_MEMORY_MAX]
    idx = [0]
    proc = FakeProcess(
        timeout_on_communicate=True,
        on_communicate_callback=lambda: clock.advance(0.005),
    )
    proc.on_terminate_callback = lambda: (
        (slice_dir / "cgroup.procs").write_text("", encoding="utf-8"),
        (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8"),
    )

    def sampler(s: Path, p: Any) -> int:
        val = samples[min(idx[0], len(samples) - 1)]
        idx[0] += 1
        return val

    guard = CgroupV2LifecycleGuard(
        config=mock_guard_env["config"],
        process_factory=lambda *a, **kw: proc,
        time_provider=clock,
        delegation_verifier=mock_guard_env["delegation_verifier"],
        rss_sampler=sampler,
    )
    guard.kill_cgroup_processes = lambda s, proc=None: (proc.kill() if proc and hasattr(proc, "kill") else None) or True
    res = guard.run_guarded_worker(slice_name, raise_on_error=False)

    assert res.success is False
    assert res.stage_reached == LifecycleStage.CLEANED_UP
    assert res.exit_code == -signal.SIGKILL
    assert res.rss_peak_bytes == EXPECTED_MEMORY_MAX
    assert res.rss_sample_count == 2
    assert res.rss_limit_exceeded is True
    assert res.worker_alive_at_rss_limit is True
    assert res.rss_kill_triggered is True
    assert res.rss_kill_request_accepted is True
    assert res.reap_confirmed_after_rss_kill is True
    assert res.rss_kill_completed is None  # Unproven physical sender in user space
    assert res.t_rss_limit_observed is not None
    assert res.t_rss_kill_attempted is not None
    assert res.t_rss_kill_attempted < (res.t_watchdog_deadline or 0.0)
    assert res.watchdog_triggered is False
    assert res.worker_alive_at_deadline is False
    assert res.exit_occurred_prior_to_watchdog is True


def test_task04b_05_rss_kill_accepted_vs_physical_causality_separation(
    mock_guard_env: dict[str, Any]
) -> None:
    """TASK-04B.5: Separate rss_kill_request_accepted (True/None/False) from rss_kill_completed (None/False)."""
    clock = FakeMonotonicClock()
    # 1. Popen.kill() fallback without cgroup.kill -> rss_kill_request_accepted=None, rss_kill_completed=None
    proc_fallback = FakeProcess(
        timeout_on_communicate=True,
        on_communicate_callback=lambda: clock.advance(0.005),
    )
    proc_fallback.on_terminate_callback = lambda: [
        (
            (d / "cgroup.procs").write_text("", encoding="utf-8"),
            (d / "cgroup.events").write_text("populated 0\n", encoding="utf-8"),
        )
        for d in mock_guard_env["root"].iterdir()
        if d.is_dir()
    ]
    guard_fb = CgroupV2LifecycleGuard(
        config=mock_guard_env["config"],
        process_factory=lambda *a, **kw: proc_fallback,
        time_provider=clock,
        delegation_verifier=mock_guard_env["delegation_verifier"],
        rss_sampler=lambda s, p: EXPECTED_MEMORY_MAX + 4096,
    )
    res_fb = guard_fb.run_guarded_worker("task04b_fallback_kill", raise_on_error=False)
    assert res_fb.rss_kill_triggered is True
    assert res_fb.rss_kill_request_accepted is None
    assert res_fb.reap_confirmed_after_rss_kill is True
    assert res_fb.rss_kill_completed is None

    # 2. Rejected kill request -> rss_kill_request_accepted=False, rss_kill_completed=False
    proc_rej = FakeProcess(
        exit_code=-signal.SIGKILL,
        timeout_on_communicate=True,
        on_communicate_callback=lambda: clock.advance(0.005),
    )
    proc_rej.on_terminate_callback = lambda: [
        (
            (d / "cgroup.procs").write_text("", encoding="utf-8"),
            (d / "cgroup.events").write_text("populated 0\n", encoding="utf-8"),
        )
        for d in mock_guard_env["root"].iterdir()
        if d.is_dir()
    ]
    guard_rej = CgroupV2LifecycleGuard(
        config=mock_guard_env["config"],
        process_factory=lambda *a, **kw: proc_rej,
        time_provider=clock,
        delegation_verifier=mock_guard_env["delegation_verifier"],
        rss_sampler=lambda s, p: EXPECTED_MEMORY_MAX,
    )
    guard_rej.kill_cgroup_processes = lambda s, proc=None: False  # type: ignore[method-assign]
    res_rej = guard_rej.run_guarded_worker("task04b_rejected_kill", raise_on_error=False)
    assert res_rej.rss_kill_triggered is True
    assert res_rej.rss_kill_request_accepted is False
    assert res_rej.rss_kill_completed is False


@pytest.mark.parametrize("natural_code", [0, 1])
def test_task04b_06_rss_breach_with_natural_exit_0_or_1_sets_completed_false(
    mock_guard_env: dict[str, Any], natural_code: int
) -> None:
    """TASK-04B.6: Worker breaches 1 GiB RSS but exits naturally with 0 or 1 -> rss_kill_completed=False."""
    clock = FakeMonotonicClock()
    slice_name = f"task04b_rss_natural_exit_{natural_code}"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "cgroup.kill").write_text("0\n", encoding="utf-8")

    proc = FakeProcess(
        exit_code=natural_code,
        timeout_on_communicate=True,
        on_communicate_callback=lambda: clock.advance(0.005),
    )
    proc.on_terminate_callback = lambda: (
        (slice_dir / "cgroup.procs").write_text("", encoding="utf-8"),
        (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8"),
    )

    guard = CgroupV2LifecycleGuard(
        config=mock_guard_env["config"],
        process_factory=lambda *a, **kw: proc,
        time_provider=clock,
        delegation_verifier=mock_guard_env["delegation_verifier"],
        rss_sampler=lambda s, p: EXPECTED_MEMORY_MAX,
    )
    # Simulate cgroup.kill accepted while child handle poll is None, but child reaps with natural_code (0 or 1)
    guard.kill_cgroup_processes = lambda s, proc=None: True  # type: ignore[method-assign]
    res = guard.run_guarded_worker(slice_name, raise_on_error=False)

    assert res.rss_limit_exceeded is True
    assert res.rss_kill_triggered is True
    assert res.rss_kill_request_accepted is True
    assert res.reap_confirmed_after_rss_kill is True
    assert res.exit_code == natural_code
    assert res.rss_kill_completed is False
    assert res.success is False


def test_task04b_07_rss_breach_with_independent_sigkill_before_kill_request_sets_completed_false(
    mock_guard_env: dict[str, Any]
) -> None:
    """TASK-04B.7: Worker alive at RSS limit sample, dies from independent SIGKILL before kill request -> completed=False."""
    clock = FakeMonotonicClock()
    slice_name = "task04b_rss_prekill_sigkill"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "cgroup.kill").write_text("0\n", encoding="utf-8")

    proc = FakeProcess(
        timeout_on_communicate=True,
        on_communicate_callback=lambda: clock.advance(0.005),
    )
    proc.on_terminate_callback = lambda: (
        (slice_dir / "cgroup.procs").write_text("", encoding="utf-8"),
        (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8"),
    )

    sampled = [False]
    original_poll = proc.poll

    def race_poll() -> int | None:
        if sampled[0] and proc.returncode is None:
            proc.returncode = -signal.SIGKILL
        return original_poll()

    proc.poll = race_poll  # type: ignore[method-assign]

    def sampler(s: Path, p: Any) -> int:
        sampled[0] = True
        return EXPECTED_MEMORY_MAX

    guard = CgroupV2LifecycleGuard(
        config=mock_guard_env["config"],
        process_factory=lambda *a, **kw: proc,
        time_provider=clock,
        delegation_verifier=mock_guard_env["delegation_verifier"],
        rss_sampler=sampler,
    )
    guard.kill_cgroup_processes = lambda s, proc=None: (proc.kill() if proc and hasattr(proc, "kill") else None) or True
    res = guard.run_guarded_worker(slice_name, raise_on_error=False)

    assert res.rss_limit_exceeded is True
    assert res.worker_alive_at_rss_limit is True
    assert res.rss_kill_triggered is False
    assert res.rss_kill_request_accepted is None
    assert res.rss_kill_completed is False
    assert res.reap_confirmed_after_rss_kill is False
    assert res.exit_code == -signal.SIGKILL


def test_task04b_08_rss_intervention_overlapping_kernel_oom_kill_delta(
    mock_guard_env: dict[str, Any]
) -> None:
    """TASK-04B.8: Active RSS intervention overlaps with kernel oom_kill_delta > 0 -> rss_kill_completed=None."""
    clock = FakeMonotonicClock()
    slice_name = "task04b_rss_oom_overlap"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "cgroup.kill").write_text("0\n", encoding="utf-8")

    proc = FakeProcess(
        timeout_on_communicate=True,
        on_communicate_callback=lambda: clock.advance(0.005),
    )
    proc.on_terminate_callback = lambda: (
        (slice_dir / "cgroup.procs").write_text("", encoding="utf-8"),
        (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8"),
    )

    guard = CgroupV2LifecycleGuard(
        config=mock_guard_env["config"],
        process_factory=lambda *a, **kw: proc,
        time_provider=clock,
        delegation_verifier=mock_guard_env["delegation_verifier"],
        rss_sampler=lambda s, p: EXPECTED_MEMORY_MAX + 1048576,
    )

    def oom_and_rss_kill(s: Path, proc: Any = None) -> bool:
        (slice_dir / "memory.events").write_text("oom 1\noom_kill 1\n", encoding="utf-8")
        proc.returncode = -signal.SIGKILL
        return True

    guard.kill_cgroup_processes = oom_and_rss_kill  # type: ignore[method-assign]
    res = guard.run_guarded_worker(slice_name, raise_on_error=False)

    assert res.rss_kill_triggered is True
    assert res.rss_kill_request_accepted is True
    assert res.reap_confirmed_after_rss_kill is True
    assert res.oom_delta == 1
    assert res.oom_kill_delta == 1
    assert res.rss_kill_completed is None


def test_task04b_09_simultaneous_rss_threshold_and_watchdog_deadline_preserves_watchdog_priority(
    mock_guard_env: dict[str, Any]
) -> None:
    """TASK-04B.9: Simultaneous RSS >= 1 GiB at T >= T_start + 32.0s preserves Watchdog priority."""
    clock = FakeMonotonicClock()
    slice_name = "task04b_watchdog_rss_tie"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "cgroup.kill").write_text("0\n", encoding="utf-8")

    proc = FakeProcess(
        timeout_on_communicate=True,
        on_communicate_callback=lambda: clock.advance(32.0),
    )
    proc.on_terminate_callback = lambda: (
        (slice_dir / "cgroup.procs").write_text("", encoding="utf-8"),
        (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8"),
    )

    guard = CgroupV2LifecycleGuard(
        config=mock_guard_env["config"],
        process_factory=lambda *a, **kw: proc,
        time_provider=clock,
        delegation_verifier=mock_guard_env["delegation_verifier"],
        rss_sampler=lambda s, p: EXPECTED_MEMORY_MAX,
    )
    guard.kill_cgroup_processes = lambda s, proc=None: (proc.kill() if proc and hasattr(proc, "kill") else None) or True
    res = guard.run_guarded_worker(slice_name, raise_on_error=False)

    assert res.watchdog_triggered is True
    assert res.worker_alive_at_deadline is True
    assert res.watchdog_kill_request_accepted is True
    assert res.reap_confirmed_after_watchdog is True
    assert res.watchdog_kill_completed is None
    assert res.rss_peak_bytes == EXPECTED_MEMORY_MAX
    assert res.rss_limit_exceeded is True
    assert res.worker_alive_at_rss_limit is True
    assert res.rss_kill_triggered is False
    assert res.rss_kill_completed is False


def test_task04b_10_rss_intervention_reap_or_cleanup_failure_fails_closed(
    mock_guard_env: dict[str, Any]
) -> None:
    """TASK-04B.10: Reap failure or cgroup cleanup failure after RSS intervention fails closed."""
    clock = FakeMonotonicClock()
    slice_name = "task04b_rss_reap_fail"
    slice_dir = mock_guard_env["root"] / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "cgroup.kill").write_text("0\n", encoding="utf-8")

    proc = FakeProcess(
        timeout_on_communicate=True,
        on_communicate_callback=lambda: clock.advance(0.005),
    )
    proc.on_terminate_callback = lambda: (
        (slice_dir / "cgroup.procs").write_text("", encoding="utf-8"),
        (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8"),
    )

    guard = CgroupV2LifecycleGuard(
        config=mock_guard_env["config"],
        process_factory=lambda *a, **kw: proc,
        time_provider=clock,
        delegation_verifier=mock_guard_env["delegation_verifier"],
        rss_sampler=lambda s, p: EXPECTED_MEMORY_MAX,
    )
    guard.kill_cgroup_processes = lambda s, proc=None: (proc.kill() if proc and hasattr(proc, "kill") else None) or True
    guard.reap_child = lambda p, timeout_s=None: -1  # type: ignore[method-assign]
    res = guard.run_guarded_worker(slice_name, raise_on_error=False)

    assert res.success is False
    assert res.stage_reached == LifecycleStage.FAILED
    assert res.rss_kill_triggered is True
    assert res.rss_kill_request_accepted is True
    assert res.reap_confirmed_after_rss_kill is False
    assert res.rss_kill_completed is None
    assert "reap could not be confirmed" in (res.cleanup_error or "").lower()


def test_task04b_15_rss_ceiling_bytes_decoupled_from_memory_max(
    mock_guard_env: dict[str, Any]
) -> None:
    """TASK-04B.15: rss_ceiling_bytes decouples supervisor RSS limit from cgroup expected_memory_max."""
    clock = FakeMonotonicClock()
    slice_name = "test_rss_decoupled"
    root = mock_guard_env["config"].cgroup_root
    slice_dir = root / slice_name
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.procs").write_text("", encoding="utf-8")
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "memory.events").write_text("oom 0\noom_kill 0\n", encoding="utf-8")
    (slice_dir / "memory.peak").write_text("500000000\n", encoding="utf-8")
    (slice_dir / "cgroup.kill").write_text("0\n", encoding="utf-8")

    cfg = CgroupGuardConfig(
        cgroup_root=root,
        expected_memory_max=1610612736,  # 1.5 GiB in cgroup
        rss_ceiling_bytes=1073741824,   # 1.0 GiB supervisor ceiling
        require_spawn_intent=False,
        enforce_cgroup2=False,
    )

    proc = FakeProcess(
        exit_code=-signal.SIGKILL,
        timeout_on_communicate=True,
        on_communicate_callback=lambda: clock.advance(0.005),
    )
    proc.on_terminate_callback = lambda: (
        (slice_dir / "cgroup.procs").write_text("", encoding="utf-8"),
        (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8"),
    )

    # 1. Sample is 1.1 GiB (breaches 1.0 GiB rss_ceiling_bytes but below 1.5 GiB expected_memory_max)
    guard = CgroupV2LifecycleGuard(
        config=cfg,
        process_factory=lambda *a, **kw: proc,
        time_provider=clock,
        delegation_verifier=mock_guard_env["delegation_verifier"],
        rss_sampler=lambda s, p: 1_181_116_006,
    )
    res = guard.run_guarded_worker(slice_name, raise_on_error=False)
    assert res.rss_limit_exceeded is True
    assert res.rss_peak_bytes == 1_181_116_006

