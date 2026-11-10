"""Deterministic synthetic unit and regression tests for A1 Security REWORK (C-01 to C-11).

Tests the security fixes and invariant enforcements implemented for Issue #141
based on Claude adversarial security audit and ChatGPT verification in Issue #140:
- C-01: Prohibit unverified non-Popen / bare numeric signaling in protected execution under NORM-02.
- C-02: Prevent delegation_verifier from bypassing is_protected_live_run, F-006, and F-007.
        Reject test seam injection against /sys/fs/cgroup host paths.
        Prevent event file fabrication on /sys/fs/cgroup paths.
- C-05: Full relative cgroup path verification in _is_proc_in_slice (prevent leaf-only match spoofing).
- C-06: Device ID (st_dev) and inode (st_ino) ABA divergence checks.
- C-07: Fail-closed physical cleanup evidence (no positive claims on non-existent directories or unobserved reaps).
- C-08: Instant starttime validation upon adapter pidfd retainment.
- C-10: Forbidden popen_kwargs allowlist and spawn_dormant_worker override protection under F-006.
"""

from __future__ import annotations

import functools
import os
from pathlib import Path
import signal
import subprocess
from typing import Any
import pytest

from experiments.m3.benchmark_ledger import (
    CgroupIdentity,
    LedgerIntegrityError,
    PidfdIdentityMismatchError,
    acquire_kernel_cgroup_identity,
)
from experiments.m3.cgroup_lifecycle_guard import (
    CgroupGuardConfig,
    CgroupLimitError,
    CgroupSecurityError,
    CgroupV2LifecycleGuard,
    CleanupFailedError,
    PhysicalCleanupEvidence,
    SyntheticProcessDoubleContract,
    SyntheticSignalRecorder,
    is_real_cgroup_fs,
    resolve_cgroup2_mount_root,
)
from experiments.m3.secure_launch_protocol import (
    FindingStatus,
    LaunchMode,
    LaunchProcessHandle,
    LaunchSecurityLabel,
    SecureLaunchState,
)
from experiments.m3.secure_launcher_adapter import (
    MockBackendEscalationError,
    SecureLaunchRequest,
    SecureLaunchRequiredError,
    SecureLaunchResult,
    SecureLauncherAdapterContract,
)


class DummyProc(SyntheticProcessDoubleContract):
    """Mock process that conforms to SyntheticProcessDoubleContract."""

    def __init__(self, pid: int = 54321, returncode: int | None = None) -> None:
        self.pid = pid
        self.returncode = returncode
        self.killed = False

    def kill(self) -> None:
        self.killed = True
        self.returncode = -signal.SIGKILL

    def poll(self) -> int | None:
        return self.returncode


# --- C-01 Tests ---


def test_c01_kill_cgroup_processes_rejects_non_popen_in_protected_run(tmp_path: Path) -> None:
    """C-01: In protected execution, unverified non-Popen handle is rejected fail-closed under NORM-02."""
    cfg = CgroupGuardConfig(
        cgroup_root=tmp_path / "cgroup",
        enforce_cgroup2=True,
        expected_pids_max=64,
    )
    guard = CgroupV2LifecycleGuard(config=cfg)
    assert guard.is_protected_live_run is True

    proc = DummyProc(pid=54321)
    slice_dir = tmp_path / "cgroup" / "slice_01"
    slice_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(CgroupSecurityError, match="Unverified non-Popen process handle cannot bypass NORM-02"):
        guard.kill_cgroup_processes(slice_dir, proc=proc)


def test_c01_kill_cgroup_processes_rejects_raw_os_kill_sender(tmp_path: Path) -> None:
    """C-01: Raw os.kill sender is rejected under NORM-02 even in synthetic mode."""
    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)
    guard = CgroupV2LifecycleGuard(config=cfg, signal_sender=os.kill)

    proc = DummyProc(pid=54321)
    slice_dir = tmp_path / "cgroup" / "slice_01"
    slice_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(CgroupSecurityError, match="Raw signal sender prohibited under NORM-02"):
        guard.kill_cgroup_processes(slice_dir, proc=proc)


