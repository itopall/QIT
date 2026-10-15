"""Task 31D: Guarded Process Isolation and Resource Enforcement Boundary.

Enforces strict execution limits for Task 31D computations:
- Wall-clock timeout: 30.0 seconds (supervision via time.monotonic).
- Memory hard ceiling: 1024 MiB (supervision via dedicated Linux cgroup v2 memory.max).
- Physical RSS sampling: via /proc/<pid>/statm for diagnostic telemetry.
- Startup barrier: worker blocked until cgroup creation and attachment verified.
- Subprocess isolation via dedicated process group (os.setpgrp / os.killpg).
- Fail-closed terminal statuses:
    TIMEOUT
    MEMORY_LIMIT_EXCEEDED
    WORKER_TERMINATED
    RESOURCE_MONITOR_ERROR
- Immediate SIGKILL to entire process group upon limit violation.
- Full process reaping (zero zombie or orphaned processes).
- Zero credit refund or retry on terminal failure.
"""

from __future__ import annotations

import os
import pickle
import platform
import select
import signal
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Callable

DEFAULT_TIMEOUT_SEC: float = 30.0
DEFAULT_MAX_RSS_BYTES: int = 1024 * 1024 * 1024  # 1024 MiB (1,073,741,824 bytes)
DEFAULT_POLL_INTERVAL_SEC: float = 0.005  # 5 ms polling interval


class ResourceLimitError(RuntimeError):
    """Base class for all resource guard violations and worker termination failures."""

    terminal_status: str = "FAILED"

    def __init__(self, message: str, terminal_status: str | None = None):
        super().__init__(message)
        if terminal_status:
            self.terminal_status = terminal_status


class TimeoutError(ResourceLimitError):
    """Raised when worker execution exceeds the wall-clock limit."""

    terminal_status: str = "TIMEOUT"


class MemoryLimitExceededError(ResourceLimitError):
    """Raised when worker physical RSS exceeds the maximum allowed memory."""

    terminal_status: str = "MEMORY_LIMIT_EXCEEDED"


class WorkerTerminatedError(ResourceLimitError):
    """Raised when worker process exits abnormally or is killed unexpectedly."""

    terminal_status: str = "WORKER_TERMINATED"


class ResourceMonitorError(ResourceLimitError):
    """Raised when an unrecoverable supervisor monitoring failure occurs."""

    terminal_status: str = "RESOURCE_MONITOR_ERROR"


