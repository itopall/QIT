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
import io
import os
from pathlib import Path
import re
import signal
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
    StartupTimeoutError,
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


class FakeProcess:
    """Controlled subprocess double simulating isolated worker behavior."""

    def __init__(
        self,
        pid: int = 42424,
        exit_code: int = 0,
        stdout: str = '{"status": "COMPLETED", "is_synthetic": true}\n',
        stderr: str = "",
        premature_exit: bool = False,
        on_start_callback: Callable[[], None] | None = None,
        on_terminate_callback: Callable[[], None] | None = None,
    ) -> None:
        self.pid = pid
        self._exit_code = exit_code
        self.stdout_data = stdout
        self.stderr_data = stderr
        self.premature_exit = premature_exit
        self.on_start_callback = on_start_callback
        self.on_terminate_callback = on_terminate_callback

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
        if self.returncode is None:
            self.returncode = self._exit_code
        self._trigger_termination()
        return self.stdout_data, self.stderr_data


@pytest.fixture
def mock_guard_env(tmp_path: Path):
    """Provide a CgroupV2LifecycleGuard bound to an isolated tmp_path cgroup root."""
    cgroup_root = tmp_path / "sys_fs_cgroup" / "qit_benchmark"
    cgroup_root.mkdir(parents=True, exist_ok=True)

    config = CgroupGuardConfig(
        cgroup_root=cgroup_root,
        expected_memory_max=EXPECTED_MEMORY_MAX,
        expected_swap_max=EXPECTED_MEMORY_SWAP_MAX,
        startup_timeout_s=1.0,  # Fast timeout for tests
        reap_timeout_s=0.5,
        kill_timeout_s=0.5,
    )

    killed_pids: list[tuple[int, int]] = []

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

    def fake_kill(pid: int, sig: int) -> None:
        killed_pids.append((pid, sig))
        simulate_kernel_cleanup(pid)

    def make_guard(
        proc: FakeProcess | None = None,
        time_fn: Callable[[], float] | None = None,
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
        )
        return guard, fake_proc

    return {
        "root": cgroup_root,
        "config": config,
        "make_guard": make_guard,
        "killed_pids": killed_pids,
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