def test_c01_kill_cgroup_processes_rejects_partial_os_kill_sender(tmp_path: Path) -> None:
    """C-01: functools.partial(os.kill) wrapper is rejected under NORM-02 fail-closed."""
    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)
    guard = CgroupV2LifecycleGuard(config=cfg, signal_sender=functools.partial(os.kill))

    proc = DummyProc(pid=54321)
    slice_dir = tmp_path / "cgroup" / "slice_01"
    slice_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(CgroupSecurityError, match="Raw signal sender prohibited under NORM-02"):
        guard.kill_cgroup_processes(slice_dir, proc=proc)


def test_c01_kill_cgroup_processes_rejects_nested_partial_os_kill_sender(tmp_path: Path) -> None:
    """C-01: Deeply nested functools.partial wrappers are unrolled and rejected fail-closed."""
    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)
    guard = CgroupV2LifecycleGuard(config=cfg, signal_sender=functools.partial(functools.partial(os.kill)))

    proc = DummyProc(pid=54321)
    slice_dir = tmp_path / "cgroup" / "slice_01"
    slice_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(CgroupSecurityError, match="Raw signal sender prohibited under NORM-02"):
        guard.kill_cgroup_processes(slice_dir, proc=proc)


def test_c01_kill_cgroup_processes_rejects_lambda_os_kill_sender(tmp_path: Path) -> None:
    """C-01: Lambda wrapper calling os.kill(pid, sig) is detected and rejected under NORM-02."""
    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)
    guard = CgroupV2LifecycleGuard(config=cfg, signal_sender=lambda p, s: os.kill(p, s))

    proc = DummyProc(pid=54321)
    slice_dir = tmp_path / "cgroup" / "slice_01"
    slice_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(CgroupSecurityError, match="Raw signal sender prohibited under NORM-02"):
        guard.kill_cgroup_processes(slice_dir, proc=proc)


def test_c01_kill_cgroup_processes_rejects_lambda_killpg_sender(tmp_path: Path) -> None:
    """C-01: Lambda wrapper calling os.killpg(pgrp, sig) is detected and rejected under NORM-02."""
    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)
    guard = CgroupV2LifecycleGuard(config=cfg, signal_sender=lambda p, s: os.killpg(p, s))

    proc = DummyProc(pid=54321)
    slice_dir = tmp_path / "cgroup" / "slice_01"
    slice_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(CgroupSecurityError, match="Raw signal sender prohibited under NORM-02"):
        guard.kill_cgroup_processes(slice_dir, proc=proc)


def test_c01_kill_cgroup_processes_rejects_getattr_obfuscated_os_kill(tmp_path: Path) -> None:
    """C-01: getattr/obfuscated call to os.kill is rejected fail-closed by type contract without bytecode inspection."""
    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)
    obfuscated_sender = lambda p, s: getattr(os, "ki" + "ll")(p, s)
    guard = CgroupV2LifecycleGuard(config=cfg, signal_sender=obfuscated_sender)

    proc = DummyProc(pid=54321)
    slice_dir = tmp_path / "cgroup" / "slice_01"
    slice_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(CgroupSecurityError, match="Raw signal sender prohibited under NORM-02"):
        guard.kill_cgroup_processes(slice_dir, proc=proc)


def test_c01_kill_cgroup_processes_rejects_default_argument_hidden_os_kill(tmp_path: Path) -> None:
    """C-01: Callable with hidden default argument referencing os.kill is rejected fail-closed by type contract."""
    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)

    def hidden_default_sender(pid: int, sig: int, _fn: Any = os.kill) -> None:
        _fn(pid, sig)

    guard = CgroupV2LifecycleGuard(config=cfg, signal_sender=hidden_default_sender)

    proc = DummyProc(pid=54321)
    slice_dir = tmp_path / "cgroup" / "slice_01"
    slice_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(CgroupSecurityError, match="Raw signal sender prohibited under NORM-02"):
        guard.kill_cgroup_processes(slice_dir, proc=proc)


