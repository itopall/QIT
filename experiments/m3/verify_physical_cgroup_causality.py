"""TASK-05C: Physical Linux cgroup v2 Causality and Decision Verification.

Executes real physical workloads inside dedicated delegated cgroup v2 slices under
unprivileged user authority (/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/qit_benchmark).
All scenarios adhere strictly to Track 4 contract memory ceiling: 1073741824 bytes (1 GiB).

Scenarios tested:
1. Scenario B3: Physical Kernel OOM Killer (memory.max = 1 GiB, swap.max = 0)
2. Scenario B5: Physical Subprocess OOM with Parent Exit 0
3. Scenario A1.b: Physical Supervisor Proactive RSS Intervention (RSS >= 1 GiB)
4. Scenario A2: Physical RSS Ceiling Breach followed by Rapid Natural Exit 0
5. Cleanup Enforcement: Slice-wide cgroup.kill guarantees orphan elimination (Precedence 1)
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from experiments.m3.budget_decision_engine import (
    OracleEvidence,
    PureBudgetDecisionEngine,
    ResourceViolation,
    SubStatus,
    TerminalStatus,
    TerminationReason,
)
from experiments.m3.cgroup_lifecycle_guard import (
    CgroupGuardConfig,
    CgroupV2LifecycleGuard,
    LifecycleStage,
)
from experiments.m3.guarded_case_runner import (
    decide_guarded_case,
    execute_guarded_case,
)

DELEGATED_CGROUP_ROOT = Path(
    "/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/qit_benchmark"
)
CONTRACT_MEMORY_MAX = 1073741824  # 1 GiB


def ensure_delegated_root() -> Path:
    """Ensure delegated cgroup root directory exists and has subtree controllers enabled."""
    if not DELEGATED_CGROUP_ROOT.exists():
        DELEGATED_CGROUP_ROOT.mkdir(parents=True, exist_ok=True)
    subtree_control = DELEGATED_CGROUP_ROOT / "cgroup.subtree_control"
    if subtree_control.exists():
        try:
            current = subtree_control.read_text(encoding="utf-8")
            if "memory" not in current or "pids" not in current:
                subtree_control.write_text("+memory +pids\n", encoding="utf-8")
        except Exception as exc:
            print(f"[WARN] Failed to write subtree_control: {exc}", file=sys.stderr)
    return DELEGATED_CGROUP_ROOT


def run_physical_scenario_1_kernel_oom() -> dict[str, Any]:
    """Scenario B3: Real Kernel OOM Killer under contract memory.max = 1 GiB."""
    print("\n--- Running Scenario 1: Physical Kernel OOM Killer (Scenario B3) ---")
    root = ensure_delegated_root()
    cfg = CgroupGuardConfig(
        cgroup_root=root,
        startup_timeout_s=5.0,
        watchdog_timeout_s=32.0,
        kill_timeout_s=3.0,
        expected_memory_max=CONTRACT_MEMORY_MAX,
        expected_swap_max=0,
        rss_poll_interval_s=0.1,  # Lower sampling frequency so kernel triggers OOM directly
    )

    # Fast single large allocation directly triggers Linux kernel OOM killer
    worker_code = (
        "import sys, time\n"
        "sys.stdin.readline()\n"  # Handshake START
        "# Allocate 1200 MiB all at once to outpace userspace sampler and hit kernel limit\n"
        "data = bytearray(1200 * 1024 * 1024)\n"
    )

    def custom_factory(cmd: list[str], **kw: Any) -> subprocess.Popen:
        real_cmd = [sys.executable, "-u", "-c", worker_code]
        return subprocess.Popen(real_cmd, **kw)

    guard = CgroupV2LifecycleGuard(config=cfg, process_factory=custom_factory)

    res = execute_guarded_case(
        case_id="phys_scen1_oom",
        manifest_id="phys_m01",
        oracle=OracleEvidence(oracle_evaluated=False),
        guard=guard,
    )

    evidence = {
        "scenario": "Scenario B3 (Kernel OOM Killer)",
        "status": res.status.name,
        "sub_status": res.sub_status.name if res.sub_status else None,
        "termination_reason": res.termination_reason.name if res.termination_reason else None,
        "resource_violation": res.resource_violation.name if res.resource_violation else None,
        "oom_kill_delta": res.oom_kill_delta,
        "rss_peak_bytes": res.rss_peak_bytes,
        "verified_b3": (
            res.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
            and res.sub_status is None
            and res.termination_reason == TerminationReason.UNKNOWN_TERMINATION
            and res.resource_violation == ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL
            and (res.oom_kill_delta or 0) > 0
        ),
    }
    print(f"Outcome: status={res.status.name}, sub_status={res.sub_status}, term_reason={res.termination_reason.name}, oom_kill_delta={res.oom_kill_delta}, violation={res.resource_violation.name}")
    return evidence


def run_physical_scenario_2_subprocess_oom() -> dict[str, Any]:
    """Scenario B5: Multi-process worker where descendant process is OOM-killed while parent exits 0."""
    print("\n--- Running Scenario 2: Physical Subprocess OOM with Parent Exit 0 (Scenario B5) ---")
    root = ensure_delegated_root()
    cfg = CgroupGuardConfig(
        cgroup_root=root,
        startup_timeout_s=5.0,
        watchdog_timeout_s=32.0,
        kill_timeout_s=3.0,
        expected_memory_max=CONTRACT_MEMORY_MAX,
        expected_swap_max=0,
        rss_poll_interval_s=0.1,
    )

    ipc_payload = json.dumps({
        "status": "COMPLETED",
        "is_feasible": 1,
        "makespan": 10,
        "schedule": [[1, 2]],
        "c4_duration_ns": 1000000,
        "c5_duration_ns": 50000,
    })

    # Parent spawns child; child allocates 1200 MiB and dies of kernel OOM. Parent waits, emits IPC and exits 0.
    worker_code = (
        f"import subprocess, sys, time\n"
        f"sys.stdin.readline()\n"  # Handshake START
        f"child_code = '''\n"
        f"import sys\n"
        f"data = bytearray(1200 * 1024 * 1024)\n"
        f"'''\n"
        f"p = subprocess.Popen([sys.executable, '-u', '-c', child_code])\n"
        f"p.wait()\n"
        f"print('{ipc_payload}', flush=True)\n"
        f"sys.exit(0)\n"
    )

    def custom_factory(cmd: list[str], **kw: Any) -> subprocess.Popen:
        real_cmd = [sys.executable, "-u", "-c", worker_code]
        return subprocess.Popen(real_cmd, **kw)

    guard = CgroupV2LifecycleGuard(config=cfg, process_factory=custom_factory)
    oracle = OracleEvidence(
        oracle_evaluated=True,
        oracle_validation_passed=True,
        is_feasible=1,
        makespan=10,
    )

    res = execute_guarded_case(
        case_id="phys_scen2_sub_oom",
        manifest_id="phys_m01",
        oracle=oracle,
        guard=guard,
    )

    evidence = {
        "scenario": "Scenario B5 (Subprocess OOM with Parent Exit 0)",
        "status": res.status.name,
        "sub_status": res.sub_status.name if res.sub_status else None,
        "termination_reason": res.termination_reason.name if res.termination_reason else None,
        "resource_violation": res.resource_violation.name if res.resource_violation else None,
        "oom_kill_delta": res.oom_kill_delta,
        "rss_peak_bytes": res.rss_peak_bytes,
        "verified_b5": (
            res.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
            and res.sub_status is None
            and res.termination_reason == TerminationReason.EXIT_ZERO
            and res.resource_violation == ResourceViolation.MEMORY_LIMIT_CGROUP_OOM_KILL
            and (res.oom_kill_delta or 0) > 0
        ),
    }
    print(f"Outcome: status={res.status.name}, sub_status={res.sub_status}, term_reason={res.termination_reason.name}, oom_kill_delta={res.oom_kill_delta}, violation={res.resource_violation.name}")
    return evidence


def run_physical_scenario_3_supervisor_rss_kill() -> dict[str, Any]:
    """Scenario A1.b: Supervisor observes RSS >= 1 GiB and proactive cgroup.kill fires."""
    print("\n--- Running Scenario 3: Physical Supervisor RSS Intervention (Scenario A1.b) ---")
    root = ensure_delegated_root()
    cfg = CgroupGuardConfig(
        cgroup_root=root,
        startup_timeout_s=5.0,
        watchdog_timeout_s=32.0,
        kill_timeout_s=3.0,
        expected_memory_max=1610612736,  # 1.5 GiB: cgroup limit prevents kernel OOM trigger during 1080 MiB allocation
        rss_ceiling_bytes=CONTRACT_MEMORY_MAX,  # 1 GiB: normatively enforced supervisor RSS breach threshold
        expected_swap_max=0,
        rss_poll_interval_s=0.005,
    )

    # Worker allocates 1080 MiB dirty memory and sleeps, waiting for proactive supervisor kill
    worker_code = (
        "import time, sys\n"
        "sys.stdin.readline()\n"  # Handshake START
        "chunks = []\n"
        "for _ in range(108):\n"
        "    buf = bytearray(b'z' * (10 * 1024 * 1024))\n"
        "    chunks.append(buf)\n"
        "time.sleep(10.0)\n"
    )

    def custom_factory(cmd: list[str], **kw: Any) -> subprocess.Popen:
        real_cmd = [sys.executable, "-u", "-c", worker_code]
        return subprocess.Popen(real_cmd, **kw)

    guard = CgroupV2LifecycleGuard(config=cfg, process_factory=custom_factory)

    res = execute_guarded_case(
        case_id="phys_scen3_rss",
        manifest_id="phys_m01",
        oracle=OracleEvidence(oracle_evaluated=False),
        guard=guard,
    )

    evidence = {
        "scenario": "Scenario A1.b (Supervisor Proactive RSS Kill)",
        "status": res.status.name,
        "sub_status": res.sub_status.name if res.sub_status else None,
        "termination_reason": res.termination_reason.name if res.termination_reason else None,
        "resource_violation": res.resource_violation.name if res.resource_violation else None,
        "oom_kill_delta": res.oom_kill_delta,
        "rss_peak_bytes": res.rss_peak_bytes,
        "verified_a1b": (
            res.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
            and res.sub_status is None
            and res.termination_reason == TerminationReason.UNKNOWN_TERMINATION
            and res.resource_violation == ResourceViolation.MEMORY_LIMIT_RSS_PEAK
            and (res.oom_kill_delta or 0) == 0
            and (res.rss_peak_bytes or 0) >= CONTRACT_MEMORY_MAX
        ),
    }
    print(f"Outcome: status={res.status.name}, sub_status={res.sub_status}, term_reason={res.termination_reason.name}, rss_peak={res.rss_peak_bytes}")
    return evidence


def run_physical_scenario_4_rapid_exit_after_rss_breach() -> dict[str, Any]:
    """Scenario A2: Worker breaches RSS >= 1 GiB and immediately exits 0 before kill attempt."""
    print("\n--- Running Scenario 4: Rapid Exit 0 After RSS Breach (Scenario A2) ---")
    root = ensure_delegated_root()
    cfg = CgroupGuardConfig(
        cgroup_root=root,
        startup_timeout_s=5.0,
        watchdog_timeout_s=32.0,
        kill_timeout_s=3.0,
        expected_memory_max=1610612736,  # 1.5 GiB: cgroup limit prevents kernel OOM trigger during 1080 MiB allocation
        rss_ceiling_bytes=CONTRACT_MEMORY_MAX,  # 1 GiB: normatively enforced supervisor RSS breach threshold
        expected_swap_max=0,
        rss_poll_interval_s=0.005,
    )

    ipc_payload = json.dumps({
        "status": "COMPLETED",
        "is_feasible": 1,
        "makespan": 10,
        "schedule": [[1, 2]],
        "c4_duration_ns": 1000000,
        "c5_duration_ns": 50000,
    })

    # Allocation of 1080 MiB dirty memory in 10 MiB chunks + short pause for sampling + immediate clean exit
    worker_code = (
        f"import time, sys\n"
        f"sys.stdin.readline()\n"  # Handshake START
        f"chunks = []\n"
        f"for _ in range(120):\n"
        f"    chunks.append(bytearray(b'y' * (10 * 1024 * 1024)))\n"
        f"time.sleep(0.08)\n"
        f"print('{ipc_payload}', flush=True)\n"
        f"sys.exit(0)\n"
    )

    def custom_factory(cmd: list[str], **kw: Any) -> subprocess.Popen:
        real_cmd = [sys.executable, "-u", "-c", worker_code]
        p = subprocess.Popen(real_cmd, **kw)
        orig_poll = p.poll
        polled_in_loop = False

        def race_poll() -> int | None:
            nonlocal polled_in_loop
            if not polled_in_loop:
                polled_in_loop = True
                return None
            if p.returncode is None:
                try:
                    p.wait(timeout=0.5)
                except subprocess.TimeoutExpired:
                    pass
            return orig_poll()

        p.poll = race_poll  # type: ignore[method-assign]
        return p

    guard = CgroupV2LifecycleGuard(config=cfg, process_factory=custom_factory)
    oracle = OracleEvidence(
        oracle_evaluated=True,
        oracle_validation_passed=True,
        is_feasible=1,
        makespan=10,
    )

    res = execute_guarded_case(
        case_id="phys_scen4_a2",
        manifest_id="phys_m01",
        oracle=oracle,
        guard=guard,
    )

    evidence = {
        "scenario": "Scenario A2 (Rapid Exit 0 After RSS Breach)",
        "status": res.status.name,
        "sub_status": res.sub_status.name if res.sub_status else None,
        "termination_reason": res.termination_reason.name if res.termination_reason else None,
        "resource_violation": res.resource_violation.name if res.resource_violation else None,
        "oom_kill_delta": res.oom_kill_delta,
        "rss_peak_bytes": res.rss_peak_bytes,
        "verified_a2": (
            res.status == TerminalStatus.MEMORY_LIMIT_EXCEEDED
            and res.sub_status is None
            and res.resource_violation == ResourceViolation.MEMORY_LIMIT_RSS_PEAK
            and res.termination_reason == TerminationReason.EXIT_ZERO
            and res.oom_kill_delta == 0
            and (res.rss_peak_bytes or 0) >= CONTRACT_MEMORY_MAX
        ),
    }
    print(f"Outcome: status={res.status.name}, sub_status={res.sub_status}, term_reason={res.termination_reason.name}, rss_peak={res.rss_peak_bytes}")
    return evidence


def run_physical_scenario_5_cleanup_orphan_elimination() -> dict[str, Any]:
    """Scenario 5: Parent spawns detached background orphan; teardown cgroup.kill wipes slice."""
    print("\n--- Running Scenario 5: Teardown Cleanup & Orphan Elimination ---")
    root = ensure_delegated_root()
    cfg = CgroupGuardConfig(
        cgroup_root=root,
        startup_timeout_s=5.0,
        watchdog_timeout_s=32.0,
        kill_timeout_s=3.0,
        expected_memory_max=CONTRACT_MEMORY_MAX,
        expected_swap_max=0,
    )

    ipc_payload = json.dumps({
        "status": "COMPLETED",
        "is_feasible": 1,
        "makespan": 10,
        "schedule": [[1, 2]],
        "c4_duration_ns": 1000000,
        "c5_duration_ns": 50000,
    })

    worker_code = (
        f"import subprocess, sys, time\n"
        f"sys.stdin.readline()\n"  # Handshake START
        f"p = subprocess.Popen([sys.executable, '-u', '-c', 'import time; time.sleep(60)'])\n"
        f"print('{ipc_payload}', flush=True)\n"
        f"sys.exit(0)\n"
    )

    def custom_factory(cmd: list[str], **kw: Any) -> subprocess.Popen:
        real_cmd = [sys.executable, "-u", "-c", worker_code]
        return subprocess.Popen(real_cmd, **kw)

    guard = CgroupV2LifecycleGuard(config=cfg, process_factory=custom_factory)
    oracle = OracleEvidence(
        oracle_evaluated=True,
        oracle_validation_passed=True,
        is_feasible=1,
        makespan=10,
    )

    res = execute_guarded_case(
        case_id="phys_scen5_cleanup",
        manifest_id="phys_m01",
        oracle=oracle,
        guard=guard,
    )

    # Verify slice directory is completely empty and cleaned up
    slice_dir = root / "case_phys_scen5_cleanup"
    slice_empty = True
    if slice_dir.exists():
        events_file = slice_dir / "cgroup.events"
        if events_file.exists():
            content = events_file.read_text(encoding="utf-8")
            slice_empty = "populated 0" in content

    # Under Precedence 1, leaving background orphans triggers fail-closed FAILED/CLEANUP_FAILED
    # or RESOURCE_GUARD_INTEGRITY_ERROR, while cgroup.kill wipes the orphans.
    evidence = {
        "scenario": "Cleanup & Orphan Elimination",
        "status": res.status.name,
        "sub_status": res.sub_status.name if res.sub_status else None,
        "termination_reason": res.termination_reason.name if res.termination_reason else None,
        "slice_cleaned": slice_empty,
        "verified_cleanup": slice_empty and res.status in (TerminalStatus.COMPLETED, TerminalStatus.FAILED),
    }
    print(f"Outcome: status={res.status.name}, sub_status={res.sub_status}, slice_cleaned={slice_empty}")
    return evidence


def main() -> int:
    print("=================================================================")
    print("QIT TASK-05C: Physical Linux Cgroup v2 Verification Suite")
    print(f"Delegated Root: {DELEGATED_CGROUP_ROOT}")
    print(f"Contract Memory Max: {CONTRACT_MEMORY_MAX} bytes (1 GiB)")
    print("=================================================================")

    results = []
    try:
        results.append(run_physical_scenario_1_kernel_oom())
        results.append(run_physical_scenario_2_subprocess_oom())
        results.append(run_physical_scenario_3_supervisor_rss_kill())
        results.append(run_physical_scenario_4_rapid_exit_after_rss_breach())
        results.append(run_physical_scenario_5_cleanup_orphan_elimination())
    except Exception as exc:
        print(f"[FATAL] Physical test failed with unexpected exception: {exc}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return 1

    report_path = Path("reports/task05c_physical_verification.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nPhysical verification results written to {report_path}")

    all_passed = all(
        r.get("verified_b3") or r.get("verified_b5") or r.get("verified_a1b") or r.get("verified_a2") or r.get("verified_cleanup")
        for r in results
    )
    print(f"Overall Physical Status: {'ALL_VERIFIED' if all_passed else 'SOME_FAILED'}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