def _kill_process_group(pid: int) -> None:
    """Terminate the process group with SIGKILL and reap the leader to prevent zombies."""
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    try:
        os.kill(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass

    try:
        os.waitpid(pid, 0)
    except (ChildProcessError, ProcessLookupError):
        pass


class CgroupV2Manager:
    """Manages dedicated Linux cgroup v2 control subtree for worker memory hard limits."""

    def __init__(
        self,
        cgroup_root: Path | str | None = None,
        fs_prefix: Path | str = "/sys/fs/cgroup",
    ):
        self.fs_prefix = Path(fs_prefix)
        self.cgroup_root = Path(cgroup_root) if cgroup_root else None

    def discover_delegated_root(self) -> Path | None:
        """Locate the nearest writable delegated cgroup directory with memory controller enabled."""
        if self.cgroup_root:
            return self.cgroup_root

        proc_self_cgroup = Path("/proc/self/cgroup")
        if not proc_self_cgroup.exists():
            return None

        cgroup_rel = None
        try:
            for line in proc_self_cgroup.read_text().splitlines():
                parts = line.strip().split(":")
                if len(parts) >= 3 and parts[0] in ("0", ""):
                    cgroup_rel = parts[2].lstrip("/")
                    break
        except Exception:
            return None

        if cgroup_rel is None:
            return None

        current = self.fs_prefix / cgroup_rel
        candidate = current
        while candidate != self.fs_prefix.parent:
            if candidate.exists() and os.access(candidate, os.W_OK):
                ctl_file = candidate / "cgroup.controllers"
                sub_file = candidate / "cgroup.subtree_control"
                procs_file = candidate / "cgroup.procs"
                if ctl_file.exists():
                    try:
                        controllers = ctl_file.read_text().split()
                    except Exception:
                        controllers = []
                    if "memory" in controllers:
                        if sub_file.exists():
                            try:
                                sub_controllers = sub_file.read_text().split()
                            except Exception:
                                sub_controllers = []
                            if "memory" in sub_controllers:
                                return candidate
                            if procs_file.exists():
                                try:
                                    if len(procs_file.read_text().strip()) == 0:
                                        return candidate
                                except Exception:
                                    pass
            if candidate == self.fs_prefix:
                break
            candidate = candidate.parent

        return None

    def create_worker_cgroup(self, pid: int, max_bytes: int) -> Path:
        """Create and configure dedicated cgroup with memory.max hard limit, attaching worker pid."""
        root = self.discover_delegated_root()
        if root is None or not root.exists():
            raise ResourceMonitorError(
                "Cgroup v2 hard limit setup failed: no writable delegated cgroup subtree found with memory controller.",
                terminal_status="RESOURCE_MONITOR_ERROR",
            )

        worker_dir = root / f"qit_worker_{uuid.uuid4().hex[:12]}"
        try:
            worker_dir.mkdir(parents=False, exist_ok=False)
        except Exception as exc:
            raise ResourceMonitorError(
                f"Cgroup v2 hard limit setup failed: failed to create worker cgroup dir: {exc}",
                terminal_status="RESOURCE_MONITOR_ERROR",
            ) from exc

        # 1. Configure memory.max
        max_file = worker_dir / "memory.max"
        try:
            max_file.write_text(str(max_bytes))
        except Exception as exc:
            try:
                worker_dir.rmdir()
            except Exception:
                pass
            raise ResourceMonitorError(
                f"Cgroup v2 hard limit setup failed: failed to write memory.max: {exc}",
                terminal_status="RESOURCE_MONITOR_ERROR",
            ) from exc

        # Verify effective limit
        try:
            effective = max_file.read_text().strip()
            if effective != str(max_bytes):
                try:
                    worker_dir.rmdir()
                except Exception:
                    pass
                raise ResourceMonitorError(
                    f"Cgroup v2 hard limit setup failed: effective memory.max mismatch: {effective} != {max_bytes}",
                    terminal_status="RESOURCE_MONITOR_ERROR",
                )
        except ResourceMonitorError:
            raise
        except Exception as exc:
            try:
                worker_dir.rmdir()
            except Exception:
                pass
            raise ResourceMonitorError(
                f"Cgroup v2 hard limit setup failed: failed to verify memory.max: {exc}",
                terminal_status="RESOURCE_MONITOR_ERROR",
            ) from exc

        # 2. Attach worker pid to cgroup.procs
        procs_file = worker_dir / "cgroup.procs"
        try:
            procs_file.write_text(str(pid))
        except Exception as exc:
            try:
                worker_dir.rmdir()
            except Exception:
                pass
            raise ResourceMonitorError(
                f"Cgroup v2 hard limit setup failed: failed to attach worker pid {pid} to cgroup: {exc}",
                terminal_status="RESOURCE_MONITOR_ERROR",
            ) from exc

        # Verify worker attachment
        try:
            attached_procs = procs_file.read_text().split()
            if str(pid) not in attached_procs:
                raise ResourceMonitorError(
                    f"Cgroup v2 hard limit setup failed: worker pid {pid} not verified in cgroup.procs: {attached_procs}",
                    terminal_status="RESOURCE_MONITOR_ERROR",
                )
        except ResourceMonitorError:
            raise
        except Exception as exc:
            try:
                worker_dir.rmdir()
            except Exception:
                pass
            raise ResourceMonitorError(
                f"Cgroup v2 hard limit setup failed: failed to verify worker attachment: {exc}",
                terminal_status="RESOURCE_MONITOR_ERROR",
            ) from exc

        return worker_dir

    def check_memory_events(self, worker_dir: Path) -> dict[str, int]:
        """Check for memory ceiling violations and OOM events in cgroup."""
        events_file = worker_dir / "memory.events"
        if not events_file.exists():
            return {}

        events = {}
        try:
            for line in events_file.read_text().splitlines():
                parts = line.strip().split()
                if len(parts) == 2:
                    events[parts[0]] = int(parts[1])
        except Exception:
            return {}
        return events

    def cleanup_worker_cgroup(self, worker_dir: Path) -> None:
        """Safely remove dedicated worker cgroup."""
        if not worker_dir.exists():
            return
        try:
            worker_dir.rmdir()
        except Exception:
            time.sleep(0.01)
            try:
                worker_dir.rmdir()
            except Exception:
                pass


def inspect_cgroup_environment(fs_prefix: Path | str = "/sys/fs/cgroup") -> dict[str, Any]:
    """Read-only inspection of host cgroup v2 and user delegation environment.

    Does NOT modify system cgroup configuration or create directories during inspection.
    """
    prefix = Path(fs_prefix)
    report = {
        "kernel_release": platform.release(),
        "is_cgroup2_mounted": False,
        "delegation_status": "DELEGATION_UNAVAILABLE",
        "delegated_cgroup_path": None,
        "controllers_available": [],
        "subtree_controllers": [],
        "memory_max_available": False,
        "memory_events_available": False,
        "cgroup_procs_available": False,
    }

    try:
        with open("/proc/mounts", "r") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 3 and parts[2] == "cgroup2":
                    report["is_cgroup2_mounted"] = True
                    break
    except Exception:
        pass

    mgr = CgroupV2Manager(fs_prefix=prefix)
    delegated = mgr.discover_delegated_root()
    if delegated and delegated.exists():
        report["delegated_cgroup_path"] = str(delegated)
        ctl_file = delegated / "cgroup.controllers"
        sub_file = delegated / "cgroup.subtree_control"
        procs_file = delegated / "cgroup.procs"
        if ctl_file.exists():
            try:
                report["controllers_available"] = ctl_file.read_text().split()
            except Exception:
                pass
        if sub_file.exists():
            try:
                report["subtree_controllers"] = sub_file.read_text().split()
            except Exception:
                pass
        report["cgroup_procs_available"] = procs_file.exists()
        if "memory" in report["subtree_controllers"] or "memory" in report["controllers_available"]:
            report["memory_max_available"] = True
            report["memory_events_available"] = True
            if os.access(delegated, os.W_OK):
                report["delegation_status"] = "DELEGATION_AVAILABLE"

    return report


def is_real_quantum_evaluator(fn: Any) -> bool:
    """Identify if callable is or wraps the real quantum evolution evaluator.

    Checks function identity, unwrapped attributes, module name, and qualname
    to prevent evasion via aliases, wrappers, or string renames.
    """
    if fn is None:
        return False

    current = fn
    seen = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))

        # Check object identity against evaluator module if loaded
        evaluator_mod = sys.modules.get("experiments.task31d.evaluator")
        if evaluator_mod is not None:
            real_fn = getattr(evaluator_mod, "execute_quantum_evolution", None)
            if real_fn is not None and current is real_fn:
                return True

        name = getattr(current, "__name__", "")
        if name == "execute_quantum_evolution":
            return True

        qualname = getattr(current, "__qualname__", "")
        if "execute_quantum_evolution" in qualname:
            return True

        mod = getattr(current, "__module__", "")
        if "evaluator" in mod and "quantum" in name:
            return True

        next_fn = getattr(current, "__wrapped__", None)
        if next_fn is None:
            next_fn = getattr(current, "func", None)
        current = next_fn

    return False