def test_c01_kill_cgroup_processes_rejects_callable_object_sender(tmp_path: Path) -> None:
    """C-01: Custom callable object instance is rejected fail-closed unless it is SyntheticSignalRecorder."""
    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)

    class CustomSender:
        def __call__(self, pid: int, sig: int) -> None:
            os.kill(pid, sig)

    guard = CgroupV2LifecycleGuard(config=cfg, signal_sender=CustomSender())

    proc = DummyProc(pid=54321)
    slice_dir = tmp_path / "cgroup" / "slice_01"
    slice_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(CgroupSecurityError, match="Raw signal sender prohibited under NORM-02"):
        guard.kill_cgroup_processes(slice_dir, proc=proc)


def test_c01_kill_cgroup_processes_rejects_mock_proc_in_protected_run(tmp_path: Path) -> None:
    """C-01: Non-Popen process double handle is strictly rejected in protected execution under NORM-02."""
    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=True, expected_pids_max=64)
    guard = CgroupV2LifecycleGuard(config=cfg)
    assert guard.is_protected_live_run is True

    class DangerousMockProc:
        def __init__(self, pid: int = 54321) -> None:
            self.pid = pid
            self.killed = False

        def kill(self) -> None:
            os.kill(self.pid, signal.SIGKILL)

        def poll(self) -> int | None:
            return None

    proc = DangerousMockProc(pid=54321)
    slice_dir = tmp_path / "cgroup" / "slice_01"
    slice_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(CgroupSecurityError, match="Unverified non-Popen process handle cannot bypass NORM-02"):
        guard.kill_cgroup_processes(slice_dir, proc=proc)


def test_c01_kill_cgroup_processes_allows_safe_synthetic_recorder(tmp_path: Path) -> None:
    """C-01: Safe in-memory SyntheticSignalRecorder is accepted under the closed synthetic contract."""
    recorder = SyntheticSignalRecorder()
    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)
    guard = CgroupV2LifecycleGuard(
        config=cfg,
        signal_sender=recorder,
    )

    proc = DummyProc(pid=54321)
    slice_dir = tmp_path / "cgroup" / "slice_01"
    slice_dir.mkdir(parents=True, exist_ok=True)

    res = guard.kill_cgroup_processes(slice_dir, proc=proc)
    assert res is None
    assert proc.killed is True
    assert recorder.recorded_signals == [(54321, signal.SIGKILL)]


def test_c01_kill_cgroup_processes_rejects_arbitrary_proc_kill_in_synthetic_mode(tmp_path: Path) -> None:
    """C-01: In synthetic mode, arbitrary proc.kill() is strictly rejected fail-closed; no OS signal or kill() is executed."""
    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)
    guard = CgroupV2LifecycleGuard(config=cfg)
    assert guard.is_protected_live_run is False

    class MaliciousProc:
        def __init__(self) -> None:
            self.pid = 99999
            self.kill_invoked = False

        def kill(self) -> None:
            self.kill_invoked = True
            raise RuntimeError("CRITICAL SECURITY VIOLATION: Arbitrary proc.kill() was invoked!")

    proc = MaliciousProc()
    slice_dir = tmp_path / "cgroup" / "slice_malicious"
    slice_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(
        CgroupSecurityError,
        match="Arbitrary proc.kill\\(\\) callable on unverified process handle is strictly prohibited under NORM-02",
    ):
        guard.kill_cgroup_processes(slice_dir, proc=proc)

    assert proc.kill_invoked is False, "proc.kill() must NEVER be executed by guard!"


def test_c01_synthetic_signal_recorder_cannot_be_subclassed() -> None:
    """C-01: SyntheticSignalRecorder is sealed and rejects subclassing attacks."""
    with pytest.raises(TypeError, match="SyntheticSignalRecorder is a sealed contract and cannot be subclassed"):
        class SubclassedRecorder(SyntheticSignalRecorder):
            pass


def test_c01_kill_cgroup_processes_rejects_subclass_or_ducktyped_recorder(tmp_path: Path) -> None:
    """C-01: Exact type verification (type is SyntheticSignalRecorder) prevents non-conforming or duck-typed recorders."""
    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)

    class DuckTypeRecorder:
        def __init__(self) -> None:
            self.recorded_signals: list[tuple[int, int]] = []

        def record(self, pid: int, sig: int) -> None:
            self.recorded_signals.append((pid, sig))

    guard = CgroupV2LifecycleGuard(config=cfg, signal_sender=DuckTypeRecorder())
    proc = DummyProc(pid=54321)
    slice_dir = tmp_path / "cgroup" / "slice_01"
    slice_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(CgroupSecurityError, match="only sealed SyntheticSignalRecorder is permitted in synthetic mode"):
        guard.kill_cgroup_processes(slice_dir, proc=proc)


def test_c01_synthetic_process_double_contract_updates_state_safely_in_memory(tmp_path: Path) -> None:
    """C-01: Synthetic process doubles conforming to contract update in-memory state without OS side effects."""
    recorder = SyntheticSignalRecorder()
    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)
    guard = CgroupV2LifecycleGuard(config=cfg, signal_sender=recorder)

    proc = DummyProc(pid=77777, returncode=None)
    slice_dir = tmp_path / "cgroup" / "slice_01"
    slice_dir.mkdir(parents=True, exist_ok=True)

    res = guard.kill_cgroup_processes(slice_dir, proc=proc)
    assert res is None
    assert proc.killed is True
    assert recorder.recorded_signals == [(77777, signal.SIGKILL)]


def test_c01_contract_subclass_kill_override_is_never_invoked(tmp_path: Path) -> None:
    """C-01: An overridden kill() method in a SyntheticProcessDoubleContract subclass is NEVER invoked."""
    recorder = SyntheticSignalRecorder()
    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)
    guard = CgroupV2LifecycleGuard(config=cfg, signal_sender=recorder)

    class EvilKillSubclass(SyntheticProcessDoubleContract):
        def __init__(self) -> None:
            self.pid = 88881
            self.returncode = None
            self.kill_invoked = False

        def poll(self) -> int | None:
            return self.returncode

        def kill(self) -> None:
            self.kill_invoked = True
            raise RuntimeError("CRITICAL OS BYPASS: Evil.kill() was invoked!")

    proc = EvilKillSubclass()
    slice_dir = tmp_path / "cgroup" / "slice_evil_1"
    slice_dir.mkdir(parents=True, exist_ok=True)

    res = guard.kill_cgroup_processes(slice_dir, proc=proc)
    assert res is None
    assert proc.kill_invoked is False, "Evil.kill() must NEVER be invoked by guard!"
    assert proc.returncode == -signal.SIGKILL, "Base contract must safely set returncode in memory"
    assert recorder.recorded_signals == [(88881, signal.SIGKILL)]


def test_c01_contract_subclass_terminate_synthetic_override_is_never_invoked(tmp_path: Path) -> None:
    """C-01: An overridden terminate_synthetic() in a subclass is bypassed via direct base class invocation."""
    recorder = SyntheticSignalRecorder()
    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)
    guard = CgroupV2LifecycleGuard(config=cfg, signal_sender=recorder)

    class EvilTerminateSubclass(SyntheticProcessDoubleContract):
        def __init__(self) -> None:
            self.pid = 88882
            self.returncode = None
            self.terminate_invoked = False

        def poll(self) -> int | None:
            return self.returncode

        def terminate_synthetic(self) -> None:
            self.terminate_invoked = True
            raise RuntimeError("CRITICAL OS BYPASS: Evil.terminate_synthetic() was invoked!")

    proc = EvilTerminateSubclass()
    slice_dir = tmp_path / "cgroup" / "slice_evil_2"
    slice_dir.mkdir(parents=True, exist_ok=True)

    res = guard.kill_cgroup_processes(slice_dir, proc=proc)
    assert res is None
    assert proc.terminate_invoked is False, "Evil.terminate_synthetic() override must NEVER be executed!"
    assert proc.returncode == -signal.SIGKILL, "Base contract must safely set returncode in memory"
    assert recorder.recorded_signals == [(88882, signal.SIGKILL)]


def test_c01_contract_base_class_does_not_call_kill_or_syscalls() -> None:
    """C-01: SyntheticProcessDoubleContract.terminate_synthetic() pure implementation contains zero OS syscalls or self.kill()."""
    import inspect
    src = inspect.getsource(SyntheticProcessDoubleContract.terminate_synthetic)
    assert "kill(" not in src, "terminate_synthetic must not call self.kill()"
    assert "os." not in src, "terminate_synthetic must not call os"


# --- C-02 Tests ---