def verify_execution_boundary(
    *,
    proc_cgroup_path: Path | str = "/proc/self/cgroup",
    fs_prefix: Path | str = "/sys/fs/cgroup",
    expected_max_bytes: int = DEFAULT_MAX_RSS_BYTES,
) -> None:
    """Verify kernel-enforced execution containment of the current worker process.

    Fails closed before any statevector allocation if:
    - /proc/self/cgroup is missing, inaccessible, or does not contain cgroup v2.
    - Process is not in a dedicated worker cgroup (leaf directory must start with 'qit_worker_').
    - Dedicated worker cgroup directory does not exist on disk.
    - Current process PID is not verified in cgroup.procs.
    - memory.max is missing, unreadable, or does not match expected_max_bytes (1024 MiB).

    Direct calls from an ordinary host process or uncontained worker are immediately rejected.
    """
    proc_file = Path(proc_cgroup_path)
    if not proc_file.exists():
        raise ResourceMonitorError(
            f"Execution boundary violation: cgroup file '{proc_file}' does not exist; process is uncontained.",
            terminal_status="RESOURCE_MONITOR_ERROR",
        )

    try:
        proc_content = proc_file.read_text()
    except Exception as exc:
        raise ResourceMonitorError(
            f"Execution boundary violation: failed to read '{proc_file}': {exc}",
            terminal_status="RESOURCE_MONITOR_ERROR",
        ) from exc

    cgroup_rel = None
    for line in proc_content.splitlines():
        parts = line.strip().split(":")
        if len(parts) >= 3 and parts[0] in ("0", ""):
            cgroup_rel = parts[2].lstrip("/")
            break

    if not cgroup_rel:
        raise ResourceMonitorError(
            "Execution boundary violation: no cgroup v2 entry found in process cgroup table.",
            terminal_status="RESOURCE_MONITOR_ERROR",
        )

    rel_path = Path(cgroup_rel)
    if not rel_path.name.startswith("qit_worker_"):
        raise ResourceMonitorError(
            f"Execution boundary violation: process is running in cgroup '{cgroup_rel}', "
            f"which is not a dedicated worker cgroup (expected 'qit_worker_*'). Ordinary host calls forbidden.",
            terminal_status="RESOURCE_MONITOR_ERROR",
        )

    fs_dir = Path(fs_prefix)
    worker_dir = fs_dir / cgroup_rel
    if not worker_dir.exists() or not worker_dir.is_dir():
        raise ResourceMonitorError(
            f"Execution boundary violation: worker cgroup directory '{worker_dir}' does not exist.",
            terminal_status="RESOURCE_MONITOR_ERROR",
        )

    procs_file = worker_dir / "cgroup.procs"
    if not procs_file.exists():
        raise ResourceMonitorError(
            f"Execution boundary violation: 'cgroup.procs' missing in worker cgroup '{worker_dir}'.",
            terminal_status="RESOURCE_MONITOR_ERROR",
        )

    try:
        attached_pids = procs_file.read_text().split()
    except Exception as exc:
        raise ResourceMonitorError(
            f"Execution boundary violation: failed to read '{procs_file}': {exc}",
            terminal_status="RESOURCE_MONITOR_ERROR",
        ) from exc

    current_pid = str(os.getpid())
    if current_pid not in attached_pids:
        raise ResourceMonitorError(
            f"Execution boundary violation: current pid {current_pid} is not attached to worker cgroup "
            f"'{worker_dir}' (attached: {attached_pids}).",
            terminal_status="RESOURCE_MONITOR_ERROR",
        )

    max_file = worker_dir / "memory.max"
    if not max_file.exists():
        raise ResourceMonitorError(
            f"Execution boundary violation: 'memory.max' missing in worker cgroup '{worker_dir}'.",
            terminal_status="RESOURCE_MONITOR_ERROR",
        )

    try:
        max_str = max_file.read_text().strip()
    except Exception as exc:
        raise ResourceMonitorError(
            f"Execution boundary violation: failed to read '{max_file}': {exc}",
            terminal_status="RESOURCE_MONITOR_ERROR",
        ) from exc

    if max_str != str(expected_max_bytes):
        raise ResourceMonitorError(
            f"Execution boundary violation: memory.max limit mismatch: '{max_str}' != '{expected_max_bytes}'. "
            f"1024 MiB kernel hard limit is required.",
            terminal_status="RESOURCE_MONITOR_ERROR",
        )