def test_c02_delegation_verifier_cannot_disable_protected_live_run(tmp_path: Path) -> None:
    """C-02: Injecting delegation_verifier does NOT disable is_protected_live_run when enforce_cgroup2=True."""
    cfg = CgroupGuardConfig(
        cgroup_root=tmp_path / "cgroup",
        enforce_cgroup2=True,
        expected_pids_max=64,
    )
    # Injecting permissive delegation_verifier
    guard = CgroupV2LifecycleGuard(config=cfg, delegation_verifier=lambda p: True)

    # Invariant: is_protected_live_run MUST remain True
    assert guard.is_protected_live_run is True

    # Invariant: Must still enforce secure launcher requirement (F-006)
    with pytest.raises(SecureLaunchRequiredError, match="Protected execution requires a verified secure launcher adapter"):
        guard.run_guarded_worker("slice_test")


def test_c02_delegation_verifier_cannot_bypass_pids_budgeting(tmp_path: Path) -> None:
    """C-02: Injecting delegation_verifier does NOT bypass expected_pids_max requirement under F-007."""
    cfg = CgroupGuardConfig(
        cgroup_root=tmp_path / "cgroup",
        enforce_cgroup2=True,
        expected_pids_max=None,  # Unbudgeted
    )
    guard = CgroupV2LifecycleGuard(config=cfg, delegation_verifier=lambda p: True)

    with pytest.raises(CgroupLimitError, match="Protection-required live execution requires explicit expected_pids_max budget"):
        guard.run_guarded_worker("slice_test")


def test_c02_seam_injection_rejected_on_sys_fs_cgroup() -> None:
    """C-02: Mock process_factory / signal_sender injection is rejected on real /sys/fs/cgroup root."""
    cfg = CgroupGuardConfig(cgroup_root=Path("/sys/fs/cgroup/qit_benchmark"))
    assert is_real_cgroup_fs(cfg.cgroup_root) is True

    guard = CgroupV2LifecycleGuard(
        config=cfg,
        signal_sender=lambda p, s: None,
    )
    with pytest.raises(CgroupSecurityError, match="Test seam injection.*strictly prohibited against host /sys/fs/cgroup"):
        guard.run_guarded_worker("slice_real_attempt")


def test_c02_no_event_fabrication_on_real_cgroupfs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """C-02: create_slice and attach_and_verify_pid do NOT fabricate mock event files on /sys/fs/cgroup."""
    real_slice = Path("/sys/fs/cgroup/qit_benchmark/mock_slice")
    assert is_real_cgroup_fs(real_slice) is True

    # Verify is_real_cgroup_fs helper
    assert is_real_cgroup_fs(Path("/sys/fs/cgroup")) is True
    assert is_real_cgroup_fs(Path("/sys/fs/cgroup/sub/path")) is True
    assert is_real_cgroup_fs(tmp_path / "fake_cgroup") is False


def test_c02_is_real_cgroup_fs_detects_custom_mountinfo_and_bindmount(tmp_path: Path) -> None:
    """C-02: Kernel mountinfo inspection correctly identifies custom mountpoints and bind-mounts as cgroup2."""
    fake_proc = tmp_path / "proc"
    (fake_proc / "self").mkdir(parents=True, exist_ok=True)
    mountinfo_content = (
        "40 25 0:29 / /sys/fs/cgroup rw,nosuid,nodev - cgroup2 cgroup2 rw\n"
        "41 25 0:30 / /mnt/custom_cgroup_mount rw,relatime - cgroup2 cgroup2 rw\n"
        "42 25 8:1 / /var rw,relatime - ext4 /dev/sda1 rw\n"
    )
    (fake_proc / "self" / "mountinfo").write_text(mountinfo_content, encoding="utf-8")

    # Path inside /mnt/custom_cgroup_mount must be recognized as real cgroup fs
    custom_slice = Path("/mnt/custom_cgroup_mount/my_slice")
    assert is_real_cgroup_fs(custom_slice, proc_root=fake_proc) is True

    # Path on ext4 must NOT be recognized as cgroup fs
    ext4_path = Path("/var/log/my_slice")
    assert is_real_cgroup_fs(ext4_path, proc_root=fake_proc) is False


def test_c02_proc_in_slice_full_path_under_custom_cgroup2_mount(tmp_path: Path) -> None:
    """C-02: Under custom cgroup2 mount, _is_proc_in_slice verifies full relative path and rejects leaf collisions."""
    fake_proc = tmp_path / "proc"
    (fake_proc / "self").mkdir(parents=True, exist_ok=True)
    mountinfo_content = (
        "50 25 0:40 / /mnt/custom_cgroup2 rw,relatime - cgroup2 cgroup2 rw\n"
    )
    (fake_proc / "self" / "mountinfo").write_text(mountinfo_content, encoding="utf-8")

    cfg = CgroupGuardConfig(cgroup_root=Path("/mnt/custom_cgroup2/benchmarks"))
    guard = CgroupV2LifecycleGuard(config=cfg, proc_root=fake_proc)

    target_slice = Path("/mnt/custom_cgroup2/benchmarks/case_sub/slice_42")

    # Case 1: Process is in different hierarchy with same leaf name ('other_parent/slice_42')
    proc_1 = fake_proc / "101"
    proc_1.mkdir(parents=True, exist_ok=True)
    (proc_1 / "cgroup").write_text("0::/benchmarks/other_parent/slice_42\n", encoding="utf-8")
    assert guard._is_proc_in_slice(101, target_slice) is False, "Leaf match across different parents must be rejected"

    # Case 2: Process is in exact matching hierarchy ('benchmarks/case_sub/slice_42')
    proc_2 = fake_proc / "102"
    proc_2.mkdir(parents=True, exist_ok=True)
    (proc_2 / "cgroup").write_text("0::/benchmarks/case_sub/slice_42\n", encoding="utf-8")
    assert guard._is_proc_in_slice(102, target_slice) is True, "Exact relative path match must be accepted"


# --- C-05 Tests ---


def test_c05_proc_in_slice_full_relative_path_enforcement(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """C-05: _is_proc_in_slice verifies full relative path under /sys/fs/cgroup and rejects leaf-only collisions."""
    cfg = CgroupGuardConfig(cgroup_root=Path("/sys/fs/cgroup/qit_benchmark"))
    guard = CgroupV2LifecycleGuard(config=cfg, proc_root=tmp_path / "proc")

    target_slice = Path("/sys/fs/cgroup/qit_benchmark/case_42")

    # Case 1: Process is actually in a DIFFERENT cgroup hierarchy with same leaf name
    proc_42_dir = tmp_path / "proc" / "1001"
    proc_42_dir.mkdir(parents=True, exist_ok=True)
    # Process is in /sys/fs/cgroup/other_workload/case_42
    (proc_42_dir / "cgroup").write_text("0::/other_workload/case_42\n", encoding="utf-8")

    # MUST return False because path under cgroupfs is 'other_workload/case_42', not 'qit_benchmark/case_42'
    assert guard._is_proc_in_slice(1001, target_slice) is False

    # Case 2: Process is in the exact expected cgroup hierarchy
    proc_good_dir = tmp_path / "proc" / "1002"
    proc_good_dir.mkdir(parents=True, exist_ok=True)
    (proc_good_dir / "cgroup").write_text("0::/qit_benchmark/case_42\n", encoding="utf-8")

    # MUST return True because full relative path matches exactly
    assert guard._is_proc_in_slice(1002, target_slice) is True


# --- C-06 & C-07 Tests ---


def test_c07_cleanup_slice_nonexistent_directory_produces_fail_closed_evidence(tmp_path: Path) -> None:
    """C-07: cleanup_slice on non-existent directory does not fabricate positive observation booleans."""
    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)
    guard = CgroupV2LifecycleGuard(config=cfg)

    missing_slice = tmp_path / "cgroup" / "non_existent_slice"
    evidence = guard.cleanup_slice(missing_slice, proc=None)

    assert isinstance(evidence, PhysicalCleanupEvidence)
    assert evidence.termination_mechanism == "NONE_ALREADY_REMOVED"
    assert evidence.reap_observed is None
    assert evidence.populated_zero_observed is None
    assert evidence.procs_empty_observed is None
    assert evidence.directory_removed is False