def run_guarded_computation(
    target_fn: Callable[..., Any],
    args: tuple[Any, ...] = (),
    kwargs: dict[str, Any] | None = None,
    *,
    timeout_sec: float = DEFAULT_TIMEOUT_SEC,
    max_rss_bytes: int = DEFAULT_MAX_RSS_BYTES,
    poll_interval_sec: float = DEFAULT_POLL_INTERVAL_SEC,
    enforce_hard_limit: bool = False,
    cgroup_manager: CgroupV2Manager | None = None,
) -> dict[str, Any]:
    """Execute target computation inside an isolated, resource-monitored subprocess.

    Guarantees:
    - Startup Barrier: Child is spawned in a blocked state waiting for barrier release.
    - Cgroup Hard Limit: Dedicated worker cgroup configured with memory.max before child executes.
    - If setup fails, child is killed with SIGKILL before running any target computation.
    - Child process runs in an isolated process group (os.setpgrp).
    - Monotonic clock enforces wall-clock limit (default 30.0s).
    - Hard limit enforcement via cgroup v2 memory.events (OOM detection) and memory.max.
    - Process physical RSS polled via /proc/<pid>/statm for diagnostic telemetry (peak_rss_kib).
    - Upon violation, entire process group is killed via SIGKILL without refund.
    - Captures and re-raises child exceptions with appropriate terminal statuses.
    - Full process reaping (zero zombie or orphaned processes).
    """
    # Production-mode invariant: real quantum evolution requires hard cgroup enforcement and trusted manager
    if is_real_quantum_evaluator(target_fn):
        if cgroup_manager is not None:
            raise ResourceMonitorError(
                "Custom cgroup_manager injection is strictly forbidden for real quantum evolution.",
                terminal_status="RESOURCE_MONITOR_ERROR",
            )
        if not enforce_hard_limit:
            raise ResourceMonitorError(
                "Real quantum evolution cannot be executed without enforce_hard_limit=True; sampled-RSS fallback is forbidden.",
                terminal_status="RESOURCE_MONITOR_ERROR",
            )

    kwargs = kwargs or {}
    read_fd, write_fd = os.pipe()
    barrier_read_fd, barrier_write_fd = os.pipe()

    pid = os.fork()

    if pid == 0:
        # --- CHILD PROCESS ---
        try:
            os.close(read_fd)
            os.close(barrier_write_fd)
            # Create independent process group
            os.setpgrp()

            # Startup barrier: wait until parent attaches process to cgroup and releases
            barrier_authorized = False
            barrier_byte = b""
            try:
                while True:
                    try:
                        barrier_byte = os.read(barrier_read_fd, 1)
                        break
                    except InterruptedError:
                        continue
                if barrier_byte == b"1":
                    barrier_authorized = True
            finally:
                try:
                    os.close(barrier_read_fd)
                except Exception:
                    pass

            if not barrier_authorized:
                # Barrier failed: EOF (parent died/aborted) or unexpected release byte
                # Target computation MUST NEVER be invoked.
                try:
                    err_payload = pickle.dumps(
                        {
                            "status": "FATAL",
                            "msg": f"Startup barrier authorization failed: received {barrier_byte!r}, expected b'1'",
                        },
                        protocol=pickle.HIGHEST_PROTOCOL,
                    )
                    os.write(write_fd, err_payload)
                except Exception:
                    pass
                finally:
                    try:
                        os.close(write_fd)
                    except Exception:
                        pass
                    os._exit(1)

            # Execute payload
            try:
                result = target_fn(*args, **kwargs)
                payload = {"status": "SUCCESS", "result": result}
            except BaseException as exc:
                payload = {"status": "EXCEPTION", "exc": exc}

            serialized = pickle.dumps(payload, protocol=pickle.HIGHEST_PROTOCOL)
            # Write full payload to pipe
            total_written = 0
            while total_written < len(serialized):
                written = os.write(write_fd, serialized[total_written:])
                total_written += written
        except BaseException as fatal:
            try:
                err_payload = pickle.dumps({"status": "FATAL", "msg": str(fatal)})
                os.write(write_fd, err_payload)
            except Exception:
                pass
        finally:
            try:
                os.close(write_fd)
            except Exception:
                pass
            os._exit(0)

    # --- PARENT / SUPERVISOR PROCESS ---
    os.close(write_fd)
    os.close(barrier_read_fd)

    worker_cgroup_dir = None
    cgroup_active = False
    mgr = cgroup_manager

    # 1. Setup Cgroup v2 hard limit barrier
    if enforce_hard_limit or cgroup_manager is not None:
        if is_real_quantum_evaluator(target_fn):
            mgr = CgroupV2Manager()
        else:
            mgr = cgroup_manager or CgroupV2Manager()
        try:
            worker_cgroup_dir = mgr.create_worker_cgroup(pid, max_rss_bytes)
            cgroup_active = True
        except BaseException as setup_err:
            try:
                os.close(barrier_write_fd)
            except Exception:
                pass
            try:
                os.close(read_fd)
            except Exception:
                pass
            _kill_process_group(pid)
            if not isinstance(setup_err, ResourceLimitError):
                raise ResourceMonitorError(
                    f"Cgroup v2 hard limit setup failed: {setup_err}",
                    terminal_status="RESOURCE_MONITOR_ERROR",
                ) from setup_err
            raise

    # 2. Release startup barrier to allow child process to execute
    try:
        os.write(barrier_write_fd, b"1")
    finally:
        os.close(barrier_write_fd)

    start_time = time.monotonic()
    peak_rss_bytes = 0
    statm_path = f"/proc/{pid}/statm"

    try:
        page_size = os.sysconf("SC_PAGE_SIZE")
    except Exception:
        page_size = 4096

    child_exited = False
    exit_status = 0

    while True:
        elapsed = time.monotonic() - start_time

        # 1. Wall-clock timeout check
        if elapsed > timeout_sec:
            _kill_process_group(pid)
            if cgroup_active and worker_cgroup_dir and mgr:
                mgr.cleanup_worker_cgroup(worker_cgroup_dir)
            try:
                os.close(read_fd)
            except Exception:
                pass
            raise TimeoutError(
                f"Guarded execution timed out: {elapsed:.3f}s exceeded limit of {timeout_sec:.2f}s.",
                terminal_status="TIMEOUT",
            )

        # 2. Cgroup v2 memory events check (hard ceiling OOM detection)
        if cgroup_active and worker_cgroup_dir and mgr:
            events = mgr.check_memory_events(worker_cgroup_dir)
            if events.get("oom_kill", 0) > 0 or events.get("oom", 0) > 0:
                _kill_process_group(pid)
                mgr.cleanup_worker_cgroup(worker_cgroup_dir)
                try:
                    os.close(read_fd)
                except Exception:
                    pass
                raise MemoryLimitExceededError(
                    f"Guarded execution memory hard limit exceeded: cgroup OOM event detected {events}.",
                    terminal_status="MEMORY_LIMIT_EXCEEDED",
                )

        # 3. Diagnostic physical RSS sampling via /proc/<pid>/statm
        try:
            with open(statm_path, "r") as f:
                parts = f.read().split()
                if len(parts) >= 2:
                    current_rss = int(parts[1]) * page_size
                    if current_rss > peak_rss_bytes:
                        peak_rss_bytes = current_rss
                    if not enforce_hard_limit and current_rss > max_rss_bytes:
                        _kill_process_group(pid)
                        if cgroup_active and worker_cgroup_dir and mgr:
                            mgr.cleanup_worker_cgroup(worker_cgroup_dir)
                        try:
                            os.close(read_fd)
                        except Exception:
                            pass
                        raise MemoryLimitExceededError(
                            f"Guarded execution memory exceeded: peak RSS {current_rss} bytes "
                            f"({current_rss / (1024 * 1024):.1f} MiB) exceeded limit of {max_rss_bytes} bytes "
                            f"({max_rss_bytes / (1024 * 1024):.1f} MiB).",
                            terminal_status="MEMORY_LIMIT_EXCEEDED",
                        )
        except (FileNotFoundError, ProcessLookupError):
            pass
        except MemoryLimitExceededError:
            raise
        except Exception as mon_exc:
            _kill_process_group(pid)
            if cgroup_active and worker_cgroup_dir and mgr:
                mgr.cleanup_worker_cgroup(worker_cgroup_dir)
            try:
                os.close(read_fd)
            except Exception:
                pass
            raise ResourceMonitorError(
                f"Resource monitor failed while inspecting pid {pid}: {mon_exc}",
                terminal_status="RESOURCE_MONITOR_ERROR",
            ) from mon_exc

        # 4. Non-blocking check for process completion
        wpid, status = os.waitpid(pid, os.WNOHANG)
        if wpid == pid:
            child_exited = True
            exit_status = status
            break

        time.sleep(poll_interval_sec)

    wall_time_sec = time.monotonic() - start_time

    # Cleanup cgroup after exit
    if cgroup_active and worker_cgroup_dir and mgr:
        mgr.cleanup_worker_cgroup(worker_cgroup_dir)

    # Read serialized result from pipe
    raw_bytes = bytearray()
    while True:
        chunk = os.read(read_fd, 65536)
        if not chunk:
            break
        raw_bytes.extend(chunk)
    os.close(read_fd)

    # 5. Check worker termination signals and exit codes
    if os.WIFSIGNALED(exit_status):
        termsig = os.WTERMSIG(exit_status)
        raise WorkerTerminatedError(
            f"Worker process killed by signal {termsig}.",
            terminal_status="WORKER_TERMINATED",
        )

    # Check if worker sent fatal initialization error or exception before exit
    if raw_bytes:
        try:
            data = pickle.loads(raw_bytes)
            if data.get("status") == "FATAL":
                raise WorkerTerminatedError(
                    f"Worker encountered fatal initialization error: {data.get('msg')}",
                    terminal_status="WORKER_TERMINATED",
                )
            if data.get("status") == "EXCEPTION":
                exc = data["exc"]
                raise exc
        except (pickle.PickleError, KeyError):
            pass

    if os.WIFEXITED(exit_status):
        exit_code = os.WEXITSTATUS(exit_status)
        if exit_code != 0:
            raise WorkerTerminatedError(
                f"Worker process exited abnormally with return code {exit_code}.",
                terminal_status="WORKER_TERMINATED",
            )

    if not raw_bytes:
        raise WorkerTerminatedError(
            "Worker process terminated without returning data.",
            terminal_status="WORKER_TERMINATED",
        )

    try:
        data = pickle.loads(raw_bytes)
    except Exception as unpickle_err:
        raise WorkerTerminatedError(
            f"Failed to deserialize worker response: {unpickle_err}",
            terminal_status="WORKER_TERMINATED",
        ) from unpickle_err

    if data.get("status") == "EXCEPTION":
        exc = data["exc"]
        if hasattr(exc, "terminal_status"):
            raise exc
        raise exc

    if data.get("status") == "FATAL":
        raise WorkerTerminatedError(
            f"Worker encountered fatal initialization error: {data.get('msg')}",
            terminal_status="WORKER_TERMINATED",
        )

    result = data["result"]
    if isinstance(result, dict):
        result.setdefault("wall_time_sec", wall_time_sec)
        result.setdefault("peak_rss_kib", int(peak_rss_bytes / 1024))

    return result