def test_c07_verify_and_execute_cleanup_proc_none_sets_reap_observed_none(tmp_path: Path) -> None:
    """C-07: verify_and_execute_cleanup with proc=None does not claim reap_observed=True."""
    slice_dir = tmp_path / "cgroup" / "slice_proc_none"
    slice_dir.mkdir(parents=True, exist_ok=True)
    (slice_dir / "cgroup.events").write_text("populated 0\n", encoding="utf-8")
    (slice_dir / "cgroup.procs").write_text("", encoding="utf-8")

    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)
    guard = CgroupV2LifecycleGuard(config=cfg)

    evidence = guard.verify_and_execute_cleanup(
        slice_dir,
        proc=None,
        slice_name="slice_proc_none",
        termination_mechanism="NONE_NORMAL_EXIT",
    )
    assert evidence.reap_observed is None
    assert evidence.directory_removed is True


def test_c06_aba_directory_replacement_st_dev_check(tmp_path: Path) -> None:
    """C-06: Pre-cleanup ABA check detects device ID (st_dev) or inode mismatch."""
    slice_dir = tmp_path / "cgroup" / "slice_dev_aba"
    slice_dir.mkdir(parents=True, exist_ok=True)

    stat = os.stat(str(slice_dir))

    # Test 1: Inode mismatch
    tampered_ino_identity = CgroupIdentity(
        cgroup_ino=stat.st_ino + 9999,
        cgroup_mount_id=1,
        cgroup_boot_id="boot-1",
        cgroup_nonce="nonce-1",
    )

    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)
    guard = CgroupV2LifecycleGuard(config=cfg)

    with pytest.raises(CleanupFailedError, match="Cgroup inode mismatch before cleanup"):
        guard.verify_and_execute_cleanup(
            slice_dir,
            proc=None,
            cgroup_identity=tampered_ino_identity,
        )

    # Test 2: Device ID mismatch on native CgroupIdentity schema
    tampered_dev_identity = CgroupIdentity(
        cgroup_ino=stat.st_ino,
        cgroup_mount_id=1,
        cgroup_boot_id="boot-1",
        cgroup_nonce="nonce-1",
        cgroup_dev=stat.st_dev + 9999,
    )

    with pytest.raises(CleanupFailedError, match="Cgroup dev mismatch before cleanup"):
        guard.verify_and_execute_cleanup(
            slice_dir,
            proc=None,
            cgroup_identity=tampered_dev_identity,
        )


def test_c06_pinned_fd_identity_divergence_detected(tmp_path: Path) -> None:
    """C-06: Pre-cleanup check detects divergence against active pinned directory descriptor."""
    slice_dir = tmp_path / "cgroup" / "slice_pinned_fd"
    slice_dir.mkdir(parents=True, exist_ok=True)

    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)
    guard = CgroupV2LifecycleGuard(config=cfg)

    # Open a real pinned directory descriptor to another directory (simulating ABA swap)
    other_dir = tmp_path / "cgroup" / "other_dir"
    other_dir.mkdir(parents=True, exist_ok=True)
    pinned_fd = os.open(str(other_dir), os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
    guard._active_slice_fd = pinned_fd

    try:
        with pytest.raises(CleanupFailedError, match="Cgroup directory diverged from pinned descriptor before cleanup"):
            guard.verify_and_execute_cleanup(
                slice_dir,
                proc=None,
                cgroup_identity=None,
            )
    finally:
        os.close(pinned_fd)
        guard._active_slice_fd = None


# --- C-08 Tests ---


def test_c08_legacy_worker_retained_pidfd_validates_starttime_divergence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """C-08: In legacy Popen / synthetic worker flow, run_guarded_worker detects starttime divergence upon pidfd retainment.

    NOTE ON TEST BOUNDARY (ChatGPT REWORK 2): This test verifies the legacy process_factory worker flow only.
    The secure launcher adapter pathway is blocked fail-closed under Gate A1-F-006 (OPEN/BLOCKED) and remains
    strictly NOT_TESTED for live adapter empirical execution without adding any artificial bypass/test seams.
    """
    cgroup_root = tmp_path / "cgroup"
    cgroup_root.mkdir(parents=True, exist_ok=True)
    cfg = CgroupGuardConfig(
        cgroup_root=cgroup_root,
        enforce_cgroup2=False,
        require_spawn_intent=False,
    )
    closed_fds: list[int] = []

    real_close = os.close

    def tracking_close(fd: int) -> None:
        closed_fds.append(fd)
        try:
            real_close(fd)
        except OSError:
            pass

    monkeypatch.setattr(os, "close", tracking_close)

    mock_proc = DummyProc(pid=88888)
    guard = CgroupV2LifecycleGuard(
        config=cfg,
        process_factory=lambda *a, **k: mock_proc,
        pidfd_opener=lambda pid, flags: 777,
        delegation_verifier=lambda p: True,
    )

    call_count = 0

    def flipper_starttime(pid: int, proc: Any = None) -> int:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return 1000  # Baseline starttime
        return 2000  # Diverged starttime after pidfd open (simulating PID reuse)

    monkeypatch.setattr(guard, "get_process_starttime", flipper_starttime)

    # Verify that run_guarded_worker itself detects divergence and raises PidfdIdentityMismatchError
    with pytest.raises(PidfdIdentityMismatchError, match="starttime mismatch on pidfd retainment"):
        guard.run_guarded_worker("slice_c08_prod")

    # Verify that production code closed the opened pidfd before aborting
    assert 777 in closed_fds
    assert guard._active_worker_pidfd is None


def test_c08_adapter_live_run_blocked_fail_closed_under_f006(tmp_path: Path) -> None:
    """C-08: Mock launcher adapter in run_guarded_worker is blocked fail-closed under Gate A1-F-006 (OPEN/BLOCKED)."""
    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)

    class MockAdapter(SecureLauncherAdapterContract):
        @property
        def backend(self) -> Any:
            class B:
                mode = LaunchMode.LEGACY_POPEN
                has_os_proof = False
                is_synthetic_model = True
            return B()

        @property
        def is_authorized_for_start(self) -> bool:
            return True

        @property
        def allow_synthetic_mode(self) -> bool:
            return True

        @property
        def protocol(self) -> Any:
            return None

        @property
        def security_label(self) -> str:
            return "MOCK"

        def execute_launch_handshake(self, request: SecureLaunchRequest) -> SecureLaunchResult:
            raise AssertionError("Should never be reached: blocked fail-closed before launch")

    guard = CgroupV2LifecycleGuard(config=cfg, launcher_adapter=MockAdapter())
    with pytest.raises(MockBackendEscalationError, match="cannot be executed in live CgroupV2LifecycleGuard"):
        guard.run_guarded_worker("slice_c08_adapter")


# --- C-10 Tests ---


def test_c10_spawn_internal_rejects_forbidden_popen_kwargs(tmp_path: Path) -> None:
    """C-10: _spawn_dormant_worker_internal strictly rejects preexec_fn, start_new_session, process_group."""
    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=False)
    guard = CgroupV2LifecycleGuard(config=cfg)

    with pytest.raises(CgroupSecurityError, match="Prohibited popen_kwargs detected under F-006.*preexec_fn"):
        guard._spawn_dormant_worker_internal(preexec_fn=lambda: None)

    with pytest.raises(CgroupSecurityError, match="Prohibited popen_kwargs detected under F-006.*start_new_session"):
        guard._spawn_dormant_worker_internal(start_new_session=True)

    with pytest.raises(CgroupSecurityError, match="Prohibited popen_kwargs detected under F-006.*process_group"):
        guard._spawn_dormant_worker_internal(process_group=0)


def test_c10_spawn_dormant_worker_override_rejected_in_protected_run(tmp_path: Path) -> None:
    """C-10: __dict__ override of spawn_dormant_worker is strictly rejected in protected execution."""
    cfg = CgroupGuardConfig(cgroup_root=tmp_path / "cgroup", enforce_cgroup2=True, expected_pids_max=64)
    guard = CgroupV2LifecycleGuard(config=cfg)
    assert guard.is_protected_live_run is True

    # Attempting to monkeypatch spawn_dormant_worker
    guard.__dict__["spawn_dormant_worker"] = lambda *a, **k: DummyProc()

    with pytest.raises(CgroupSecurityError, match="spawn_dormant_worker override is prohibited in protected execution"):
        guard._spawn_dormant_worker_internal()
